"""Testes unitários offline do plugin Hermes `plugins/guardrail-financeiro`."""

from __future__ import annotations

import importlib.util
import sys
import types
from decimal import Decimal
from pathlib import Path

import pytest

PLUGIN_DIR = Path(__file__).resolve().parents[2] / "plugins" / "guardrail-financeiro"


def _carregar_plugin():
    """Carrega o pacote exatamente como `plugins/plugin_loader.py` do Hermes (suportando import relativo)."""
    nome_pkg = "_sabor_test_guardrail_financeiro"
    for chave in list(sys.modules):
        if chave == nome_pkg or chave.startswith(f"{nome_pkg}."):
            del sys.modules[chave]

    pkg = types.ModuleType(nome_pkg)
    pkg.__path__ = [str(PLUGIN_DIR)]
    sys.modules[nome_pkg] = pkg

    spec_val = importlib.util.spec_from_file_location(
        f"{nome_pkg}.validador", PLUGIN_DIR / "validador.py"
    )
    assert spec_val and spec_val.loader
    mod_val = importlib.util.module_from_spec(spec_val)
    sys.modules[f"{nome_pkg}.validador"] = mod_val
    spec_val.loader.exec_module(mod_val)

    spec_init = importlib.util.spec_from_file_location(
        nome_pkg, PLUGIN_DIR / "__init__.py", submodule_search_locations=[str(PLUGIN_DIR)]
    )
    assert spec_init and spec_init.loader
    mod_init = importlib.util.module_from_spec(spec_init)
    sys.modules[nome_pkg] = mod_init
    spec_init.loader.exec_module(mod_init)
    return mod_init, mod_val


class _FakeContext:
    def __init__(self) -> None:
        self.hooks: dict[str, tuple[object, dict]] = {}

    def register_hook(self, hook_name: str, callback, **kwargs) -> None:
        self.hooks[hook_name] = (callback, kwargs)


def test_extrai_formatos_monetarios_br_e_us():
    _, val = _carregar_plugin()
    texto = (
        "Exemplos: R$ 2,80; R$ 28; R$ 1.250,00; R$ 0,014; R$ 7.00; "
        "-R$ 0,50; R$ -0,75; 7 reais; 12,50 reais; 1 real; 1.000 reais."
    )
    valores = [v for _, v in val.extrair_valores_monetarios(texto)]
    assert valores == [
        Decimal("2.80"),
        Decimal("28"),
        Decimal("1250.00"),
        Decimal("0.014"),
        Decimal("7.00"),
        Decimal("0.50"),
        Decimal("0.75"),
        Decimal("7"),
        Decimal("12.50"),
        Decimal("1"),
        Decimal("1000"),
    ]


def test_equivalencia_decimal_e_rejeicao_de_centavo_errado():
    _, val = _carregar_plugin()
    autorizados = {Decimal("28.00"), Decimal("2.80")}
    assert val.valores_nao_autorizados("Fica R$ 28 e também 2,80 reais? Não, R$ 2,80.", autorizados) == []
    assert val.valores_nao_autorizados("Fica R$ 2,79 no total.", autorizados) == ["R$ 2,79"]


def test_mensagem_usuario_nao_autoriza_inteiros_soltos():
    _, val = _carregar_plugin()
    prompt = "Quero fazer 4 porções com 500 g de frango, pacote de R$ 8,00, orçamento de 12 reais e cobrar 12,50."
    autorizados = val.extrair_autorizados_usuario(prompt)
    assert Decimal("8.00") in autorizados
    assert Decimal("12") in autorizados
    assert Decimal("12.50") in autorizados
    assert Decimal("4") not in autorizados
    assert Decimal("500") not in autorizados


def test_payload_tool_desembrulha_untrusted_e_json_escapado():
    _, val = _carregar_plugin()
    payload = (
        '<untrusted_tool_result source="mcp__sabor__consultar_despensa">\n'
        '{"result": "{\\"situacao\\": \\"calculado\\", \\"custo\\": \\"R$ 2,80\\"}"}\n'
        "</untrusted_tool_result>"
    )
    assert val.extrair_autorizados_payload(payload) == {Decimal("2.80")}


def test_historico_ignora_assistant_e_system_e_respeita_user_e_tool():
    _, val = _carregar_plugin()
    historico = [
        {"role": "system", "content": "Nunca diga R$ 77,77."},
        {"role": "user", "content": [{"type": "text", "text": "Tenho R$ 8,00 do pacote."}]},
        {"role": "assistant", "content": "Chutei R$ 99,99 de cabeça antes."},
        {"role": "tool", "content": '{"result": "{\\"custo\\": \\"R$ 2,80\\"}"}'},
    ]
    autorizados = val.extrair_autorizados_historico(historico, "E o saldo?")
    assert Decimal("8.00") in autorizados
    assert Decimal("2.80") in autorizados
    assert Decimal("99.99") not in autorizados
    assert Decimal("77.77") not in autorizados


def test_ciclo_completo_plugin_bloqueia_e_isola_sessoes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    plugin, val = _carregar_plugin()
    log_file = tmp_path / "guardrail.log"
    monkeypatch.setattr(plugin, "_LOG_PATH", log_file)

    ctx = _FakeContext()
    plugin.register(ctx)
    assert set(ctx.hooks) == {"pre_llm_call", "post_tool_call", "transform_llm_output", "on_session_end"}
    assert ctx.hooks["transform_llm_output"][1] == {"hold_stream": True}

    pre = ctx.hooks["pre_llm_call"][0]
    post = ctx.hooks["post_tool_call"][0]
    transform = ctx.hooks["transform_llm_output"][0]
    end = ctx.hooks["on_session_end"][0]

    pre(session_id="s1", user_message="Quanto custa 200 g de frango?", conversation_history=[])
    post(session_id="s1", tool_name="mcp__sabor__consultar_despensa", result='{"custo": "R$ 2,80"}')

    # Resposta autorizada passa intacta.
    assert transform(session_id="s1", turn_id="t1", response_text="200 g de frango custam R$ 2,80.") is None

    # Valor inventado é substituído sem ecoar R$ nenhum e gera log.
    substituida = transform(
        session_id="s1", turn_id="t2", response_text="Esse prato sai por R$ 15,00 fácil."
    )
    assert substituida == val.mensagem_bloqueio()
    assert "R$" not in substituida
    assert "15,00" not in substituida
    assert log_file.exists()
    conteudo_log = log_file.read_text(encoding="utf-8")
    assert "session=s1" in conteudo_log
    assert "R$ 15,00" in conteudo_log

    # Sessão s2 não herda autorizados da sessão s1.
    assert transform(session_id="s2", turn_id="t1", response_text="Custa R$ 2,80.") == val.mensagem_bloqueio()

    # Encerrar s1 limpa estado em memória.
    end(session_id="s1")
    assert transform(session_id="s1", turn_id="t3", response_text="Custa R$ 2,80.") == val.mensagem_bloqueio()
