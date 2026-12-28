"""Regras de cardápio: aceitar/desfazer pratos em transação, CMV e cenários de preço.

Regras do PRD que moram aqui:
  R5: CMV por porção = soma de (quantidade usada × custo unitário) ÷ porções.
  R6: no CMV entra a parte usada; no orçamento sai o pacote inteiro.
  R7: aceitar reserva estoque e desconta compra; desfazer devolve os dois (salvo se já comprou).
  R8: o orçamento global vale para todos os pratos juntos.
  R9/R10: preço mínimo (arredondado para cima) + cenários de margem configurados em `precos.py`.

Toda persistência SQLite passa pelos métodos de `Estado` (nenhum SQL bruto neste módulo).
Nenhum valor sai como número cru (int/float): todo texto sai pronto para o modelo repetir.
"""

import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from sabor.despensa import Despensa, ErroPlanilha, carregar
from sabor.dinheiro import centavos, centavos_para_cima, em_reais, em_reais_exato, numero
from sabor.estado import Categoria, CompraPrato, Estado, normalizar_chave
from sabor.formatacao import (
    buscar_por_nome,
    erro_na_planilha,
    erro_no_pedido,
    formatar_quantidade,
    origem_porcoes,
)
from sabor.precos import (
    CHAVE_TAXA_DELIVERY,
    avaliar_preco_escolhido,
    calcular_cmv_e_precos,
    prejuizo_por_porcao_exato,
)
from sabor.unidades import GRAMA, UNIDADE, ErroUnidade, interpretar_unidade, para_decimal
from sabor.viabilidade import AnaliseReceita, ErroPedido, analisar_receita, formatar_analise

_AVISO_CUSTOS_FORA = (
    "Esse custo por porção não inclui gás, embalagem nem o seu tempo de preparo."
)


@dataclass(frozen=True)
class _CompraValidada:
    ingrediente: str
    base: str
    quantidade_pacote: Decimal
    quantidade_usada: Decimal
    sobra: Decimal
    preco_pacote: Decimal
    custo_unitario: Decimal
    estimativa: bool


def _origem_preco_texto(estimativa: bool) -> str:
    return "estimado pela web (confirmar no mercado)" if estimativa else "informado pela Dona Maria"


def _preparar_compras(
    despensa: Despensa,
    compras: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Valida campos básicos e detecta duplicatas na mesma (chave, base)."""
    preparadas: list[dict[str, Any]] = []
    vistas: set[tuple[str, str]] = set()
    for entrada in compras or []:
        nome_c = str(entrada.get("ingrediente") or "").strip()
        if not nome_c:
            raise ErroPedido("Cada compra precisa informar o ingrediente.")
        un_pac = str(entrada.get("unidade") or "").strip()
        if not un_pac:
            raise ErroPedido(f"Informe a unidade do pacote comprado para {nome_c}.")
        try:
            medida_pac = interpretar_unidade(un_pac, f"na compra de {nome_c}")
        except ErroUnidade as erro:
            raise ErroPedido(str(erro)) from None

        chave_c = normalizar_chave(nome_c)
        chaves_alias = [chave_c]
        achados_c = despensa.procurar(nome_c)
        if len(achados_c) == 1:
            chave_item = normalizar_chave(achados_c[0].nome)
            if chave_item != chave_c:
                chaves_alias.append(chave_item)
        for ch in chaves_alias:
            if (ch, medida_pac.base) in vistas:
                raise ErroPedido(f"A compra de {nome_c!r} foi informada mais de uma vez.")
            vistas.add((ch, medida_pac.base))
        preparadas.append(
            {
                "entrada": entrada,
                "nome": nome_c,
                "chave": chave_c,
                "aliases": tuple(chaves_alias),
                "medida": medida_pac,
            }
        )
    return preparadas


def _escolher_compra(
    falta_nome: str,
    falta_base: str,
    preparadas: list[dict[str, Any]],
    usadas: set[int],
    peso_salvo: Decimal | None,
) -> dict[str, Any] | None:
    chave_falta = normalizar_chave(falta_nome)
    livres = [p for p in preparadas if id(p["entrada"]) not in usadas]

    # 1. Mesma base e mesmo nome/alias.
    for p in livres:
        if p["medida"].base == falta_base and chave_falta in p["aliases"]:
            return p

    # 2. Mesma base com variação de plural/preposição.
    candidatas_mesma_base = buscar_por_nome(
        falta_nome, [p for p in livres if p["medida"].base == falta_base], lambda p: p["nome"]
    )
    if len(candidatas_mesma_base) == 1:
        return candidatas_mesma_base[0]

    # 3. Conversão g/un quando há peso salvo para o item.
    if peso_salvo is not None:
        outra_base = UNIDADE if falta_base == GRAMA else (GRAMA if falta_base == UNIDADE else None)
        if outra_base is not None:
            for p in livres:
                if p["medida"].base == outra_base and chave_falta in p["aliases"]:
                    return p
            candidatas_conv = buscar_por_nome(
                falta_nome, [p for p in livres if p["medida"].base == outra_base], lambda p: p["nome"]
            )
            if len(candidatas_conv) == 1:
                return candidatas_conv[0]

    # 4. Mesmo nome em base incompatível (para devolver erro claro de unidade).
    for p in livres:
        if chave_falta in p["aliases"]:
            return p
    return None


def _validar_compras(
    estado: Estado,
    con: sqlite3.Connection,
    despensa: Despensa,
    analise: AnaliseReceita,
    compras: list[dict[str, Any]] | None,
) -> tuple[list[_CompraValidada], list[str]]:
    preparadas = _preparar_compras(despensa, compras)
    entradas_usadas: set[int] = set()
    faltando_preco: list[str] = []
    validadas: list[_CompraValidada] = []

    for falta in analise.falta_comprar:
        peso_salvo_obj = (
            estado.buscar_peso_unidade(falta.item_despensa.nome, con)
            if falta.item_despensa is not None
            else None
        )
        peso_salvo = peso_salvo_obj.peso_g if peso_salvo_obj is not None else None
        escolhida = _escolher_compra(falta.ingrediente, falta.base, preparadas, entradas_usadas, peso_salvo)
        if escolhida is None:
            faltando_preco.append(
                f"tamanho do pacote e preço de {falta.ingrediente} "
                f"(precisa de {formatar_quantidade(falta.quantidade, falta.base)})"
            )
            continue
        entrada = escolhida["entrada"]
        medida_pac = escolhida["medida"]
        entradas_usadas.add(id(entrada))

        try:
            qtd_pac = para_decimal(entrada.get("quantidade_pacote"))
            preco_pac = para_decimal(entrada.get("preco_pacote"))
        except ValueError:
            raise ErroPedido(
                f"Quantidade e preço do pacote de {falta.ingrediente} precisam ser números válidos."
            ) from None
        if qtd_pac <= 0 or preco_pac <= 0:
            raise ErroPedido(
                f"Quantidade e preço do pacote de {falta.ingrediente} precisam ser maiores que zero."
            )

        if medida_pac.base == falta.base:
            qtd_pac_base = qtd_pac * medida_pac.fator
        elif peso_salvo is not None and {medida_pac.base, falta.base} == {GRAMA, UNIDADE}:
            if medida_pac.base == UNIDADE and falta.base == GRAMA:
                qtd_pac_base = qtd_pac * peso_salvo
            else:
                qtd_pac_base = (qtd_pac * medida_pac.fator) / peso_salvo
        else:
            raise ErroPedido(
                f"A compra de {falta.ingrediente} veio em {medida_pac.base}, "
                f"mas a receita precisa em {falta.base}."
            )

        if qtd_pac_base < falta.quantidade:
            raise ErroPedido(
                f"O pacote de {falta.ingrediente} ({formatar_quantidade(qtd_pac_base, falta.base)}) "
                f"não cobre os {formatar_quantidade(falta.quantidade, falta.base)} que faltam."
            )

        estimativa_bruta = entrada.get("estimativa", False)
        if not isinstance(estimativa_bruta, bool):
            raise ErroPedido(
                f"O campo 'estimativa' na compra de {falta.ingrediente} precisa ser verdadeiro ou falso."
            )

        custo_unit = preco_pac / qtd_pac_base
        validadas.append(
            _CompraValidada(
                ingrediente=falta.ingrediente,
                base=falta.base,
                quantidade_pacote=qtd_pac_base,
                quantidade_usada=falta.quantidade,
                sobra=qtd_pac_base - falta.quantidade,
                preco_pacote=preco_pac,
                custo_unitario=custo_unit,
                estimativa=estimativa_bruta,
            )
        )
    for entrada in compras or []:
        if id(entrada) not in entradas_usadas:
            nome_extra = str(entrada.get("ingrediente") or "").strip()
            raise ErroPedido(
                f"A compra de {nome_extra!r} não corresponde a nenhum ingrediente faltante nesta receita."
            )
    return validadas, faltando_preco


def _persistir_prato_aceito(
    estado: Estado,
    con: sqlite3.Connection,
    analise: AnaliseReceita,
    compras_validadas: list[_CompraValidada],
    custo_total_exato: Decimal,
    custo_compras: Decimal,
) -> None:
    prato_id = estado.inserir_prato_aceito(
        con,
        chave=normalizar_chave(analise.prato),
        nome=analise.prato,
        porcoes_receita=analise.porcoes_receita,
        porcoes_delivery=analise.porcoes_delivery,
        porcoes_efetivas=analise.porcoes_efetivas,
        custo_total_exato=custo_total_exato,
        custo_compras=custo_compras,
        url_receita=analise.url_receita,
    )

    for entry in analise.na_despensa:
        estado.registrar_reserva(
            con,
            prato_id=prato_id,
            origem="despensa",
            ingrediente=entry.item.nome,
            base=entry.item.base,
            quantidade=entry.usar_na_base_item,
        )
        if entry.item.base == UNIDADE and entry.base_comparacao == GRAMA and entry.peso_salvo is not None:
            qtd_item = entry.usar_da_despensa
            base_item = GRAMA
            unit_item = entry.item.custo_unitario / entry.peso_salvo.peso_g
        else:
            qtd_item = entry.usar_na_base_item
            base_item = entry.item.base
            unit_item = entry.item.custo_unitario
        estado.registrar_item_prato(
            con,
            prato_id=prato_id,
            ingrediente=entry.item.nome,
            origem="despensa",
            quantidade=qtd_item,
            base=base_item,
            custo_unitario=unit_item,
            subtotal_exato=(entry.usar_na_base_item * entry.item.preco_total) / entry.item.comprado,
        )

    for extra in analise.no_extra:
        chave_lote = normalizar_chave(extra.chave_extra or extra.ingrediente)
        estado.registrar_reserva(
            con,
            prato_id=prato_id,
            origem="extra",
            ingrediente=chave_lote,
            base=extra.base,
            quantidade=extra.usar_do_extra,
        )
        fatias = extra.fatias or ((extra.usar_do_extra, extra.custo_unitario),)
        for qtd_fatia, custo_fatia in fatias:
            estado.registrar_item_prato(
                con,
                prato_id=prato_id,
                ingrediente=extra.ingrediente,
                origem="extra",
                quantidade=qtd_fatia,
                base=extra.base,
                custo_unitario=custo_fatia,
                subtotal_exato=qtd_fatia * custo_fatia,
            )

    for compra in compras_validadas:
        compra_id = estado.registrar_compra_prato(
            con,
            prato_id=prato_id,
            ingrediente=normalizar_chave(compra.ingrediente),
            base=compra.base,
            quantidade_pacote=compra.quantidade_pacote,
            quantidade_usada=compra.quantidade_usada,
            sobra=compra.sobra,
            preco_pacote=compra.preco_pacote,
            custo_unitario=compra.custo_unitario,
            estimativa=compra.estimativa,
        )
        estado.registrar_item_prato(
            con,
            prato_id=prato_id,
            ingrediente=compra.ingrediente,
            origem="compra",
            quantidade=compra.quantidade_usada,
            base=compra.base,
            custo_unitario=compra.custo_unitario,
            subtotal_exato=(compra.quantidade_usada * compra.preco_pacote) / compra.quantidade_pacote,
        )
        if compra.sobra > 0:
            estado.adicionar_estoque_extra(
                con,
                compra.ingrediente,
                compra.base,
                compra.sobra,
                compra.custo_unitario,
                origem=f"sobra de {analise.prato}",
                compra_id=compra_id,
            )


def _formatar_prato_aceito(
    analise: AnaliseReceita,
    compras_validadas: list[_CompraValidada],
    custo_compras: Decimal,
    saldo_restante: Decimal,
    custo_total_exato: Decimal,
) -> dict[str, Any]:
    porcoes_txt, origem_txt = origem_porcoes(analise.porcoes_receita, analise.porcoes_delivery)
    cmv_por_porcao = custo_total_exato / analise.porcoes_efetivas
    resultado: dict[str, Any] = {
        "situacao": "aceito",
        "prato": analise.prato,
        "porcoes": porcoes_txt,
        "origem_porcoes": origem_txt,
        "reservas": [
            {"ingrediente": e.ingrediente, "quantidade": formatar_quantidade(e.usar_na_base_item, e.item.base)}
            for e in analise.na_despensa
        ]
        + [
            {"ingrediente": x.ingrediente, "quantidade": f"{formatar_quantidade(x.usar_do_extra, x.base)} (extra)"}
            for x in analise.no_extra
        ],
        "compras": [
            {
                "ingrediente": c.ingrediente,
                "pacote": formatar_quantidade(c.quantidade_pacote, c.base),
                "usado_na_receita": formatar_quantidade(c.quantidade_usada, c.base),
                "sobra_para_outros_pratos": formatar_quantidade(c.sobra, c.base),
                "preco_pacote": em_reais(c.preco_pacote),
                "origem_preco": _origem_preco_texto(c.estimativa),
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
    estimadas = [c.ingrediente for c in compras_validadas if c.estimativa]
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


def _reverter_compras(
    estado: Estado,
    con: sqlite3.Connection,
    prato_id: int,
    prato_nome: str,
    compras: tuple[CompraPrato, ...],
) -> dict[str, Any] | None:
    extras_disp = estado.estoque_extra_disponivel(con)
    for compra in compras:
        if compra.sobra <= 0:
            continue
        atual = extras_disp.get((normalizar_chave(compra.ingrediente), compra.base))
        disponivel = Decimal("0") if atual is None else atual.quantidade
        if disponivel < compra.sobra or estado.lote_em_uso(
            con, compra.id, compra.ingrediente, compra.base
        ):
            dependentes = estado.pratos_dependentes_de_extra(con, compra.ingrediente, compra.base, prato_id)
            motivo_dep = ", ".join(dependentes) if dependentes else "outro prato aceito"
            return {
                "situacao": "impedido_por_dependencia",
                "prato": prato_nome,
                "motivo": (
                    f"Não dá para desfazer {prato_nome} agora porque a sobra de {compra.ingrediente} "
                    f"já está reservada por: {motivo_dep}. Desfaça esse prato antes."
                ),
            }
    for compra in compras:
        if compra.sobra > 0:
            estado.remover_estoque_extra(
                con, compra.ingrediente, compra.base, compra.sobra, compra_id=compra.id
            )
    return None


def _efetivar_compras(
    estado: Estado,
    con: sqlite3.Connection,
    prato_nome: str,
    compras: tuple[CompraPrato, ...],
) -> list[dict[str, str]]:
    adicionado: list[dict[str, str]] = []
    for compra in compras:
        estado.efetivar_compra_prato(con, compra.id)
        if compra.quantidade_usada > 0:
            estado.adicionar_estoque_extra(
                con,
                compra.ingrediente,
                compra.base,
                compra.quantidade_usada,
                compra.custo_unitario,
                origem=f"compra mantida de {prato_nome}",
                compra_id=compra.id,
            )
        adicionado.append(
            {
                "ingrediente": compra.ingrediente,
                "quantidade": formatar_quantidade(compra.quantidade_pacote, compra.base),
            }
        )
    return adicionado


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
    """Confere tudo de novo, reserva estoque, desconta compras e grava o prato em transação única."""
    prato = (nome_prato or "").strip()
    if not prato:
        return erro_no_pedido("Informe o nome do prato.")

    estado = Estado(banco)
    with estado.transacao() as con:
        if estado.buscar_prato_aceito(prato, con) is not None:
            return erro_no_pedido(f"{prato!r} já está aceito no cardápio.")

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
                despensa=despensa,
                estado=estado,
                con=con,
            )
        except ErroPedido as erro:
            return erro_no_pedido(str(erro))
        except (ErroPlanilha, ErroUnidade) as erro:
            return erro_na_planilha(str(erro))
        except OSError as erro:
            return erro_na_planilha(f"Não consegui abrir a planilha: {erro}")

        if analise.situacao != "viavel":
            return formatar_analise(analise)

        try:
            compras_validadas, faltando_preco = _validar_compras(estado, con, despensa, analise, compras)
        except ErroPedido as erro:
            return erro_no_pedido(str(erro))

        if faltando_preco:
            return {
                "situacao": "falta_informacao",
                "prato": analise.prato,
                "falta_perguntar": faltando_preco,
                "falta_comprar": [
                    {
                        "ingrediente": f.ingrediente,
                        "quantidade": formatar_quantidade(f.quantidade, f.base),
                        "motivo": f.motivo,
                    }
                    for f in analise.falta_comprar
                ],
            }

        custo_compras = sum((c.preco_pacote for c in compras_validadas), Decimal("0"))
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

        custo_total_exato = (
            sum(
                ((e.usar_na_base_item * e.item.preco_total) / e.item.comprado for e in analise.na_despensa),
                Decimal("0"),
            )
            + sum((x.subtotal_exato for x in analise.no_extra), Decimal("0"))
            + sum(
                ((c.quantidade_usada * c.preco_pacote) / c.quantidade_pacote for c in compras_validadas),
                Decimal("0"),
            )
        )
        if custo_total_exato <= 0:
            return erro_no_pedido("O custo total da receita precisa ser maior que zero para entrar no cardápio.")
        _persistir_prato_aceito(estado, con, analise, compras_validadas, custo_total_exato, custo_compras)
        saldo_restante = estado.saldo_disponivel(con)

    return _formatar_prato_aceito(analise, compras_validadas, custo_compras, saldo_restante, custo_total_exato)


def _particionar_compras_ao_desfazer(
    compras: tuple[CompraPrato, ...],
    ja_comprou: bool,
    compras_ja_feitas: list[str] | tuple[str, ...] | None,
) -> tuple[tuple[CompraPrato, ...], tuple[CompraPrato, ...]]:
    """Divide compras em (a_efetivar, a_reverter), aceitando lista parcial por ingrediente."""
    itens_informados = [str(item).strip() for item in (compras_ja_feitas or []) if str(item).strip()]
    if not itens_informados:
        return (compras, ()) if ja_comprou else ((), compras)
    if not compras:
        raise ErroPedido("Este prato não possui compras complementares registradas.")

    efetivar_ids: set[int] = set()
    for nome in itens_informados:
        chave = normalizar_chave(nome)
        exatas = [c for c in compras if normalizar_chave(c.ingrediente) == chave]
        if len(exatas) == 1:
            efetivar_ids.add(exatas[0].id)
            continue
        candidatas = buscar_por_nome(nome, compras, lambda c: c.ingrediente)
        if not candidatas:
            raise ErroPedido(f"{nome!r} não está entre as compras deste prato.")
        if len(candidatas) > 1:
            nomes = ", ".join(c.ingrediente for c in candidatas)
            raise ErroPedido(f"{nome!r} é ambíguo entre as compras deste prato: {nomes}.")
        efetivar_ids.add(candidatas[0].id)

    a_efetivar = tuple(c for c in compras if c.id in efetivar_ids)
    a_reverter = tuple(c for c in compras if c.id not in efetivar_ids)
    return a_efetivar, a_reverter


def desfazer_prato(
    banco: str | Path,
    nome_prato: str,
    ja_comprou: bool = False,
    compras_ja_feitas: list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Desfaz um prato aceito. Aceita `ja_comprou` (tudo/nada) ou `compras_ja_feitas` (parcial)."""
    prato_nome = (nome_prato or "").strip()
    if not prato_nome:
        return erro_no_pedido("Informe o nome do prato a desfazer.")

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
        try:
            a_efetivar, a_reverter = _particionar_compras_ao_desfazer(
                compras, ja_comprou, compras_ja_feitas
            )
        except ErroPedido as erro:
            return erro_no_pedido(str(erro))

        # Verifica e reverte primeiro para nunca mutar efetivações se houver dependência.
        if a_reverter:
            bloqueio = _reverter_compras(estado, con, prato.id, prato.nome, a_reverter)
            if bloqueio is not None:
                return bloqueio
        adicionado = _efetivar_compras(estado, con, prato.nome, a_efetivar) if a_efetivar else []

        estado.marcar_prato_desfeito(con, prato.id)
        saldo_atual = estado.saldo_disponivel(con)

    if not compras:
        ja_comprou_txt = "nao_se_aplica"
    elif a_efetivar and a_reverter:
        ja_comprou_txt = "parcial"
    elif a_efetivar:
        ja_comprou_txt = "sim"
    else:
        ja_comprou_txt = "nao"

    resposta: dict[str, Any] = {
        "situacao": "desfeito",
        "prato": prato.nome,
        "ja_comprou": ja_comprou_txt,
        "saldo_disponivel": em_reais(saldo_atual),
        "estoque_devolvido": [
            {"ingrediente": r.ingrediente, "quantidade": formatar_quantidade(r.quantidade, r.base)}
            for r in reservas
        ],
    }
    if adicionado:
        resposta["adicionado_a_despensa"] = adicionado
    if ja_comprou_txt == "parcial":
        resposta["compras_estornadas"] = [
            {
                "ingrediente": c.ingrediente,
                "quantidade": formatar_quantidade(c.quantidade_pacote, c.base),
            }
            for c in a_reverter
        ]
    return resposta


def calcular_precos(banco: str | Path, nome_prato: str) -> dict[str, Any]:
    """R5, R9 e R10: CMV por porção, preço mínimo e cenários de margem. Só prato aceito."""
    prato_nome = (nome_prato or "").strip()
    if not prato_nome:
        return erro_no_pedido("Informe o nome do prato.")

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
                f"{formatar_quantidade(item.quantidade, item.base)} × "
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
            CHAVE_TAXA_DELIVERY: em_reais(prec.minimo.taxa),
            "lucro": em_reais(prec.minimo.lucro),
        },
        "cenarios": [
            {
                "cenario": c.nome,
                "preco": em_reais(c.preco),
                CHAVE_TAXA_DELIVERY: em_reais(c.taxa),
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
        return erro_no_pedido("Informe o nome do prato.")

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
        return erro_no_pedido(f"O preço precisa ser um número, e veio {preco!r}.")
    if preco_dec <= 0 or centavos(preco_dec) <= 0:
        return erro_no_pedido("O preço precisa ser de pelo menos R$ 0,01.")

    prec = calcular_cmv_e_precos(prato.custo_total_exato, prato.porcoes_efetivas)
    preco_val, taxa, lucro, margem = avaliar_preco_escolhido(prec.cmv_por_porcao_exato, preco_dec)
    eh_prejuizo = preco_val < prec.minimo.preco
    prej_exato = prejuizo_por_porcao_exato(prec.cmv_por_porcao_exato, preco_val)
    prejuizo_fmt = em_reais(centavos_para_cima(prej_exato)) if eh_prejuizo else ""
    margem_pct = f"{numero(margem * Decimal('100'), casas=1)}%"

    if eh_prejuizo and not confirmar_prejuizo:
        return {
            "situacao": "preco_abaixo_do_minimo",
            "prato": prato.nome,
            "preco_tentado": em_reais(preco_val),
            "preco_minimo": em_reais(prec.minimo.preco),
            "custo_por_porcao": em_reais(prec.cmv_por_porcao_exato),
            CHAVE_TAXA_DELIVERY: em_reais(taxa),
            "prejuizo_por_porcao": prejuizo_fmt,
            "falta_perguntar": (
                f"se ela realmente quer vender {prato.nome} por {em_reais(preco_val)}, "
                f"tendo prejuízo de {prejuizo_fmt} por porção (abaixo do mínimo de {em_reais(prec.minimo.preco)})"
            ),
        }

    atualizado = estado.definir_preco_prato(prato.nome, preco_val)
    if atualizado is None:
        return {
            "situacao": "prato_nao_aceito",
            "motivo": f"{prato.nome!r} não está mais aceito no cardápio.",
        }
    resposta: dict[str, Any] = {
        "situacao": "definido",
        "prato": prato.nome,
        "preco": em_reais(preco_val),
        "custo_por_porcao": em_reais(prec.cmv_por_porcao_exato),
        CHAVE_TAXA_DELIVERY: em_reais(taxa),
        "margem_liquida": margem_pct,
        "aviso_custos_fora": _AVISO_CUSTOS_FORA,
    }
    if eh_prejuizo:
        resposta["prejuizo_por_porcao"] = prejuizo_fmt
        resposta["aviso"] = (
            f"Preço abaixo do mínimo ({em_reais(prec.minimo.preco)}) confirmado por ela. "
            f"Prejuízo de {prejuizo_fmt} por porção."
        )
    else:
        resposta["lucro"] = em_reais(lucro)
    return resposta


def consultar_cardapio(banco: str | Path) -> dict[str, Any]:
    """Resumo completo do cardápio: pratos aceitos, saldo, sobras, cozinha e preferências."""
    estado = Estado(banco)
    with estado.leitura() as con:
        pratos = estado.listar_pratos_aceitos(con)
        extras = estado.estoque_extra_disponivel(con)
        saldo = estado.saldo_disponivel(con)
        respostas = estado.listar_respostas(con)
        compras_por_prato = {p.id: estado.compras_do_prato(con, p.id) for p in pratos}

    pratos_fmt: list[dict[str, Any]] = []
    for prato in pratos:
        prec = calcular_cmv_e_precos(prato.custo_total_exato, prato.porcoes_efetivas)
        compras = compras_por_prato[prato.id]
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
            item_prato[CHAVE_TAXA_DELIVERY] = em_reais(taxa)
            item_prato["margem_liquida"] = f"{numero(margem * Decimal('100'), casas=1)}%"
            if preco_val < prec.minimo.preco:
                prej_exato = prejuizo_por_porcao_exato(prec.cmv_por_porcao_exato, preco_val)
                item_prato["prejuizo_por_porcao"] = em_reais(centavos_para_cima(prej_exato))
            else:
                item_prato["lucro"] = em_reais(lucro)
        else:
            item_prato["preco_definido"] = "ainda não definido"
        if compras:
            item_prato["compras"] = [
                {
                    "ingrediente": c.ingrediente,
                    "pacote": formatar_quantidade(c.quantidade_pacote, c.base),
                    "preco_pacote": em_reais(c.preco_pacote),
                    "origem_preco": _origem_preco_texto(c.estimativa),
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
                "disponivel": formatar_quantidade(extra.quantidade, extra.base),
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
            {"item": r.rotulo, "status": r.status.value, "frase_original": r.frase_original}
            for r in respostas
            if r.categoria is Categoria.PREFERENCIA
        ],
    }
