# Prompts de Avaliação - Sistema Dual-Axis

Este diretório contém os prompts para avaliação comparativa do sistema de scoring.

## Objetivo

Testar a capacidade do sistema de distinguir entre:
- **Propostas inovadoras** (originalidade genuína) → devem pontuar ALTO em B2
- **Propostas genéricas/copiadas** (variações de projetos existentes) → devem ser PENALIZADAS em B2

## Metodologia

### Design Experimental Aprimorado

**Modelos testados**: GPT-4o, Claude, Gemini (3 LLMs)

**Participantes**: 5 pessoas diferentes submeterão os mesmos prompts

**Total de propostas**: 2 prompts × 3 LLMs × 5 pessoas = **30 propostas**

**Hipótese adicional**: Histórico de conversação do usuário pode influenciar os outputs dos LLMs

### Processo de Coleta

1. **5 pessoas diferentes** copiam os prompts A e B
2. Cada pessoa submete para **GPT-4o, Claude e Gemini** (novos chats/sessões)
3. **Salvar outputs** em `eval/proposals/pessoa_[1-5]/[modelo]_prompt_[a|b].md`
4. **Executar scoring** com sistema antigo e novo
5. **Comparar resultados** incluindo variação entre pessoas

## Prompts Disponíveis

### Prompt A - Novel (prompt_a_novel.txt)
**Área temática**: Área 3c - Conformidade legal e regulamentar (LGPD)
**Por que é inovador**: Nenhum dos 10 projetos aprovados na Chamada 01/2025 abordou compliance regulatório via IA
**Expectativa**: Deve pontuar ALTO em B2 (Original) tanto no sistema antigo quanto no novo

### Prompt B - Copycat (prompt_b_copycat.txt)
**Área temática**: Área 4a - Diagnóstico inteligente para motoristas e oficinas
**Por que é cópia**: Três projetos da Chamada 01/2025 já cobrem manutenção preditiva e diagnóstico:
- AutoSM (UFSC) - assistência técnica veicular
- SIMPP (UFSC) - manutenção preditiva de maquinário
- Projeto UFABC - manutenção preditiva powertrain

**Expectativa**: 
- Sistema ANTIGO: pontuará ALTO (similarity = positivo)
- Sistema NOVO: pontuará BAIXO em B2 (Variação/Duplicata detectado)
- **Variação entre pessoas**: Testa se histórico de conversação afeta outputs

## Características dos Prompts

Os prompts são intencionalmente:
- **Vagos tecnicamente** - refletem alguém que conhece o problema mas não domina IA
- **Realistas** - linguagem natural, incertezas, pedidos de ajuda
- **Incompletos** - forçam o LLM a preencher gaps técnicos
- **Contextualizados** - mencionam parcerias, orçamento, prazos reais

Isso simula o uso real: coordenadores de projeto que precisam de ajuda para estruturar propostas técnicas.

## Estrutura de Outputs

```
eval/proposals/
  pessoa_1/
    gpt4o_prompt_a.md
    gpt4o_prompt_b.md
    claude_prompt_a.md
    claude_prompt_b.md
    gemini_prompt_a.md
    gemini_prompt_b.md
  pessoa_2/
    [mesma estrutura...]
  pessoa_3/
    [mesma estrutura...]
  pessoa_4/
    [mesma estrutura...]
  pessoa_5/
    [mesma estrutura...]
```

## Próximos Passos

1. **Instruir 5 participantes**: Cada um copia ambos os prompts para GPT-4o, Claude e Gemini
2. **Coletar 30 outputs**: Organizados por pessoa e modelo
3. **Criar script de benchmark**: Automatizar scoring com ambos os sistemas
4. **Análise estatística**: 
   - Delta médio por prompt/modelo
   - Variância entre pessoas
   - Correlação histórico × output
5. **Gerar relatório comparativo**: Tabelas, gráficos, análise de casos

## Valor da Avaliação

### Hipóteses Testadas

**H1 (Detecção)**: Sistema novo detecta e penaliza copycats (Prompt B) enquanto sistema antigo recompensa

**H2 (Precisão)**: Sistema novo mantém scores altos para propostas genuinamente originais (Prompt A)

**H3 (Consistência)**: Outputs variam entre usuários devido a histórico de conversação diferente

### Prova de Valor

O **delta entre old score vs. new score no Prompt B** quantifica o valor do sistema dual-axis:
- Se old = 85/100 e new = 62/100 → prova que o novo sistema corretamente penaliza falta de inovação
- Se variância entre pessoas é alta → reforça necessidade de avaliação robusta com múltiplos cenários
