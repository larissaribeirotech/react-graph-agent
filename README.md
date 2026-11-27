# HardwareBot — Agente ReAct com GraphRAG Híbrido

Assistente de IA para uma loja de componentes de hardware. É um **agente ReAct com tool calling** que decide sozinho se consulta a **documentação da loja (RAG híbrido)**, o **grafo de produtos (Neo4j)** ou a **API de negócio (FastAPI)**, e fundamenta cada resposta em uma fonte verificável. Roda **100% local**, com um LLM open-source na GPU via **Ollama**.

![Status](https://img.shields.io/badge/status-em%20desenvolvimento-orange)
![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent-1C3C3C)
![Neo4j](https://img.shields.io/badge/Neo4j-5.x-008CC1?logo=neo4j&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST-009688?logo=fastapi&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-local%20LLM-000000)

> 🚧 **Projeto em construção.** Ele está sendo desenvolvido em etapas incrementais. O [Roadmap](#-roadmap) mostra o que já foi entregue, e este README é atualizado a cada etapa concluída.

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

**Capacidades planejadas:**
- 🔎 Responder dúvidas técnicas e de políticas **com citação do documento e da seção**
- 🧩 Resolver compatibilidade (CPU ↔ soquete ↔ placa-mãe ↔ memória) percorrendo o grafo
- 📦 Consultar preço e estoque, além de criar e consultar pedidos via API
- ✋ **Pedir confirmação humana** antes de qualquer ação com efeito colateral
- 🔗 Combinar fontes em múltiplos ciclos de raciocínio
- 🚫 Responder "não sei" quando nenhuma fonte tem a informação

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
| Qualidade | pytest, respx, ruff, mypy |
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
| 1 | **Ambiente e camada de LLM** | Configuração tipada, factory de LLM e embeddings, Neo4j via Docker | ⬜ Pendente |
| 2 | **Knowledge Graph** | Modelagem do domínio, constraints, seed idempotente | ⬜ Pendente |
| 3 | **Pipeline de ingestão RAG** | Chunking, embeddings, índices vetorial e full-text, ligação chunk → produto | ⬜ Pendente |
| 4 | **Pipelines de busca e resposta** | Busca híbrida com RRF, expansão no grafo, respostas com citação, avaliação | ⬜ Pendente |
| 5 | **API REST** | Endpoints de produtos, estoque e pedidos com transações e validação | ⬜ Pendente |
| 6 | **Agente ReAct** | Tools, prompt de sistema, loop LangGraph, CLI com trace, human-in-the-loop | ⬜ Pendente |
| 7 | **Automação e documentação** | Subagent de segurança e skill de testes no Claude Code, documentação final | ⬜ Pendente |

<sub>Legenda: ⬜ Pendente · 🟨 Em andamento · ✅ Concluída</sub>

## 📁 Estrutura do projeto

Estrutura planejada:

```
react-graph-agent/
├── .claude/              # Subagent e skill do Claude Code
├── api/                  # Serviço REST (FastAPI) independente do agente
├── data/
│   ├── docs/             # Base documental para o RAG
│   └── eval/             # Conjunto de avaliação do retrieval
├── scripts/              # Seed do grafo, ingestão, avaliação
├── src/
│   ├── config.py         # Configuração tipada
│   ├── llm.py            # Factory de LLM e embeddings
│   ├── graph/            # Cliente Neo4j e queries parametrizadas
│   ├── rag/              # Loaders, chunking, ingestão, retriever, chain
│   ├── prompts/          # Templates de prompt versionados
│   ├── tools/            # Tools do agente (RAG, grafo, API)
│   ├── agent/            # Grafo ReAct (LangGraph)
│   └── cli.py            # Interface de conversa
├── tests/                # Testes unitários e de integração
├── docker-compose.yml
└── pyproject.toml
```

## ▶ Como executar

> As instruções completas serão publicadas à medida que cada etapa for concluída.

**Pré-requisitos:**
- Python 3.11+
- Docker Desktop
- Ollama (recomendado: GPU com ~8 GB de VRAM)

## ✅ Qualidade e avaliação

**Estratégia de testes:**
- **Unitários**, sem dependência de infraestrutura: chunking, fusão de rankings, templates de prompt, tools com mocks, API com banco em memória.
- **Agente testado com LLM simulado**, que devolve chamadas de ferramenta roteirizadas. Assim o fluxo ReAct é validado de forma determinística.
- **Integração** (marcados à parte): consultas reais ao Neo4j e idempotência da ingestão.

**Avaliação do retrieval:** um conjunto de perguntas com respostas esperadas medirá **hit@k** e **MRR**, comparando busca vetorial, full-text e híbrida.

> Os resultados serão publicados aqui após a Etapa 4.

## 🔐 Segurança

- Queries Cypher **parametrizadas** e transações **somente leitura** nas tools do agente
- Contexto recuperado **delimitado e tratado como dado**, como defesa contra prompt injection indireta
- **Confirmação humana** antes de criar pedidos; rotas de escrita protegidas por API key
- Segredos apenas em `.env`, fora do versionamento
- Limite de iterações do agente e timeouts nas chamadas HTTP

## 👤 Autoria

**Larissa Ribeiro** · [LinkedIn](https://www.linkedin.com/in/larissa-ribeiro-tech) · [GitHub](https://github.com/larissaribeirotech)
