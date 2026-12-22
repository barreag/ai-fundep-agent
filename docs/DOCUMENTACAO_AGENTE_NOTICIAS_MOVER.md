# 📰 Documentação do Agente de Notícias MOVER

## Trabalho Final MBI - Business Intelligence com IA

---

## 1. Visão Geral

O **Agente de Notícias MOVER** é um sistema autônomo de monitoramento que coleta, analisa e distribui informações sobre oportunidades de financiamento do programa **MOVER (Mobilidade Verde e Inovação)** da Fundep/UFMG.

### 1.1 Objetivo

Automatizar o monitoramento diário de editais e chamadas públicas da Fundep, identificando oportunidades relevantes para projetos de inovação no setor automotivo, com notificação multicanal (e-mail, Telegram, WhatsApp).

### 1.2 Problema Resolvido

- Monitoramento manual de editais é trabalhoso e propenso a perdas de prazo
- Informações dispersas em múltiplas fontes (sites, PDFs, redes sociais)
- Necessidade de filtrar conteúdo relevante entre muito ruído
- Duplicação de esforço para acompanhar atualizações

---

## 2. Arquitetura do Sistema

### 2.1 Diagrama de Fluxo (Smart Pipeline)

```
┌─────────────────┐
│   NEWS SEARCH   │ ← Busca em múltiplas fontes (DDG, Tavily, Serper)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  DEDUPLICAÇÃO   │ ← Filtra notícias já enviadas (últimos 30 dias)
└────────┬────────┘
         │
         ▼
    ┌────────────┐     SIM
    │ Chamada    ├──────────────────┐
    │ Pública?   │                  │
    └────┬───────┘                  │
         │ NÃO                      ▼
         │              ┌───────────────────┐
         │              │   DEEP SCRAPE     │ ← Firecrawl Agent (URLs específicas)
         │              └─────────┬─────────┘
         │                        │
         ▼                        ▼
┌─────────────────────────────────────────┐
│              REPORT NODE                │ ← LLM gera relatório estruturado
└────────────────────┬────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────┐
│              NOTIFY NODE                │ ← E-mail, Telegram, WhatsApp
└─────────────────────────────────────────┘
```

### 2.2 Tecnologias Utilizadas

| Componente               | Tecnologia                               | Propósito                                     |
| ------------------------ | ---------------------------------------- | ---------------------------------------------- |
| **Orquestração** | LangGraph                                | Gerenciamento de fluxo de trabalho com estados |
| **LLM Principal**  | Groq (llama-3.3-70b-versatile)           | Análise e geração de relatórios            |
| **LLM Fallback 1** | OpenRouter (llama-3.3-70b-instruct:free) | Backup se Groq falhar                          |
| **LLM Fallback 2** | Google Gemini (gemini-2.5-flash)         | Último fallback                               |
| **Busca**          | DuckDuckGo, Tavily, Serper               | Busca de notícias multifontes                 |
| **Scraping**       | Firecrawl Agent                          | Extração de dados de URLs específicas       |
| **Banco de Dados** | SQLite                                   | Persistência de chamadas e histórico         |
| **Notificações** | Gmail SMTP, Telegram Bot, CallMeBot      | Distribuição multicanal                      |
| **CI/CD**          | GitHub Actions                           | Execução automatizada (Mon-Fri 08:45 BRT)    |

---

## 3. Componentes Detalhados

### 3.1 Node 1: News Search (`news_search_node`)

**Arquivo:** `src/mover/agents/nodes.py`

```python
async def news_search_node(state: MoverState) -> dict[str, Any]:
    """Search for MOVER news across multiple sources."""
```

**Funcionalidades:**

- Busca em múltiplas APIs de busca simultaneamente
- Filtra por período configurável (padrão: últimos 3 dias via CLI)
- Identifica automaticamente notícias sobre chamadas públicas
- Remove duplicatas contra histórico de 30 dias (tabela `sent_news`)

**APIs de Busca Utilizadas:**

| API        | Tipo       | Limite Free | Uso               |
| ---------- | ---------- | ----------- | ----------------- |
| DuckDuckGo | Gratuita   | Ilimitado   | Busca primária   |
| Tavily     | AI-powered | 1000/mês   | Busca semântica  |
| Serper     | Google API | 2500/mês   | Resultados Google |

**Classe Principal:** `NewsSearcher` em `src/mover/tools/news_search.py`

**Queries de Busca:**

```python
SEARCH_QUERIES = [
    "Fundep MOVER chamada pública 2026",
    "Fundep edital mobilidade verde 2026",
    "MOVER Mobilidade Verde Inovação 2026",
    "Fundep programa MOVER janeiro 2026",
    "Fundep Linha IV V VI MOVER 2026",
]
```

**Keywords para Detectar Chamadas Públicas:**

```python
PUBLIC_CALL_KEYWORDS = [
    "chamada pública",
    "edital aberto",
    "inscrições abertas",
    "nova chamada",
    "lançamento de edital",
    "chamada de projetos",
    "seleção de propostas",
    "prazo de submissão",
    "financiamento disponível",
    "28 de janeiro",  # Deadline atual
    "prazo até",
]
```

### 3.2 Sistema de Deduplicação

**Arquivo:** `src/mover/storage/repository.py`

Para evitar que o usuário receba a mesma notícia múltiplas vezes, o sistema utiliza a classe `SentNewsRepository`:

```python
class SentNewsRepository:
    """Repository for tracking sent news to avoid duplicates."""
  
    async def filter_new_news(self, news_items: list[dict], days_back: int = 30):
        """Filter out news already sent in the last N days."""
    
    async def mark_news_as_sent(self, news_items: list[dict], report_date: str):
        """Mark news items as sent after successful notification."""
```

**Modelo de Dados:** `NewsItem` em `src/mover/tools/news_search.py`

```python
@dataclass
class NewsItem:
    """Standardized news item from any source."""
    title: str
    url: str
    snippet: str
    source: str  # ddg, tavily, serper, firecrawl
    published_date: Optional[str] = None
    relevance_score: Optional[float] = None
    is_recent: bool = True  # Flag to indicate if within date range
```

**Lógica de Funcionamento:**

1. Gera hash único para cada notícia (baseado na URL)
2. Compara contra tabela `sent_news` dos últimos 30 dias
3. Retorna apenas notícias novas para processamento
4. Após notificação bem-sucedida, marca notícias como enviadas

### 3.3 Node 2: Deep Scrape (`deep_scrape_node`)

**Arquivo:** `src/mover/agents/nodes.py`

**Ativação Condicional:** Só executa se `has_public_call_news == True`

```python
async def deep_scrape_node(state: MoverState) -> dict[str, Any]:
    """Deep scrape SPECIFIC URLs for public call details."""
```

**Funcionalidades:**

- Extrai URLs específicas dos resultados de busca (economia de quota)
- Usa Firecrawl Agent apenas para URLs contendo "fundep"
- Baixa PDFs de editais automaticamente via `PDFDownloader`
- Extrai dados estruturados (prazo, valor, elegibilidade)

**Ferramentas Utilizadas:**

| Ferramenta       | Arquivo                              | Função                              |
| ---------------- | ------------------------------------ | ----------------------------------- |
| `scrape_specific_urls` | `src/mover/tools/firecrawl_agent.py` | Scraping com Firecrawl           |
| `PDFDownloader`  | `src/mover/tools/pdf_downloader.py`  | Download de PDFs de editais       |

**Otimização de Quota:**

```python
# Firecrawl Agent tem limite de 5 runs/dia no plano free
# Scrape APENAS URLs encontradas na busca que contêm "fundep"
urls_to_scrape = [url for url in public_call_news if "fundep" in url.lower()]
public_calls = await scrape_specific_urls(urls_to_scrape)
```

### 3.4 Node 3: Report Generation (`report_node`)

**Arquivo:** `src/mover/agents/nodes.py`

```python
async def report_node(state: MoverState) -> dict[str, Any]:
    """Generate report using LLM."""
```

**Cadeia de Fallback LLM:**

```
Groq (llama-3.3-70b-versatile) → OpenRouter (llama-3.3-70b-instruct:free) → Gemini (2.5-flash)
```

**Prompts Configurados:** `src/mover/config/prompts.py`

- `REPORT_SYSTEM_PROMPT`: Define o papel do assistente como especialista em MOVER
- `REPORT_USER_PROMPT`: Template para geração do relatório

**Estrutura do Relatório:**

1. **Destaques principais** - Notícias mais relevantes encontradas
2. **Oportunidades de financiamento** - Editais e chamadas públicas identificados
3. **Alertas de prazo** - Deadlines próximos (destacados com ⏰)
4. **Recomendações** - Próximos passos sugeridos

**Fallback sem LLM:** Se todas as APIs falharem, utiliza `_create_fallback_report()`:

```python
def _create_fallback_report(calls: list[PublicCall]) -> str:
    """Create a simple fallback report without LLM."""
    # Gera relatório básico com lista de itens identificados
```

### 3.5 Node 4: Notifications (`notify_node`)

**Arquivo:** `src/mover/agents/nodes.py`

**Canais Configurados:**

| Canal              | Tecnologia    | Arquivo                                |
| ------------------ | ------------- | -------------------------------------- |
| **E-mail**   | Gmail SMTP    | `src/mover/notifications/email.py`   |
| **Telegram** | Bot API       | `src/mover/notifications/telegram.py` |
| **WhatsApp** | CallMeBot API | `src/mover/notifications/callmebot.py` |

**Classe Orquestradora:** `Notifier` em `src/mover/notifications/notifier.py`

**Recipientes:** Configurados em `data/recipients.json`

**Nota:** Twilio não funciona para números brasileiros (erro 63058), por isso usamos CallMeBot.

**Versão Condensada para WhatsApp/Telegram:**

```python
def _create_whatsapp_condensed_report(news_items: list[dict], full_report: str) -> str:
    """Create a condensed version for WhatsApp (~1500 chars max)."""
    # Extrai oportunidades-chave com prazos
    # Formato otimizado para leitura em dispositivos móveis
```

**Fluxo de Notificação:**

1. Verifica se há conteúdo para notificar
2. Prepara anexos PDF (se disponíveis)
3. Envia e-mail com relatório completo + PDFs
4. Envia versão condensada para Telegram
5. Envia versão condensada para WhatsApp (CallMeBot)

---

## 4. Pipeline LangGraph

### 4.1 Arquitetura de Pipelines

**Arquivo:** `src/mover/agents/graph.py`

O sistema oferece **dois modos de pipeline**:

#### 4.1.1 Smart Pipeline (Padrão)

```python
def create_smart_pipeline_graph(checkpointer: Optional[MemorySaver] = None) -> StateGraph:
    """Create the SMART MOVER monitoring pipeline graph.
    
    Economiza créditos de API ao:
    1. Usar fontes gratuitas/baratas para busca diária
    2. Acionar Firecrawl Agent apenas quando chamada pública é detectada
    """
```

**Fluxo:**
```
News Search → [if public_call_news] → Deep Scrape → Report → Notify
            → [else] → Report → Notify
```

#### 4.1.2 Legacy Pipeline (Bootstrap/Firecrawl-only)

```python
def create_mover_graph(checkpointer: Optional[MemorySaver] = None) -> StateGraph:
    """Create the LEGACY MOVER monitoring pipeline graph.
    
    Usado para modo bootstrap (full Firecrawl scraping).
    """
```

**Fluxo:**
```
Agent (full Firecrawl) → Report → Notify
```

### 4.2 Função de Roteamento Condicional

```python
def should_deep_scrape(state: MoverState) -> str:
    """Decide whether to deep scrape or skip to report."""
    if state.get("has_public_call_news", False):
        return "deep_scrape"
    return "report"
```

### 4.3 Definição do Grafo (Smart Pipeline)

```python
from langgraph.graph import StateGraph, START, END

builder = StateGraph(MoverState)

# Adicionar nodes
builder.add_node("news_search", news_search_node)
builder.add_node("deep_scrape", deep_scrape_node)
builder.add_node("report", report_node)
builder.add_node("notify", notify_node)

# Fluxo de edges
builder.add_edge(START, "news_search")
builder.add_conditional_edges("news_search", should_deep_scrape, {
    "deep_scrape": "deep_scrape",
    "report": "report",
})
builder.add_edge("deep_scrape", "report")
builder.add_edge("report", "notify")
builder.add_edge("notify", END)

return builder.compile()
```

### 4.4 Estado do Pipeline

**Arquivo:** `src/mover/agents/state.py`

```python
class MoverState(TypedDict, total=False):
    # Configuração
    days_back: int                    # Dias para buscar (padrão: 3)
    firecrawl_only: bool              # Modo apenas Firecrawl
    notify: bool                      # Enviar notificações
    force_notify: bool                # Forçar notificação mesmo sem novos itens
  
    # Resultados de busca
    news_items: list[dict]            # Notícias encontradas
    public_call_news: list[dict]      # Notícias sobre chamadas públicas
    has_public_call_news: bool        # Flag para acionar deep scrape
  
    # Dados extraídos
    extracted_calls: list[PublicCall] # Chamadas públicas estruturadas
    pdf_files: list[dict]             # PDFs baixados
  
    # Relatórios
    news_report: str                  # Relatório de notícias
    calls_report: str                 # Relatório de chamadas
    report_markdown: str              # Relatório consolidado final
  
    # Controle de execução
    completed_steps: list[str]        # Nodes executados
    agent_errors: list[str]           # Erros durante execução
    notified: bool                    # Notificações enviadas com sucesso
```

---

## 5. Modelo de Dados

### 5.1 Modelo Principal: PublicCall

**Arquivo:** `src/mover/storage/models.py`

```python
class PublicCall(BaseModel):
    """Model for a MOVER public call announcement."""

    id: Optional[str] = Field(None, description="Unique identifier (hash of agency + URL)")
    agency: str = Field(..., description="Agency name (BNDES, FINEP, EMBRAPII, MDIC)")
    title: str = Field(..., description="Title of the public call")
    url: str = Field(..., description="URL to the announcement")
    description: Optional[str] = Field(None, description="Description or summary")
    published_date: Optional[datetime] = Field(None, description="Publication date")
    discovered_at: datetime = Field(default_factory=datetime.utcnow)
    notified_at: Optional[datetime] = Field(None, description="When notification was sent")
    relevance_score: Optional[float] = Field(None, description="Relevance score (0.0-1.0)")
    
    # Extended fields for structured extraction
    deadline: Optional[str] = Field(None, description="Submission deadline")
    funding_amount: Optional[str] = Field(None, description="Total funding available")
    status: Optional[str] = Field(None, description="Status: aberta, encerrada, etc.")
    eligibility: Optional[str] = Field(None, description="Who can apply")
    focus_areas: Optional[str] = Field(None, description="Thematic areas covered")
    source_url: Optional[str] = Field(None, description="URL where this call was discovered")
```

### 5.2 Tabelas SQLite

**Arquivo:** `src/mover/storage/models.py` - função `create_tables()`

```sql
-- Chamadas públicas extraídas
CREATE TABLE IF NOT EXISTS public_calls (
    id TEXT PRIMARY KEY,
    agency TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    description TEXT,
    published_date TEXT,
    discovered_at TEXT NOT NULL,
    notified_at TEXT,
    relevance_score REAL,
    deadline TEXT,
    funding_amount TEXT,
    status TEXT,
    eligibility TEXT,
    focus_areas TEXT,
    source_url TEXT,
    UNIQUE(agency, url)
);

-- Histórico de notícias enviadas (deduplicação)
CREATE TABLE IF NOT EXISTS sent_news (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    snippet TEXT,
    source TEXT,
    sent_at TEXT NOT NULL,
    report_date TEXT NOT NULL
);

-- Histórico de relatórios gerados
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_date TEXT NOT NULL,
    report_type TEXT NOT NULL,    -- 'daily', 'weekly', 'alert'
    news_count INTEGER DEFAULT 0,
    calls_count INTEGER DEFAULT 0,
    report_markdown TEXT,
    email_sent INTEGER DEFAULT 0,
    telegram_sent INTEGER DEFAULT 0,
    whatsapp_sent INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);
```

---

## 6. Automação (GitHub Actions)

### 6.1 Workflow Configurado

**Arquivo:** `.github/workflows/mover-agent.yml`

```yaml
name: MOVER News Monitoring

on:
  schedule:
    # Run at 12:00 UTC = 09:00 BRT (Brasília Time, UTC-3) on weekdays
    - cron: '0 12 * * 1-5'
    # Backup time in case of delays
    - cron: '30 12 * * 1-5'
  workflow_dispatch:
    inputs:
      days:
        description: 'Days to look back'
        required: false
        default: '3'
      notify:
        description: 'Send notifications'
        required: false
        default: 'true'
        type: choice
        options:
          - 'true'
          - 'false'

# Prevent duplicate runs from backup schedule
concurrency:
  group: mover-daily-${{ github.ref }}
  cancel-in-progress: false

jobs:
  monitor:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4
      
      - name: Set up Python 3.11
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
          cache: 'pip'
      
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
      
      - name: Install Playwright browsers
        run: |
          playwright install chromium
          playwright install-deps chromium
      
      - name: Run MOVER agent
        env:
          # LLM Providers (Groq preferred, OpenRouter fallback, Gemini backup)
          GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}
          OPENROUTER_API_KEY: ${{ secrets.OPENROUTER_API_KEY }}
          GOOGLE_API_KEY: ${{ secrets.GOOGLE_API_KEY }}
          # Search APIs
          TAVILY_API_KEY: ${{ secrets.TAVILY_API_KEY }}
          FIRECRAWL_API_KEY: ${{ secrets.FIRECRAWL_API_KEY }}
          SERPER_API_KEY: ${{ secrets.SERPER_API_KEY }}
          # Notifications
          GMAIL_ADDRESS: ${{ secrets.GMAIL_ADDRESS }}
          GMAIL_APP_PASSWORD: ${{ secrets.GMAIL_APP_PASSWORD }}
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
          CALLMEBOT_PHONE: ${{ secrets.CALLMEBOT_PHONE }}
          CALLMEBOT_APIKEY: ${{ secrets.CALLMEBOT_APIKEY }}
        run: |
          DAYS="${{ github.event.inputs.days || '3' }}"
          NOTIFY="${{ github.event.inputs.notify || 'true' }}"
          
          # Smart pipeline: free search (DDG, Tavily, Serper) 
          # + Firecrawl Agent only for specific URLs found
          if [ "$NOTIFY" = "false" ]; then
            python cli.py mover --days "$DAYS" --no-notify
          else
            python cli.py mover --days "$DAYS"
          fi
      
      - name: Upload logs as artifact
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: mover-logs-${{ github.run_number }}
          path: logs/
          retention-days: 7
```

---

## 7. Interface de Linha de Comando (CLI)

### 7.1 Comandos Disponíveis

**Arquivo:** `cli.py`

```bash
# MOVER Monitoring Agent - Comandos básicos
python cli.py mover                    # Smart news search (padrão)
python cli.py mover --bootstrap        # Full historical scrape (90d news)
python cli.py mover --days 7           # Search last 7 days
python cli.py mover --no-notify        # Skip notifications

# Modos de execução
python cli.py mover --firecrawl-only   # Usa APENAS Firecrawl Agent (1 run/dia)
python cli.py mover --legacy           # Pipeline legado (full Firecrawl)
python cli.py mover --checkpoint       # Habilita checkpointing LangGraph

# Opções combinadas
python cli.py mover --days 5 --force   # Força notificação mesmo sem novos itens
```

### 7.2 Parâmetros CLI

| Parâmetro           | Tipo    | Padrão | Descrição                                    |
| ------------------- | ------- | ------ | -------------------------------------------- |
| `--days`            | int     | 3      | Dias para buscar (incremental)              |
| `--bootstrap`       | flag    | False  | Modo bootstrap: 90d news, 180d public calls |
| `--legacy`          | flag    | False  | Usa pipeline legado (full Firecrawl)        |
| `--firecrawl-only`  | flag    | False  | Usa APENAS Firecrawl Agent                  |
| `--no-notify`       | flag    | False  | Pula envio de notificações                  |
| `--force`           | flag    | False  | Força notificações mesmo sem novos itens    |
| `--checkpoint`      | flag    | False  | Habilita checkpointing do LangGraph         |

---

## 8. Fluxo de Execução

### 8.1 Execução Típica (Smart Pipeline)

1. **09:00 BRT** - GitHub Actions dispara workflow
2. **News Search** - Busca em DDG, Tavily, Serper (~5-10s)
3. **Deduplicação** - Filtra contra histórico de 30 dias (~1s)
4. **Decisão Condicional** - Se `has_public_call_news == True` → Deep Scrape
5. **Deep Scrape** - Firecrawl extrai detalhes + PDFs (~30-60s)
6. **Report** - LLM (Groq/OpenRouter/Gemini) gera relatório (~10-20s)
7. **Notify** - Envia e-mail, Telegram, WhatsApp (~5s)
8. **Fim** - Total: ~1-2 minutos

### 8.2 Tratamento de Erros

- **LLM quota excedida:** Fallback automático (Groq → OpenRouter → Gemini → Fallback local)
- **API de busca falha:** Continua com outras APIs disponíveis
- **Firecrawl indisponível:** Pula deep scrape, gera relatório com dados básicos
- **Notificação falha:** Tenta outros canais, registra erro em `agent_errors`

---

## 9. Configuração de Ambiente

### 9.1 Variáveis de Ambiente Necessárias

```bash
# LLMs (pelo menos uma obrigatória)
GROQ_API_KEY=gsk_...                     # Groq (preferido)
OPENROUTER_API_KEY=sk-or-v1-...          # OpenRouter (fallback)
GOOGLE_API_KEY=AI...                     # Google Gemini (backup)

# APIs de Busca
TAVILY_API_KEY=tvly-...
SERPER_API_KEY=...
FIRECRAWL_API_KEY=fc-...

# Notificações - Email
GMAIL_ADDRESS=seu_email@gmail.com
GMAIL_APP_PASSWORD=app_password_16_chars

# Notificações - Telegram
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHAT_ID=123456789

# Notificações - WhatsApp (CallMeBot - funciona no Brasil)
CALLMEBOT_PHONE=5511999999999
CALLMEBOT_APIKEY=123456
```

---

## 10. Métricas e Monitoramento

### 10.1 Logs Estruturados

O sistema utiliza logging padrão Python com prints estruturados:

```python
print("=" * 60)
print("📰 NEWS SEARCH NODE: Searching for MOVER news...")
print("=" * 60)
print(f"   📊 Total news found: {len(all_news)}")
print(f"   📊 Public call news: {len(public_call_news)}")
print(f"   📊 After dedup: {len(filtered_news)}")
```

### 10.2 Métricas Rastreadas

- Quantidade de notícias encontradas por fonte (DDG, Tavily, Serper)
- Taxa de deduplicação (notícias novas vs. já enviadas)
- Tempo de execução por node
- Erros por componente (salvo em `agent_errors`)
- Taxa de sucesso de notificações por canal
- PDFs baixados por execução

---

## 11. Estrutura de Diretórios do Módulo

```
src/mover/
├── __init__.py
├── agents/
│   ├── __init__.py
│   ├── graph.py          # Definição do LangGraph (Smart + Legacy)
│   ├── nodes.py          # Funções dos nodes do pipeline
│   └── state.py          # MoverState TypedDict
├── config/
│   ├── __init__.py
│   ├── settings.py       # Configurações do módulo
│   └── prompts.py        # System/User prompts para LLM
├── notifications/
│   ├── __init__.py
│   ├── callmebot.py      # WhatsApp via CallMeBot
│   ├── email.py          # Gmail SMTP
│   ├── notifier.py       # Orquestrador de notificações
│   ├── telegram.py       # Telegram Bot API
│   └── whatsapp.py       # Twilio (deprecated no Brasil)
├── storage/
│   ├── __init__.py
│   ├── database.py       # Conexão SQLite
│   ├── models.py         # PublicCall, create_tables()
│   └── repository.py     # CRUD para public_calls, sent_news
├── tools/
│   ├── __init__.py
│   ├── firecrawl_agent.py  # Integração Firecrawl
│   ├── news_search.py      # NewsSearcher (DDG, Tavily, Serper)
│   └── pdf_downloader.py   # Download de PDFs de editais
└── utils/
    └── __init__.py
```

---

## 12. Limitações e Melhorias Futuras

### 12.1 Limitações Atuais

1. **Firecrawl quota:** 5 agent runs/dia no plano free
2. **Gemini quota:** 15 RPM, 1,500 RPD
3. **CallMeBot:** Apenas texto, sem anexos PDF
4. **Twilio WhatsApp:** Não funciona no Brasil (erro 63058)
5. **Parsing de datas:** Depende do formato do site fonte

### 12.2 Roadmap de Melhorias

- [ ] Adicionar suporte a mais sites de fomento (FAPESP, CNPq, FINEP)
- [ ] Implementar RAG para análise histórica de editais
- [ ] Dashboard web para visualização de métricas
- [ ] Alertas personalizados por área temática
- [ ] Integração com calendário (Google Calendar)
- [ ] Webhooks para integração com sistemas internos

---

## 13. Referências

- [LangGraph Documentation](https://langchain-ai.github.io/langgraph/)
- [Firecrawl Documentation](https://docs.firecrawl.dev/)
- [Groq API](https://console.groq.com/)
- [OpenRouter API](https://openrouter.ai/)
- [Tavily Search API](https://tavily.com/)
- [Serper API](https://serper.dev/)
- [CallMeBot WhatsApp API](https://www.callmebot.com/blog/free-api-whatsapp-messages/)
- [Fundep MOVER](https://mover.fundep.ufmg.br/)

---

**Última atualização:** Janeiro 2026
