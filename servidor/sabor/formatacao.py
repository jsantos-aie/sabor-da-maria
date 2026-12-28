"""Helpers compartilhados de normalização de texto e formatação de respostas."""

import re
import unicodedata
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import TypeVar

from sabor.dinheiro import numero

T = TypeVar("T")

_PALAVRAS_VAZIAS = frozenset({"de", "da", "do", "das", "dos", "em", "a", "o", "e"})


def remover_acentos(texto: str) -> str:
    """Remove acentos mantendo apenas caracteres base (NFKD)."""
    return "".join(
        letra for letra in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(letra)
    )


def palavras_busca(texto: str) -> tuple[str, ...]:
    """Extrai palavras alfanuméricas relevantes (minúsculas, sem acentos nem preposições)."""
    todas = re.findall(r"[a-z0-9]+", remover_acentos(texto).lower())
    return tuple(palavra for palavra in todas if palavra not in _PALAVRAS_VAZIAS)


def _plurais_possiveis(sing: str) -> set[str]:
    """Gera formas plurais regulares e irregulares comuns em português (sem acentos)."""
    if len(sing) < 3:
        return set()
    plurais = {sing + "s"}
    if sing[-1] not in "aeiou":
        plurais.add(sing + "es")
    if sing.endswith("ao"):
        raiz = sing[:-2]
        plurais.update((raiz + "oes", raiz + "aes", raiz + "aos"))
    elif sing.endswith(("al", "el", "ol", "ul")):
        plurais.add(sing[:-1] + "is")
    elif sing.endswith("m"):
        plurais.add(sing[:-1] + "ns")
    if sing.endswith("il") and len(sing) >= 4:
        plurais.update((sing[:-1] + "s", sing[:-2] + "eis"))
    return plurais


def mesma_palavra(a: str, b: str) -> bool:
    """Igual, ou singular e plural (regular ou irregular comum) da mesma palavra."""
    return a == b or b in _plurais_possiveis(a) or a in _plurais_possiveis(b)


def buscar_por_nome(nome: str, itens: Iterable[T], obter_nome: Callable[[T], str]) -> list[T]:
    """Busca itens por palavras-chave relevantes: primeiro match exato, depois por inclusão."""
    pedido = palavras_busca(nome)
    if not pedido:
        return []
    lista = list(itens)
    exatos = [item for item in lista if palavras_busca(obter_nome(item)) == pedido]
    if exatos:
        return exatos
    return [
        item
        for item in lista
        if all(any(mesma_palavra(p, q) for q in palavras_busca(obter_nome(item))) for p in pedido)
    ]


def formatar_quantidade(valor: Decimal, base: str) -> str:
    """Formata uma quantidade com vírgula decimal e sua unidade-base."""
    return f"{numero(valor)} {base}"


def erro_no_pedido(motivo: str) -> dict[str, str]:
    """Resposta padrão para entrada inválida do usuário ou do modelo."""
    return {"situacao": "erro_no_pedido", "motivo": motivo}


def erro_na_planilha(motivo: str) -> dict[str, str]:
    """Resposta padrão para erro ao abrir ou validar a planilha."""
    return {"situacao": "erro_na_planilha", "motivo": motivo}


def origem_porcoes(porcoes_receita: Decimal, porcoes_delivery: Decimal | None) -> tuple[str, str]:
    """Devolve (texto_porcoes, frase_explicando_a_origem)."""
    if porcoes_delivery is None:
        texto = numero(porcoes_receita, casas=0)
        return texto, f"Rendimento informado pela receita ({texto} porções)."
    texto_del = numero(porcoes_delivery, casas=0)
    texto_rec = numero(porcoes_receita, casas=0)
    return (
        texto_del,
        f"Ajustado por ela para o delivery ({texto_del} porções; a receita original rende {texto_rec}).",
    )
