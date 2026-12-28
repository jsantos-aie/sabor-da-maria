"""Regras da Etapa 4: aceitar prato, reservar estoque, saldo de R$ 80,00, desfazer, CMV e preços."""

from decimal import Decimal

from sabor.cardapio import aceitar_prato, calcular_precos, definir_preco, desfazer_prato
from sabor.consulta import consultar
from sabor.estado import Estado
from sabor.viabilidade import avaliar_receita, registrar_resposta_cozinha

from conftest import PLANILHA_REAL, tem_numero as _tem_numero


def _preparar_fogao(banco):
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão de 4 bocas.")


def test_dois_pratos_nao_usam_o_mesmo_frango(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    p1 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango ensopado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 1500, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert p1["situacao"] == "aceito"
    assert p1["saldo_restante"] == "R$ 80,00"
    assert not _tem_numero(p1)

    # Sobram apenas 500 g dos 2000 g originais.
    p2_sem_compra = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Strogonoff de frango",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 1000, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert p2_sem_compra["situacao"] == "falta_informacao"
    assert p2_sem_compra["falta_comprar"][0]["ingrediente"] == "Peito de frango"
    assert p2_sem_compra["falta_comprar"][0]["quantidade"] == "500 g"
    assert not _tem_numero(p2_sem_compra)

    # Consultar despensa também mostra a reserva.
    info = consultar(PLANILHA_REAL, "peito de frango", banco=banco)["itens"][0]
    assert info["reservado"] == "1500 g"
    assert info["disponivel"] == "500 g"


def test_compra_acima_do_saldo_e_recusada_mostrando_quanto_falta(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    resposta = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Moqueca chique",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "camarão", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "camarão",
                "quantidade_pacote": 1,
                "unidade": "kg",
                "preco_pacote": 90.00,
            }
        ],
    )
    assert resposta["situacao"] == "saldo_insuficiente"
    assert resposta["saldo_disponivel"] == "R$ 80,00"
    assert resposta["custo_da_compra"] == "R$ 90,00"
    assert resposta["falta"] == "R$ 10,00"
    assert not _tem_numero(resposta)
    assert Estado(banco).listar_pratos_aceitos() == ()
    assert Estado(banco).saldo_disponivel() == Decimal("80.00")


def test_cmv_usa_fracao_usada_e_orcamento_desconta_pacote_inteiro(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    # Usa 250 g de um pacote de 500 g que custa R$ 10,00 -> orçamento -R$ 10,00, custo receita R$ 5,00.
    resposta = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Creme com creme de leite",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 250, "unidade": "g"}],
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
    assert resposta["situacao"] == "aceito"
    assert resposta["custo_compras"] == "R$ 10,00"
    assert resposta["saldo_restante"] == "R$ 70,00"
    assert resposta["custo_total_receita"] == "R$ 5,00"
    assert resposta["custo_por_porcao"] == "R$ 2,50"
    assert not _tem_numero(resposta)

    # A sobra (250 g) entra no estoque extra e pode ser usada por outro prato sem pagar de novo.
    p2 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Molho rosê",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert p2["situacao"] == "aceito"
    assert p2["custo_compras"] == "R$ 0,00"
    assert p2["saldo_restante"] == "R$ 70,00"
    assert p2["custo_total_receita"] == "R$ 4,00"
    assert p2["custo_por_porcao"] == "R$ 2,00"


def test_desfazer_sem_ter_comprado_devolve_estoque_sobra_e_saldo(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango cremoso",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 1000, "unidade": "g"},
            {"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"},
        ],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "creme de leite",
                "quantidade_pacote": 500,
                "unidade": "g",
                "preco_pacote": 12.00,
            }
        ],
    )
    assert Estado(banco).saldo_disponivel() == Decimal("68.00")

    desfeito = desfazer_prato(banco, "Frango cremoso", ja_comprou=False)
    assert desfeito["situacao"] == "desfeito"
    assert desfeito["ja_comprou"] == "nao"
    assert desfeito["saldo_disponivel"] == "R$ 80,00"
    assert not _tem_numero(desfeito)

    estado = Estado(banco)
    assert estado.reservas_ativas_despensa() == {}
    assert estado.estoque_extra_disponivel() == {}
    assert estado.saldo_disponivel() == Decimal("80.00")


def test_desfazer_quando_ja_comprou_mantem_gasto_e_guarda_pacote_inteiro_no_extra(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango cremoso",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 1000, "unidade": "g"},
            {"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"},
        ],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "creme de leite",
                "quantidade_pacote": 500,
                "unidade": "g",
                "preco_pacote": 12.00,
            }
        ],
    )

    desfeito = desfazer_prato(banco, "Frango cremoso", ja_comprou=True)
    assert desfeito["situacao"] == "desfeito"
    assert desfeito["ja_comprou"] == "sim"
    assert desfeito["saldo_disponivel"] == "R$ 68,00"
    assert not _tem_numero(desfeito)

    estado = Estado(banco)
    assert estado.reservas_ativas_despensa() == {}
    extras = estado.estoque_extra_disponivel()
    assert extras[("creme de leite", "g")].quantidade == Decimal("500")

    # Próximo prato enxerga os 500 g inteiros disponíveis sem comprar de novo.
    aval = avaliar_receita(
        PLANILHA_REAL,
        banco,
        nome_prato="Strogonoff",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 400, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert aval["situacao"] == "viavel"
    assert aval["falta_comprar"] == []


def test_desfazer_bloqueado_se_outro_prato_ja_reservou_a_sobra(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato A",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 300, "unidade": "g"}],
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
    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato B",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 150, "unidade": "g"}],
        exigencias=["fogão"],
    )

    bloqueado = desfazer_prato(banco, "Prato A", ja_comprou=False)
    assert bloqueado["situacao"] == "impedido_por_dependencia"
    assert "Prato B" in bloqueado["motivo"]
    assert not _tem_numero(bloqueado)


def test_aceitar_reconfere_exigencias_e_impede_forno_nao_perguntado_ou_ressalva(tmp_path):
    banco = tmp_path / "sabor.db"
    r1 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango assado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["forno"],
    )
    assert r1["situacao"] == "falta_informacao"
    assert Estado(banco).listar_pratos_aceitos() == ()

    registrar_resposta_cozinha(banco, "equipamento", "forno", "com_ressalva", "Às vezes apaga.")
    r2 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango assado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["forno"],
    )
    assert r2["situacao"] == "precisa_confirmar_ressalva"
    assert Estado(banco).listar_pratos_aceitos() == ()


def test_calcular_precos_so_para_prato_aceito_e_definir_preco_trava_prejuizo(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    antes = calcular_precos(banco, "Frango com batata")
    assert antes["situacao"] == "prato_nao_aceito"
    assert not _tem_numero(antes)

    # 1000 g frango (R$ 14,00) + 1000 g batata (R$ 6,00) = R$ 20,00 / 4 porções = R$ 5,00 cada.
    aceito = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango com batata",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 1000, "unidade": "g"},
            {"ingrediente": "batata", "quantidade": 1000, "unidade": "g"},
        ],
        exigencias=["fogão"],
    )
    assert aceito["situacao"] == "aceito"
    assert aceito["custo_por_porcao"] == "R$ 5,00"

    tabela = calcular_precos(banco, "Frango com batata")
    assert tabela["situacao"] == "calculado"
    assert tabela["custo_por_porcao"] == "R$ 5,00"
    assert tabela["preco_minimo"]["preco"] == "R$ 5,56"
    assert len(tabela["cenarios"]) == 3
    assert "gás" in tabela["aviso"].lower()
    assert "embalagem" in tabela["aviso"].lower()
    assert "tempo" in tabela["aviso"].lower()
    assert not _tem_numero(tabela)

    # Preço abaixo do mínimo é recusado por padrão.
    recusado = definir_preco(banco, "Frango com batata", 5.00)
    assert recusado["situacao"] == "preco_abaixo_do_minimo"
    assert recusado["prejuizo_por_porcao"] == "R$ 0,50"
    assert not _tem_numero(recusado)
    assert Estado(banco).buscar_prato_aceito("Frango com batata").preco_definido is None

    # Com confirmação explícita, salva com aviso de prejuízo.
    com_prejuizo = definir_preco(banco, "Frango com batata", 5.00, confirmar_prejuizo=True)
    assert com_prejuizo["situacao"] == "definido"
    assert com_prejuizo["prejuizo_por_porcao"] == "R$ 0,50"
    assert not _tem_numero(com_prejuizo)

    # Preço acima do mínimo atualiza com lucro e margem.
    valido = definir_preco(banco, "Frango com batata", 10.00)
    assert valido["situacao"] == "definido"
    assert valido["preco"] == "R$ 10,00"
    assert valido["taxa_10_porcento"] == "R$ 1,00"
    assert valido["lucro"] == "R$ 4,00"
    assert valido["margem_liquida"] == "40%"
    assert not _tem_numero(valido)

    # Depois de desfazer, calcular_precos volta a recusar.
    desfazer_prato(banco, "Frango com batata")
    depois = calcular_precos(banco, "Frango com batata")
    assert depois["situacao"] == "prato_nao_aceito"


def test_aceitar_casa_compra_com_nome_curto_de_item_da_despensa(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango ensopado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 1500, "unidade": "g"}],
        exigencias=["fogão"],
    )

    # Passa "frango" em compras[] (nome curto que resolve para "Peito de frango").
    p2 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Strogonoff",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "frango", "quantidade": 1000, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "frango",
                "quantidade_pacote": 1,
                "unidade": "kg",
                "preco_pacote": 15.00,
            }
        ],
    )
    assert p2["situacao"] == "aceito"
    assert p2["custo_compras"] == "R$ 15,00"
    assert p2["saldo_restante"] == "R$ 65,00"
    assert not _tem_numero(p2)


def test_aceitar_converte_compra_em_unidade_para_gramas_com_peso_salvo(tmp_path):
    from sabor.viabilidade import registrar_peso_de_unidade

    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)
    registrar_peso_de_unidade(PLANILHA_REAL, banco, "cobertura de chocolate", 1, "kg", "Tem 1 kg.")

    resposta = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Bolo de chocolate gigante",
        porcoes_receita=10,
        ingredientes=[{"ingrediente": "cobertura de chocolate", "quantidade": 1200, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "cobertura de chocolate",
                "quantidade_pacote": 1,
                "unidade": "un",
                "preco_pacote": 80.00,
            }
        ],
    )
    assert resposta["situacao"] == "aceito"
    assert resposta["custo_compras"] == "R$ 80,00"
    assert resposta["saldo_restante"] == "R$ 0,00"
    extras = Estado(banco).estoque_extra_disponivel()
    assert extras[("cobertura de chocolate", "g")].quantidade == Decimal("800")
    assert not _tem_numero(resposta)


def test_calcular_precos_traz_detalhamento_por_ingrediente(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango cremoso",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 1000, "unidade": "g"},
            {"ingrediente": "creme de leite", "quantidade": 250, "unidade": "g"},
        ],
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
    tabela = calcular_precos(banco, "Frango cremoso")
    assert tabela["situacao"] == "calculado"
    assert "detalhamento_custo" in tabela
    detalhes = {d["ingrediente"].lower(): d for d in tabela["detalhamento_custo"]}
    assert detalhes["peito de frango"]["origem"] == "despensa"
    assert detalhes["peito de frango"]["subtotal"] == "R$ 14,00"
    assert detalhes["creme de leite"]["origem"] == "compra"
    assert detalhes["creme de leite"]["subtotal"] == "R$ 5,00"
    assert not _tem_numero(tabela)


def test_consultar_cardapio_lista_pratos_saldo_extras_e_cozinha(tmp_path):
    from sabor.cardapio import consultar_cardapio

    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango cremoso",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 1000, "unidade": "g"},
            {"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"},
        ],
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
    definir_preco(banco, "Frango cremoso", 10.00)

    cardapio = consultar_cardapio(banco)
    assert cardapio["situacao"] == "cardapio"
    assert cardapio["saldo_disponivel"] == "R$ 70,00"
    assert len(cardapio["pratos_aceitos"]) == 1
    p = cardapio["pratos_aceitos"][0]
    assert p["prato"] == "Frango cremoso"
    assert p["preco_definido"] == "R$ 10,00"
    assert p["lucro"] == "R$ 4,50"
    assert len(cardapio["estoque_extra"]) == 1
    assert cardapio["estoque_extra"][0]["disponivel"] == "300 g"
    assert len(cardapio["cozinha"]) == 1
    assert cardapio["cozinha"][0]["item"] == "fogão"
    assert not _tem_numero(cardapio)


def test_desfazer_sem_compras_marca_ja_comprou_nao_se_aplica(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Batata cozida",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "batata", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão"],
    )
    desfeito = desfazer_prato(banco, "Batata cozida", ja_comprou=True)
    assert desfeito["situacao"] == "desfeito"
    assert desfeito["ja_comprou"] == "nao_se_aplica"
    assert not _tem_numero(desfeito)


def test_aceitar_com_url_medidas_caseiras_e_preco_estimado(tmp_path):
    from sabor.cardapio import consultar_cardapio

    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)
    url = "https://exemplo.com/frango-ao-molho"

    aceito = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango ao molho",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"},
            {"ingrediente": "óleo de soja", "quantidade": 2, "unidade": "colher de sopa"},
            {"ingrediente": "sal", "quantidade": 0, "unidade": "a gosto"},
            {"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"},
        ],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "creme de leite",
                "quantidade_pacote": 200,
                "unidade": "g",
                "preco_pacote": 4.00,
                "estimativa": True,
            }
        ],
        url_receita=url,
    )
    assert aceito["situacao"] == "aceito"
    assert aceito["url_receita"] == url
    assert len(aceito["conversoes_medidas"]) == 2
    assert aceito["compras"][0]["origem_preco"] == "estimado pela web (confirmar no mercado)"
    assert "estimado" in aceito["aviso_estimativa"].lower()
    assert not _tem_numero(aceito)

    precos = calcular_precos(banco, "Frango ao molho")
    assert precos["url_receita"] == url
    assert "estimado" in precos["aviso_estimativa"].lower()
    det_compra = next(d for d in precos["detalhamento_custo"] if d["origem"] == "compra")
    assert "estimado" in det_compra["observacao"].lower()
    assert not _tem_numero(precos)

    cardapio = consultar_cardapio(banco)
    prato = cardapio["pratos_aceitos"][0]
    assert prato["url_receita"] == url
    assert prato["compras"][0]["origem_preco"] == "estimado pela web (confirmar no mercado)"
    assert "estimado" in prato["aviso_estimativa"].lower()
    assert not _tem_numero(cardapio)


def test_compra_nao_estimada_nao_exibe_aviso_estimativa(tmp_path):
    from sabor.cardapio import consultar_cardapio

    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceito = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango cremoso confirmado",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "creme de leite",
                "quantidade_pacote": 200,
                "unidade": "g",
                "preco_pacote": 4.00,
            }
        ],
    )
    assert aceito["situacao"] == "aceito"
    assert aceito["compras"][0]["origem_preco"] == "informado pela Dona Maria"
    assert "aviso_estimativa" not in aceito

    precos = calcular_precos(banco, "Frango cremoso confirmado")
    assert "aviso_estimativa" not in precos

    cardapio = consultar_cardapio(banco)
    prato = cardapio["pratos_aceitos"][0]
    assert prato["compras"][0]["origem_preco"] == "informado pela Dona Maria"
    assert "aviso_estimativa" not in prato


def test_consultar_cardapio_separa_cozinha_e_preferencias(tmp_path):
    from sabor.cardapio import consultar_cardapio

    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)
    registrar_resposta_cozinha(banco, "preferencia", "fritura", "nao", "Não gosto de fritura.")

    cardapio = consultar_cardapio(banco)
    assert [c["item"] for c in cardapio["cozinha"]] == ["fogão"]
    assert cardapio["preferencias"] == [
        {
            "item": "fritura",
            "status": "nao",
            "frase_original": "Não gosto de fritura.",
        }
    ]
    assert not _tem_numero(cardapio)


def test_aceitar_prato_carrega_planilha_e_estado_uma_unica_vez(tmp_path, monkeypatch):
    import sabor.cardapio as cardapio_mod
    import sabor.viabilidade as viab_mod
    from sabor.despensa import carregar as carregar_real
    from sabor.estado import Estado as EstadoReal

    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    chamadas_carregar = 0
    chamadas_estado = 0

    def carregar_contado(caminho):
        nonlocal chamadas_carregar
        chamadas_carregar += 1
        return carregar_real(caminho)

    def estado_contado(caminho):
        nonlocal chamadas_estado
        chamadas_estado += 1
        return EstadoReal(caminho)

    monkeypatch.setattr(cardapio_mod, "carregar", carregar_contado)
    monkeypatch.setattr(viab_mod, "carregar", carregar_contado)
    monkeypatch.setattr(cardapio_mod, "Estado", estado_contado)
    monkeypatch.setattr(viab_mod, "Estado", estado_contado)

    aceito = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango único",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert aceito["situacao"] == "aceito"
    assert chamadas_carregar == 1
    assert chamadas_estado == 1


def test_desfazer_segunda_compra_restaura_custo_exato_da_sobra_e_cmv_seguinte(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    # Prato A: compra 500 g por R$ 10,00 (R$ 0,02/g), usa 200 g, sobram 300 g @ R$ 0,02/g.
    p_a = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato A",
        porcoes_receita=2,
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
    assert p_a["situacao"] == "aceito"

    # Prato B: precisa de 400 g (consome 300 g da sobra de A + compra pacote de 300 g por R$ 12,00 = R$ 0,04/g).
    # Sobram 200 g do pacote de B @ R$ 0,04/g.
    p_b = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato B",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 400, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "creme de leite",
                "quantidade_pacote": 300,
                "unidade": "g",
                "preco_pacote": 12.00,
            }
        ],
    )
    assert p_b["situacao"] == "aceito"

    # Desfaz Prato B sem comprar: a sobra volta exatamente para 300 g @ R$ 0,02/g (nunca R$ 0,028/g).
    desf = desfazer_prato(banco, "Prato B", ja_comprou=False)
    assert desf["situacao"] == "desfeito"

    extra = Estado(banco).estoque_extra_disponivel()[("creme de leite", "g")]
    assert extra.quantidade == Decimal("300")
    assert extra.custo_unitario == Decimal("0.02")

    # Prato C usando os 300 g restantes precisa pagar exatamente R$ 6,00 (300 × 0,02).
    p_c = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato C",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 300, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert p_c["situacao"] == "aceito"
    assert p_c["custo_total_receita"] == "R$ 6,00"
    assert p_c["custo_por_porcao"] == "R$ 3,00"


def test_desfazer_prato_a_e_bloqueado_quando_prato_b_depende_do_lote_e_comprou_pacote_proprio(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    # Prato A: compra 500 g por R$ 10,00 (0,02/g), usa 300 g, deixa sobra de 200 g @ 0,02/g.
    p_a = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato A",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 300, "unidade": "g"}],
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
    assert p_a["situacao"] == "aceito"

    # Prato B: precisa de 300 g -> consome os 200 g de A + compra 500 g @ 0,04/g (sobra 400 g).
    p_b = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato B",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 300, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "creme de leite",
                "quantidade_pacote": 500,
                "unidade": "g",
                "preco_pacote": 20.00,
            }
        ],
    )
    assert p_b["situacao"] == "aceito"

    # Desfazer A agora precisa ser bloqueado porque B reservou o lote FIFO de A.
    bloqueio = desfazer_prato(banco, "Prato A", ja_comprou=False)
    assert bloqueio["situacao"] == "impedido_por_dependencia"
    assert "Prato B" in bloqueio["motivo"]

    # Desfazer B primeiro é permitido e restaura intacta a sobra de A (200 g @ 0,02/g).
    desf_b = desfazer_prato(banco, "Prato B", ja_comprou=False)
    assert desf_b["situacao"] == "desfeito"
    extra = Estado(banco).estoque_extra_disponivel()[("creme de leite", "g")]
    assert extra.quantidade == Decimal("200")
    assert extra.custo_unitario == Decimal("0.02")


def test_definir_preco_com_prejuizo_menor_que_um_centavo_nao_exibe_zero_negativo(tmp_path):
    from sabor.cardapio import consultar_cardapio

    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)
    # 2 porções custando 18,02 -> CMV = 9,01; preço mínimo (ROUND_CEILING) = 10,02.
    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato Preciso",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 100, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {
                "ingrediente": "creme de leite",
                "quantidade_pacote": 100,
                "unidade": "g",
                "preco_pacote": 18.02,
            }
        ],
    )

    recusado = definir_preco(banco, "Prato Preciso", 10.01, confirmar_prejuizo=False)
    assert recusado["situacao"] == "preco_abaixo_do_minimo"
    assert recusado["prejuizo_por_porcao"] == "R$ 0,01"
    assert "R$ 0,00" not in recusado["falta_perguntar"]
    assert not _tem_numero(recusado)

    confirmado = definir_preco(banco, "Prato Preciso", 10.01, confirmar_prejuizo=True)
    assert confirmado["situacao"] == "definido"
    assert confirmado["prejuizo_por_porcao"] == "R$ 0,01"
    assert "aviso" in confirmado
    assert "lucro" not in confirmado
    assert confirmado["margem_liquida"] == "0%"
    assert not _tem_numero(confirmado)

    cardapio = consultar_cardapio(banco)
    prato = cardapio["pratos_aceitos"][0]
    assert prato["prejuizo_por_porcao"] == "R$ 0,01"
    assert "lucro" not in prato
    assert prato["margem_liquida"] == "0%"
    assert not _tem_numero(cardapio)


def test_aceitar_prato_recusa_compras_duplicadas_ou_nao_solicitadas(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    duplicada = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Creme duplo",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {"ingrediente": "creme de leite", "quantidade_pacote": 500, "unidade": "g", "preco_pacote": 10.0},
            {"ingrediente": "Creme de Leite", "quantidade_pacote": 500, "unidade": "g", "preco_pacote": 15.0},
        ],
    )
    assert duplicada["situacao"] == "erro_no_pedido"
    assert not _tem_numero(duplicada)

    nao_solicitada = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Batata simples",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "batata", "quantidade": 500, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {"ingrediente": "trufa magica", "quantidade_pacote": 100, "unidade": "g", "preco_pacote": 50.0},
        ],
    )
    assert nao_solicitada["situacao"] == "erro_no_pedido"
    assert not _tem_numero(nao_solicitada)


def test_desfazer_prato_com_compras_parciais_efetiva_compradas_e_estorna_restantes(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    # Prato exige 2 compras: creme de leite (R$ 10,00) + cogumelo (R$ 12,00) -> saldo R$ 58,00.
    p1 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango ao molho funghi",
        porcoes_receita=4,
        ingredientes=[
            {"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"},
            {"ingrediente": "cogumelo", "quantidade": 100, "unidade": "g"},
        ],
        exigencias=["fogão"],
        compras=[
            {"ingrediente": "creme de leite", "quantidade_pacote": 500, "unidade": "g", "preco_pacote": 10.0},
            {"ingrediente": "cogumelo", "quantidade_pacote": 200, "unidade": "g", "preco_pacote": 12.0},
        ],
    )
    assert p1["situacao"] == "aceito"
    assert p1["saldo_restante"] == "R$ 58,00"

    # Item inexistente em compras_ja_feitas -> erro_no_pedido sem mutar o banco.
    invalido = desfazer_prato(banco, "Frango ao molho funghi", compras_ja_feitas=["trufa"])
    assert invalido["situacao"] == "erro_no_pedido"
    assert Estado(banco).buscar_prato_aceito("Frango ao molho funghi") is not None

    # Prato 2 consome parte da sobra de cogumelo (100 g): tentar estornar cogumelo precisa bloquear sem mutar nada.
    p2 = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Risoto funghi",
        porcoes_receita=2,
        ingredientes=[{"ingrediente": "cogumelo", "quantidade": 100, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert p2["situacao"] == "aceito"

    bloqueio = desfazer_prato(banco, "Frango ao molho funghi", compras_ja_feitas=["creme de leite"])
    assert bloqueio["situacao"] == "impedido_por_dependencia"
    assert "Risoto funghi" in bloqueio["motivo"]
    # Garante atomicidade: creme de leite não pode ter sido efetivado no bloqueio.
    assert Estado(banco).estoque_extra_disponivel()[("creme de leite", "g")].quantidade == Decimal("300")

    # Desfaz Prato 2 primeiro, depois desfaz Prato 1 parcialmente (só comprou creme de leite).
    assert desfazer_prato(banco, "Risoto funghi", ja_comprou=False)["situacao"] == "desfeito"

    parcial = desfazer_prato(banco, "Frango ao molho funghi", compras_ja_feitas=["creme de leite"])
    assert parcial["situacao"] == "desfeito"
    assert parcial["ja_comprou"] == "parcial"
    assert parcial["saldo_disponivel"] == "R$ 70,00"
    assert parcial["adicionado_a_despensa"] == [{"ingrediente": "creme de leite", "quantidade": "500 g"}]
    assert parcial["compras_estornadas"] == [{"ingrediente": "cogumelo", "quantidade": "200 g"}]
    assert not _tem_numero(parcial)

    extras = Estado(banco).estoque_extra_disponivel()
    assert ("creme de leite", "g") in extras
    assert extras[("creme de leite", "g")].quantidade == Decimal("500")
    assert extras[("creme de leite", "g")].custo_unitario == Decimal("0.02")
    assert ("cogumelo", "g") not in extras


def test_fifo_puro_conserva_custo_total_dos_lotes_de_estoque_extra(tmp_path):
    """P0-1: baixa FIFO + preço FIFO => soma dos CMVs == custo exato pago pelos lotes (R$ 18,00)."""
    for preco_lote_1, preco_lote_2 in ((20.00, 6.00), (10.00, 12.00)):
        banco = tmp_path / f"fifo_{int(preco_lote_1)}_{int(preco_lote_2)}.db"
        _preparar_fogao(banco)
        esperado_total = Decimal(str(preco_lote_1)) * Decimal("300") / Decimal("500") + Decimal(
            str(preco_lote_2)
        )

        # Prato A: compra 500 g, usa 200 g -> sobra Lote 1 (300 g).
        a = aceitar_prato(
            PLANILHA_REAL,
            banco,
            nome_prato="Prato A",
            porcoes_receita=2,
            ingredientes=[{"ingrediente": "creme de leite", "quantidade": 200, "unidade": "g"}],
            exigencias=["fogão"],
            compras=[
                {"ingrediente": "creme de leite", "quantidade_pacote": 500, "unidade": "g", "preco_pacote": preco_lote_1}
            ],
        )
        assert a["situacao"] == "aceito"

        # Prato B: reserva Lote 1 (300 g) + compra 300 g (usa 100 g -> sobra Lote 2 de 200 g).
        b = aceitar_prato(
            PLANILHA_REAL,
            banco,
            nome_prato="Prato B",
            porcoes_receita=2,
            ingredientes=[{"ingrediente": "creme de leite", "quantidade": 400, "unidade": "g"}],
            exigencias=["fogão"],
            compras=[
                {"ingrediente": "creme de leite", "quantidade_pacote": 300, "unidade": "g", "preco_pacote": preco_lote_2}
            ],
        )
        assert b["situacao"] == "aceito"

        # Desfaz B com ja_comprou=True -> 600 g totais em estoque_extra (Lotes 1, 2 e 3).
        assert desfazer_prato(banco, "Prato B", ja_comprou=True)["situacao"] == "desfeito"

        # Prato C usa 300 g (Lote 1 inteiro) e Prato D usa os 300 g restantes (Lotes 2 e 3).
        assert aceitar_prato(
            PLANILHA_REAL,
            banco,
            nome_prato="Prato C",
            porcoes_receita=2,
            ingredientes=[{"ingrediente": "creme de leite", "quantidade": 300, "unidade": "g"}],
            exigencias=["fogão"],
        )["situacao"] == "aceito"
        assert aceitar_prato(
            PLANILHA_REAL,
            banco,
            nome_prato="Prato D",
            porcoes_receita=2,
            ingredientes=[{"ingrediente": "creme de leite", "quantidade": 300, "unidade": "g"}],
            exigencias=["fogão"],
        )["situacao"] == "aceito"

        estado = Estado(banco)
        c_prato = estado.buscar_prato_aceito("Prato C")
        d_prato = estado.buscar_prato_aceito("Prato D")
        assert c_prato is not None and d_prato is not None
        assert c_prato.custo_total_exato + d_prato.custo_total_exato == esperado_total


def test_aceitar_prato_com_ingrediente_em_duas_bases_e_plural_em_compras(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    res = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Molho duplo",
        porcoes_receita=2,
        ingredientes=[
            {"ingrediente": "creme de leite", "quantidade": 100, "unidade": "g"},
            {"ingrediente": "creme de leite", "quantidade": 100, "unidade": "ml"},
            {"ingrediente": "cogumelos", "quantidade": 50, "unidade": "g"},
        ],
        exigencias=["fogão"],
        compras=[
            {"ingrediente": "creme de leite", "quantidade_pacote": 200, "unidade": "g", "preco_pacote": 5.00},
            {"ingrediente": "creme de leite", "quantidade_pacote": 200, "unidade": "ml", "preco_pacote": 6.00},
            {"ingrediente": "cogumelo", "quantidade_pacote": 100, "unidade": "g", "preco_pacote": 8.00},
        ],
    )
    assert res["situacao"] == "aceito"
    assert not _tem_numero(res)


def test_definir_preco_subcentavo_e_empate_exato_com_dizima(tmp_path):
    banco = tmp_path / "sabor.db"
    _preparar_fogao(banco)

    aceito = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Prato 700g",
        porcoes_receita=1,
        ingredientes=[{"ingrediente": "creme de leite", "quantidade": 700, "unidade": "g"}],
        exigencias=["fogão"],
        compras=[
            {"ingrediente": "creme de leite", "quantidade_pacote": 700, "unidade": "g", "preco_pacote": 7.20}
        ],
    )
    assert aceito["situacao"] == "aceito"

    # Sub-centavo não estoura DivisionByZero.
    invalido = definir_preco(banco, "Prato 700g", 0.004)
    assert invalido["situacao"] == "erro_no_pedido"

    # 7.20 / 0.90 = 8.00 exato (sem falso prejuízo de R$ 0,01 por dízima periódica).
    precos = calcular_precos(banco, "Prato 700g")
    assert precos["preco_minimo"]["preco"] == "R$ 8,00"
    empate = definir_preco(banco, "Prato 700g", 8.00)
    assert empate["situacao"] == "definido"
    assert empate["lucro"] == "R$ 0,00"

