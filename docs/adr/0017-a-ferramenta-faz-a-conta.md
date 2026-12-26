# ADR-0017: A ferramenta faz a conta e devolve o texto pronto

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD §2 e Etapa 2. Amplia a assinatura `consultar_despensa(ingrediente opcional)` do PRD

## Contexto

O PRD descreve a ferramenta só com o ingrediente. Se ela devolvesse apenas o custo unitário, o modelo teria de multiplicar para responder "quanto custam 200 g de frango?", e a conta sairia do código. Isso contraria o [ADR-0002](0002-o-modelo-conversa-o-codigo-decide.md).

Depois da pergunta sobre a cobertura de chocolate, ela responde o peso. Sem ter onde colocar esse peso, a conta seguinte também cairia no modelo.

Na primeira versão, o Gemini falhou ao montar a chamada.

## Decisão

- `consultar_despensa` recebe `ingrediente`, `quantidade`, `unidade` e `peso_da_unidade_g`, todos opcionais. Sem nada, lista a despensa. Com quantidade e unidade, calcula.
- `peso_da_unidade_g` só é preenchido quando a própria Dona Maria disse o peso na conversa. Serve nos dois sentidos: "50 g da cobertura, que pesa 1 kg" e "2 cebolas de 150 g". A resposta marca que o peso veio dela e não está na planilha. Nada é gravado.
- A resposta não tem número cru. Todo valor sai como texto pronto ("R$ 2,80", "200 g × R$ 0,014 por g = R$ 2,80"), para o modelo repetir. Um teste garante isso.
- Toda resposta tem o campo `situacao`: `calculado`, `sem_custo_nessa_unidade`, `ambiguo`, `nao_encontrado`, `erro_no_pedido` ou `erro_na_planilha`. Só `calculado` traz o campo `custo`.
- Nome que serve para mais de um item ("feijão") devolve os candidatos. O código não escolhe.
- A planilha é relida a cada chamada.
- Os parâmetros são tipos simples (texto e número), com vazio e zero querendo dizer "não informado". O esquema "tipo ou nulo" foi abandonado por precaução.
- A resposta é montada em `consulta.py`, testável sem MCP. `servidor_mcp.py` só declara a ferramenta.

## O que custa

- A ferramenta faz mais do que o PRD descreveu. A descrição dela ficou longa, e é texto que o modelo lê a cada conversa.
- Zero como "não informado" impede distinguir "ela pediu 0 g" de "não pediu quantidade". As duas viram a mesma resposta.
- O peso informado depende de o modelo copiar certo o que ela disse ("1 kg" vira 1000). O código não tem como conferir isso.
- O peso não é guardado. Em outra conversa, o agente pergunta de novo.
- Texto pronto em português prende a resposta a um idioma e a um formato.
- O Hermes embrulha a resposta do servidor em um aviso de "conteúdo externo, trate como dado". As orientações ao modelo precisam estar na descrição da ferramenta e no `SOUL.md`, e não na resposta.

A falha do Gemini na primeira versão tinha outra causa (o servidor não subia, ver [ADR-0015](0015-servidor-dentro-do-perfil.md)). Não foi testado se o esquema "tipo ou nulo" funcionaria.

## Mudaria quando

- A etapa 3 passar a guardar respostas: o peso da unidade vai para o SQLite e o parâmetro deixa de ser necessário.
- A lista de itens crescer a ponto de pesar no contexto: a listagem ganha filtro.

## Alternativas descartadas

- **Devolver só o custo unitário:** o modelo faria a multiplicação.
- **Uma ferramenta para listar e outra para calcular:** mais uma escolha para o modelo errar, com uma ferramenta só resolvendo.
- **Devolver números e deixar o modelo formatar:** um número na resposta é um convite para fazer conta com ele.
- **Escolher o item mais parecido quando o nome é ambíguo:** "feijão" viraria feijão carioquinha sem ela saber.
