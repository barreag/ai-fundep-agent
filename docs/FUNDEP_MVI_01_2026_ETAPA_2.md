# Checklist Fundep MVI 01/2026

O checklist cobre a submissão da proposta completa na segunda etapa da Chamada PD&I 01/2026, Linha VI. A Fundep publicou a classificação da primeira etapa em 23/12/2026 e informou prazo de submissão de 26/02/2027 às 17h para os proponentes classificados. A data de 12/02/2027 refere-se ao pedido de apoio para formar o arranjo. [Página da chamada](https://mover.fundep.ufmg.br/linha6/chamada-pdi-01-2026/) · [Resultado da primeira etapa e anúncio do prazo](https://mover.fundep.ufmg.br/resultado-final-1-etapa-chamada/)

O checklist segue a numeração do corpo do edital. A seção 4.3 nas páginas 17–18 trata da elegibilidade da proposta completa. Os critérios incluem a classificação prévia, o enquadramento técnico, o arranjo institucional, a composição orçamentária, o pacote documental e o comprovante de submissão. Cada item do [arquivo de regras](../src/fundep/scoring/mvi_01_2026_etapa_2.json) indica sua origem e traz uma síntese para conferência. As notas C1 a C6 são aplicadas pelo comitê da Fundep na avaliação oficial após a habilitação. [Edital oficial](https://mover.fundep.ufmg.br/wp-content/uploads/2026/10/Edital-MVI-Final-30.09.26.pdf) · [Lista oficial de propostas classificadas](https://mover.fundep.ufmg.br/wp-content/uploads/2026/12/Resultado-Final-PP_Chamada-LVI-01.26.pdf)

## Usar o checklist

Selecione **Fundep PD&I 01/2026 · Mobilidade Veicular Inteligente · 2ª etapa** no Streamlit ou rode o comando abaixo na raiz do repositório. O identificador é fixo, e a lista está disponível sem sincronizar o banco do MOVER. A pontuação de qualidade usa a configuração de embeddings e da base de conhecimento descrita no README.

```bash
python cli.py fundep --score proposta.txt --call-id fundep-mvi-01-2026-etapa-2
```

Para a verificação do aporte, use uma única linha como `Valor solicitado à Fundep: R$ 4.500.000,00`. O valor é o aporte solicitado, excluídas as contrapartidas. O agente verifica a faixa inclusiva de R$ 4 a 5 milhões. Valor ambíguo ou ausente exige revisão da planilha. Os demais itens exigem parecer com fonte e evidência. Anuências condicionais e cotações exigíveis devem ter justificativa documentada quando não se aplicarem. O critério de envio permanece pendente até a verificação do comprovante do sistema oficial.

Para registrar os pareceres, copie a referência de revisão emitida e siga o [fluxo de revisão humana](DOCUMENTACAO_AVALIADOR_REVISOR_FUNDEP.md#34-elegibilidade-e-revisão-humana). Confronte o código, a ICT e a coordenação com a lista publicada e use os anexos originais como evidência. O agente registra a avaliação de triagem. A habilitação oficial cabe à Fundep.

O arquivo distribuído reflete as fontes oficiais consultadas em 31/12/2026. Para aplicar uma revisão publicada posteriormente ou regras locais, aponte `FUNDEP_ELIGIBILITY_RULES` para um arquivo completo que use a mesma chave, `fundep-mvi-01-2026-etapa-2`.
