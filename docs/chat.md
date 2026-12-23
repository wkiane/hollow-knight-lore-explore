# Chat com IA

## O que faz

Você pergunta sobre a lore. A IA busca trechos da wiki no Postgres, responde com base neles e cita as fontes.

## Como usar

Abra http://localhost:5180.

- Comece por uma pergunta sugerida ou escreva a sua (até 1000 caracteres). Enter envia; Shift+Enter quebra a linha.
- Antes da resposta, a tela mostra o que a IA está buscando. O texto chega aos poucos.
- Os números no texto são citações. Clique em um para abrir o trecho usado.
- A lista de fontes traz o link da página na wiki, o trecho em inglês e a licença.
- "Parar" interrompe a resposta. "Tentar de novo" aparece na última pergunta, se ela falhou ou foi interrompida.
- "Nova conversa" começa outra. Veja [conversas salvas](conversas.md).

## Busca sem IA

Os textos são em inglês, então busque em inglês:

```bash
curl 'http://localhost:3100/api/search?q=pale+king&limit=3'
```

Primeiro vêm os trechos com todos os termos. Se nenhum tiver todos, vêm os que têm parte deles.

## Endpoints

| Endpoint | O que faz |
|---|---|
| `POST /api/chat` | resposta em streaming (SSE) |
| `GET /api/conversations` | lista as conversas |
| `GET /api/conversations/{id}` | abre uma conversa |
| `DELETE /api/conversations/{id}` | apaga uma conversa |
| `GET /api/search` | busca trechos |
| `GET /api/health` | status da API |

Formatos e erros: [contrato da API](api-contract.md).

## Limite de perguntas

`POST /api/chat` tem limite, contado no Redis, para proteger a cota da sua chave. São três janelas fixas em UTC:

| Janela | Variável | Padrão |
|---|---|---|
| por IP, por minuto | `CHAT_LIMIT_PER_MINUTE` | 10 |
| por IP, por dia | `CHAT_LIMIT_PER_DAY` | 200 |
| de todos juntos, por dia | `CHAT_LIMIT_GLOBAL_PER_DAY` | 1000 |

As variáveis são [opcionais](configuracao.md#variáveis-do-backend). As janelas de um dia viram à meia-noite UTC.

### Regras

- O limite é checado antes do banco e da IA. Pergunta bloqueada não chama a IA e não é salva.
- Pergunta bloqueada não conta em nenhuma janela. Um script Lua no Redis checa e conta de uma vez.
- Pergunta que passou conta, mesmo que falhe depois. Na implementação atual, pedido com campo inválido (422) também conta.
- IPv6 é agrupado por /64, porque um cliente costuma ter o bloco inteiro.
- Estourou: `429 RATE_LIMITED`, com o header `Retry-After` (segundos até liberar).
- Redis fora do ar ou sem resposta em 1 s: `503 RATE_LIMIT_UNAVAILABLE`. É de propósito: sem contar, o chat não aceita perguntas.
- As outras rotas não têm limite. Os [evals](evals.md) não passam por ele.

### Na tela

- O aviso mostra quanto falta, como em "Limite de perguntas atingido. Tente de novo em 42 s."
- O envio fica bloqueado em todas as conversas até liberar. O texto do campo é preservado.
- "Tentar de novo" reenvia a pergunta recusada, depois da espera.
- Recarregar a página esquece a espera, mas o servidor recusa de novo.

### Zerar em dev

Com os bancos no ar, na raiz do projeto:

```bash
docker compose exec redis sh -c "redis-cli --scan --pattern 'hollow_knight_lore_explore:ratelimit:*' | xargs -r redis-cli del"
```

`hollow_knight_lore_explore` é o `REDIS_PREFIX` do `backend/.env.example`. Se você mudou o prefixo, troque no comando. O comando apaga só as chaves do limite.

Depois do comando, recarregue a página: uma aba que já está esperando só libera quando o tempo acaba.

O comando limpa o Redis do `docker-compose.yml`. Com um [`.env` antigo](configuracao.md#env-antigo), que aponta para outro Redis, ele termina sem erro e não zera nada.

Formatos e regras: [contrato da API](api-contract.md#post-chat).

## Nomes em português

Nas respostas em português, o prompt manda a IA seguir um glossário fixo e deixar em inglês o nome fora da lista. É uma instrução, não uma garantia: o modelo pode descumprir. As traduções foram aprovadas pelo dono do projeto, mas **não são a lista oficial do jogo**: parte veio de guias em português, parte é escolha do projeto.

O glossário está no `SYSTEM_PROMPT`, em [backend/app/services/chat.py](../backend/app/services/chat.py). Para mudar um nome:

1. Edite o glossário. Nome que fica em inglês vai na linha "Always in English".
2. Rode os testes. [backend/tests/test_chat.py](../backend/tests/test_chat.py) confere alguns nomes. Se o nome trocado estiver lá, atualize o teste junto.

   ```bash
   make -C backend test
   ```

3. Repita o eval (gasta a cota da sua chave):

   ```bash
   make -C backend eval MODELS="deepseek-v4.1-flash"
   ```

O servidor também apaga o parêntese que só repete o nome, como em "Hornet (Hornet)", antes de enviar o texto. Uma citação dentro dele é mantida.

## Decisões

- **A IA busca antes de afirmar.** São até 4 rodadas de busca, com até 8 trechos por busca. Depois disso, ela precisa responder.
- **Busca textual do Postgres.** Sem embeddings.
- **Só vale citação de trecho buscado naquela pergunta.** Número sem fonte some da tela. Isso não garante que a frase esteja certa: confira o trecho.
- **Só o modelo `deepseek-v4.1-flash`**, escolhido pelos [evals](evals.md).
- **Partes de jogo ficam fora da importação.** Seções como táticas, localização e galeria não viram trechos.

## Limitações

- A IA pode errar detalhes.
- Ela só conhece as páginas importadas.
- Não há login.
- Atrás de um proxy, todos os visitantes chegam com o IP do proxy e dividem o mesmo limite por IP. O servidor ignora `X-Forwarded-For`, e não há opção para usar o IP real.
