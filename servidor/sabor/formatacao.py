"""Helpers compartilhados de normalização de texto e formatação de respostas."""

import unicodedata
from decimal import Decimal

from sabor.dinheiro import numero


def remover_acentos(texto: str) -> str:
    """Remove acentos mantendo apenas caracteres base (NFKD)."""
    return "".join(
        letra for letra in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(letra)
    )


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
