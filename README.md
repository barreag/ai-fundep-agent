# AI Fundep Agent

Unified platform combining **MOVER News Monitoring** and **Fundep Score Ideation** for automated tracking of FUNDEP/MOVER funding opportunities and AI-assisted proposal analysis.


![AI-Assisted Access to Public R&D Funding Architecture](docs/architecture-overview.png)

## Why this project exists

Public R&D incentive programs such as Brazil's **MOVER (Programa Mobilidade Verde e Inovação)**, managed with **Fundep (Fundação de Desenvolvimento da Pesquisa)**, exist to accelerate industrial innovation. In practice, keeping up with public calls and writing proposals that meet their formal requirements takes time and specialist know-how, which tends to favor teams that already have grant-writing support or notice a call first.

This project explores how AI agents can widen that access: they watch public sources for new calls, summarize them, and give structured, explainable feedback on a draft proposal against the call's criteria. The goal is to **expand the applicant's capability, not replace their judgment**. People stay in control of the project itself, so the merit of the engineering idea, rather than how polished the writing is or who heard about the call first, can be the differentiator.

- MOVER program: https://www.gov.br/mdic/pt-br/assuntos/sdic/setor-automotivo/programa-mover
- Fundep MOVER portal: https://mover.fundep.ufmg.br/

## Features

### MOVER Monitoring Agent
- **Multi-source news search**: DuckDuckGo, Tavily, Serper, Firecrawl
- **Smart deep scraping**: Only when public call news is detected (saves API credits)
- **Deduplication**: Filters news already reported in the last 30 days
- **Deadline awareness**: Extracts deadlines and filters expired public calls
- **AI-generated reports**: LLM summarizes findings, with a three-tier fallback (Groq -> OpenRouter -> Google Gemini)
- **Notifications**: Email (with PDF attachments), Telegram, and WhatsApp (CallMeBot)

### Fundep Score Ideation
- **Vector knowledge base**: 3,228 chunks from 325 public Fundep/MOVER documents, embedded with Azure OpenAI `text-embedding-3-large` and indexed with FAISS
- **Quality scoring** on a 0–100 scale
  - A. Call Alignment (35 pts): semantic similarity with the call's thematic areas
  - B1. Structural Conformity (15 pts): presence of the sections expected in a proposal
  - B2. Innovation / Originality (25 pts): LLM comparison against previously approved projects
- **Eligibility** uses call-specific mandatory checks with source evidence and human review for unresolved criteria.
- **Iterative rewriting** offers up to three drafts for eligible proposals below the quality threshold.
- **Report generation**: PDF and DOCX export

### Streamlit Web UI
- Dashboard with open calls and statistics
- Interactive proposal analysis
- Knowledge base browser
- Download generated reports

## Quick Start

### 1. Clone and setup

```bash
git clone https://github.com/barreag/ai-fundep-agent.git
cd ai-fundep-agent

python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

pip install -r requirements.txt
playwright install chromium
```

### 2. Configure environment

Copy `.env.example` to `.env` and fill in your own API keys:

```bash
cp .env.example .env
```

```env
# LLM providers (at least one; priority Groq -> OpenRouter -> Gemini)
GROQ_API_KEY=your_groq_api_key
OPENROUTER_API_KEY=your_openrouter_api_key
GOOGLE_API_KEY=your_google_api_key

# Azure OpenAI (embeddings for Fundep Score)
AZURE_OPENAI_API_KEY=your_azure_key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/

# Search APIs
TAVILY_API_KEY=your_tavily_key
FIRECRAWL_API_KEY=your_firecrawl_key
SERPER_API_KEY=your_serper_key

# Notifications (optional)
GMAIL_ADDRESS=your_email@gmail.com
GMAIL_APP_PASSWORD=your_app_password
TELEGRAM_BOT_TOKEN=your_telegram_bot_token
```

Never commit `.env`. It is ignored by `.gitignore`.

### 3. Configure notification recipients

The knowledge base, databases, and indexes are **not included** in this repository, and neither is the recipients list. Configure recipients in one of two ways:

**Option A: local file.** Copy the example and edit it with your own values:

```bash
cp data/recipients.example.json data/recipients.json
```

```json
{
  "emails": ["your_email@example.com"],
  "whatsapp": [],
  "telegram": ["123456789"],
  "callmebot": [
    {"phone": "5511999999999", "apikey": "your_callmebot_apikey"}
  ]
}
```

`data/recipients.json` is ignored by `.gitignore`.

**Option B: environment variables (useful in GitHub Actions).** Any channel left empty in the file (or if the file is missing) is filled from:

| Variable | Purpose |
|----------|---------|
| `RECIPIENT_EMAILS` | Comma-separated email addresses |
| `TELEGRAM_CHAT_ID` | Comma-separated Telegram chat IDs |
| `CALLMEBOT_PHONE` | WhatsApp number with country code, digits only |
| `CALLMEBOT_APIKEY` | CallMeBot API key for that number |

### 4. Build the knowledge base and FAISS index

The Fundep Score engine needs a local knowledge base built from public Fundep/MOVER pages and documents:

```bash
# Search, scrape, chunk, embed, and index public Fundep/MOVER content
python cli.py fundep --ingest

# Sync currently open public calls from the MOVER portal
python cli.py fundep --sync
python cli.py fundep --calls

# Show storage statistics
python cli.py fundep --stats
```

This creates `db/fundep.db`, `db/knowledge_base.faiss`, and `db/knowledge_base_metadata.json` locally. These generated files are gitignored.

> Note: `python cli.py fundep --build-index` currently references a `KBIndexer` class that is not part of the codebase. Use `--ingest` to build the index.

### 5. Run

```bash
# MOVER monitoring
python cli.py mover                    # Smart news search (default)
python cli.py mover --bootstrap        # Full historical scrape (first run)
python cli.py mover --days 7           # Search last 7 days
python cli.py mover --no-notify        # Skip notifications

# Fundep Score ideation
python cli.py fundep --analyze         # Interactive proposal analysis
python cli.py fundep --score proposal.txt --call-id CALL_ID
```

Streamlit UI:

```bash
streamlit run app.py
```

Then open http://localhost:8501.

## Cloud Deployment

### GitHub Actions

[`.github/workflows/mover-agent.yml`](.github/workflows/mover-agent.yml) runs the MOVER monitoring agent on weekdays at 12:00 UTC (09:00 BRT), and can be started manually with `workflow_dispatch`.

Add these repository secrets under Settings -> Secrets and variables -> Actions:

| Secret | Description |
|--------|-------------|
| `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GOOGLE_API_KEY` | LLM providers |
| `TAVILY_API_KEY`, `FIRECRAWL_API_KEY`, `SERPER_API_KEY` | Search APIs |
| `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD` | Email notifications |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Telegram notifications |
| `CALLMEBOT_PHONE`, `CALLMEBOT_APIKEY` | WhatsApp notifications via CallMeBot |
| `RECIPIENT_EMAILS` | Comma-separated email recipients (optional) |

### Streamlit Community Cloud

1. Push to GitHub
2. Go to https://share.streamlit.io
3. Connect your repository and set `app.py` as the main file
4. Add secrets in the Streamlit dashboard

## Project Structure

```
ai-fundep-agent/
├── .github/workflows/
│   └── mover-agent.yml     # Weekday MOVER monitoring
├── src/
│   ├── fundep/             # Fundep Score Ideation modules
│   │   ├── agents/         # LangGraph agents
│   │   ├── chunking/       # Text chunking
│   │   ├── config/         # Settings and prompts
│   │   ├── embeddings/     # Embedding generation
│   │   ├── integration/    # MOVER sync
│   │   ├── parser/         # PDF/Markdown parsing
│   │   ├── reports/        # PDF/DOCX generation
│   │   ├── scoring/        # Score calculation
│   │   ├── storage/        # Database, FAISS, data manager
│   │   └── tools/          # Scraping tools
│   ├── mover/              # MOVER Agent modules
│   │   ├── agents/         # LangGraph pipeline
│   │   ├── config/         # Settings
│   │   ├── notifications/  # Email, Telegram, WhatsApp
│   │   ├── storage/        # SQLite database
│   │   └── tools/          # Search and scraping
│   └── shared/             # Shared LLM and settings modules
├── data/                   # recipients.example.json (copy to recipients.json)
├── db/                     # Generated databases and FAISS index (gitignored)
├── docs/                   # Technical documentation (Portuguese)
├── eval/                   # Evaluation protocol, prompts, and scripts
├── tests/                  # Unit tests
├── app.py                  # Streamlit web interface
├── cli.py                  # Unified CLI
├── requirements.txt        # Python dependencies
└── pyproject.toml          # Project metadata
```

## Scoring System

| Component | Max Points | Description |
|-----------|------------|-------------|
| **A. Call Alignment** | 35 | Semantic similarity between the proposal and the call's thematic areas |
| **B1. Structural Conformity** | 15 | Presence of the sections expected in a proposal |
| **B2. Innovation / Originality** | 25 | LLM assessment against previously approved projects |

The weighted quality components total 75 points, then scale to 100. The default quality threshold is 80. A proposal meets the agent's screening requirements when it reaches the threshold and every mandatory criterion is met.

Each mandatory check carries the call citation, the clause text, and the evidence or the reason it needs review. Any confirmed failure makes the proposal ineligible. A missing checklist or unresolved criterion sends it to human review. See the [eligibility configuration and reviewer workflow](docs/DOCUMENTACAO_AVALIADOR_REVISOR_FUNDEP.md#34-elegibilidade-e-revisão-humana) to set up a checklist for a specific call.


The [Fundep MVI 01/2026 stage-two checklist](docs/FUNDEP_MVI_01_2026_ETAPA_2.md) is available in the proposal analyzer and CLI.

## Evaluation

The `eval/` directory contains the evaluation protocol: two prompts written from a non-specialist applicant's perspective (Prompt A targets a novel theme, Prompt B a theme already covered by approved projects), participant instructions, and the batch scoring and summary scripts. Participant submissions and scored outputs are not included in this repository.

Run the proposal scoring regressions with `python -m pytest tests/test_proposal_scoring.py`. The test uses the same synthetic quality score of 100/100 across four gate outcomes. Only the proposal with all mandatory requirements met passes. An unsigned attachment, an unresolved attachment, and a request over the ceiling each block it.

### Shared `design-ai-evals` harness

Fundep consumes the packaged [`design-ai-evals`](https://github.com/barreag/design-ai-evals-skill) toolkit directly (no vendored grader copies) to validate its evaluation contract, diagnose gate bypasses as structural failures, catch regressions during grouped search, promote the gated + HITL policy on a one-time blind test, and fit runtime human-review thresholds:

```bash
evaldesign validate --spec eval/fundep_eval_spec.json
python eval/run_evaldesign_harness.py
python -m pytest tests/test_evaldesign_integration.py
```

The harness evaluates `src.scoring.eligibility.avaliar_elegibilidade` directly across synthetic multi-call groups: lowering the aggregate threshold (`c1`) is rejected by screening, a budget-gate-only partial fix (`c2`) is rejected by the `escaped_ineligible_approval` guardrail because unresolved proposals are still auto-approved, and the full eligibility-gate + human-review policy (`c3`) passes selection and the one-time blind test with zero escaped ineligible approvals.


## Schedule

| Agent | BRT Time | UTC Time | Days | Description |
|-------|----------|----------|------|-------------|
| MOVER monitoring | 09:00 | 12:00 | Mon-Fri | News search + notifications |

## License

MIT License. See [LICENSE](LICENSE).

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes
4. Push to the branch
5. Open a Pull Request
