"""Regras de CMV e cenários de preço (R5, R9, R10, R11). Sem SQLite e sem MCP."""

from decimal import Decimal

import pytest

from sabor.dinheiro import centavos_para_cima
from sabor.precos import avaliar_preco_escolhido, calcular_cmv_e_precos


def test_centavos_para_cima_arredonda_no_teto_e_recusa_float():
    assert centavos_para_cima(Decimal("10.00")) == Decimal("10.00")
    assert centavos_para_cima(Decimal("10.001")) == Decimal("10.01")
    assert centavos_para_cima(Decimal("12.857142")) == Decimal("12.86")
    with pytest.raises(TypeError):
        centavos_para_cima(10.001)


def test_tabela_de_precos_do_prd_para_cmv_de_9_reais():
    # CMV = 9,00 (ex.: custo total 36,00 para 4 porções).
    prec = calcular_cmv_e_precos(Decimal("36.00"), Decimal("4"))
    assert prec.cmv_por_porcao == Decimal("9.00")
    assert prec.cmv_por_porcao_exato == Decimal("9.00")

    # R9: mínimo sem lucro.
    assert prec.minimo.preco == Decimal("10.00")
    assert prec.minimo.taxa == Decimal("1.00")
    assert prec.minimo.lucro == Decimal("0.00")

    # R10: 3 cenários (20%, 30%, 40%).
    assert len(prec.cenarios) == 3
    esperado = [
        ("Margem de 20%", "12.86", "1.29", "2.57"),
        ("Margem de 30%", "15.00", "1.50", "4.50"),
        ("Margem de 40%", "18.00", "1.80", "7.20"),
    ]
    for cenario, (nome, preco, taxa, lucro) in zip(prec.cenarios, esperado, strict=True):
        assert cenario.nome == nome
        assert cenario.preco == Decimal(preco)
        assert cenario.taxa == Decimal(taxa)
        assert cenario.lucro == Decimal(lucro)


def test_cmv_fracionario_nunca_da_prejuizo_no_minimo():
    # Custo 11,204 / 4 = 2,801 -> 2,801 / 0,90 = 3,11222... -> teto 3,12.
    prec = calcular_cmv_e_precos(Decimal("11.204"), Decimal("4"))
    assert prec.minimo.preco == Decimal("3.12")
    assert prec.minimo.lucro >= Decimal("0.00")


def test_avaliar_preco_escolhido_acima_no_minimo_e_abaixo():
    cmv = Decimal("9.00")

    preco, taxa, lucro, margem = avaliar_preco_escolhido(cmv, Decimal("15.00"))
    assert (preco, taxa, lucro) == (Decimal("15.00"), Decimal("1.50"), Decimal("4.50"))
    assert margem == Decimal("0.30")

    preco, taxa, lucro, margem = avaliar_preco_escolhido(cmv, Decimal("10.00"))
    assert (preco, taxa, lucro, margem) == (Decimal("10.00"), Decimal("1.00"), Decimal("0.00"), Decimal("0.00"))

    preco, taxa, lucro, margem = avaliar_preco_escolhido(cmv, Decimal("8.00"))
    assert (preco, taxa, lucro) == (Decimal("8.00"), Decimal("0.80"), Decimal("-1.80"))
    assert margem < Decimal("0")


@pytest.mark.parametrize(("custo", "porcoes"), [("0", "4"), ("-1", "4"), ("10", "0"), ("10", "-2")])
def test_valores_nao_positivos_sao_recusados(custo, porcoes):
    with pytest.raises(ValueError):
        calcular_cmv_e_precos(Decimal(custo), Decimal(porcoes))


def test_recusa_float():
    with pytest.raises(TypeError):
        calcular_cmv_e_precos(36.0, Decimal("4"))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        avaliar_preco_escolhido(9.0, Decimal("15.00"))  # type: ignore[arg-type]


def test_avaliar_preco_escolhido_recusa_subcentavo_que_zera():
    with pytest.raises(ValueError):
        avaliar_preco_escolhido(Decimal("9.00"), Decimal("0.004"))


def test_preco_terminado_em_5_centavos_nao_soma_acima_do_preco():
    preco, taxa, lucro, _ = avaliar_preco_escolhido(Decimal("9.00"), Decimal("19.95"))
    assert preco == Decimal("19.95")
    assert taxa == Decimal("2.00")
    assert lucro == Decimal("8.95")
    assert taxa + Decimal("9.00") + lucro == preco


def test_centavos_para_cima_elimina_ruido_de_dizima_mas_preserva_prejuizo_real():
    assert centavos_para_cima(Decimal("8.000000000000000000000000003")) == Decimal("8.00")
    assert centavos_para_cima(Decimal("0.001")) == Decimal("0.01")

