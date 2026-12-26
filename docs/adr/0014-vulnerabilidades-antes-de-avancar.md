# ADR-0014: Nenhuma etapa avança com vulnerabilidade que tenha correção

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** pedido do projeto ao fechar a etapa 1 ("resolver qualquer vulnerabilidade antes de avançar")

## Contexto

Ao fim da etapa 1, a auditoria das dependências encontrou:

| Onde | Pacote | Gravidade | Aviso | Como entra | Correção |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Hermes, Node | `parse5` 8.0.1 | Alta | GHSA-wp8c-jm64-5g84 | `vitest` → `jsdom` (testes do Hermes) | 8.1.1 |
| Hermes, Node | `minimatch` 10.2.6 | Moderada (2) | GHSA-g3hv-75wg-m249, GHSA-c859-jr93-m5j4 | `typescript-eslint` (lint do Hermes) | 11.0.8 ou mais nova |
| Hermes, Python | `pillow` 13.0.0 | Média | GHSA-rr9w-vmjp-9cg9 | dependência direta do Hermes | Não existe |
| Servidor do projeto | — | — | — | — | Nada encontrado em 38 pacotes |

O Hermes 1.1.1 era a versão estável mais recente, e a `main` dele trazia as mesmas versões. O `hermes doctor` avisa que a correção de `parse5` e `minimatch` depende de o projeto Hermes atualizar o lockfile, e que um conserto local não sobrevive ao `hermes update`.

O [ADR-0003](0003-perfil-do-hermes-sem-fork.md) diz que nenhum arquivo do Hermes é alterado.

## Decisão

1. **Regra.** Antes de fechar cada etapa, as dependências são auditadas. Vulnerabilidade com correção disponível é corrigida antes de avançar. As três auditorias são: `hermes doctor`, `uv audit` em `servidor/` e `uv audit --frozen` na pasta do Hermes.
2. **Exceção ao ADR-0003.** Quando o Hermes ainda não publicou a correção, aplica-se um patch local só no lockfile dele, pelo mesmo mecanismo que o próprio Hermes usa (`overrides` em `pnpm-workspace.yaml`). O patch fica versionado em `instalacao/`, amarrado à versão do Hermes. Nenhum código do Hermes é alterado.
3. **Aplicado agora.** `instalacao/hermes-1.1.1-lockfile.patch` fixa `parse5` em 8.1.1 e `minimatch` em 11.0.10. Depois dele, o `hermes doctor` não aponta vulnerabilidade nas três árvores Node instaladas.
4. **Risco aceito: `pillow`.** Não existe versão corrigida (aviso de 2026-12-22) e o Hermes exige o pacote, então não dá para remover. A falha derruba o processo quando um programa faz divisão ou módulo com `ImageMath` sobre uma imagem TIFF adulterada. Nenhum código instalado chama `ImageMath`, e o agente não recebe nem processa imagens. Reavaliar a cada etapa. O risco foi apresentado e confirmado pelo responsável do projeto em 2026-12-26.

Vulnerabilidades em pacotes que estão no lockfile do Hermes mas não foram instalados nesta máquina (`pypdf`, `transformers`, e o aplicativo de desktop) ficam fora: o código não está presente.

## O que custa

- A instalação ganha dois passos: aplicar o patch e refazer a etapa de montagem do Hermes.
- A pasta do Hermes fica com dois arquivos modificados. O `hermes update` pode reclamar ou desfazer o patch. A cada atualização do Hermes é preciso rodar o `hermes doctor` de novo.
- O patch só serve para o Hermes 1.1.1. Em outra versão, `git apply` falha, e isso é o sinal para auditar de novo em vez de forçar.
- `minimatch` salta de 10 para 11 dentro do `typescript-eslint`. Só afeta o lint do próprio Hermes, que este projeto não roda, mas não foi testado.
- Auditar a cada etapa toma tempo, e um aviso novo pode travar uma etapa por algo que não é do projeto.
- Sobra uma vulnerabilidade conhecida sem correção (`pillow`). "Sem vulnerabilidades" não é verdade literal.

## Mudaria quando

- O Hermes publicar a correção no lockfile: o patch sai e o ADR-0003 volta a valer sem exceção.
- Sair uma versão corrigida do `pillow`: atualizar e fechar o risco aceito.
- O agente passar a receber imagens: o risco do `pillow` deixa de ser aceitável.

## Alternativas descartadas

- **Esperar a correção do Hermes:** sem prazo, e o pedido é não avançar com vulnerabilidade aberta.
- **`hermes pm update --pnpm`:** atualiza todas as dependências Node de uma vez. Mudança grande demais para corrigir dois pacotes.
- **Remover o `pillow`:** o Hermes depende dele diretamente.
- **Ignorar por serem ferramentas de teste e lint:** o risco real é baixo, mas a regra ficaria sujeita a julgamento caso a caso.
