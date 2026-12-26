# ADR-0005: Estado no SQLite, e não na memória do Hermes

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §6 e Etapa 3

## Contexto

A partir da etapa 3 o agente guarda o que a Dona Maria respondeu (equipamento, técnica, operação). Na etapa 4 guarda também estoque reservado, saldo dos R$ 80,00, pratos aceitos e preços. Aceitar um prato reserva estoque e desconta a compra de uma vez; desfazer devolve os dois (R7).

O Hermes tem memória própria, mas ela é texto que o modelo escreve.

## Decisão

O estado fica em um banco SQLite, na pasta `local/`, acessado só pelo servidor MCP.

- `local/` fica fora do Git e o Hermes não sobrescreve essa pasta ao atualizar o perfil.
- Aceitar e desfazer um prato rodam em uma transação: ou tudo muda, ou nada muda.
- "Ninguém perguntou" e "não tem" são estados diferentes no banco (R4).
- A frase original dela é guardada junto com a resposta.

A memória do Hermes não guarda nenhum número.

## O que custa

- Um banco para criar e migrar quando o esquema mudar.
- O estado vive em um arquivo local: apagou a pasta, perdeu o histórico.
- SQLite não tem tipo decimal. Os valores em dinheiro precisam de uma forma exata de gravação, a definir na etapa 4 (ver [ADR-0007](0007-dinheiro-em-decimal.md)).

## Mudaria quando

Houver mais de uma pessoa usando.

## Alternativas descartadas

- **Memória do Hermes:** saldo precisa ser exato, e texto escrito pelo modelo não é.
- **Escrever de volta na planilha:** sem transação, e mistura o que ela comprou com o que o agente reservou (ver [ADR-0010](0010-planilha-somente-leitura.md)).
- **Arquivo JSON:** sem transação; uma falha no meio de um aceite deixaria estoque e saldo desencontrados.
