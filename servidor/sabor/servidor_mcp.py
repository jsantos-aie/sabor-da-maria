"""Servidor MCP do Sabor da Maria. Só expõe as ferramentas: nenhuma conta aqui.

Rodar: uv run python -m sabor.servidor_mcp   (a partir da pasta servidor/)
"""

import os
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, Field

from sabor.consulta import consultar
from sabor.viabilidade import (
    avaliar_receita as _avaliar_receita,
    registrar_peso_de_unidade as _registrar_peso_de_unidade,
    registrar_resposta_cozinha as _registrar_resposta_cozinha,
)

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
PLANILHA_PADRAO = RAIZ_PROJETO / "dados" / "despensa_dona_maria.xlsx"
BANCO_PADRAO = RAIZ_PROJETO / "local" / "sabor.db"

servidor = MCPServer(
    "sabor-da-maria",
    instructions=(
        "Ferramentas da consultora da Dona Maria. Todo valor em reais e toda decisão sobre "
        "viabilidade de receita precisam vir daqui. Nunca calcule, estime ou aprove um prato por conta própria."
    ),
)


def caminho_da_planilha() -> Path:
    """A planilha fica em dados/, ao lado de servidor/. SABOR_PLANILHA aponta para outro lugar."""
    return Path(os.environ.get("SABOR_PLANILHA") or PLANILHA_PADRAO)


def caminho_do_banco() -> Path:
    """O banco SQLite fica em local/, fora do Git. SABOR_BANCO aponta para outro lugar."""
    return Path(os.environ.get("SABOR_BANCO") or BANCO_PADRAO)


class IngredienteReceita(BaseModel):
    """Um ingrediente usado na receita, com quantidade e unidade."""

    ingrediente: str = Field(description='Nome do ingrediente. Exemplo: "peito de frango".')
    quantidade: float = Field(description="Quantidade usada na receita. Exemplo: 500.")
    unidade: str = Field(description='Unidade da quantidade: "g", "kg", "ml", "L" ou "un".')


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
) -> dict[str, Any]:
    """Consulta a despensa da Dona Maria: o que ela tem, quanto pagou e quanto custa uma quantidade.

    Três formas de usar:
    - Sem argumentos: lista todos os itens, com estoque e custo unitário.
    - Só `ingrediente`: mostra esse item.
    - `ingrediente`, `quantidade` e `unidade`: calcula quanto custa essa quantidade.

    Se um item comprado por unidade ainda não tiver peso salvo, a resposta volta com
    `situacao: "sem_custo_nessa_unidade"`. Pergunte o peso a ela, salve com `registrar_peso_unidade`
    e depois chame `consultar_despensa` de novo.

    Leia o campo `situacao` da resposta:
    - "calculado": o valor está em `custo` e a conta em `conta`. Repita esses textos; não refaça a conta.
    - "sem_custo_nessa_unidade": não há valor. Pergunte a ela o que está em `falta_perguntar`. Não estime.
    - "ambiguo": pergunte qual dos `candidatos` ela quer dizer.
    - "nao_encontrado": o item não está na despensa. Não é custo zero.
    - "erro_no_pedido" ou "erro_na_planilha": explique o `motivo`.
    """
    return consultar(
        caminho_da_planilha(),
        ingrediente or None,
        quantidade or None,
        unidade or None,
        banco=caminho_do_banco(),
    )


@servidor.tool()
def registrar_peso_unidade(
    ingrediente: Annotated[
        str,
        Field(description='Nome do ingrediente da despensa. Exemplo: "cobertura de chocolate".'),
    ],
    peso: Annotated[
        float,
        Field(description="Número dito por ela para o peso de UMA unidade. Exemplo: 1 para '1 kg'."),
    ],
    unidade: Annotated[
        str,
        Field(description='Unidade de peso dita por ela: "g" ou "kg". O código faz a conversão.'),
    ],
    frase_original: Annotated[
        str,
        Field(description='Frase exata da Dona Maria. Exemplo: "A embalagem tem 1 kg."'),
    ],
) -> dict[str, Any]:
    """Salva no banco o peso de uma unidade informado pela própria Dona Maria.

    Use apenas depois que ela disser o peso. Nunca estime nem invente um peso.
    Passe o número e a unidade exatamente como ela disse ("1" e "kg", não converta de cabeça).
    """
    return _registrar_peso_de_unidade(
        caminho_da_planilha(),
        caminho_do_banco(),
        ingrediente,
        peso,
        unidade,
        frase_original,
    )


@servidor.tool()
def registrar_resposta(
    categoria: Annotated[
        str,
        Field(description='Tipo da exigência: "equipamento", "tecnica" ou "operacao".'),
    ],
    item: Annotated[
        str,
        Field(description='Nome curto da exigência. Exemplos: "forno", "liquidificador", "espaço na geladeira".'),
    ],
    status: Annotated[
        str,
        Field(
            description='"sim" se ela tem/domina sem problema; "nao" se não tem/não faz; '
            '"com_ressalva" se tem, mas com limitação (ex.: "tenho forno, mas às vezes apaga").'
        ),
    ],
    frase_original: Annotated[
        str,
        Field(description="Frase exata dita pela Dona Maria, para ficar registrada."),
    ],
) -> dict[str, Any]:
    """Salva no banco uma resposta da Dona Maria sobre equipamento, técnica ou operação da cozinha.

    Nunca registre uma resposta que ela não deu. Use "com_ressalva" sempre que houver limitação,
    defeito ou condição ("às vezes apaga", "esquenta se bater muito", "só cabe uma forma").
    """
    return _registrar_resposta_cozinha(
        caminho_do_banco(),
        categoria,
        item,
        status,
        frase_original,
    )


@servidor.tool()
def avaliar_receita(
    nome_prato: Annotated[
        str,
        Field(description='Nome do prato. Exemplo: "Frango assado com batata".'),
    ],
    porcoes_receita: Annotated[
        int,
        Field(description="Quantas porções a receita rende. Exemplo: 4."),
    ],
    ingredientes: Annotated[
        list[IngredienteReceita],
        Field(description="Lista de ingredientes da receita, cada um com ingrediente, quantidade e unidade."),
    ],
    exigencias: Annotated[
        list[str],
        Field(
            description="Lista obrigatória de tudo que a receita exige de equipamento, técnica e operação "
            '(exemplos: "forno", "fogão", "liquidificador", "geladeira", "tempo de geladeira"). Nunca envie vazia.'
        ),
    ],
    porcoes_delivery: Annotated[
        int,
        Field(description="Quantas porções de delivery ela decidiu montar. Deixe 0 para usar o rendimento da receita."),
    ] = 0,
    ressalvas_confirmadas: Annotated[
        tuple[str, ...],
        Field(
            description="Itens com ressalva que ela confirmou explicitamente para ESTE prato. "
            "Só preencha depois que ela confirmar na conversa.",
        ),
    ] = (),
) -> dict[str, Any]:
    """Avalia se a Dona Maria consegue fazer um prato, o que tem na despensa, o que falta comprar e o que falta perguntar.

    Sempre chame esta ferramenta antes de dizer se um prato é viável ou inviável.
    Leia o campo `situacao`:
    - "viavel": pode fazer (atenção aos `avisos`, se houver).
    - "inviavel": não pode fazer. Explique o `motivo` com a frase original dela.
    - "falta_informacao": ainda falta resposta. Faça a pergunta de `falta_perguntar` (uma por vez).
    - "precisa_confirmar_ressalva": há item com ressalva. Mostre a frase original e peça confirmação explícita para este prato.
    - "erro_no_pedido" ou "erro_na_planilha": explique o `motivo`.
    """
    return _avaliar_receita(
        caminho_da_planilha(),
        caminho_do_banco(),
        nome_prato,
        porcoes_receita,
        [item.model_dump() for item in ingredientes],
        exigencias,
        porcoes_delivery or None,
        list(ressalvas_confirmadas),
    )


def main() -> None:
    servidor.run()


if __name__ == "__main__":
    main()
