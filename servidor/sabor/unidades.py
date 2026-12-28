"""Conversão de unidades: "balde 2kg" vira 2000 g.

Toda quantidade é levada a uma de três unidades-base: grama (peso), mililitro (volume) ou
unidade (contagem). Não há conversão entre elas: sem saber quanto pesa um ovo, "50 g de ovo"
não tem resposta.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

GRAMA = "g"
MILILITRO = "ml"
UNIDADE = "un"

_SIMPLES: dict[str, tuple[Decimal, str]] = {
    "g": (Decimal(1), GRAMA),
    "kg": (Decimal(1000), GRAMA),
    "ml": (Decimal(1), MILILITRO),
    "l": (Decimal(1000), MILILITRO),
    "un": (Decimal(1), UNIDADE),
    "unidade": (Decimal(1), UNIDADE),
    "unidades": (Decimal(1), UNIDADE),
}

# Embalagem com tamanho declarado: "balde 2kg", "un 500ml", "pacote 1,5 kg".
_EMBALAGEM = re.compile(r"^[^\W\d]+\s+(\d+(?:[.,]\d+)?)\s*(kg|g|ml|l)$")


class ErroUnidade(ValueError):
    """Unidade que o sistema não sabe converter. Guarda o texto original em `unidade`."""

    def __init__(self, unidade: str, onde: str | None = None):
        self.unidade = unidade
        self.onde = onde
        local = f" em {onde}" if onde else ""
        super().__init__(
            f"Unidade desconhecida{local}: {unidade!r}. "
            "Aceitas: g, kg, ml, L, un, ou uma embalagem com tamanho, como 'balde 2kg'."
        )


@dataclass(frozen=True)
class Medida:
    """Quanto vale uma unidade escrita, na unidade-base. "kg" é 1000 de "g"."""

    fator: Decimal
    base: str


def para_decimal(valor: object) -> Decimal:
    """Converte número da planilha ou da conversa para Decimal.

    O float passa por str() antes, para não carregar o erro binário: 24.9 vira Decimal("24.9"),
    e não 24.89999999999999857891452848.
    """
    if valor is None or isinstance(valor, bool):
        raise ValueError(f"não é um número: {valor!r}")
    if isinstance(valor, Decimal):
        numero = valor
    else:
        texto = str(valor).strip().replace(",", ".")
        try:
            numero = Decimal(texto)
        except InvalidOperation:
            raise ValueError(f"não é um número: {valor!r}") from None
    if not numero.is_finite():
        raise ValueError(f"não é um número: {valor!r}")
    return numero


def interpretar_unidade(texto: str, onde: str | None = None) -> Medida:
    """Lê uma unidade escrita e devolve o fator para a unidade-base."""
    limpo = " ".join(str(texto).split()).lower()
    if limpo in _SIMPLES:
        fator, base = _SIMPLES[limpo]
        return Medida(fator, base)
    embalagem = _EMBALAGEM.match(limpo)
    if embalagem:
        tamanho, unidade = embalagem.groups()
        valor_tamanho = para_decimal(tamanho)
        if valor_tamanho <= 0:
            raise ErroUnidade(texto, onde)
        fator, base = _SIMPLES[unidade]
        return Medida(valor_tamanho * fator, base)
    raise ErroUnidade(texto, onde)


def para_base(quantidade: Decimal, unidade: str, onde: str | None = None) -> tuple[Decimal, str]:
    """Leva uma quantidade para a unidade-base: 2 "kg" vira (2000, "g")."""
    medida = interpretar_unidade(unidade, onde)
    return quantidade * medida.fator, medida.base
