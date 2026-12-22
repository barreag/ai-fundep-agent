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
        timestamp = dados.data_analise.strftime("%Y%m%d_%H%M%S")
        nome_base = f"relatorio_analise_{timestamp}"
        return self.output_dir / f"{nome_base}.{extensao}"
    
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
            agora=datetime.now()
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
        
        # ===== PONTUAÇÃO GERAL =====
        doc.add_heading("📈 PONTUAÇÃO GERAL", level=1)
        
        status = "✅ APROVADO" if det.aprovado else "❌ ABAIXO DO LIMIAR"
        p = doc.add_paragraph()
        p.add_run(f"PONTUAÇÃO: {det.pontuacao_total:.1f}/100 pontos").bold = True
        doc.add_paragraph(f"Status: {status} (limiar: {det.limiar}%)")
        
        # Tabela de componentes
        doc.add_paragraph()
        tabela_pontos = doc.add_table(rows=4, cols=4)
        tabela_pontos.style = 'Table Grid'
        
        # Cabeçalho
        hdr = tabela_pontos.rows[0].cells
        hdr[0].text = "Componente"
        hdr[1].text = "Pontos"
        hdr[2].text = "Máximo"
        hdr[3].text = "Percentual"
        
        componentes = [
            ("Alinhamento com Chamada", det.pontos_alinhamento, 35, det.percentual_alinhamento),
            ("Similaridade Histórica", det.pontos_similaridade, 40, det.percentual_similaridade),
            ("Elegibilidade", det.pontos_elegibilidade, 25, det.percentual_elegibilidade),
        ]
        
        for i, (nome, pontos, maximo, perc) in enumerate(componentes, 1):
            row = tabela_pontos.rows[i].cells
            row[0].text = nome
            row[1].text = f"{pontos:.2f}"
            row[2].text = str(maximo)
            row[3].text = f"{perc:.1f}%"
        
        doc.add_paragraph()
        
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
        
        # ===== CHECKLIST ELEGIBILIDADE =====
        doc.add_heading("✓ CHECKLIST DE ELEGIBILIDADE", level=1)
        
        for criterio in det.criterios_elegibilidade:
            icone = "✅" if criterio.atendido else "❌"
            p = doc.add_paragraph()
            p.add_run(f"{icone} {criterio.nome}").bold = True
            p.add_run(f" ({criterio.pontos:.1f}/{criterio.maximo} pts)")
            
            if criterio.evidencia:
                doc.add_paragraph(f"   {criterio.evidencia}")
        
        doc.add_paragraph()
        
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

    <h2>📈 Pontuação Geral</h2>
    <div class="score-box">
        <div class="score-big">{{ det.pontuacao_total|formatar_numero(1) }}/100</div>
        <div class="{{ 'aprovado' if det.aprovado else 'reprovado' }}">
            {{ '✅ APROVADO' if det.aprovado else '❌ ABAIXO DO LIMIAR' }}
        </div>
        <div style="font-size: 14px; margin-top: 10px;">Limiar: {{ det.limiar }}%</div>
    </div>

    <table>
        <tr>
            <th>Componente</th>
            <th>Pontos</th>
            <th>Máximo</th>
            <th>Percentual</th>
        </tr>
        <tr>
            <td>Alinhamento com Chamada</td>
            <td>{{ det.pontos_alinhamento|formatar_numero(2) }}</td>
            <td>35</td>
            <td>{{ det.percentual_alinhamento|formatar_percentual }}</td>
        </tr>
        <tr>
            <td>Similaridade Histórica</td>
            <td>{{ det.pontos_similaridade|formatar_numero(2) }}</td>
            <td>40</td>
            <td>{{ det.percentual_similaridade|formatar_percentual }}</td>
        </tr>
        <tr>
            <td>Elegibilidade</td>
            <td>{{ det.pontos_elegibilidade|formatar_numero(2) }}</td>
            <td>25</td>
            <td>{{ det.percentual_elegibilidade|formatar_percentual }}</td>
        </tr>
    </table>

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

    <h2>✓ Checklist de Elegibilidade</h2>
    {% for criterio in det.criterios_elegibilidade %}
    <div class="criterio">
        <span class="{{ 'atendido' if criterio.atendido else 'nao-atendido' }}">
            {{ '✅' if criterio.atendido else '❌' }}
        </span>
        <strong>{{ criterio.nome }}</strong>
        ({{ criterio.pontos|formatar_numero(1) }}/{{ criterio.maximo }} pts)
        <br><small>{{ criterio.evidencia }}</small>
    </div>
    {% endfor %}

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
