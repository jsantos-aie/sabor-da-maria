"""Conversão determinística de medidas caseiras e 'a gosto' (Etapa 5).

As unidades padrão (g, kg, ml, L, un) vivem em `unidades.py`.
Aqui moram apenas conversões culinárias de receitas da internet (xícara, colher, pitada,
dente, maço, ramo, folha, fio e 'a gosto'). Toda conversão devolve uma frase pronta
explicando a regra/estimativa aplicada, para transparência com a Dona Maria.
"""

from dataclasses import dataclass
from decimal import Decimal
import re
import unicodedata

from sabor.dinheiro import numero
from sabor.unidades import GRAMA, MILILITRO, UNIDADE


class ErroMedida(ValueError):
    """Medida caseira desconhecida ou incompatível com a unidade-base do ingrediente."""


@dataclass(frozen=True)
class ConversaoCaseira:
    """Resultado de converter uma medida caseira para unidade-base (`g` ou `ml`)."""

    quantidade: Decimal
    base: str
    unidade_original: str
    medida_canonica: str
    observacao: str


# Normalização: remove acentos, troca pontuação/underline por espaço e colapsa espaços.
def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        letra
        for letra in unicodedata.normalize("NFKD", str(texto).lower())
        if not unicodedata.combining(letra)
    )
    limpo = re.sub(r"[_\-./]+", " ", sem_acento)
    return " ".join(limpo.split())


_ALIASES_A_GOSTO = frozenset({"a gosto", "agosto", "qb", "q b", "quanto baste"})

# Medidas de volume (valor em ml por 1 unidade da medida caseira).
_VOLUME_ML: dict[str, tuple[str, Decimal]] = {
    "xicara": ("xícara", Decimal("240")),
    "xicaras": ("xícara", Decimal("240")),
    "xicara de cha": ("xícara", Decimal("240")),
    "xicaras de cha": ("xícara", Decimal("240")),
    "xic": ("xícara", Decimal("240")),
    "xc": ("xícara", Decimal("240")),
    "copo": ("copo", Decimal("200")),
    "copos": ("copo", Decimal("200")),
    "copo americano": ("copo", Decimal("200")),
    "copos americanos": ("copo", Decimal("200")),
    "colher de sopa": ("colher de sopa", Decimal("15")),
    "colheres de sopa": ("colher de sopa", Decimal("15")),
    "colher sopa": ("colher de sopa", Decimal("15")),
    "colheres sopa": ("colher de sopa", Decimal("15")),
    "c sopa": ("colher de sopa", Decimal("15")),
    "cs": ("colher de sopa", Decimal("15")),
    "colher de sobremesa": ("colher de sobremesa", Decimal("10")),
    "colheres de sobremesa": ("colher de sobremesa", Decimal("10")),
    "colher sobremesa": ("colher de sobremesa", Decimal("10")),
    "colheres sobremesa": ("colher de sobremesa", Decimal("10")),
    "c sobremesa": ("colher de sobremesa", Decimal("10")),
    "colher de cha": ("colher de chá", Decimal("5")),
    "colheres de cha": ("colher de chá", Decimal("5")),
    "colher cha": ("colher de chá", Decimal("5")),
    "colheres cha": ("colher de chá", Decimal("5")),
    "c cha": ("colher de chá", Decimal("5")),
    "cc": ("colher de chá", Decimal("5")),
    "colher de cafe": ("colher de café", Decimal("2.5")),
    "colheres de cafe": ("colher de café", Decimal("2.5")),
    "colher cafe": ("colher de café", Decimal("2.5")),
    "colheres cafe": ("colher de café", Decimal("2.5")),
    "c cafe": ("colher de café", Decimal("2.5")),
}

# Medidas discretas em gramas.
_DISCRETAS_G: dict[str, tuple[str, Decimal]] = {
    "pitada": ("pitada", Decimal("1")),
    "pitadas": ("pitada", Decimal("1")),
    "dente": ("dente", Decimal("5")),
    "dentes": ("dente", Decimal("5")),
    "maco": ("maço", Decimal("100")),
    "macos": ("maço", Decimal("100")),
    "ramo": ("ramo", Decimal("10")),
    "ramos": ("ramo", Decimal("10")),
    "punhado": ("punhado", Decimal("10")),
    "punhados": ("punhado", Decimal("10")),
}

_TERMOS_LIQUIDOS = (
    "oleo",
    "azeite",
    "vinagre",
    "aceto",
    "agua",
    "shoyu",
    "molho ingles",
    "suco",
    "vinho",
    "leite de coco",
    "adocante liquido",
)

# Densidades terminantes em g/ml, do termo mais específico ao mais genérico.
_DENSIDADES_G_POR_ML: tuple[tuple[str, Decimal], ...] = (
    ("farinha de mandioca", Decimal("0.6")),
    ("farinha", Decimal("0.5")),
    ("fuba", Decimal("0.65")),
    ("polenta", Decimal("0.65")),
    ("acucar", Decimal("0.75")),
    ("sal", Decimal("1.0")),
    ("manteiga", Decimal("1.0")),
    ("margarina", Decimal("1.0")),
    ("arroz", Decimal("0.85")),
    ("feijao", Decimal("0.75")),
    ("leite ninho", Decimal("0.5")),
    ("leite em po", Decimal("0.5")),
    ("queijo", Decimal("0.4")),
    ("parmesao", Decimal("0.4")),
    ("mussarela", Decimal("0.4")),
    ("amendoa", Decimal("0.4")),
    ("cheiro verde", Decimal("0.2")),
    ("salsinha", Decimal("0.2")),
    ("coentro", Decimal("0.2")),
    ("cebolinha", Decimal("0.2")),
    ("couve", Decimal("0.2")),
    ("canela", Decimal("0.5")),
    ("acafrao", Decimal("0.5")),
    ("curcuma", Decimal("0.5")),
    ("pimenta", Decimal("0.5")),
    ("oregano", Decimal("0.5")),
    ("paprica", Decimal("0.5")),
    ("caldo", Decimal("0.5")),
    ("tempero", Decimal("0.5")),
)

_DENSIDADE_SOLIDO_PADRAO = Decimal("0.8")


def eh_a_gosto(unidade: str) -> bool:
    """Retorna True se a unidade representa 'a gosto' / 'quanto baste'."""
    if not unidade:
        return False
    return _normalizar(unidade) in _ALIASES_A_GOSTO


def _eh_liquido(ingrediente_norm: str) -> bool:
    if any(termo in ingrediente_norm for termo in _TERMOS_LIQUIDOS):
        return True
    if "leite" in ingrediente_norm:
        bloqueadores = ("po", "ninho", "condensado", "creme")
        if not any(b in ingrediente_norm.split() for b in bloqueadores):
            return True
    return False


def _densidade_g_por_ml(ingrediente_norm: str) -> Decimal:
    for termo, densidade in _DENSIDADES_G_POR_ML:
        if termo in ingrediente_norm:
            return densidade
    return _DENSIDADE_SOLIDO_PADRAO


def _mensagem_erro(unidade: str) -> str:
    return (
        f"Unidade desconhecida: {unidade!r}. "
        "Aceitas: g, kg, ml, L, un, embalagem com tamanho (como 'balde 2kg'), "
        "ou medidas caseiras (xícara, copo, colher de sopa, colher de sobremesa, "
        "colher de chá, colher de café, pitada, fio, dente, maço, ramo, folha, punhado, a gosto)."
    )


def converter_medida_caseira(
    unidade: str,
    quantidade: Decimal,
    ingrediente: str = "",
    base_alvo: str | None = None,
) -> ConversaoCaseira:
    """Converte uma medida caseira (ou 'a gosto') para `g` ou `ml` com observação explícita."""
    if not isinstance(quantidade, Decimal):
        raise TypeError(f"quantidade precisa ser Decimal, e veio {type(quantidade).__name__}")

    un_norm = _normalizar(unidade)
    ing_norm = _normalizar(ingrediente)
    nome_exibicao = " ".join(str(ingrediente).split()) or "ingrediente"

    if eh_a_gosto(unidade):
        if base_alvo == UNIDADE:
            raise ErroMedida(
                f"'a gosto' não se aplica a {nome_exibicao}, que é contado por unidade ({UNIDADE})."
            )
        if quantidade < 0:
            raise ErroMedida(f"A quantidade de {nome_exibicao} não pode ser negativa.")
        multiplicador = Decimal("1") if quantidade == 0 else quantidade
        if base_alvo == MILILITRO or (base_alvo != GRAMA and _eh_liquido(ing_norm)):
            base = MILILITRO
            porcao = Decimal("5")
        elif "sal" in ing_norm.split():
            base = GRAMA
            porcao = Decimal("3")
        else:
            base = GRAMA
            porcao = Decimal("2")
        total = porcao * multiplicador
        obs = f"{nome_exibicao} 'a gosto' estimado por padrão em {numero(total)} {base}."
        return ConversaoCaseira(
            quantidade=total,
            base=base,
            unidade_original=unidade,
            medida_canonica="a gosto",
            observacao=obs,
        )

    if quantidade <= 0:
        raise ErroMedida(f"A quantidade de {nome_exibicao} precisa ser maior que zero.")

    # Medidas de volume (xícara, copo, colheres).
    if un_norm in _VOLUME_ML:
        canonica, ml_por_medida = _VOLUME_ML[un_norm]
        if base_alvo == MILILITRO:
            base = MILILITRO
        elif base_alvo == GRAMA:
            base = GRAMA
        else:
            base = MILILITRO if _eh_liquido(ing_norm) else GRAMA

        if base == MILILITRO:
            fator = ml_por_medida
        else:
            fator = ml_por_medida * _densidade_g_por_ml(ing_norm)
        total = quantidade * fator
        obs = (
            f"{numero(quantidade)} {canonica}(s) de {nome_exibicao} convertidas por tabela padrão: "
            f"{numero(total)} {base} ({numero(fator)} {base} por {canonica})."
        )
        return ConversaoCaseira(
            quantidade=total,
            base=base,
            unidade_original=unidade,
            medida_canonica=canonica,
            observacao=obs,
        )

    # Fio (azeite/óleo).
    if un_norm in ("fio", "fios"):
        base = GRAMA if base_alvo == GRAMA else MILILITRO
        fator = Decimal("5")
        total = quantidade * fator
        obs = (
            f"{numero(quantidade)} fio(s) de {nome_exibicao} estimados por padrão: "
            f"{numero(total)} {base} ({numero(fator)} {base} por fio)."
        )
        return ConversaoCaseira(
            quantidade=total,
            base=base,
            unidade_original=unidade,
            medida_canonica="fio",
            observacao=obs,
        )

    # Folha (couve, louro, etc.).
    if un_norm in ("folha", "folhas"):
        if base_alvo == MILILITRO:
            raise ErroMedida(
                f"A medida {unidade!r} (peso) não se aplica a {nome_exibicao}, medido em volume ({MILILITRO})."
            )
        if "couve" in ing_norm:
            fator = Decimal("25")
        elif "louro" in ing_norm:
            fator = Decimal("1")
        else:
            fator = Decimal("10")
        total = quantidade * fator
        obs = (
            f"{numero(quantidade)} folha(s) de {nome_exibicao} estimadas por padrão: "
            f"{numero(total)} g ({numero(fator)} g por folha)."
        )
        return ConversaoCaseira(
            quantidade=total,
            base=GRAMA,
            unidade_original=unidade,
            medida_canonica="folha",
            observacao=obs,
        )

    # Demais medidas discretas em gramas.
    if un_norm in _DISCRETAS_G:
        if base_alvo == MILILITRO:
            raise ErroMedida(
                f"A medida {unidade!r} (peso) não se aplica a {nome_exibicao}, medido em volume ({MILILITRO})."
            )
        canonica, fator = _DISCRETAS_G[un_norm]
        total = quantidade * fator
        obs = (
            f"{numero(quantidade)} {canonica}(s) de {nome_exibicao} estimados por padrão: "
            f"{numero(total)} g ({numero(fator)} g por {canonica})."
        )
        return ConversaoCaseira(
            quantidade=total,
            base=GRAMA,
            unidade_original=unidade,
            medida_canonica=canonica,
            observacao=obs,
        )

    raise ErroMedida(_mensagem_erro(unidade))
