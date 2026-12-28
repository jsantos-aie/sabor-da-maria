"""Leitura da planilha e custo de uma quantidade. Os casos vêm da tabela do PRD, etapa 2."""

from decimal import Decimal

import pytest

from sabor.despensa import ErroPlanilha, Situacao, carregar
from sabor.unidades import ErroUnidade

# --- Leitura -------------------------------------------------------------------------------


def test_le_os_37_itens(despensa):
    assert len(despensa.itens) == 37


def test_item_guarda_estoque_e_custo_na_unidade_base(despensa):
    frango = despensa.item("Peito de frango")
    assert frango.base == "g"
    assert frango.estoque == Decimal("2000")
    assert frango.comprado == Decimal("2000")
    assert frango.preco_total == Decimal("28")
    assert frango.custo_unitario == Decimal("0.014")


def test_nada_em_float(despensa):
    for item in despensa.itens:
        for valor in (item.estoque, item.comprado, item.preco_total, item.custo_unitario):
            assert type(valor) is Decimal, item.nome


# --- Custo: tabela do PRD --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ingrediente", "quantidade", "unidade", "esperado"),
    [
        ("peito de frango", "200", "g", "2.80"),
        ("ovo", "1", "un", "0.80"),
        ("alcaparras", "30", "g", "1.23"),  # "balde 2kg", R$ 82,00
        ("azeite", "100", "ml", "6.20"),  # "un 500ml", R$ 30,99
    ],
)
def test_custo_da_tabela_do_prd(despensa, ingrediente, quantidade, unidade, esperado):
    custo = despensa.custo(ingrediente, Decimal(quantidade), unidade)
    assert custo.situacao is Situacao.CALCULADO
    assert type(custo.valor) is Decimal
    assert custo.valor == Decimal(esperado)
    assert custo.valor.as_tuple().exponent == -2  # sempre em centavos


def test_cobertura_de_chocolate_nao_tem_custo_por_grama(despensa):
    # Comprada como "un", R$ 79,90. Ninguém sabe quanto pesa a unidade.
    custo = despensa.custo("cobertura de chocolate", Decimal("50"), "g")
    assert custo.situacao is Situacao.SEM_CUSTO_NESSA_UNIDADE
    assert custo.valor is None
    assert custo.ingrediente == "Cobertura de chocolate"
    assert "peso" in custo.motivo
    assert "Cobertura de chocolate" in custo.falta_saber


def test_ingrediente_que_nao_existe_nao_vira_zero(despensa):
    custo = despensa.custo("trufa negra", Decimal("10"), "g")
    assert custo.situacao is Situacao.NAO_ENCONTRADO
    assert custo.valor is None
    assert custo.ingrediente is None
    assert "trufa negra" in custo.motivo


# --- Custo: outros casos ---------------------------------------------------------------------


def test_quantidade_em_outra_unidade_da_mesma_grandeza(despensa):
    assert despensa.custo("frango", Decimal("0.2"), "kg").valor == Decimal("2.80")
    assert despensa.custo("leite integral", Decimal("250"), "ml").valor == Decimal("1.25")


def test_o_valor_exato_fica_guardado_para_somas(despensa):
    custo = despensa.custo("azeite", Decimal("100"), "ml")
    assert custo.valor_exato == Decimal("6.198")
    assert custo.valor == Decimal("6.20")


def test_nome_ambiguo_devolve_os_candidatos_sem_escolher(despensa):
    custo = despensa.custo("feijão", Decimal("100"), "g")
    assert custo.situacao is Situacao.AMBIGUO
    assert custo.valor is None
    assert set(custo.candidatos) == {"Feijão carioquinha", "Feijão preto"}


def test_nome_exato_ganha_de_nome_parecido(despensa):
    assert despensa.custo("sal", Decimal("10"), "g").ingrediente == "Sal"


def test_busca_ignora_acento_maiuscula_e_plural(despensa):
    assert despensa.custo("ACUCAR", Decimal("100"), "g").ingrediente == "Açúcar"
    assert despensa.custo("ovos", Decimal("2"), "un").valor == Decimal("1.60")
    assert despensa.custo("tomates", Decimal("100"), "g").ingrediente == "Tomate"


def test_item_por_peso_nao_tem_custo_por_unidade(despensa):
    # "1 cebola": a planilha tem cebola em kg e não diz quanto pesa uma.
    custo = despensa.custo("cebola", Decimal("1"), "un")
    assert custo.situacao is Situacao.SEM_CUSTO_NESSA_UNIDADE
    assert custo.valor is None
    assert "Cebola" in custo.falta_saber


def test_peso_e_volume_nao_se_convertem(despensa):
    custo = despensa.custo("farinha de trigo", Decimal("100"), "ml")
    assert custo.situacao is Situacao.SEM_CUSTO_NESSA_UNIDADE
    assert custo.valor is None


def test_unidade_desconhecida_no_pedido_e_erro(despensa):
    with pytest.raises(ErroUnidade) as erro:
        despensa.custo("couve", Decimal("1"), "maço")
    assert erro.value.unidade == "maço"


@pytest.mark.parametrize("quantidade", ["0", "-1"])
def test_quantidade_precisa_ser_positiva(despensa, quantidade):
    with pytest.raises(ValueError):
        despensa.custo("frango", Decimal(quantidade), "g")


# --- Planilha com defeito --------------------------------------------------------------------


def test_item_so_na_aba_despensa_e_erro_com_o_nome(criar_planilha):
    caminho = criar_planilha(
        estoque=[("Arroz", 5, "kg"), ("Quiabo", 1, "kg")],
        precos=[("Arroz", 5, "kg", 24.9)],
    )
    with pytest.raises(ErroPlanilha, match="Quiabo"):
        carregar(caminho)


def test_item_so_na_aba_precos_e_erro_com_o_nome(criar_planilha):
    caminho = criar_planilha(
        estoque=[("Arroz", 5, "kg")],
        precos=[("Arroz", 5, "kg", 24.9), ("Jiló", 1, "kg", 7)],
    )
    with pytest.raises(ErroPlanilha, match="Jiló"):
        carregar(caminho)


def test_unidade_desconhecida_na_planilha_diz_a_unidade_e_o_item(criar_planilha):
    caminho = criar_planilha(
        estoque=[("Couve", 2, "maço")],
        precos=[("Couve", 2, "maço", 6)],
    )
    with pytest.raises(ErroUnidade) as erro:
        carregar(caminho)
    assert erro.value.unidade == "maço"
    assert "Couve" in str(erro.value)


def test_estoque_e_preco_em_grandezas_diferentes_e_erro(criar_planilha):
    caminho = criar_planilha(
        estoque=[("Leite", 2, "L")],
        precos=[("Leite", 2, "kg", 10)],
    )
    with pytest.raises(ErroPlanilha, match="Leite"):
        carregar(caminho)


@pytest.mark.parametrize(
    "precos",
    [
        [("Arroz", 5, "kg", None)],  # sem preço
        [("Arroz", 5, "kg", 0)],  # preço zero
        [("Arroz", 0, "kg", 24.9)],  # quantidade comprada zero
        [("Arroz", 5, "kg", -1)],  # preço negativo
    ],
)
def test_preco_ou_quantidade_invalidos_sao_erro(criar_planilha, precos):
    caminho = criar_planilha(estoque=[("Arroz", 5, "kg")], precos=precos)
    with pytest.raises(ErroPlanilha, match="Arroz"):
        carregar(caminho)


def test_item_repetido_e_erro(criar_planilha):
    caminho = criar_planilha(
        estoque=[("Arroz", 5, "kg"), ("Arroz", 1, "kg")],
        precos=[("Arroz", 5, "kg", 24.9)],
    )
    with pytest.raises(ErroPlanilha, match="Arroz"):
        carregar(caminho)


def test_item_repetido_diferindo_por_maiuscula_ou_acento_e_erro(criar_planilha):
    caminho = criar_planilha(
        estoque=[("Arroz", 5, "kg"), ("arroz", 1, "kg")],
        precos=[("Arroz", 5, "kg", 24.9), ("arroz", 1, "kg", 5.0)],
    )
    with pytest.raises(ErroPlanilha, match="arroz"):
        carregar(caminho)

    caminho_acento = criar_planilha(
        estoque=[("Feijão", 1, "kg"), ("Feijao", 1, "kg")],
        precos=[("Feijão", 1, "kg", 8.0), ("Feijao", 1, "kg", 8.0)],
    )
    with pytest.raises(ErroPlanilha, match="Feijao"):
        carregar(caminho_acento)


def test_busca_reconhece_plurais_irregulares_em_portugues(criar_planilha):
    caminho = criar_planilha(
        estoque=[
            ("Limão", 1, "kg"),
            ("Pão francês", 10, "un"),
            ("Atum", 500, "g"),
            ("Sal refinado", 1, "kg"),
            ("Pastel", 10, "un"),
            ("Feijão carioca", 1, "kg"),
            ("Salsinha", 100, "g"),
            ("Pimentão", 500, "g"),
        ],
        precos=[
            ("Limão", 1, "kg", 8.0),
            ("Pão francês", 10, "un", 10.0),
            ("Atum", 500, "g", 25.0),
            ("Sal refinado", 1, "kg", 4.0),
            ("Pastel", 10, "un", 15.0),
            ("Feijão carioca", 1, "kg", 9.0),
            ("Salsinha", 100, "g", 5.0),
            ("Pimentão", 500, "g", 7.0),
        ],
    )
    d = carregar(caminho)
    assert [i.nome for i in d.procurar("limões")] == ["Limão"]
    assert [i.nome for i in d.procurar("pães")] == ["Pão francês"]
    assert [i.nome for i in d.procurar("atuns")] == ["Atum"]
    assert [i.nome for i in d.procurar("sais")] == ["Sal refinado"]
    assert [i.nome for i in d.procurar("pastéis")] == ["Pastel"]
    assert [i.nome for i in d.procurar("feijões")] == ["Feijão carioca"]
    assert [i.nome for i in d.procurar("sal")] == ["Sal refinado"]
    assert d.procurar("pimenta") == ()


def test_aba_faltando_e_erro(tmp_path):
    from openpyxl import Workbook

    pasta = Workbook()
    pasta.active.title = "Despensa"
    caminho = tmp_path / "so_uma_aba.xlsx"
    pasta.save(caminho)
    with pytest.raises(ErroPlanilha, match="Precos"):
        carregar(caminho)


# --- Peso da unidade informado na conversa (R2, depois da pergunta) ---------------------------


def test_com_o_peso_da_unidade_a_cobertura_passa_a_ter_custo_por_grama(despensa):
    # Ela respondeu: "a cobertura tem 1 kg". R$ 79,90 ÷ 1000 g × 50 g = R$ 3,995.
    custo = despensa.custo("cobertura de chocolate", Decimal("50"), "g", peso_da_unidade=Decimal("1000"))
    assert custo.situacao is Situacao.CALCULADO
    assert custo.valor_exato == Decimal("3.995")
    assert custo.valor == Decimal("4.00")
    assert custo.peso_da_unidade == Decimal("1000")


def test_com_o_peso_da_unidade_um_item_por_peso_passa_a_ter_custo_por_unidade(despensa):
    # "1 cebola de 150 g": cebola custa R$ 4,00 o kg.
    custo = despensa.custo("cebola", Decimal("2"), "un", peso_da_unidade=Decimal("150"))
    assert custo.situacao is Situacao.CALCULADO
    assert custo.valor == Decimal("1.20")
    assert custo.quantidade_na_base == Decimal("300")


def test_peso_da_unidade_nao_resolve_volume(despensa):
    custo = despensa.custo("cobertura de chocolate", Decimal("50"), "ml", peso_da_unidade=Decimal("1000"))
    assert custo.situacao is Situacao.SEM_CUSTO_NESSA_UNIDADE
    assert custo.valor is None


def test_peso_da_unidade_e_ignorado_quando_nao_precisa(despensa):
    custo = despensa.custo("frango", Decimal("200"), "g", peso_da_unidade=Decimal("999"))
    assert custo.valor == Decimal("2.80")
    assert custo.peso_da_unidade is None


@pytest.mark.parametrize("peso", ["0", "-5"])
def test_peso_da_unidade_precisa_ser_positivo(despensa, peso):
    with pytest.raises(ValueError):
        despensa.custo("cobertura de chocolate", Decimal("50"), "g", peso_da_unidade=Decimal(peso))
