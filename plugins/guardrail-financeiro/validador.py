"""Validação determinística de valores monetários no texto livre do modelo.

Módulo puro (apenas biblioteca padrão Python, sem importar Hermes) para poder ser
testado isoladamente com pytest.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

_RE_VALOR_MONETARIO = re.compile(
    r"(?:"
    r"R\$\s*-?\s*(?P<rs>\d{1,3}(?:\.\d{3})+(?:,\d{1,6})?|\d+(?:[.,]\d{1,6})?)"
    r"|"
    r"(?<!\w)(?P<reais>\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s+rea(?:is|l)\b"
    r")",
    re.IGNORECASE,
)

# Números com exatamente duas casas decimais após vírgula ditos pela própria usuária
# (ex.: "posso cobrar 12,50?"). Nunca autoriza inteiros soltos ("4 porções", "500 g").
_RE_DECIMAL_BR_USUARIO = re.compile(r"(?<!\w)(\d{1,3}(?:\.\d{3})*,\d{2})(?!\w)")
_RE_MILHAR_INTEIRO = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_RE_UNTRUSTED = re.compile(r"<untrusted_tool_result[^>]*>(.*?)</untrusted_tool_result>", re.S)


def _parse_numero_br(texto: str) -> Decimal | None:
    """Converte representação numérica BR/US para magnitude Decimal positiva."""
    bruto = (texto or "").strip()
    if not bruto:
        return None
    if "," in bruto:
        normalizado = bruto.replace(".", "").replace(",", ".")
    elif _RE_MILHAR_INTEIRO.match(bruto):
        normalizado = bruto.replace(".", "")
    else:
        normalizado = bruto
    try:
        return abs(Decimal(normalizado))
    except InvalidOperation:
        return None


def extrair_valores_monetarios(texto: str) -> list[tuple[str, Decimal]]:
    """Devolve [(trecho_exato, valor_decimal), ...] para ocorrências de R$ ou 'reais/real'."""
    achados: list[tuple[str, Decimal]] = []
    for match in _RE_VALOR_MONETARIO.finditer(texto or ""):
        numero_str = match.group("rs") or match.group("reais")
        valor = _parse_numero_br(numero_str)
        if valor is not None:
            achados.append((match.group(0), valor))
    return achados


def extrair_autorizados_usuario(texto: str) -> set[Decimal]:
    """Extrai valores informados pela própria Dona Maria (R$, 'reais' ou decimal XX,YY)."""
    autorizados = {valor for _, valor in extrair_valores_monetarios(texto)}
    for match in _RE_DECIMAL_BR_USUARIO.finditer(texto or ""):
        valor = _parse_numero_br(match.group(1))
        if valor is not None:
            autorizados.add(valor)
    return autorizados


def _extrair_texto_de_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        partes = [
            bloco["text"]
            for bloco in content
            if isinstance(bloco, dict) and isinstance(bloco.get("text"), str)
        ]
        return "\n".join(partes)
    return ""


def _coletar_autorizados_recursivo(obj: Any, destino: set[Decimal], *, profundidade: int = 0) -> None:
    if profundidade > 6:
        return
    if isinstance(obj, dict):
        for v in obj.values():
            _coletar_autorizados_recursivo(v, destino, profundidade=profundidade + 1)
        return
    if isinstance(obj, (list, tuple)):
        for item in obj:
            _coletar_autorizados_recursivo(item, destino, profundidade=profundidade + 1)
        return
    if not isinstance(obj, str):
        return

    for _, valor in extrair_valores_monetarios(obj):
        destino.add(valor)

    # Desembrulha envelopes <untrusted_tool_result> e JSON escapado (ex.: {"result": "..."}).
    candidato = obj.strip()
    match_untrusted = _RE_UNTRUSTED.search(candidato)
    if match_untrusted:
        _coletar_autorizados_recursivo(match_untrusted.group(1).strip(), destino, profundidade=profundidade + 1)
        return

    if (candidato.startswith("{") and candidato.endswith("}")) or (
        candidato.startswith("[") and candidato.endswith("]")
    ):
        try:
            parsed = json.loads(candidato)
        except (ValueError, TypeError):
            return
        _coletar_autorizados_recursivo(parsed, destino, profundidade=profundidade + 1)


def extrair_autorizados_payload(payload: Any) -> set[Decimal]:
    """Extrai todos os valores monetários devolvidos por uma ferramenta (JSON ou texto)."""
    autorizados: set[Decimal] = set()
    _coletar_autorizados_recursivo(payload, autorizados)
    return autorizados


def extrair_autorizados_historico(conversation_history: Any, user_message: str = "") -> set[Decimal]:
    """Reconstrói valores autorizados a partir de mensagens `user` e `tool`.

    Mensagens `assistant` e `system` são ignoradas para impedir auto-autorização de alucinações.
    """
    autorizados = extrair_autorizados_usuario(user_message)
    if not isinstance(conversation_history, (list, tuple)):
        return autorizados
    for msg in conversation_history:
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        if role == "user":
            autorizados |= extrair_autorizados_usuario(_extrair_texto_de_content(msg.get("content")))
        elif role == "tool":
            autorizados |= extrair_autorizados_payload(msg.get("content"))
    return autorizados


def valores_nao_autorizados(response_text: str, autorizados: set[Decimal]) -> list[str]:
    """Retorna os trechos monetários presentes na resposta que não estão em `autorizados`."""
    bloqueados: list[str] = []
    vistos: set[str] = set()
    for trecho, valor in extrair_valores_monetarios(response_text):
        if valor not in autorizados and trecho not in vistos:
            vistos.add(trecho)
            bloqueados.append(trecho)
    return sorted(bloqueados)


def mensagem_bloqueio() -> str:
    """Resposta segura entregue no lugar de um texto com valor não vindo das ferramentas.

    Não ecoa o valor bloqueado nem traz qualquer R$ ilustrativo.
    """
    return (
        "Segurei esta resposta antes de enviar porque ela trazia um valor em reais que não "
        "passou pela calculadora da despensa.\n\n"
        "Para não correr o risco de errar nenhuma conta e te dar prejuízo, pode repetir o "
        "ingrediente, a quantidade ou o prato que a senhora quer conferir que eu faço o "
        "cálculo certinho?"
    )
