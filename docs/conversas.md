# Conversas salvas

## O que faz

Guarda no Postgres as perguntas, as respostas e as fontes citadas. Você pode reabrir, continuar e apagar uma conversa.

## Como usar

1. Faça uma pergunta. Quando a resposta termina, a conversa entra na lista e ganha o endereço `/?c=<id>`.
2. Para reabrir, escolha na lista ou abra o endereço. O botão voltar do navegador também funciona.
3. Para continuar, é só perguntar de novo.
4. Para apagar, clique na lixeira e confirme.

A lista fica no painel lateral. No celular, fica na gaveta do botão "Conversas".

Para ver a lista pela API:

```bash
curl http://localhost:3100/api/conversations
```

Sem conversas, a resposta é `{"conversations":[]}`. Os endpoints estão no [contrato](api-contract.md).

## Decisões

- **Só resposta completa é salva.** Com erro, interrompida ou com o navegador desconectado, o turno não é gravado. Se era a primeira pergunta, a conversa nem é criada.
- **As fontes são copiadas para a conversa.** `make import-wiki` apaga e recria os trechos. As conversas antigas não mudam.
- **O histórico fica no servidor.** A IA recebe os 9 turnos anteriores mais recentes. Esse texto vai para o provedor da IA.
- **Apagar vale mais que a resposta em andamento.** Se a conversa é apagada enquanto a IA responde, ela não volta.

## Limitações

- Não há login. Quem acessa o app vê e pode apagar todas as conversas.
- A lista mostra as 100 atualizadas mais recentemente. As outras continuam abrindo pelo endereço.
