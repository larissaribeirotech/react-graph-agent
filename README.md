# HardwareBot — Agente ReAct com GraphRAG Híbrido

Assistente de IA para uma loja de componentes de hardware. É um **agente ReAct com tool calling** que decide sozinho se consulta a **documentação da loja (RAG híbrido)**, o **grafo de produtos (Neo4j)** ou a **API de negócio (FastAPI)**, e fundamenta cada resposta em uma fonte verificável. Roda **100% local**, com um LLM open-source na GPU via **Ollama**.

![Status](https://img.shields.io/badge/status-em%20desenvolvimento-orange)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent-1C3C3C)
![Neo4j](https://img.shields.io/badge/Neo4j-5.26-008CC1?logo=neo4j&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST-009688?logo=fastapi&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-local%20LLM-000000)

> 🚧 **Projeto em construção, em etapas incrementais.** ✅ **Etapas 1 a 4 concluídas:** knowledge graph, pipeline de ingestão e RAG híbrido com respostas citadas e avaliação. ⏭️ **Próximas:** API REST e o agente ReAct. Detalhes no [Roadmap](#-roadmap).

---

## 📌 Sumário

- [O problema](#-o-problema)
- [A solução](#-a-solução)
- [Arquitetura](#-arquitetura)
- [Stack](#-stack)
- [Decisões técnicas](#-decisões-técnicas)
- [Roadmap](#-roadmap)
- [Estrutura do projeto](#-estrutura-do-projeto)
- [Como executar](#-como-executar)
- [Qualidade e avaliação](#-qualidade-e-avaliação)
- [Segurança](#-segurança)
- [Autoria](#-autoria)

---

## 🎯 O problema

Clientes de uma loja de hardware fazem perguntas que exigem **três tipos diferentes de informação**:

| Pergunta | Tipo de informação | Fonte adequada |
|---|---|---|
| "Como aciono a garantia da minha placa de vídeo?" | Texto livre (políticas, manuais) | **RAG** sobre documentos |
| "Quais memórias são compatíveis com a placa-mãe B650?" | Relações entre entidades | **Knowledge Graph** |
| "Tem em estoque? Fecha 2 unidades pra mim." | Estado transacional | **API REST** |

Um chatbot apoiado só no LLM **alucina** preços, estoques e compatibilidades. Um RAG tradicional cobre apenas o primeiro tipo.

## 💡 A solução

Um agente que **raciocina, escolhe a ferramenta certa, observa o resultado e repete** até ter evidência suficiente para responder, seguindo o padrão **ReAct (Thought → Action → Observation)**.

**Já funciona:**
- 🔎 Responder dúvidas técnicas e de políticas **com citação do documento e da seção**
- 🧩 Resolver compatibilidade (CPU ↔ soquete ↔ placa-mãe ↔ memória, cooler × TDP, fonte × GPU) percorrendo o grafo
- 🚫 Responder "não sei" quando a documentação não tem a informação, em vez de inventar

**Próximas etapas:**
- 📦 Consultar preço e estoque, além de criar e consultar pedidos via API
- 🤖 Agente que escolhe sozinho entre documentação, grafo e API, combinando fontes em múltiplos ciclos
- ✋ **Pedir confirmação humana** antes de qualquer ação com efeito colateral

## 🏗 Arquitetura

```mermaid
flowchart TB
    U([Usuário]) --> A

    subgraph AGENTE["Agente ReAct · LangGraph"]
        A[Nó agente<br/>LLM + tools] -->|tool_calls| T[Nó tools]
        T -->|observations| A
    end

    A <--> LLM[(Ollama · LLM local)]

    T --> RAG[RAG híbrido<br/>vetor + full-text + RRF]
    T --> GQ[Consultas ao grafo<br/>Cypher parametrizado]
    T --> HTTP[Cliente HTTP]

    subgraph NEO["Neo4j"]
        KG[(Grafo de produtos)]
        CH[(Chunks + embeddings)]
        CH -. MENCIONA .-> KG
    end

    RAG --> CH
    RAG <--> EMB[(Ollama · embeddings)]
    GQ --> KG
    HTTP --> API[FastAPI] --> DB[(SQLite)]
```

**Princípio central:** o **grafo** guarda o que é verdade sobre o mundo (estável e relacional), a **API** guarda o que acontece no negócio (mutável e transacional) e os **documentos** guardam o que está escrito (não estruturado). O `sku` dos produtos é a chave que integra as três fontes.

### Pipelines de RAG

```mermaid
flowchart LR
    subgraph Ingestão
        D[Documentos .md] --> C1[Chunking por<br/>cabeçalho] --> C2[Chunking<br/>recursivo] --> E[Embeddings] --> N[(Neo4j<br/>vetor + full-text)]
    end
    subgraph Busca e resposta
        Q[Pergunta] --> H[Busca híbrida<br/>+ fusão RRF] --> X[Expansão<br/>no grafo] --> P[Prompt com<br/>contexto] --> R[Resposta<br/>+ fontes]
    end
    N -.-> H
```

## 🧰 Stack

| Camada | Tecnologia |
|---|---|
| Linguagem | Python 3.11+ (tipagem estática) |
| LLM e embeddings | Ollama (`qwen3:8b`, `nomic-embed-text`) via `langchain-ollama` |
| Orquestração do agente | LangChain + LangGraph |
| Knowledge graph e vector store | Neo4j 5.26 (Docker) via driver oficial `neo4j` |
| API de negócio | FastAPI + Pydantic + SQLAlchemy 2.0 + SQLite |
| Configuração | pydantic-settings + `.env` |
| Qualidade | pytest + pytest-cov, ruff, mypy (strict) |
| Dev tooling | Claude Code (subagent de segurança + skill de testes/docs) |

## 🧠 Decisões técnicas

| Decisão | Motivo |
|---|---|
| **ReAct com tool calling nativo (LangGraph)** | As ações chegam como JSON validado por schema; o loop explícito dá controle de recursão e permite aprovação humana |
| **Neo4j como grafo *e* vector store** | Um único banco: o trecho recuperado já está ligado aos produtos que menciona, o que habilita o GraphRAG |
| **Busca híbrida com Reciprocal Rank Fusion** | Embeddings capturam significado, mas erram termos exatos (SKUs, modelos); o full-text cobre esse ponto cego |
| **Chunking estrutural + recursivo** | Trechos coesos por assunto e citação precisa da seção de origem |
| **Cypher parametrizado em vez de text-to-Cypher** | Elimina injeção e alucinação de schema; comportamento determinístico e testável |
| **API como serviço independente** | O agente consome um contrato HTTP, como faria com um ERP real |
| **Seed e ingestão idempotentes** | Reexecução segura; reingestão incremental por hash de conteúdo |
| **LLM local com camada de abstração** | Custo zero e privacidade; trocar por um provider em nuvem é uma variável de ambiente |

## 🗺 Roadmap

| # | Etapa | Entregas | Status |
|---|---|---|---|
| 1 | **Ambiente e camada de LLM** | Configuração tipada, factory de LLM e embeddings, Neo4j via Docker | ✅ Concluída |
| 2 | **Knowledge Graph** | Modelagem do domínio, constraints, seed idempotente | ✅ Concluída |
| 3 | **Pipeline de ingestão RAG** | Chunking, embeddings, índices vetorial e full-text, ligação chunk → produto | ✅ Concluída |
| 4 | **Pipelines de busca e resposta** | Busca híbrida com RRF, expansão no grafo, respostas com citação, avaliação | ✅ Concluída |
| 5 | **API REST** | Endpoints de produtos, estoque e pedidos com transações e validação | ⬜ Pendente |
| 6 | **Agente ReAct** | Tools, prompt de sistema, loop LangGraph, CLI com trace, human-in-the-loop | ⬜ Pendente |
| 7 | **Automação e documentação** | Subagent de segurança e skill de testes no Claude Code, documentação final | ⬜ Pendente |

<sub>Legenda: ⬜ Pendente · 🟨 Em andamento · ✅ Concluída</sub>

## 📁 Estrutura do projeto

```
react-graph-agent/
├── data/
│   ├── catalogo.json         # Catálogo de produtos (fonte única dos SKUs)
│   ├── docs/                 # Base documental do RAG (políticas e guias técnicos)
│   └── eval/                 # Golden set para avaliação do retrieval
├── scripts/
│   ├── smoke_llm.py          # Verifica LLM e embeddings
│   ├── seed_graph.py         # Popula o grafo (idempotente)
│   ├── ingest_docs.py        # Pipeline de ingestão (incremental)
│   ├── ask_rag.py            # Pergunta -> resposta com fontes
│   └── eval_retrieval.py     # hit@k e MRR por estratégia de busca
├── src/
│   ├── config.py             # Configuração tipada (pydantic-settings)
│   ├── llm.py                # Factory de LLM e embeddings
│   ├── graph/                # Catálogo, cliente Neo4j, queries Cypher, seed, repositório
│   ├── rag/                  # Loaders, chunking, ligação com produtos, ingestão, retriever, chain
│   └── prompts/              # Templates de prompt versionados
├── tests/                    # Testes unitários e de integração
├── docker-compose.yml        # Neo4j
└── pyproject.toml            # Dependências e configuração de ruff, mypy e pytest
```

Nas próximas etapas entram `api/` (FastAPI), `src/tools/` e `src/agent/` (agente ReAct), `src/cli.py` (chat) e `.claude/` (subagent e skill).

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
cp .env.example .env              # defina NEO4J_PASSWORD e API_KEY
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

**4. Perguntar e avaliar**
```bash
python scripts/ask_rag.py "Qual o prazo de garantia de uma placa de vídeo?"
python scripts/ask_rag.py --debug "A placa Prime B760M-A D4 aceita DDR5?"
python scripts/eval_retrieval.py --detalhes
```

O `--debug` mostra os trechos recuperados e a posição de cada um na busca vetorial e na full-text.

| Variável (`.env`) | Padrão | Descrição |
|---|---|---|
| `LLM_PROVIDER` / `LLM_MODEL` | `ollama` / `qwen3:8b` | Provider e modelo de chat |
| `EMBEDDING_MODEL` | `nomic-embed-text` | Modelo de embeddings (768 dimensões) |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `800` / `100` | Tamanho máximo e sobreposição dos chunks (caracteres) |
| `RETRIEVER_TOP_K` | `4` | Trechos enviados ao LLM |
| `RETRIEVER_CANDIDATES` / `RRF_K` | `20` / `60` | Candidatos por busca e constante do RRF |

## ✅ Qualidade e avaliação

```bash
pytest                                           # unitários (sem Neo4j/Ollama)
pytest -m "integration or not integration"       # todos, incluindo integração
ruff check . && mypy src scripts                 # lint e tipos (strict)
```

**Estratégia de testes:**
- **Unitários**, sem dependência de infraestrutura, com dublês (cliente Neo4j, embeddings e LLM falsos):
  - validação do catálogo e chunking (tamanho, seção, overlap, determinismo);
  - detecção de produtos no texto, fusão RRF e escape de consultas full-text;
  - template de prompt, extração de fontes e escape do contexto contra injeção.
- **Integração** (marcados à parte): idempotência do seed e da ingestão, regras de compatibilidade e busca híbrida reais.
- **Situação atual:** 65 testes (60 unitários + 5 de integração), cobertura de ~93% em `src/`, `ruff` e `mypy --strict` sem erros.
- **Próximas etapas:** API com banco em memória e agente testado com LLM roteirizado, para validar o fluxo ReAct de forma determinística.

**Avaliação do retrieval:** golden set com 22 perguntas em linguagem de cliente. Um acerto exige o documento **e** a seção corretos.

| Estratégia | hit@1 | hit@3 | hit@5 | MRR |
|---|---|---|---|---|
| Vetorial | 77% | 91% | 100% | 0,861 |
| Full-text (BM25, analisador português) | 77% | 95% | 100% | 0,852 |
| **Híbrida (RRF)** | **77%** | **100%** | **100%** | **0,879** |

> Como o LLM recebe os 4 primeiros trechos, o hit@3 é a métrica mais relevante: com a busca híbrida, o trecho certo chegou ao contexto em todas as perguntas.
>
> **Limitações:** o golden set é pequeno e foi escrito à mão. Uma pergunta com vocabulário diferente do documento ("esquentando" × "superaquecimento") só é resolvida por um trecho secundário. Reranker e reescrita de consulta estão entre as melhorias futuras.

## 🔐 Segurança

**Implementado:**
- Queries Cypher **parametrizadas e pré-definidas**: o LLM nunca escreve Cypher. Consultas rodam em transações de **leitura**
- Contexto recuperado **delimitado em XML e escapado**: um documento não consegue "fechar" o bloco de dados e injetar instruções
- **Fontes extraídas dos metadados**, nunca do texto do modelo, de modo que ele não consegue inventar uma referência
- Segredos apenas no `.env` (fora do versionamento) e tipados como `SecretStr`, para não vazarem em logs

**Próximas etapas:**
- **Confirmação humana** antes de criar pedidos; rotas de escrita protegidas por API key
- Limite de iterações do agente e timeouts nas chamadas HTTP

## 👤 Autoria

**Larissa Ribeiro** · [LinkedIn](https://www.linkedin.com/in/larissa-ribeiro-tech) · [GitHub](https://github.com/larissaribeirotech)
