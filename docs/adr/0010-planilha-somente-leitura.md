# ADR-0010: Planilha versionada e somente leitura

- **Status:** Aceita
- **Data:** 2026-12-26
- **Origem:** PRD Etapa 2 ("A planilha é só lida")

## Contexto

A despensa da Dona Maria chega em `despensa_dona_maria.xlsx`, com duas abas de 37 itens: `Despensa` (quantidade em estoque e unidade) e `Precos` (quantidade comprada, unidade e preço total pago). As unidades vêm como ela escreveu: `kg`, `L`, `un`, `balde 2kg`, `un 500ml`.

A partir da etapa 4 o estoque muda: pratos aceitos reservam ingredientes.

## Decisão

- A planilha fica em `dados/`, versionada no Git, e o código nunca escreve nela.
- Ela é a fonte do que foi comprado e de quanto custou. O que muda depois (reservas, saldo, respostas) fica no SQLite ([ADR-0005](0005-estado-no-sqlite.md)).
- A leitura é rígida: item presente em uma aba e ausente na outra é erro que diz o nome do item; unidade desconhecida é erro que diz a unidade. Nada é corrigido em silêncio.
- A conversão de unidades fica em um módulo próprio (`unidades.py`), separado da leitura.

## O que custa

- Se ela comprar algo novo, alguém precisa editar a planilha à mão. O agente não atualiza a despensa de origem.
- O estoque "de verdade" passa a ser a planilha menos as reservas do banco. Quem abrir só a planilha vê um número desatualizado.
- A planilha no Git expõe os dados dela a quem tiver acesso ao repositório. Hoje são dados do exercício.

## Mudaria quando

Ela precisar registrar compras pela conversa. Aí a planilha vira carga inicial e o banco passa a ser a fonte.

## Alternativas descartadas

- **Escrever as reservas na planilha:** sem transação, e ela perderia o registro do que realmente comprou.
- **Converter a planilha para CSV ou JSON no repositório:** uma cópia a mais para divergir do arquivo que ela mantém.
