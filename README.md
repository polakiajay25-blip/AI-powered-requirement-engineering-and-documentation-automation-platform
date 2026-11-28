# DocuAI — Requirement Engineering & Documentation Platform

DocuAI turns a software project idea into a complete documentation suite using a local LLM
(Ollama) and a multi-agent LangGraph workflow:

1. **Business Analysis** – objectives, stakeholders, risks, scope
2. **Requirements Engineering** – functional/non-functional requirements and user stories, augmented with RAG context from your reference documents
3. **Software Requirements Specification** – IEEE-aligned SRS
4. **System Architecture** – components, data model, deployment, plus generated diagrams
5. **QA Test Cases** – functional, integration, and acceptance tests

Results are stored in SQLite and can be exported as TXT, DOCX, or PDF from the web UI, REST API, or CLI.

---

## Architecture

```
            ┌────────────┐   ┌────────────┐   ┌────────────┐
            │ Streamlit  │   │  FastAPI   │   │    CLI     │   ← interfaces (thin)
            └─────┬──────┘   └─────┬──────┘   └─────┬──────┘
                  └───────────┬────┴────────────────┘
                     ServiceContainer (composition root)
                              │
                       PipelineService            ← validation → workflow → persistence
                     ┌────────┴─────────┐
              DocuAIWorkflow       ProjectRepository (SQLite + migrations)
            (LangGraph, 5 agents)
                     │
          LLMClient (Ollama) · RAGRetriever (FAISS)
```

Design principles:

* **Configuration, not code.** Every tunable value (model, timeouts, paths, UI labels, validation
  rules, diagram colours, page sizes…) lives in `config/settings.yaml`; every prompt in
  `config/prompts.yaml`. Both are schema-validated at startup and any value can be overridden
  with `DOCUAI_*` environment variables.
* **Layered dependencies.** `domain` → `config`/`core` → `llm`/`rag`/`persistence` → `agents` →
  `orchestration` → `services` → `api`/`ui`/`cli`. Lower layers never import higher ones.
* **Single composition root.** `docuai.container.build_container()` wires everything once;
  expensive resources (embedding model, FAISS index) are shared and every collaborator can be
  substituted in tests.
* **Fail loudly, degrade gracefully.** LLM failures raise typed errors (mapped to HTTP
  502/503/504) and nothing is persisted from a failed run. RAG is optional: if the index can't be
  built, generation continues without context.

### Project layout

```text
├── config/
│   ├── settings.yaml        # All runtime settings (validated by docuai.config.settings)
│   └── prompts.yaml         # Agent prompt templates
├── documents/               # Reference documents for RAG (.txt, .md, .pdf)
├── src/docuai/
│   ├── domain/              # Framework-free models & metrics (bottom layer)
│   ├── config/              # YAML + .env + env-var settings loader
│   ├── core/                # Exceptions, logging (text/JSON), input validation
│   ├── llm/                 # Ollama client: real timeouts, transient-only retries, health
│   ├── rag/                 # FAISS builder (fingerprinted, atomic) and lazy retriever
│   ├── persistence/         # SQLite repository + forward-only schema migrations
│   ├── agents/              # Analyst, Requirement, Documentation, Architecture, QA
│   ├── orchestration/       # LangGraph workflow built from an ordered step registry
│   ├── services/            # Pipeline, exporter (TXT/DOCX/PDF), diagram builder
│   ├── api/                 # FastAPI app factory, routers, schemas, dependencies
│   ├── ui/                  # Streamlit pages, components, session state, stylesheet
│   ├── container.py         # Composition root
│   └── cli.py               # `docuai` command
├── tests/                   # Offline test suite (no LLM or network required)
├── streamlit_app.py         # `streamlit run` launcher
├── Dockerfile · docker-compose.yml · .github/workflows/ci.yml
└── pyproject.toml           # Single source of dependencies & tool configuration
```

---

## Quick start

Requires Python 3.10+ and [Ollama](https://ollama.com).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt          # installs the package + dependencies from pyproject.toml
ollama pull llama3.2
cp .env.example .env                     # optional overrides
```

| Interface | Command |
|---|---|
| Web UI | `streamlit run streamlit_app.py` |
| REST API | `docuai serve` → OpenAPI docs at http://localhost:8000/docs |
| CLI | `docuai --help` (also `python -m docuai`) |

```bash
docuai health                                   # LLM reachability & model availability
docuai build-rag                                # (re)build the FAISS index from documents/
docuai generate "Build an AI inventory management platform"
docuai generate "..." --no-save --json > out.json
docuai list-projects --search banking
docuai export 12 pdf -o exports/
```

Running from a source checkout without installing also works: `python cli.py …`, `python run_api.py`.

### Docker

```bash
docker compose up --build                       # API on :8000, UI on :8501, Ollama on the host
docker compose --profile ollama up --build      # also run Ollama in a container
```

Containers run as a non-root user, expose health checks, and keep data/logs in named volumes.

---

## Configuration

Precedence (highest first): **environment variables → `.env` → `config/settings.yaml`**.
Nested keys use `__`:

```env
DOCUAI_LLM__MODEL=mistral
DOCUAI_LLM__BASE_URL=http://gpu-box:11434
DOCUAI_API__CORS_ORIGINS=["https://docuai.example.com"]
DOCUAI_LOGGING__JSON_FORMAT=true
```

| Variable | Purpose |
|---|---|
| `DOCUAI_ROOT` | Project root containing `config/` (auto-detected from CWD or package location) |
| `DOCUAI_CONFIG_PATH` / `DOCUAI_PROMPTS_PATH` | Alternate settings / prompts files |

Invalid configuration (e.g. `temperature: 5`, CORS credentials with a wildcard origin, a prompt
template missing a placeholder) stops startup with a clear error instead of failing mid-request.

## REST API (v1)

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness (no dependency checks) |
| GET | `/health/ready` | Readiness: LLM, model, database (503 when degraded) |
| POST | `/api/v1/generation/analysis` | Business analysis only |
| POST | `/api/v1/generation/requirements` | Requirements only |
| POST | `/api/v1/generation/full` | Full pipeline; persists and returns the project (201) |
| GET | `/api/v1/projects?limit=&offset=&search=` | Paginated project summaries |
| GET | `/api/v1/projects/stats` | Aggregate metrics |
| GET / DELETE | `/api/v1/projects/{id}` | Fetch / delete a project |
| GET | `/api/v1/projects/{id}/export/{txt\|docx\|pdf}` | Download |

Every response carries an `X-Request-ID` header; error bodies are `{"detail", "request_id"}` and
never expose internal exception details.

## Data & migrations

The SQLite schema is versioned with `PRAGMA user_version` and migrated automatically on first
use (`src/docuai/persistence/migrations.py`). Databases created by earlier versions are upgraded
in place without data loss. Add schema changes as new migrations; never edit released ones.

The FAISS index stores a fingerprint of the source documents and indexing parameters; when
`documents/` or the embedding settings change, the index is rebuilt automatically.

## Development

```bash
pip install -r requirements-dev.txt
pytest --cov            # offline test suite
ruff check src tests && ruff format --check src tests
mypy                    # strict type checking
```

CI (`.github/workflows/ci.yml`) runs lint, strict type checks, and tests on Linux, Windows, and
macOS for Python 3.10 and 3.13, and builds the Docker image.
