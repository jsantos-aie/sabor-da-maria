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
