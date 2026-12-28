"""Conversão de unidades: "balde 2kg" vira 2000 g."""

from decimal import Decimal

import pytest

from sabor.unidades import ErroUnidade, interpretar_unidade, para_base, para_decimal


@pytest.mark.parametrize(
    ("texto", "fator", "base"),
    [
        ("kg", "1000", "g"),
        ("g", "1", "g"),
        ("L", "1000", "ml"),
        ("ml", "1", "ml"),
        ("un", "1", "un"),
        ("balde 2kg", "2000", "g"),
        ("un 500g", "500", "g"),
        ("un 400g", "400", "g"),
        ("un 500ml", "500", "ml"),
        ("un 100ml", "100", "ml"),
    ],
)
def test_unidades_da_planilha(texto, fator, base):
    medida = interpretar_unidade(texto)
    assert medida.fator == Decimal(fator)
    assert medida.base == base


@pytest.mark.parametrize(
    ("texto", "fator", "base"),
    [
        (" KG ", "1000", "g"),
        ("l", "1000", "ml"),
        ("unidade", "1", "un"),
        ("unidades", "1", "un"),
        ("pacote 1,5 kg", "1500", "g"),
        ("garrafa 1L", "1000", "ml"),
    ],
)
def test_variacoes_de_escrita(texto, fator, base):
    medida = interpretar_unidade(texto)
    assert medida.fator == Decimal(fator)
    assert medida.base == base


@pytest.mark.parametrize("texto", ["maço", "xícara", "balde", "un 2", "", "2kg balde"])
def test_unidade_desconhecida_diz_qual_e(texto):
    with pytest.raises(ErroUnidade) as erro:
        interpretar_unidade(texto)
    assert erro.value.unidade == texto
    assert repr(texto) in str(erro.value)


def test_quantidade_vai_para_a_base():
    assert para_base(Decimal("2"), "kg") == (Decimal("2000"), "g")
    assert para_base(Decimal("1"), "balde 2kg") == (Decimal("2000"), "g")
    assert para_base(Decimal("0.5"), "L") == (Decimal("500"), "ml")
    assert para_base(Decimal("30"), "un") == (Decimal("30"), "un")


def test_numero_da_planilha_vira_decimal_sem_erro_binario():
    # A planilha entrega float. 24.9 em binário é 24.89999...; a conversão não pode carregar isso.
    assert para_decimal(24.9) == Decimal("24.9")
    assert para_decimal(0.1) + para_decimal(0.2) == Decimal("0.3")
    assert para_decimal(5) == Decimal("5")
    assert para_decimal("1,5") == Decimal("1.5")
    assert para_decimal(" 200 ") == Decimal("200")


@pytest.mark.parametrize("valor", [None, True, "", "abc", float("nan"), float("inf")])
def test_o_que_nao_e_numero_e_recusado(valor):
    with pytest.raises(ValueError):
        para_decimal(valor)


@pytest.mark.parametrize("texto", ["balde 0kg", "un 0ml", "un 0,0g"])
def test_embalagem_com_tamanho_zero_e_rejeitada(texto):
    with pytest.raises(ErroUnidade):
        interpretar_unidade(texto)
