"""
Gerador de Relatórios de Análise de Propostas.

Gera relatórios em formato PDF e DOCX com:
- Resumo executivo e pontuação geral
- Detalhamento dos componentes de pontuação
- Top-5 projetos similares com trechos
- Checklist de elegibilidade
- Comparativo antes/depois (se reescrito)
- Recomendações de melhoria
"""

import structlog
from datetime import datetime
from pathlib import Path
from typing import Optional
from dataclasses import dataclass

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.config.settings import get_settings
from src.scoring.calculator import DetalhamentoPontuacao
from src.scoring.eligibility import STATUS_CRITERIO_PT, STATUS_ELEGIBILIDADE_PT

logger = structlog.get_logger(__name__)


@dataclass
class DadosRelatorio:
    """Dados para geração do relatório."""
    # Identificação
    titulo_proposta: str
    data_analise: datetime
    
    # Chamada selecionada
    chamada_titulo: str
    chamada_linha: Optional[str]
    chamada_valor: Optional[str]
    chamada_prazo: Optional[str]
    chamada_url: Optional[str]
    
    # Proposta
    proposta_original: str
    proposta_reescrita: Optional[str]
    
    # Pontuação
    detalhamento: DetalhamentoPontuacao
    
    # Metadados
    versao_sistema: str = "1.0"
    iteracoes_reescrita: int = 0


class GeradorRelatorio:
    """
    Gerador de relatórios em PDF e DOCX.
    
    Utiliza templates Jinja2 para HTML (convertido para PDF via WeasyPrint)
    e python-docx para geração direta de DOCX.
    """
    
    def __init__(self):
        self.settings = get_settings()
        self.templates_dir = Path(__file__).parent / "templates"
        self.output_dir = self.settings.base_dir / "relatorios"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Configurar Jinja2
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(self.templates_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )
        
        # Registrar filtros customizados
        self.jinja_env.filters['formatar_numero'] = self._formatar_numero
        self.jinja_env.filters['formatar_percentual'] = self._formatar_percentual
        self.jinja_env.filters['truncar'] = self._truncar
    
    @staticmethod
    def _formatar_numero(valor: float, casas: int = 2) -> str:
        """Formata número com separadores brasileiros."""
        return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    
    @staticmethod
    def _formatar_percentual(valor: float, casas: int = 1) -> str:
        """Formata percentual."""
        return f"{valor:.{casas}f}%"
    
    @staticmethod
    def _truncar(texto: str, tamanho: int = 200) -> str:
        """Trunca texto com reticências."""
        if len(texto) <= tamanho:
            return texto
        return texto[:tamanho].rsplit(' ', 1)[0] + "..."
    
    def _gerar_nome_arquivo(self, dados: DadosRelatorio, extensao: str) -> Path:
        """Gera nome do arquivo de saída."""
        timestamp = dados.data_analise.strftime("%Y%m%d_%H%M%S_%f")
        nome_base = f"relatorio_analise_{timestamp}"
        return self.output_dir / f"{nome_base}.{extensao}"
    
    @staticmethod
    def _componentes_qualidade(det: DetalhamentoPontuacao) -> list[tuple[str, float, int, float]]:
        return [
            ("Alinhamento com Chamada", det.pontos_alinhamento, 35, det.percentual_alinhamento),
            ("Conformidade Estrutural", det.pontos_conformidade, 15, det.percentual_conformidade),
            ("Inovação", det.pontos_inovacao, 25, det.percentual_inovacao),
        ]

    def gerar_html(self, dados: DadosRelatorio) -> str:
        """
        Gera conteúdo HTML do relatório.
        
        Args:
            dados: Dados do relatório
            
        Returns:
            String HTML
        """
        # Se template não existir, usar template inline
        try:
            template = self.jinja_env.get_template("relatorio.html")
        except Exception:
            template = self.jinja_env.from_string(TEMPLATE_HTML_PADRAO)
        
        return template.render(
            dados=dados,
            det=dados.detalhamento,
            agora=datetime.now(),
            componentes=self._componentes_qualidade(dados.detalhamento),
            status_elegibilidade=STATUS_ELEGIBILIDADE_PT,
            status_criterio=STATUS_CRITERIO_PT,
        )
    
    def gerar_pdf(self, dados: DadosRelatorio) -> Path:
        """
        Gera relatório em PDF usando xhtml2pdf (pure-Python, no native deps).
        
        Args:
            dados: Dados do relatório
            
        Returns:
            Caminho do arquivo PDF gerado
        """
        from xhtml2pdf import pisa

        html_content = self.gerar_html(dados)
        arquivo_pdf = self._gerar_nome_arquivo(dados, "pdf")

        with open(arquivo_pdf, "wb") as f:
            status = pisa.CreatePDF(html_content, dest=f, encoding="utf-8")

        if status.err:
            raise RuntimeError(f"xhtml2pdf reportou {status.err} erro(s) na conversão")

        logger.info("Relatório PDF gerado", arquivo=str(arquivo_pdf))
        return arquivo_pdf
    
    def gerar_docx(self, dados: DadosRelatorio) -> Path:
        """
        Gera relatório em DOCX usando python-docx.
        
        Args:
            dados: Dados do relatório
            
        Returns:
            Caminho do arquivo DOCX gerado
        """
        try:
            from docx import Document
            from docx.shared import Inches, Pt, RGBColor
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.enum.table import WD_TABLE_ALIGNMENT
        except ImportError:
            logger.error("python-docx não instalado. Execute: pip install python-docx")
            raise ImportError("python-docx necessário para gerar DOCX")
        
        doc = Document()
        det = dados.detalhamento
        
        # ===== CABEÇALHO =====
        titulo = doc.add_heading("RELATÓRIO DE ANÁLISE DE PROPOSTA", 0)
        titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        subtitulo = doc.add_paragraph("FUNDEP / Programa MOVER")
        subtitulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        doc.add_paragraph(f"Data da Análise: {dados.data_analise.strftime('%d/%m/%Y às %H:%M')}")
        doc.add_paragraph()
        
        # ===== CHAMADA SELECIONADA =====
        doc.add_heading("📋 CHAMADA PÚBLICA SELECIONADA", level=1)
        
        tabela_chamada = doc.add_table(rows=5, cols=2)
        tabela_chamada.style = 'Table Grid'
        
        campos_chamada = [
            ("Título", dados.chamada_titulo),
            ("Linha", dados.chamada_linha or "Não especificada"),
            ("Valor", dados.chamada_valor or "Não especificado"),
            ("Prazo", dados.chamada_prazo or "Não especificado"),
            ("URL", dados.chamada_url or "N/A"),
        ]
        
        for i, (campo, valor) in enumerate(campos_chamada):
            tabela_chamada.rows[i].cells[0].text = campo
            tabela_chamada.rows[i].cells[1].text = str(valor)
        
        doc.add_paragraph()
        
        doc.add_heading("QUALIDADE DA PROPOSTA", level=1)
        if det.pontuacao_total is None:
            doc.add_paragraph("Pontuação de qualidade indisponível.")
        else:
            status = "Limiar atingido" if det.atingiu_limiar_qualidade else "Abaixo do limiar"
            doc.add_paragraph(f"{det.pontuacao_total:.2f}/100 · {status} ({det.limiar:g})")

            tabela_pontos = doc.add_table(rows=1, cols=4)
            tabela_pontos.style = "Table Grid"
            for cell, label in zip(
                tabela_pontos.rows[0].cells, ("Componente", "Pontos", "Máximo", "Percentual")
            ):
                cell.text = label
            for nome, pontos, maximo, percentual in self._componentes_qualidade(det):
                for cell, value in zip(
                    tabela_pontos.add_row().cells,
                    (nome, f"{pontos:.2f}", str(maximo), f"{percentual:.1f}%"),
                ):
                    cell.text = value

        # ===== TOP-5 PROJETOS SIMILARES =====
        doc.add_heading("🔍 TOP-5 PROJETOS SIMILARES", level=1)
        
        for proj in det.projetos_similares:
            p = doc.add_paragraph()
            p.add_run(f"{proj.posicao}. {proj.nome}").bold = True
            p.add_run(f" ({proj.similaridade*100:.1f}% similaridade)")
            
            if proj.coordenador:
                doc.add_paragraph(f"   Coordenador: {proj.coordenador}")
            if proj.valor:
                doc.add_paragraph(f"   Valor: {proj.valor}")
            
            doc.add_paragraph(f"   Trecho: \"{self._truncar(proj.trecho_relevante, 300)}\"")
            doc.add_paragraph()
        
        doc.add_heading("ELEGIBILIDADE", level=1)
        doc.add_paragraph(STATUS_ELEGIBILIDADE_PT[det.elegibilidade.status])
        for criterio in det.elegibilidade.criterios:
            status = STATUS_CRITERIO_PT[criterio.status]
            doc.add_heading(f"{criterio.id} · {criterio.descricao} · {status}", level=2)
            for texto in (
                criterio.fonte_edital,
                criterio.trecho_edital,
                criterio.evidencia,
                criterio.fonte_evidencia,
            ):
                if texto:
                    doc.add_paragraph(texto)
        if det.elegibilidade.referencia:
            doc.add_paragraph(f"Referência da revisão: {det.elegibilidade.referencia}")

        # ===== COMPARATIVO (se houver reescrita) =====
        if dados.proposta_reescrita:
            doc.add_heading("📝 COMPARATIVO: ORIGINAL vs REESCRITA", level=1)
            
            doc.add_heading("Proposta Original:", level=2)
            doc.add_paragraph(self._truncar(dados.proposta_original, 1000))
            
            doc.add_heading("Proposta Reescrita:", level=2)
            doc.add_paragraph(self._truncar(dados.proposta_reescrita, 2000))
            
            doc.add_paragraph(f"Iterações de reescrita: {dados.iteracoes_reescrita}")
        
        # ===== RODAPÉ =====
        doc.add_paragraph()
        doc.add_paragraph("─" * 60)
        doc.add_paragraph(f"Relatório gerado pelo Sistema Fundep Score Ideation v{dados.versao_sistema}")
        doc.add_paragraph(f"Data/Hora: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}")
        
        # Salvar
        arquivo_docx = self._gerar_nome_arquivo(dados, "docx")
        doc.save(str(arquivo_docx))
        
        logger.info("Relatório DOCX gerado", arquivo=str(arquivo_docx))
        return arquivo_docx
    
    def gerar_relatorio(
        self,
        dados: DadosRelatorio,
        formatos: list[str] = None
    ) -> dict[str, Path]:
        """
        Gera relatório nos formatos especificados.
        
        Args:
            dados: Dados do relatório
            formatos: Lista de formatos ["pdf", "docx"]. Default: ambos
            
        Returns:
            Dicionário {formato: caminho_arquivo}
        """
        if formatos is None:
            formatos = ["pdf", "docx"]
        
        arquivos = {}
        
        for formato in formatos:
            try:
                if formato.lower() == "pdf":
                    arquivos["pdf"] = self.gerar_pdf(dados)
                elif formato.lower() == "docx":
                    arquivos["docx"] = self.gerar_docx(dados)
                else:
                    logger.warning(f"Formato não suportado: {formato}")
            except ImportError as e:
                logger.warning(f"Não foi possível gerar {formato}: {e}")
            except Exception as e:
                logger.error(f"Erro ao gerar {formato}: {e}")
        
        return arquivos


# Template HTML padrão (fallback se arquivo não existir)
TEMPLATE_HTML_PADRAO = """
<!DOCTYPE html>
<html lang="pt-BR">
<head>
    <meta charset="UTF-8">
    <title>Relatório de Análise - Fundep</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
            color: #333;
        }
        h1 { color: #1a5f7a; border-bottom: 2px solid #1a5f7a; padding-bottom: 10px; }
        h2 { color: #2c7da0; margin-top: 30px; }
        .score-box {
            background: linear-gradient(135deg, #1a5f7a, #2c7da0);
            color: white;
            padding: 20px;
            border-radius: 10px;
            text-align: center;
            margin: 20px 0;
        }
        .score-big { font-size: 48px; font-weight: bold; }
        .aprovado { color: #2ecc71; }
        .reprovado { color: #e74c3c; }
        table { width: 100%; border-collapse: collapse; margin: 15px 0; }
        th, td { border: 1px solid #ddd; padding: 10px; text-align: left; }
        th { background: #f5f5f5; }
        .projeto-similar {
            background: #f9f9f9;
            padding: 15px;
            margin: 10px 0;
            border-left: 4px solid #2c7da0;
        }
        .criterio { margin: 10px 0; }
        .atendido { color: #27ae60; }
        .nao-atendido { color: #e74c3c; }
        .trecho { font-style: italic; color: #666; margin-top: 5px; }
        .footer { margin-top: 40px; padding-top: 20px; border-top: 1px solid #ddd; font-size: 12px; color: #888; }
    </style>
</head>
<body>
    <h1>📊 RELATÓRIO DE ANÁLISE DE PROPOSTA</h1>
    <p><strong>FUNDEP / Programa MOVER</strong></p>
    <p>Data da Análise: {{ dados.data_analise.strftime('%d/%m/%Y às %H:%M') }}</p>

    <h2>📋 Chamada Pública Selecionada</h2>
    <table>
        <tr><th>Título</th><td>{{ dados.chamada_titulo }}</td></tr>
        <tr><th>Linha</th><td>{{ dados.chamada_linha or 'Não especificada' }}</td></tr>
        <tr><th>Valor</th><td>{{ dados.chamada_valor or 'Não especificado' }}</td></tr>
        <tr><th>Prazo</th><td>{{ dados.chamada_prazo or 'Não especificado' }}</td></tr>
    </table>

    <h2>Qualidade da Proposta</h2>
    {% if det.pontuacao_total is none %}
    <p>Pontuação de qualidade indisponível.</p>
    {% else %}
    <p>{{ det.pontuacao_total|formatar_numero(2) }}/100 ·
        {{ 'Limiar atingido' if det.atingiu_limiar_qualidade else 'Abaixo do limiar' }}
        ({{ det.limiar }})</p>
    <table>
        <tr><th>Componente</th><th>Pontos</th><th>Máximo</th><th>Percentual</th></tr>
        {% for nome, pontos, maximo, percentual in componentes %}
        <tr>
            <td>{{ nome }}</td>
            <td>{{ pontos|formatar_numero(2) }}</td>
            <td>{{ maximo }}</td>
            <td>{{ percentual|formatar_percentual }}</td>
        </tr>
        {% endfor %}
    </table>
    {% endif %}

    <h2>🔍 Top-5 Projetos Similares</h2>
    {% for proj in det.projetos_similares %}
    <div class="projeto-similar">
        <strong>{{ proj.posicao }}. {{ proj.nome }}</strong>
        ({{ (proj.similaridade * 100)|formatar_percentual }} similaridade)
        {% if proj.coordenador %}<br>Coordenador: {{ proj.coordenador }}{% endif %}
        {% if proj.valor %}<br>Valor: {{ proj.valor }}{% endif %}
        <div class="trecho">"{{ proj.trecho_relevante|truncar(300) }}"</div>
    </div>
    {% endfor %}

    <h2>Elegibilidade</h2>
    <p><strong>{{ status_elegibilidade[det.elegibilidade.status] }}</strong></p>
    {% for criterio in det.elegibilidade.criterios %}
    <div class="criterio">
        <strong>{{ criterio.id }} · {{ criterio.descricao }} · {{ status_criterio[criterio.status] }}</strong>
        {% if criterio.fonte_edital %}<br>{{ criterio.fonte_edital }}{% endif %}
        {% if criterio.trecho_edital %}<br>{{ criterio.trecho_edital }}{% endif %}
        <br>{{ criterio.evidencia }}
        {% if criterio.fonte_evidencia %}<br>{{ criterio.fonte_evidencia }}{% endif %}
    </div>
    {% endfor %}
    {% if det.elegibilidade.referencia %}
    <p>Referência da revisão: {{ det.elegibilidade.referencia }}</p>
    {% endif %}

    {% if dados.proposta_reescrita %}
    <h2>📝 Comparativo: Original vs Reescrita</h2>
    <h3>Proposta Original:</h3>
    <p>{{ dados.proposta_original|truncar(1000) }}</p>
    <h3>Proposta Reescrita:</h3>
    <p>{{ dados.proposta_reescrita|truncar(2000) }}</p>
    <p><em>Iterações de reescrita: {{ dados.iteracoes_reescrita }}</em></p>
    {% endif %}

    <div class="footer">
        <p>Relatório gerado pelo Sistema Fundep Score Ideation v{{ dados.versao_sistema }}</p>
        <p>Data/Hora: {{ agora.strftime('%d/%m/%Y %H:%M:%S') }}</p>
    </div>
</body>
</html>
"""
