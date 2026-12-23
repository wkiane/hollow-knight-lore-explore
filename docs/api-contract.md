# Contrato da API

Fonte da verdade entre frontend e backend. Só o líder edita.

Base URL (dev): `http://localhost:3100/api`

## Formato de erro padrão

```json
{ "error": { "code": "STRING_CODE", "message": "texto legível" } }
```

## Endpoints

### GET /health

Verifica se a API está no ar e se as dependências (Postgres e Redis) respondem. Sem autenticação, sem parâmetros.

Request: nenhum corpo.

Respostas:
- `200`: tudo ok
  ```json
  { "status": "ok", "checks": { "database": "ok", "redis": "ok" } }
  ```
- `503`: alguma dependência falhou (o corpo segue o mesmo formato, não o formato de erro padrão)
  ```json
  { "status": "degraded", "checks": { "database": "ok", "redis": "down" } }
  ```

Regras:
- `status`: `"ok"` se todos os checks forem `"ok"`, senão `"degraded"`.
- Cada check é `"ok"` ou `"down"`. Timeout de cada check: 2s.
- Não expõe mensagens de erro internas nem dados de conexão.

### GET /search

Busca trechos da lore. Só entende termos em inglês, o idioma dos textos. Sem autenticação.

Query:
- `q`: obrigatório, 2 a 100 caracteres (sem contar espaços nas pontas)
- `limit`: opcional, 1 a 50, padrão 10

Respostas:
- `200`: do mais ao menos relevante; `results` é `[]` se nada for encontrado
  ```json
  {
    "license": { "name": "CC BY-SA 3.0", "url": "https://creativecommons.org/licenses/by-sa/3.0/" },
    "results": [
      {
        "id": 1,
        "page": "The Pale King",
        "section": "Background",
        "text": "The Pale King is a pale higher being...",
        "url": "https://hollowknight.wiki/w/The_Pale_King",
        "revision_id": 198033
      }
    ]
  }
  ```
- `422` `VALIDATION_ERROR`: `q` ou `limit` inválido

Regras:
- Vêm primeiro os trechos com todos os termos. Se nenhum tiver todos, vêm os que têm pelo menos um.
- `section` é `""` na introdução da página. Subseções vêm como `"In-game Events > Deepnest"`.
- A interface deve mostrar a licença e o link da página junto dos trechos.

### POST /chat

Responde uma pergunta sobre a lore com IA, só com base nos trechos da wiki. A resposta vem em streaming. Sem autenticação. O servidor guarda a conversa e usa os turnos anteriores como contexto.

Request:
```json
{
  "conversation_id": "UUID, obrigatório, gerado pelo cliente; o mesmo durante toda a conversa",
  "turn_id": "UUID, obrigatório, gerado pelo cliente; um por pergunta, repetido ao tentar de novo",
  "question": "string, obrigatório, 1 a 1000 caracteres sem contar espaços nas pontas"
}
```

Respostas:
- `200`: `text/event-stream` (eventos abaixo)
- `409` `CONFLICT`: o `turn_id` já existe em outra conversa
- `422` `VALIDATION_ERROR`: corpo inválido
- `429` `RATE_LIMITED`: limite de perguntas atingido (ver "Limite de perguntas"). Header `Retry-After`: segundos inteiros até liberar, 1 ou mais
- `503` `SERVICE_UNAVAILABLE`: IA não configurada no servidor
- `503` `RATE_LIMIT_UNAVAILABLE`: o Redis do limite não respondeu; a pergunta é bloqueada

Esses erros vêm antes de o stream começar, em JSON, no formato de erro padrão.

Eventos (`event:` com o nome, `data:` com JSON em uma linha):

| Evento | `data` | Quando |
|---|---|---|
| `searching` | `{ "query": "Pale King" }` | a IA fez uma busca; 0 ou mais vezes |
| `delta` | `{ "text": "É o gover" }` | pedaço da resposta, na ordem |
| `sources` | `{ "license": {...}, "sources": [{ "number": 1, ... }] }` | uma vez, depois do último `delta` |
| `done` | `{ "usage": { "input_tokens": 4210, "output_tokens": 312 } }` | fim com sucesso; o turno já está salvo |
| `error` | `{ "error": { "code": "...", "message": "..." } }` | falha no meio; encerra o stream, sem `done` |

`license` é igual à de `/search`. Cada item de `sources` tem `number` mais os campos de um resultado de `/search` (`id`, `page`, `section`, `text`, `url`, `revision_id`).

`usage` são os tokens gastos para responder a pergunta, somando todas as chamadas à IA (buscas, rascunhos e resposta final), como o provedor contou:
- `input_tokens` e `output_tokens` são inteiros, 0 ou mais. O total é a soma dos dois, feita pelo cliente.
- `usage` é `null` se o provedor não informou o consumo de alguma das chamadas: um número parcial enganaria.

Códigos do evento `error`:
- `LLM_LIMIT`: limite de uso da IA atingido
- `LLM_ERROR`: qualquer outra falha

Regras:
- O texto é puro, sem Markdown, com parágrafos separados por linha em branco. Fontes são citadas como `[1]`; várias ficam `[1][3]`. A IA às vezes escreve `[1, 3]`: o cliente trata como `[1][3]`.
- `sources` traz só as fontes citadas no texto, em ordem de `number`. Pode ser `[]`, e os números podem ter saltos.
- Os números valem só dentro da própria resposta.
- Se chegar um `searching` depois de algum `delta`, o cliente descarta o texto recebido até ali: era um rascunho.
- Se o stream acabar sem `done` nem `error`, o cliente trata como falha.
- A resposta vem no idioma da pergunta. Se os trechos não respondem, a IA diz que não encontrou.
- Se o cliente desconectar, o servidor para de chamar a IA.
- Linhas que começam com `:` são comentários de keep-alive (`: ping`); o cliente as ignora.

Limite de perguntas:
- Três janelas fixas em UTC, com valores configuráveis no servidor:
  - por IP, por minuto: padrão 10
  - por IP, por dia: padrão 200
  - de todos os clientes juntos, por dia: padrão 1000
- IPv6 é agrupado por /64. O IP é o da conexão: headers como `X-Forwarded-For` são ignorados.
- É checado antes de consultar o banco e de chamar a IA, e antes do `409` e do `503` de IA não configurada.
- Toda pergunta que passa na checagem conta, mesmo que depois falhe. Pergunta bloqueada não conta em nenhuma janela. O cliente não deve supor se um `422` conta ou não.
- `Retry-After` vai até o fim da janela estourada; se mais de uma estourou, a que termina por último. `message` diz qual limite foi atingido, sem expor o IP.
- Redis fora do ar ou sem resposta em 1s: `503` `RATE_LIMIT_UNAVAILABLE`, sem chamar a IA nem salvar nada.
- `Retry-After` é legível pelo navegador (`Access-Control-Expose-Headers`).
- As outras rotas não têm limite.

O que é salvo:
- O turno (pergunta, resposta, fontes citadas e `usage`) é salvo só quando a resposta termina bem, antes do `done`. Resposta com erro, interrompida ou com o cliente desconectado não é salva.
- A conversa é criada junto com o primeiro turno salvo. O título é a primeira pergunta, com quebras de linha viradas em espaço, cortada em 80 caracteres (com `…` no fim se cortou).
- Se o `turn_id` já está salvo nessa conversa, ele fica fora do contexto e a resposta nova o substitui, sem duplicar; o `usage` também passa a ser o da resposta nova.
- Se a conversa já existia quando a pergunta chegou e foi apagada durante a resposta, o turno não é salvo e a conversa não volta: vem `error` `LLM_ERROR`, sem `done`.
- As fontes são copiadas para o turno: reimportar a wiki não altera conversas antigas.
- A IA recebe no máximo os 9 turnos anteriores mais recentes, com cada resposta cortada em 8000 caracteres.

### GET /conversations

Lista as conversas salvas, da atualizada mais recentemente para a mais antiga, no máximo 100. Sem autenticação, sem parâmetros.

Respostas:
- `200`:
  ```json
  {
    "conversations": [
      { "id": "7b0c5a52-9d0e-4a53-8a3c-0f3f6f1f2a11", "title": "Quem é o Rei Pálido?", "updated_at": "2026-12-21T23:18:27Z" }
    ]
  }
  ```

`updated_at` é a hora do último turno salvo, em ISO 8601 com fuso.

### GET /conversations/{id}

Uma conversa com todos os turnos, do primeiro ao último.

Respostas:
- `200`:
  ```json
  {
    "id": "7b0c5a52-9d0e-4a53-8a3c-0f3f6f1f2a11",
    "title": "Quem é o Rei Pálido?",
    "updated_at": "2026-12-21T23:18:27Z",
    "license": { "name": "CC BY-SA 3.0", "url": "https://creativecommons.org/licenses/by-sa/3.0/" },
    "turns": [
      { "id": "UUID do turno", "question": "Quem é o Rei Pálido?", "answer": "É o governante de Hallownest [1].", "sources": [{ "number": 1 }], "usage": { "input_tokens": 4210, "output_tokens": 312 } }
    ]
  }
  ```
- `404` `NOT_FOUND`: conversa não existe
- `422` `VALIDATION_ERROR`: `id` não é UUID

Os itens de `sources` têm o mesmo formato do evento `sources` de `POST /chat`, e `usage`, o mesmo do evento `done`. `usage` é `null` nos turnos salvos antes de o consumo ser guardado.

### DELETE /conversations/{id}

Apaga a conversa e os turnos dela, sem volta.

Respostas:
- `204`: apagada, sem corpo
- `404` `NOT_FOUND`: conversa não existe
- `422` `VALIDATION_ERROR`: `id` não é UUID
