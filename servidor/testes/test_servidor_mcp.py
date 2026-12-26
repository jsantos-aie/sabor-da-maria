"""A borda MCP: o servidor sobe como processo e responde pelo protocolo, como o Hermes vai chamar."""

import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVIDOR = Path(__file__).resolve().parents[1]


def _chamar(argumentos: dict, **ambiente: str) -> dict:
    async def conversa():
        processo = StdioServerParameters(
            command=sys.executable,
            args=["-m", "sabor.servidor_mcp"],
            cwd=str(SERVIDOR),
            env=ambiente or None,
        )
        async with Client(processo) as cliente:
            ferramentas = await cliente.list_tools()
            resultado = await cliente.call_tool("consultar_despensa", argumentos)
            return [f.name for f in ferramentas.tools], resultado

    nomes, resultado = asyncio.run(conversa())
    assert nomes == ["consultar_despensa"]
    assert not resultado.is_error
    return resultado.structured_content


def test_frango_pelo_protocolo():
    resposta = _chamar({"ingrediente": "frango", "quantidade": 200, "unidade": "g"})
    assert resposta["situacao"] == "calculado"
    assert resposta["custo"] == "R$ 2,80"


def test_cobertura_de_chocolate_pelo_protocolo():
    resposta = _chamar({"ingrediente": "cobertura de chocolate", "quantidade": 50, "unidade": "g"})
    assert resposta["situacao"] == "sem_custo_nessa_unidade"
    assert "custo" not in resposta
    assert "peso" in resposta["falta_perguntar"]


def test_sem_argumentos_lista_a_despensa():
    resposta = _chamar({})
    assert resposta["situacao"] == "lista"
    assert len(resposta["itens"]) == 37


def test_planilha_em_outro_lugar_por_variavel_de_ambiente(tmp_path):
    resposta = _chamar({}, SABOR_PLANILHA=str(tmp_path / "nao_existe.xlsx"))
    assert resposta["situacao"] == "erro_na_planilha"
