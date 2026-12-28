"""Helpers compartilhados de normalização de texto e formatação de respostas."""

import re
import unicodedata
from decimal import Decimal

from sabor.dinheiro import numero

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


def mesma_palavra(a: str, b: str) -> bool:
    """Igual, ou singular e plural regular da mesma palavra ('ovo'/'ovos', 'tomate'/'tomates')."""
    if a == b:
        return True
    curta, longa = sorted((a, b), key=len)
    return len(curta) >= 3 and longa in (curta + "s", curta + "es")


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
