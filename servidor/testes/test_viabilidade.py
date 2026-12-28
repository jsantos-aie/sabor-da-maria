"""Regras da Etapa 3: registrar respostas, registrar peso de unidade e avaliar viabilidade."""

import pytest

from sabor.viabilidade import (
    avaliar_receita,
    registrar_peso_de_unidade,
    registrar_resposta_cozinha,
)

from conftest import PLANILHA_REAL, tem_numero as _tem_numero


# --- Critérios do PRD (Etapa 3) ------------------------------------------------------------


def test_receita_com_forno_nao_perguntado_volta_com_pergunta(tmp_path):
    banco = tmp_path / "sabor.db"
    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango assado com batata",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"},
            {"ingrediente": "batata", "quantidade": 500, "unidade": "g"},
        ],
        exigencias=["forno"],
    )
    assert resposta["situacao"] == "falta_informacao"
    assert any("forno" in p.lower() for p in resposta["falta_perguntar"])
    assert "forno" in [e.lower() for e in resposta["exigencias_nao_perguntadas"]]
    assert not _tem_numero(resposta)


def test_nao_tenho_forno_recusa_receita_com_motivo_e_frase(tmp_path):
    banco = tmp_path / "sabor.db"
    reg = registrar_resposta_cozinha(
        banco,
        categoria="equipamento",
        item="Forno",
        status="nao",
        frase_original="Não tenho forno, só fogão de 4 bocas.",
    )
    assert reg["situacao"] == "registrado"
    assert not _tem_numero(reg)

    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango assado com batata",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"},
            {"ingrediente": "batata", "quantidade": 500, "unidade": "g"},
        ],
        exigencias=["forno"],
    )
    assert resposta["situacao"] == "inviavel"
    assert "Não tenho forno, só fogão de 4 bocas." in resposta["motivo"]
    assert resposta["impedimentos"][0]["item"] == "Forno"
    assert not _tem_numero(resposta)


def test_exigencias_vazias_recusa_e_pede_lista(tmp_path):
    banco = tmp_path / "sabor.db"
    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Arroz simples",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "arroz branco", "quantidade": 300, "unidade": "g"}],
        exigencias=[],
    )
    assert resposta["situacao"] == "erro_no_pedido"
    assert "exigências" in resposta["motivo"].lower()
    assert not _tem_numero(resposta)


# --- Ressalvas (PRD §7.3) ------------------------------------------------------------------


def test_ressalva_exige_confirmacao_por_prato_antes_de_ficar_viavel(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(
        banco,
        categoria="equipamento",
        item="Forno",
        status="com_ressalva",
        frase_original="Tenho forno, mas às vezes apaga.",
    )

    primeira = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango assado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["forno"],
    )
    assert primeira["situacao"] == "precisa_confirmar_ressalva"
    assert primeira["ressalvas"][0]["frase_original"] == "Tenho forno, mas às vezes apaga."
    assert any("forno" in p.lower() for p in primeira["falta_perguntar"])
    assert not _tem_numero(primeira)

    confirmada = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango assado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["forno"],
        ressalvas_confirmadas=["forno"],
    )
    assert confirmada["situacao"] == "viavel"
    assert any("Tenho forno, mas às vezes apaga." in a for a in confirmada["avisos"])
    assert not _tem_numero(confirmada)


def test_confirmar_ressalva_nao_derruba_nao_nem_nao_perguntado(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "forno", "nao", "Não tenho forno.")

    r1 = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Lasanha",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["forno"],
        ressalvas_confirmadas=["forno"],
    )
    assert r1["situacao"] == "inviavel"

    r2 = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Panqueca",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "farinha de trigo", "quantidade": 200, "unidade": "g"}],
        exigencias=["batedeira"],
        ressalvas_confirmadas=["batedeira"],
    )
    assert r2["situacao"] == "falta_informacao"


# --- Porções (PRD §7.4) --------------------------------------------------------------------


def test_porcoes_padrao_da_receita_e_ajuste_de_delivery(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão de 4 bocas.")

    padrao = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Arroz soltinho",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "arroz branco", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert padrao["situacao"] == "viavel"
    assert padrao["porcoes"] == "4"
    assert "receita" in padrao["origem_porcoes"].lower()

    ajustada = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Arroz soltinho",
        porcoes_receita=4,
        porcoes_delivery=6,
        ingredientes=[{"ingrediente": "arroz branco", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert ajustada["situacao"] == "viavel"
    assert ajustada["porcoes"] == "6"
    assert "4" in ajustada["origem_porcoes"]
    assert "delivery" in ajustada["origem_porcoes"].lower()
    assert not _tem_numero(ajustada)


# --- Ingredientes, estoque e peso persistido -----------------------------------------------


def test_estoque_suficiente_parcial_e_ausente(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Strogonoff gigante",
        porcoes_receita=10,
        ingredientes=[
            {"ingrediente": "cebola", "quantidade": 200, "unidade": "g"},  # tem 1000 g
            {"ingrediente": "peito de frango", "quantidade": 3, "unidade": "kg"},  # tem 2000 g
            {"ingrediente": "creme de leite", "quantidade": 400, "unidade": "g"},  # não existe
        ],
        exigencias=["fogão"],
    )
    assert resposta["situacao"] == "viavel"
    tem_nomes = [i["ingrediente"] for i in resposta["tem_na_despensa"]]
    assert "Cebola" in tem_nomes
    assert "Peito de frango" in tem_nomes

    falta_por_nome = {i["ingrediente"]: i for i in resposta["falta_comprar"]}
    assert "Peito de frango" in falta_por_nome
    assert falta_por_nome["Peito de frango"]["quantidade"] == "1000 g"
    assert "creme de leite" in falta_por_nome
    assert falta_por_nome["creme de leite"]["quantidade"] == "400 g"
    assert not _tem_numero(resposta)


def test_ingrediente_repetido_na_receita_soma_antes_de_comparar_estoque(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango em duas etapas",
        porcoes_receita=6,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 1.2, "unidade": "kg"},
            {"ingrediente": "frango", "quantidade": 1.3, "unidade": "kg"},
        ],
        exigencias=["fogão"],
    )
    assert resposta["situacao"] == "viavel"
    assert resposta["falta_comprar"][0]["ingrediente"] == "Peito de frango"
    assert resposta["falta_comprar"][0]["quantidade"] == "500 g"


def test_ambiguo_e_sem_peso_geram_falta_informacao_e_peso_salvo_resolve(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    r1 = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Sobremesa com feijão",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "feijão", "quantidade": 200, "unidade": "g"},
            {"ingrediente": "cobertura de chocolate", "quantidade": 50, "unidade": "g"},
        ],
        exigencias=["fogão"],
    )
    assert r1["situacao"] == "falta_informacao"
    assert len(r1["pendencias_ingredientes"]) == 2
    assert any("feijão" in p.lower() for p in r1["falta_perguntar"])
    assert any("cobertura" in p.lower() for p in r1["falta_perguntar"])

    reg_peso = registrar_peso_de_unidade(
        PLANILHA_REAL,
        banco,
        ingrediente="cobertura de chocolate",
        peso=1,
        unidade="kg",
        frase_original="A embalagem tem 1 kg.",
    )
    assert reg_peso["situacao"] == "registrado"
    assert reg_peso["ingrediente"] == "Cobertura de chocolate"
    assert reg_peso["peso_da_unidade"] == "1000 g"
    assert not _tem_numero(reg_peso)

    r2 = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Brigadeiro",
        porcoes_receita=10,
        ingredientes=[
            {"ingrediente": "cobertura de chocolate", "quantidade": 50, "unidade": "g"},
        ],
        exigencias=["fogão"],
    )
    assert r2["situacao"] == "viavel"
    assert r2["tem_na_despensa"][0]["ingrediente"] == "Cobertura de chocolate"
    assert r2["tem_na_despensa"][0]["precisa"] == "50 g"
    assert r2["tem_na_despensa"][0]["em_estoque"] == "1000 g"
    assert any("1000 g" in a for a in r2["avisos"])
    assert not _tem_numero(r2)


@pytest.mark.parametrize(
    ("ingrediente", "peso", "unidade", "frase", "situacao"),
    [
        ("cobertura de chocolate", 500, "ml", "Tem 500 ml.", "erro_no_pedido"),
        ("cobertura de chocolate", 0, "g", "Não sei.", "erro_no_pedido"),
        ("feijão", 1, "kg", "Tem 1 kg.", "ambiguo"),
        ("trufa negra", 100, "g", "Tem 100 g.", "nao_encontrado"),
        ("cobertura de chocolate", 1, "kg", "  ", "erro_no_pedido"),
    ],
)
def test_registrar_peso_de_unidade_valida_entradas(tmp_path, ingrediente, peso, unidade, frase, situacao):
    banco = tmp_path / "sabor.db"
    resposta = registrar_peso_de_unidade(PLANILHA_REAL, banco, ingrediente, peso, unidade, frase)
    assert resposta["situacao"] == situacao
    assert not _tem_numero(resposta)


def test_registrar_resposta_invalida_vira_erro_no_pedido(tmp_path):
    banco = tmp_path / "sabor.db"
    resposta = registrar_resposta_cozinha(banco, "outro", "forno", "sim", "Tenho.")
    assert resposta["situacao"] == "erro_no_pedido"
    assert not _tem_numero(resposta)


@pytest.mark.parametrize(
    "ingredientes",
    [
        [
            {"ingrediente": "cobertura de chocolate", "quantidade": 1, "unidade": "un"},
            {"ingrediente": "cobertura de chocolate", "quantidade": 200, "unidade": "g"},
        ],
        [
            {"ingrediente": "cobertura de chocolate", "quantidade": 200, "unidade": "g"},
            {"ingrediente": "cobertura de chocolate", "quantidade": 1, "unidade": "un"},
        ],
    ],
)
def test_mesmo_item_por_unidade_misturando_un_e_g_converte_antes_de_somar(tmp_path, ingredientes):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    registrar_peso_de_unidade(PLANILHA_REAL, banco, "cobertura de chocolate", 1, "kg", "Tem 1 kg.")

    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Torta de chocolate",
        porcoes_receita=8,
        ingredientes=ingredientes,
        exigencias=["fogão"],
    )
    assert resposta["situacao"] == "viavel"
    assert resposta["tem_na_despensa"][0]["ingrediente"] == "Cobertura de chocolate"
    assert resposta["tem_na_despensa"][0]["precisa"] == "1200 g"
    assert resposta["tem_na_despensa"][0]["em_estoque"] == "1000 g"
    assert resposta["falta_comprar"][0]["ingrediente"] == "Cobertura de chocolate"
    assert resposta["falta_comprar"][0]["quantidade"] == "200 g"
    assert not _tem_numero(resposta)


def test_mesmo_item_por_peso_misturando_g_e_un_soma_em_gramas(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    registrar_peso_de_unidade(PLANILHA_REAL, banco, "cebola", 150, "g", "Cada cebola pesa 150 g.")

    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Refogado especial",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "cebola", "quantidade": 200, "unidade": "g"},
            {"ingrediente": "cebola", "quantidade": 2, "unidade": "un"},
        ],
        exigencias=["fogão"],
    )
    assert resposta["situacao"] == "viavel"
    assert resposta["tem_na_despensa"][0]["ingrediente"] == "Cebola"
    assert resposta["tem_na_despensa"][0]["precisa"] == "500 g"
    assert resposta["tem_na_despensa"][0]["em_estoque"] == "1000 g"
    assert resposta["falta_comprar"] == []
    assert not _tem_numero(resposta)


def test_ingrediente_ausente_repetido_e_somado_em_falta_comprar(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Molho branco especial",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"},
            {"ingrediente": "Creme de Leite", "quantidade": 100, "unidade": "g"},
            {"ingrediente": "creme de leite", "quantidade": 100, "unidade": "ml"},
        ],
        exigencias=["fogão"],
    )
    assert resposta["situacao"] == "viavel"
    faltantes = resposta["falta_comprar"]
    assert len(faltantes) == 2
    assert {f["quantidade"] for f in faltantes} == {"300 g", "100 ml"}
    assert not _tem_numero(resposta)


def test_registrar_peso_de_unidade_recusa_item_de_volume(tmp_path):
    banco = tmp_path / "sabor.db"
    resposta = registrar_peso_de_unidade(
        PLANILHA_REAL,
        banco,
        ingrediente="leite integral",
        peso=1,
        unidade="kg",
        frase_original="A caixa tem 1 kg.",
    )
    assert resposta["situacao"] == "erro_no_pedido"
    assert "volume" in resposta["motivo"].lower()
    assert not _tem_numero(resposta)


def test_analisar_receita_retorna_decimais_exatos_e_respeita_reservas(tmp_path):
    from decimal import Decimal

    from sabor.viabilidade import analisar_receita

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    analise = analisar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango desfiado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão"],
        reservas_por_item={"Peito de frango": Decimal("1700")},
    )
    assert analise.situacao == "viavel"
    assert analise.porcoes_efetivas == Decimal("4")
    assert len(analise.na_despensa) == 1
    item = analise.na_despensa[0]
    assert item.ingrediente == "Peito de frango"
    assert item.em_estoque == Decimal("300")
    assert item.precisa == Decimal("500")
    assert item.usar_da_despensa == Decimal("300")
    assert item.usar_na_base_item == Decimal("300")
    assert len(analise.falta_comprar) == 1
    assert analise.falta_comprar[0].ingrediente == "Peito de frango"
    assert analise.falta_comprar[0].quantidade == Decimal("200")
    assert analise.falta_comprar[0].base == "g"


def test_avaliar_receita_valida_e_exibe_url_receita(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    ok = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Arroz soltinho",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "arroz branco", "quantidade": 300, "unidade": "g"}],
        exigencias=["fogão"],
        url_receita="https://exemplo.com/arroz",
    )
    assert ok["situacao"] == "viavel"
    assert ok["url_receita"] == "https://exemplo.com/arroz"
    assert not _tem_numero(ok)

    sem_url = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Arroz simples",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "arroz branco", "quantidade": 300, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert "url_receita" not in sem_url

    for ruim in ("tudogostoso.com.br", "ftp://exemplo.com/a", "texto solto", "https://exemplo.com/a b"):
        erro = avaliar_receita(
            PLANILHA_REAL,
            banco,
            nome_prato="Arroz inválido",
            porcoes_receita=4,
            ingredientes=[{"ingrediente": "arroz branco", "quantidade": 300, "unidade": "g"}],
            exigencias=["fogão"],
            url_receita=ruim,
        )
        assert erro["situacao"] == "erro_no_pedido", ruim
        assert not _tem_numero(erro)


def test_avaliar_receita_converte_medidas_caseiras_e_a_gosto(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Massa caseira",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "farinha de trigo", "quantidade": 2, "unidade": "xícara"},
            {"ingrediente": "óleo de soja", "quantidade": 2, "unidade": "colher de sopa"},
            {"ingrediente": "alho", "quantidade": 2, "unidade": "dente"},
            {"ingrediente": "sal", "quantidade": 0, "unidade": "a gosto"},
        ],
        exigencias=["fogão"],
    )
    assert resposta["situacao"] == "viavel"
    despensa = {item["ingrediente"]: item["precisa"] for item in resposta["tem_na_despensa"]}
    assert despensa["Farinha de trigo"] == "240 g"
    assert despensa["Óleo de soja"] == "30 ml"
    assert despensa["Alho"] == "10 g"
    assert despensa["Sal"] == "3 g"
    assert len(resposta["conversoes_medidas"]) == 4
    assert not _tem_numero(resposta)


def test_avaliar_receita_expoe_cozinha_ja_registrada_quando_falta_exigencia(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    registrar_resposta_cozinha(banco, "preferencia", "fritura", "nao", "Não gosto de fritura.")

    resposta = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango assado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão", "forno"],
    )
    assert resposta["situacao"] == "falta_informacao"
    assert resposta["exigencias_nao_perguntadas"] == ["forno"]
    assert resposta["cozinha_ja_registrada"] == [
        {"item": "fogão", "categoria": "equipamento", "status": "sim"}
    ]
    assert not _tem_numero(resposta)


def test_avaliar_receita_expoe_saldo_disponivel_atualizado(tmp_path):
    from sabor.cardapio import aceitar_prato

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    inicial = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango cremoso",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert inicial["saldo_disponivel"] == "R$ 80,00"
    assert not _tem_numero(inicial)

    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango cremoso",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "creme de leite",
                "quantidade_pacote": 500,
                "unidade": "g",
                "preco_pacote": 10.00,
            }
        ],
    )

    depois = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Outro prato",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "batata", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert depois["saldo_disponivel"] == "R$ 70,00"
    assert not _tem_numero(depois)


def test_registrar_resposta_rastreia_mudanca_de_status(tmp_path):
    banco = tmp_path / "sabor.db"
    primeira = registrar_resposta_cozinha(banco, "equipamento", "forno", "nao", "Não tenho forno.")
    assert "status_anterior" not in primeira
    assert "frase_anterior" not in primeira

    mudou = registrar_resposta_cozinha(banco, "equipamento", "forno", "sim", "Comprei um forno.")
    assert mudou["status"] == "sim"
    assert mudou["status_anterior"] == "nao"
    assert mudou["frase_anterior"] == "Não tenho forno."
    assert not _tem_numero(mudou)

    repetiu = registrar_resposta_cozinha(banco, "equipamento", "forno", "sim", "Tenho forno mesmo.")
    assert "status_anterior" not in repetiu
    assert "frase_anterior" not in repetiu


def test_avaliar_receita_infere_exigencias_inequivocas_do_nome_do_prato(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    registrar_resposta_cozinha(banco, "equipamento", "panela", "sim", "Tenho panela.")
    registrar_resposta_cozinha(banco, "equipamento", "frigideira", "sim", "Tenho frigideira.")
    registrar_resposta_cozinha(banco, "operacao", "energia", "sim", "Tenho energia.")

    # Lasanha sem listar forno -> cobra forno mesmo assim.
    lasanha = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Lasanha de carne",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "carne moída", "quantidade": 500, "unidade": "g"}],
        exigencias=["panela"],
    )
    assert lasanha["situacao"] == "falta_informacao"
    assert "forno" in lasanha["exigencias_nao_perguntadas"]

    # Outras pistas inequívocas.
    for nome, base_exig, esperada in (
        ("Frango assado com batata", ["fogão"], "forno"),
        ("Carne na pressão", ["fogão"], "panela de pressão"),
        ("Batata na air fryer", ["energia"], "air fryer"),
        ("Frango à milanesa", ["fogão"], "fritura"),
    ):
        resp = avaliar_receita(
            PLANILHA_REAL,
            banco,
            nome_prato=nome,
            porcoes_receita=4,
            ingredientes=[{"ingrediente": "batata", "quantidade": 500, "unidade": "g"}],
            exigencias=base_exig,
        )
        assert resp["situacao"] == "falta_informacao", nome
        assert esperada in resp["exigencias_nao_perguntadas"], (nome, resp)

    # Negação explícita no nome ("sem forno") não injeta forno.
    sem_forno = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Lasanha de frigideira sem forno",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "carne moída", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão", "frigideira"],
    )
    assert sem_forno["situacao"] == "viavel"

    # Quando o modelo já passou qualificador ("forno elétrico"), não duplica "forno".
    registrar_resposta_cozinha(banco, "equipamento", "forno elétrico", "sim", "Tenho forno elétrico.")
    qualificado = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango assado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["forno elétrico"],
    )
    assert qualificado["situacao"] == "viavel"

    # Se forno = nao, impede mesmo que o modelo omita "forno" de exigencias.
    registrar_resposta_cozinha(banco, "equipamento", "forno", "nao", "Não tenho forno.")
    lasanha_inviavel = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Lasanha de carne",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "carne moída", "quantidade": 500, "unidade": "g"}],
        exigencias=["panela"],
    )
    assert lasanha_inviavel["situacao"] == "inviavel"
    assert not _tem_numero(lasanha_inviavel)


def test_inferir_exigencias_nao_bloqueia_metodos_alternativos_sem_forno_ou_fritura(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "forno", "nao", "Não tenho forno.")
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    registrar_resposta_cozinha(banco, "equipamento", "panela", "sim", "Tenho panela.")
    registrar_resposta_cozinha(banco, "equipamento", "panela de pressão", "sim", "Tenho pressão.")
    registrar_resposta_cozinha(banco, "equipamento", "frigideira", "sim", "Tenho frigideira.")
    registrar_resposta_cozinha(banco, "equipamento", "air fryer", "sim", "Tenho air fryer.")
    registrar_resposta_cozinha(banco, "preferencia", "fritura", "nao", "Não gosto de fritura.")

    for nome, exigencias in (
        ("Carne assada na panela de pressão", ["fogão", "panela de pressão"]),
        ("Frango assado na panela", ["fogão", "panela"]),
        ("Lasanha de frigideira", ["fogão", "frigideira"]),
        ("Lasanha sem usar forno", ["fogão", "frigideira"]),
        ("Batata frita na air fryer", ["air fryer"]),
    ):
        resp = avaliar_receita(
            PLANILHA_REAL,
            banco,
            nome_prato=nome,
            porcoes_receita=4,
            ingredientes=[{"ingrediente": "batata", "quantidade": 500, "unidade": "g"}],
            exigencias=exigencias,
        )
        assert resp["situacao"] == "viavel", (nome, resp)


def test_sobra_extra_casa_plural_e_dizima_de_peso_nao_gera_falta_zero_g(tmp_path):
    from sabor.cardapio import aceitar_prato

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")

    # Compra "cogumelo" com sobra de 200 g; receita seguinte pede "cogumelos" -> aproveita sobra.
    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Molho base",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "cogumelo", "quantidade": 100, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {"ingrediente": "cogumelo", "quantidade_pacote": 300, "unidade": "g", "preco_pacote": 9.00}
        ],
    )
    segunda = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Massa com cogumelos",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "cogumelos", "quantidade": 150, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert segunda["situacao"] == "viavel"
    assert segunda["falta_comprar"] == []

    # Dízima periódica: cobertura 1 un = 300 g; prato 1 usa 200 g; prato 2 usa 100 g -> 0 faltantes.
    registrar_peso_de_unidade(PLANILHA_REAL, banco, "cobertura de chocolate", 300, "g", "Tem 300 g.")
    p1 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Bolo 1",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "cobertura de chocolate", "quantidade": 200, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert p1["situacao"] == "aceito"
    p2 = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Bolo 2",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "cobertura de chocolate", "quantidade": 100, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert p2["situacao"] == "viavel"
    assert p2["falta_comprar"] == []


def test_dupla_alocacao_extra_mesma_receita_com_plural_e_fifo_puro(tmp_path):
    from decimal import Decimal
    from sabor.cardapio import aceitar_prato
    from sabor.estado import Estado

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    estado = Estado(banco)
    with estado.transacao() as con:
        estado.adicionar_estoque_extra(con, "cogumelo", "g", Decimal("120"), Decimal("0.02"), "lote 1")
        estado.adicionar_estoque_extra(con, "cogumelo", "g", Decimal("80"), Decimal("0.04"), "lote 2")

    # Receita pede 150 g ("cogumelo") + 150 g ("cogumelos") = 300 g sobre 200 g disponíveis.
    avaliacao = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Risoto de cogumelos",
        porcoes_receita=2,
        ingredientes=[
            {"ingrediente": "cogumelo", "quantidade": 150, "unidade": "g"},
            {"ingrediente": "cogumelos", "quantidade": 150, "unidade": "g"},
        ],
        exigencias=["fogão"],
    )
    assert avaliacao["situacao"] == "viavel"
    assert avaliacao["falta_comprar"] == [
        {
            "ingrediente": "cogumelos",
            "quantidade": "100 g",
            "motivo": "Tem sobra de compra anterior, mas não o suficiente.",
        }
    ]

    aceite = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Risoto de cogumelos",
        porcoes_receita=2,
        ingredientes=[
            {"ingrediente": "cogumelo", "quantidade": 150, "unidade": "g"},
            {"ingrediente": "cogumelos", "quantidade": 150, "unidade": "g"},
        ],
        exigencias=["fogão"],
        compras=[
            {"ingrediente": "cogumelos", "quantidade_pacote": 100, "unidade": "g", "preco_pacote": 5.00}
        ],
    )
    assert aceite["situacao"] == "aceito"
    # CMV: (120*0,02 + 30*0,04) + (50*0,04) + 5,00 = 3,60 + 2,00 + 5,00 = R$ 10,60 -> R$ 5,30/porção
    assert aceite["custo_total_receita"] == "R$ 10,60"
    assert aceite["custo_por_porcao"] == "R$ 5,30"
    assert estado.estoque_extra_disponivel() == {}

    # Próximo prato não herda dívida negativa: precisa comprar tudo.
    proximo = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Molho funghi",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "cogumelo", "quantidade": 50, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert proximo["falta_comprar"][0]["quantidade"] == "50 g"


def test_sobra_extra_em_gramas_consumida_por_receita_em_unidades(tmp_path):
    from decimal import Decimal
    from sabor.cardapio import aceitar_prato
    from sabor.estado import Estado

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    registrar_peso_de_unidade(PLANILHA_REAL, banco, "cobertura de chocolate", 1000, "g", "A barra tem 1 kg.")

    # Prato 1 consome a 1 un da despensa + compra 1000 g por R$ 50,00 usando 200 g (sobra 800 g em 'g').
    p1 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Ganache",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "cobertura de chocolate", "quantidade": 1200, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "cobertura de chocolate",
                "quantidade_pacote": 1000,
                "unidade": "g",
                "preco_pacote": 50.00,
            }
        ],
    )
    assert p1["situacao"] == "aceito"
    assert Estado(banco).estoque_extra_disponivel()[("cobertura de chocolate", "g")].quantidade == Decimal("800")

    # Prato 2 pede 0,5 un (= 500 g) -> deve aproveitar a sobra em gramas e avisar o peso usado.
    p2_av = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Fondue",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "cobertura de chocolate", "quantidade": 0.5, "unidade": "un"}],
        exigencias=["fogão"],
    )
    assert p2_av["situacao"] == "viavel"
    assert p2_av["falta_comprar"] == []
    assert any("1000 g" in aviso for aviso in p2_av["avisos"])

    p2 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Fondue",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "cobertura de chocolate", "quantidade": 0.5, "unidade": "un"}],
        exigencias=["fogão"],
    )
    assert p2["situacao"] == "aceito"
    assert p2["custo_total_receita"] == "R$ 25,00"
    assert Estado(banco).estoque_extra_disponivel()[("cobertura de chocolate", "g")].quantidade == Decimal("300")


def test_lasanha_de_carne_de_panela_exige_forno_e_preferencia_nao_bloqueia_fisicamente(tmp_path):
    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    registrar_resposta_cozinha(banco, "equipamento", "panela", "sim", "Tenho panela.")
    registrar_resposta_cozinha(banco, "preferencia", "fritura", "nao", "Não gosto de fritura.")

    lasanha = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Lasanha de carne de panela",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "carne moída", "quantidade": 500, "unidade": "g"}],
        exigencias=["panela"],
    )
    assert lasanha["situacao"] == "falta_informacao"
    assert "forno" in lasanha["exigencias_nao_perguntadas"]

    ovo_sem_tecnica = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Ovo frito",
        porcoes_receita=1,
        ingredientes=[{"ingrediente": "ovos", "quantidade": 1, "unidade": "un"}],
        exigencias=["fogão"],
    )
    assert ovo_sem_tecnica["situacao"] == "falta_informacao"
    assert "fritura" in ovo_sem_tecnica["exigencias_nao_perguntadas"]

    registrar_resposta_cozinha(banco, "tecnica", "fritura", "sim", "Sei fritar ovo.")
    ovo_com_tecnica = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Ovo frito",
        porcoes_receita=1,
        ingredientes=[{"ingrediente": "ovos", "quantidade": 1, "unidade": "un"}],
        exigencias=["fogão"],
    )
    assert ovo_com_tecnica["situacao"] == "viavel"

