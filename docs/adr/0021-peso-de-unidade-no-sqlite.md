# ADR-0021: Peso de unidade persistido no SQLite e convertido em código

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** Etapa 3 e pendência do [ADR-0017](0017-a-ferramenta-faz-a-conta.md)

## Contexto

Na etapa 2, quando a Dona Maria dizia que a embalagem de cobertura de chocolate tinha `"1 kg"`, dois problemas permaneciam:

1. O peso não era salvo em lugar nenhum: em uma nova conversa, o agente perguntava tudo de novo.
2. O modelo convertia `"1 kg"` em `1000` antes de chamar `consultar_despensa(peso_da_unidade_g=1000)`. Era a única conversão numérica ainda feita fora do código.

Com a entrada do SQLite na etapa 3 ([ADR-0005](0005-estado-no-sqlite.md)), já existe onde persistir fatos ditos por ela.

## Decisão

- Criamos a tabela `pesos_unidade` no SQLite, com `peso_g` gravado como `TEXT` (a partir de `Decimal`, nunca `REAL`/`float`), junto da `frase_original` dita por ela e da data de atualização.
- A ferramenta `registrar_peso_unidade(ingrediente, peso, unidade, frase_original)` recebe o número e a unidade (`g` ou `kg`) como ela disse. A conversão para gramas é feita em Python por `unidades.interpretar_unidade`.
- `consultar_despensa` deixa de expor `peso_da_unidade_g` e passa a ler automaticamente o peso salvo no banco (o mesmo vale para `avaliar_receita`), sempre sinalizando na resposta que o peso veio da conversa e não está na planilha.

## O que custa

- Mais uma ferramenta na superfície do servidor MCP (passa de 1 para 4 nesta etapa).
- Se ela passar a comprar uma embalagem de outro tamanho (ex.: 500 g em vez de 1 kg), precisa avisar para atualizar o registro (upsert).
- A ferramenta interna `consulta.consultar()` ainda mantém o parâmetro opcional `peso_da_unidade_g` para testes de unidade diretos, mas ele não é mais exposto ao modelo.

## Mudaria quando

Um mesmo ingrediente comprado por unidade precisar ter lotes com pesos diferentes em estoque ao mesmo tempo.

## Alternativas descartadas

- **Manter `peso_da_unidade_g` só na conversa:** repete a pergunta em toda sessão e deixa a conversão `"1 kg → 1000"` no modelo.
- **Escrever o peso de volta na planilha:** viola o [ADR-0010](0010-planilha-somente-leitura.md).