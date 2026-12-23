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
- Não há login nem limite de uso.
