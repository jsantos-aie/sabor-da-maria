"""Regras de viabilidade: registrar respostas, persistir pesos de unidade e avaliar receitas.

Regras do PRD que moram aqui:
  R2: item sem peso conhecido não tem custo por grama (o peso dito por ela fica no SQLite).
  R3: um prato só é viável com todas as exigências da receita respondidas.
  R4: "ninguém perguntou" é diferente de "não tem"; os dois impedem o aceite.

`analisar_receita` devolve dataclasses com `Decimal` exatos (reusado pelo aceite no `cardapio.py`).
As funções públicas de resposta devolvem apenas texto pronto — zero números crus (int/float).
"""

import re
import sqlite3
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from sabor.despensa import Despensa, ErroPlanilha, Item, Situacao, carregar
from sabor.dinheiro import em_reais
from sabor.estado import (
    Categoria,
    Estado,
    EstoqueExtra,
    PesoUnidade,
    Resposta,
    StatusResposta,
    normalizar_chave,
)
from sabor.formatacao import (
    buscar_por_nome,
    erro_na_planilha,
    erro_no_pedido,
    formatar_quantidade,
    mesma_palavra,
    origem_porcoes,
    remover_acentos,
)

from sabor.medidas import ConversaoCaseira, ErroMedida, eh_a_gosto, resolver_unidade_ou_medida
from sabor.unidades import GRAMA, MILILITRO, UNIDADE, ErroUnidade, interpretar_unidade, para_decimal

_TOLERANCIA_QUANTIDADE = Decimal("1e-9")


class ErroPedido(ValueError):
    """Entrada inválida em uma avaliação de receita."""


@dataclass(frozen=True)
class ItemNaDespensa:
    ingrediente: str
    item: Item
    base_comparacao: str
    precisa: Decimal
    em_estoque: Decimal
    usar_da_despensa: Decimal
    usar_na_base_item: Decimal
    peso_salvo: PesoUnidade | None = None


@dataclass(frozen=True)
class ItemNoExtra:
    ingrediente: str
    base: str
    precisa: Decimal
    em_estoque: Decimal
    usar_do_extra: Decimal
    custo_unitario: Decimal
    chave_extra: str = ""
    fatias: tuple[tuple[Decimal, Decimal], ...] = ()

    @property
    def subtotal_exato(self) -> Decimal:
        if self.fatias:
            return sum((qtd * custo for qtd, custo in self.fatias), Decimal("0"))
        return self.usar_do_extra * self.custo_unitario


@dataclass(frozen=True)
class ItemFaltante:
    ingrediente: str
    base: str
    quantidade: Decimal
    motivo: str
    item_despensa: Item | None = None


@dataclass(frozen=True)
class AnaliseReceita:
    situacao: str
    prato: str
    porcoes_receita: Decimal
    porcoes_delivery: Decimal | None
    porcoes_efetivas: Decimal
    impedimentos: tuple[Resposta, ...]
    nao_perguntadas: tuple[str, ...]
    ressalvas_pendentes: tuple[Resposta, ...]
    ressalvas_confirmadas: tuple[Resposta, ...]
    exigencias_atendidas: tuple[Resposta, ...]
    pendencias_ingredientes: tuple[dict[str, Any], ...]
    na_despensa: tuple[ItemNaDespensa, ...]
    no_extra: tuple[ItemNoExtra, ...]
    falta_comprar: tuple[ItemFaltante, ...]
    pesos_usados: tuple[PesoUnidade, ...]
    url_receita: str | None = None
    conversoes_caseiras: tuple[ConversaoCaseira, ...] = ()
    cozinha_conhecida: tuple[Resposta, ...] = ()
    saldo_disponivel: Decimal = Decimal("0")


def _validar_url_receita(url_receita: str | None) -> str | None:
    limpa = (url_receita or "").strip()
    if not limpa:
        return None
    if any(ch.isspace() for ch in limpa):
        raise ErroPedido("O link da receita precisa começar com http:// ou https:// e ser um endereço válido.")
    partes = urlsplit(limpa)
    if partes.scheme not in ("http", "https") or not partes.netloc:
        raise ErroPedido("O link da receita precisa começar com http:// ou https:// e ser um endereço válido.")
    return limpa


def _inteiro_positivo(valor: object, nome_campo: str) -> Decimal:
    dec = para_decimal(valor)
    if dec <= 0 or dec != dec.to_integral_value():
        raise ValueError(f"{nome_campo} precisa ser um número inteiro maior que zero, e veio {valor!r}.")
    return dec


_PISTAS_EXIGENCIAS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("forno", "assado", "assada", "gratinado", "gratinada", "lasanha", "sufle"), "forno", "forno"),
    (("pressao",), "panela de pressão", "pressao"),
    (("airfryer",), "air fryer", "air fryer"),
    (("frito", "frita", "milanesa", "empanado", "empanada"), "fritura", "fritura"),
    (("liquidificador",), "liquidificador", "liquidificador"),
)
_ALTERNATIVAS_FORNO = frozenset({"pressao", "frigideira", "airfryer"})
_RE_NA_PANELA = re.compile(r"\b(?:na|em)\s+panela\b")


def _inferir_exigencias_do_nome(nome_prato: str) -> list[tuple[str, str]]:
    """Extrai exigências óbvias do nome do prato, respeitando negações e métodos alternativos."""
    texto = re.sub(r"\bair\s+fryer\b", "airfryer", remover_acentos(nome_prato).lower())
    palavras = re.findall(r"[a-z0-9]+", texto)
    conjunto = set(palavras)
    evita_forno = (
        bool(conjunto & _ALTERNATIVAS_FORNO) or bool(_RE_NA_PANELA.search(texto))
    ) and "forno" not in conjunto
    evita_fritura = "airfryer" in conjunto

    inferidas: dict[str, str] = {}
    negadas: set[str] = set()
    for i, palavra in enumerate(palavras):
        negada = any(p in ("sem", "nao") for p in palavras[max(0, i - 2) : i])
        for pistas, rotulo, raiz in _PISTAS_EXIGENCIAS:
            if not any(mesma_palavra(palavra, p) for p in pistas):
                continue
            if not negada and ((raiz == "forno" and evita_forno) or (raiz == "fritura" and evita_fritura)):
                continue
            if negada:
                negadas.add(raiz)
            else:
                inferidas.setdefault(raiz, rotulo)
    return [(raiz, rotulo) for raiz, rotulo in inferidas.items() if raiz not in negadas]


def _limpar_exigencias(exigencias: list[str], nome_prato: str = "") -> list[tuple[str, str]]:
    exigencias_limpas: list[tuple[str, str]] = []
    vistas: set[str] = set()
    for exig in exigencias or []:
        rotulo = " ".join(str(exig).split())
        if not rotulo:
            continue
        chave = normalizar_chave(rotulo)
        if chave not in vistas:
            vistas.add(chave)
            exigencias_limpas.append((chave, rotulo))
    if not exigencias_limpas:
        raise ErroPedido(
            "Informe a lista de exigências da receita (equipamentos, técnicas e condições de operação). "
            "Sem conferir as exigências, o prato não pode ser avaliado."
        )
    if nome_prato:
        for raiz, rotulo in _inferir_exigencias_do_nome(nome_prato):
            if not any(raiz in chave_existente for chave_existente in vistas):
                chave_inf = normalizar_chave(rotulo)
                vistas.add(chave_inf)
                exigencias_limpas.append((chave_inf, rotulo))
    return exigencias_limpas


def _avaliar_exigencias(
    estado: Estado,
    con: sqlite3.Connection | None,
    exigencias_limpas: list[tuple[str, str]],
    ressalvas_confirmadas: list[str] | None,
) -> tuple[list[Resposta], list[str], list[Resposta], list[Resposta], list[Resposta]]:
    confirmadas_set = {
        normalizar_chave(str(item))
        for item in (ressalvas_confirmadas or [])
        if str(item).strip()
    }
    impedimentos: list[Resposta] = []
    nao_perguntadas: list[str] = []
    ressalvas_pendentes: list[Resposta] = []
    ressalvas_ok: list[Resposta] = []
    exigencias_atendidas: list[Resposta] = []

    for chave, rotulo in exigencias_limpas:
        resposta = estado.buscar_resposta(rotulo, con, excluir_preferencia=True)
        if resposta is None:
            nao_perguntadas.append(rotulo)
        elif resposta.status is StatusResposta.NAO:
            impedimentos.append(resposta)
        elif resposta.status is StatusResposta.COM_RESSALVA:
            if chave in confirmadas_set:
                ressalvas_ok.append(resposta)
            else:
                ressalvas_pendentes.append(resposta)
        else:
            exigencias_atendidas.append(resposta)
    return impedimentos, nao_perguntadas, ressalvas_pendentes, ressalvas_ok, exigencias_atendidas


def _agrupar_ingredientes(
    despensa: Despensa,
    estado: Estado,
    con: sqlite3.Connection | None,
    ingredientes: list[dict[str, Any]],
    reservas: dict[str, Decimal],
    extras: dict[tuple[str, str], EstoqueExtra],
) -> tuple[
    dict[tuple[str, str], dict[str, Any]],
    list[dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, PesoUnidade],
    list[ConversaoCaseira],
]:
    ausentes_agrupados: dict[tuple[str, str], dict[str, Any]] = {}
    pendencias_ingredientes: list[dict[str, Any]] = []
    agrupados: dict[str, dict[str, Any]] = {}
    pesos_usados: dict[str, PesoUnidade] = {}
    conversoes_caseiras: list[ConversaoCaseira] = []

    for entrada in ingredientes:
        nome_pedido = str(entrada.get("ingrediente") or "").strip()
        qtd_bruta = entrada.get("quantidade")
        un_bruta = str(entrada.get("unidade") or "").strip()
        if not nome_pedido or not un_bruta:
            raise ErroPedido("Cada ingrediente precisa ter nome, quantidade e unidade.")
        if eh_a_gosto(un_bruta) and qtd_bruta in (None, "", 0, "0"):
            qtd_dec = Decimal("1")
        else:
            try:
                qtd_dec = para_decimal(qtd_bruta)
            except ValueError:
                raise ErroPedido(
                    f"A quantidade de {nome_pedido!r} precisa ser um número, e veio {qtd_bruta!r}."
                ) from None
            if qtd_dec <= 0:
                raise ErroPedido(f"A quantidade de {nome_pedido!r} precisa ser maior que zero.")

        achados = despensa.procurar(nome_pedido)
        if len(achados) == 1:
            nome_alvo, base_alvo = achados[0].nome, achados[0].base
        else:
            nome_alvo = nome_pedido
            extras_mesmo_nome = buscar_por_nome(nome_pedido, extras.values(), lambda e: e.ingrediente)
            bases_unicas = {e.base for e in extras_mesmo_nome}
            base_alvo = next(iter(bases_unicas)) if len(bases_unicas) == 1 else None

        try:
            resolvida = resolver_unidade_ou_medida(
                un_bruta,
                qtd_dec,
                ingrediente=nome_alvo,
                base_alvo=base_alvo,
                onde=f"em {nome_pedido!r}",
            )
        except ErroMedida as erro:
            raise ErroPedido(str(erro)) from None
        if resolvida.conversao is not None:
            conversoes_caseiras.append(resolvida.conversao)

        if not achados:
            chave_ausente = (normalizar_chave(nome_pedido), resolvida.base)
            atual = ausentes_agrupados.get(chave_ausente)
            if atual is None:
                ausentes_agrupados[chave_ausente] = {
                    "ingrediente": nome_pedido,
                    "base": resolvida.base,
                    "quantidade": resolvida.quantidade_base,
                }
            else:
                atual["quantidade"] += resolvida.quantidade_base
            continue

        if len(achados) > 1:
            nomes = [item.nome for item in achados]
            pendencias_ingredientes.append(
                {
                    "ingrediente": nome_pedido,
                    "situacao": Situacao.AMBIGUO.value,
                    "candidatos": nomes,
                    "falta_perguntar": f"qual destes ela quer dizer: {', '.join(nomes)}",
                }
            )
            continue

        item = achados[0]
        peso_salvo = estado.buscar_peso_unidade(item.nome, con)
        peso_decimal = peso_salvo.peso_g if peso_salvo is not None else None
        custo = despensa.custo(
            item.nome, resolvida.quantidade_entrada, resolvida.unidade_entrada, peso_decimal
        )
        if custo.situacao is not Situacao.CALCULADO:
            pendencia: dict[str, Any] = {
                "ingrediente": item.nome,
                "situacao": custo.situacao.value,
                "motivo": custo.motivo,
            }
            if custo.falta_saber:
                pendencia["falta_perguntar"] = custo.falta_saber
            pendencias_ingredientes.append(pendencia)
            continue

        assert custo.quantidade_na_base is not None
        estoque_disponivel = max(Decimal("0"), item.estoque - reservas.get(item.nome, Decimal("0")))
        if custo.peso_da_unidade is not None and peso_salvo is not None:
            base_comp = GRAMA
            estoque_comp = estoque_disponivel * peso_salvo.peso_g if item.base == UNIDADE else estoque_disponivel
            pesos_usados[item.nome] = peso_salvo
        else:
            base_comp = item.base
            estoque_comp = estoque_disponivel

        grupo = agrupados.get(item.nome)
        if grupo is None:
            agrupados[item.nome] = {
                "item": item,
                "base": base_comp,
                "estoque_disponivel": estoque_disponivel,
                "estoque_comp": estoque_comp,
                "necessario": custo.quantidade_na_base,
                "peso_salvo": peso_salvo,
            }
        elif grupo["base"] == base_comp:
            grupo["necessario"] += custo.quantidade_na_base
        else:
            assert peso_salvo is not None
            if grupo["base"] == UNIDADE and base_comp == GRAMA:
                grupo["base"] = GRAMA
                grupo["estoque_comp"] = estoque_disponivel * peso_salvo.peso_g
                grupo["necessario"] = grupo["necessario"] * peso_salvo.peso_g + custo.quantidade_na_base
            else:
                grupo["necessario"] += custo.quantidade_na_base * peso_salvo.peso_g
            pesos_usados[item.nome] = peso_salvo

    return ausentes_agrupados, pendencias_ingredientes, agrupados, pesos_usados, conversoes_caseiras


def _buscar_extra_correspondente(
    extras: dict[tuple[str, str], EstoqueExtra],
    nome: str,
    base_desejada: str,
    peso_salvo: PesoUnidade | None = None,
) -> tuple[tuple[str, str], EstoqueExtra, Decimal, Decimal] | None:
    """Encontra sobra em `estoque_extra` mesmo com plural/preposição diferente.

    Devolve `(chave_dict, extra, disponivel_na_base_desejada, fator_para_base_extra)` onde
    `qtd_na_base_extra = qtd_na_base_desejada * fator_para_base_extra`.
    """
    chave = normalizar_chave(nome)
    chave_exata = (chave, base_desejada)
    exato = extras.get(chave_exata)
    if exato is not None and exato.quantidade > 0:
        return chave_exata, exato, exato.quantidade, Decimal("1")

    candidatos = [
        (k, e)
        for k in extras
        if (e := extras[k]).quantidade > 0
        and buscar_por_nome(nome, [e], lambda x: x.ingrediente)
    ]
    mesma_base = [(k, e) for k, e in candidatos if e.base == base_desejada]
    if len(mesma_base) == 1:
        chave_achada, extra = mesma_base[0]
        return chave_achada, extra, extra.quantidade, Decimal("1")

    if peso_salvo is not None:
        outra_base = UNIDADE if base_desejada == GRAMA else (GRAMA if base_desejada == UNIDADE else None)
        if outra_base is not None:
            convertiveis = [(k, e) for k, e in candidatos if e.base == outra_base]
            if len(convertiveis) == 1:
                chave_achada, extra = convertiveis[0]
                if base_desejada == GRAMA:
                    return chave_achada, extra, extra.quantidade * peso_salvo.peso_g, Decimal("1") / peso_salvo.peso_g
                return chave_achada, extra, extra.quantidade / peso_salvo.peso_g, peso_salvo.peso_g
    return None


def _alocar_estoques(
    ausentes_agrupados: dict[tuple[str, str], dict[str, Any]],
    agrupados: dict[str, dict[str, Any]],
    pesos_usados: dict[str, PesoUnidade],
    extras: dict[tuple[str, str], EstoqueExtra],
) -> tuple[list[ItemNaDespensa], list[ItemNoExtra], list[ItemFaltante]]:
    extras_restantes = dict(extras)
    na_despensa: list[ItemNaDespensa] = []
    no_extra: list[ItemNoExtra] = []
    falta_comprar: list[ItemFaltante] = []

    for (_chave_aus, base_aus), dados in ausentes_agrupados.items():
        necessario_aus: Decimal = dados["quantidade"]
        achado = _buscar_extra_correspondente(extras_restantes, dados["ingrediente"], base_aus)
        usar_extra = Decimal("0")
        if achado is not None:
            chave_extra_dict, extra, disp_base, fator_extra = achado
            usar_extra = min(necessario_aus, disp_base)
            usar_na_base_extra = usar_extra * fator_extra
            fatias, novo_extra = extra.abater_fifo(usar_na_base_extra)
            extras_restantes[chave_extra_dict] = novo_extra
            no_extra.append(
                ItemNoExtra(
                    ingrediente=dados["ingrediente"],
                    base=extra.base,
                    precisa=necessario_aus * fator_extra,
                    em_estoque=extra.quantidade,
                    usar_do_extra=usar_na_base_extra,
                    custo_unitario=extra.custo_unitario,
                    chave_extra=extra.ingrediente,
                    fatias=fatias,
                )
            )
        restante = necessario_aus - usar_extra
        if 0 < restante <= _TOLERANCIA_QUANTIDADE:
            restante = Decimal("0")
        if restante > 0:
            motivo = (
                "Tem sobra de compra anterior, mas não o suficiente."
                if usar_extra > 0
                else "Não está na despensa."
            )
            falta_comprar.append(ItemFaltante(dados["ingrediente"], base_aus, restante, motivo))

    for nome_item, grupo in agrupados.items():
        item = grupo["item"]
        base_comp: str = grupo["base"]
        estoque_comp: Decimal = grupo["estoque_comp"]
        necessario: Decimal = grupo["necessario"]
        peso_s = pesos_usados.get(nome_item)
        peso_salvo_item: PesoUnidade | None = grupo.get("peso_salvo") or peso_s

        usar_despensa = min(necessario, estoque_comp) if estoque_comp > 0 else Decimal("0")
        restante = necessario - usar_despensa
        # Evita falta fantasma de "0 g" por dízima periódica (ex.: 1 - 200/300 × 300).
        if 0 < restante <= _TOLERANCIA_QUANTIDADE:
            usar_despensa = necessario
            restante = Decimal("0")
        if usar_despensa > 0:
            if item.base == UNIDADE and base_comp == GRAMA and peso_s is not None:
                usar_na_base_item = usar_despensa / peso_s.peso_g
            else:
                usar_na_base_item = usar_despensa
            na_despensa.append(
                ItemNaDespensa(
                    ingrediente=nome_item,
                    item=item,
                    base_comparacao=base_comp,
                    precisa=necessario,
                    em_estoque=estoque_comp,
                    usar_da_despensa=usar_despensa,
                    usar_na_base_item=usar_na_base_item,
                    peso_salvo=peso_s,
                )
            )

        if restante > 0:
            achado = _buscar_extra_correspondente(
                extras_restantes, nome_item, base_comp, peso_salvo=peso_salvo_item
            )
            usar_extra = Decimal("0")
            if achado is not None:
                chave_extra_dict, extra, disp_base, fator_extra = achado
                usar_extra = min(restante, disp_base)
                usar_na_base_extra = usar_extra * fator_extra
                fatias, novo_extra = extra.abater_fifo(usar_na_base_extra)
                extras_restantes[chave_extra_dict] = novo_extra
                if extra.base != base_comp and peso_salvo_item is not None:
                    pesos_usados[nome_item] = peso_salvo_item
                no_extra.append(
                    ItemNoExtra(
                        ingrediente=nome_item,
                        base=extra.base,
                        precisa=restante * fator_extra,
                        em_estoque=extra.quantidade,
                        usar_do_extra=usar_na_base_extra,
                        custo_unitario=extra.custo_unitario,
                        chave_extra=extra.ingrediente,
                        fatias=fatias,
                    )
                )
                restante -= usar_extra
            if 0 < restante <= _TOLERANCIA_QUANTIDADE:
                restante = Decimal("0")

        if restante > 0:
            motivo = (
                "Tem na despensa, mas não o suficiente para a receita."
                if (usar_despensa > 0 or usar_extra > 0)
                else "Estoque disponível zerado na despensa."
            )
            falta_comprar.append(ItemFaltante(nome_item, base_comp, restante, motivo, item_despensa=item))

    return na_despensa, no_extra, falta_comprar


def _decidir_situacao(
    impedimentos: list[Resposta],
    nao_perguntadas: list[str],
    pendencias_ingredientes: list[dict[str, Any]],
    ressalvas_pendentes: list[Resposta],
) -> str:
    if impedimentos:
        return "inviavel"
    if nao_perguntadas or pendencias_ingredientes:
        return "falta_informacao"
    if ressalvas_pendentes:
        return "precisa_confirmar_ressalva"
    return "viavel"


def registrar_resposta_cozinha(
    banco: str | Path,
    categoria: str,
    item: str,
    status: str,
    frase_original: str,
) -> dict[str, Any]:
    """Grava no SQLite o que a Dona Maria disse sobre equipamento, técnica, operação ou preferência."""
    estado = Estado(banco)
    try:
        anterior = estado.buscar_resposta(item, categoria=categoria)
    except ValueError:
        anterior = None
    try:
        resposta = estado.registrar_resposta(categoria, item, status, frase_original)
    except ValueError as erro:
        return erro_no_pedido(str(erro))
    saida: dict[str, Any] = {
        "situacao": "registrado",
        "item": resposta.rotulo,
        "categoria": resposta.categoria.value,
        "status": resposta.status.value,
        "frase_original": resposta.frase_original,
    }
    if anterior is not None and anterior.status is not resposta.status:
        saida["status_anterior"] = anterior.status.value
        saida["frase_anterior"] = anterior.frase_original
    return saida


def registrar_peso_de_unidade(
    planilha: str | Path,
    banco: str | Path,
    ingrediente: str,
    peso: object,
    unidade: str,
    frase_original: str,
) -> dict[str, Any]:
    """Converte peso + unidade em gramas e salva no SQLite para um item da despensa."""
    ingrediente = (ingrediente or "").strip()
    unidade = (unidade or "").strip()
    frase = (frase_original or "").strip()
    if not ingrediente:
        return erro_no_pedido("Informe o nome do ingrediente.")
    if not unidade:
        return erro_no_pedido("Informe a unidade do peso: g ou kg.")
    if not frase:
        return erro_no_pedido("Informe a frase original em que ela disse o peso.")

    try:
        peso_dec = para_decimal(peso)
    except ValueError:
        return erro_no_pedido(f"O peso precisa ser um número, e veio {peso!r}.")
    if peso_dec <= 0:
        return erro_no_pedido("O peso da unidade precisa ser maior que zero.")

    try:
        medida = interpretar_unidade(unidade, "no peso da unidade")
    except ErroUnidade as erro:
        return erro_no_pedido(str(erro))
    if medida.base != GRAMA:
        return erro_no_pedido(
            f"O peso da unidade precisa estar em peso (g ou kg), e veio {unidade!r}."
        )

    try:
        despensa = carregar(planilha)
    except (ErroPlanilha, ErroUnidade) as erro:
        return erro_na_planilha(str(erro))
    except OSError as erro:
        return erro_na_planilha(f"Não consegui abrir a planilha: {erro}")

    achados = despensa.procurar(ingrediente)
    if not achados:
        return {"situacao": Situacao.NAO_ENCONTRADO.value, "motivo": f"Não há {ingrediente!r} na despensa."}
    if len(achados) > 1:
        nomes = [item.nome for item in achados]
        return {
            "situacao": Situacao.AMBIGUO.value,
            "motivo": f"{ingrediente!r} pode ser mais de um item da despensa.",
            "candidatos": nomes,
            "falta_perguntar": f"qual destes ela quer dizer: {', '.join(nomes)}",
        }

    item = achados[0]
    if item.base == MILILITRO:
        return erro_no_pedido(
            f"{item.nome} foi comprado por volume ({item.unidade_original!r}), "
            "então peso por unidade não se aplica."
        )

    peso_g = peso_dec * medida.fator
    salvo = Estado(banco).registrar_peso_unidade(item.nome, peso_g, frase)
    return {
        "situacao": "registrado",
        "ingrediente": salvo.ingrediente,
        "peso_da_unidade": formatar_quantidade(salvo.peso_g, GRAMA),
        "frase_original": salvo.frase_original,
    }


def analisar_receita(
    planilha: str | Path,
    banco: str | Path,
    nome_prato: str,
    porcoes_receita: object,
    ingredientes: list[dict[str, Any]],
    exigencias: list[str],
    porcoes_delivery: object = None,
    ressalvas_confirmadas: list[str] | None = None,
    reservas_por_item: dict[str, Decimal] | None = None,
    extras_disponiveis: dict[tuple[str, str], EstoqueExtra] | None = None,
    url_receita: str | None = None,
    *,
    despensa: Despensa | None = None,
    estado: Estado | None = None,
    con: sqlite3.Connection | None = None,
) -> AnaliseReceita:
    """Analisa uma receita em domínio puro, devolvendo `Decimal` exatos e status estruturado.

    Quando `despensa`, `estado` e `con` são injetados (ex.: dentro de `aceitar_prato`),
    reutiliza a mesma leitura da planilha e a mesma conexão transacional SQLite.
    """
    prato = (nome_prato or "").strip()
    if not prato:
        raise ErroPedido("Informe o nome do prato.")
    url_validada = _validar_url_receita(url_receita)

    try:
        rec_porcoes = _inteiro_positivo(porcoes_receita, "porcoes_receita")
    except ValueError as erro:
        raise ErroPedido(str(erro)) from None

    if porcoes_delivery in (None, "", 0):
        del_porcoes = None
    else:
        try:
            del_porcoes = _inteiro_positivo(porcoes_delivery, "porcoes_delivery")
        except ValueError as erro:
            raise ErroPedido(str(erro)) from None

    if not ingredientes:
        raise ErroPedido("Informe a lista de ingredientes da receita.")

    exigencias_limpas = _limpar_exigencias(exigencias, prato)
    despensa_obj = carregar(planilha) if despensa is None else despensa
    estado_obj = Estado(banco) if estado is None else estado

    def _executar_com_con(con_ativa: sqlite3.Connection):
        reservas = (
            estado_obj.reservas_ativas_despensa(con_ativa)
            if reservas_por_item is None
            else reservas_por_item
        )
        extras = (
            estado_obj.estoque_extra_disponivel(con_ativa)
            if extras_disponiveis is None
            else extras_disponiveis
        )
        impedimentos, nao_perguntadas, ressalvas_pendentes, ressalvas_ok, exigencias_atendidas = (
            _avaliar_exigencias(estado_obj, con_ativa, exigencias_limpas, ressalvas_confirmadas)
        )
        ausentes, pendencias_ing, agrupados, pesos_usados, conversoes = _agrupar_ingredientes(
            despensa_obj, estado_obj, con_ativa, ingredientes, reservas, extras
        )
        na_despensa, no_extra, falta_comprar = _alocar_estoques(ausentes, agrupados, pesos_usados, extras)
        situacao = _decidir_situacao(impedimentos, nao_perguntadas, pendencias_ing, ressalvas_pendentes)
        cozinha_conhecida = tuple(
            r for r in estado_obj.listar_respostas(con_ativa) if r.categoria is not Categoria.PREFERENCIA
        )
        saldo_disponivel = estado_obj.saldo_disponivel(con_ativa)
        return (
            situacao,
            impedimentos,
            nao_perguntadas,
            ressalvas_pendentes,
            ressalvas_ok,
            exigencias_atendidas,
            pendencias_ing,
            na_despensa,
            no_extra,
            falta_comprar,
            pesos_usados,
            conversoes,
            cozinha_conhecida,
            saldo_disponivel,
        )

    if con is not None:
        dados_analise = _executar_com_con(con)
    else:
        with estado_obj.leitura() as con_leitura:
            dados_analise = _executar_com_con(con_leitura)

    (
        situacao,
        impedimentos,
        nao_perguntadas,
        ressalvas_pendentes,
        ressalvas_ok,
        exigencias_atendidas,
        pendencias_ing,
        na_despensa,
        no_extra,
        falta_comprar,
        pesos_usados,
        conversoes,
        cozinha_conhecida,
        saldo_disponivel,
    ) = dados_analise

    return AnaliseReceita(
        situacao=situacao,
        prato=prato,
        porcoes_receita=rec_porcoes,
        porcoes_delivery=del_porcoes,
        porcoes_efetivas=del_porcoes if del_porcoes is not None else rec_porcoes,
        impedimentos=tuple(impedimentos),
        nao_perguntadas=tuple(nao_perguntadas),
        ressalvas_pendentes=tuple(ressalvas_pendentes),
        ressalvas_confirmadas=tuple(ressalvas_ok),
        exigencias_atendidas=tuple(exigencias_atendidas),
        pendencias_ingredientes=tuple(pendencias_ing),
        na_despensa=tuple(na_despensa),
        no_extra=tuple(no_extra),
        falta_comprar=tuple(falta_comprar),
        pesos_usados=tuple(pesos_usados.values()),
        url_receita=url_validada,
        conversoes_caseiras=tuple(conversoes),
        cozinha_conhecida=cozinha_conhecida,
        saldo_disponivel=saldo_disponivel,
    )


def formatar_analise(analise: AnaliseReceita) -> dict[str, Any]:
    """Formata uma `AnaliseReceita` como dicionário de texto pronto (sem números crus)."""
    tem_na_despensa: list[dict[str, str]] = []
    for entry in analise.na_despensa:
        info = {
            "ingrediente": entry.ingrediente,
            "precisa": formatar_quantidade(entry.precisa, entry.base_comparacao),
            "em_estoque": formatar_quantidade(entry.em_estoque, entry.base_comparacao),
        }
        if entry.peso_salvo is not None:
            info["peso_informado"] = (
                f"{formatar_quantidade(entry.peso_salvo.peso_g, GRAMA)} por unidade "
                f"({entry.peso_salvo.frase_original})."
            )
        tem_na_despensa.append(info)
    for extra in analise.no_extra:
        tem_na_despensa.append(
            {
                "ingrediente": extra.ingrediente,
                "precisa": formatar_quantidade(extra.precisa, extra.base),
                "em_estoque": f"{formatar_quantidade(extra.em_estoque, extra.base)} (sobra de compra anterior)",
            }
        )

    falta_comprar = [
        {
            "ingrediente": item.ingrediente,
            "quantidade": formatar_quantidade(item.quantidade, item.base),
            "motivo": item.motivo,
        }
        for item in analise.falta_comprar
    ]

    porcoes_txt, origem_txt = origem_porcoes(analise.porcoes_receita, analise.porcoes_delivery)
    comum: dict[str, Any] = {
        "prato": analise.prato,
        "porcoes": porcoes_txt,
        "origem_porcoes": origem_txt,
        "saldo_disponivel": em_reais(analise.saldo_disponivel),
        "tem_na_despensa": tem_na_despensa,
        "falta_comprar": falta_comprar,
    }
    if analise.url_receita:
        comum["url_receita"] = analise.url_receita
    if analise.conversoes_caseiras:
        comum["conversoes_medidas"] = [c.observacao for c in analise.conversoes_caseiras]

    if analise.situacao == "inviavel":
        impedimentos = [
            {"item": r.rotulo, "categoria": r.categoria.value, "frase_original": r.frase_original}
            for r in analise.impedimentos
        ]
        descricoes = [f"{r.rotulo} (ela disse: {r.frase_original})" for r in analise.impedimentos]
        return {
            "situacao": "inviavel",
            "motivo": f"{analise.prato} não pode ser feito porque falta: {'; '.join(descricoes)}.",
            "impedimentos": impedimentos,
            **comum,
        }

    if analise.situacao == "falta_informacao":
        perguntas = [f"se ela tem ou consegue fazer: {rotulo}" for rotulo in analise.nao_perguntadas]
        for pend in analise.pendencias_ingredientes:
            if "falta_perguntar" in pend:
                perguntas.append(pend["falta_perguntar"])
        resposta_pendente: dict[str, Any] = {
            "situacao": "falta_informacao",
            "falta_perguntar": perguntas,
            "exigencias_nao_perguntadas": list(analise.nao_perguntadas),
            **comum,
        }
        if analise.nao_perguntadas and analise.cozinha_conhecida:
            resposta_pendente["cozinha_ja_registrada"] = [
                {"item": r.rotulo, "categoria": r.categoria.value, "status": r.status.value}
                for r in analise.cozinha_conhecida
            ]
        if analise.pendencias_ingredientes:
            resposta_pendente["pendencias_ingredientes"] = list(analise.pendencias_ingredientes)
        return resposta_pendente

    if analise.situacao == "precisa_confirmar_ressalva":
        ressalvas = [
            {"item": r.rotulo, "categoria": r.categoria.value, "frase_original": r.frase_original}
            for r in analise.ressalvas_pendentes
        ]
        perguntas_ressalva = [
            f"se, mesmo com a ressalva em {r.rotulo} (\"{r.frase_original}\"), "
            f"ela confirma que dá para fazer {analise.prato}"
            for r in analise.ressalvas_pendentes
        ]
        return {
            "situacao": "precisa_confirmar_ressalva",
            "ressalvas": ressalvas,
            "falta_perguntar": perguntas_ressalva,
            **comum,
        }

    atendidas = [r.rotulo for r in analise.exigencias_atendidas]
    avisos: list[str] = []
    for r in analise.ressalvas_confirmadas:
        atendidas.append(f"{r.rotulo} (com ressalva confirmada para este prato)")
        avisos.append(
            f"{r.rotulo} tem ressalva ({r.frase_original}), confirmada por ela para {analise.prato}."
        )
    for peso_s in analise.pesos_usados:
        avisos.append(
            f"Para {peso_s.ingrediente}, foi usado o peso de "
            f"{formatar_quantidade(peso_s.peso_g, GRAMA)} por unidade "
            f"informado por ela ({peso_s.frase_original}). Esse peso não está na planilha."
        )

    resultado: dict[str, Any] = {"situacao": "viavel", "exigencias_atendidas": atendidas, **comum}
    if avisos:
        resultado["avisos"] = avisos
    return resultado


def avaliar_receita(
    planilha: str | Path,
    banco: str | Path,
    nome_prato: str,
    porcoes_receita: object,
    ingredientes: list[dict[str, Any]],
    exigencias: list[str],
    porcoes_delivery: object = None,
    ressalvas_confirmadas: list[str] | None = None,
    url_receita: str | None = None,
) -> dict[str, Any]:
    """Avalia se a Dona Maria consegue fazer um prato, o que falta comprar e o que falta perguntar."""
    try:
        analise = analisar_receita(
            planilha,
            banco,
            nome_prato,
            porcoes_receita,
            ingredientes,
            exigencias,
            porcoes_delivery=porcoes_delivery,
            ressalvas_confirmadas=ressalvas_confirmadas,
            url_receita=url_receita,
        )
    except ErroPedido as erro:
        return erro_no_pedido(str(erro))
    except (ErroPlanilha, ErroUnidade) as erro:
        return erro_na_planilha(str(erro))
    except OSError as erro:
        return erro_na_planilha(f"Não consegui abrir a planilha: {erro}")

    return formatar_analise(analise)
