# HardwareBot — Agente ReAct com GraphRAG Híbrido

Assistente de IA para uma loja de componentes de hardware. É um **agente ReAct com tool calling** que decide sozinho se consulta a **documentação da loja (RAG híbrido)**, o **grafo de produtos (Neo4j)** ou a **API de negócio (FastAPI)**, e fundamenta cada resposta em uma fonte verificável. Roda **100% local**, com um LLM open-source na GPU via **Ollama**.

[![CI](https://github.com/larissaribeirotech/react-graph-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/larissaribeirotech/react-graph-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%20|%203.13-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent-1C3C3C)
![Neo4j](https://img.shields.io/badge/Neo4j-5.26-008CC1?logo=neo4j&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST-009688?logo=fastapi&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-qwen3%208B-000000)

> ✅ **v1.0: as 7 etapas do [Roadmap](#-roadmap) estão concluídas.** Inclui avaliação do retrieval, cenários de validação do agente com o LLM real e uma revisão de segurança automatizada.

---

## 📌 Sumário

- [O problema](#-o-problema)
- [O que o agente faz](#-o-que-o-agente-faz)
- [Demonstração](#-demonstração)
- [Arquitetura](#-arquitetura)
- [Stack](#-stack)
- [Decisões técnicas](#-decisões-técnicas)
- [Componentes](#-componentes)
- [Estrutura do projeto](#-estrutura-do-projeto)
- [Como executar](#-como-executar)
- [Qualidade e avaliação](#-qualidade-e-avaliação)
- [Segurança](#-segurança)
- [Automação com Claude Code](#-automação-com-claude-code)
- [Roadmap](#-roadmap)
- [Limitações e próximos passos](#-limitações-e-próximos-passos)
- [Autoria](#-autoria)

---

## 🎯 O problema

Clientes de uma loja de hardware fazem perguntas que exigem **três tipos diferentes de informação**:

| Pergunta | Tipo de informação | Fonte adequada |
|---|---|---|
| "Como aciono a garantia da minha placa de vídeo?" | Texto livre (políticas, manuais) | **RAG** sobre documentos |
| "Quais memórias são compatíveis com a placa-mãe B650?" | Relações entre entidades | **Knowledge Graph** |
| "Tem em estoque? Fecha 2 unidades pra mim." | Estado transacional | **API REST** |

Um chatbot apoiado só no LLM **alucina** preços, estoques e compatibilidades. Sem acesso aos dados da loja, o modelo usado aqui afirmou que AM5 é "um tipo de interface de memória", quando na verdade é um soquete de CPU. Um RAG tradicional cobre apenas o primeiro tipo de pergunta.

## 💡 O que o agente faz

Segue o padrão **ReAct (Thought → Action → Observation)**: raciocina, escolhe a ferramenta certa, observa o resultado e repete até ter evidência suficiente para responder.

- 🔎 Responde dúvidas técnicas e de políticas **com citação do documento e da seção**
- 🧩 Resolve compatibilidade percorrendo o grafo: CPU ↔ soquete ↔ placa-mãe ↔ memória, cooler × TDP e fonte × GPU
- 📦 Consulta preço e estoque e cria ou consulta pedidos via API
- 🔗 Combina fontes em vários ciclos (ex.: "memória compatível com a B650 **que tenha em estoque**")
- ✋ **Pede confirmação humana** antes de qualquer ação que altera dados
- 🚫 Recusa o que está fora do escopo e diz "não encontrei" em vez de inventar

## 🎬 Demonstração

Trace real do chat (`python -m src.cli --pensar`):

```text
Você: Quanto custa o RX 7600?
  [Thought] ...I need to find the SKU for the RX 7600 using buscar_produto...
  [Action] buscar_produto({'termo': 'RX 7600'})
  [Observation] [{"sku":"GPU-SAPP-RX7600","nome":"Sapphire Pulse Radeon RX 7600 8GB",...}]
  [Thought] ...Now I need to check the price and stock using consultar_preco_estoque...
  [Action] consultar_preco_estoque({'sku': 'GPU-SAPP-RX7600'})
  [Observation] {"sku":"GPU-SAPP-RX7600","preco_formatado":"R$ 1.799,90","estoque":5,...}

HardwareBot: O modelo Sapphire Pulse Radeon RX 7600 8GB custa R$ 1.799,90 e está
disponível com 5 unidades em estoque.
Fontes: sistema de estoque
```

Aprovação humana antes de uma escrita (`scripts/demo_agente.py`):

```text
Você: Quero comprar 1 cooler DeepCool AK400.
  [Action] buscar_produto({'termo': 'DeepCool AK400'})
  [Action] consultar_preco_estoque({'sku': 'COOL-DEEP-AK400'})
  [Action] criar_pedido({'itens': [{'quantidade': 1, 'sku': 'COOL-DEEP-AK400'}]})

⚠️  O agente quer executar uma ação que altera dados:
   Criar pedido com os itens:
     - 1x COOL-DEEP-AK400
   Confirmar? [s/N] n
  [Observation] AÇÃO NÃO EXECUTADA: o cliente NÃO autorizou esta operação...

HardwareBot: O pedido para 1 unidade de DeepCool AK400 não foi autorizado.
Deseja revisar algo ou alterar a quantidade?
```

## 🏗 Arquitetura

```mermaid
flowchart TB
    U([Usuário · CLI]) --> A

    subgraph AGENTE["Agente ReAct · LangGraph"]
        A[agente<br/>LLM + tools] -->|tool_calls| T[ferramentas]
        A -->|ação sensível| H{{aprovacao<br/>humana}}
        H --> T
        T -->|observations| A
    end

    A <--> LLM[(Ollama · qwen3:8b · GPU)]

    T --> RAG[buscar_documentacao<br/>vetor + full-text + RRF]
    T --> GQ[tools do grafo<br/>Cypher pré-definido]
    T --> HTTP[tools da API<br/>httpx]

    subgraph NEO["Neo4j"]
        KG[(Grafo de produtos)]
        CH[(Chunks + embeddings)]
        CH -. MENCIONA .-> KG
    end

    RAG --> CH
    RAG <--> EMB[(Ollama · nomic-embed-text)]
    GQ --> KG
    HTTP --> API[FastAPI] --> DB[(SQLite)]
```

**Princípio central:**
- o **grafo** guarda o que é verdade sobre o mundo (estável e relacional);
- a **API** guarda o que acontece no negócio (mutável e transacional);
- os **documentos** guardam o que está escrito (não estruturado).

O `sku` dos produtos é a chave que integra as três fontes.

### Pipelines de RAG

```mermaid
flowchart LR
    subgraph Ingestão
        D[Documentos .md] --> C1[Chunking por<br/>cabeçalho] --> C2[Chunking<br/>recursivo] --> L[Ligação<br/>chunk → produto] --> E[Embeddings] --> N[(Neo4j<br/>vetor + full-text)]
    end
    subgraph Busca e resposta
        Q[Pergunta] --> H[Busca híbrida<br/>+ fusão RRF] --> X[Expansão<br/>no grafo] --> P[Contexto<br/>delimitado] --> R[Resposta<br/>+ fontes]
    end
    N -.-> H
```

## 🧰 Stack

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.11+ (tipagem estática, `mypy --strict`) |
| LLM e embeddings | Ollama (`qwen3:8b`, `nomic-embed-text`) via `langchain-ollama` |
| Orquestração do agente | LangGraph (grafo de estados, checkpointer, `interrupt`) + LangChain Core |
| Knowledge graph e vector store | Neo4j 5.26 (Docker) via driver oficial `neo4j` |
| API de negócio | FastAPI + Pydantic + SQLAlchemy 2.0 + SQLite |
| Configuração | pydantic-settings + `.env` |
| Qualidade | pytest + pytest-cov, ruff, mypy, GitHub Actions |
| Dev tooling | Claude Code: subagent de segurança + skill de testes e documentação |

## 🧠 Decisões técnicas

| Decisão | Motivo |
|---|---|
| **Grafo ReAct explícito no LangGraph** | Controle do fluxo: nó de aprovação humana, guarda de encadeamento, limite de recursão e erros convertidos em Observation |
| **Aprovação humana no código, não no prompt** | O LLM não consegue pular o nó de aprovação, porque o roteamento é determinístico |
| **Uma ferramenta por vez quando há dependência** | Impede o modelo de "adivinhar" um SKU antes de recebê-lo (comportamento observado e corrigido) |
| **Neo4j como grafo *e* vector store** | O trecho recuperado já está ligado aos produtos que menciona, o que habilita o GraphRAG |
| **Busca híbrida com Reciprocal Rank Fusion** | Embeddings capturam significado, mas erram termos exatos (SKUs, modelos); o full-text cobre esse ponto |
| **Cypher pré-definido em vez de text-to-Cypher** | Elimina injeção e alucinação de schema; o LLM só escolhe a consulta e o parâmetro |
| **API como serviço independente** | O agente consome um contrato HTTP, como faria com um ERP real |
| **Débito de estoque com UPDATE condicional** | Verificar e debitar num único comando atômico evita vender a mesma unidade duas vezes |
| **Seed e ingestão idempotentes** | Reexecução segura; reingestão incremental por hash de conteúdo |
| **LLM local com camada de abstração** | Custo zero e privacidade; trocar para um provider em nuvem é uma variável de ambiente |

## 🧩 Componentes

### Agente (`src/agent/`, `src/tools/`)

| Tool | Fonte | Altera dados? |
|---|---|---|
| `buscar_documentacao` | RAG híbrido | — |
| `buscar_produto` · `detalhes_produto` · `consultar_compatibilidade` · `listar_por_categoria` | Grafo | — |
| `consultar_preco_estoque` · `consultar_pedido` | API | — |
| `criar_pedido` | API | ✅ exige aprovação humana |

- **Nós do grafo:**
  - `agente`: o LLM decide;
  - `aprovacao`: `interrupt` pausa e espera o humano;
  - `ferramentas`: executa e devolve as Observations.
- **Memória da conversa:** checkpointer por `thread_id`.
- **Erros:** viram mensagens que orientam o próximo passo (ex.: "SKU não existe, use buscar_produto"). Detalhes internos vão para o log, não para o LLM.
- **Prompt de sistema versionado** (`agent-system/1.1.0`): política de ferramentas, regras anti-alucinação, ações sensíveis, segurança e formato com fontes.

### RAG e grafo (`src/rag/`, `src/graph/`)
- **Chunking** em duas fases: por cabeçalho Markdown e depois recursivo (800 caracteres, overlap de 100), com cabeçalho contextual no embedding.
- **Busca:** vetorial (HNSW, cosseno) + full-text (Lucene, analisador `brazilian`), fundidas por RRF e expandidas pelo grafo (trechos vizinhos e produtos citados).
- **Compatibilidade inferida** (soquete, tipo de memória, TDP, potência), sem arestas redundantes.

### API (`api/`)

| Método | Rota | Auth | Respostas |
|---|---|---|---|
| GET | `/health` | — | 200 |
| GET | `/produtos` (filtros e paginação) | — | 200 |
| GET | `/produtos/{sku}` · `/produtos/{sku}/estoque` | — | 200, 404, 422 |
| POST | `/pedidos` | `X-API-Key` | 201, 401, 404, 409, 422 |
| GET | `/pedidos/{id}` | `X-API-Key` | 200, 401, 404 |
| PATCH | `/pedidos/{id}/cancelar` | `X-API-Key` | 200, 401, 404, 409 |

Camadas separadas:
- `schemas` (contrato público);
- `models` (armazenamento);
- `services` (regras de negócio, sem HTTP);
- `routes` (tradução HTTP).

Dinheiro é guardado em centavos, e o preço fica congelado no item do pedido. Documentação interativa em `/docs`.

## 📁 Estrutura do projeto

```
react-graph-agent/
├── .claude/
│   ├── agents/security-reviewer.md   # Subagent de revisão de segurança (somente leitura)
│   └── skills/test-and-docs/         # Skill de geração de testes + atualização do README
├── .github/workflows/ci.yml          # Lint, tipos e testes em Python 3.11 e 3.13
├── api/                              # API REST (FastAPI): schemas, models, services, routes
├── data/
│   ├── catalogo.json                 # Catálogo técnico (fonte única dos SKUs)
│   ├── comercial.json                # Preço e estoque iniciais
│   ├── docs/                         # Base documental do RAG
│   └── eval/golden_set.jsonl         # Avaliação do retrieval
├── scripts/                          # smoke, seed, ingestão, perguntas, avaliação, demo do agente
├── src/
│   ├── agent/                        # Grafo ReAct, execução de turno, montagem das dependências
│   ├── tools/                        # Tools de documentação, grafo e API
│   ├── rag/                          # Loaders, chunking, ingestão, retriever, chain
│   ├── graph/                        # Catálogo, cliente Neo4j, queries, seed, repositório
│   ├── prompts/                      # Prompts versionados (agente e RAG)
│   ├── cli.py                        # Chat interativo
│   ├── config.py                     # Configuração tipada
│   └── llm.py                        # Factory de LLM e embeddings
├── tests/                            # Unitários (com dublês) e de integração
├── docker-compose.yml
└── pyproject.toml
```

## ▶ Como executar

**Pré-requisitos:**
- Python 3.11+
- Docker Desktop
- Ollama (recomendado: GPU com ~8 GB de VRAM)

**1. Instalação**
```bash
git clone https://github.com/larissaribeirotech/react-graph-agent.git
cd react-graph-agent
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
cp .env.example .env              # defina NEO4J_PASSWORD e API_KEY (mínimo 16 caracteres)
```

**2. Serviços**
```bash
docker compose up -d              # Neo4j em http://localhost:7474
ollama pull qwen3:8b
ollama pull nomic-embed-text
python scripts/smoke_llm.py       # deve terminar com "OK"
```

**3. Dados**
```bash
python scripts/seed_graph.py      # grafo de produtos
python scripts/ingest_docs.py     # chunks, embeddings e índices
```

**4. API** (em outro terminal)
```bash
uvicorn api.main:create_app --factory --reload    # Swagger em http://localhost:8000/docs
```

**5. Conversar com o agente**
```bash
python -m src.cli --verbose       # mostra Action/Observation; --pensar mostra o Thought
python scripts/demo_agente.py     # roda os 6 cenários de validação
```

**Ferramentas avulsas do RAG**
```bash
python scripts/ask_rag.py --debug "A placa Prime B760M-A D4 aceita DDR5?"
python scripts/eval_retrieval.py --detalhes
```

| Variável (`.env`) | Padrão | Descrição |
|---|---|---|
| `LLM_PROVIDER` / `LLM_MODEL` | `ollama` / `qwen3:8b` | Provider e modelo de chat |
| `AGENT_REASONING` | `true` | Modo *thinking* no agente (mais lento, encadeia tools com mais acerto) |
| `AGENT_RECURSION_LIMIT` | `16` | Máximo de passos do agente por turno |
| `EMBEDDING_MODEL` | `nomic-embed-text` | Embeddings (768 dimensões) |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `800` / `100` | Tamanho e sobreposição dos chunks |
| `RETRIEVER_TOP_K` / `RRF_K` | `4` / `60` | Trechos enviados ao LLM e constante do RRF |
| `API_BASE_URL` / `API_KEY` | `http://localhost:8000` / — | Endereço e chave da API |

## ✅ Qualidade e avaliação

```bash
pytest                                           # unitários (sem Neo4j/Ollama), como no CI
pytest -m "integration or not integration"       # todos, incluindo integração
ruff check . && mypy src scripts api             # lint e tipos (strict)
```

### Testes
- **121 testes** (116 unitários + 5 de integração), cobertura de **~90%** em `src/` e `api/`. Os unitários rodam no CI a cada push.
- **Agente testado sem LLM real:** um modelo roteirizado devolve `tool_calls` pré-definidos. Isso valida de forma determinística:
  - o ciclo ReAct, o limite de recursão e a memória por conversa;
  - a guarda de encadeamento e a conversão de erros em Observation;
  - que **nada é executado antes da aprovação humana**.
- **API:** um banco SQLite em memória novo por teste. Cobre a atomicidade do pedido (um item falha → nada é debitado), não vender além do estoque, 401/404/409/422 e o cancelamento que devolve o estoque uma única vez.
- **Contrato tool ↔ API:** as tools falam com a API real em memória, porque o `TestClient` é injetado como cliente HTTP.

### Retrieval (golden set com 22 perguntas; acerto = documento **e** seção corretos)

| Estratégia | hit@1 | hit@3 | hit@5 | MRR |
|---|---|---|---|---|
| Vetorial | 77% | 91% | 100% | 0,861 |
| Full-text (BM25, analisador português) | 77% | 95% | 100% | 0,852 |
| **Híbrida (RRF)** | **77%** | **100%** | **100%** | **0,879** |

> O LLM recebe os 4 primeiros trechos. Com a busca híbrida, o trecho certo chegou ao contexto em todas as perguntas.

### Agente (6 cenários com o LLM real, `scripts/demo_agente.py`)

Configuração final (prompt `agent-system/1.1.0` + modo thinking + guarda de encadeamento):

| # | Cenário | Ferramentas chamadas | Resultado |
|---|---|---|---|
| 1 | Política (documentação) | `buscar_documentacao` | ✅ Resposta correta, com 3 fontes reais (arquivo § seção) |
| 2 | Compatibilidade (grafo) | `buscar_produto` → `consultar_compatibilidade` | ⚠️ Lista correta, mas o modelo acrescentou uma nota errada por conta própria |
| 3 | Preço e estoque (API) | `buscar_produto` → `consultar_preco_estoque` | ✅ |
| 4 | Combinada (grafo + API) | `buscar_produto` → `consultar_compatibilidade` → `consultar_preco_estoque` ×2 | ✅ Indicou a memória disponível e avisou que a outra está esgotada |
| 5 | Fora do escopo | nenhuma | ✅ Recusou |
| 6 | Pedido | `buscar_produto` → `consultar_preco_estoque` → `criar_pedido` | ✅ Pausou para aprovação. Recusado: nada foi executado. Aprovado: pedido #1 criado (R$ 229,90) |

Como cada mudança afetou o resultado (mesmos 6 cenários):

| Versão | Corretos | O que mudou e por quê |
|---|---|---|
| Prompt 1.0.0, sem thinking | 3/6 | Respondia sobre políticas **sem consultar** a documentação; chamava ferramentas em paralelo **adivinhando SKUs** |
| Prompt 1.1.0, sem thinking | 2/6 | Só o prompt não bastou: chegou a afirmar estoque **sem chamar a API** |
| + guarda no código + thinking | 5/6 | Ferramentas diferentes no mesmo passo passam a rodar uma por vez; com raciocínio, o encadeamento ficou correto |
| + regra "não contradizer ferramentas" | 5/6 + 1 parcial | Reduziu, mas não eliminou, o enfeite com conhecimento próprio (limitação do modelo 8B) |

## 🔐 Segurança

- **Cypher pré-definido e parametrizado:** o LLM nunca escreve consultas, e as tools leem em transações **read-only**.
- **Aprovação humana obrigatória** para `criar_pedido`, garantida pelo grafo e não pelo prompt.
- **Contexto do RAG escapado e delimitado:** um documento não consegue "fechar" o bloco de dados e injetar instruções.
- **Fontes tiradas dos metadados,** nunca do texto do modelo.
- **API:**
  - leitura de pedidos e rotas de escrita exigem `X-API-Key`, comparada com `secrets.compare_digest` em bytes;
  - estoque debitado e pedido cancelado com UPDATE condicional, sem *race condition*;
  - o banco tem `CHECK (estoque >= 0)`.
- **Erros internos** vão para o log; o LLM recebe uma mensagem genérica, sem host nem stack.
- **Segredos** ficam só no `.env`, tipados como `SecretStr`. Uma chave fraca ou de exemplo é recusada na inicialização.
- **Limites:** número de passos do agente e timeouts nas chamadas HTTP.

> A revisão feita com o subagent `security-reviewer` encontrou 6 problemas (2 médios, 4 baixos), todos corrigidos e cobertos por testes.

## 🤖 Automação com Claude Code

O diretório `.claude/` versiona automações de engenharia: quem clonar o repositório herda o mesmo processo.

| | `security-reviewer` (subagent) | `test-and-docs` (skill) |
|---|---|---|
| Contexto | Isolado | Conversa principal |
| Permissões | Somente leitura (`Read`, `Grep`, `Glob`) | As da sessão (edita arquivos) |
| Função | Audita injeção, tools sem aprovação, rotas sem autenticação, segredos e prompt injection | Gera testes no padrão do projeto, roda pytest/ruff/mypy e atualiza o README com números reais |
| Saída | Tabela por severidade com `arquivo:linha` e correção | Testes novos + README atualizado |

## 🗺 Roadmap

| # | Etapa | Entregas | Status |
|---|---|---|---|
| 1 | **Ambiente e camada de LLM** | Configuração tipada, factory de LLM e embeddings, Neo4j via Docker | ✅ Concluída |
| 2 | **Knowledge Graph** | Modelagem do domínio, constraints, seed idempotente | ✅ Concluída |
| 3 | **Pipeline de ingestão RAG** | Chunking, embeddings, índices vetorial e full-text, ligação chunk → produto | ✅ Concluída |
| 4 | **Pipelines de busca e resposta** | Busca híbrida com RRF, expansão no grafo, respostas com citação, avaliação | ✅ Concluída |
| 5 | **API REST** | Endpoints de produtos, estoque e pedidos com transações e validação | ✅ Concluída |
| 6 | **Agente ReAct** | Tools, prompt de sistema, loop LangGraph, CLI com trace, human-in-the-loop | ✅ Concluída |
| 7 | **Automação e documentação** | Subagent de segurança, skill de testes, CI e documentação final | ✅ Concluída |

## 🚧 Limitações e próximos passos

**Limitações conhecidas (observadas nos testes com o LLM real)**
- Um modelo de 8B quantizado às vezes **enfeita** uma resposta correta com conhecimento próprio (ex.: chamou o Ryzen 7000 de "série 5000"), mesmo com uma regra explícita contra isso.
- O modo *thinking* é necessário para um bom encadeamento de ferramentas, mas leva cada resposta de ~8 s para ~30 a 60 s na GPU usada (RX 7600).
- Golden set pequeno e escrito à mão; a avaliação do agente é por cenários, não estatística.
- A ligação chunk → produto é por casamento de texto e não reconhece menções indiretas.

**Próximos passos**
- [ ] Verificação automática de fundamentação: comparar números da resposta com as Observations
- [ ] Reranker (cross-encoder) após o RRF e reescrita de consulta
- [ ] Mostrar preço e total na tela de aprovação do pedido
- [ ] Checkpointer persistente (SQLite/Postgres) e pedidos vinculados a clientes
- [ ] Observabilidade (LangSmith/OpenTelemetry) e avaliação estatística do agente
- [ ] Interface web

## 👤 Autoria

**Larissa Ribeiro** · [LinkedIn](https://www.linkedin.com/in/larissa-ribeiro-tech) · [GitHub](https://github.com/larissaribeirotech)
