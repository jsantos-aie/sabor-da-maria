# ADR-0001: Registrar decisões em ADRs

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** pedido do projeto, na configuração inicial

## Contexto

O README da entrega (PRD, Etapa 7) precisa mostrar "cada decisão com o que ela custa". O PRD já traz uma tabela de decisões (§6), mas ela é um resumo: não guarda as alternativas nem o histórico de quando algo muda. O prazo é de 7 dias e as decisões serão tomadas ao longo das etapas.

## Decisão

Toda decisão de arquitetura vira um arquivo em `docs/adr/`, numerado, em português, com as mesmas colunas do PRD §6: contexto (por quê), decisão, o que custa e quando mudaria. Perguntas sem resposta ficam na lista "Em aberto" do índice, e não em ADR.

Um ADR aceito não é reescrito. Mudou a decisão, cria-se outro que substitui o anterior.

## O que custa

- Um arquivo a mais por decisão, e a disciplina de escrever antes de implementar.
- A tabela do PRD §6 e os ADRs podem divergir. Em caso de conflito, vale o ADR mais recente.

## Mudaria quando

O número de ADRs passar a atrapalhar a leitura. Aí as decisões pequenas voltam para uma tabela única.

## Alternativas descartadas

- **Só a tabela do PRD:** não registra alternativas nem a troca de uma decisão por outra.
- **Decisões nas mensagens de commit:** ficam espalhadas e difíceis de achar na hora de escrever o README.
