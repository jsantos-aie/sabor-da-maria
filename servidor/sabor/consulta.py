"""Monta a resposta da ferramenta consultar_despensa.

A conta já foi feita em `despensa.py`. Aqui ela só é escrita por extenso, para o agente
repetir e explicar. Nenhum valor sai como número cru: o modelo não recebe nada para calcular.
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

from sabor.despensa import Custo, Despensa, ErroPlanilha, Item, Situacao, carregar
from sabor.dinheiro import em_reais, em_reais_exato, numero
from sabor.estado import Estado, PesoUnidade
from sabor.unidades import GRAMA, UNIDADE, ErroUnidade, para_decimal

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


def _erro_no_pedido(motivo: str) -> dict[str, Any]:
    return {"situacao": "erro_no_pedido", "motivo": motivo}


def _calculado(custo: Custo, frase_peso: str | None = None) -> dict[str, Any]:
    item = custo.item
    peso = custo.peso_da_unidade
    total = em_reais(custo.valor)
    origem = _origem(item)
    if peso is None:
        # Pedido e planilha na mesma grandeza.
        base, unitario = item.base, item.custo_unitario
        pedido = _quantidade(custo.quantidade_na_base, base)
        acima_do_estoque = custo.quantidade_na_base > item.estoque
    elif item.base == UNIDADE:
        # Comprado por unidade, pedido em gramas, com o peso que ela informou.
        base, unitario = GRAMA, item.custo_unitario / peso
        pedido = _quantidade(custo.quantidade_na_base, base)
        origem += f" de {_quantidade(peso, GRAMA)}"
        acima_do_estoque = custo.quantidade_na_base > item.estoque * peso
    else:
        # Comprado por peso, pedido em unidades, com o peso que ela informou.
        base, unitario = item.base, item.custo_unitario
        unidades = custo.quantidade_na_base / peso
        pedido = (
            f"{_quantidade(unidades, UNIDADE)} de {_quantidade(peso, GRAMA)} "
            f"({_quantidade(custo.quantidade_na_base, base)})"
        )
        acima_do_estoque = custo.quantidade_na_base > item.estoque

    resposta = {
        "situacao": Situacao.CALCULADO.value,
        "ingrediente": item.nome,
        "quantidade": pedido,
        "custo": total,
        "conta": f"{_quantidade(custo.quantidade_na_base, base)} × {em_reais_exato(unitario)} por {base} = {total}",
        "custo_unitario_vem_de": origem,
        "em_estoque": _quantidade(item.estoque, item.base),
    }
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
) -> dict[str, Any]:
    achados = despensa.procurar(ingrediente)
    if not achados:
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
            "itens": [_descrever(item, pesos_salvos.get(item.nome), reservas.get(item.nome, Decimal("0"))) for item in achados],
        }
    item = achados[0]
    return {
        "situacao": "encontrado",
        "itens": [_descrever(item, pesos_salvos.get(item.nome), reservas.get(item.nome, Decimal("0")))],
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

    Se `banco` for informado, pesos de unidade já salvos no SQLite são usados automaticamente.
    """
    ingrediente = (ingrediente or "").strip() or None
    unidade = (unidade or "").strip() or None
    if isinstance(quantidade, str) and not quantidade.strip():
        quantidade = None

    if ingrediente is None and (quantidade is not None or unidade is not None):
        return _erro_no_pedido("Para calcular um custo, informe o ingrediente.")
    if quantidade is not None and unidade is None:
        return _erro_no_pedido("Faltou a unidade da quantidade: g, kg, ml, L ou un.")
    if unidade is not None and quantidade is None:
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
    else:
        pesos_salvos = {}
        reservas = {}
        extras = {}
        saldo = None

    if ingrediente is None:
        resposta_lista: dict[str, Any] = {
            "situacao": "lista",
            "aviso": _AVISO_LISTA,
            "itens": [
                _descrever(item, pesos_salvos.get(item.nome), reservas.get(item.nome, Decimal("0")))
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
        return resposta_lista
    if quantidade is None:
        return _so_o_item(despensa, ingrediente, pesos_salvos, reservas)

    frase_peso: str | None = None
    try:
        peso = None if peso_da_unidade_g is None else para_decimal(peso_da_unidade_g)
    except ValueError:
        return _erro_no_pedido(f"O peso da unidade precisa ser um número em gramas, e veio {peso_da_unidade_g!r}.")

    if peso is None and pesos_salvos:
        achados = despensa.procurar(ingrediente)
        if len(achados) == 1 and achados[0].nome in pesos_salvos:
            salvo = pesos_salvos[achados[0].nome]
            peso = salvo.peso_g
            frase_peso = salvo.frase_original

    try:
        custo = despensa.custo(ingrediente, para_decimal(quantidade), unidade, peso)
    except ErroUnidade as erro:
        return _erro_no_pedido(str(erro))
    except ValueError as erro:
        texto = str(erro)
        if texto.startswith("não é um número"):
            texto = f"A quantidade precisa ser um número, e veio {quantidade!r}."
        return _erro_no_pedido(texto[:1].upper() + texto[1:])

    if custo.situacao is Situacao.CALCULADO:
        return _calculado(custo, frase_peso=frase_peso)
    return _sem_valor(custo)
