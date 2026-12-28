"""Plugin de perfil Hermes que bloqueia valores monetários não vindos das ferramentas.

Coleta valores autorizados de `conversation_history` (apenas `user` e `tool`), da
mensagem atual da usuária e dos retornos de `post_tool_call`. Antes de exibir ou
persistir a resposta final (`transform_llm_output` com `hold_stream=True`), substitui
o texto se houver qualquer valor em reais sem origem autorizada.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from .validador import (
    extrair_autorizados_historico,
    extrair_autorizados_payload,
    mensagem_bloqueio,
    tool_autoriza_valores,
    valores_nao_autorizados,
)

logger = logging.getLogger(__name__)

_LOG_PATH = Path(__file__).resolve().parents[2] / "local" / "guardrail.log"
_lock = threading.Lock()
_autorizados_por_sessao: dict[str, set[Decimal]] = {}


def _registrar_bloqueio(session_id: str, turn_id: str, bloqueados: list[str]) -> None:
    carimbo = datetime.now(timezone.utc).isoformat(timespec="seconds")
    detalhe = ", ".join(bloqueados)
    linha = (
        f"[{carimbo}] [guardrail-financeiro] BLOQUEADO "
        f"session={session_id or '-'} turn={turn_id or '-'} valores=[{detalhe}]\n"
    )
    logger.warning(linha.strip())
    try:
        _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with _LOG_PATH.open("a", encoding="utf-8") as arq:
            arq.write(linha)
    except OSError:
        pass


def _on_pre_llm_call(
    *,
    session_id: str = "",
    user_message: str = "",
    conversation_history: Any = None,
    **_: Any,
) -> None:
    extraidos = extrair_autorizados_historico(conversation_history, user_message)
    with _lock:
        atual = _autorizados_por_sessao.setdefault(session_id, set())
        atual |= extraidos


def _on_post_tool_call(
    *,
    tool_name: str = "",
    result: Any = None,
    session_id: str = "",
    **_: Any,
) -> None:
    if not tool_autoriza_valores(tool_name):
        return
    extraidos = extrair_autorizados_payload(result)
    if not extraidos:
        return
    with _lock:
        atual = _autorizados_por_sessao.setdefault(session_id, set())
        atual |= extraidos


def _on_transform_llm_output(
    *,
    response_text: str = "",
    session_id: str = "",
    turn_id: str = "",
    **_: Any,
) -> str | None:
    if not response_text:
        return None
    with _lock:
        autorizados = set(_autorizados_por_sessao.get(session_id, ()))
    bloqueados = valores_nao_autorizados(response_text, autorizados)
    if not bloqueados:
        return None
    _registrar_bloqueio(session_id, turn_id, bloqueados)
    return mensagem_bloqueio()


def _on_session_end(*, session_id: str = "", **_: Any) -> None:
    with _lock:
        _autorizados_por_sessao.pop(session_id, None)


def register(ctx) -> None:
    ctx.register_hook("pre_llm_call", _on_pre_llm_call)
    ctx.register_hook("post_tool_call", _on_post_tool_call)
    ctx.register_hook("transform_llm_output", _on_transform_llm_output, hold_stream=True)
    ctx.register_hook("on_session_end", _on_session_end)
