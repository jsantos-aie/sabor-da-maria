"""Monta a resposta da ferramenta consultar_despensa.

A conta já foi feita em `despensa.py`. Aqui ela só é escrita por extenso, para o agente
repetir e explicar. Nenhum valor sai como número cru: o modelo não recebe nada para calcular.
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

from sabor.despensa import Custo, Despensa, ErroPlanilha, Item, Situacao, carregar
from sabor.dinheiro import centavos, em_reais, em_reais_exato, numero
from sabor.estado import Categoria, Estado, EstoqueExtra, PesoUnidade, normalizar_chave
from sabor.medidas import ErroMedida, converter_medida_caseira, eh_a_gosto
from sabor.unidades import GRAMA, UNIDADE, ErroUnidade, interpretar_unidade, para_decimal

_AVISO_LISTA = (
    "Estoque e preços são os da planilha. O custo unitário é o preço total pago dividido "
    "pela quantidade comprada."
)


def _quantidade(valor: Decimal, base: str) -> str:
    return f"{numero(valor)} {base}"


def _origem(item: Item) -> str:
    return f"{em_reais(item.preco_total)} pagos por {_quantidade(item.comprado, item.base)}"


def _descrever(
    item: Item,
    peso_salvo: PesoUnidade | None = None,
    reservado: Decimal = Decimal("0"),
    extra: EstoqueExtra | None = None,
) -> dict[str, str]:
    descricao = {
        "ingrediente": item.nome,
        "em_estoque": _quantidade(item.estoque, item.base),
        "custo_unitario": f"{em_reais_exato(item.custo_unitario)} por {item.base}",
        "custo_unitario_vem_de": _origem(item),
    }
    if reservado > 0:
        disponivel = max(Decimal("0"), item.estoque - reservado)
        descricao["reservado"] = _quantidade(reservado, item.base)
        descricao["disponivel"] = _quantidade(disponivel, item.base)
    if extra is not None and extra.quantidade > 0:
        descricao["estoque_extra"] = _quantidade(extra.quantidade, extra.base)
    if item.base == UNIDADE:
        if peso_salvo is not None:
            descricao["observacao"] = (
                f"Comprado por unidade. A planilha não diz o peso, mas ela informou "
                f"{_quantidade(peso_salvo.peso_g, GRAMA)} por unidade ({peso_salvo.frase_original})."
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
        "em_estoque": _quantidade(extra.quantidade, extra.base),
        "disponivel": _quantidade(extra.quantidade, extra.base),
        "custo_unitario": f"{em_reais_exato(extra.custo_unitario)} por {extra.base}",
        "custo_unitario_vem_de": f"compra anterior ({extra.origem})",
        "observacao": "Item vindo de compra anterior (salvo no estoque extra, fora da planilha original).",
    }


def _buscar_extras(extras: dict[tuple[str, str], EstoqueExtra], ingrediente: str) -> list[EstoqueExtra]:
    chave_pedido = normalizar_chave(ingrediente)
    exatos = [extra for (chave, _), extra in extras.items() if chave == chave_pedido]
    if exatos:
        return exatos
    return [extra for (chave, _), extra in extras.items() if chave_pedido in chave]


def _erro_no_pedido(motivo: str) -> dict[str, Any]:
    return {"situacao": "erro_no_pedido", "motivo": motivo}


def _calculado(
    custo: Custo,
    frase_peso: str | None = None,
    reservado: Decimal = Decimal("0"),
) -> dict[str, Any]:
    item = custo.item
    peso = custo.peso_da_unidade
    total = em_reais(custo.valor)
    origem = _origem(item)
    if peso is None:
        # Pedido e planilha na mesma grandeza.
        base, unitario = item.base, item.custo_unitario
        pedido = _quantidade(custo.quantidade_na_base, base)
        acima_do_estoque = custo.quantidade_na_base > item.estoque
        disponivel_base = max(Decimal("0"), item.estoque - reservado)
        acima_do_disponivel = reservado > 0 and custo.quantidade_na_base > disponivel_base
    elif item.base == UNIDADE:
        # Comprado por unidade, pedido em gramas, com o peso que ela informou.
        base, unitario = GRAMA, item.custo_unitario / peso
        pedido = _quantidade(custo.quantidade_na_base, base)
        origem += f" de {_quantidade(peso, GRAMA)}"
        acima_do_estoque = custo.quantidade_na_base > item.estoque * peso
        disponivel_base = max(Decimal("0"), (item.estoque - reservado) * peso)
        acima_do_disponivel = reservado > 0 and custo.quantidade_na_base > disponivel_base
    else:
        # Comprado por peso, pedido em unidades, com o peso que ela informou.
        base, unitario = item.base, item.custo_unitario
        unidades = custo.quantidade_na_base / peso
        pedido = (
            f"{_quantidade(unidades, UNIDADE)} de {_quantidade(peso, GRAMA)} "
            f"({_quantidade(custo.quantidade_na_base, base)})"
        )
        acima_do_estoque = custo.quantidade_na_base > item.estoque
        disponivel_base = max(Decimal("0"), item.estoque - reservado)
        acima_do_disponivel = reservado > 0 and custo.quantidade_na_base > disponivel_base

    resposta = {
        "situacao": Situacao.CALCULADO.value,
        "ingrediente": item.nome,
        "quantidade": pedido,
        "custo": total,
        "conta": f"{_quantidade(custo.quantidade_na_base, base)} × {em_reais_exato(unitario)} por {base} = {total}",
        "custo_unitario_vem_de": origem,
        "em_estoque": _quantidade(item.estoque, item.base),
    }
    if reservado > 0:
        resposta["reservado"] = _quantidade(reservado, item.base)
        resposta["disponivel"] = _quantidade(max(Decimal("0"), item.estoque - reservado), item.base)
    if peso is not None:
        if frase_peso:
            resposta["peso_informado"] = (
                f"{_quantidade(peso, GRAMA)} por unidade, salvo da conversa ({frase_peso}). "
                "Esse peso não está na planilha."
            )
        else:
            resposta["peso_informado"] = (
                f"{_quantidade(peso, GRAMA)} por unidade, dito por ela na conversa. "
                "Esse peso não está na planilha."
            )
    if acima_do_estoque:
        resposta["aviso"] = "A quantidade pedida é maior que o estoque da planilha."
    elif acima_do_disponivel:
        resposta["aviso"] = (
            f"A quantidade pedida é maior que o estoque disponível "
            f"({_quantidade(max(Decimal('0'), item.estoque - reservado), item.base)} livres; "
            f"{_quantidade(reservado, item.base)} já estão reservados para outros pratos)."
        )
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
                    extras.get((normalizar_chave(item.nome), item.base)),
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
                extras.get((normalizar_chave(item.nome), item.base)),
            )
        ],
    }


def consultar(
    planilha: str | Path,
    ingrediente: str | None = None,
    quantidade: object = None,
    unidade: str | None = None,
    peso_da_unidade_g: object = None,
    banco: str | Path | None = None,
) -> dict[str, Any]:
    """Responde a uma consulta à despensa. Sempre devolve um dicionário com a chave `situacao`.

    Se `banco` for informado, lê pesos salvos, reservas ativas, estoque extra e saldo do SQLite.
    """
    ingrediente = (ingrediente or "").strip() or None
    unidade = (unidade or "").strip() or None
    if isinstance(quantidade, str) and not quantidade.strip():
        quantidade = None

    if ingrediente is None and (quantidade is not None or unidade is not None):
        return _erro_no_pedido("Para calcular um custo, informe o ingrediente.")
    if quantidade is not None and unidade is None:
        return _erro_no_pedido("Faltou a unidade da quantidade: g, kg, ml, L, un ou uma medida caseira.")
    if unidade is not None and quantidade is None:
        if eh_a_gosto(unidade):
            quantidade = Decimal("1")
        else:
            return _erro_no_pedido("Faltou a quantidade. Sem ela não há o que calcular.")

    try:
        despensa = carregar(planilha)
    except (ErroPlanilha, ErroUnidade) as erro:
        return {"situacao": "erro_na_planilha", "motivo": str(erro)}
    except OSError as erro:
        return {"situacao": "erro_na_planilha", "motivo": f"Não consegui abrir a planilha: {erro}"}

    if banco is not None:
        estado = Estado(banco)
        pesos_salvos = estado.listar_pesos_unidade()
        reservas = estado.reservas_ativas_despensa()
        extras = estado.estoque_extra_disponivel()
        saldo = estado.saldo_disponivel()
        respostas_salvas = estado.listar_respostas()
    else:
        pesos_salvos = {}
        reservas = {}
        extras = {}
        saldo = None
        respostas_salvas = ()

    if ingrediente is None:
        resposta_lista: dict[str, Any] = {
            "situacao": "lista",
            "aviso": _AVISO_LISTA,
            "itens": [
                _descrever(
                    item,
                    pesos_salvos.get(item.nome),
                    reservas.get(item.nome, Decimal("0")),
                    extras.get((normalizar_chave(item.nome), item.base)),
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
                    "disponivel": _quantidade(extra.quantidade, extra.base),
                    "custo_unitario": f"{em_reais_exato(extra.custo_unitario)} por {extra.base}",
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
                {
                    "item": r.rotulo,
                    "status": r.status.value,
                    "frase_original": r.frase_original,
                }
                for r in preferencias_salvas
            ]
        return resposta_lista
    if quantidade is None:
        return _so_o_item(despensa, ingrediente, pesos_salvos, reservas, extras)

    frase_peso: str | None = None
    try:
        peso = None if peso_da_unidade_g is None else para_decimal(peso_da_unidade_g)
    except ValueError:
        return _erro_no_pedido(f"O peso da unidade precisa ser um número em gramas, e veio {peso_da_unidade_g!r}.")

    achados = despensa.procurar(ingrediente)
    if not achados and extras:
        extras_achados = _buscar_extras(extras, ingrediente)
        if len(extras_achados) == 1:
            extra = extras_achados[0]
            try:
                qtd_dec = para_decimal(quantidade)
            except ValueError:
                return _erro_no_pedido(f"A quantidade precisa ser um número, e veio {quantidade!r}.")
            if qtd_dec <= 0 and not eh_a_gosto(unidade):
                return _erro_no_pedido("A quantidade precisa ser maior que zero.")
            observacao_caseira: str | None = None
            try:
                medida = interpretar_unidade(unidade, "no pedido")
                na_base = qtd_dec * medida.fator
                base_efetiva = medida.base
            except ErroUnidade:
                try:
                    conv = converter_medida_caseira(
                        unidade, qtd_dec, ingrediente=extra.ingrediente, base_alvo=extra.base
                    )
                except ErroMedida as erro:
                    return _erro_no_pedido(str(erro))
                na_base = conv.quantidade
                base_efetiva = conv.base
                observacao_caseira = conv.observacao
            if base_efetiva != extra.base:
                return {
                    "situacao": Situacao.SEM_CUSTO_NESSA_UNIDADE.value,
                    "ingrediente": extra.ingrediente,
                    "motivo": f"{extra.ingrediente} está no estoque extra em {extra.base}, não em {base_efetiva}.",
                }
            valor_exato = na_base * extra.custo_unitario
            total = em_reais(centavos(valor_exato))
            resp_extra: dict[str, Any] = {
                "situacao": Situacao.CALCULADO.value,
                "ingrediente": extra.ingrediente,
                "quantidade": _quantidade(na_base, extra.base),
                "custo": total,
                "conta": f"{_quantidade(na_base, extra.base)} × {em_reais_exato(extra.custo_unitario)} por {extra.base} = {total}",
                "custo_unitario_vem_de": f"compra anterior ({extra.origem})",
                "em_estoque": f"{_quantidade(extra.quantidade, extra.base)} (estoque extra)",
            }
            if observacao_caseira:
                resp_extra["conversao_medida_caseira"] = observacao_caseira
            if na_base > extra.quantidade:
                resp_extra["aviso"] = "A quantidade pedida é maior que o estoque extra disponível."
            return resp_extra

    reservado = Decimal("0")
    if len(achados) == 1:
        reservado = reservas.get(achados[0].nome, Decimal("0"))
        if peso is None and achados[0].nome in pesos_salvos:
            salvo = pesos_salvos[achados[0].nome]
            peso = salvo.peso_g
            frase_peso = salvo.frase_original

    try:
        qtd_dec = para_decimal(quantidade)
    except ValueError:
        return _erro_no_pedido(f"A quantidade precisa ser um número, e veio {quantidade!r}.")

    observacao_caseira_pantry: str | None = None
    unidade_efetiva = unidade
    qtd_efetiva = qtd_dec
    try:
        interpretar_unidade(unidade, "no pedido")
    except ErroUnidade:
        nome_alvo = achados[0].nome if len(achados) == 1 else ingrediente
        base_alvo = achados[0].base if len(achados) == 1 else None
        try:
            conv = converter_medida_caseira(unidade, qtd_dec, ingrediente=nome_alvo, base_alvo=base_alvo)
        except ErroMedida as erro:
            return _erro_no_pedido(str(erro))
        qtd_efetiva = conv.quantidade
        unidade_efetiva = conv.base
        observacao_caseira_pantry = conv.observacao

    try:
        custo = despensa.custo(ingrediente, qtd_efetiva, unidade_efetiva, peso)
    except ErroUnidade as erro:
        return _erro_no_pedido(str(erro))
    except ValueError as erro:
        texto = str(erro)
        if texto.startswith("não é um número"):
            texto = f"A quantidade precisa ser um número, e veio {quantidade!r}."
        return _erro_no_pedido(texto[:1].upper() + texto[1:])

    if custo.situacao is Situacao.CALCULADO:
        resposta = _calculado(custo, frase_peso=frase_peso, reservado=reservado)
        if observacao_caseira_pantry:
            resposta["conversao_medida_caseira"] = observacao_caseira_pantry
        return resposta
    return _sem_valor(custo)
