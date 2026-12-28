"""Servidor MCP do Sabor da Maria. Só expõe as ferramentas: nenhuma conta aqui.

Rodar: uv run python -m sabor.servidor_mcp   (a partir da pasta servidor/)
"""

import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from pydantic import BaseModel, Field

from sabor.cardapio import (
    aceitar_prato as _aceitar_prato,
    calcular_precos as _calcular_precos,
    consultar_cardapio as _consultar_cardapio,
    definir_preco as _definir_preco,
    desfazer_prato as _desfazer_prato,
)
from sabor.consulta import consultar
from sabor.despensa import ErroPlanilha, carregar
from sabor.estado import Estado, orcamento_inicial
from sabor.medidas import eh_a_gosto
from sabor.unidades import ErroUnidade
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
        "Ferramentas da consultora da Dona Maria. Todo valor em reais, decisão de viabilidade, "
        "aceite, reserva e preço precisam vir daqui. Nunca calcule, estime ou aprove por conta própria."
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
    quantidade: float = Field(
        description='Quantidade usada na receita. Exemplo: 500. Para "a gosto", use 1.'
    )
    unidade: str = Field(
        description=(
            'Unidade: padrão ("g", "kg", "ml", "L", "un") ou medida caseira '
            '("xícara", "copo", "colher de sopa", "colher de sobremesa", "colher de chá", '
            '"colher de café", "pitada", "fio", "dente", "maço", "ramo", "folha", "punhado", "a gosto").'
        )
    )


class CompraIngrediente(BaseModel):
    """Pacote inteiro a comprar para cobrir um ingrediente que falta."""

    ingrediente: str = Field(description='Nome do ingrediente faltante. Exemplo: "creme de leite".')
    quantidade_pacote: float = Field(description="Tamanho do pacote inteiro que ela vai comprar. Exemplo: 500.")
    unidade: str = Field(description='Unidade do pacote: "g", "kg", "ml", "L" ou "un".')
    preco_pacote: float = Field(description="Preço total pago pelo pacote inteiro, em reais. Exemplo: 10.0.")
    estimativa: bool = Field(
        default=False,
        description=(
            "True se o preço do pacote foi estimado pela web (ainda não confirmado no mercado pela Dona Maria). "
            "False se ela informou o preço."
        ),
    )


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
        Field(
            description=(
                'Unidade: padrão ("g", "kg", "ml", "L", "un") ou medida caseira '
                '("xícara", "colher de sopa", "colher de chá", "dente", "pitada", "a gosto"). '
                "Vazio se não há quantidade."
            )
        ),
    ] = "",
) -> dict[str, Any]:
    """Consulta a despensa da Dona Maria: estoque, reservas, saldo disponível e custo de uma quantidade.

    Três formas de usar:
    - Sem argumentos: lista todos os itens, reservas, estoque extra e saldo disponível.
    - Só `ingrediente`: mostra esse item.
    - `ingrediente`, `quantidade` e `unidade`: calcula quanto custa essa quantidade.
    """
    qtd_arg = 1 if (not quantidade and eh_a_gosto(unidade)) else (quantidade or None)
    return consultar(
        caminho_da_planilha(),
        ingrediente or None,
        qtd_arg,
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
    """Salva no banco o peso de uma unidade informado pela própria Dona Maria."""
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
        Field(description='Tipo da exigência: "equipamento", "tecnica", "operacao" ou "preferencia".'),
    ],
    item: Annotated[
        str,
        Field(description='Nome curto e padronizado. Exemplos: "forno", "fogão", "panela", "gás", "fritura".'),
    ],
    status: Annotated[
        str,
        Field(description='"sim", "nao" ou "com_ressalva" (se tem, mas com limitação).'),
    ],
    frase_original: Annotated[
        str,
        Field(description="Frase exata dita pela Dona Maria, para ficar registrada."),
    ],
) -> dict[str, Any]:
    """Salva no banco uma resposta da Dona Maria sobre equipamento, técnica ou operação da cozinha."""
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
            description=(
                "Lista obrigatória de tudo que a receita exige de equipamento, técnica e operação. "
                "Use nomes curtos e consistentes (fogão, forno, panela, panela de pressão, frigideira, "
                "assadeira, liquidificador, gás, energia, geladeira, tempo). Reutilize o rótulo exato "
                "quando já existir em cozinha_ja_registrada. Nunca envie vazia."
            )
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
            "Só preencha depois que ela confirmar na conversa."
        ),
    ] = (),
    url_receita: Annotated[
        str,
        Field(
            description="Link http/https da receita encontrada na web. "
            "Deixe vazio se a receita foi digitada sem link."
        ),
    ] = "",
) -> dict[str, Any]:
    """Avalia se a Dona Maria consegue fazer um prato, considerando reservas e estoque extra."""
    return _avaliar_receita(
        caminho_da_planilha(),
        caminho_do_banco(),
        nome_prato,
        porcoes_receita,
        [item.model_dump() for item in ingredientes],
        exigencias,
        porcoes_delivery or None,
        list(ressalvas_confirmadas),
        url_receita=url_receita or None,
    )


@servidor.tool()
def aceitar_prato(
    nome_prato: Annotated[
        str,
        Field(description='Nome do prato a aceitar. Exemplo: "Frango ensopado".'),
    ],
    porcoes_receita: Annotated[
        int,
        Field(description="Quantas porções a receita rende. Exemplo: 4."),
    ],
    ingredientes: Annotated[
        list[IngredienteReceita],
        Field(description="Lista completa de ingredientes da receita."),
    ],
    exigencias: Annotated[
        list[str],
        Field(
            description=(
                "Lista obrigatória de exigências de equipamento, técnica e operação. "
                "Use os mesmos rótulos curtos já registrados em cozinha_ja_registrada."
            )
        ),
    ],
    porcoes_delivery: Annotated[
        int,
        Field(description="Porções de delivery definidas por ela. Deixe 0 para usar o rendimento da receita."),
    ] = 0,
    ressalvas_confirmadas: Annotated[
        tuple[str, ...],
        Field(description="Itens com ressalva confirmados explicitamente por ela para ESTE prato."),
    ] = (),
    compras: Annotated[
        tuple[CompraIngrediente, ...],
        Field(
            description="Pacotes inteiros e preços para cobrir ingredientes faltantes. "
            "Deixe vazio se não falta comprar nada."
        ),
    ] = (),
    url_receita: Annotated[
        str,
        Field(
            description="Link http/https da receita encontrada na web. "
            "Deixe vazio se a receita foi digitada sem link."
        ),
    ] = "",
) -> dict[str, Any]:
    """Aceita um prato no cardápio: reconfere tudo, reserva o estoque e desconta compras em transação."""
    return _aceitar_prato(
        caminho_da_planilha(),
        caminho_do_banco(),
        nome_prato,
        porcoes_receita,
        [item.model_dump() for item in ingredientes],
        exigencias,
        porcoes_delivery or None,
        list(ressalvas_confirmadas),
        [item.model_dump() for item in compras],
        url_receita=url_receita or None,
    )


@servidor.tool()
def desfazer_prato(
    nome_prato: Annotated[
        str,
        Field(description="Nome exato do prato aceito a desfazer."),
    ],
    ja_comprou: Annotated[
        bool,
        Field(
            description="True se ela JÁ comprou TODOS os ingredientes faltantes (dinheiro não volta e pacotes "
            "entram no estoque extra). False se ainda não comprou."
        ),
    ] = False,
    compras_ja_feitas: Annotated[
        tuple[str, ...],
        Field(
            description="Use apenas se ela comprou PARTE dos itens faltantes: liste os ingredientes já "
            "comprados; os demais serão estornados. Se informou tudo ou nada, deixe vazio."
        ),
    ] = (),
) -> dict[str, Any]:
    """Desfaz um prato aceito, devolvendo estoque reservado (e saldo dos itens ainda não comprados)."""
    return _desfazer_prato(
        caminho_do_banco(),
        nome_prato,
        ja_comprou,
        list(compras_ja_feitas) if compras_ja_feitas else None,
    )


@servidor.tool()
def calcular_precos(
    nome_prato: Annotated[
        str,
        Field(description="Nome do prato aceito para calcular o custo por porção e os cenários de preço."),
    ],
) -> dict[str, Any]:
    """Calcula custo por porção, preço mínimo (sem lucro) e os cenários de margem com taxa do delivery. Só prato aceito."""
    return _calcular_precos(caminho_do_banco(), nome_prato)


@servidor.tool()
def definir_preco(
    nome_prato: Annotated[
        str,
        Field(description="Nome do prato aceito."),
    ],
    preco: Annotated[
        float,
        Field(description="Preço de venda por porção escolhido pela Dona Maria, em reais."),
    ],
    confirmar_prejuizo: Annotated[
        bool,
        Field(
            description="Só passe True se o preço ficar abaixo do mínimo E ela confirmar explicitamente "
            "que aceita ter prejuízo nesse prato."
        ),
    ] = False,
) -> dict[str, Any]:
    """Guarda o preço de venda escolhido pela Dona Maria. Recusa abaixo do mínimo sem confirmação explícita."""
    return _definir_preco(caminho_do_banco(), nome_prato, preco, confirmar_prejuizo)


@servidor.tool()
def consultar_cardapio() -> dict[str, Any]:
    """Mostra o cardápio de lançamento: pratos aceitos, preços, saldo, estoque extra e respostas da cozinha."""
    return _consultar_cardapio(caminho_do_banco())


def verificar_ambiente() -> list[str]:
    """Confere planilha, orçamento e SQLite antes de abrir conversa (sem alterar dados de negócio)."""
    erros: list[str] = []
    planilha = caminho_da_planilha()
    try:
        carregar(planilha)
    except (OSError, ErroPlanilha, ErroUnidade) as erro:
        erros.append(f"Planilha inválida ou ausente ({planilha}): {erro}")

    try:
        orcamento_inicial()
    except ValueError as erro:
        erros.append(f"Orçamento inválido: {erro}")

    banco = caminho_do_banco()
    try:
        Estado(banco)
    except (OSError, sqlite3.Error) as erro:
        erros.append(f"Banco SQLite inacessível ({banco}): {erro}")

    return erros


def _registrar_erro_startup(mensagem: str) -> None:
    """Registra falha de inicialização no stderr e em `local/mcp_startup.log`."""
    carimbo = datetime.now(timezone.utc).isoformat(timespec="seconds")
    linha = f"[{carimbo}] [sabor-mcp] ERRO: {mensagem}\n"
    sys.stderr.write(linha)
    sys.stderr.flush()
    try:
        log = caminho_do_banco().parent / "mcp_startup.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as arq:
            arq.write(linha)
    except OSError:
        pass


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if "--check" in args:
        erros = verificar_ambiente()
        if erros:
            for erro in erros:
                _registrar_erro_startup(erro)
            raise SystemExit(1)
        print("OK: planilha, banco SQLite, orçamento e 9 ferramentas prontos.")
        return

    try:
        servidor.run()
    except Exception as erro:
        _registrar_erro_startup(f"Falha ao executar servidor MCP: {type(erro).__name__}: {erro}")
        raise SystemExit(1) from erro


if __name__ == "__main__":
    main()
