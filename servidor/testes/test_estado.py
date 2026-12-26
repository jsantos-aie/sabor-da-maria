"""Persistência no SQLite: respostas da Dona Maria e pesos informados para itens por unidade."""

from decimal import Decimal
import sqlite3

import pytest

from sabor.estado import Categoria, Estado, StatusResposta, normalizar_chave


def test_normalizar_chave_remove_acento_maiuscula_e_espaco_extra():
    assert normalizar_chave("  Forno   Elétrico ") == "forno eletrico"
    assert normalizar_chave("Gás") == "gas"
    with pytest.raises(ValueError):
        normalizar_chave("   ")


def test_resposta_nao_perguntada_e_none_e_diferente_de_nao(tmp_path):
    banco = tmp_path / "local" / "sabor.db"
    estado = Estado(banco)
    assert estado.buscar_resposta("forno") is None

    estado.registrar_resposta("equipamento", "Forno", "nao", "Não tenho forno.")
    resp = estado.buscar_resposta("forno")
    assert resp is not None
    assert resp.status is StatusResposta.NAO
    assert resp.categoria is Categoria.EQUIPAMENTO
    assert resp.rotulo == "Forno"
    assert resp.frase_original == "Não tenho forno."


def test_resposta_com_ressalva_e_upsert_com_normalizacao(tmp_path):
    banco = tmp_path / "sabor.db"
    estado = Estado(banco)
    estado.registrar_resposta(
        Categoria.EQUIPAMENTO,
        "Forno",
        StatusResposta.COM_RESSALVA,
        "Tenho forno, mas às vezes apaga.",
    )
    resp = estado.buscar_resposta("FORNO")
    assert resp is not None
    assert resp.status is StatusResposta.COM_RESSALVA
    assert resp.frase_original == "Tenho forno, mas às vezes apaga."

    estado.registrar_resposta("equipamento", "forno", "sim", "Troquei o forno, agora funciona bem.")
    atualizada = estado.buscar_resposta("forno")
    assert atualizada is not None
    assert atualizada.status is StatusResposta.SIM
    assert atualizada.frase_original == "Troquei o forno, agora funciona bem."
    assert len(estado.listar_respostas()) == 1


@pytest.mark.parametrize(
    ("categoria", "item", "status", "frase"),
    [
        ("invalida", "forno", "sim", "Tenho."),
        ("equipamento", "   ", "sim", "Tenho."),
        ("equipamento", "forno", "talvez", "Não sei."),
        ("equipamento", "forno", "sim", "   "),
    ],
)
def test_resposta_invalida_e_rejeitada(tmp_path, categoria, item, status, frase):
    estado = Estado(tmp_path / "sabor.db")
    with pytest.raises(ValueError):
        estado.registrar_resposta(categoria, item, status, frase)


def test_peso_unidade_salva_como_texto_exato_em_decimal_e_sobrevive_reabertura(tmp_path):
    banco = tmp_path / "local" / "sabor.db"
    estado = Estado(banco)
    salvo = estado.registrar_peso_unidade(
        "Cobertura de chocolate",
        Decimal("1000.5"),
        "A embalagem tem 1,0005 kg.",
    )
    assert salvo.peso_g == Decimal("1000.5")

    # Confirma que no SQLite está salvo como TEXT (nunca REAL/float).
    with sqlite3.connect(banco) as con:
        tipo, valor = con.execute(
            "SELECT typeof(peso_g), peso_g FROM pesos_unidade WHERE ingrediente = ?",
            ("Cobertura de chocolate",),
        ).fetchone()
    assert tipo == "text"
    assert valor == "1000.5"

    # Reabre o banco em outra instância.
    reaberto = Estado(banco)
    lido = reaberto.buscar_peso_unidade("Cobertura de chocolate")
    assert lido is not None
    assert type(lido.peso_g) is Decimal
    assert lido.peso_g == Decimal("1000.5")
    assert lido.frase_original == "A embalagem tem 1,0005 kg."
    assert "Cobertura de chocolate" in reaberto.listar_pesos_unidade()


def test_peso_unidade_atualiza_em_upsert(tmp_path):
    banco = tmp_path / "sabor.db"
    estado = Estado(banco)
    estado.registrar_peso_unidade("Cobertura de chocolate", Decimal("1000"), "Tem 1 kg.")
    estado.registrar_peso_unidade("Cobertura de chocolate", Decimal("500"), "Comprei outra de 500 g.")
    lido = estado.buscar_peso_unidade("Cobertura de chocolate")
    assert lido is not None
    assert lido.peso_g == Decimal("500")
    assert lido.frase_original == "Comprei outra de 500 g."


@pytest.mark.parametrize("peso", [1000, 1000.0, Decimal("0"), Decimal("-10")])
def test_peso_unidade_exige_decimal_positivo(tmp_path, peso):
    estado = Estado(tmp_path / "sabor.db")
    with pytest.raises((TypeError, ValueError)):
        estado.registrar_peso_unidade("Cobertura de chocolate", peso, "Peso qualquer.")


def test_peso_unidade_rejeita_ingrediente_ou_frase_vazios(tmp_path):
    estado = Estado(tmp_path / "sabor.db")
    with pytest.raises(ValueError):
        estado.registrar_peso_unidade("  ", Decimal("100"), "Tem 100 g.")
    with pytest.raises(ValueError):
        estado.registrar_peso_unidade("Cobertura de chocolate", Decimal("100"), "  ")
