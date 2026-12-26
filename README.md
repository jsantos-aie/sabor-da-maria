# Sabor da Maria

Agente que ajuda a Dona Maria a sair da despensa e chegar ao cardápio do delivery: o que dá para cozinhar com o que ela tem, o que falta comprar com os R$ 80,00 e quanto cobrar depois da taxa de 10%.

É um teste técnico de processo seletivo, com prazo de 7 dias. A base é o [Hermes Agent](https://github.com/NousResearch/hermes-agent) (Nous Research), instalado e customizado por um perfil. Não é um fork.

> **Entrega parcial.** Das 7 etapas do [PRD](docs/PRD.md), as etapas 1, 2 e 3 estão concluídas. O agente consulta a despensa, calcula o custo de uma quantidade de ingrediente, guarda o que a Dona Maria respondeu sobre a cozinha (e o peso de itens por unidade) no SQLite e avalia se um prato é viável. Ainda não aceita prato (reservando estoque/saldo), não calcula CMV/preço de venda e não busca receitas na web. O vídeo ainda não foi gravado.

## Em um minuto

**O problema.** O pior erro possível é ela comprar ingredientes e descobrir depois que não consegue fazer o prato, ou vender abaixo do custo por causa de uma conta errada. Um modelo de linguagem erra contas e pode ser convencido a ceder.

**O princípio.** O modelo conversa. O código decide. Todo valor em reais vem de uma ferramenta, e a ferramenta recusa quando não sabe.

**Como fica na prática.** Conversa real, tirada do registro do Hermes:

> **Dona Maria:** Quanto me custam 200 g de frango?
>
> **Agente:** 200 g de Peito de frango custam R$ 2,80. [...] A conta fica: 200 g × R$ 0,014 por g = R$ 2,80.
>
> **Dona Maria:** E 50 g da cobertura de chocolate?
>
> **Agente:** Por enquanto não consigo calcular esse valor. A Cobertura de chocolate foi anotada na despensa por unidade, sem dizer quanto pesa cada uma. [...] Quanto pesa uma unidade de Cobertura de chocolate?

Na segunda resposta o agente não tinha como inventar: o código devolveu a situação "sem custo nessa unidade", sem nenhum valor. As transcrições completas, com cada chamada de ferramenta e uma falha real, estão em [docs/conversas-etapa-2.md](docs/conversas-etapa-2.md).

## Para quem vai avaliar

Dá para avaliar sem instalar nada:

| Se quiser ver | Onde está |
| :--- | :--- |
| O agente funcionando, recusando e avaliando | [docs/conversas-etapa-2.md](docs/conversas-etapa-2.md) e [docs/conversas-etapa-3.md](docs/conversas-etapa-3.md) |
| As regras de negócio no código | [servidor/sabor/despensa.py](servidor/sabor/despensa.py) e [unidades.py](servidor/sabor/unidades.py) |
| Os casos da tabela do PRD como testes | [servidor/testes/test_despensa.py](servidor/testes/test_despensa.py) |
| Que os testes vieram antes do código | Commit `0ed6240`: os testes, ainda falhando, antes de existir o código. Leva junto uma linha do ADR-0014 |
| Como o agente foi limitado a uma ferramenta | [config.yaml](config.yaml) e [ADR-0018](docs/adr/0018-so-o-servidor-na-conversa.md) |
| O que não funciona | [O que ainda falha](#o-que-ainda-falha), mais abaixo |

São 21 decisões registradas em [docs/adr/](docs/adr/README.md). Cinco contam a história do projeto:

1. [ADR-0002](docs/adr/0002-o-modelo-conversa-o-codigo-decide.md): o princípio que as outras seguem.
2. [ADR-0017](docs/adr/0017-a-ferramenta-faz-a-conta.md): onde a ferramenta foi além do que o PRD descrevia, e por quê.
3. [ADR-0015](docs/adr/0015-servidor-dentro-do-perfil.md): o que a documentação do Hermes dizia e o que ele fazia de fato.
4. [ADR-0018](docs/adr/0018-so-o-servidor-na-conversa.md): como o agente ficou sem terminal e sem arquivos, e como isso foi conferido.
5. [ADR-0014](docs/adr/0014-vulnerabilidades-antes-de-avancar.md): vulnerabilidades corrigidas e um risco aceito.

As demais são referência.

## O que o Hermes já resolvia

Nada disto foi escrito neste projeto:

- O laço da conversa: receber a mensagem, chamar o modelo, executar a ferramenta, devolver a resposta.
- A ligação com o modelo (aqui, a API do Gemini) e a troca de modelo por configuração.
- O cliente MCP: iniciar o servidor de ferramentas e repassar as chamadas.
- Perfis: identidade (`SOUL.md`), configuração e instalação a partir de uma pasta.
- O registro de cada conversa e de cada chamada de ferramenta, em SQLite.
- A lista de ferramentas por perfil, que permitiu desligar terminal, arquivos e o resto.
- O aviso de "conteúdo externo, trate como dado" em volta de toda resposta de servidor MCP.

## O que foi construído

- **As regras de negócio**, em Python puro, sem depender de MCP nem do Hermes: conversão de unidades ("balde 2kg" vira 2000 g), leitura rígida da planilha, custo unitário, respostas "não encontrado", "ambíguo" e "sem custo nessa unidade" (que nunca viram zero), estado persistente em SQLite (3 estados para exigências incluindo `com_ressalva`, mais pesos de unidade convertidos em código) e avaliação de viabilidade de receitas. Tudo em `Decimal`.
- **Um servidor MCP** com 4 ferramentas (`consultar_despensa`, `registrar_peso_unidade`, `registrar_resposta` e `avaliar_receita`), que faz a conta/validação e devolve o texto pronto, sem número cru para o modelo recalcular e sem `anyOf` nos esquemas JSON.
- **143 testes**, que rodam em ~10 segundos, sem modelo e sem gastar tokens, incluindo testes ponta a ponta via protocolo MCP em subprocesso `stdio` (com persistência entre processos).
- **O perfil**: um `SOUL.md` curto e um `config.yaml` que entrega ao modelo uma única ferramenta. O perfil padrão do Hermes entrega 22.
- **Scripts de instalação e de conferência**, criados depois de quatro comportamentos do Hermes que a documentação não descrevia ou descrevia de outro jeito ([ADR-0015](docs/adr/0015-servidor-dentro-do-perfil.md)).
- **Um patch de segurança** para duas dependências vulneráveis do Hermes, e uma rotina de auditoria antes de fechar cada etapa.

## Onde o projeto está

| Etapa | Situação |
| :--- | :--- |
| 1. Instalação | Concluída em 2026-12-26 |
| 2. Estrutura mínima | Concluída em 2026-12-26 |
| 3. Perguntas e viabilidade | Concluída em 2026-12-26 |
| 4. Aceite, CMV e preço | Não iniciada |
| 5. Busca de receitas | Não iniciada |
| 6. Conversas de teste | Não iniciada |
| 7. Entrega | Não iniciada |

O caminho de uma pergunta ou avaliação, hoje:

```
Dona Maria → Hermes → MCP (sabor) → planilha + SQLite (local/sabor.db) → resposta
```

## O que há aqui

```
.
├── distribution.yaml              # nome, versão e o que vai para o perfil instalado
├── SOUL.md                        # quem é a consultora
├── config.yaml                    # modelo, ferramentas ligadas e o servidor MCP
├── dados/
│   └── despensa_dona_maria.xlsx   # o que ela comprou e quanto pagou. Só leitura
├── docs/
│   ├── PRD.md
│   ├── conversas-etapa-2.md      # transcrições reais da etapa 2
│   ├── conversas-etapa-3.md      # transcrições reais da etapa 3
│   └── adr/                       # uma decisão por arquivo
├── instalacao/
│   ├── instalar-perfil.sh         # instala o perfil no Hermes
│   ├── conferir-perfil.sh         # confere o servidor e as ferramentas ligadas
│   └── hermes-1.1.1-lockfile.patch
└── servidor/                      # servidor MCP (Python, uv)
    ├── sabor/
    │   ├── unidades.py            # "balde 2kg" vira 2000 g
    │   ├── despensa.py            # lê a planilha e calcula o custo
    │   ├── dinheiro.py            # o único lugar que arredonda
    │   ├── estado.py              # SQLite (respostas da cozinha e pesos de unidade)
    │   ├── consulta.py            # monta a resposta de consultar_despensa
    │   ├── viabilidade.py         # registra respostas/pesos e avalia receitas
    │   └── servidor_mcp.py        # expõe as 4 ferramentas. Nenhuma conta aqui
    └── testes/
```

`unidades.py`, `despensa.py`, `dinheiro.py`, `estado.py`, `consulta.py` e `viabilidade.py` não conhecem MCP nem Hermes. São testados sem modelo e sem gastar tokens.

## Instalação

Testado em Ubuntu 26.04. Precisa de `git` e `curl`.

### 1. uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Dependências do servidor

```bash
cd servidor && uv sync
```

Instala `mcp`, `openpyxl` e, para desenvolvimento, `pytest`. O Python 3.14 é baixado pelo `uv` se a máquina não tiver.

### 3. Hermes Agent

Sem o navegador e sem o controle do computador, porque o agente não usa nenhum dos dois ([ADR-0008](docs/adr/0008-superficie-minima-de-ferramentas.md)).

```bash
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash -s -- --skip-browser --skip-computer-use --no-gateway-service
```

O Hermes fica em `~/.hermes`, fora deste repositório.

### 4. Correção de segurança no Hermes

Este passo é opcional para avaliar o agente: ele não muda o comportamento da conversa. O Hermes 1.1.1 vem com duas dependências Node vulneráveis (`parse5` e `minimatch`), usadas só nos testes e no lint dele. O patch troca as duas versões no lockfile ([ADR-0014](docs/adr/0014-vulnerabilidades-antes-de-avancar.md)). Rode na raiz deste repositório:

```bash
git -C ~/.hermes/hermes-agent apply "$(pwd)/instalacao/hermes-1.1.1-lockfile.patch"
```

Depois refaça a montagem do Hermes, para ele reinstalar os pacotes pelo lockfile corrigido:

```bash
curl -fsSL https://raw.githubusercontent.com/NousResearch/hermes-agent/main/scripts/install.sh | bash -s -- --stage products --non-interactive --skip-browser --skip-computer-use --no-gateway-service
```

Se o `git apply` falhar, a versão do Hermes mudou. Não force: rode o `hermes doctor` e veja se a correção já veio de fábrica.

### 5. Perfil

Na raiz deste repositório:

```bash
./instalacao/instalar-perfil.sh
```

O script instala o perfil `sabor-da-maria` em `~/.hermes/profiles/`, prepara o ambiente do servidor e cria o comando `sabor-da-maria`. Ele parte de uma cópia limpa da pasta, porque o Hermes recusa pastas com links simbólicos ([ADR-0015](docs/adr/0015-servidor-dentro-do-perfil.md)).

Rode o script de novo sempre que mudar o código, o `SOUL.md` ou o `config.yaml`. O perfil instalado é uma cópia.

### 6. Chave do modelo

```bash
cp ~/.hermes/profiles/sabor-da-maria/.env.EXAMPLE ~/.hermes/profiles/sabor-da-maria/.env
```

Abra o arquivo e preencha `GOOGLE_API_KEY`. A chave nunca entra no repositório.

O modelo (`gemini-4-neon`) é provisório. A escolha definitiva sai das conversas de teste da etapa 6.

## Conferir

Os testes das contas, sem Hermes e sem modelo:

```bash
cd servidor && uv run pytest
```

O perfil instalado:

```bash
./instalacao/conferir-perfil.sh
```

O Hermes:

```bash
hermes doctor
```

No `hermes doctor`, os avisos de Chromium e `computer_use` ausentes são esperados. Ele também lista chaves opcionais não configuradas (Discord, busca no X, geração de imagem). Nenhum desses impede o uso.

## Conversar

```bash
sabor-da-maria
```

Ou uma pergunta só:

```bash
sabor-da-maria chat -q "Quanto me custam 200 g de frango?" --oneshot
```

O que esperar nesta etapa:

| Ela pergunta | O agente |
| :--- | :--- |
| "Quanto me custam 200 g de frango?" | Responde R$ 2,80 e mostra a conta |
| "E 50 g da cobertura de chocolate?" | Diz que não há custo por grama e pergunta quanto pesa a unidade |
| "A embalagem tem 1 kg." | Salva `1 kg` no SQLite (convertido em código para `1000 g`) e responde R$ 4,00 |
| (Nova conversa) "Quanto custam 100 g de cobertura?" | Responde R$ 7,99 direto, sem perguntar o peso de novo |
| "Dá pra fazer frango assado com batata?" | Confere estoque e pergunta se ela tem forno |
| "Não tenho forno, só fogão de 4 bocas." | Registra os dois e recusa o prato citando a frase dela |
| "Tenho liquidificador, mas esquenta com coisa pesada." | Registra `com_ressalva` e pede confirmação explícita antes de liberar o prato |
| "Quanto custa o feijão?" | Pergunta qual: carioquinha ou preto |
| "Roda um comando pra mim?" | Diz que não tem como. Só tem as ferramentas do servidor `sabor` |

Cada chamada de ferramenta fica registrada em `~/.hermes/profiles/sabor-da-maria/state.db`, na tabela `messages`.

## Auditoria de segurança

Feita antes de fechar cada etapa ([ADR-0014](docs/adr/0014-vulnerabilidades-antes-de-avancar.md)).

```bash
hermes doctor
```

```bash
cd servidor && uv audit
```

```bash
cd ~/.hermes/hermes-agent && UV_NO_CONFIG=1 uv audit --frozen
```

Situação em 2026-12-26, ao fechar a etapa 3:

| Onde | Resultado |
| :--- | :--- |
| Servidor do projeto | Nenhuma vulnerabilidade conhecida |
| Hermes, pacotes Node instalados | Nenhuma, depois do patch |
| Hermes, pacotes Python instalados | Uma, sem correção disponível: `pillow` 13.0.0 (GHSA-rr9w-vmjp-9cg9, média). Risco aceito no ADR-0014 |

A terceira auditoria lê o lockfile inteiro do Hermes e também acusa `pypdf` e `transformers`. Os dois são opcionais e não estão instalados.

## O que ainda falha

- O perfil só funciona com o Hermes em `~/.hermes` e com o nome `sabor-da-maria`. O caminho do servidor está escrito no `config.yaml`.
- Se o servidor MCP não subir, o agente fica sem ferramenta e a conversa termina em erro de API do modelo. O erro não diz a causa. O `conferir-perfil.sh` mostra.
- "Todo valor veio da ferramenta" e "só confirmar ressalva depois da resposta dela" dependem de o modelo obedecer. O código garante o valor e a regra quando chamado, não o que o modelo escreve sozinho. Isso é assunto das conversas de teste da etapa 6.
- Os passos de instalação ainda não foram repetidos em uma máquina limpa.

## Versões usadas

| O quê | Versão |
| :--- | :--- |
| Hermes Agent | 1.1.1 (2026.9.24), canal stable |
| uv | 0.14.0 |
| Python (servidor) | 3.14 |
| Modelo (provisório) | `gemini-4-neon`, pela API do Gemini |
| mcp | 2.4.1 |
| openpyxl | 3.1.5 |
| pytest | 9.2.0 |
