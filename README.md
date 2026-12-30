# 💬📞 ping-and-ring

Autonomous AI customer support agent for **BareONN** capable of both text chatting (`ping` 💬) and real-time voice calling (`ring` 📞), built with Python 3.13+, LangGraph, FastAPI, and PostgreSQL (`pgvector` + SQL).

## 🧴 About BareONN

**BareONN** (*"Just the essentials. Nothing extra. Everyday Men's Self-Care for India."*) is an Indian direct-to-consumer (D2C) men's self-care brand built around simplicity and daily utility—featuring **6 core essentials** across **Hair, Face, and Body** and **4 curated routine bundles**.

`ping-and-ring` powers BareONN's 24x7 omnichannel customer support across **website chat (`ping`)** and **telephony/voice (`ring`)**, handling product and policy FAQs, order tracking, pre-dispatch cancellations, returns/refunds, tiered customer verification, and priority human escalation.

## ✨ Key Features

- 🔀 **Multi-channel LangGraph Orchestration**: Routes incoming queries through intent classification to channel-specific sub-agents (`ping_agent` for text, `ring_agent` for voice), supports live channel handoffs (`transfer_to_ring` / `transfer_to_ping`), handles out-of-context queries, and escalates to human support when required.
- 📚 **RAG Knowledge Base (`pgvector`)**: Markdown-aware document chunking and vector similarity search over BareONN policies, product usage, shipping, returns, and escalation guidelines (ingested from local knowledge base documents).
- 🗄️ **PostgreSQL Operational Services**: Async database layer (`psycopg` + SQLAlchemy) for product catalog & pricing, order/shipment/payment tracking, returns/refunds, and support tickets.
- 🔐 **Tiered Customer Verification & PII Protection**: Enforces Tier 0 / Tier 1 / Tier 2 verification rules with masked contact details until verified and automatic lockout after consecutive failed attempts.
- 🧠 **Config-Driven Model Garden**: Performance-tiered LLM routing (`fast`, `balanced`, `expert`) and embedding configuration managed in `src/ping_and_ring/configs/config.yaml`.

## 🏗️ Architecture

![Agent Graph](references/agent_graph.png)

<details>
<summary>📁 Project Structure</summary>

```text
ping-and-ring/
├── src/ping_and_ring/
│   ├── agent/
│   │   ├── model_garden/   # LLM & embedding factories
│   │   ├── prompts/        # System and sub-agent prompt templates
│   │   ├── sub_agents/     # Ping (text) and Ring (voice) sub-agent graphs
│   │   └── ...             # graph.py, nodes.py, edges.py, state.py, tools.py, schema.py, ping_and_ring_agent.py
│   ├── configs/            # YAML configuration (config.yaml, logging.yaml)
│   ├── constants/          # Project-wide constants and paths
│   ├── db/                 # Async PostgreSQL engine, query/service layer, and SQL DDL (sql/ddl/)
│   ├── rag/                # Document processor, pgvector store, and RAG pipeline
│   ├── utils/              # Shared helpers, custom exceptions, and logging
│   ├── config.py           # Settings & secret loaders
│   ├── schema.py           # Top-level shared schemas
│   └── main.py             # Interactive CLI entry point
├── scripts/
│   ├── sql/                # One-off admin/bootstrap SQL (enable_pgvector.sql) & DML/seed scripts
│   ├── download_s3_data.py # Download KB documents from S3-compatible object storage
│   ├── generate_agent_graph.py
│   ├── ingest_documents.py
│   └── studio.py           # LangGraph Studio entry point
├── tests/                  # Pytest unit and integration tests
├── references/             # Generated diagrams (agent_graph.png)
├── .github/                # CI/workflow definitions
├── AGENTS.md               # Engineering rules & coding standards
├── Dockerfile              # Container image definition
├── langgraph.json          # LangGraph CLI/Studio configuration
├── Makefile                # Common dev, lint, format, test, and run shortcuts
├── pyproject.toml          # Dependencies, ruff/pytest config, and CLI entry points
├── .pre-commit-config.yaml # Pre-commit hooks
└── .env.example            # Required environment variable template
```

</details>

## 🚀 Getting Started

### 📋 Prerequisites

- **Python** `>=3.13`
- **[uv](https://docs.astral.sh/uv/)** for dependency and environment management
- **PostgreSQL** with the `pgvector` extension enabled

### 1. 📥 Clone the Repository

```sh
git clone https://github.com/aashishxp/ping-and-ring.git
cd ping-and-ring
```

### 2. 📦 Install Dependencies

```sh
make sync   # or: uv sync
```

### 3. 🔑 Configure Environment Variables

Copy `.env.example` to `.env` and populate your API keys and database credentials:

```sh
cp .env.example .env
```

Required and optional variables:
- 🤖 **LLM Providers** *(pick any provider(s) you want)*: Set `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `GROQ_API_KEY`, or `GOOGLE_CLOUD_PROJECT` (for GCP project-based auth), and configure the `fast`, `balanced`, and `expert` models in `src/ping_and_ring/configs/config.yaml`.
- 🐘 **Database** *(Required)*: `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- ☁️ **Object Storage** *(Optional)*: `AWS_ENDPOINT_URL_S3`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION` (used by `scripts/download_s3_data.py`; default bucket is configured under `object_storage.defaults.bucket` in `src/ping_and_ring/configs/config.yaml`)
- 📊 **Observability** *(Optional)*: `LANGSMITH_TRACING`, `LANGSMITH_ENDPOINT`, `LANGSMITH_API_KEY`, `LANGSMITH_AGENT_ID`, `LANGSMITH_AGENT_ENVIRONMENT`

### 4. 🗄️ Initialize Database & Ingest Knowledge Base

1. **Enable `pgvector` in PostgreSQL**: Install the `pgvector` extension on your PostgreSQL server, then run `scripts/sql/enable_pgvector.sql` to create the `vector` schema, configure `search_path`, and enable the extension (`CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA vector;`).
2. **Create Tables**: Apply the SQL DDL scripts under `src/ping_and_ring/db/sql/ddl/vector/` and `src/ping_and_ring/db/sql/ddl/processed/` to your PostgreSQL database.
3. **Get the Knowledge Base Data**: Ensure the BareONN knowledge base files are placed in `data/bareonn_kb/` (with Markdown docs under `data/bareonn_kb/docs/`):
   - 📦 **Public starter dataset**: Download [bareonn_kb.zip](https://github.com/aashishxp/datasets/blob/main/bareonn_kb.zip) and extract it into `data/bareonn_kb/`.
   - ☁️ **S3-compatible object storage** *(optional)*: If you host the files in an S3 bucket, sync them with:

```sh
uv run python scripts/download_s3_data.py
```

Supports `--dry-run`, `--bucket`, `--prefix`, `--dest`, and `--overwrite` (skips existing files by default).

4. **Ingest Knowledge Base**: Load the BareONN knowledge base documents into `pgvector`:

```sh
uv run python scripts/ingest_documents.py
```

You can also ingest a single file or override the document type:

```sh
uv run python scripts/ingest_documents.py --file path/to/doc.md --doc-type policy
```

## ▶️ Running the Agent

### 💻 Interactive CLI

```sh
make run    # or: uv run python -m ping_and_ring.main
```

### 🧪 LangGraph Studio

Start the local LangGraph dev server (configured via `langgraph.json` -> `scripts/studio.py:graph`):

```sh
make studio # or: uv run langgraph dev
```

### 🖼️ Regenerate Agent Graph Diagram

```sh
uv run python scripts/generate_agent_graph.py
```

## 🛠️ Development & Checks

Common tasks are wrapped in `Makefile` (run `make` or `make help` to list all targets):

```sh
make lint-fix   # Auto-fix lint issues (e.g., import sorting)
make format     # Format code with ruff
make check      # Run ruff lint checks + pytest suite
make test       # Run pytest suite only
make pre-commit # Run pre-commit hooks on all files
make clean      # Remove local test, lint, and build caches
```

Or run the underlying `uv` commands directly:

```sh
uv run ruff check src tests scripts
uv run ruff format --check src tests scripts
uv run pytest -v
```

To enable pre-commit hooks (`ruff-check`, `ruff-format`, `uv-lock`):

```sh
uv run pre-commit install
```
