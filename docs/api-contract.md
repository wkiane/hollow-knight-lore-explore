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

Responde uma pergunta sobre a lore com IA, só com base nos trechos da wiki. A resposta vem em streaming. Sem autenticação. O servidor não guarda a conversa: o cliente manda o histórico a cada pergunta.

Request:
```json
{
  "conversation_id": "UUID, obrigatório, o mesmo durante toda a conversa",
  "messages": [
    { "role": "user", "content": "Quem é o Rei Pálido?" },
    { "role": "assistant", "content": "É o governante de Hallownest [1]." },
    { "role": "user", "content": "E a filha dele?" }
  ]
}
```

- `messages`: obrigatório, 1 a 20 itens, alternando `user` e `assistant`; o primeiro e o último são `user`
- `content`: obrigatório, sem contar espaços nas pontas: 1 a 1000 caracteres em `user`, 1 a 8000 em `assistant`

Respostas:
- `200`: `text/event-stream` (eventos abaixo)
- `422` `VALIDATION_ERROR`: corpo inválido
- `503` `SERVICE_UNAVAILABLE`: IA não configurada no servidor

Eventos (`event:` com o nome, `data:` com JSON em uma linha):

| Evento | `data` | Quando |
|---|---|---|
| `searching` | `{ "query": "Pale King" }` | a IA fez uma busca; 0 ou mais vezes |
| `delta` | `{ "text": "É o gover" }` | pedaço da resposta, na ordem |
| `sources` | `{ "license": {...}, "sources": [{ "number": 1, ... }] }` | uma vez, depois do último `delta` |
| `done` | `{}` | fim com sucesso |
| `error` | `{ "error": { "code": "...", "message": "..." } }` | falha no meio; encerra o stream, sem `done` |

`license` é igual à de `/search`. Cada item de `sources` tem `number` mais os campos de um resultado de `/search` (`id`, `page`, `section`, `text`, `url`, `revision_id`).

Códigos do evento `error`:
- `LLM_LIMIT`: limite de uso da IA atingido
- `LLM_ERROR`: qualquer outra falha

Regras:
- O texto é puro, sem Markdown, com parágrafos separados por linha em branco. Fontes são citadas como `[1]`; várias ficam `[1][3]`.
- `sources` traz só as fontes citadas no texto, em ordem de `number`. Pode ser `[]`, e os números podem ter saltos.
- Os números valem só dentro da própria resposta.
- Se chegar um `searching` depois de algum `delta`, o cliente descarta o texto recebido até ali: era um rascunho.
- Se o stream acabar sem `done` nem `error`, o cliente trata como falha.
- A resposta vem no idioma da pergunta. Se os trechos não respondem, a IA diz que não encontrou.
- Se o cliente desconectar, o servidor para de chamar a IA.
- Linhas que começam com `:` são comentários de keep-alive (`: ping`); o cliente as ignora.
- Uma resposta pode passar de 8000 caracteres; o cliente a corta em 8000 ao mandá-la no histórico.
