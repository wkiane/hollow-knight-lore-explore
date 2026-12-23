# Hollow Knight Lore Explore

[![CI](https://github.com/wkiane/hollow-knight-lore-explore/actions/workflows/ci.yml/badge.svg)](https://github.com/wkiane/hollow-knight-lore-explore/actions/workflows/ci.yml)

Chat com IA sobre a lore de Hollow Knight: responde em português com trechos da wiki e cita as fontes.

![Chat respondendo quem são os três Sonhadores e para que eles dormem: a pergunta é digitada, o chat trabalha por alguns segundos, a resposta chega aos poucos e, no fim, aparecem as citações numeradas, os tokens gastos, as fontes e a conversa salva na lista.](docs/imagens/chat.gif)

*Resposta real do modelo `deepseek-v4.1-flash`, sem aceleração. A digitação é automatizada. Fontes: trechos da [Hollow Knight Wiki](https://hollowknight.wiki/w/Dreamers), [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).*

## Como rodar

Instale antes: [Docker](https://docs.docker.com/get-started/get-docker/) com Compose 2.23.1+, [uv](https://docs.astral.sh/uv/getting-started/installation/) (ele baixa o Python 3.13), [Node.js](https://nodejs.org/en/download) 22.18+ (linha 22) ou 24+, `make` e Git. Deixe o Docker aberto.

Para o chat, você também precisa de uma chave do [OpenCode Go](https://opencode.ai/). O uso pode ser cobrado.

**1. Baixe o projeto.** Os próximos comandos rodam nesta pasta.

```bash
git clone https://github.com/wkiane/hollow-knight-lore-explore.git
cd hollow-knight-lore-explore
```

**2. Prepare tudo.** Este comando cria o `backend/.env`, liga os bancos no Docker, instala as dependências e cria as tabelas. Você não precisa configurar banco nem senha.

```bash
make setup
```

**3. Coloque a chave.** Abra o `backend/.env` no seu editor e preencha `OPENCODE_API_KEY`. É a única linha a mudar.

```bash
nano backend/.env
```

**4. Importe a wiki.** Este passo é obrigatório: sem ele o chat não tem o que citar. Os textos não vêm no repositório.

- Abra [Special:Export](https://hollowknight.wiki/w/Special:Export).
- Cole a lista abaixo na caixa de páginas, uma por linha.
- Deixe marcado para exportar só a revisão atual e salvar como arquivo. Clique em "Export".

<details>
<summary>Lista de páginas para colar (53)</summary>

```text
The Knight
The Radiance
Hallownest
The Pale King
White Lady
The Hollow Knight
Pure Vessel
Hornet (Hollow Knight)
Vessels
Broken Vessel
Void
Void Entity
Higher Beings
Dreamers
Herrah the Beast
Monomon the Teacher
Watcher Knight
Seer
Moth Tribe
Dream Realm
Godhome
Troupe Master Grimm
Nightmare King Grimm
Quirrel
Myla
Elderbug
Relic Seeker Lemm
Bardoon
Unn
Moss Prophet
Mosskin Tribe
Mantis Tribe
Mantis Lords
Traitor Lord
Spider Tribe
Midwife
Hive Queen Vespa
Five Great Knights
Ancient Civilisation
White Palace
The Abyss (Hollow Knight)
City of Tears
Deepnest
Dirtmouth
Resting Grounds
Lore Tablets (Hollow Knight)
Endings (Hollow Knight)
Infection
Soul
Dream Nail
Godseeker
Wyrms
Forgotten Crossroads
```

</details>

Depois, crie a pasta e mova para ela o `.xml` baixado:

```bash
mkdir -p backend/data/raw
```

Por fim, carregue no banco:

```bash
make -C backend import-wiki
```

No fim aparece quantas páginas e trechos entraram. Com a lista acima, em dezembro de 2026: 53 páginas e 479 trechos. O número muda quando a wiki muda.

**5. Inicie o projeto.** Depois abra http://localhost:5180 no navegador.

```bash
make dev
```

Para parar, aperte `Ctrl+C` no terminal.

Nos próximos dias, rode só `make dev`.

### Se algo der errado

| O que aparece | O que fazer |
|---|---|
| `Cannot connect to the Docker daemon` | Abra o Docker e rode o mesmo comando de novo. |
| `Porta 3100 já está em uso` (ou 5180) | [Ache o programa que usa a porta](docs/configuracao.md#portas), feche-o e rode `make dev` de novo. |
| O Docker diz que a porta 5434 ou 6381 está em uso | [Ache o programa que usa a porta](docs/configuracao.md#portas), feche-o e rode o mesmo comando de novo. |
| `Nenhuma página com conteúdo em ...` | Confira se o `.xml` está em `backend/data/raw/` e repita o passo 4. |
| O chat diz que não encontrou nada na wiki | Faça o passo 4. Se já fez, a página sobre o assunto pode não estar na lista. |
| `A IA não está configurada no servidor` | Preencha `OPENCODE_API_KEY` em `backend/.env` e confira se `LLM_MODEL` está lá (o exemplo já vem com ele). Pare com `Ctrl+C` e rode `make dev`. |
| `A IA não conseguiu responder` | Veja o erro no terminal. Se for 401, confira a chave em `backend/.env`. |
| `Limite de perguntas atingido. Tente de novo em ...` | Espere o tempo indicado. Veja os [limites e como zerar em dev](docs/chat.md#limite-de-perguntas). |
| `O chat está temporariamente indisponível. Tente de novo daqui a pouco.` | O Redis não respondeu. Rode `make services` e tente de novo. |
| `Não deu para carregar as conversas` | Confira [se a API e o banco estão no ar](docs/configuracao.md#conferir-se-a-api-está-no-ar). |
| Banco `down` depois de atualizar um clone antigo | [Atualize o `.env` antigo](docs/configuracao.md#env-antigo). |
| Erro depois de atualizar o projeto | [Atualize dependências e tabelas](docs/configuracao.md#depois-de-atualizar-o-projeto). |
| `make dev` falha no macOS | Use [dois terminais](docs/configuracao.md#rodar-em-dois-terminais). |

Veja também: [desligar os bancos ou apagar os dados](docs/configuracao.md#desligar-os-bancos).

## Telas

Prints do app. Os trechos mostrados são da [Hollow Knight Wiki](https://hollowknight.wiki/), sob [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Página das fontes abaixo: [City of Tears](https://hollowknight.wiki/w/City_of_Tears).

**Resposta com citações**

![Resposta sobre de onde vem a chuva da Cidade das Lágrimas, com citações numeradas, a linha de tokens gastos, o começo das fontes e, à esquerda, três conversas salvas.](docs/imagens/resposta.png)

**Fontes**

![Lista de fontes com três trechos da página City of Tears, cada um com o link "Abrir na wiki". O trecho 2 está aberto, em inglês, e diz que a água vaza do Blue Lake e causa a chuva. No fim, a licença CC BY-SA 3.0.](docs/imagens/fontes.png)

**Celular**

![Duas telas de celular: à esquerda, a resposta sobre os três Sonhadores; à direita, a gaveta com as três conversas salvas, cada uma com o botão de apagar.](docs/imagens/celular.png)

## O que tem de interessante

- **Agente com tool calling.** O modelo busca na wiki com uma ferramenta, em até 4 rodadas, antes de responder.
- **Busca textual no próprio Postgres.** Sem banco vetorial nem embeddings.
- **Fontes para conferir.** Cada número abre o trecho usado, com link para a wiki.
- **Respostas em streaming (SSE).** A tela mostra o que está sendo buscado e o texto chegando.
- **Nomes em português.** Um [glossário](docs/chat.md#nomes-em-português) orienta o modelo. Não é a lista oficial do jogo.
- **Limite de perguntas.** Por IP e no total, contado no Redis, para proteger a cota da sua chave. [Detalhes](docs/chat.md#limite-de-perguntas).
- **Tokens por resposta.** Cada resposta mostra quanto gastou no modelo.
- **Eval com 16 perguntas.** `deepseek-v4.1-flash` passou nas checagens automáticas em 16 de 16, em uma execução. O glossário mudou um pouco depois dela. [Detalhes](docs/evals.md#resultado-atual).
- **Testes no backend e no frontend.** O backend segue TDD. Frontend com Vitest.

Stack: Python 3.13 com FastAPI, SQLAlchemy assíncrono e Alembic, Postgres, Redis, React, TypeScript, Tailwind e Vite.

## Testes

Na raiz, backend e frontend juntos. Precisa do Docker ligado e do `backend/.env`, criado pelo `make setup`. Na primeira vez, precisa de internet.

```bash
make test
make lint
```

`make test` não chama a IA e não gasta cota. Para rodar cada parte:

```bash
make -C backend test       # migrations no banco de teste e pytest
make -C backend lint       # Ruff e mypy
make -C backend format     # formata e corrige o que der
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

O GitHub Actions roda testes, lint, typecheck e build a cada push na `main` e em cada pull request (`.github/workflows/ci.yml`).

## Estrutura

- `backend/`: API em FastAPI (`app/`, `alembic/`, `tests/`, `evals/`).
- `frontend/`: interface em React, com Vite.
- `docs/`: guias e contrato da API.
- `docker-compose.yml`: Postgres e Redis para desenvolvimento.

## Documentação

- [Configuração](docs/configuracao.md): dois terminais, portas, variáveis, bancos e importação.
- [Chat com IA](docs/chat.md): busca, citações, glossário e endpoints.
- [Conversas salvas](docs/conversas.md): histórico e tokens por resposta.
- [Evals](docs/evals.md): como medir o chat e o resultado atual.
- [Contrato da API](docs/api-contract.md): formato das respostas, erros e endpoints.

## Aviso de uso local

Não há login. Quem acessa o app vê e apaga todas as conversas, e pode gastar a cota da sua chave até o [limite de perguntas](docs/chat.md#limite-de-perguntas). A API, o frontend e os bancos só escutam na sua máquina. Não publique o app na internet.

A IA pode errar detalhes. Confira nas fontes.

## Desenvolvimento com agentes

Os agentes e as skills que ajudaram a construir o projeto ficam em `.claude/`: papéis, regras e roteiros de tarefa.

## Licença

O código é MIT. Veja [LICENSE](LICENSE) ou a tradução em [LICENCA.md](LICENCA.md).

A licença MIT não cobre o conteúdo do jogo nem da wiki:

- Os textos da [Hollow Knight Wiki](https://hollowknight.wiki/) são [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). Eles não estão no repositório, só aparecem nas imagens.
- O jogo Hollow Knight e suas falas são da Team Cherry.

Projeto de fã, sem vínculo com a Team Cherry.
