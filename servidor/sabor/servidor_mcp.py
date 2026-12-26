"""Servidor MCP do Sabor da Maria. Só expõe as ferramentas: nenhuma conta aqui.

Rodar: uv run python -m sabor.servidor_mcp   (a partir da pasta servidor/)
"""

import os
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from sabor.consulta import consultar

PLANILHA_PADRAO = Path(__file__).resolve().parents[2] / "dados" / "despensa_dona_maria.xlsx"

servidor = MCPServer(
    "sabor-da-maria",
    instructions=(
        "Ferramentas da despensa da Dona Maria. Todo valor em reais dito a ela precisa vir "
        "daqui. Nunca calcule nem estime um valor por conta própria."
    ),
)


def caminho_da_planilha() -> Path:
    """A planilha fica em dados/, ao lado de servidor/. SABOR_PLANILHA aponta para outro lugar."""
    return Path(os.environ.get("SABOR_PLANILHA") or PLANILHA_PADRAO)


@servidor.tool()
def consultar_despensa(
    ingrediente: Annotated[
        str,
        Field(description='Nome do ingrediente, como ela disse. Exemplo: "frango". Vazio lista a despensa inteira.'),
    ] = "",
    quantidade: Annotated[
        float,
        Field(description="Quanto do ingrediente. Exemplo: 200. Deixe 0 se ela não pediu um custo."),
    ] = 0,
    unidade: Annotated[
        str,
        Field(description='Unidade da quantidade: "g", "kg", "ml", "L" ou "un". Vazio se não há quantidade.'),
    ] = "",
    peso_da_unidade_g: Annotated[
        float,
        Field(
            description="Peso de UMA unidade do item, em gramas. Só quando a própria Dona Maria disse esse "
            'peso na conversa ("a cobertura tem 1 kg" vira 1000). Deixe 0 nos outros casos. Nunca um palpite seu.'
        ),
    ] = 0,
) -> dict[str, Any]:
    """Consulta a despensa da Dona Maria: o que ela tem, quanto pagou e quanto custa uma quantidade.

    Três formas de usar:
    - Sem argumentos: lista todos os itens, com estoque e custo unitário.
    - Só `ingrediente`: mostra esse item.
    - `ingrediente`, `quantidade` e `unidade`: calcula quanto custa essa quantidade.

    Leia o campo `situacao` da resposta:
    - "calculado": o valor está em `custo` e a conta em `conta`. Repita esses textos; não refaça a conta.
    - "sem_custo_nessa_unidade": não há valor. Pergunte a ela o que está em `falta_perguntar`. Não estime.
    - "ambiguo": pergunte qual dos `candidatos` ela quer dizer.
    - "nao_encontrado": o item não está na despensa. Não é custo zero.
    - "erro_no_pedido" ou "erro_na_planilha": explique o `motivo`.
    """
    # Os parâmetros são tipos simples, sem "ou nulo": o Gemini falhava ao montar a chamada com
    # o esquema anterior. Vazio e zero querem dizer "não informado".
    return consultar(
        caminho_da_planilha(),
        ingrediente or None,
        quantidade or None,
        unidade or None,
        peso_da_unidade_g or None,
    )


def main() -> None:
    servidor.run()


if __name__ == "__main__":
    main()
