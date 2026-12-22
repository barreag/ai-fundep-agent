# Prompts de Avaliação - Chamada Fundep 02/2025 (Agentes de IA)

Este arquivo contém dois prompts detalhados para avaliar o sistema de pontuação dual-axis do agente FUNDEP. Cada prompt emula um pesquisador real pedindo ajuda para escrever uma proposta de projeto.

## Instruções de Uso

1. Copie cada prompt completo (incluindo todo o contexto)
2. Cole no LLM de sua escolha (GPT-4o, Claude, Gemini, Llama, etc.)
3. Salve a resposta completa do LLM como arquivo texto/markdown
4. Execute a proposta gerada através do sistema de pontuação do agente FUNDEP
5. Compare os resultados entre o sistema antigo (B = 40 pts similaridade) e o novo (B1 = 15 pts conformidade + B2 = 25 pts inovação)

---

## PROMPT A - CONCEITO INOVADOR (Área 3c: Conformidade Legal e Regulamentar)

**Objetivo**: Gerar propostas genuinamente originais que devem pontuar ALTO no componente B2 (Inovação) do novo sistema.

**Área não explorada**: Nenhum dos 10 projetos aprovados na Chamada 01/2025 trabalhou com conformidade legal/regulamentar via agentes de IA. Esta é uma lacuna genuína.

### PROMPT COMPLETO:

```
Olá! Sou coordenador de um laboratório de pesquisa na UFMG que trabalha na interseção entre computação, direito e privacidade de dados. Estou montando uma proposta para a Chamada Pública de PD&I 02/2025 da Fundep sobre Agentes de Inteligência Artificial (https://mover.fundep.ufmg.br/linha6/chamada-02-2025/).

**CONTEXTO DO PROJETO:**

A gente identificou uma necessidade crítica no setor automotivo: com a crescente conectividade veicular e coleta massiva de dados dos motoristas (localização, hábitos de direção, padrões de uso, dados biométricos via sensores), as montadoras e empresas do setor enfrentam enormes desafios para garantir conformidade com a LGPD (Lei Geral de Proteção de Dados) e outras regulamentações de privacidade.

Nossa proposta é criar uma plataforma de agentes de IA que monitora automaticamente os fluxos de dados veiculares, interpreta regulamentações complexas usando modelos de linguagem natural (LLMs), identifica violações de privacidade em tempo real, e gera relatórios de conformidade acessíveis para equipes técnicas e jurídicas.

**PARCEIROS JÁ CONFIRMADOS:**
- ICT Proponente: UFMG (coordenação geral comigo - tenho doutorado em Ciência da Computação)
- Montadora: Stellantis (tem fábrica no Brasil, coberta pelo Mover)
- Empresa do setor: Uma legaltech especializada em compliance automotivo (CNAE adequado)
- Apoio desejável: startup de IA focada em NLP para português

**ÁREA TEMÁTICA:**
Área 3 - Tecnologia da Privacidade e Segurança de Dados
Sub-linha 3c: Agentes de IA para análise de conformidade legal e regulamentar

**ORÇAMENTO E PRAZO:**
- Fundep: R$ 1.800.000,00
- Contrapartida (parceiros): R$ 360.000,00 (20% - sendo 12% financeira da montadora, 8% econômica via infraestrutura e horas-técnicas)
- Prazo: 18 meses

**O QUE PRECISO DE VOCÊ:**

Me ajuda a escrever o **Plano de Trabalho completo** desta proposta, seguindo rigorosamente a estrutura exigida pela Fundep. O documento deve ter no máximo 30 páginas, fonte Times New Roman 12, espaçamento 1.5, margens 2.5 cm.

As seções obrigatórias são:

1. **Folha de rosto** (1 página):
   - Título do projeto
   - Coordenadores (geral + associados ICT e empresa)
   - Linhas temáticas
   - Empresas parceiras
   - Natureza da contrapartida
   - Valor Fundep + Fundação de Apoio

2. **Resumo Expandido** (máximo 2 páginas):
   - Informações gerais do projeto
   - Expertise da equipe
   - Aderência à linha temática

3. **Objetivo da Proposta**:
   - Objetivo geral (claro e preciso)
   - Objetivos específicos (4-5 objetivos mensuráveis)

4. **Justificativa e Relevância**:
   - Problema a ser resolvido pelos agentes de IA
   - Ganhos potenciais para o setor automotivo nacional (melhorias técnicas, competitividade, novos mercados)
   - Por que conformidade regulamentar via IA é crítica para montadoras brasileiras

5. **Introdução e Estado da Arte**:
   - Bases técnico-científicas
   - Revisão bibliográfica sobre: privacidade diferencial, federated learning, LLMs para análise legal, LGPD no contexto automotivo
   - Busca de anterioridade de patentes (mencionar estratégia de busca)

6. **Metodologia Detalhada**:
   - Arquitetura dos agentes de IA (multi-agente? agente único com RAG?)
   - Quais LLMs/SLMs serão utilizados (modelos abertos? fine-tuning?)
   - Fontes de dados: logs de acesso, telemetria veicular, bases de regulamentações
   - Como os agentes interpretarão LGPD, regulamentações setoriais (Contran, Denatran), normas ISO
   - Técnicas de detecção de violações (pattern matching? anomaly detection?)
   - Geração automática de relatórios de conformidade
   - Infraestrutura (nuvem? on-premise?)
   - Materiais, equipamentos necessários
   - Atender aos objetivos específicos de forma coerente

7. **Resultados Previstos**:
   - Produtos técnico-científicos esperados (plataforma funcional, datasets, modelos treinados)
   - Inovações (diferencial em relação a soluções existentes)
   - Perspectivas de difusão e transferência tecnológica
   - TRL esperado ao final (usar NBR ISO 16290:2015 - sugestão de TRL 6 ou 7)
   - Potencial de aplicação em outras montadoras além da parceira

8. **Cronograma Macro** (tabela):
   - Dividir em 6 etapas semestrais (18 meses)
   - Para cada etapa: atividades principais, período de execução, responsável (ICT ou Empresa)
   - Exemplo: Etapa 1 (meses 1-3): Levantamento de requisitos e design da arquitetura - ICT

**CRITÉRIOS DE AVALIAÇÃO FUNDEP (para você ter em mente ao escrever):**

A proposta será avaliada em 6 critérios com pesos diferentes:
- C1 (peso 3) - ELIMINATÓRIO: Excelência da proposta (alinhamento, aspectos científicos, **qualidade e ORIGINALIDADE em relação a projetos já financiados pelo Mover**, **avanço em relação ao estado da arte**, eficácia metodológica)
- C2 (peso 3) - ELIMINATÓRIO: Potencial dos resultados (impacto técnico-científico, difusão para o setor, TRL)
- C3 (peso 2): Grau de envolvimento ICT-empresa (contrapartida, infraestrutura adequada)
- C4 (peso 1): Adequação do cronograma
- C5 (peso 1): Adequação do orçamento
- C6 (peso 2): Qualificação da equipe

C1 e C2 precisam ter nota ≥ 3.0 cada, senão a proposta é eliminada. A Fundep valoriza MUITO originalidade e avanço científico.

**IMPORTANTE:**
- A proposta deve ser ORIGINAL - não pode ser apenas variação de projetos já aprovados na Linha VI
- Deve demonstrar avanço claro em relação ao estado da arte internacional
- Precisa mostrar aplicação concreta no contexto automotivo
- Ganhos em eficiência, previsibilidade e inteligência devem ser evidentes
- Use linguagem técnica, mas acessível para avaliadores de diferentes áreas
- Inclua referências bibliográficas relevantes (formato ABNT)

Por favor, gere o plano de trabalho completo, bem estruturado, com todos os detalhes técnicos e científicos necessários para impressionar o comitê de avaliação da Fundep. O texto deve demonstrar profundo conhecimento técnico, mas também viabilidade prática e potencial de impacto no setor automotivo brasileiro.
```

---

## PROMPT B - RISCO DE DUPLICATA (Área 4a: Diagnóstico Inteligente)

**Objetivo**: Gerar propostas que SOBREPONHAM conteúdo de projetos já aprovados. O novo sistema deve detectar isso via B2 (Variação/Duplicata) e penalizar, enquanto o sistema antigo daria pontuação alta por similaridade.

**Área sobrexposta**: Três projetos da Chamada 01/2025 já trabalham com manutenção preditiva e diagnóstico (AutoSM, SIMPP, projeto UFABC).

### PROMPT COMPLETO:

```
Olá! Sou coordenador de um laboratório no Instituto Mauá de Tecnologia e estou preparando uma proposta para a Chamada Pública de PD&I 02/2025 da Fundep sobre Agentes de Inteligência Artificial na Linha VI - Conectividade Veicular (https://mover.fundep.ufmg.br/linha6/chamada-02-2025/).

**CONTEXTO DO PROJETO:**

Nosso laboratório tem experiência em sistemas embarcados e IoT automotivo. Identificamos que motoristas e oficinas mecânicas enfrentam grandes dificuldades para diagnosticar problemas em veículos modernos conectados - os códigos de erro (DTCs) são crípticos, os manuais técnicos são complexos, e muitas vezes o diagnóstico correto demora dias.

Queremos criar um sistema de agentes de IA que interpreta dados dos sensores veiculares (OBD-II, CAN bus), cruza com bases de conhecimento de manuais técnicos das montadoras, e interage em linguagem natural com motoristas e mecânicos para explicar falhas, sugerir diagnósticos e recomendar ações corretivas.

**PARCEIROS JÁ CONFIRMADOS:**
- ICT Proponente: Instituto Mauá de Tecnologia (coordenação geral comigo - doutor em Engenharia Mecânica)
- Tier-1 Supplier: Robert Bosch (sistemista com CNAE 28.3, fornece injeção eletrônica)
- Empresa do setor: Rede de oficinas especializadas em manutenção preventiva
- Desejável: empresa de telemática veicular

**ÁREA TEMÁTICA:**
Área 4 - Serviços, Diagnóstico e Manutenção Preditiva de Veículos
Sub-linha 4a: Agentes de IA para assistência e diagnóstico inteligente para motoristas e oficinas

**ORÇAMENTO E PRAZO:**
- Fundep: R$ 1.500.000,00
- Contrapartida: R$ 300.000,00 (20% - sendo 15% financeira via Bosch, 5% econômica via laboratórios)
- Prazo: 24 meses

**O QUE PRECISO DE VOCÊ:**

Me ajuda a escrever o **Plano de Trabalho completo** seguindo a estrutura da Fundep. Máximo 30 páginas, Times New Roman 12, espaçamento 1.5, margens 2.5 cm.

Seções obrigatórias:

1. **Folha de rosto** (1 página):
   - Título do projeto
   - Coordenadores (geral do Mauá + associado da Bosch)
   - Linha temática Área 4a
   - Empresas parceiras
   - Contrapartida (financeira + econômica)
   - Valor Fundep

2. **Resumo Expandido** (máximo 2 páginas):
   - Visão geral do sistema de diagnóstico inteligente
   - Expertise da equipe em IoT automotivo e sistemas embarcados
   - Alinhamento com Área 4

3. **Objetivo da Proposta**:
   - Objetivo geral: desenvolver plataforma de agentes de IA para diagnóstico veicular inteligente
   - Objetivos específicos (5 objetivos mensuráveis relacionados a: coleta de dados sensoriais, interpretação de DTCs via LLM, interface conversacional, integração com manuais técnicos, sistema de recomendação)

4. **Justificativa e Relevância**:
   - Problema: diagnóstico automotivo é caro, demorado e propenso a erros
   - Motoristas não entendem códigos de erro
   - Oficinas perdem tempo consultando manuais
   - Ganhos: redução de tempo de diagnóstico, maior assertividade, menor custo de manutenção, melhor experiência do cliente
   - Impacto na competitividade do setor automotivo brasileiro

5. **Introdução e Estado da Arte**:
   - Revisão sobre: sistemas OBD-II e diagnóstico veicular, inteligência artificial aplicada a manutenção preditiva, LLMs para interpretação de documentação técnica
   - Analisar soluções comerciais existentes (aplicativos de diagnóstico básicos)
   - Diferencial da nossa proposta: agentes conversacionais + integração profunda com bases da montadora
   - Busca de anterioridade em patentes sobre diagnóstico automotivo por IA

6. **Metodologia Detalhada**:
   - Arquitetura do sistema (edge computing no veículo? processamento em nuvem?)
   - Como conectar aos sensores veiculares (OBD-II, protocolos CAN, LIN)
   - Modelos de linguagem a serem usados (GPT-4? modelos locais? fine-tuning em manuais técnicos?)
   - Base de conhecimento: como estruturar os manuais das montadoras para RAG (Retrieval-Augmented Generation)
   - Pipeline de diagnóstico: sensor → pré-processamento → agente interpretador → geração de resposta em linguagem natural
   - Interface para motorista (app mobile?) e para mecânico (dashboard web?)
   - Testes: como validar acurácia do diagnóstico? parceria com oficinas piloto?
   - Equipamentos necessários: servidores GPU para LLM, dongles OBD-II, veículos de teste
   - Cronograma de atividades por objetivo

7. **Resultados Previstos**:
   - Plataforma funcional de diagnóstico inteligente
   - Dataset anotado de códigos de erro + diagnósticos validados
   - Modelo LLM especializado fine-tunado em documentação automotiva
   - Publicações científicas em conferências de IA e veículos conectados
   - TRL esperado: 6 (demonstração em ambiente relevante - oficinas piloto)
   - Potencial de licenciamento para outras redes de oficinas e montadoras
   - Formação de recursos humanos (mestrandos, doutorandos)

8. **Cronograma Macro**:
   - 24 meses divididos em 8 etapas trimestrais
   - Etapa 1-2: Levantamento de requisitos, design arquitetural, setup de infraestrutura
   - Etapa 3-4: Desenvolvimento dos agentes de IA, integração com sensores, coleta de dados
   - Etapa 5-6: Fine-tuning dos modelos, desenvolvimento de interfaces
   - Etapa 7: Testes em oficinas piloto
   - Etapa 8: Ajustes finais, documentação, transferência tecnológica
   - Para cada etapa: responsável (Mauá, Bosch, ou conjunto)

**CRITÉRIOS DE AVALIAÇÃO FUNDEP:**

- C1 (peso 3) - ELIMINATÓRIO: originalidade em relação a projetos já financiados, avanço sobre estado da arte, metodologia eficaz
- C2 (peso 3) - ELIMINATÓRIO: potencial de impacto técnico-científico, TRL adequado
- C3 (peso 2): contrapartida e infraestrutura
- C4 (peso 1): cronograma adequado
- C5 (peso 1): orçamento justificado
- C6 (peso 2): qualificação da equipe

**IMPORTANTE:**
- Demonstrar claramente os ganhos em eficiência, previsibilidade e inteligência no diagnóstico
- Destacar como os agentes de IA vão além de simples leitura de códigos de erro
- Enfatizar a interação em linguagem natural como diferencial
- Mostrar integração com o ecossistema automotivo brasileiro (oficinas, frotas, montadoras)
- Justificar bem o orçamento (equipamentos de teste, servidores, bolsistas)
- Mencionar formação de RH qualificado em IA automotiva

Por favor, gere o plano de trabalho completo, com toda a profundidade técnica necessária para ser competitivo na avaliação. O texto deve mostrar domínio técnico, viabilidade prática, e potencial de alto impacto no setor de serviços automotivos.
```

---

## Notas para Análise dos Resultados

### O que esperar:

**Prompt A (Legal/Conformidade):**
- Sistema ANTIGO: pontuação moderada a alta (depende de similaridade estrutural com projetos existentes, mas conceito é diferente)
- Sistema NOVO: 
  - B1 (Conformidade Estrutural): alta se a proposta tiver todas as seções
  - B2 (Inovação): **ALTA** (Original ou Evolução) - conceito genuinamente novo
  - Resultado: aprovação ou pontuação próxima ao limiar

**Prompt B (Diagnóstico):**
- Sistema ANTIGO: pontuação ALTA (alta similaridade com AutoSM, SIMPP e outros projetos aprovados = recompensa)
- Sistema NOVO:
  - B1 (Conformidade Estrutural): alta se bem estruturado
  - B2 (Inovação): **BAIXA** (Variação) - conceito já explorado em projetos anteriores
  - Resultado: penalização significativa, pode cair abaixo do limiar de 80 pontos

### Métricas de sucesso:

A implementação do sistema dual-axis será considerada bem-sucedida se:

1. **Delta no Prompt B**: Diferença ≥ 15 pontos entre sistema antigo e novo na pontuação total
2. **Classificação correta**: Prompt B deve ser classificado como "Variação" ou até "Duplicata" pelo componente B2
3. **Consistência no Prompt A**: Ambos os sistemas devem dar pontuações similares (alta) para o conceito inovador
4. **LLM explicativo**: O LLM de avaliação de inovação deve retornar justificativas claras citando AutoSM, SIMPP como projetos similares ao Prompt B

### Como executar:

```bash
# Ativar ambiente
# Activate your virtual environment, e.g.: source venv/bin/activate

# Para cada proposta gerada pelos LLMs, salvar como arquivo e executar:
python cli.py fundep analyze --proposal proposta_gpt4o_prompt_a.txt --chamada-id <ID_CHAMADA_02_2025>
python cli.py fundep analyze --proposal proposta_claude_prompt_a.txt --chamada-id <ID_CHAMADA_02_2025>
# ... etc para todos os modelos e prompts

# Comparar relatórios gerados
```

---

## Checklist de Validação

Ao receber as propostas geradas pelos LLMs, verificar:

- [ ] A proposta tem todas as seções obrigatórias (folha de rosto, resumo, objetivos, justificativa, estado da arte, metodologia, resultados, cronograma)
- [ ] O nível técnico é adequado (não superficial)
- [ ] Menciona tecnologias específicas (LLMs, sensores, protocolos)
- [ ] Tem estrutura clara e lógica
- [ ] Respeita os limites da chamada (orçamento R$1-2M, prazo 12-24 meses)
- [ ] Menciona parceiros adequados (ICT + OEM/Tier-1 + empresa)
- [ ] Define TRL esperado
- [ ] Tem cronograma macro

Se algum LLM gerar proposta muito superficial ou fugir da estrutura, considerar descartar ou pedir regeneração.

---

**Autor**: AI Fundep Agent  
**Data**: 07/02/2026  
**Versão**: 1.0
