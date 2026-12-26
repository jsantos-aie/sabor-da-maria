# ADR-0004: Regras de negócio em um servidor MCP, com domínio isolado

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §6 e Etapa 2

## Contexto

Pelo [ADR-0002](0002-o-modelo-conversa-o-codigo-decide.md), o código decide. Falta dizer onde esse código mora. Ele precisa ser chamado pelo Hermes sem alterar o Hermes ([ADR-0003](0003-perfil-do-hermes-sem-fork.md)) e precisa ser testado sem modelo e sem gastar tokens.

## Decisão

As regras ficam em um servidor MCP próprio, em `servidor/`, declarado no `config.yaml` do perfil na chave `mcp_servers`.

Dentro do servidor há duas camadas:

- **Domínio** (`unidades.py`, `despensa.py` e os que vierem): as contas e as regras. Não conhece MCP nem Hermes.
- **Borda** (`servidor_mcp.py`): só expõe as ferramentas. Nenhuma conta aqui.

A dependência aponta em um sentido só: a borda importa o domínio, nunca o contrário.

## O que custa

- Um processo a mais rodando ao lado do Hermes.
- Cada ferramenta tem duas partes para manter: a função de domínio e a declaração MCP.
- A descrição de cada ferramenta vira parte do prompt. Mal escrita, o modelo escolhe errado.

## Mudaria quando

O projeto deixar de usar MCP. O domínio continuaria valendo; trocaria só a borda.

## Alternativas descartadas

- **Regras no prompt ou em uma skill de texto:** a trava passaria a depender de o modelo obedecer.
- **Ferramenta nativa dentro do Hermes:** exigiria mexer no Hermes, contra o ADR-0003.
- **Contas dentro de `servidor_mcp.py`:** os testes passariam a precisar do MCP para rodar.
