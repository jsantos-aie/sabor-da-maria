"""Regras da Etapa 4: aceitar/desfazer pratos em transação, CMV e cenários de preço.

Regras do PRD que moram aqui:
  R5: CMV por porção = soma de (quantidade usada × custo unitário) ÷ porções.
  R6: no CMV entra a parte usada; no orçamento sai o pacote inteiro.
  R7: aceitar reserva estoque e desconta compra; desfazer devolve os dois (salvo se já comprou).
  R8: os R$ 80,00 valem para todos os pratos juntos.
  R9/R10: preço mínimo (arredondado para cima) + 3 cenários (20%, 30%, 40%).

Nenhum valor sai como número cru (int/float): todo texto sai pronto para o modelo repetir.
"""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from sabor.despensa import ErroPlanilha, carregar
from sabor.dinheiro import centavos, em_reais, em_reais_exato, numero
from sabor.estado import Categoria, Estado, normalizar_chave
from sabor.precos import avaliar_preco_escolhido, calcular_cmv_e_precos
from sabor.unidades import GRAMA, UNIDADE, ErroUnidade, interpretar_unidade, para_decimal
from sabor.viabilidade import (
    ErroPedido,
    _erro_no_pedido,
    _formatar_analise,
    _origem_porcoes,
    _quantidade,
    analisar_receita,
)

_AVISO_CUSTOS_FORA = (
    "Esse custo por porção não inclui gás, embalagem nem o seu tempo de preparo."
)


def _agora_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def aceitar_prato(
    planilha: str | Path,
    banco: str | Path,
    nome_prato: str,
    porcoes_receita: object,
    ingredientes: list[dict[str, Any]],
    exigencias: list[str],
    porcoes_delivery: object = None,
    ressalvas_confirmadas: list[str] | None = None,
    compras: list[dict[str, Any]] | None = None,
    url_receita: str | None = None,
) -> dict[str, Any]:
    """Confere tudo de novo, reserva estoque, desconta compras e grava o prato em transação."""
    prato = (nome_prato or "").strip()
    if not prato:
        return _erro_no_pedido("Informe o nome do prato.")

    estado = Estado(banco)
    with estado.transacao() as con:
        if estado.buscar_prato_aceito(prato, con) is not None:
            return _erro_no_pedido(f"{prato!r} já está aceito no cardápio.")

        reservas = estado.reservas_ativas_despensa(con)
        extras = estado.estoque_extra_disponivel(con)
        try:
            despensa = carregar(planilha)
            analise = analisar_receita(
                planilha,
                banco,
                prato,
                porcoes_receita,
                ingredientes,
                exigencias,
                porcoes_delivery=porcoes_delivery,
                ressalvas_confirmadas=ressalvas_confirmadas,
                reservas_por_item=reservas,
                extras_disponiveis=extras,
                url_receita=url_receita,
            )
        except ErroPedido as erro:
            return _erro_no_pedido(str(erro))
        except (ErroPlanilha, ErroUnidade) as erro:
            return {"situacao": "erro_na_planilha", "motivo": str(erro)}
        except OSError as erro:
            return {"situacao": "erro_na_planilha", "motivo": f"Não consegui abrir a planilha: {erro}"}

        if analise.situacao != "viavel":
            return _formatar_analise(analise)

        # Casa cada item faltante com o pacote e preço informados em `compras`.
        # Resolve nomes curtos da despensa (ex.: "frango" -> "Peito de frango").
        compras_map: dict[str, dict[str, Any]] = {}
        for entrada in compras or []:
            nome_c = str(entrada.get("ingrediente") or "").strip()
            if not nome_c:
                return _erro_no_pedido("Cada compra precisa informar o ingrediente.")
            compras_map[normalizar_chave(nome_c)] = entrada
            achados_c = despensa.procurar(nome_c)
            if len(achados_c) == 1:
                compras_map[normalizar_chave(achados_c[0].nome)] = entrada

        faltando_preco: list[str] = []
        compras_validadas: list[dict[str, Any]] = []
        for falta in analise.falta_comprar:
            chave_f = normalizar_chave(falta.ingrediente)
            entrada = compras_map.get(chave_f)
            if entrada is None:
                faltando_preco.append(
                    f"tamanho do pacote e preço de {falta.ingrediente} (precisa de {_quantidade(falta.quantidade, falta.base)})"
                )
                continue

            un_pac = str(entrada.get("unidade") or "").strip()
            if not un_pac:
                return _erro_no_pedido(f"Informe a unidade do pacote comprado para {falta.ingrediente}.")
            try:
                qtd_pac = para_decimal(entrada.get("quantidade_pacote"))
                preco_pac = para_decimal(entrada.get("preco_pacote"))
            except ValueError:
                return _erro_no_pedido(
                    f"Quantidade e preço do pacote de {falta.ingrediente} precisam ser números válidos."
                )
            if qtd_pac <= 0 or preco_pac <= 0:
                return _erro_no_pedido(
                    f"Quantidade e preço do pacote de {falta.ingrediente} precisam ser maiores que zero."
                )
            try:
                medida_pac = interpretar_unidade(un_pac, f"na compra de {falta.ingrediente}")
            except ErroUnidade as erro:
                return _erro_no_pedido(str(erro))

            if medida_pac.base == falta.base:
                qtd_pac_base = qtd_pac * medida_pac.fator
            else:
                peso_salvo = (
                    estado.buscar_peso_unidade(falta.item_despensa.nome)
                    if falta.item_despensa is not None
                    else None
                )
                if peso_salvo is not None and {medida_pac.base, falta.base} == {GRAMA, UNIDADE}:
                    if medida_pac.base == UNIDADE and falta.base == GRAMA:
                        qtd_pac_base = qtd_pac * peso_salvo.peso_g
                    else:
                        qtd_pac_base = (qtd_pac * medida_pac.fator) / peso_salvo.peso_g
                else:
                    return _erro_no_pedido(
                        f"A compra de {falta.ingrediente} veio em {medida_pac.base}, "
                        f"mas a receita precisa em {falta.base}."
                    )

            if qtd_pac_base < falta.quantidade:
                return _erro_no_pedido(
                    f"O pacote de {falta.ingrediente} ({_quantidade(qtd_pac_base, falta.base)}) "
                    f"não cobre os {_quantidade(falta.quantidade, falta.base)} que faltam."
                )
            estimativa_bruta = entrada.get("estimativa", False)
            if not isinstance(estimativa_bruta, bool):
                return _erro_no_pedido(
                    f"O campo 'estimativa' na compra de {falta.ingrediente} precisa ser verdadeiro ou falso."
                )

            custo_unit = preco_pac / qtd_pac_base
            compras_validadas.append(
                {
                    "ingrediente": falta.ingrediente,
                    "base": falta.base,
                    "quantidade_pacote": qtd_pac_base,
                    "quantidade_usada": falta.quantidade,
                    "sobra": qtd_pac_base - falta.quantidade,
                    "preco_pacote": preco_pac,
                    "custo_unitario": custo_unit,
                    "estimativa": estimativa_bruta,
                }
            )

        if faltando_preco:
            return {
                "situacao": "falta_informacao",
                "prato": analise.prato,
                "falta_perguntar": faltando_preco,
                "falta_comprar": [
                    {
                        "ingrediente": f.ingrediente,
                        "quantidade": _quantidade(f.quantidade, f.base),
                        "motivo": f.motivo,
                    }
                    for f in analise.falta_comprar
                ],
            }

        # R8: saldo global dos R$ 80,00.
        custo_compras = sum((c["preco_pacote"] for c in compras_validadas), Decimal("0"))
        saldo_atual = estado.saldo_disponivel(con)
        if custo_compras > saldo_atual:
            return {
                "situacao": "saldo_insuficiente",
                "prato": analise.prato,
                "saldo_disponivel": em_reais(saldo_atual),
                "custo_da_compra": em_reais(custo_compras),
                "falta": em_reais(custo_compras - saldo_atual),
                "motivo": (
                    f"Não há saldo suficiente para aceitar {analise.prato}. "
                    f"A compra sai por {em_reais(custo_compras)}, mas só restam "
                    f"{em_reais(saldo_atual)} (faltam {em_reais(custo_compras - saldo_atual)})."
                ),
            }

        # R5 e R6: no CMV entra só a fração usada (nunca o pacote inteiro quando há sobra).
        custo_total_exato = (
            sum((e.usar_na_base_item * e.item.custo_unitario for e in analise.na_despensa), Decimal("0"))
            + sum((x.usar_do_extra * x.custo_unitario for x in analise.no_extra), Decimal("0"))
            + sum((c["quantidade_usada"] * c["custo_unitario"] for c in compras_validadas), Decimal("0"))
        )

        agora = _agora_utc()
        cur = con.execute(
            """
            INSERT INTO pratos (
                chave, nome, status, porcoes_receita, porcoes_delivery, porcoes_efetivas,
                custo_total_exato, custo_compras, preco_definido, url_receita, aceito_em, atualizado_em
            ) VALUES (?, ?, 'aceito', ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                normalizar_chave(analise.prato),
                analise.prato,
                str(analise.porcoes_receita),
                None if analise.porcoes_delivery is None else str(analise.porcoes_delivery),
                str(analise.porcoes_efetivas),
                str(custo_total_exato),
                str(custo_compras),
                analise.url_receita,
                agora,
                agora,
            ),
        )
        prato_id = cur.lastrowid

        for entry in analise.na_despensa:
            con.execute(
                """
                INSERT INTO reservas_estoque (prato_id, origem, ingrediente, base, quantidade)
                VALUES (?, 'despensa', ?, ?, ?)
                """,
                (prato_id, entry.item.nome, entry.item.base, str(entry.usar_na_base_item)),
            )
            if entry.item.base == UNIDADE and entry.base_comparacao == GRAMA and entry.peso_salvo is not None:
                qtd_item = entry.usar_da_despensa
                base_item = GRAMA
                unit_item = entry.item.custo_unitario / entry.peso_salvo.peso_g
            else:
                qtd_item = entry.usar_na_base_item
                base_item = entry.item.base
                unit_item = entry.item.custo_unitario
            subtotal = entry.usar_na_base_item * entry.item.custo_unitario
            con.execute(
                """
                INSERT INTO itens_prato (
                    prato_id, ingrediente, origem, quantidade, base, custo_unitario, subtotal_exato
                ) VALUES (?, ?, 'despensa', ?, ?, ?, ?)
                """,
                (prato_id, entry.item.nome, str(qtd_item), base_item, str(unit_item), str(subtotal)),
            )
        for extra in analise.no_extra:
            con.execute(
                """
                INSERT INTO reservas_estoque (prato_id, origem, ingrediente, base, quantidade)
                VALUES (?, 'extra', ?, ?, ?)
                """,
                (prato_id, normalizar_chave(extra.ingrediente), extra.base, str(extra.usar_do_extra)),
            )
            subtotal = extra.usar_do_extra * extra.custo_unitario
            con.execute(
                """
                INSERT INTO itens_prato (
                    prato_id, ingrediente, origem, quantidade, base, custo_unitario, subtotal_exato
                ) VALUES (?, ?, 'extra', ?, ?, ?, ?)
                """,
                (prato_id, extra.ingrediente, str(extra.usar_do_extra), extra.base, str(extra.custo_unitario), str(subtotal)),
            )
        for compra in compras_validadas:
            subtotal = compra["quantidade_usada"] * compra["custo_unitario"]
            con.execute(
                """
                INSERT INTO compras_prato (
                    prato_id, ingrediente, base, quantidade_pacote, quantidade_usada,
                    sobra, preco_pacote, custo_unitario, efetivada, estimativa
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    prato_id,
                    normalizar_chave(compra["ingrediente"]),
                    compra["base"],
                    str(compra["quantidade_pacote"]),
                    str(compra["quantidade_usada"]),
                    str(compra["sobra"]),
                    str(compra["preco_pacote"]),
                    str(compra["custo_unitario"]),
                    1 if compra["estimativa"] else 0,
                ),
            )
            con.execute(
                """
                INSERT INTO itens_prato (
                    prato_id, ingrediente, origem, quantidade, base, custo_unitario, subtotal_exato
                ) VALUES (?, ?, 'compra', ?, ?, ?, ?)
                """,
                (
                    prato_id,
                    compra["ingrediente"],
                    str(compra["quantidade_usada"]),
                    compra["base"],
                    str(compra["custo_unitario"]),
                    str(subtotal),
                ),
            )
            if compra["sobra"] > 0:
                estado.adicionar_estoque_extra(
                    con,
                    compra["ingrediente"],
                    compra["base"],
                    compra["sobra"],
                    compra["custo_unitario"],
                    origem=f"sobra de {analise.prato}",
                )

        saldo_restante = estado.saldo_disponivel(con)

    porcoes_txt, origem_porcoes = _origem_porcoes(analise.porcoes_receita, analise.porcoes_delivery)
    cmv_por_porcao = custo_total_exato / analise.porcoes_efetivas
    resultado: dict[str, Any] = {
        "situacao": "aceito",
        "prato": analise.prato,
        "porcoes": porcoes_txt,
        "origem_porcoes": origem_porcoes,
        "reservas": [
            {"ingrediente": e.ingrediente, "quantidade": _quantidade(e.usar_na_base_item, e.item.base)}
            for e in analise.na_despensa
        ]
        + [
            {"ingrediente": x.ingrediente, "quantidade": f"{_quantidade(x.usar_do_extra, x.base)} (extra)"}
            for x in analise.no_extra
        ],
        "compras": [
            {
                "ingrediente": c["ingrediente"],
                "pacote": _quantidade(c["quantidade_pacote"], c["base"]),
                "usado_na_receita": _quantidade(c["quantidade_usada"], c["base"]),
                "sobra_para_outros_pratos": _quantidade(c["sobra"], c["base"]),
                "preco_pacote": em_reais(c["preco_pacote"]),
                "origem_preco": (
                    "estimado pela web (confirmar no mercado)"
                    if c["estimativa"]
                    else "informado pela Dona Maria"
                ),
            }
            for c in compras_validadas
        ],
        "custo_compras": em_reais(custo_compras),
        "saldo_restante": em_reais(saldo_restante),
        "custo_total_receita": em_reais(custo_total_exato),
        "custo_por_porcao": em_reais(cmv_por_porcao),
        "aviso": _AVISO_CUSTOS_FORA,
    }
    if analise.url_receita:
        resultado["url_receita"] = analise.url_receita
    if analise.conversoes_caseiras:
        resultado["conversoes_medidas"] = [c.observacao for c in analise.conversoes_caseiras]
    estimadas = [c["ingrediente"] for c in compras_validadas if c["estimativa"]]
    if estimadas:
        resultado["aviso_estimativa"] = (
            f"Há compra(s) com preço estimado pela web ({', '.join(estimadas)}). "
            "Confirme o valor real no mercado antes de fechar o cardápio."
        )
    avisos_extra = [
        f"{r.rotulo} tem ressalva ({r.frase_original}), confirmada por ela para {analise.prato}."
        for r in analise.ressalvas_confirmadas
    ]
    if avisos_extra:
        resultado["avisos"] = avisos_extra
    return resultado


def desfazer_prato(
    banco: str | Path,
    nome_prato: str,
    ja_comprou: bool = False,
) -> dict[str, Any]:
    """Desfaz um prato aceito. Se `ja_comprou=True`, o gasto fica e o pacote vai ao estoque extra."""
    prato_nome = (nome_prato or "").strip()
    if not prato_nome:
        return _erro_no_pedido("Informe o nome do prato a desfazer.")

    estado = Estado(banco)
    with estado.transacao() as con:
        prato = estado.buscar_prato_aceito(prato_nome, con)
        if prato is None:
            return {
                "situacao": "nao_encontrado",
                "motivo": f"Não encontrei {prato_nome!r} entre os pratos aceitos.",
            }

        reservas = estado.reservas_do_prato(con, prato.id)
        compras = estado.compras_do_prato(con, prato.id)
        extras_disp = estado.estoque_extra_disponivel(con)

        if not ja_comprou:
            for compra in compras:
                if compra.sobra <= 0:
                    continue
                chave = (normalizar_chave(compra.ingrediente), compra.base)
                atual = extras_disp.get(chave)
                disponivel = Decimal("0") if atual is None else atual.quantidade
                if disponivel < compra.sobra:
                    dependentes = estado.pratos_dependentes_de_extra(con, compra.ingrediente, compra.base, prato.id)
                    motivo_dep = ", ".join(dependentes) if dependentes else "outro prato aceito"
                    return {
                        "situacao": "impedido_por_dependencia",
                        "prato": prato.nome,
                        "motivo": (
                            f"Não dá para desfazer {prato.nome} agora porque a sobra de {compra.ingrediente} "
                            f"já está reservada por: {motivo_dep}. Desfaça esse prato antes."
                        ),
                    }
            for compra in compras:
                if compra.sobra > 0:
                    estado.remover_estoque_extra(con, compra.ingrediente, compra.base, compra.sobra)
            adicionado: list[dict[str, str]] = []
        else:
            adicionado = []
            for compra in compras:
                con.execute("UPDATE compras_prato SET efetivada = 1 WHERE id = ?", (compra.id,))
                if compra.quantidade_usada > 0:
                    estado.adicionar_estoque_extra(
                        con,
                        compra.ingrediente,
                        compra.base,
                        compra.quantidade_usada,
                        compra.custo_unitario,
                        origem=f"compra mantida de {prato.nome}",
                    )
                adicionado.append(
                    {
                        "ingrediente": compra.ingrediente,
                        "quantidade": _quantidade(compra.quantidade_pacote, compra.base),
                    }
                )

        con.execute("DELETE FROM reservas_estoque WHERE prato_id = ?", (prato.id,))
        con.execute(
            "UPDATE pratos SET status = 'desfeito', atualizado_em = ? WHERE id = ?",
            (_agora_utc(), prato.id),
        )
        saldo_atual = estado.saldo_disponivel(con)

    ja_comprou_txt = "nao_se_aplica" if not compras else ("sim" if ja_comprou else "nao")
    resposta: dict[str, Any] = {
        "situacao": "desfeito",
        "prato": prato.nome,
        "ja_comprou": ja_comprou_txt,
        "saldo_disponivel": em_reais(saldo_atual),
        "estoque_devolvido": [
            {"ingrediente": r.ingrediente, "quantidade": _quantidade(r.quantidade, r.base)}
            for r in reservas
        ],
    }
    if adicionado:
        resposta["adicionado_a_despensa"] = adicionado
    return resposta


def calcular_precos(banco: str | Path, nome_prato: str) -> dict[str, Any]:
    """R5, R9 e R10: CMV por porção, preço mínimo e 3 cenários (20%, 30%, 40%). Só prato aceito."""
    prato_nome = (nome_prato or "").strip()
    if not prato_nome:
        return _erro_no_pedido("Informe o nome do prato.")

    estado = Estado(banco)
    prato = estado.buscar_prato_aceito(prato_nome)
    if prato is None:
        return {
            "situacao": "prato_nao_aceito",
            "motivo": f"{prato_nome!r} ainda não está aceito no cardápio. Aceite o prato antes de calcular o preço.",
        }

    prec = calcular_cmv_e_precos(prato.custo_total_exato, prato.porcoes_efetivas)
    itens = estado.itens_do_prato(None, prato.id)
    compras = estado.compras_do_prato(None, prato.id)
    estimadas_chaves = {normalizar_chave(c.ingrediente) for c in compras if c.estimativa}
    detalhamento: list[dict[str, str]] = []
    estimadas_nomes: list[str] = []
    for item in itens:
        linha_det: dict[str, str] = {
            "ingrediente": item.ingrediente,
            "origem": item.origem,
            "subtotal": em_reais(item.subtotal_exato),
            "conta": (
                f"{_quantidade(item.quantidade, item.base)} × "
                f"{em_reais_exato(item.custo_unitario)} por {item.base} = {em_reais(item.subtotal_exato)}"
            ),
        }
        if item.origem == "compra" and normalizar_chave(item.ingrediente) in estimadas_chaves:
            linha_det["observacao"] = "preço estimado pela web — confirmar no mercado"
            estimadas_nomes.append(item.ingrediente)
        detalhamento.append(linha_det)
    resposta: dict[str, Any] = {
        "situacao": "calculado",
        "prato": prato.nome,
        "porcoes": numero(prato.porcoes_efetivas, casas=0),
        "detalhamento_custo": detalhamento,
        "custo_total_receita": em_reais(prec.custo_total_exato),
        "custo_por_porcao": em_reais(prec.cmv_por_porcao_exato),
        "custo_por_porcao_exato": em_reais_exato(prec.cmv_por_porcao_exato),
        "preco_minimo": {
            "cenario": prec.minimo.nome,
            "preco": em_reais(prec.minimo.preco),
            "taxa_10_porcento": em_reais(prec.minimo.taxa),
            "lucro": em_reais(prec.minimo.lucro),
        },
        "cenarios": [
            {
                "cenario": c.nome,
                "preco": em_reais(c.preco),
                "taxa_10_porcento": em_reais(c.taxa),
                "lucro": em_reais(c.lucro),
            }
            for c in prec.cenarios
        ],
        "aviso": _AVISO_CUSTOS_FORA,
    }
    if prato.url_receita:
        resposta["url_receita"] = prato.url_receita
    if estimadas_nomes:
        resposta["aviso_estimativa"] = (
            f"Há compra(s) com preço estimado pela web ({', '.join(estimadas_nomes)}). "
            "Confirme o valor real no mercado antes de fechar o cardápio."
        )
    if itens:
        soma_arredondada = sum((centavos(i.subtotal_exato) for i in itens), Decimal("0"))
        if soma_arredondada != centavos(prec.custo_total_exato):
            resposta["aviso_arredondamento"] = (
                "A soma das parcelas arredondadas difere em centavos do total porque o total "
                "é arredondado apenas no final a partir da soma exata."
            )
    if prato.preco_definido is not None:
        resposta["preco_definido"] = em_reais(prato.preco_definido)
    return resposta


def definir_preco(
    banco: str | Path,
    nome_prato: str,
    preco: object,
    confirmar_prejuizo: bool = False,
) -> dict[str, Any]:
    """Salva o preço escolhido pela Dona Maria. Recusa abaixo do mínimo sem confirmação explícita."""
    prato_nome = (nome_prato or "").strip()
    if not prato_nome:
        return _erro_no_pedido("Informe o nome do prato.")

    estado = Estado(banco)
    prato = estado.buscar_prato_aceito(prato_nome)
    if prato is None:
        return {
            "situacao": "prato_nao_aceito",
            "motivo": f"{prato_nome!r} ainda não está aceito no cardápio. Aceite o prato antes de definir o preço.",
        }

    try:
        preco_dec = para_decimal(preco)
    except ValueError:
        return _erro_no_pedido(f"O preço precisa ser um número, e veio {preco!r}.")
    if preco_dec <= 0:
        return _erro_no_pedido("O preço precisa ser maior que zero.")

    prec = calcular_cmv_e_precos(prato.custo_total_exato, prato.porcoes_efetivas)
    preco_val, taxa, lucro, margem = avaliar_preco_escolhido(prec.cmv_por_porcao_exato, preco_dec)
    margem_pct = f"{numero(margem * Decimal('100'), casas=1)}%"

    if preco_val < prec.minimo.preco and not confirmar_prejuizo:
        prejuizo = em_reais(abs(lucro))
        return {
            "situacao": "preco_abaixo_do_minimo",
            "prato": prato.nome,
            "preco_tentado": em_reais(preco_val),
            "preco_minimo": em_reais(prec.minimo.preco),
            "custo_por_porcao": em_reais(prec.cmv_por_porcao_exato),
            "taxa_10_porcento": em_reais(taxa),
            "prejuizo_por_porcao": prejuizo,
            "falta_perguntar": (
                f"se ela realmente quer vender {prato.nome} por {em_reais(preco_val)}, "
                f"tendo prejuízo de {prejuizo} por porção (abaixo do mínimo de {em_reais(prec.minimo.preco)})"
            ),
        }

    estado.definir_preco_prato(prato.nome, preco_val)
    resposta: dict[str, Any] = {
        "situacao": "definido",
        "prato": prato.nome,
        "preco": em_reais(preco_val),
        "custo_por_porcao": em_reais(prec.cmv_por_porcao_exato),
        "taxa_10_porcento": em_reais(taxa),
        "margem_liquida": margem_pct,
        "aviso_custos_fora": _AVISO_CUSTOS_FORA,
    }
    if lucro < 0:
        resposta["prejuizo_por_porcao"] = em_reais(abs(lucro))
        resposta["aviso"] = (
            f"Preço abaixo do mínimo ({em_reais(prec.minimo.preco)}) confirmado por ela. "
            f"Prejuízo de {em_reais(abs(lucro))} por porção."
        )
    else:
        resposta["lucro"] = em_reais(lucro)
    return resposta


def consultar_cardapio(banco: str | Path) -> dict[str, Any]:
    """Resumo completo do cardápio de lançamento: pratos aceitos, saldo, sobras e respostas da cozinha."""
    estado = Estado(banco)
    pratos = estado.listar_pratos_aceitos()
    extras = estado.estoque_extra_disponivel()
    saldo = estado.saldo_disponivel()
    respostas = estado.listar_respostas()

    pratos_fmt: list[dict[str, Any]] = []
    for prato in pratos:
        prec = calcular_cmv_e_precos(prato.custo_total_exato, prato.porcoes_efetivas)
        compras = estado.compras_do_prato(None, prato.id)
        item_prato: dict[str, Any] = {
            "prato": prato.nome,
            "porcoes": numero(prato.porcoes_efetivas, casas=0),
            "custo_total_receita": em_reais(prec.custo_total_exato),
            "custo_por_porcao": em_reais(prec.cmv_por_porcao_exato),
            "preco_minimo": em_reais(prec.minimo.preco),
        }
        if prato.url_receita:
            item_prato["url_receita"] = prato.url_receita
        if prato.preco_definido is not None:
            preco_val, taxa, lucro, margem = avaliar_preco_escolhido(prec.cmv_por_porcao_exato, prato.preco_definido)
            item_prato["preco_definido"] = em_reais(preco_val)
            item_prato["taxa_10_porcento"] = em_reais(taxa)
            item_prato["margem_liquida"] = f"{numero(margem * Decimal('100'), casas=1)}%"
            if lucro < 0:
                item_prato["prejuizo_por_porcao"] = em_reais(abs(lucro))
            else:
                item_prato["lucro"] = em_reais(lucro)
        else:
            item_prato["preco_definido"] = "ainda não definido"
        if compras:
            item_prato["compras"] = [
                {
                    "ingrediente": c.ingrediente,
                    "pacote": _quantidade(c.quantidade_pacote, c.base),
                    "preco_pacote": em_reais(c.preco_pacote),
                    "origem_preco": (
                        "estimado pela web (confirmar no mercado)"
                        if c.estimativa
                        else "informado pela Dona Maria"
                    ),
                }
                for c in compras
            ]
            if any(c.estimativa for c in compras):
                item_prato["aviso_estimativa"] = "Contém preço estimado pela web — confirmar no mercado."
        pratos_fmt.append(item_prato)

    return {
        "situacao": "cardapio",
        "pratos_aceitos": pratos_fmt,
        "saldo_disponivel": em_reais(saldo),
        "estoque_extra": [
            {
                "ingrediente": extra.ingrediente,
                "disponivel": _quantidade(extra.quantidade, extra.base),
                "custo_unitario": f"{em_reais_exato(extra.custo_unitario)} por {extra.base}",
            }
            for extra in extras.values()
        ],
        "cozinha": [
            {
                "item": r.rotulo,
                "categoria": r.categoria.value,
                "status": r.status.value,
                "frase_original": r.frase_original,
            }
            for r in respostas
            if r.categoria is not Categoria.PREFERENCIA
        ],
        "preferencias": [
            {
                "item": r.rotulo,
                "status": r.status.value,
                "frase_original": r.frase_original,
            }
            for r in respostas
            if r.categoria is Categoria.PREFERENCIA
        ],
    }
