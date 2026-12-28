"""Cálculo de CMV por porção e cenários de preço (R5, R9, R10 e R11).

Módulo puro: não conhece SQLite, MCP nem Hermes.
"""

from dataclasses import dataclass
from decimal import Decimal

from sabor.dinheiro import centavos, centavos_para_cima

TAXA_DELIVERY = Decimal("0.10")
FATOR_LIQUIDO = Decimal("1") - TAXA_DELIVERY
CHAVE_TAXA_DELIVERY = f"taxa_{int(TAXA_DELIVERY * 100)}_porcento"
MARGENS_CENARIOS: tuple[Decimal, ...] = (Decimal("0.20"), Decimal("0.30"), Decimal("0.40"))


@dataclass(frozen=True)
class CenarioPreco:
    nome: str
    margem_alvo: Decimal
    preco: Decimal
    taxa: Decimal
    lucro: Decimal
    margem_real: Decimal


@dataclass(frozen=True)
class Precificacao:
    custo_total_exato: Decimal
    cmv_por_porcao_exato: Decimal
    cmv_por_porcao: Decimal
    porcoes: Decimal
    minimo: CenarioPreco
    cenarios: tuple[CenarioPreco, ...]


def _exigir_decimal_positivo(valor: object, nome: str) -> Decimal:
    if not isinstance(valor, Decimal):
        raise TypeError(f"{nome} precisa ser Decimal, e veio {type(valor).__name__}")
    if valor <= 0:
        raise ValueError(f"{nome} precisa ser maior que zero, e veio {valor}")
    return valor


def _lucro_exibido(
    preco: Decimal,
    taxa: Decimal,
    cmv_exato: Decimal,
    lucro_exato: Decimal,
) -> Decimal:
    """Evita double-rounding em preços ,X5 onde taxa e lucro arredondam ambos para cima."""
    lucro = centavos(lucro_exato)
    cmv_cent = centavos(cmv_exato)
    if cmv_exato == cmv_cent and taxa + cmv_cent + lucro > preco:
        return preco - taxa - cmv_cent
    return lucro


def _montar_cenario(nome: str, cmv_exato: Decimal, margem_alvo: Decimal) -> CenarioPreco:
    divisor = FATOR_LIQUIDO - margem_alvo
    if divisor <= 0:
        raise ValueError(f"Margem inválida: {margem_alvo}")
    preco = centavos_para_cima(cmv_exato / divisor)
    taxa = centavos(preco * TAXA_DELIVERY)
    lucro_exato = FATOR_LIQUIDO * preco - cmv_exato
    lucro = _lucro_exibido(preco, taxa, cmv_exato, lucro_exato)
    margem_real = lucro_exato / preco
    return CenarioPreco(
        nome=nome,
        margem_alvo=margem_alvo,
        preco=preco,
        taxa=taxa,
        lucro=lucro,
        margem_real=margem_real,
    )


def calcular_cmv_e_precos(custo_total_exato: Decimal, porcoes: Decimal) -> Precificacao:
    """R5, R9 e R10: CMV por porção, preço mínimo (sem lucro) e cenários de margem configurados."""
    custo = _exigir_decimal_positivo(custo_total_exato, "custo_total_exato")
    qtd_porcoes = _exigir_decimal_positivo(porcoes, "porcoes")
    cmv_exato = custo / qtd_porcoes
    minimo = _montar_cenario("Mínimo, sem lucro", cmv_exato, Decimal("0"))
    cenarios = tuple(
        _montar_cenario(f"Margem de {int(m * 100)}%", cmv_exato, m)
        for m in MARGENS_CENARIOS
    )
    return Precificacao(
        custo_total_exato=custo,
        cmv_por_porcao_exato=cmv_exato,
        cmv_por_porcao=centavos(cmv_exato),
        porcoes=qtd_porcoes,
        minimo=minimo,
        cenarios=cenarios,
    )


def avaliar_preco_escolhido(
    cmv_por_porcao_exato: Decimal,
    preco_escolhido: Decimal,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Devolve (preco_centavos, taxa_10_porcento, lucro_ou_prejuizo, margem_real)."""
    cmv = _exigir_decimal_positivo(cmv_por_porcao_exato, "cmv_por_porcao_exato")
    preco = centavos(_exigir_decimal_positivo(preco_escolhido, "preco_escolhido"))
    if preco <= 0:
        raise ValueError(f"preco_escolhido precisa ser de pelo menos R$ 0,01, e veio {preco_escolhido}")
    taxa = centavos(preco * TAXA_DELIVERY)
    lucro_exato = FATOR_LIQUIDO * preco - cmv
    lucro = _lucro_exibido(preco, taxa, cmv, lucro_exato)
    margem_real = lucro_exato / preco
    return preco, taxa, lucro, margem_real


def prejuizo_por_porcao_exato(
    cmv_por_porcao_exato: Decimal,
    preco_centavos: Decimal,
) -> Decimal:
    """Prejuízo exato por porção antes de arredondar; zero quando não há prejuízo."""
    cmv = _exigir_decimal_positivo(cmv_por_porcao_exato, "cmv_por_porcao_exato")
    preco = _exigir_decimal_positivo(preco_centavos, "preco_centavos")
    diferenca = cmv - FATOR_LIQUIDO * preco
    return diferenca if diferenca > 0 else Decimal("0")
