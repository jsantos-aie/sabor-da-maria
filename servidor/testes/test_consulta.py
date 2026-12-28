"""A resposta que a ferramenta consultar_despensa entrega ao agente. Sem MCP e sem modelo."""

import pytest

from sabor.consulta import consultar

from conftest import PLANILHA_REAL


def test_200_g_de_frango_custam_2_80():
    resposta = consultar(PLANILHA_REAL, "frango", 200, "g")
    assert resposta["situacao"] == "calculado"
    assert resposta["ingrediente"] == "Peito de frango"
    assert resposta["custo"] == "R$ 2,80"
    assert resposta["quantidade"] == "200 g"
    assert resposta["conta"] == "200 g × R$ 0,014 por g = R$ 2,80"
    assert resposta["custo_unitario_vem_de"] == "R$ 28,00 pagos por 2000 g"


@pytest.mark.parametrize(
    ("ingrediente", "quantidade", "unidade", "custo"),
    [("ovo", 1, "un", "R$ 0,80"), ("alcaparras", 30, "g", "R$ 1,23"), ("azeite", 100, "ml", "R$ 6,20")],
)
def test_demais_casos_do_prd(ingrediente, quantidade, unidade, custo):
    assert consultar(PLANILHA_REAL, ingrediente, quantidade, unidade)["custo"] == custo


def test_quantidade_chega_como_float_do_json_e_nao_estraga_a_conta():
    assert consultar(PLANILHA_REAL, "frango", 0.2, "kg")["custo"] == "R$ 2,80"
    assert consultar(PLANILHA_REAL, "frango", "0,2", "kg")["custo"] == "R$ 2,80"


def test_cobertura_de_chocolate_pede_o_peso_e_nao_traz_valor():
    resposta = consultar(PLANILHA_REAL, "cobertura de chocolate", 50, "g")
    assert resposta["situacao"] == "sem_custo_nessa_unidade"
    assert "custo" not in resposta
    assert "peso" in resposta["motivo"]
    assert resposta["falta_perguntar"] == "o peso de uma unidade de Cobertura de chocolate"


def test_ingrediente_que_nao_existe():
    resposta = consultar(PLANILHA_REAL, "trufa negra", 10, "g")
    assert resposta["situacao"] == "nao_encontrado"
    assert "custo" not in resposta


def test_nome_ambiguo_lista_os_candidatos():
    resposta = consultar(PLANILHA_REAL, "feijão", 100, "g")
    assert resposta["situacao"] == "ambiguo"
    assert resposta["candidatos"] == ["Feijão carioquinha", "Feijão preto"]
    assert "custo" not in resposta


def test_sem_ingrediente_lista_a_despensa_inteira():
    resposta = consultar(PLANILHA_REAL)
    assert resposta["situacao"] == "lista"
    assert len(resposta["itens"]) == 37
    frango = next(item for item in resposta["itens"] if item["ingrediente"] == "Peito de frango")
    assert frango == {
        "ingrediente": "Peito de frango",
        "em_estoque": "2000 g",
    }


def test_item_comprado_por_unidade_avisa_que_nao_tem_custo_por_peso():
    resposta = consultar(PLANILHA_REAL, "cobertura de chocolate")
    assert resposta["situacao"] == "encontrado"
    item = resposta["itens"][0]
    assert item["preco_pago"] == "R$ 79,90 pagos por 1 un"
    assert "custo_unitario" not in item
    assert "peso" in item["observacao"]


def test_so_o_ingrediente_devolve_o_item_sem_calcular():
    resposta = consultar(PLANILHA_REAL, "azeite")
    assert resposta["situacao"] == "encontrado"
    item = resposta["itens"][0]
    assert item["preco_pago"] == "R$ 30,99 pagos por 500 ml"
    assert "custo_unitario" not in item
    assert "custo" not in resposta


def test_listagem_e_consulta_sem_quantidade_nao_expoem_custo_unitario(tmp_path):
    from sabor.cardapio import aceitar_prato, consultar_cardapio, desfazer_prato
    from sabor.viabilidade import registrar_resposta_cozinha

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Molho cremoso",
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
    desfazer_prato(banco, "Molho cremoso", ja_comprou=True)

    lista = consultar(PLANILHA_REAL, banco=banco)
    assert all("custo_unitario" not in item and "custo_unitario_vem_de" not in item for item in lista["itens"])
    assert all("custo_unitario" not in extra for extra in lista["estoque_extra"])

    item_frango = consultar(PLANILHA_REAL, "frango", banco=banco)["itens"][0]
    assert "custo_unitario" not in item_frango
    assert item_frango["preco_pago"] == "R$ 28,00 pagos por 2000 g"

    item_extra = consultar(PLANILHA_REAL, "creme de leite", banco=banco)["itens"][0]
    assert "custo_unitario" not in item_extra
    assert "custo_unitario_vem_de" not in item_extra
    assert "origem_compra" in item_extra

    cardapio = consultar_cardapio(banco)
    assert all("custo_unitario" not in extra for extra in cardapio["estoque_extra"])


def test_quantidade_maior_que_o_estoque_e_avisada():
    resposta = consultar(PLANILHA_REAL, "frango", 3, "kg")
    assert resposta["custo"] == "R$ 42,00"
    assert resposta["em_estoque"] == "2000 g"
    assert "maior que o estoque" in resposta["aviso"]


@pytest.mark.parametrize(
    ("argumentos", "trecho"),
    [
        (("frango", 200, None), "unidade"),  # quantidade sem unidade
        (("frango", None, "g"), "quantidade"),  # unidade sem quantidade
        ((None, 200, "g"), "ingrediente"),  # quantidade sem ingrediente
        (("frango", 0, "g"), "maior que zero"),
        (("frango", "muito", "g"), "número"),
        (("couve", 1, "punhadinho mágico"), "punhadinho mágico"),
    ],
)
def test_pedido_mal_formado_vira_erro_com_o_motivo(argumentos, trecho):
    resposta = consultar(PLANILHA_REAL, *argumentos)
    assert resposta["situacao"] == "erro_no_pedido"
    assert trecho in resposta["motivo"]
    assert "custo" not in resposta


def test_planilha_com_defeito_vira_erro_e_nao_resposta_vazia(criar_planilha):
    caminho = criar_planilha(estoque=[("Arroz", 5, "kg"), ("Quiabo", 1, "kg")], precos=[("Arroz", 5, "kg", 24.9)])
    resposta = consultar(caminho, "arroz", 100, "g")
    assert resposta["situacao"] == "erro_na_planilha"
    assert "Quiabo" in resposta["motivo"]


def test_planilha_que_nao_existe_vira_erro(tmp_path):
    resposta = consultar(tmp_path / "nao_existe.xlsx")
    assert resposta["situacao"] == "erro_na_planilha"


def test_nenhum_numero_cru_na_resposta():
    # Tudo que é valor sai como texto pronto. O modelo não recebe número para fazer conta.
    def tem_numero(valor):
        if isinstance(valor, bool):
            return False
        if isinstance(valor, (int, float)):
            return True
        if isinstance(valor, dict):
            return any(tem_numero(v) for v in valor.values())
        if isinstance(valor, list):
            return any(tem_numero(v) for v in valor)
        return False

    for resposta in (consultar(PLANILHA_REAL), consultar(PLANILHA_REAL, "frango", 200, "g")):
        assert not tem_numero(resposta)


def test_peso_dito_por_ela_entra_na_conta_e_fica_marcado():
    resposta = consultar(PLANILHA_REAL, "cobertura de chocolate", 50, "g", peso_da_unidade_g=1000)
    assert resposta["situacao"] == "calculado"
    assert resposta["custo"] == "R$ 4,00"
    assert resposta["conta"] == "50 g × R$ 0,0799 por g = R$ 4,00"
    assert resposta["custo_unitario_vem_de"] == "R$ 79,90 pagos por 1 un de 1000 g"
    assert "não está na planilha" in resposta["peso_informado"]


def test_item_por_peso_pedido_em_unidades_com_o_peso_dito_por_ela():
    resposta = consultar(PLANILHA_REAL, "cebola", 2, "un", peso_da_unidade_g=150)
    assert resposta["custo"] == "R$ 1,20"
    assert resposta["quantidade"] == "2 un de 150 g (300 g)"
    assert resposta["conta"] == "300 g × R$ 0,004 por g = R$ 1,20"


def test_peso_invalido_vira_erro_no_pedido():
    resposta = consultar(PLANILHA_REAL, "cobertura de chocolate", 50, "g", peso_da_unidade_g=0)
    assert resposta["situacao"] == "erro_no_pedido"
    assert "peso" in resposta["motivo"]


def test_peso_salvo_no_sqlite_e_usado_automaticamente_na_consulta(tmp_path):
    from sabor.viabilidade import registrar_peso_de_unidade

    banco = tmp_path / "sabor.db"
    registrar_peso_de_unidade(PLANILHA_REAL, banco, "cobertura de chocolate", 1, "kg", "A embalagem tem 1 kg.")

    resposta = consultar(PLANILHA_REAL, "cobertura de chocolate", 50, "g", banco=banco)
    assert resposta["situacao"] == "calculado"
    assert resposta["custo"] == "R$ 4,00"
    assert "não está na planilha" in resposta["peso_informado"]
    assert "A embalagem tem 1 kg." in resposta["peso_informado"]

    item = consultar(PLANILHA_REAL, "cobertura de chocolate", banco=banco)["itens"][0]
    assert "1000 g" in item["observacao"]
    assert "A embalagem tem 1 kg." in item["observacao"]


def test_consultar_enxerga_estoque_extra_depois_de_compra_efetivada(tmp_path):
    from sabor.cardapio import aceitar_prato, desfazer_prato
    from sabor.viabilidade import registrar_resposta_cozinha

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Creme rápido",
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
    desfazer_prato(banco, "Creme rápido", ja_comprou=True)

    achado = consultar(PLANILHA_REAL, "creme de leite", banco=banco)
    assert achado["situacao"] == "encontrado"
    assert achado["itens"][0]["disponivel"] == "500 g"

    custo = consultar(PLANILHA_REAL, "creme de leite", 200, "g", banco=banco)
    assert custo["situacao"] == "calculado"
    assert custo["custo"] == "R$ 4,00"


def test_consultar_custo_avisa_quando_passa_do_estoque_disponivel_apos_reserva(tmp_path):
    from sabor.cardapio import aceitar_prato
    from sabor.viabilidade import registrar_resposta_cozinha

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango ensopado",
        porcoes_receita=4,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 1500, "unidade": "g"}],
        exigencias=["fogão"],
    )

    custo = consultar(PLANILHA_REAL, "frango", 1000, "g", banco=banco)
    assert custo["situacao"] == "calculado"
    assert custo["custo"] == "R$ 14,00"
    assert custo["reservado"] == "1500 g"
    assert custo["disponivel"] == "500 g"
    assert "reservado" in custo["aviso"].lower()


def test_consultar_converte_medidas_caseiras_e_a_gosto():
    from conftest import tem_numero

    farinha = consultar(PLANILHA_REAL, "farinha de trigo", 2, "xícara")
    assert farinha["situacao"] == "calculado"
    assert farinha["quantidade"] == "240 g"
    assert "conversao_medida_caseira" in farinha
    assert not tem_numero(farinha)

    oleo = consultar(PLANILHA_REAL, "óleo de soja", 2, "colher de sopa")
    assert oleo["situacao"] == "calculado"
    assert oleo["quantidade"] == "30 ml"
    assert "conversao_medida_caseira" in oleo
    assert not tem_numero(oleo)

    sal_sem_qtd = consultar(PLANILHA_REAL, "sal", None, "a gosto")
    sal_com_qtd = consultar(PLANILHA_REAL, "sal", 1, "a gosto")
    assert sal_sem_qtd["situacao"] == "calculado"
    assert sal_sem_qtd["quantidade"] == "3 g"
    assert sal_com_qtd["quantidade"] == "3 g"
    assert "estimado" in sal_sem_qtd["conversao_medida_caseira"].lower()
    assert not tem_numero(sal_sem_qtd)

    ovos = consultar(PLANILHA_REAL, "ovos", 1, "a gosto")
    assert ovos["situacao"] == "erro_no_pedido"
    assert not tem_numero(ovos)


def test_consultar_lista_expoe_cozinha_ja_registrada_e_preferencias(tmp_path):
    from sabor.viabilidade import registrar_resposta_cozinha

    banco = tmp_path / "sabor.db"
    # Banco vazio: não polui a resposta com listas vazias.
    vazio = consultar(PLANILHA_REAL, banco=banco)
    assert "cozinha_ja_registrada" not in vazio
    assert "preferencias" not in vazio

    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    registrar_resposta_cozinha(banco, "preferencia", "fritura", "nao", "Não gosto de fazer fritura.")

    cheio = consultar(PLANILHA_REAL, banco=banco)
    assert cheio["cozinha_ja_registrada"] == [
        {
            "item": "fogão",
            "categoria": "equipamento",
            "status": "sim",
            "frase_original": "Tenho fogão.",
        }
    ]
    assert cheio["preferencias"] == [
        {
            "item": "fritura",
            "status": "nao",
            "frase_original": "Não gosto de fazer fritura.",
        }
    ]


def test_buscar_extras_usa_palavra_inteira_e_nao_casa_sal_com_salsinha():
    from decimal import Decimal
    from sabor.consulta import _buscar_extras
    from sabor.estado import EstoqueExtra

    extras = {
        ("salsinha", "g"): EstoqueExtra("salsinha", "g", Decimal("50"), Decimal("0.05"), "compra", "now"),
        ("sal grosso", "g"): EstoqueExtra("sal grosso", "g", Decimal("100"), Decimal("0.01"), "compra", "now"),
    }
    achados = _buscar_extras(extras, "sal")
    assert [e.ingrediente for e in achados] == ["sal grosso"]

    extras_so_salsinha = {
        ("salsinha", "g"): EstoqueExtra("salsinha", "g", Decimal("50"), Decimal("0.05"), "compra", "now"),
    }
    assert _buscar_extras(extras_so_salsinha, "sal") == []


def test_consultar_custo_extra_em_duas_bases_ou_ambiguo(tmp_path):
    from decimal import Decimal
    from conftest import tem_numero
    from sabor.estado import Estado

    banco = tmp_path / "sabor.db"
    estado = Estado(banco)
    with estado.transacao() as con:
        estado.adicionar_estoque_extra(con, "creme de leite", "g", Decimal("200"), Decimal("0.02"), "A")
        estado.adicionar_estoque_extra(con, "creme de leite", "ml", Decimal("200"), Decimal("0.03"), "B")
        estado.adicionar_estoque_extra(con, "cogumelo paris", "g", Decimal("100"), Decimal("0.05"), "C")
        estado.adicionar_estoque_extra(con, "cogumelo shitake", "g", Decimal("100"), Decimal("0.06"), "D")

    em_g = consultar(PLANILHA_REAL, "creme de leite", 100, "g", banco=banco)
    assert em_g["situacao"] == "calculado"
    assert em_g["custo"] == "R$ 2,00"
    assert not tem_numero(em_g)

    em_ml = consultar(PLANILHA_REAL, "creme de leite", 100, "ml", banco=banco)
    assert em_ml["situacao"] == "calculado"
    assert em_ml["custo"] == "R$ 3,00"
    assert not tem_numero(em_ml)

    em_un = consultar(PLANILHA_REAL, "creme de leite", 1, "un", banco=banco)
    assert em_un["situacao"] == "sem_custo_nessa_unidade"
    assert not tem_numero(em_un)

    ambiguo = consultar(PLANILHA_REAL, "cogumelo", 100, "g", banco=banco)
    assert ambiguo["situacao"] == "ambiguo"
    assert set(ambiguo["candidatos"]) == {"cogumelo paris", "cogumelo shitake"}
    assert "falta_perguntar" in ambiguo
    assert not tem_numero(ambiguo)


def test_consultar_nao_soma_gramas_com_unidades_e_expoe_extra_separado(tmp_path):
    from decimal import Decimal
    from sabor.estado import Estado
    from sabor.viabilidade import registrar_peso_de_unidade

    banco = tmp_path / "sabor.db"
    registrar_peso_de_unidade(PLANILHA_REAL, banco, "cobertura de chocolate", 1000, "g", "Tem 1 kg.")
    estado = Estado(banco)
    with estado.transacao() as con:
        estado.adicionar_estoque_extra(con, "cobertura de chocolate", "g", Decimal("800"), Decimal("0.05"), "sobra")

    resp = consultar(PLANILHA_REAL, "cobertura de chocolate", 1500, "g", banco=banco)
    assert resp["situacao"] == "calculado"
    assert resp["estoque_extra"] == "800 g"
    assert "maior que o estoque da planilha" in resp["aviso"]
    assert "estoque extra" in resp["aviso"].lower()


def test_consultar_com_despensa_reservada_e_extra_mantem_aviso_e_cita_extra(tmp_path):
    from decimal import Decimal
    from sabor.cardapio import aceitar_prato
    from sabor.estado import Estado
    from sabor.viabilidade import registrar_resposta_cozinha

    banco = tmp_path / "sabor.db"
    registrar_resposta_cozinha(banco, "equipamento", "fogão", "sim", "Tenho fogão.")
    aceite = aceitar_prato(
        PLANILHA_REAL,
        banco,
        nome_prato="Frango inteiro",
        porcoes_receita=8,
        ingredientes=[{"ingrediente": "peito de frango", "quantidade": 2000, "unidade": "g"}],
        exigencias=["fogão"],
    )
    assert aceite["situacao"] == "aceito"
    estado = Estado(banco)
    with estado.transacao() as con:
        estado.adicionar_estoque_extra(con, "peito de frango", "g", Decimal("500"), Decimal("0.020"), "compra extra")

    custo = consultar(PLANILHA_REAL, "peito de frango", 400, "g", banco=banco)
    assert custo["situacao"] == "calculado"
    assert custo["disponivel"] == "0 g"
    assert custo["estoque_extra"] == "500 g"
    assert "reservados" in custo["aviso"].lower()
    assert "estoque extra" in custo["aviso"].lower()

