"""Arredondamento e escrita de valores em reais.

É o único lugar que arredonda. As contas correm com o valor exato e só a saída passa por aqui.
"""

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

_CENTAVO = Decimal("0.01")
_PRECISAO_RUIDO = Decimal("1e-12")


def _sem_zero_negativo(valor: Decimal, normalizado: Decimal) -> Decimal:
    return normalizado if valor == 0 else valor


def centavos(valor: Decimal) -> Decimal:
    """Arredonda para centavos, com meio centavo para cima (como ela faria na calculadora)."""
    if not isinstance(valor, Decimal):
        raise TypeError(f"dinheiro precisa ser Decimal, e veio {type(valor).__name__}")
    return _sem_zero_negativo(valor.quantize(_CENTAVO, rounding=ROUND_HALF_UP), Decimal("0.00"))


def centavos_para_cima(valor: Decimal) -> Decimal:
    """Arredonda para centavos sempre para cima (R9: preço mínimo nunca abaixo do custo)."""
    if not isinstance(valor, Decimal):
        raise TypeError(f"dinheiro precisa ser Decimal, e veio {type(valor).__name__}")
    # Remove apenas ruído de dízima periódica (ex.: ...00000000003) sem esconder prejuízo real sub-centavo.
    limpo = valor.quantize(_PRECISAO_RUIDO, rounding=ROUND_HALF_UP)
    return _sem_zero_negativo(limpo.quantize(_CENTAVO, rounding=ROUND_CEILING), Decimal("0.00"))


def em_reais(valor: Decimal) -> str:
    """Escreve o valor como ela lê: R$ 1.234,50."""
    inteiro, _, fracao = f"{centavos(valor):,.2f}".partition(".")
    return f"R$ {inteiro.replace(',', '.')},{fracao}"


def numero(valor: Decimal, casas: int = 6) -> str:
    """Escreve um número com vírgula, sem zeros sobrando: 0.014000 vira "0,014"."""
    limite = Decimal(1).scaleb(-casas)
    arredondado = _sem_zero_negativo(valor.quantize(limite, rounding=ROUND_HALF_UP), Decimal("0"))
    texto = f"{arredondado:f}"
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def em_reais_exato(valor: Decimal, casas: int = 6) -> str:
    """Escreve um custo unitário sem esconder frações de centavo: R$ 0,014. Nunca menos de 2 casas."""
    texto = numero(valor, casas)
    inteiro, _, fracao = texto.partition(",")
    return f"R$ {inteiro},{fracao.ljust(2, '0')}"
