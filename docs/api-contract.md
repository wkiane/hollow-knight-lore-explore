# Contrato da API

Fonte da verdade entre frontend e backend. Só o líder edita.

Base URL (dev): `http://localhost:3000/api`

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
- `section` é `""` na introdução da página. Subseções vêm como `"In-game Events > Deepnest"`.
- A interface deve mostrar a licença e o link da página junto dos trechos.
