# ADR-0015: O servidor viaja dentro do perfil instalado

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD Etapa 2 ("conferir na prática, porque a documentação não deixa claro")

## Contexto

O Hermes instala o perfil copiando arquivos para `~/.hermes/profiles/sabor-da-maria/`. O servidor MCP precisa ser encontrado depois dessa cópia. Testando na prática, quatro coisas apareceram:

1. **O que é copiado.** A documentação diz que só `SOUL.md`, `config.yaml`, `skills/` e poucos outros vão para o perfil. O código faz outra coisa: sem a lista `distribution_owned` no manifesto, copia a pasta inteira.
2. **Links simbólicos.** O instalador recusa qualquer pasta que tenha um link simbólico, mesmo fora do que seria copiado. O `servidor/.venv` tem vários, então instalar direto da pasta de trabalho falha.
3. **`${HERMES_HOME}` não serve.** No comando `mcp test` a variável aponta para a pasta do perfil. Na conversa, aponta para `~/.hermes`: a conversa roda em um processo do Hermes compartilhado entre perfis. O servidor não era encontrado e o agente ficava sem ferramenta nenhuma.
4. **Processo em segundo plano.** O `hermes chat` sobe sozinho um processo de sessões que continua vivo entre conversas. Ele guarda a configuração e o estado do servidor MCP: depois de uma falha, o servidor fica marcado como parado e não é tentado de novo.

## Decisão

- O `distribution.yaml` declara em `distribution_owned` exatamente o que vai para o perfil: o manifesto, `SOUL.md`, `config.yaml`, `dados/` e, de `servidor/`, só o pacote `sabor`, o `pyproject.toml`, o `uv.lock` e o `.python-version`. Testes, documentos, `.git` e ambiente virtual ficam de fora.
- O `config.yaml` aponta para o servidor com `${userHome}/.hermes/profiles/sabor-da-maria/servidor`, tanto no comando quanto na pasta de trabalho.
- O servidor acha a planilha pelo caminho relativo ao próprio código (`../dados/`), com a variável `SABOR_PLANILHA` para apontar para outro lugar.
- A instalação é feita por `instalacao/instalar-perfil.sh`, que monta uma cópia limpa (os arquivos que o Git conhece), instala a partir dela, prepara o ambiente do servidor e para o processo de sessões avulso.
- `instalacao/conferir-perfil.sh` confere o resultado: o servidor responde e nenhuma ferramenta do Hermes está ligada.

As duas perguntas do PRD ficam respondidas: o caminho funciona depois da instalação, desde que não use `${HERMES_HOME}`; e o servidor MCP continua disponível com a lista de ferramentas reduzida.

## O que custa

- O caminho supõe a pasta padrão do Hermes (`~/.hermes`) e o nome de perfil `sabor-da-maria`. Instalar com `--name` diferente quebra o servidor.
- O perfil instalado é uma cópia. Mudou o código, é preciso reinstalar; esquecer disso faz a conversa usar a versão antiga.
- Como a instalação parte de uma pasta temporária, `hermes profile update` não tem de onde puxar. Atualizar é rodar o script de novo.
- Todo arquivo novo que o servidor precisar tem de entrar em `distribution_owned`, senão falta no perfil instalado sem aviso.
- Quando o servidor não sobe, o agente não recebe erro: fica sem ferramenta. No teste, o modelo tentou chamar a ferramenta mesmo assim e o Hermes devolveu falha de API. O sintoma não aponta para a causa.

## Mudaria quando

- O perfil precisar de outro nome ou o Hermes estiver fora de `~/.hermes`: o servidor passa a ser um comando instalado (pacote), sem caminho no `config.yaml`. Ver [ADR-0009](0009-uv-e-projeto-sem-empacotamento.md).
- O Hermes passar a entregar a pasta do perfil em uma variável confiável dentro da conversa.

## Alternativas descartadas

- **`${HERMES_HOME}` no caminho:** funciona no teste de conexão e falha na conversa. Pior tipo de erro.
- **Caminho absoluto para a pasta de desenvolvimento:** só funcionaria nesta máquina.
- **Variável própria no `.env` do perfil:** resolveria o nome do perfil, mas é mais um passo manual que pode ser esquecido.
- **Sem `distribution_owned`:** levaria `.git`, testes e documentos para dentro do perfil.
- **Instalar pela URL do GitHub:** funciona sem cópia limpa, mas só instala o que já foi enviado. Atrapalha o desenvolvimento.
