"""A borda MCP: o servidor sobe como processo e responde pelo protocolo, como o Hermes vai chamar."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVIDOR = Path(__file__).resolve().parents[1]
FERRAMENTAS_ESPERADAS = [
    "consultar_despensa",
    "registrar_peso_unidade",
    "registrar_resposta",
    "avaliar_receita",
    "aceitar_prato",
    "desfazer_prato",
    "calcular_precos",
    "definir_preco",
    "consultar_cardapio",
]


def _chamar(ferramenta: str, argumentos: dict, **ambiente: str) -> dict:
    async def conversa():
        processo = StdioServerParameters(
            command=sys.executable,
            args=["-m", "sabor.servidor_mcp"],
            cwd=str(SERVIDOR),
            # Sem __pycache__ em sabor/: a pasta é copiada como está ao instalar o perfil.
            env={"PYTHONDONTWRITEBYTECODE": "1", **ambiente},
        )
        async with Client(processo) as cliente:
            ferramentas = await cliente.list_tools()
            resultado = await cliente.call_tool(ferramenta, argumentos)
            return [f.name for f in ferramentas.tools], resultado

    nomes, resultado = asyncio.run(conversa())
    assert nomes == FERRAMENTAS_ESPERADAS
    assert not resultado.is_error
    return resultado.structured_content


def _tem_any_of(obj) -> bool:
    if isinstance(obj, dict):
        if "anyOf" in obj:
            return True
        return any(_tem_any_of(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_tem_any_of(v) for v in obj)
    return False


def test_frango_pelo_protocolo(tmp_path):
    banco = str(tmp_path / "sabor.db")
    resposta = _chamar(
        "consultar_despensa",
        {"ingrediente": "frango", "quantidade": 200, "unidade": "g"},
        SABOR_BANCO=banco,
    )
    assert resposta["situacao"] == "calculado"
    assert resposta["custo"] == "R$ 2,80"


def test_cobertura_de_chocolate_pelo_protocolo(tmp_path):
    banco = str(tmp_path / "sabor.db")
    resposta = _chamar(
        "consultar_despensa",
        {"ingrediente": "cobertura de chocolate", "quantidade": 50, "unidade": "g"},
        SABOR_BANCO=banco,
    )
    assert resposta["situacao"] == "sem_custo_nessa_unidade"
    assert "custo" not in resposta
    assert "peso" in resposta["falta_perguntar"]


def test_peso_unidade_persiste_entre_processos_mcp(tmp_path):
    banco = str(tmp_path / "sabor.db")
    reg = _chamar(
        "registrar_peso_unidade",
        {
            "ingrediente": "cobertura de chocolate",
            "peso": 1,
            "unidade": "kg",
            "frase_original": "A embalagem tem 1 kg.",
        },
        SABOR_BANCO=banco,
    )
    assert reg["situacao"] == "registrado"
    assert reg["peso_da_unidade"] == "1000 g"

    # Segundo processo MCP: simula uma nova sessão do Hermes.
    consulta = _chamar(
        "consultar_despensa",
        {"ingrediente": "cobertura de chocolate", "quantidade": 100, "unidade": "g"},
        SABOR_BANCO=banco,
    )
    assert consulta["situacao"] == "calculado"
    assert consulta["custo"] == "R$ 7,99"


def test_fluxo_avaliar_receita_forno_e_ressalva_pelo_protocolo(tmp_path):
    banco = str(tmp_path / "sabor.db")
    receita = {
        "nome_prato": "Frango assado",
        "porcoes_receita": 4,
        "ingredientes": [
            {"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"},
            {"ingrediente": "batata", "quantidade": 500, "unidade": "g"},
        ],
        "exigencias": ["forno"],
    }

    r1 = _chamar("avaliar_receita", receita, SABOR_BANCO=banco)
    assert r1["situacao"] == "falta_informacao"

    reg = _chamar(
        "registrar_resposta",
        {
            "categoria": "equipamento",
            "item": "forno",
            "status": "nao",
            "frase_original": "Não tenho forno.",
        },
        SABOR_BANCO=banco,
    )
    assert reg["situacao"] == "registrado"

    r2 = _chamar("avaliar_receita", receita, SABOR_BANCO=banco)
    assert r2["situacao"] == "inviavel"

    # Atualiza para com_ressalva e testa confirmação explícita.
    _chamar(
        "registrar_resposta",
        {
            "categoria": "equipamento",
            "item": "forno",
            "status": "com_ressalva",
            "frase_original": "Tenho forno, mas às vezes apaga.",
        },
        SABOR_BANCO=banco,
    )
    r3 = _chamar("avaliar_receita", receita, SABOR_BANCO=banco)
    assert r3["situacao"] == "precisa_confirmar_ressalva"

    r4 = _chamar(
        "avaliar_receita",
        {**receita, "ressalvas_confirmadas": ["forno"]},
        SABOR_BANCO=banco,
    )
    assert r4["situacao"] == "viavel"


def test_sem_argumentos_lista_a_despensa(tmp_path):
    resposta = _chamar("consultar_despensa", {}, SABOR_BANCO=str(tmp_path / "sabor.db"))
    assert resposta["situacao"] == "lista"
    assert len(resposta["itens"]) == 37


def test_planilha_em_outro_lugar_por_variavel_de_ambiente(tmp_path):
    resposta = _chamar(
        "consultar_despensa",
        {},
        SABOR_PLANILHA=str(tmp_path / "nao_existe.xlsx"),
        SABOR_BANCO=str(tmp_path / "sabor.db"),
    )
    assert resposta["situacao"] == "erro_na_planilha"


def test_esquema_dos_parametros_e_simples():
    # Nenhuma ferramenta expõe anyOf (tipo ou nulo) no esquema JSON.
    async def esquemas():
        from sabor.servidor_mcp import servidor

        async with Client(servidor) as cliente:
            return (await cliente.list_tools()).tools

    ferramentas = asyncio.run(esquemas())
    assert [f.name for f in ferramentas] == FERRAMENTAS_ESPERADAS
    for ferramenta in ferramentas:
        assert not _tem_any_of(ferramenta.input_schema), ferramenta.name
        propriedades = ferramenta.input_schema["properties"]
        for nome, definicao in propriedades.items():
            assert definicao.get("description"), f"{ferramenta.name}.{nome}"

    consulta_props = ferramentas[0].input_schema["properties"]
    assert set(consulta_props) == {"ingrediente", "quantidade", "unidade"}


def test_zero_e_vazio_querem_dizer_nao_informado(tmp_path):
    resposta = _chamar(
        "consultar_despensa",
        {"ingrediente": "frango", "quantidade": 0, "unidade": ""},
        SABOR_BANCO=str(tmp_path / "sabor.db"),
    )
    assert resposta["situacao"] == "encontrado"


def test_exigencias_vazias_recusa_pelo_protocolo(tmp_path):
    resposta = _chamar(
        "avaliar_receita",
        {
            "nome_prato": "Arroz simples",
            "porcoes_receita": 4,
            "ingredientes": [{"ingrediente": "arroz branco", "quantidade": 300, "unidade": "g"}],
            "exigencias": [],
        },
        SABOR_BANCO=str(tmp_path / "sabor.db"),
    )
    assert resposta["situacao"] == "erro_no_pedido"
    assert "exigências" in resposta["motivo"].lower()


def test_fluxo_etapa_4_aceite_precos_reserva_e_desfazer_pelo_protocolo(tmp_path):
    banco = str(tmp_path / "sabor.db")
    _chamar(
        "registrar_resposta",
        {"categoria": "equipamento", "item": "fogão", "status": "sim", "frase_original": "Tenho fogão."},
        SABOR_BANCO=banco,
    )

    p1 = _chamar(
        "aceitar_prato",
        {
            "nome_prato": "Frango simples",
            "porcoes_receita": 4,
            "ingredientes": [{"ingrediente": "peito de frango", "quantidade": 1500, "unidade": "g"}],
            "exigencias": ["fogão"],
        },
        SABOR_BANCO=banco,
    )
    assert p1["situacao"] == "aceito"

    precos = _chamar("calcular_precos", {"nome_prato": "Frango simples"}, SABOR_BANCO=banco)
    assert precos["situacao"] == "calculado"
    assert len(precos["cenarios"]) == 3

    definido = _chamar("definir_preco", {"nome_prato": "Frango simples", "preco": 10.0}, SABOR_BANCO=banco)
    assert definido["situacao"] == "definido"

    cardapio = _chamar("consultar_cardapio", {}, SABOR_BANCO=banco)
    assert cardapio["situacao"] == "cardapio"
    assert len(cardapio["pratos_aceitos"]) == 1
    assert cardapio["saldo_disponivel"] == "R$ 80,00"
    assert len(cardapio["cozinha"]) == 1

    # Segundo prato em outro processo enxerga só 500 g restantes de frango.
    p2 = _chamar(
        "aceitar_prato",
        {
            "nome_prato": "Outro frango",
            "porcoes_receita": 2,
            "ingredientes": [{"ingrediente": "peito de frango", "quantidade": 1000, "unidade": "g"}],
            "exigencias": ["fogão"],
        },
        SABOR_BANCO=banco,
    )
    assert p2["situacao"] == "falta_informacao"
    assert p2["falta_comprar"][0]["quantidade"] == "500 g"

    desfeito = _chamar("desfazer_prato", {"nome_prato": "Frango simples", "ja_comprou": False}, SABOR_BANCO=banco)
    assert desfeito["situacao"] == "desfeito"
    assert desfeito["saldo_disponivel"] == "R$ 80,00"


def test_fluxo_etapa_5_url_medidas_caseiras_e_estimativa_pelo_protocolo(tmp_path):
    banco = str(tmp_path / "sabor.db")
    url = "https://exemplo.com/frango-simples"
    _chamar(
        "registrar_resposta",
        {"categoria": "equipamento", "item": "fogão", "status": "sim", "frase_original": "Tenho fogão."},
        SABOR_BANCO=banco,
    )

    receita = {
        "nome_prato": "Frango com molho caseiro",
        "porcoes_receita": 4,
        "ingredientes": [
            {"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"},
            {"ingrediente": "farinha de trigo", "quantidade": 1, "unidade": "xícara"},
            {"ingrediente": "sal", "quantidade": 1, "unidade": "a gosto"},
            {"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"},
        ],
        "exigencias": ["fogão"],
        "url_receita": url,
    }

    aval = _chamar("avaliar_receita", receita, SABOR_BANCO=banco)
    assert aval["situacao"] == "viavel"
    assert aval["url_receita"] == url
    assert len(aval["conversoes_medidas"]) == 2

    aceito = _chamar(
        "aceitar_prato",
        {
            **receita,
            "compras": [
                {
                    "ingrediente": "creme de leite",
                    "quantidade_pacote": 200,
                    "unidade": "g",
                    "preco_pacote": 4.5,
                    "estimativa": True,
                }
            ],
        },
        SABOR_BANCO=banco,
    )
    assert aceito["situacao"] == "aceito"
    assert aceito["url_receita"] == url
    assert aceito["compras"][0]["origem_preco"] == "estimado pela web (confirmar no mercado)"
    assert "aviso_estimativa" in aceito

    precos = _chamar("calcular_precos", {"nome_prato": "Frango com molho caseiro"}, SABOR_BANCO=banco)
    assert precos["url_receita"] == url
    assert "aviso_estimativa" in precos

    cardapio = _chamar("consultar_cardapio", {}, SABOR_BANCO=banco)
    assert cardapio["pratos_aceitos"][0]["url_receita"] == url
    assert "aviso_estimativa" in cardapio["pratos_aceitos"][0]


def test_orcamento_por_variavel_de_ambiente_pelo_protocolo(tmp_path):
    resposta = _chamar(
        "consultar_despensa",
        {},
        SABOR_BANCO=str(tmp_path / "sabor.db"),
        SABOR_ORCAMENTO="150.00",
    )
    assert resposta["situacao"] == "lista"
    assert resposta["saldo_disponivel"] == "R$ 150,00"


def test_soul_nao_tem_valores_financeiros_hardcoded():
    soul = (SERVIDOR.parent / "SOUL.md").read_text(encoding="utf-8")
    assert "R$" not in soul


def test_desfazer_parcial_pelo_protocolo_mcp(tmp_path):
    banco = str(tmp_path / "sabor.db")
    _chamar(
        "registrar_resposta",
        {"categoria": "equipamento", "item": "fogão", "status": "sim", "frase_original": "Tenho fogão."},
        SABOR_BANCO=banco,
    )
    _chamar(
        "aceitar_prato",
        {
            "nome_prato": "Molho especial",
            "porcoes_receita": 2,
            "ingredientes": [
                {"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"},
                {"ingrediente": "cogumelo", "quantidade": 100, "unidade": "g"},
            ],
            "exigencias": ["fogão"],
            "compras": [
                {"ingrediente": "creme de leite", "quantidade_pacote": 500, "unidade": "g", "preco_pacote": 10.0},
                {"ingrediente": "cogumelo", "quantidade_pacote": 200, "unidade": "g", "preco_pacote": 12.0},
            ],
        },
        SABOR_BANCO=banco,
    )
    desfeito = _chamar(
        "desfazer_prato",
        {"nome_prato": "Molho especial", "compras_ja_feitas": ["creme de leite"]},
        SABOR_BANCO=banco,
    )
    assert desfeito["situacao"] == "desfeito"
    assert desfeito["ja_comprou"] == "parcial"
    assert desfeito["saldo_disponivel"] == "R$ 70,00"


def _rodar_preflight(tmp_path: Path, **env_extra: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "SABOR_BANCO": str(tmp_path / "sabor.db"),
        **env_extra,
    }
    return subprocess.run(
        [sys.executable, "-m", "sabor.servidor_mcp", "--check"],
        cwd=str(SERVIDOR),
        env=env,
        capture_output=True,
        text=True,
    )


def test_preflight_check_saudavel_sai_zero(tmp_path):
    res = _rodar_preflight(tmp_path)
    assert res.returncode == 0
    assert "OK" in res.stdout


def test_preflight_check_planilha_ausente_aponta_causa(tmp_path):
    inexistente = str(tmp_path / "nao_existe.xlsx")
    res = _rodar_preflight(tmp_path, SABOR_PLANILHA=inexistente)
    assert res.returncode == 1
    assert "nao_existe.xlsx" in res.stderr


def test_preflight_check_orcamento_invalido_aponta_causa(tmp_path):
    res = _rodar_preflight(tmp_path, SABOR_ORCAMENTO="invalido")
    assert res.returncode == 1
    assert "SABOR_ORCAMENTO" in res.stderr
