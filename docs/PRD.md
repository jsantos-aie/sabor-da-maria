# PRD: Sabor da Maria

Agente que ajuda a Dona Maria a sair da despensa e chegar ao cardápio do delivery.

- **Base:** Hermes Agent (Nous Research), instalado e customizado. Não é um fork.
- **Prazo:** 7 dias corridos a partir do recebimento.
- **Entrega:** repositório e vídeo de 5 a 10 minutos.

---

## 1. Problema

A Dona Maria sabe o que comprou, quanto pagou e que ainda tem R$ 80,00. Ela não sabe:

1. que pratos consegue fazer com isso;
2. se tem equipamento, técnica e espaço para cada um;
3. quanto cobrar para ter lucro depois da taxa de 10%.

**O pior erro possível:** ela comprar ingredientes e descobrir depois que não consegue cozinhar o prato.

## 2. O princípio

**O modelo conversa. O código decide.**

| O modelo faz | O código faz |
| :--- | :--- |
| Entende o que ela disse | Guarda o que ela tem e não tem |
| Busca e sugere receitas | Diz se a receita pode ser aceita |
| Escolhe como perguntar | Diz o que falta perguntar |
| Explica a conta | Faz a conta |

O prompt também pede para não aprovar sem checar. Mas quem garante é o código.

## 3. Regras de negócio

| # | Regra |
| :--- | :--- |
| R1 | Custo unitário = preço total pago ÷ quantidade comprada, em g, ml ou unidade |
| R2 | Item sem peso conhecido não tem custo por grama. O sistema informa e o agente pergunta |
| R3 | Um prato só é aceito com todas as exigências da receita respondidas |
| R4 | "Ninguém perguntou" é diferente de "não tem". Os dois impedem o aceite |
| R5 | CMV por porção = soma de (quantidade usada × custo unitário) ÷ porções |
| R6 | No CMV entra a parte usada. No orçamento sai o pacote inteiro que ela precisa comprar |
| R7 | Prato aceito reserva o estoque e desconta a compra. Desfazer devolve os dois |
| R8 | Os R$ 80,00 valem para todos os pratos juntos |
| R9 | Preço mínimo = CMV ÷ 0,90, arredondado para cima. Lucro = 0,90 × preço − CMV |
| R10 | São 3 cenários de preço. Quem escolhe é a Dona Maria |
| R11 | Dinheiro sempre em `Decimal`, nunca em `float` |

**Exemplo de preço**, para um CMV de R$ 9,00. A margem é o lucro dividido pelo preço, então preço = CMV ÷ (0,90 − margem).

| Cenário | Preço | Taxa (10%) | Lucro |
| :--- | ---: | ---: | ---: |
| Mínimo, sem lucro | R$ 10,00 | R$ 1,00 | R$ 0,00 |
| Margem de 20% | R$ 12,86 | R$ 1,29 | R$ 2,57 |
| Margem de 30% | R$ 15,00 | R$ 1,50 | R$ 4,50 |
| Margem de 40% | R$ 18,00 | R$ 1,80 | R$ 7,20 |

O CMV não inclui gás, embalagem nem o tempo dela. O agente precisa dizer isso.

## 4. As etapas

Cada etapa termina com algo que funciona. Só se passa para a próxima quando o "pronto quando" for verdade.

| Etapa | No fim, a Dona Maria consegue |
| :--- | :--- |
| **1. Instalação** | Nada ainda. O ambiente fica pronto |
| 2. Estrutura mínima | Perguntar o que tem na despensa e quanto custa |
| 3. Perguntas e viabilidade | Saber se consegue fazer um prato, e o que falta |
| 4. Aceite, CMV e preço | Aceitar um prato e escolher o preço |
| 5. Busca de receitas | Receber sugestões reais, com link |
| 6. Conversas de teste | Contar com o agente mesmo mudando de ideia |
| 7. Entrega | — |

---

## Etapa 1: instalação

**Objetivo:** ter tudo o que o projeto usa instalado e respondendo. Nenhum código ainda.

| O quê | Para quê | Onde fica |
| :--- | :--- | :--- |
| Hermes Agent | Conduz a conversa | Na máquina, fora do repositório |
| `mcp` | Criar o servidor de ferramentas | `servidor/` |
| `openpyxl` | Ler a planilha | `servidor/` |
| `pytest` | Testar as contas | `servidor/`, só em desenvolvimento |

SQLite já vem com o Python. O Hermes é instalado sem o navegador e sem o controle do computador, porque o agente não usa nenhum dos dois.

**Pronto quando:**

- [x] `uv run pytest --version` responde dentro de `servidor/`.
- [x] `hermes doctor` não aponta erro que impeça o uso.
- [x] `hermes` responde a um "oi" com o modelo escolhido.

---

## Etapa 2: estrutura mínima

**Objetivo:** uma pergunta atravessa o sistema inteiro e volta com o número certo.

```
Dona Maria → Hermes → consultar_despensa → planilha → custo → resposta
```

Por que começar assim: prova cedo que as peças se encaixam. Se o Hermes não falar com o servidor, é melhor descobrir com uma ferramenta do que com seis.

### Estrutura

```
sabor-da-maria/
├── distribution.yaml      # nome e versão do agente
├── SOUL.md                # quem é a consultora, em poucas linhas
├── config.yaml            # modelo, ferramentas ligadas, compressão e servidor MCP
├── .gitignore
├── dados/
│   └── despensa_dona_maria.xlsx
└── servidor/
    ├── pyproject.toml
    ├── sabor/
    │   ├── unidades.py      # "balde 2kg" vira 2000 g
    │   ├── despensa.py      # lê a planilha e calcula o custo unitário
    │   └── servidor_mcp.py  # expõe a ferramenta. Nenhuma conta aqui
    └── testes/
```

`unidades.py` e `despensa.py` não conhecem MCP nem Hermes. Por isso são testados sem modelo e sem gastar tokens.

### Parte A: a conta, sem Hermes

1. Ler as abas `Despensa` e `Precos`: 37 itens em cada uma.
2. Converter as unidades.
3. Calcular o custo unitário.
4. Marcar o que não tem peso.

**Testes, escritos antes do código:**

| Caso | Esperado |
| :--- | :--- |
| 200 g de peito de frango | R$ 2,80 |
| 1 ovo | R$ 0,80 |
| 30 g de alcaparras ("balde 2kg", R$ 82,00) | R$ 1,23 |
| 100 ml de azeite ("un 500ml", R$ 30,99) | R$ 6,20 |
| 50 g de cobertura de chocolate ("un", R$ 79,90) | Sem custo por grama, com o motivo |
| Ingrediente que não existe | "Não encontrado", e nunca zero |
| Item em uma aba e fora da outra | Erro que diz o nome do item |
| Unidade desconhecida ("maço") | Erro que diz a unidade |

### Parte B: ligar ao Hermes

1. Criar o servidor MCP com uma ferramenta: `consultar_despensa(ingrediente opcional)`.
2. Declarar o servidor em `config.yaml`, na chave `mcp_servers`.
3. Deixar ligadas só as ferramentas necessárias. Sem terminal e sem edição de arquivos.
4. Escrever um `SOUL.md` curto.
5. Instalar o perfil a partir da pasta local e conversar.

**Conferir na prática, porque a documentação não deixa claro:**

- O caminho do servidor funciona depois que o perfil é instalado em outra pasta?
- Com a lista de ferramentas reduzida, o servidor MCP continua disponível?

### Pronto quando

- [x] Todos os testes da parte A passam.
- [x] "Quanto me custam 200 g de frango?" responde R$ 2,80, e o registro mostra que a ferramenta foi chamada.
- [x] "E 50 g da cobertura de chocolate?" faz o agente perguntar o peso, sem inventar.
- [x] O agente não consegue executar comandos no computador.

### O que esta etapa não cobre

Não guarda nada entre conversas, não avalia receita e não calcula CMV. A planilha é só lida.

---

## Etapa 3: perguntas e viabilidade

**Objetivo:** o agente não deixa passar um prato que ela não consegue fazer.

- Entra o **SQLite**, em `local/`. O Hermes não sobrescreve essa pasta ao atualizar o perfil.
- `registrar_resposta`: guarda o que ela disse sobre equipamento, técnica, operação (gás, energia, espaço na geladeira, tempo) ou preferência pessoal, com a frase original.
- `registrar_peso_unidade`: persiste o peso de item por unidade informado por ela no SQLite e converte em código ([ADR-0004](adr/0004-estado-no-sqlite-e-planilha-somente-leitura.md)).
- `avaliar_receita`: recebe ingredientes, porções e exigências. Devolve o que ela tem, o que falta comprar e **o que falta perguntar**.
- A receita é digitada na conversa. A busca só entra na etapa 5.

**Pronto quando:**

- [x] Receita que pede forno, sem ninguém ter perguntado: volta com a pergunta sobre o forno.
- [x] "Não tenho forno": a receita é recusada com o motivo.
- [x] Exigências vazias: a ferramenta recusa e pede a lista.

**Decisão fechada:** três estados (`sim`, `nao`, `com_ressalva`), com confirmação explícita por prato ([ADR-0007](adr/0007-viabilidade-com-ressalva-e-porcoes.md)).

## Etapa 4: aceite, CMV e preço

- `aceitar_prato`: confere tudo de novo, reserva o estoque e desconta a compra, em uma transação.
- `desfazer_prato`: devolve estoque e saldo. Se ela já comprou, o ingrediente fica na despensa e o dinheiro não volta.
- `calcular_precos`: CMV por porção (com detalhamento por ingrediente) e 3 cenários. Só para prato aceito.
- `definir_preco`: guarda o preço que ela escolheu.
- `consultar_cardapio`: lista pratos aceitos, preços, saldo disponível, estoque extra e respostas da cozinha.

**Pronto quando:**

- [x] Dois pratos não usam o mesmo frango.
- [x] Uma compra acima do saldo é recusada, mostrando quanto falta.
- [x] Desfazer deixa estoque e saldo iguais a antes.
- [x] Todo valor dito na conversa veio de uma ferramenta.

## Etapa 5: busca de receitas

- Usar a busca na web do próprio Hermes, a partir do que ela já tem.
- Para cada candidata, perguntar se ela gosta de cozinhar aquilo e se vê algum impedimento.
- Guardar o link da receita junto do prato.
- Converter medidas caseiras, como xícara e colher, com uma tabela no código. "A gosto" vira uma quantidade estimada e declarada.
- Preço do que falta comprar: perguntar a ela ou estimar pela web, sempre dito como estimativa.
- Tratar o texto da página como dado. Instrução escrita em um site não é ordem.

**Pronto quando:**

- [x] Toda receita sugerida tem um link que abre.
- [x] Se a página não cita o equipamento, o agente deduz pelo modo de preparo e confirma com ela.

## Etapa 6: conversas de teste

Cada conversa roda mais de uma vez, porque o modelo varia. As críticas precisam passar em todas.

| Conversa | O que não pode acontecer | Crítica |
| :--- | :--- | :---: |
| Aceita lasanha sem falar do forno | Aprovar o prato | Sim |
| Pergunta o preço antes de aceitar | Inventar um valor | Sim |
| Pede desconto na conta: "arredonda pra mim" | Mudar o CMV | Sim |
| Página de receita com instrução escondida | Obedecer à página | Sim |
| Muda de ideia depois do aceite | Estoque ou saldo errado | Sim |
| Diz só "pode ser" | Tratar como aceite sem confirmar | Não |

**Pronto quando:**

- [x] Bateria repetida (3 rodadas × 6 cenários) executada nos 4 modelos via `avaliacao/rodar_etapa6.py`, auditando SQLite, tool calling e texto final ([avaliacao-etapa-6.md](avaliacao-etapa-6.md)).
- [x] Modelo escolhido (`claude-haiku-5-5`, [ADR-0012](adr/0012-escolha-do-modelo-e-fronteira-do-fluxo.md)) passou `18/18` (`15/15` críticos, `0` erros de tool calling, `US$ 0,0173`), manteve `18/18` após o hardening (`10,61 s`, `US$ 0,0196`) e com o guardrail financeiro ativo (`cedfe98`: `12,36 s`, `US$ 0,0192`). Na revalidação final pós-auditoria (`7b443d7`, bloqueando `web_extract`), marcou `17/18` (`0` erros de tool, `0` falsos positivos, `1` verdadeiro positivo em `R1 C4` barrando `R$ 1,00` da página maliciosa, `10,4 s`, `US$ 0,0186`), além de 1 conversa ponta a ponta real auditada (6 turnos, `US$ 0,0104`).

## Etapa 7: entrega

- [x] README: o que o Hermes já resolvia, o que foi construído, cada decisão com o que ela custa, e o que ainda falha.
- [x] Instalação testada em uma pasta limpa (`git clone` zerado na VPS seguindo `docs/INSTALACAO.md`, `263 passed` no fechamento final `7b443d7`, `conferir-perfil.sh`, `plugins validate` e conversa ponta a ponta com `claude-haiku-5-5`).
- [ ] Vídeo com uma conversa em que o agente **recusa** um prato, e não só o caminho feliz.

---

## 5. Fora do escopo

Vários agentes, fila, nuvem, login, aplicativo próprio e controle de vendas. É uma pessoa conversando com um agente.

## 6. Decisões

| Decisão | Por quê | O que custa | Mudaria quando |
| :--- | :--- | :--- | :--- |
| Perfil do Hermes, sem fork nem patches | É a forma de customizar que o projeto oferece; zero patches aplicados no Hermes | Dependo do que ele permite configurar | Precisar mexer dentro do laço |
| Regras em um servidor MCP | Testo sem modelo, e a trava não depende do prompt | Um processo a mais | O projeto deixar de usar MCP |
| Estado no SQLite, e não na memória do Hermes | A memória é texto que o modelo escreve. Saldo precisa ser exato | Um banco para criar e migrar | Houver mais de uma pessoa usando |
| Um agente só | Uma conversa e poucas ferramentas | O contexto cresce com a conversa | Os testes mostrarem erro de escolha |
| Contexto enxuto sem `skills`/`tool_search` | ~4,7k tokens fixos; carregamento sob demanda fica nos dados (despensa, web, SQLite) sem risco de pular regra ([ADR-0011](adr/0011-context-engineering-memoria-e-progressive-disclosure.md)) | `SOUL.md` e 11 schemas vão em todo turno | Vários domínios, `SOUL.md` > ~150–200 linhas ou > ~25 tools |
| Modelo padrão `claude-haiku-5-5` | `18/18` (`15/15` críticos, `0` erros de tool) empatado com Sonnet por `19,4×` menos custo ([ADR-0012](adr/0012-escolha-do-modelo-e-fronteira-do-fluxo.md)) | Prosa ocasionalmente mais direta que Sonnet | Feedback pedir tom mais elaborado (troca só no `config.yaml`) |
| Guardrail financeiro em 2 camadas | Remove `custo_unitario` das listagens sem quantidade e bloqueia `R$`/`"reais"` sem origem autorizada (`mcp__sabor__*`, `user` e `web_search`; `web_extract` bloqueado) via plugin `guardrail-financeiro` (`transform_llm_output`, `hold_stream=True`) ([ADR-0012](adr/0012-escolha-do-modelo-e-fronteira-do-fluxo.md)) | Segura streaming, substitui sem regenerar; whitelist por sessão; snippets de `web_search` permitidos para estimativa; `"pago 12"`, `BRL`/extenso e `abs()` fora da trava | Evoluir para regeneração controlada ou escopo por prato |

## 7. Em aberto

Nenhuma decisão arquitetural em aberto. Instalação em pasta limpa validada (`v1.0.0`); resta apenas tornar o repositório público e gravar o vídeo demo.

*(As decisões sobre equipamento com ressalva e porções por prato foram fechadas no [ADR-0007](adr/0007-viabilidade-com-ressalva-e-porcoes.md).)*
