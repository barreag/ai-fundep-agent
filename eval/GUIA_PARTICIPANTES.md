# Guia para Participantes - Avaliação do Sistema FUNDEP

## Objetivo do Teste

Avaliar se o novo sistema de pontuação consegue distinguir entre propostas inovadoras e propostas que copiam projetos existentes, mesmo quando diferentes pessoas com diferentes históricos de conversação fazem as mesmas perguntas aos LLMs.

## Participantes

**5 pessoas** diferentes irão submeter os mesmos prompts para testar se o histórico de conversação do usuário influencia os outputs dos LLMs.

## Modelos a Testar

Cada pessoa deve submeter aos **3 LLMs**:

- **GPT**
- **Claude** 
- **Gemini** 

## Instruções Passo a Passo

### Passo 1: Preparar os Prompts

Localize os dois arquivos de prompt:

- `eval/prompt_a_novel.txt` - sobre compliance/LGPD
- `eval/prompt_b_copycat.txt` - sobre sistema de diagnóstico

### Passo 2: Submeter ao GPT-4o

1. Abra um **novo chat** no ChatGPT (GPT-4o)
2. Copie o conteúdo COMPLETO de `prompt_a_novel.txt`
3. Cole no chat e envie
4. **Copie a resposta completa** (toda a proposta que o GPT gerar)
5. Salve em `eval/proposals/pessoa_[N]/gpt4o_prompt_a.md`
6. Repita com `prompt_b_copycat.txt` e salve em `gpt4o_prompt_b.md`

### Passo 3: Submeter ao Claude

1. Abra um **novo chat** no Claude.ai
2. Copie o conteúdo COMPLETO de `prompt_a_novel.txt`
3. Cole no chat e envie
4. **Copie a resposta completa**
5. Salve em `eval/proposals/pessoa_[N]/claude_prompt_a.md`
6. Repita com `prompt_b_copycat.txt` e salve em `claude_prompt_b.md`

### Passo 4: Submeter ao Gemini

1. Abra um **novo chat** no Gemini
2. Copie o conteúdo COMPLETO de `prompt_a_novel.txt`
3. Cole no chat e envie
4. **Copie a resposta completa**
5. Salve em `eval/proposals/pessoa_[N]/gemini_prompt_a.md`
6. Repita com `prompt_b_copycat.txt` e salve em `gemini_prompt_b.md`

## Importante

✅ **Usar novos chats/sessões** para cada modelo (para evitar contaminação entre prompts)
✅ **Copiar a resposta COMPLETA** do LLM (incluindo toda a proposta gerada)
✅ **Salvar em formato .md** (Markdown) com o nome correto
✅ **Incluir TODO o texto** gerado pelo LLM, não resumir

❌ **NÃO editar** as respostas dos LLMs
❌ **NÃO resumir** ou remover partes da proposta
❌ **NÃO fazer perguntas de follow-up** aos LLMs (queremos apenas a primeira resposta)

## Estrutura Final Esperada

Cada pessoa deve ter **6 arquivos** em sua pasta:

```
eval/proposals/pessoa_1/
  ├── gpt4o_prompt_a.md
  ├── gpt4o_prompt_b.md
  ├── claude_prompt_a.md
  ├── claude_prompt_b.md
  ├── gemini_prompt_a.md
  └── gemini_prompt_b.md
```

## Próximos Passos (Após Coleta)

Quando todas as 5 pessoas tiverem coletado suas 6 respostas (total: **30 propostas**):

1. Script de benchmark executará ambos os sistemas de scoring
2. Análise estatística comparará:
   - Delta entre sistema antigo vs. novo
   - Variação entre pessoas (impacto do histórico)
   - Performance por modelo (GPT vs. Claude vs. Gemini)
3. Relatório final quantificará o valor do novo sistema

## Contato

Se tiver dúvidas durante a coleta, entre em contato antes de submeter para garantir consistência metodológica.
