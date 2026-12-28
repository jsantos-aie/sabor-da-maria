"""Monta a resposta da ferramenta consultar_despensa.

A conta já foi feita em `despensa.py`. Aqui ela só é escrita por extenso, para o agente
repetir e explicar. Nenhum valor sai como número cru: o modelo não recebe nada para calcular.
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

from sabor.despensa import Custo, Despensa, ErroPlanilha, Item, Situacao, carregar
from sabor.dinheiro import centavos, em_reais, em_reais_exato
from sabor.estado import Categoria, Estado, EstoqueExtra, PesoUnidade, Resposta, normalizar_chave
from sabor.formatacao import (
    buscar_por_nome,
    erro_na_planilha,
    erro_no_pedido,
    formatar_quantidade,
)
from sabor.medidas import ErroMedida, eh_a_gosto, resolver_unidade_ou_medida
from sabor.unidades import GRAMA, UNIDADE, ErroUnidade, para_decimal

_AVISO_LISTA = (
    "Estoque é o da planilha. Para saber o custo de uma quantidade, consulte informando "
    "ingrediente, quantidade e unidade."
)


def _origem(item: Item) -> str:
    return f"{em_reais(item.preco_total)} pagos por {formatar_quantidade(item.comprado, item.base)}"


def _extras_do_item_despensa(
    extras: dict[tuple[str, str], EstoqueExtra],
    nome_item: str,
) -> list[EstoqueExtra]:
    chave_item = normalizar_chave(nome_item)
    return [extra for (chave, _base), extra in extras.items() if chave == chave_item and extra.quantidade > 0]


def _formatar_extras_item(extras_item: tuple[EstoqueExtra, ...] | list[EstoqueExtra]) -> str:
    return ", ".join(formatar_quantidade(extra.quantidade, extra.base) for extra in extras_item)


def _descrever(
    item: Item,
    peso_salvo: PesoUnidade | None = None,
    reservado: Decimal = Decimal("0"),
    extras_item: tuple[EstoqueExtra, ...] | list[EstoqueExtra] = (),
    *,
    incluir_preco_pago: bool = False,
) -> dict[str, str]:
    descricao = {
        "ingrediente": item.nome,
        "em_estoque": formatar_quantidade(item.estoque, item.base),
    }
    if incluir_preco_pago:
        descricao["preco_pago"] = _origem(item)
    if reservado > 0:
        disponivel = max(Decimal("0"), item.estoque - reservado)
        descricao["reservado"] = formatar_quantidade(reservado, item.base)
        descricao["disponivel"] = formatar_quantidade(disponivel, item.base)
    if extras_item:
        descricao["estoque_extra"] = _formatar_extras_item(extras_item)
    if item.base == UNIDADE:
        if peso_salvo is not None:
            descricao["observacao"] = (
                f"Comprado por unidade. A planilha não diz o peso, mas ela informou "
                f"{formatar_quantidade(peso_salvo.peso_g, GRAMA)} por unidade ({peso_salvo.frase_original})."
            )
        else:
            descricao["observacao"] = (
                "Comprado por unidade. A planilha não diz o peso de cada unidade, "
                "então não há custo por grama."
            )
    return descricao


def _descrever_extra(extra: EstoqueExtra) -> dict[str, str]:
    return {
        "ingrediente": extra.ingrediente,
        "em_estoque": formatar_quantidade(extra.quantidade, extra.base),
        "disponivel": formatar_quantidade(extra.quantidade, extra.base),
        "origem_compra": f"compra anterior ({extra.origem})",
        "observacao": "Item vindo de compra anterior (salvo no estoque extra, fora da planilha original).",
    }


def _buscar_extras(extras: dict[tuple[str, str], EstoqueExtra], ingrediente: str) -> list[EstoqueExtra]:
    return buscar_por_nome(ingrediente, extras.values(), lambda extra: extra.ingrediente)


def _calculado(
    custo: Custo,
    frase_peso: str | None = None,
    reservado: Decimal = Decimal("0"),
    extras_item: tuple[EstoqueExtra, ...] | list[EstoqueExtra] = (),
) -> dict[str, Any]:
    item = custo.item
    peso = custo.peso_da_unidade
    total = em_reais(custo.valor)
    origem = _origem(item)
    if peso is None:
        base, unitario = item.base, item.custo_unitario
        pedido = formatar_quantidade(custo.quantidade_na_base, base)
        acima_do_estoque = custo.quantidade_na_base > item.estoque
        disponivel_base = max(Decimal("0"), item.estoque - reservado)
        acima_do_disponivel = reservado > 0 and custo.quantidade_na_base > disponivel_base
    elif item.base == UNIDADE:
        base, unitario = GRAMA, item.custo_unitario / peso
        pedido = formatar_quantidade(custo.quantidade_na_base, base)
        origem += f" de {formatar_quantidade(peso, GRAMA)}"
        acima_do_estoque = custo.quantidade_na_base > item.estoque * peso
        disponivel_base = max(Decimal("0"), (item.estoque - reservado) * peso)
        acima_do_disponivel = reservado > 0 and custo.quantidade_na_base > disponivel_base
    else:
        base, unitario = item.base, item.custo_unitario
        unidades = custo.quantidade_na_base / peso
        pedido = (
            f"{formatar_quantidade(unidades, UNIDADE)} de {formatar_quantidade(peso, GRAMA)} "
            f"({formatar_quantidade(custo.quantidade_na_base, base)})"
        )
        acima_do_estoque = custo.quantidade_na_base > item.estoque
        disponivel_base = max(Decimal("0"), item.estoque - reservado)
        acima_do_disponivel = reservado > 0 and custo.quantidade_na_base > disponivel_base

    resposta: dict[str, Any] = {
        "situacao": Situacao.CALCULADO.value,
        "ingrediente": item.nome,
        "quantidade": pedido,
        "custo": total,
        "conta": f"{formatar_quantidade(custo.quantidade_na_base, base)} × {em_reais_exato(unitario)} por {base} = {total}",
        "custo_unitario_vem_de": origem,
        "em_estoque": formatar_quantidade(item.estoque, item.base),
    }
    if reservado > 0:
        resposta["reservado"] = formatar_quantidade(reservado, item.base)
        resposta["disponivel"] = formatar_quantidade(max(Decimal("0"), item.estoque - reservado), item.base)
    if extras_item:
        resposta["estoque_extra"] = _formatar_extras_item(extras_item)
    if peso is not None:
        origem_peso = f"salvo da conversa ({frase_peso})" if frase_peso else "dito por ela na conversa"
        resposta["peso_informado"] = (
            f"{formatar_quantidade(peso, GRAMA)} por unidade, {origem_peso}. "
            "Esse peso não está na planilha."
        )
    if acima_do_estoque:
        resposta["aviso"] = "A quantidade pedida é maior que o estoque da planilha."
    elif acima_do_disponivel:
        livres = max(Decimal("0"), item.estoque - reservado)
        resposta["aviso"] = (
            f"A quantidade pedida é maior que o estoque disponível "
            f"({formatar_quantidade(livres, item.base)} livres; "
            f"{formatar_quantidade(reservado, item.base)} já estão reservados para outros pratos)."
        )
    if "aviso" in resposta and extras_item:
        resposta["aviso"] += " Há também sobra em estoque extra (custo de compra anterior separado da planilha)."
    return resposta


def _sem_valor(custo: Custo) -> dict[str, Any]:
    resposta: dict[str, Any] = {"situacao": custo.situacao.value, "motivo": custo.motivo}
    if custo.ingrediente:
        resposta["ingrediente"] = custo.ingrediente
    if custo.candidatos:
        resposta["candidatos"] = list(custo.candidatos)
    if custo.falta_saber:
        resposta["falta_perguntar"] = custo.falta_saber
    return resposta


def _listar_despensa(
    despensa: Despensa,
    pesos_salvos: dict[str, PesoUnidade],
    reservas: dict[str, Decimal],
    extras: dict[tuple[str, str], EstoqueExtra],
    saldo: Decimal | None,
    respostas_salvas: tuple[Resposta, ...],
) -> dict[str, Any]:
    resposta_lista: dict[str, Any] = {
        "situacao": "lista",
        "aviso": _AVISO_LISTA,
        "itens": [
            _descrever(
                item,
                pesos_salvos.get(item.nome),
                reservas.get(item.nome, Decimal("0")),
                _extras_do_item_despensa(extras, item.nome),
                incluir_preco_pago=False,
            )
            for item in despensa.itens
        ],
    }
    if saldo is not None:
        resposta_lista["saldo_disponivel"] = em_reais(saldo)
    if extras:
        resposta_lista["estoque_extra"] = [
            {
                "ingrediente": extra.ingrediente,
                "disponivel": formatar_quantidade(extra.quantidade, extra.base),
            }
            for extra in extras.values()
        ]
    cozinha_salva = [r for r in respostas_salvas if r.categoria is not Categoria.PREFERENCIA]
    preferencias_salvas = [r for r in respostas_salvas if r.categoria is Categoria.PREFERENCIA]
    if cozinha_salva:
        resposta_lista["cozinha_ja_registrada"] = [
            {
                "item": r.rotulo,
                "categoria": r.categoria.value,
                "status": r.status.value,
                "frase_original": r.frase_original,
            }
            for r in cozinha_salva
        ]
    if preferencias_salvas:
        resposta_lista["preferencias"] = [
            {"item": r.rotulo, "status": r.status.value, "frase_original": r.frase_original}
            for r in preferencias_salvas
        ]
    return resposta_lista


def _so_o_item(
    despensa: Despensa,
    ingrediente: str,
    pesos_salvos: dict[str, PesoUnidade],
    reservas: dict[str, Decimal],
    extras: dict[tuple[str, str], EstoqueExtra],
) -> dict[str, Any]:
    achados = despensa.procurar(ingrediente)
    if not achados:
        extras_achados = _buscar_extras(extras, ingrediente)
        if extras_achados:
            return {"situacao": "encontrado", "itens": [_descrever_extra(e) for e in extras_achados]}
        return {
            "situacao": Situacao.NAO_ENCONTRADO.value,
            "motivo": f"Não há {ingrediente!r} na despensa. Isso não quer dizer que custa zero.",
        }
    if len(achados) > 1:
        nomes = [item.nome for item in achados]
        return {
            "situacao": Situacao.AMBIGUO.value,
            "motivo": f"{ingrediente!r} pode ser mais de um item da despensa.",
            "candidatos": nomes,
            "falta_perguntar": f"qual destes ela quer dizer: {', '.join(nomes)}",
            "itens": [
                _descrever(
                    item,
                    pesos_salvos.get(item.nome),
                    reservas.get(item.nome, Decimal("0")),
                    _extras_do_item_despensa(extras, item.nome),
                    incluir_preco_pago=True,
                )
                for item in achados
            ],
        }
    item = achados[0]
    return {
        "situacao": "encontrado",
        "itens": [
            _descrever(
                item,
                pesos_salvos.get(item.nome),
                reservas.get(item.nome, Decimal("0")),
                _extras_do_item_despensa(extras, item.nome),
                incluir_preco_pago=True,
            )
        ],
    }


def _consultar_custo_extra(extra: EstoqueExtra, quantidade: object, unidade: str) -> dict[str, Any]:
    try:
        qtd_dec = para_decimal(quantidade)
    except ValueError:
        return erro_no_pedido(f"A quantidade precisa ser um número, e veio {quantidade!r}.")
    if qtd_dec <= 0 and not eh_a_gosto(unidade):
        return erro_no_pedido("A quantidade precisa ser maior que zero.")
    try:
        resolvida = resolver_unidade_ou_medida(
            unidade, qtd_dec, ingrediente=extra.ingrediente, base_alvo=extra.base, onde="no pedido"
        )
    except ErroMedida as erro:
        return erro_no_pedido(str(erro))

    if resolvida.base != extra.base:
        return {
            "situacao": Situacao.SEM_CUSTO_NESSA_UNIDADE.value,
            "ingrediente": extra.ingrediente,
            "motivo": f"{extra.ingrediente} está no estoque extra em {extra.base}, não em {resolvida.base}.",
        }
    na_base = resolvida.quantidade_base
    total = em_reais(centavos(na_base * extra.custo_unitario))
    resposta: dict[str, Any] = {
        "situacao": Situacao.CALCULADO.value,
        "ingrediente": extra.ingrediente,
        "quantidade": formatar_quantidade(na_base, extra.base),
        "custo": total,
        "conta": (
            f"{formatar_quantidade(na_base, extra.base)} × "
            f"{em_reais_exato(extra.custo_unitario)} por {extra.base} = {total}"
        ),
        "custo_unitario_vem_de": f"compra anterior ({extra.origem})",
        "em_estoque": f"{formatar_quantidade(extra.quantidade, extra.base)} (estoque extra)",
    }
    if resolvida.conversao is not None:
        resposta["conversao_medida_caseira"] = resolvida.conversao.observacao
    if na_base > extra.quantidade:
        resposta["aviso"] = "A quantidade pedida é maior que o estoque extra disponível."
    return resposta


def _resolver_multiplos_extras(
    ingrediente: str,
    extras_achados: list[EstoqueExtra],
    quantidade: object,
    unidade: str,
) -> dict[str, Any]:
    nomes_distintos = list(dict.fromkeys(extra.ingrediente for extra in extras_achados))
    if len(nomes_distintos) > 1:
        return {
            "situacao": Situacao.AMBIGUO.value,
            "motivo": f"{ingrediente!r} pode ser mais de um item do estoque extra.",
            "candidatos": nomes_distintos,
            "falta_perguntar": f"qual destes ela quer dizer: {', '.join(nomes_distintos)}",
        }
    try:
        qtd_dec = para_decimal(quantidade)
    except ValueError:
        return erro_no_pedido(f"A quantidade precisa ser um número, e veio {quantidade!r}.")
    try:
        resolvida = resolver_unidade_ou_medida(
            unidade, qtd_dec, ingrediente=nomes_distintos[0], base_alvo=None, onde="no pedido"
        )
    except ErroMedida as erro:
        return erro_no_pedido(str(erro))
    por_base = {extra.base: extra for extra in extras_achados}
    if resolvida.base in por_base:
        return _consultar_custo_extra(por_base[resolvida.base], quantidade, unidade)
    bases = ", ".join(sorted(por_base))
    return {
        "situacao": Situacao.SEM_CUSTO_NESSA_UNIDADE.value,
        "ingrediente": nomes_distintos[0],
        "motivo": f"{nomes_distintos[0]} está no estoque extra em {bases}, não em {resolvida.base}.",
    }


def _consultar_custo_despensa(
    despensa: Despensa,
    ingrediente: str,
    achados: tuple[Item, ...],
    quantidade: object,
    unidade: str,
    peso: Decimal | None,
    frase_peso: str | None,
    reservado: Decimal,
    extras_item: tuple[EstoqueExtra, ...] | list[EstoqueExtra] = (),
) -> dict[str, Any]:
    try:
        qtd_dec = para_decimal(quantidade)
    except ValueError:
        return erro_no_pedido(f"A quantidade precisa ser um número, e veio {quantidade!r}.")

    nome_alvo = achados[0].nome if len(achados) == 1 else ingrediente
    base_alvo = achados[0].base if len(achados) == 1 else None
    try:
        resolvida = resolver_unidade_ou_medida(
            unidade, qtd_dec, ingrediente=nome_alvo, base_alvo=base_alvo, onde="no pedido"
        )
    except ErroMedida as erro:
        return erro_no_pedido(str(erro))

    try:
        custo = despensa.custo(ingrediente, resolvida.quantidade_entrada, resolvida.unidade_entrada, peso)
    except ErroUnidade as erro:
        return erro_no_pedido(str(erro))
    except ValueError as erro:
        texto = str(erro)
        if texto.startswith("não é um número"):
            texto = f"A quantidade precisa ser um número, e veio {quantidade!r}."
        return erro_no_pedido(texto[:1].upper() + texto[1:])

    if custo.situacao is Situacao.CALCULADO:
        resposta = _calculado(
            custo, frase_peso=frase_peso, reservado=reservado, extras_item=extras_item
        )
        if resolvida.conversao is not None:
            resposta["conversao_medida_caseira"] = resolvida.conversao.observacao
        return resposta
    return _sem_valor(custo)


def consultar(
    planilha: str | Path,
    ingrediente: str | None = None,
    quantidade: object = None,
    unidade: str | None = None,
    peso_da_unidade_g: object = None,
    banco: str | Path | None = None,
) -> dict[str, Any]:
    """Responde a uma consulta à despensa. Sempre devolve um dicionário com a chave `situacao`.

    Se `banco` for informado, lê pesos salvos, reservas ativas, estoque extra, saldo e respostas do SQLite.
    """
    ingrediente = (ingrediente or "").strip() or None
    unidade = (unidade or "").strip() or None
    if isinstance(quantidade, str) and not quantidade.strip():
        quantidade = None

    if ingrediente is None and (quantidade is not None or unidade is not None):
        return erro_no_pedido("Para calcular um custo, informe o ingrediente.")
    if quantidade is not None and unidade is None:
        return erro_no_pedido("Faltou a unidade da quantidade: g, kg, ml, L, un ou uma medida caseira.")
    if unidade is not None and quantidade is None:
        if eh_a_gosto(unidade):
            quantidade = Decimal("1")
        else:
            return erro_no_pedido("Faltou a quantidade. Sem ela não há o que calcular.")

    try:
        despensa = carregar(planilha)
    except (ErroPlanilha, ErroUnidade) as erro:
        return erro_na_planilha(str(erro))
    except OSError as erro:
        return erro_na_planilha(f"Não consegui abrir a planilha: {erro}")

    if banco is not None:
        estado = Estado(banco)
        with estado.leitura() as con:
            pesos_salvos = estado.listar_pesos_unidade(con)
            reservas = estado.reservas_ativas_despensa(con)
            extras = estado.estoque_extra_disponivel(con)
            saldo: Decimal | None = estado.saldo_disponivel(con)
            respostas_salvas = estado.listar_respostas(con)
    else:
        pesos_salvos = {}
        reservas = {}
        extras = {}
        saldo = None
        respostas_salvas = ()

    if ingrediente is None:
        return _listar_despensa(despensa, pesos_salvos, reservas, extras, saldo, respostas_salvas)
    if quantidade is None:
        return _so_o_item(despensa, ingrediente, pesos_salvos, reservas, extras)

    try:
        peso = None if peso_da_unidade_g is None else para_decimal(peso_da_unidade_g)
    except ValueError:
        return erro_no_pedido(
            f"O peso da unidade precisa ser um número em gramas, e veio {peso_da_unidade_g!r}."
        )

    achados = despensa.procurar(ingrediente)
    if not achados and extras:
        extras_achados = _buscar_extras(extras, ingrediente)
        if len(extras_achados) == 1:
            return _consultar_custo_extra(extras_achados[0], quantidade, unidade)
        if len(extras_achados) > 1:
            return _resolver_multiplos_extras(ingrediente, extras_achados, quantidade, unidade)

    reservado = Decimal("0")
    extras_item: list[EstoqueExtra] = []
    frase_peso: str | None = None
    if len(achados) == 1:
        item_achado = achados[0]
        reservado = reservas.get(item_achado.nome, Decimal("0"))
        if peso is None and item_achado.nome in pesos_salvos:
            salvo = pesos_salvos[item_achado.nome]
            peso = salvo.peso_g
            frase_peso = salvo.frase_original
        extras_item = _extras_do_item_despensa(extras, item_achado.nome)

    return _consultar_custo_despensa(
        despensa, ingrediente, achados, quantidade, unidade, peso, frase_peso, reservado, extras_item
    )
