"""Arredondamento e escrita de valores em reais. Um lugar só."""

from decimal import Decimal

import pytest

from sabor.dinheiro import centavos, em_reais


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("6.198", "6.20"),
        ("1.23", "1.23"),
        ("2.8", "2.80"),
        ("0.005", "0.01"),  # meio centavo sobe
        ("0.004", "0.00"),
        ("2.675", "2.68"),  # em float daria 2.67
    ],
)
def test_centavos_arredonda_meio_para_cima(valor, esperado):
    resultado = centavos(Decimal(valor))
    assert resultado == Decimal(esperado)
    assert resultado.as_tuple().exponent == -2


def test_centavos_recusa_float():
    with pytest.raises(TypeError):
        centavos(2.675)


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("2.8", "R$ 2,80"),
        ("6.198", "R$ 6,20"),
        ("0.8", "R$ 0,80"),
        ("1234.5", "R$ 1.234,50"),
        ("80", "R$ 80,00"),
    ],
)
def test_em_reais_escreve_como_ela_le(valor, esperado):
    assert em_reais(Decimal(valor)) == esperado


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("0.014", "R$ 0,014"),
        ("0.06198", "R$ 0,06198"),
        ("0.8", "R$ 0,80"),
        ("79.9", "R$ 79,90"),
        ("0.3333333333", "R$ 0,333333"),
    ],
)
def test_custo_unitario_mostra_as_casas_que_tem(valor, esperado):
    from sabor.dinheiro import em_reais_exato

    assert em_reais_exato(Decimal(valor)) == esperado


def test_zero_negativo_nunca_aparece_na_formatacao():
    from sabor.dinheiro import centavos_para_cima, em_reais_exato, numero

    c = centavos(Decimal("-0.001"))
    assert c == Decimal("0.00")
    assert not c.is_signed()

    cu = centavos_para_cima(Decimal("-0.001"))
    assert cu == Decimal("0.00")
    assert not cu.is_signed()

    assert em_reais(Decimal("-0.001")) == "R$ 0,00"
    assert numero(Decimal("-0.01"), casas=1) == "0"
    assert em_reais_exato(Decimal("-0.0000001")) == "R$ 0,00"
