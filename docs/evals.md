# Evals do chat

## O que faz

Faz perguntas fixas ao chat e avalia as respostas. Com vários modelos, compara um com o outro. O projeto usa só o `deepseek-v4.1-flash` no chat, escolhido pelos evals.

Cada resposta passa por checagens automáticas (sem IA) e por um juiz (outro modelo, que dá nota).

Os evals usam o mesmo código do chat. Eles só leem o banco: as conversas salvas não mudam.

## Resultado atual

Rodada de 22/12/2026, `deepseek-v4.1-flash`, 16 perguntas, uma execução cada, juiz `qwen4-max`:

| Medida | Resultado |
|---|---|
| respondeu sem erro | 16 de 16 |
| passou nas checagens automáticas | 16 de 16 |
| fidelidade (média do juiz, 1 a 5) | 5,0 |
| idioma (média do juiz, 1 a 5) | 5,0 |
| resolveu | sim em 16 |

Leia com cuidado. É uma execução só, e o juiz é otimista com o português. Depois dela, o glossário teve um ajuste de nomes; 4 perguntas foram repetidas 3 vezes, sem juiz, e passaram nas checagens (12 de 12).

## Antes de rodar

- O Postgres precisa estar no ar (`make services`, na raiz).
- A wiki precisa estar importada (passo 4 do [README](../README.md#como-rodar)).
- `OPENCODE_API_KEY` precisa estar no `backend/.env`.

`make eval` gasta a cota da sua chave. Veja [Custo](#custo).

## Como rodar

Todos os comandos são em `backend/`.

Veja os modelos que servem para o chat, com o preço de tabela. Não gasta tokens:

```bash
make eval-models
```

Avalie o modelo do projeto, por exemplo depois de mudar o prompt ou o glossário:

```bash
make eval MODELS="deepseek-v4.1-flash"
```

Compare modelos (nomes separados por espaço, entre aspas):

```bash
make eval MODELS="deepseek-v4.1-flash mimo-v2.6-flash"
```

| Opção | O que faz | Se não informar |
|---|---|---|
| `MODELS="a b"` | modelos avaliados | o `LLM_MODEL` do `.env` |
| `ONLY=id1,id2` | só essas perguntas (os `id` de `backend/evals/questions.toml`) | todas (16 hoje) |
| `JUDGE=modelo` | troca o juiz | `qwen4-max` |
| `JUDGE=none` | sem juiz, só checagens automáticas | com juiz |
| `REPEAT=3` | faz cada pergunta 3 vezes | 1 vez |

Um teste barato, com duas perguntas e sem juiz:

```bash
make eval MODELS="deepseek-v4.1-flash" ONLY=rei-palido,pais-hornet JUDGE=none
```

Durante a rodada:

- Sai uma linha por resposta. São 3 respostas em paralelo.
- Um modelo fora da lista do provedor, ou sem suporte a tools, fica de fora.
- Um modelo cujas primeiras 3 ou mais respostas falham todas é abandonado.
- Em um 429 passageiro, o eval espera e tenta até 3 vezes. Se não passar, ou no limite do plano, a rodada para.
- Ctrl+C interrompe. O relatório é gravado com o que já rodou.

## Como ler o relatório

A tabela sai no terminal. O relatório completo fica em uma pasta nova a cada rodada, fora do git:

```
backend/evals/results/<data_hora>/relatorio.html
backend/evals/results/<data_hora>/results.json
```

Abra o `relatorio.html` no navegador. Ele tem a tabela e, por pergunta, as respostas lado a lado, com notas, checagens que falharam, problemas apontados e trechos citados.

Nas frações, o total é perguntas vezes `REPEAT`.

| Coluna | O que é |
|---|---|
| modelo | o modelo avaliado |
| respondeu | respostas que terminaram sem erro |
| passou nas checagens | respostas com todas as checagens automáticas certas |
| julgadas | respostas que receberam nota do juiz |
| fidelidade | 1 a 5: o que a resposta afirma está nos trechos citados? Média das julgadas |
| idioma | 1 a 5: está bem escrita no idioma da pergunta? Média das julgadas |
| resolveu (sim/parte/não) | se a resposta fez o esperado. Contagem das julgadas |
| tempo mediano | tempo da resposta completa |
| pior tempo | a resposta mais demorada |
| 1º texto | mediana do tempo até o texto começar a aparecer |
| tokens (entrada/saída) | consumo do modelo, sem o juiz |
| cota (US$) | quanto o provedor disse descontar do plano pelo modelo, sem o juiz. `-` se não informou |

A cota do juiz aparece separada, no topo do relatório e no fim do terminal.

**Sem nota** quer dizer que a resposta existe, mas o juiz não conseguiu avaliá-la. O motivo aparece junto. Exemplos: o juiz falhou, respondeu fora do formato ou deu uma nota que não combina com os problemas que listou. Ele tem duas tentativas. Essa resposta não entra nas médias. Compare `julgadas` antes de comparar as notas.

"Apontamento descartado" é um problema que o juiz citou com um trecho que não existe na resposta.

### Checagem "sem nome repetido"

É só uma rede de segurança: não mede o modelo. O chat já apaga parênteses como "Hornet (Hornet)" antes de entregar o texto, e os evals usam esse mesmo código. Passar nela não quer dizer que o modelo acertou.

## Como acrescentar uma pergunta

Copie um bloco `[[questions]]` em `backend/evals/questions.toml`. O topo do arquivo explica cada campo. Exemplo:

```toml
[[questions]]
id = "criacao-mosskin"
question = "De onde surgiram os Mosskin?"
expected = "Do sonho de Unn, um ser superior responsável pela vida em Greenpath. Eles surgiram junto com a vegetação de Greenpath e dos Jardins da Rainha."
pages = ["Mosskin Tribe", "Unn"]
contains = ["unn", "sonh|dream"]
```

O `id` não pode repetir. Para conferir o arquivo sem gastar cota (em `backend/`):

```bash
uv run python -c "from evals.questions import *; print(len(load_questions(QUESTIONS_FILE)), 'perguntas')"
```

## Como trocar o modelo do chat

1. Edite o `backend/.env`:

   ```
   LLM_MODEL=nome-do-modelo
   ```

2. Pare a API e suba de novo (`make dev` na raiz, ou `make run` em `backend/`).

## Custo

Estimativa: cerca de US$ 0,30 da cota por modelo, nas 16 perguntas com o juiz padrão (`qwen4-max`). Quase tudo é do juiz. A estimativa foi feita em dezembro de 2026, com poucas perguntas. Trate como ordem de grandeza.

`REPEAT=3` faz três vezes mais chamadas. `JUDGE=none` tira o custo do juiz.

## Limites

- O juiz erra. Com o português, ele é otimista. Leia as respostas antes de decidir.
- Com uma execução por pergunta, diferença pequena é ruído. Para desempatar, use `REPEAT=3`.
- Timeout do provedor conta como falha do modelo.
- Olhe o relatório antes de compartilhar. Uma mensagem de erro do provedor pode trazer o link da sua organização. Vale também para o `results.json` e a saída do terminal.

## Decisões

- **Juiz padrão `qwen4-max`:** nos testes com erros plantados, achou todos, seguiu o formato e foi o mais rápido dos modelos fortes.
- **O juiz não sabe qual modelo respondeu.** Se ele também for avaliado, o relatório avisa que pode se favorecer.
- **Banco somente leitura:** os evals usam o banco de dev, e o Postgres recusa qualquer escrita nessa conexão.
