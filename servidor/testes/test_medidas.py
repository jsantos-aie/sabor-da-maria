"""Testes de conversão determinística de medidas caseiras e 'a gosto'."""

from decimal import Decimal

import pytest

from sabor.medidas import ErroMedida, converter_medida_caseira, eh_a_gosto


@pytest.mark.parametrize(
    ("unidade", "esperado"),
    [
        ("a gosto", True),
        ("A Gosto", True),
        ("agosto", True),
        ("q.b.", True),
        ("q b", True),
        ("qb", True),
        ("quanto baste", True),
        ("xícara", False),
        ("g", False),
        ("", False),
    ],
)
def test_eh_a_gosto(unidade, esperado):
    assert eh_a_gosto(unidade) is esperado


def test_liquidos_em_ml_por_ingrediente_e_base_alvo():
    c1 = converter_medida_caseira("xícara", Decimal("1"), ingrediente="Leite integral")
    assert (c1.quantidade, c1.base) == (Decimal("240"), "ml")
    assert "ml" in c1.observacao

    c2 = converter_medida_caseira("colher de sopa", Decimal("2"), ingrediente="Óleo de soja")
    assert (c2.quantidade, c2.base) == (Decimal("30"), "ml")

    c3 = converter_medida_caseira("colher de chá", Decimal("1"), ingrediente="Azeite de oliva")
    assert (c3.quantidade, c3.base) == (Decimal("5"), "ml")

    c4 = converter_medida_caseira("copo", Decimal("1"), ingrediente="água")
    assert (c4.quantidade, c4.base) == (Decimal("200"), "ml")

    c5 = converter_medida_caseira("colher de sobremesa", Decimal("1"), ingrediente="Aceto balsâmico")
    assert (c5.quantidade, c5.base) == (Decimal("10"), "ml")

    c6 = converter_medida_caseira("colher de café", Decimal("2"), ingrediente="molho inglês", base_alvo="ml")
    assert (c6.quantidade, c6.base) == (Decimal("5"), "ml")

    # Mesmo sem nome líquido, base_alvo="ml" prevalece.
    c7 = converter_medida_caseira("xícara", Decimal("0.5"), ingrediente="caldo especial", base_alvo="ml")
    assert (c7.quantidade, c7.base) == (Decimal("120"), "ml")


def test_solidos_com_densidade_deterministica():
    farinha = converter_medida_caseira("xícara", Decimal("1"), ingrediente="Farinha de trigo")
    assert (farinha.quantidade, farinha.base) == (Decimal("120"), "g")

    farinha_mandioca = converter_medida_caseira("xícara", Decimal("1"), ingrediente="Farinha de mandioca")
    assert (farinha_mandioca.quantidade, farinha_mandioca.base) == (Decimal("144"), "g")

    acucar = converter_medida_caseira("xícara", Decimal("1"), ingrediente="Açúcar")
    assert (acucar.quantidade, acucar.base) == (Decimal("180"), "g")

    sal = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="Sal")
    assert (sal.quantidade, sal.base) == (Decimal("15"), "g")

    manteiga = converter_medida_caseira("colher de sopa", Decimal("2"), ingrediente="Manteiga")
    assert (manteiga.quantidade, manteiga.base) == (Decimal("30"), "g")

    leite_ninho = converter_medida_caseira("xícara", Decimal("1"), ingrediente="Leite ninho em pó")
    assert (leite_ninho.quantidade, leite_ninho.base) == (Decimal("120"), "g")

    padrao = converter_medida_caseira("xícara", Decimal("1"), ingrediente="ingrediente seco qualquer")
    assert (padrao.quantidade, padrao.base) == (Decimal("192"), "g")

    # Leite em pó não deve ser tratado como líquido.
    leite_po = converter_medida_caseira("colher de sopa", Decimal("2"), ingrediente="Leite em pó")
    assert (leite_po.quantidade, leite_po.base) == (Decimal("15"), "g")


def test_aliases_acento_plural_e_underline():
    c1 = converter_medida_caseira("colher_de_sopa", Decimal("2"), ingrediente="manteiga")
    assert (c1.quantidade, c1.base) == (Decimal("30"), "g")

    c2 = converter_medida_caseira("colheres de chá", Decimal("2"), ingrediente="sal")
    assert (c2.quantidade, c2.base) == (Decimal("10"), "g")

    c3 = converter_medida_caseira("xícaras de chá", Decimal("2"), ingrediente="Farinha de trigo")
    assert (c3.quantidade, c3.base) == (Decimal("240"), "g")

    c4 = converter_medida_caseira("cs", Decimal("1"), ingrediente="óleo de soja")
    assert (c4.quantidade, c4.base) == (Decimal("15"), "ml")

    c5 = converter_medida_caseira("cc", Decimal("1"), ingrediente="canela em pó")
    assert (c5.quantidade, c5.base) == (Decimal("2.5"), "g")


def test_medidas_discretas_culinarias():
    assert converter_medida_caseira("pitada", Decimal("2"), ingrediente="sal").quantidade == Decimal("2")
    assert converter_medida_caseira("pitada", Decimal("2"), ingrediente="sal").base == "g"

    dentes = converter_medida_caseira("dentes", Decimal("2"), ingrediente="alho")
    assert (dentes.quantidade, dentes.base) == (Decimal("10"), "g")

    maco = converter_medida_caseira("maço", Decimal("1"), ingrediente="salsinha")
    assert (maco.quantidade, maco.base) == (Decimal("100"), "g")

    ramo = converter_medida_caseira("ramos", Decimal("2"), ingrediente="alecrim")
    assert (ramo.quantidade, ramo.base) == (Decimal("20"), "g")

    couve = converter_medida_caseira("folha", Decimal("2"), ingrediente="couve")
    assert (couve.quantidade, couve.base) == (Decimal("50"), "g")

    louro = converter_medida_caseira("folhas", Decimal("2"), ingrediente="louro")
    assert (louro.quantidade, louro.base) == (Decimal("2"), "g")

    fio_liq = converter_medida_caseira("fio", Decimal("1"), ingrediente="azeite", base_alvo="ml")
    assert (fio_liq.quantidade, fio_liq.base) == (Decimal("5"), "ml")

    fio_sol = converter_medida_caseira("fio", Decimal("1"), ingrediente="azeite", base_alvo="g")
    assert (fio_sol.quantidade, fio_sol.base) == (Decimal("5"), "g")

    with pytest.raises(ErroMedida):
        converter_medida_caseira("dente", Decimal("1"), ingrediente="óleo", base_alvo="ml")


def test_a_gosto_padrao_e_recusa_para_unidade():
    s0 = converter_medida_caseira("a gosto", Decimal("0"), ingrediente="Sal")
    s1 = converter_medida_caseira("a gosto", Decimal("1"), ingrediente="Sal")
    assert (s0.quantidade, s0.base) == (Decimal("3"), "g")
    assert (s1.quantidade, s1.base) == (Decimal("3"), "g")
    assert "estimado" in s1.observacao.lower()

    tempero = converter_medida_caseira("q.b.", Decimal("1"), ingrediente="Canela em pó")
    assert (tempero.quantidade, tempero.base) == (Decimal("2"), "g")

    azeite = converter_medida_caseira("a gosto", Decimal("1"), ingrediente="Azeite de oliva", base_alvo="ml")
    assert (azeite.quantidade, azeite.base) == (Decimal("5"), "ml")

    with pytest.raises(ErroMedida, match="unidade"):
        converter_medida_caseira("a gosto", Decimal("1"), ingrediente="Ovos", base_alvo="un")


def test_unidade_desconhecida_e_quantidade_invalida():
    with pytest.raises(ErroMedida):
        converter_medida_caseira("punhadinho mágico", Decimal("1"), ingrediente="sal")

    with pytest.raises(ErroMedida):
        converter_medida_caseira("xícara", Decimal("0"), ingrediente="farinha")

    with pytest.raises(ErroMedida):
        converter_medida_caseira("a gosto", Decimal("-1"), ingrediente="sal")


def test_resolver_unidade_ou_medida_unifica_padrao_e_caseira():
    from sabor.medidas import resolver_unidade_ou_medida

    padrao = resolver_unidade_ou_medida("kg", Decimal("0.5"), ingrediente="Peito de frango")
    assert (padrao.quantidade_base, padrao.base) == (Decimal("500"), "g")
    assert (padrao.quantidade_entrada, padrao.unidade_entrada) == (Decimal("0.5"), "kg")
    assert padrao.conversao is None

    caseira = resolver_unidade_ou_medida("xícara", Decimal("1"), ingrediente="Farinha de trigo", base_alvo="g")
    assert (caseira.quantidade_base, caseira.base) == (Decimal("120"), "g")
    assert (caseira.quantidade_entrada, caseira.unidade_entrada) == (Decimal("120"), "g")
    assert caseira.conversao is not None

    a_gosto = resolver_unidade_ou_medida("a gosto", Decimal("0"), ingrediente="Sal", base_alvo="g")
    assert (a_gosto.quantidade_base, a_gosto.base) == (Decimal("3"), "g")
    assert a_gosto.conversao is not None

    with pytest.raises(ErroMedida):
        resolver_unidade_ou_medida("medida inexistente", Decimal("1"), ingrediente="Sal")


def test_densidades_nao_sofrem_colisao_por_substring():
    # Regressão: "sal" não pode casar com "salsinha"/"salsa"; "pimenta" não pode casar com "pimentão";
    # "leite" não pode classificar "doce de leite" como líquido.
    salsinha = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="salsinha")
    assert (salsinha.quantidade, salsinha.base) == (Decimal("3.0"), "g")

    salsa = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="salsa")
    assert (salsa.quantidade, salsa.base) == (Decimal("3.0"), "g")

    pimentao = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="pimentão")
    assert (pimentao.quantidade, pimentao.base) == (Decimal("12.0"), "g")

    doce = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="doce de leite")
    assert (doce.quantidade, doce.base) == (Decimal("12.0"), "g")

    # Casos válidos continuam exatos.
    sal = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="sal")
    assert (sal.quantidade, sal.base) == (Decimal("15.0"), "g")

    sal_grosso = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="sal grosso")
    assert (sal_grosso.quantidade, sal_grosso.base) == (Decimal("15.0"), "g")

    pimenta = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="pimenta do reino")
    assert (pimenta.quantidade, pimenta.base) == (Decimal("7.5"), "g")

    leite = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="leite")
    assert (leite.quantidade, leite.base) == (Decimal("15"), "ml")

    leite_coco = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente="leite de coco")
    assert (leite_coco.quantidade, leite_coco.base) == (Decimal("15"), "ml")


def test_densidades_e_liquidos_reconhecem_plurais_sem_colisao():
    for ing, esperado in (
        ("amêndoas", (Decimal("6.0"), "g")),
        ("queijos", (Decimal("6.0"), "g")),
        ("farinhas", (Decimal("7.5"), "g")),
        ("pimentas", (Decimal("7.5"), "g")),
        ("feijões", (Decimal("11.25"), "g")),
        ("óleos", (Decimal("15"), "ml")),
        ("azeites", (Decimal("15"), "ml")),
        ("sucos", (Decimal("15"), "ml")),
        ("vinhos", (Decimal("15"), "ml")),
        ("leites", (Decimal("15"), "ml")),
        ("doces de leite", (Decimal("12.0"), "g")),
        ("salsinha", (Decimal("3.0"), "g")),
        ("salsa", (Decimal("3.0"), "g")),
        ("pimentão", (Decimal("12.0"), "g")),
    ):
        conv = converter_medida_caseira("colher de sopa", Decimal("1"), ingrediente=ing)
        assert (conv.quantidade, conv.base) == esperado, ing
