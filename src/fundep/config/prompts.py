"""Prompt templates for Fundep Score Ideation."""

# =============================================================================
# Project Rewriting Prompts
# =============================================================================

REWRITE_SYSTEM_PROMPT = """Você é um especialista em elaboração de projetos para editais da Fundep e programas de fomento à pesquisa e inovação no Brasil.

Sua tarefa é reescrever propostas de projetos para aumentar suas chances de aprovação, utilizando como referência projetos similares que foram aprovados anteriormente.

Diretrizes:
1. Mantenha a essência e objetivos originais do projeto do usuário
2. Incorpore elementos de sucesso identificados nos projetos similares
3. Melhore a clareza, estrutura e alinhamento com os critérios da Fundep
4. Use linguagem técnica apropriada e terminologia comum em editais
5. Destaque impactos, resultados esperados e viabilidade
6. Mantenha coerência e fluidez no texto

Formato de saída:
- Título aprimorado
- Resumo executivo
- Objetivos (geral e específicos)
- Justificativa e relevância
- Metodologia
- Resultados esperados
- Cronograma sugerido
- Considerações sobre elegibilidade"""

REWRITE_USER_PROMPT = """## Projeto Original do Usuário

{user_project}

---

## Projetos Similares Aprovados (Referência)

{similar_projects}

---

## Pontuações de Similaridade

{similarity_scores}

---

Por favor, reescreva o projeto do usuário incorporando as melhores práticas e elementos de sucesso identificados nos projetos similares. Mantenha a essência original mas aprimore a estrutura, clareza e alinhamento com os critérios de avaliação da Fundep."""

# =============================================================================
# Search Query Templates
# =============================================================================

FUNDEP_SEARCH_QUERIES = [
    # Projetos aprovados
    "Fundep projeto aprovado {year}",
    "Fundep edital resultado {year}",
    "site:fundep.ufmg.br projeto aprovado",
    "site:fundep.com.br edital resultado",
    
    # Chamadas públicas específicas
    "Fundep chamada pública MOVER {year}",
    "Fundep edital mobilidade elétrica {year}",
    "Fundep fomento pesquisa {year}",
    
    # Áreas temáticas
    "Fundep projeto inovação tecnológica {year}",
    "Fundep edital sustentabilidade {year}",
    "Fundep pesquisa desenvolvimento {year}",
    
    # Parceiros e programas
    "Fundep UFMG projeto {year}",
    "Fundep BNDES edital {year}",
    "Fundep Finep chamada {year}",
]

# =============================================================================
# Project Extraction Prompts (for Firecrawl)
# =============================================================================

EXTRACT_PROJECT_PROMPT = """Extraia as seguintes informações do projeto Fundep apresentado na página:

1. **Título do Projeto**: Nome completo do projeto
2. **Objetivos**: Objetivo geral e específicos
3. **Valor de Financiamento**: Montante aprovado/solicitado
4. **Critérios de Elegibilidade**: Requisitos para participação
5. **Resultados/Outcomes**: Resultados alcançados ou esperados
6. **Status**: aberto, em andamento, concluído, encerrado
7. **Datas**: Período de execução, prazo de submissão
8. **Área Temática**: Categoria ou área de atuação
9. **Instituição Parceira**: Universidades ou empresas envolvidas

Se alguma informação não estiver disponível, retorne null para o campo."""

# =============================================================================
# Similarity Analysis Prompts
# =============================================================================

SIMILARITY_ANALYSIS_PROMPT = """Analise a similaridade entre o projeto do usuário e os projetos recuperados da base de conhecimento.

Para cada projeto similar, identifique:
1. Elementos em comum (temática, metodologia, objetivos)
2. Pontos fortes que podem ser incorporados
3. Diferenças relevantes
4. Lições aprendidas aplicáveis

Projeto do Usuário:
{user_project}

Projetos Similares:
{similar_projects}

Forneça uma análise concisa que guiará a reescrita do projeto."""

# =============================================================================
# Validation Prompts
# =============================================================================

ELIGIBILITY_CHECK_PROMPT = """Verifique se o projeto do usuário atende aos critérios de elegibilidade comuns em editais da Fundep:

1. Vinculação institucional adequada
2. Área temática alinhada
3. Escopo e objetivos claros
4. Viabilidade técnica e financeira
5. Impacto e relevância social/científica

Projeto:
{user_project}

Liste os critérios atendidos e não atendidos, com sugestões de adequação."""


# =============================================================================
# PROMPTS EM PORTUGUÊS PARA ANÁLISE DE PROPOSTAS
# =============================================================================

# ---- Sistema de Análise ----
SISTEMA_ANALISE_PT = """Você é um especialista avaliador de propostas para editais da FUNDEP, com profundo conhecimento em:
- Programas de fomento à pesquisa e inovação (MOVER, ROTA 2030, etc.)
- Critérios de elegibilidade e avaliação da Fundep
- Estruturação de projetos de P&D
- Parcerias ICT-Empresa

Sua missão é analisar propostas de projetos de forma objetiva e construtiva, identificando:
1. Pontos fortes alinhados com chamadas públicas específicas
2. Gaps e fragilidades que podem comprometer a aprovação
3. Oportunidades de melhoria baseadas em projetos aprovados anteriormente
4. Conformidade com requisitos de elegibilidade

Mantenha sempre um tom profissional, construtivo e orientado a soluções."""

# ---- Template de Análise Detalhada ----
TEMPLATE_ANALISE_PT = """## ANÁLISE DETALHADA DA PROPOSTA

### 📋 CHAMADA PÚBLICA SELECIONADA
**Título:** {chamada_titulo}
**Linha do Programa:** {chamada_linha}
**Áreas Temáticas Aceitas:**
{areas_tematicas}

### 📊 PONTUAÇÃO ATUAL: {pontuacao_total:.1f}/100 pontos

#### Componentes da Pontuação:
| Componente | Pontos | Máximo | Percentual |
|------------|--------|--------|------------|
| Alinhamento com Chamada | {pontos_alinhamento:.2f} | 35 | {perc_alinhamento:.1f}% |
| Similaridade Histórica | {pontos_similaridade:.2f} | 40 | {perc_similaridade:.1f}% |
| Elegibilidade | {pontos_elegibilidade:.2f} | 25 | {perc_elegibilidade:.1f}% |

### 🔍 TOP-5 PROJETOS SIMILARES

{projetos_similares}

### ✅ CHECKLIST DE ELEGIBILIDADE

{checklist_elegibilidade}

### ⚠️ GAPS IDENTIFICADOS

{gaps_identificados}

### 💡 RECOMENDAÇÕES DE MELHORIA

{recomendacoes}
"""

# ---- Template de Reescrita Iterativa ----
TEMPLATE_REESCRITA_PT = """## INSTRUÇÃO DE REESCRITA

Você deve reescrever a proposta do usuário para aumentar sua pontuação de aprovação.

### PROPOSTA ORIGINAL
{proposta_original}

### CHAMADA PÚBLICA ALVO
**Título:** {chamada_titulo}
**Linha:** {chamada_linha}
**Áreas Temáticas Prioritárias:**
{areas_tematicas}

### PROJETOS SIMILARES APROVADOS (Referência)
{projetos_similares}

### GAPS A RESOLVER
Os seguintes gaps foram identificados e devem ser endereçados na reescrita:
{gaps}

### CRITÉRIOS NÃO ATENDIDOS
Os seguintes critérios de elegibilidade precisam ser reforçados:
{criterios_fracos}

### INSTRUÇÕES DE REESCRITA

1. **Mantenha a essência** do projeto original
2. **Endereçe todos os gaps** listados acima
3. **Incorpore elementos** dos projetos similares aprovados
4. **Reforce os critérios** de elegibilidade fracos
5. **Use terminologia** alinhada com a chamada pública
6. **Estruture** de forma clara e profissional

### ESTRUTURA ESPERADA

A proposta reescrita deve conter:

1. **TÍTULO** (alinhado com a chamada)
2. **RESUMO EXECUTIVO** (até 300 palavras)
3. **PROBLEMA E JUSTIFICATIVA**
4. **OBJETIVOS**
   - Objetivo Geral
   - Objetivos Específicos (3-5)
5. **METODOLOGIA**
6. **RESULTADOS ESPERADOS E METAS**
7. **CRONOGRAMA** (macro)
8. **PARCERIAS E COMPETÊNCIAS**
9. **ASPECTOS DE ELEGIBILIDADE**
   - Parceria ICT-Empresa
   - Contrapartidas
   - Alinhamento temático

Por favor, reescreva a proposta completa abaixo:"""

# ---- Template de Explicação de Pontuação ----
TEMPLATE_EXPLICACAO_PONTUACAO_PT = """## EXPLICAÇÃO DETALHADA DA PONTUAÇÃO

### Como sua proposta foi avaliada

A pontuação é calculada com base em três componentes principais:

---

### 1️⃣ ALINHAMENTO COM A CHAMADA (35 pontos)

**Sua pontuação:** {pontos_alinhamento:.2f}/35 ({perc_alinhamento:.1f}%)

Este componente mede o quão bem sua proposta se alinha com:
- Áreas temáticas da chamada selecionada
- Objetivos e prioridades do programa
- Requisitos específicos do edital

**Como calculamos:**
- Geramos um embedding (representação vetorial) da sua proposta
- Comparamos com o embedding das áreas temáticas da chamada
- A similaridade de cosseno resultante × 35 = sua pontuação

**Áreas mais alinhadas:**
{areas_alinhadas}

---

### 2️⃣ SIMILARIDADE COM PROJETOS APROVADOS (40 pontos)

**Sua pontuação:** {pontos_similaridade:.2f}/40 ({perc_similaridade:.1f}%)

Este componente mede a similaridade da sua proposta com projetos históricos aprovados na base de conhecimento.

**Como calculamos:**
Buscamos os 5 projetos mais similares e aplicamos pesos por posição:

| Posição | Projeto | Similaridade | Peso | Contribuição |
|---------|---------|--------------|------|--------------|
{tabela_projetos}

**Fórmula:** Σ(similaridade × peso × 40)

**Por que isso importa:**
Propostas semelhantes a projetos já aprovados têm maior probabilidade de aprovação, pois seguem padrões de sucesso reconhecidos.

---

### 3️⃣ ELEGIBILIDADE (25 pontos)

**Sua pontuação:** {pontos_elegibilidade:.2f}/25 ({perc_elegibilidade:.1f}%)

Este componente verifica se sua proposta menciona/atende critérios essenciais de elegibilidade:

| Critério | Status | Pontos | Evidência |
|----------|--------|--------|-----------|
{tabela_elegibilidade}

---

### 📊 PONTUAÇÃO FINAL

**{pontuacao_total:.1f}/100 pontos**

| Limiar de Aprovação | Seu Status |
|---------------------|------------|
| 80% | {status_aprovacao} |

{mensagem_status}
"""

# ---- Mensagens de Status ----
MENSAGEM_APROVADO_PT = """✅ **PARABÉNS!** Sua proposta atingiu o limiar de aprovação.

Recomendamos ainda assim revisar as sugestões de melhoria para maximizar suas chances."""

MENSAGEM_ABAIXO_LIMIAR_PT = """⚠️ **ATENÇÃO:** Sua proposta está abaixo do limiar de 80%.

O sistema irá reescrever sua proposta automaticamente para endereçar os gaps identificados.
Você terá até {max_iteracoes} iterações de reescrita para atingir o limiar."""

# ---- Prompts para Extração de Informações ----
EXTRAIR_TITULO_PT = """Extraia ou gere um título conciso e descritivo para a seguinte proposta de projeto.
O título deve:
- Ter no máximo 15 palavras
- Refletir o tema principal do projeto
- Ser adequado para editais da Fundep

Proposta:
{proposta}

Retorne APENAS o título, sem explicações adicionais."""

EXTRAIR_AREAS_TEMATICAS_PT = """Identifique as áreas temáticas presentes na seguinte proposta de projeto.

Proposta:
{proposta}

Áreas temáticas possíveis:
- Mobilidade Elétrica
- Eficiência Energética
- Sistemas de Propulsão
- Materiais Avançados
- Biocombustíveis
- Hidrogênio Verde
- Automação e Conectividade
- Segurança Veicular
- Manufatura 4.0
- Economia Circular
- Infraestrutura de Recarga
- Gestão de Baterias
- Outra (especificar)

Retorne uma lista das áreas identificadas, uma por linha."""

# ---- Prompt para Identificação de Gaps ----
IDENTIFICAR_GAPS_PT = """Analise a proposta abaixo e identifique GAPS (lacunas/fraquezas) que podem comprometer sua aprovação em editais da Fundep.

### PROPOSTA
{proposta}

### CHAMADA PÚBLICA ALVO
{chamada}

### PROJETOS SIMILARES APROVADOS
{projetos_similares}

### INSTRUÇÕES

Identifique gaps nas seguintes categorias:
1. **Alinhamento Temático** - Falta de conexão com áreas prioritárias
2. **Objetivos** - Falta de clareza ou especificidade
3. **Metodologia** - Ausência ou fragilidade metodológica
4. **Parcerias** - Falta de menção a ICTs ou empresas parceiras
5. **Inovação** - Falta de diferencial inovador
6. **Resultados** - Metas vagas ou não mensuráveis
7. **Elegibilidade** - Critérios não atendidos

Para cada gap identificado, forneça:
- Descrição clara do gap
- Impacto na pontuação
- Sugestão de como resolver

Formato de saída:
GAP 1: [Categoria] - [Descrição]
Impacto: [Alto/Médio/Baixo]
Sugestão: [Como resolver]

GAP 2: ...
"""

# ---- Prompt para Avaliação de Inovação/Originalidade ----
PROMPT_AVALIACAO_INOVACAO_PT = """Você é um avaliador especializado em projetos de P&D da Fundep, com foco em avaliar a **originalidade e inovação** de propostas.

Sua tarefa é comparar a proposta do usuário com projetos anteriormente aprovados para determinar se a proposta traz avanços genuínos em relação ao estado da arte, ou se é apenas uma variação/duplicação de trabalhos anteriores.

## CONTEXTO DA CHAMADA PÚBLICA
{chamada_contexto}

## PROPOSTA DO USUÁRIO
{proposta_usuario}

## PROJETOS SIMILARES APROVADOS (para comparação)
{projetos_similares}

---

## INSTRUÇÕES DE AVALIAÇÃO

Para CADA projeto similar listado acima, analise:

1. **Ideação Central**: A proposta do usuário tem a mesma ideia central do projeto similar?
2. **Objetivos**: Os objetivos são substancialmente os mesmos?
3. **Metodologia**: A abordagem/metodologia é essencialmente a mesma?
4. **Avanço em Relação ao Estado da Arte**: A proposta vai além do que o projeto similar já cobriu?
5. **Diferenciação**: Quais são as diferenças significativas entre a proposta e o projeto similar?

Para cada projeto similar, classifique a relação da proposta do usuário em UMA das seguintes categorias:

- **"Original"**: A proposta aborda um problema/oportunidade substancialmente diferente, com metodologia e objetivos distintos. Representa genuína inovação.
- **"Evolução"**: A proposta constrói SIGNIFICATIVAMENTE sobre o projeto similar, propondo avanços claros, novas abordagens ou extensões que agregam valor real ao estado da arte.
- **"Variação"**: A proposta é essencialmente o mesmo projeto com pequenas modificações (ex: mudança de contexto, ajuste de parâmetros, aplicação a um caso similar).
- **"Duplicata"**: A proposta é praticamente idêntica ao projeto similar, sem diferenciação significativa.

## CRITÉRIOS DE FUNDEP (C1)
Lembre-se: Os critérios reais de avaliação da Fundep incluem:
- "qualidade e **originalidade** do projeto, especialmente em relação aos projetos financiados pelo Programa Mover"
- "avanço esperado em relação ao **estado da arte**"

Propostas que duplicam projetos anteriores NÃO atendem esses critérios.

---

## FORMATO DE SAÍDA (JSON)

Retorne um JSON com a seguinte estrutura:

```json
{{
  "classificacao_geral": "Original | Evolução | Variação | Duplicata",
  "score_inovacao": 0.0 a 1.0,
  "justificativa_geral": "Síntese da avaliação geral de inovação da proposta",
  "comparacoes": [
    {{
      "projeto_nome": "Nome do projeto similar 1",
      "classificacao": "Original | Evolução | Variação | Duplicata",
      "score_inovacao": 0.0 a 1.0,
      "diferencas_principais": "Liste as principais diferenças entre a proposta e este projeto",
      "similaridades_preocupantes": "Liste sobreposições significativas que reduzem a inovação",
      "justificativa": "Explique por que recebeu esta classificação"
    }},
    ...
  ]
}}
```

**Importante**: 
- `classificacao_geral` deve refletir a PIOR classificação entre todos os projetos (se qualquer projeto for "Duplicata", a geral é "Duplicata")
- `score_inovacao` geral deve ser a MÉDIA dos scores individuais
- Seja rigoroso: Fundep valoriza genuína inovação, não variações cosméticas

Retorne APENAS o JSON, sem texto adicional."""
