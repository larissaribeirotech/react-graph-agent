---
name: test-and-docs
description: Gera testes pytest no padrão deste projeto para um módulo novo ou alterado, roda a suíte de qualidade e atualiza o README. Use quando pedirem "gerar testes", "cobrir com testes", "atualizar o README" ou ao concluir uma funcionalidade ou etapa do roadmap.
---

# Testes + documentação no padrão do HardwareBot

Siga os passos na ordem. Não pule a execução dos testes.

## 1. Entender o alvo
- Identifique o(s) módulo(s) alvo: o que foi pedido, ou o que mudou (`git diff --stat`).
- Leia o módulo inteiro e liste os **comportamentos** a testar: caminho feliz, erros,
  limites (vazio, máximo, inválido) e regras de negócio.

## 2. Seguir as convenções de teste do projeto
- Leia `tests/conftest.py` e reutilize os dublês existentes:
  - `make_settings(**overrides)`: nunca dependa do `.env` real;
  - `FakeEmbeddings`: embeddings determinísticos sem Ollama;
  - fixture `neo4j_client`: só em testes de integração.
- Em `tests/test_agente.py`, use o `ModeloRoteirizado` para LLM (respostas com `tool_calls`).
- API: `create_app(settings=make_settings(api_database_url="sqlite://"))` com `TestClient`.
- Testes que precisam de Neo4j ou Ollama reais recebem `@pytest.mark.integration`.
- Nome do teste = comportamento esperado, em português
  (ex.: `test_estoque_insuficiente_retorna_409`).
- Um comportamento por teste; use `pytest.mark.parametrize` para variações de entrada.
- Arquivo: `tests/test_<area>.py` (adicione ao arquivo da área se já existir).

## 3. Rodar a suíte de qualidade
```bash
pytest -m "integration or not integration" -q
ruff format . && ruff check .
mypy src scripts api
```
Se algo falhar, **primeiro verifique se a expectativa do teste está certa**; só então
corrija o código. Não altere um teste só para ele passar.

## 4. Atualizar o README
- **Roadmap:** marque a etapa como ✅ quando todos os itens dela estiverem implementados e testados.
- **Como executar:** inclua comandos novos (scripts, servidores, flags).
- **Qualidade e avaliação:** atualize o número de testes e a cobertura com os valores
  REAIS da execução (`pytest --cov=src --cov=api`). Nunca estime números.
- Tabelas de endpoints, tools ou variáveis de ambiente que tenham mudado.

## 5. Relatar
Responda com:
- testes criados (nome → comportamento coberto);
- resultado do pytest, ruff e mypy;
- seções do README alteradas.
