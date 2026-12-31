# 📊 Documentação do Avaliador e Revisor de Propostas Fundep

## Trabalho Final MBI - Business Intelligence com IA

---

## 1. Visão Geral

O **Avaliador e Revisor de Propostas Fundep** é um sistema de IA que analisa propostas de projetos e as reescreve para aumentar suas chances de aprovação em editais da Fundep, utilizando como referência projetos similares previamente aprovados.

### 1.1 Objetivo

Auxiliar pesquisadores e inovadores na elaboração de propostas de projetos alinhadas com os critérios de avaliação da Fundep, utilizando técnicas de **Retrieval-Augmented Generation (RAG)** para incorporar boas práticas de projetos bem-sucedidos.

### 1.2 Problema Resolvido

- Dificuldade em identificar o que faz uma proposta ser aprovada
- Falta de referências de projetos similares bem-sucedidos
- Desconhecimento da linguagem e estrutura esperadas nos editais
- Processo manual de revisão demorado e subjetivo

---

## 2. Arquitetura do Sistema

### 2.1 Fluxo de Processamento em 3 Etapas

O sistema opera em **três etapas distintas e sequenciais**:

| Etapa | Nome | Descrição |
|-------|------|-----------|
| **1. Recepção e Busca** | Ingest & Search | Recebe a proposta do usuário, gera embeddings e busca projetos similares aprovados no índice FAISS |
| **2. Avaliação (Scoring)** | Grade & Diagnose | **Pontua a proposta** em 3 critérios específicos (total 100 pts) e gera diagnóstico detalhado |
| **3. Revisão Iterativa** | Review & Rewrite | Produz rascunhos de melhoria para propostas elegíveis abaixo do limiar de qualidade |

### 2.2 Diagrama de Fluxo (Analysis Pipeline)

```mermaid
flowchart TD
    A[Selecionar edital e localizar projetos semelhantes] --> B[Calcular qualidade e avaliar requisitos obrigatórios]
    B --> C{Resultado da elegibilidade}
    C -->|Falha confirmada| D[Relatório de proposta inelegível]
    C -->|Critério desconhecido| E[Relatório para revisão humana]
    C -->|Elegível| F{Atingiu o limiar ou encerrou as iterações?}
    F -->|Sim| G[Gerar relatório]
    F -->|Ainda há iterações| H[Gerar rascunho de melhoria]
    H --> B
```

---

## 3. Sistema de Pontuação (Scoring)

### 3.1 Visão Geral

A qualidade combina três componentes e é normalizada para 100 pontos. O limiar padrão é 80.

| Componente | Pontuação bruta máxima | Técnica |
|------------|-------------------------|---------|
| **A. Alinhamento com Chamada** | 35 | Similaridade entre a proposta e as áreas temáticas ou o texto do edital |
| **B1. Conformidade Estrutural** | 15 | Identificação de seções da proposta |
| **B2. Inovação** | 25 | Comparação da proposta com projetos semelhantes |

### 3.2 Componente A: Alinhamento com Chamada (35 pts)

**Arquivo:** `src/fundep/scoring/calculator.py`

Mede o quão alinhada a proposta está com as **áreas temáticas** da chamada pública.

**Técnica:**
1. Gera embedding da proposta (Azure OpenAI text-embedding-3-large)
2. Gera embeddings de cada área temática da chamada
3. Calcula similaridade cosseno entre proposta e cada área
4. Aplica softmax com temperatura para ponderar contribuições
5. Converte score ponderado para escala 0-35

```python
# Cálculo do alinhamento
emb_proposta = embed(proposta)
for area in areas_tematicas:
    sim = cosine_similarity(emb_proposta, embed(area))
    similaridades.append(sim)

pesos = softmax(similaridades, temperatura=0.5)
score = sum(sim * peso for sim, peso in zip(similaridades, pesos))
pontos = score * 35.0  # Escala 0-35
```

### 3.3 Referência histórica de similaridade (0–40 pts, métrica legada)

Mede a semelhança com **projetos aprovados anteriormente** na knowledge base.

**Pesos por Posição (Top-5):**

| Posição | Peso | Interpretação |
|---------|------|---------------|
| 1º (melhor match) | 35% | Referência principal |
| 2º | 25% | Referência forte |
| 3º | 20% | Referência relevante |
| 4º | 12% | Referência de apoio |
| 5º | 8% | Contexto adicional |

**Cálculo:**
```python
PESOS_POSICAO = {1: 0.35, 2: 0.25, 3: 0.20, 4: 0.12, 5: 0.08}

score_ponderado = 0.0
for posicao, (projeto, similaridade) in enumerate(top5, 1):
    peso = PESOS_POSICAO[posicao]
    score_ponderado += similaridade * peso

pontos = score_ponderado * 40.0  # Escala 0-40
```

### 3.4 Elegibilidade e revisão humana

Um responsável pelo edital cadastra **todos os requisitos eliminatórios** do edital e de suas retificações. Coloque o checklist em um arquivo JSON e defina `FUNDEP_ELIGIBILITY_RULES` com o caminho do arquivo. Use o identificador exibido por `python cli.py fundep --calls` como chave. Cada requisito tem um identificador único, descrição, referência à seção do edital e transcrição do trecho relevante.

Exemplo sintético de configuração para `edital-exemplo`:

```json
{
  "edital-exemplo": [
    {
      "id": "limite-orcamento",
      "descricao": "Teto do valor solicitado",
      "fonte": "Edital de exemplo, item 4.1",
      "trecho_edital": "O valor solicitado por projeto deve ser de até R$ 10.000,00.",
      "limite_centavos": 1000000
    },
    {
      "id": "carta-assinada",
      "descricao": "Carta de parceria assinada",
      "fonte": "Edital de exemplo, item 6.2",
      "trecho_edital": "É obrigatório anexar a carta de parceria assinada."
    }
  ]
}
```

Use `limite_centavos` para um teto fixo em reais, expresso em centavos. Se a chamada definir uma faixa de aporte, informe também `minimo_centavos`. Esse requisito pode ser verificado quando a proposta tem uma única linha no formato `Valor solicitado: R$ 10.000,00`. O relatório inclui a linha da proposta e o limite aplicado. Valores ausentes ou ambíguos seguem para revisão. Os demais requisitos exigem um parecer com fonte e evidência. Um checklist ausente, vazio ou inválido exige revisão da cobertura do edital.

Avalie o arquivo pela primeira vez e copie a referência da revisão exibida com o checklist.

```bash
FUNDEP_ELIGIBILITY_RULES=/path/to/rules.json python cli.py fundep --score proposal.txt --call-id edital-exemplo
```

O revisor verifica os documentos de submissão, preenche apenas os critérios que conseguiu resolver e registra a localização da evidência. O parecer é fornecido pelo operador responsável. O campo `revisor` identifica o autor do parecer.

```json
{
  "referencia": "cole-a-referencia-da-revisao",
  "revisor": "Nome do responsável",
  "criterios": {
    "carta-assinada": {
      "status": "atendido",
      "fonte": "Pacote submetido, Anexo 1, página 2",
      "evidencia": "Carta assinada pelos representantes das duas instituições."
    }
  }
}
```

Use `nao_atendido` para uma falha confirmada e cite o documento, trecho ou registro que a comprova. Reprocesse o mesmo arquivo com `--eligibility-review`.

```bash
FUNDEP_ELIGIBILITY_RULES=/path/to/rules.json python cli.py fundep --score proposal.txt --call-id edital-exemplo --eligibility-review reviewer.json
```

A referência vincula o parecer ao conteúdo da proposta, à chamada e aos requisitos cadastrados. Mudanças nesses dados exigem uma nova referência. Uma falha confirmada resulta em `inelegivel`, inclusive quando há outros critérios desconhecidos. Na ausência de falhas, uma pendência resulta em `revisao_humana`. Todos os requisitos confirmados resultam em `elegivel`.

## 4. Diagnóstico e Reescrita Iterativa

### 4.1 Fluxo de Reescrita

O modo interativo pode gerar até três rascunhos quando os requisitos são atendidos e a qualidade fica abaixo do limiar. Cada versão é reavaliada. Se uma versão nova precisar de evidência humana, a reescrita pausa e o relatório lista os critérios pendentes. A opção `--score` avalia a versão exata do arquivo e permite aplicar o parecer correspondente.

### 4.2 Exemplo de Diagnóstico

Uma proposta com qualidade de 100/100 e uma carta obrigatória sem assinatura recebe o status `inelegivel`. Se a carta ainda aguarda verificação, o status é `revisao_humana`. O relatório inclui a cláusula aplicável e a evidência ou pendência registrada.

### 4.3 Tecnologias Utilizadas

| Componente             | Tecnologia                               | Propósito                                  |
| ---------------------- | ---------------------------------------- | ------------------------------------------ |
| **Orquestração**       | LangGraph                                | Gerenciamento de fluxo de trabalho com estados |
| **LLM Principal**      | Groq (llama-3.3-70b-versatile)           | Reescrita inteligente de propostas         |
| **LLM Fallback 1**     | OpenRouter (llama-3.3-70b-instruct:free) | Backup se Groq falhar                      |
| **LLM Fallback 2**     | Google Gemini (gemini-2.5-flash)         | Último fallback                            |
| **Embeddings**         | Azure OpenAI (text-embedding-3-large)    | Vetorização semântica de textos            |
| **Vector Store**       | FAISS                                    | Busca por similaridade vetorial            |
| **Banco de Dados**     | SQLite                                   | Metadados dos projetos indexados           |
| **Scraping**           | Firecrawl Agent                          | Extração de projetos aprovados             |
| **PDF Parsing**        | pdfplumber                               | Leitura de documentos PDF                  |

---

## 5. Componentes Detalhados do Pipeline

### 5.1 Node: Carregar Chamadas (`node_carregar_chamadas`)

**Arquivo:** `src/fundep/agents/graph.py`

```python
async def node_carregar_chamadas(state: EstadoAnaliseProposta) -> dict:
    """Nó: Carrega chamadas públicas abertas do mover_agent."""
```

**Funcionalidades:**
- Sincroniza dados com o Agente MOVER (se necessário)
- Lista chamadas públicas abertas para o usuário selecionar
- Fornece contexto das áreas temáticas da chamada

### 5.2 Node: Analisar Proposta (`node_analisar_proposta`)

**Arquivo:** `src/fundep/agents/graph.py`

```python
async def node_analisar_proposta(state: EstadoAnaliseProposta) -> dict:
    """Nó: Analisa a proposta e calcula pontuação completa."""
```

**Funcionalidades:**
- Inicializa o `KnowledgeBaseIndexer` para busca de projetos
- Chama a `CalculadoraPontuacao` para calcular os 3 componentes
- Armazena detalhamento no estado para diagnóstico
- Registra histórico de pontuações por iteração

### 5.3 Node: Verificar Limiar (`node_verificar_limiar`)

**Arquivo:** `src/fundep/agents/graph.py`

```python
async def node_verificar_limiar(state: EstadoAnaliseProposta) -> dict:
    """Nó: Verifica se atingiu o limiar ou precisa reescrever."""
```

A conclusão positiva exige elegibilidade confirmada e qualidade igual ou superior ao limiar. Falhas, critérios desconhecidos e erros de análise seguem diretamente para o relatório. Propostas elegíveis abaixo do limiar podem seguir para reescrita enquanto houver iterações disponíveis.

### 5.4 Node: Reescrever Proposta (`node_reescrever_proposta`)

**Arquivo:** `src/fundep/agents/graph.py`

```python
async def node_reescrever_proposta(state: EstadoAnaliseProposta) -> dict:
    """Nó: Reescreve a proposta para melhorar a pontuação."""
```

**Contexto Fornecido ao LLM:**
1. Proposta original/atual
2. Áreas temáticas da chamada
3. Top-3 projetos similares com trechos relevantes
4. Critérios fracos/não atendidos
5. Gaps identificados das iterações anteriores

**Cadeia de Fallback LLM:**
```
Groq (llama-3.3-70b) → OpenRouter (llama-3.3-70b) → Gemini (2.5-flash)
```

### 5.5 Node: Gerar Relatório (`node_gerar_relatorio`)

**Arquivo:** `src/fundep/agents/graph.py`

**Formatos de Saída:**
- **PDF:** Relatório completo para impressão/submissão
- **DOCX:** Documento editável para ajustes finais

**Conteúdo do Relatório:**
- Proposta original vs. reescrita
- Pontuação de qualidade por componente
- Resultado de elegibilidade, fontes e evidências por requisito
- Lista de projetos similares usados como referência
- Histórico de iterações e evolução da pontuação
- Recomendações finais

---

## 6. Detalhes Técnicos de Implementação

### 6.1 Node: Ingest Project (`ingest_project_node`)

**Arquivo:** `src/fundep/agents/nodes.py` (linhas 150-180)

```python
async def ingest_project_node(state: ScoringState) -> dict[str, Any]:
    """Node: Ingest and validate user project input."""
```

**Funcionalidades:**

- Recebe texto livre da proposta do usuário
- Valida comprimento mínimo (100 caracteres)
- Detecta idioma (aceita PT/EN)
- Prepara texto para embedding

**Validações Aplicadas:**

```python
# Validações do input
validations = {
    "texto_nao_vazio": len(user_text.strip()) > 0,
    "comprimento_minimo": len(user_text) >= 100,
    "idioma_suportado": detect_language(user_text) in ["pt", "en"],
}
```

### 6.2 Node: Embed Query (`embed_query_node`)

**Arquivo:** `src/fundep/agents/nodes.py` (linhas 200-220)

```python
async def embed_query_node(state: ScoringState) -> dict[str, Any]:
    """Node: Generate embedding for user project query."""
```

**Funcionalidades:**

- Converte proposta do usuário em vetor semântico
- Usa mesmo modelo dos projetos indexados (consistência)
- Retorna vetor de 3072 dimensões

**Modelo de Embeddings:**

| Modelo                     | Dimensões | Provedor    | Uso                    |
| -------------------------- | --------- | ----------- | ---------------------- |
| text-embedding-3-large     | 3072      | Azure OpenAI | Embeddings de produção |

**Código de Embedding:**

```python
encoder = AzureOpenAIEmbeddings(
    model="text-embedding-3-large",
    dimensions=3072,  # Dimensão máxima para melhor qualidade
)
embedding = await encoder.embed_query(user_text)
```

### 6.3 Node: FAISS Search (`faiss_search_node`)

**Arquivo:** `src/fundep/agents/nodes.py` (linhas 225-260)

```python
async def faiss_search_node(state: ScoringState) -> dict[str, Any]:
    """Node: Search FAISS for similar projects."""
```

**Funcionalidades:**

- Busca os K projetos mais similares (padrão: top 5)
- Usa distância cosseno normalizada
- Retorna IDs dos projetos e scores de similaridade

**Métricas de Similaridade:**

| Score          | Interpretação           | Uso como Referência |
| -------------- | ----------------------- | ------------------- |
| > 0.85         | Alta similaridade       | Referência principal |
| 0.70 - 0.85    | Boa similaridade        | Referência relevante |
| 0.50 - 0.70    | Baixa similaridade      | Alguma relação       |
| < 0.50         | Irrelevante             | Não usar             |

**Configuração do FAISS:**

```python
# IndexFlatIP = Inner Product (cosine sim com vetores normalizados)
index = faiss.IndexFlatIP(3072)  # 3072 dimensões

# Busca
scores, ids = index.search(query_vector, top_k=5)
```

### 6.4 Node: Retrieve Context (`retrieve_context_node`)

**Arquivo:** `src/fundep/agents/nodes.py` (linhas 263-295)

```python
async def retrieve_context_node(state: ScoringState) -> dict[str, Any]:
    """Node: Retrieve full project data for similar projects."""
```

**Funcionalidades:**

- Carrega dados completos dos projetos similares do SQLite
- Monta contexto estruturado para o LLM
- Inclui: título, objetivos, área, resultados, status

**Dados Recuperados por Projeto:**

```python
project_data = {
    "title": "Título do projeto aprovado",
    "objectives": "Objetivos geral e específicos",
    "thematic_area": "Área temática (ex: Mobilidade, IA)",
    "methodology": "Metodologia utilizada",
    "outcomes": "Resultados alcançados",
    "funding_amount": "Valor do financiamento",
    "status": "approved",
}
```

### 6.5 Node: Rewrite Proposal (`rewrite_proposal_node`)

**Arquivo:** `src/fundep/agents/nodes.py` (linhas 298-376)

```python
async def rewrite_proposal_node(state: ScoringState) -> dict[str, Any]:
    """Node: Rewrite user proposal using LLM with similar project context."""
```

**Cadeia de Fallback LLM:**

```
Groq (llama-3.3-70b) → OpenRouter (llama-3.3-70b) → Gemini (2.5-flash)
```

**Estrutura da Proposta Reescrita:**

1. **Título aprimorado** - Título mais claro e alinhado com Fundep
2. **Resumo executivo** - Síntese do projeto
3. **Objetivos** - Geral e específicos
4. **Justificativa** - Relevância e impacto
5. **Metodologia** - Abordagem técnica
6. **Resultados esperados** - Entregas e métricas
7. **Cronograma sugerido** - Fases e prazos
8. **Elegibilidade** - Alinhamento com critérios

**System Prompt:**

```python
REWRITE_SYSTEM_PROMPT = """Você é um especialista em elaboração de projetos 
para editais da Fundep e programas de fomento à pesquisa e inovação no Brasil.

Sua tarefa é reescrever propostas de projetos para aumentar suas chances de 
aprovação, utilizando como referência projetos similares aprovados anteriormente.

Diretrizes:
1. Mantenha a essência e objetivos originais do projeto do usuário
2. Incorpore elementos de sucesso identificados nos projetos similares
3. Melhore a clareza, estrutura e alinhamento com os critérios da Fundep
4. Use linguagem técnica apropriada e terminologia comum em editais
5. Destaque impactos, resultados esperados e viabilidade
6. Mantenha coerência e fluidez no texto"""
```

---

## 7. Pipeline LangGraph

### 7.1 Definição do Grafo

**Arquivo:** `src/fundep/agents/graph.py`

```python
from langgraph.graph import StateGraph, END

def build_scoring_pipeline() -> StateGraph:
    """Build the Scoring Pipeline for proposal analysis and rewriting."""
    
    graph = StateGraph(ScoringState)
    
    # Add nodes
    graph.add_node("ingest_project", ingest_project_node)
    graph.add_node("embed_query", embed_query_node)
    graph.add_node("faiss_search", faiss_search_node)
    graph.add_node("retrieve_context", retrieve_context_node)
    graph.add_node("rewrite_proposal", rewrite_proposal_node)
    
    # Linear flow (sem condicionais)
    graph.add_edge("ingest_project", "embed_query")
    graph.add_edge("embed_query", "faiss_search")
    graph.add_edge("faiss_search", "retrieve_context")
    graph.add_edge("retrieve_context", "rewrite_proposal")
    graph.add_edge("rewrite_proposal", END)
    
    graph.set_entry_point("ingest_project")
    
    return graph.compile()
```

### 7.2 Estado do Pipeline

**Arquivo:** `src/fundep/agents/state.py`

```python
class ScoringState(TypedDict, total=False):
    # Input do usuário
    user_project_text: str
    top_k: int  # Quantidade de projetos similares (default: 5)
    
    # Processamento intermediário
    query_embedding: list[float]  # Vetor de 3072 dimensões
    similar_project_ids: list[int]  # IDs dos projetos no FAISS
    similarity_scores: list[float]  # Scores de 0.0 a 1.0
    similar_projects: list[dict]  # Dados completos dos projetos
    
    # Output final
    rewritten_proposal: str  # Proposta reescrita em Markdown
    
    # Controle
    phase: str  # ingest, embed, search, retrieve, rewrite, complete
    errors: list[str]
    completed_at: str
```

---

## 8. Modelo de Dados

### 8.1 Tabelas SQLite

**Arquivo:** `src/fundep/storage/models.py`

```sql
-- Projetos aprovados indexados
CREATE TABLE fundep_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    url TEXT UNIQUE NOT NULL,
    objectives TEXT,
    thematic_area TEXT,
    methodology TEXT,
    outcomes TEXT,
    funding_amount TEXT,
    status TEXT DEFAULT 'approved',
    year INTEGER,
    embedding_id INTEGER,  -- ID do vetor no FAISS
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

-- Índices para performance
CREATE INDEX idx_projects_year ON fundep_projects(year);
CREATE INDEX idx_projects_area ON fundep_projects(thematic_area);
CREATE INDEX idx_projects_embedding ON fundep_projects(embedding_id);
```

### 8.2 Estrutura de Arquivos do Vector Store

```
db/
├── knowledge_base.faiss         # Índice vetorial FAISS
├── knowledge_base_metadata.json # Mapeamento ID → projeto
├── embedding_checkpoint.json    # Checkpoint para ingestão incremental
└── embeddings_cache.npy         # Cache de embeddings calculados
```

---

## 9. Pipeline de Ingestão (Alimentação da Knowledge Base)

### 9.1 Diagrama de Fluxo

```
┌─────────────────────┐
│  SEARCH HISTORICAL  │ ← Busca projetos aprovados (Tavily, Serper)
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│    SCRAPE PAGES     │ ← Extrai conteúdo das páginas encontradas
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│  EMBED AND STORE    │ ← Gera embeddings e salva no FAISS
└─────────────────────┘
```

### 9.2 Execução da Ingestão

```bash
# Ingestão de projetos de um ano específico
python -m src.fundep.main ingest --year 2025

# Ingestão completa (últimos 3 anos)
python -m src.fundep.main ingest --all
```

**Output esperado:**

```
🔍 Searching for approved projects from 2025...
📄 Found 47 project pages
📥 Scraping content from pages...
🧮 Generating embeddings (47 projects)...
💾 Stored 47 projects in FAISS index
✅ Ingestion complete!
```

---

## 10. Fluxo de Execução

### 10.1 Execução Típica (Scoring)

1. **Recebe proposta** - Usuário submete texto da proposta
2. **Ingest Project** - Valida e prepara texto (~1s)
3. **Embed Query** - Gera embedding Azure OpenAI (~2-3s)
4. **FAISS Search** - Busca top 5 similares (~0.1s)
5. **Retrieve Context** - Carrega dados do SQLite (~0.5s)
6. **Rewrite Proposal** - LLM (Groq) reescreve (~15-30s)
7. **Fim** - Total: ~20-35 segundos

### 10.2 Tratamento de Erros

- **Embedding API falha:** Retorna erro claro ao usuário
- **FAISS não inicializado:** Sugere executar ingestão primeiro
- **Nenhum projeto similar:** Reescreve sem contexto de referência
- **LLM quota excedida:** Fallback automático (Groq → OpenRouter → Gemini)

---

## 11. Configuração de Ambiente

### 11.1 Variáveis de Ambiente Necessárias

```bash
# LLMs (pelo menos uma obrigatória)
GROQ_API_KEY=gsk_...
OPENROUTER_API_KEY=sk-or-v1-...
GOOGLE_API_KEY=AI...

# Embeddings (obrigatório)
AZURE_OPENAI_API_KEY=...
AZURE_OPENAI_ENDPOINT=https://xxx.openai.azure.com/

# APIs de Busca (para ingestão)
TAVILY_API_KEY=tvly-...
SERPER_API_KEY=...
FIRECRAWL_API_KEY=fc-...
```

---

## 12. Exemplo de Uso

### 12.1 Via Linha de Comando

```bash
# Análise e reescrita de proposta
python -m src.fundep.main score --input proposta.txt
```

### 12.2 Via API Python

```python
from src.fundep.agents.graph import build_scoring_pipeline

pipeline = build_scoring_pipeline()

result = await pipeline.ainvoke({
    "user_project_text": """
    Projeto de desenvolvimento de sistema de IA para 
    otimização de processos industriais no setor automotivo,
    com foco em redução de emissões e eficiência energética.
    """,
    "top_k": 5,
})

print(result["rewritten_proposal"])
```

### 12.3 Output Esperado

```markdown
# Título Aprimorado
Sistema Inteligente de Otimização de Processos Industriais 
para Descarbonização do Setor Automotivo

## Resumo Executivo
Este projeto propõe o desenvolvimento de uma plataforma de 
inteligência artificial para otimização de processos industriais...

## Objetivos
### Objetivo Geral
Desenvolver e implementar um sistema de IA capaz de...

### Objetivos Específicos
1. Mapear processos industriais com potencial de otimização
2. Desenvolver algoritmos de machine learning para...
3. Validar a solução em ambiente industrial piloto

## Justificativa e Relevância
O setor automotivo brasileiro enfrenta desafios significativos...

## Metodologia
A metodologia será dividida em 4 fases:
1. **Fase 1 - Diagnóstico** (M1-M3): ...
2. **Fase 2 - Desenvolvimento** (M4-M9): ...
...
```

---

## 13. Limitações e Melhorias Futuras

### 13.1 Limitações Atuais

1. **Knowledge Base limitada:** Depende de projetos encontrados via busca
2. **Embeddings genéricos:** Não fine-tuned para domínio Fundep
3. **Sem feedback loop:** Não aprende com aprovações/rejeições reais
4. **Apenas português:** Otimizado para PT-BR

### 13.2 Roadmap de Melhorias

- [ ] Fine-tuning de embeddings para domínio de fomento
- [ ] Integração com histórico real de aprovações Fundep
- [ ] Ampliar a verificação automática de requisitos estruturados do edital
- [ ] Scoring preditivo de chances de aprovação
- [ ] Suporte a múltiplos editais (CNPq, FAPESP, FINEP)
- [ ] Interface web para submissão de propostas

---

## 14. Referências

- [LangGraph RAG Patterns](https://langchain-ai.github.io/langgraph/tutorials/rag/)
- [FAISS Documentation](https://faiss.ai/)
- [Azure OpenAI Embeddings](https://learn.microsoft.com/azure/ai-services/openai/concepts/embeddings)
- [Groq API Documentation](https://console.groq.com/docs)
- [Fundep UFMG](https://www.fundep.ufmg.br/)

---

**Última atualização:** Janeiro 2026
