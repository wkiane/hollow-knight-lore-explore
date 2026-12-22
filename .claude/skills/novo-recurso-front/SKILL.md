---
name: novo-recurso-front
description: Cria um recurso completo no frontend React + TS deste projeto, na ordem type → service → hook → componentes, seguindo as regras de um componente por arquivo, fetch só em services e context só quando necessário. Use ao consumir um endpoint novo ou criar uma tela nova.
---

# Novo recurso no frontend

Exemplo com o recurso `user`. Siga esta ordem.

## 1. Type: espelha o contrato

`src/types/user.ts`, com os campos exatamente como em `docs/api-contract.md`:

```ts
export type User = {
  id: number;
  name: string;
  email: string;
};

export type CreateUserInput = Pick<User, 'name' | 'email'>;
```

## 2. Service: único lugar com chamada HTTP

`src/services/api.ts` (crie uma vez se não existir):

```ts
const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:3000/api';

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) {
    super(message);
  }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, body?.error?.code ?? 'UNKNOWN', body?.error?.message ?? res.statusText);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}
```

`src/services/userService.ts`, uma função por endpoint:

```ts
import { request } from './api';
import type { User, CreateUserInput } from '../types/user';

export const userService = {
  list: () => request<User[]>('/users'),
  create: (input: CreateUserInput) =>
    request<User>('/users', { method: 'POST', body: JSON.stringify(input) }),
};
```

Teste em `src/services/userService.test.ts`, com `vi.stubGlobal('fetch', ...)`. Cubra sucesso e erro (o `ApiError` com `code` certo).

## 3. Estado: decida antes de codar

Pergunte: quem usa esse dado?

- **Só uma página e seus filhos diretos?** Hook local + props.
  `src/hooks/useUsers.ts` com `useState` para data, loading e error.
- **Partes distantes da árvore** (header + página + modal), ou prop atravessando 3 ou mais níveis? Context + reducer:
  - `src/contexts/userReducer.ts`: state, actions em union discriminada, reducer puro
  - `src/contexts/UserContext.tsx`: provider
  - `src/hooks/useUserContext.ts`: hook que lança erro fora do provider
  - `src/contexts/userReducer.test.ts`: um teste por action

```ts
// userReducer.ts
export type UserState = { users: User[]; loading: boolean; error: string | null };
export type UserAction =
  | { type: 'FETCH_START' }
  | { type: 'FETCH_SUCCESS'; users: User[] }
  | { type: 'FETCH_ERROR'; error: string }
  | { type: 'ADD'; user: User };
```

Escreva no relatório ao líder qual opção usou e por quê.

## 4. Componentes: um por arquivo

```
src/components/UserList.tsx
src/components/UserListItem.tsx
src/components/UserForm.tsx
src/pages/UsersPage.tsx
```

- Nunca dois componentes no mesmo arquivo, nem "pequenos helpers".
- `type UserListProps = {...}` no topo do arquivo. Sem `any`.
- Componente de lista não busca dados: recebe por props ou pelo hook do context. Quem busca é a página.
- Toda tela que busca dados mostra loading, erro e vazio.

## 5. Verificar

1. `npm run lint && npm run typecheck && npm test`
2. Abra a tela com a skill `webapp-testing` e tire um screenshot dos estados com dados e vazio.
