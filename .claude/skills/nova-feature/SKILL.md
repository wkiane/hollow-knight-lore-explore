---
name: nova-feature
description: Roteiro do líder para levar uma feature do pedido ao merge, com o modelo da entrada no contrato da API e os prompts de delegação para backend, frontend, revisor e docs. Use no início de toda feature nova.
---

# Nova feature

## 1. Contrato

Adicione em `docs/api-contract.md`, um bloco por endpoint:

````markdown
### POST /users

Cria um usuário.

Request:
```json
{ "name": "string, obrigatório, 1-100", "email": "string, obrigatório, email válido" }
```

Respostas:
- `201`: `{ "id": 1, "name": "Ana", "email": "ana@example.com" }`
- `409` `EMAIL_TAKEN`: email já cadastrado
- `422` `VALIDATION_ERROR`: campo inválido
````

Todo endpoint precisa de: método e rota, request com regras de validação, todas as respostas com status e `code` de erro.

Commit: `docs: contrato <feature>`

## 2. Delegação

Front e back independentes: lance os dois na mesma mensagem, ambos com `isolation: "worktree"`.

**Backend:**
```
Objetivo: <uma frase>
Contrato: <cole o bloco do contrato>
Skills: python-tdd (obrigatória). nova-migration se criar/alterar tabela.
Pronto quando: `make lint` e `make test` passam, com testes de service e de rota cobrindo todas as respostas do contrato. Commits na ordem do TDD.
```

**Frontend:**
```
Objetivo: <uma frase, do ponto de vista do usuário>
Contrato: <cole o bloco do contrato>
Tela: <onde fica, o que mostra, o que o usuário faz>
Skills: novo-recurso-front. frontend-design se a tela for nova.
Pronto quando: lint, typecheck e testes passam. Screenshot via webapp-testing dos estados com dados, vazio e erro.
```

## 3. Revisão

Para cada branch:
```
Branch: <branch>
Área: backend | frontend | docs
Objetivo: <mesma frase da delegação>
```
Backend que mexe em auth, dados pessoais ou permissões: chame o revisor com `model: "opus"`.

## 4. Merge e docs

1. Merge só com `APROVADO` (comandos no seu arquivo de agente).
2. Chame `docs` com: o que mudou para o usuário, endpoints novos e comandos novos.
3. Revise o branch de docs e faça o merge.

## 5. Relatório ao usuário

```
Pronto: <o que funciona agora>
Testar: <comando ou URL>
Próximo: <uma ação>
```
