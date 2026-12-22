"""
Calculadora de Pontuação de Propostas.

Implementa o sistema de pontuação multi-fator:
- Alinhamento com Chamada: 35 pontos (similaridade cosseno com áreas temáticas)
- Similaridade Histórica: 40 pontos (top-5 projetos via FAISS)
- Elegibilidade: 25 pontos (checklist de requisitos)
"""

import re
import numpy as np
import structlog
from typing import Optional
from dataclasses import dataclass, field

from openai import AzureOpenAI

from src.config.settings import get_settings

logger = structlog.get_logger(__name__)

# Default classification for innovation scoring
_DEFAULT_CLASSIFICACAO = "Evolução"
_DEFAULT_MULTIPLICADOR = 0.75


@dataclass
class DetalheCriterio:
    """Detalhe de um critério de elegibilidade."""
    nome: str
    descricao: str
    atendido: bool
    confianca: float  # 0.0 a 1.0
    pontos: float
    maximo: float
    evidencia: str


@dataclass
class DetalheAlinhamento:
    """Detalhe do alinhamento com uma área temática."""
    area: str
    similaridade: float
    peso: float
    contribuicao: float


@dataclass
class DetalheProjetoSimilar:
    """Detalhe de um projeto similar encontrado."""
    posicao: int
    nome: str
    coordenador: Optional[str]
    objetivo: Optional[str]
    valor: Optional[str]
    similaridade: float
    peso: float
    contribuicao: float
    trecho_relevante: str
    url: Optional[str]


@dataclass
class DetalheConformidadeEstrutural:
    """Detalhe de conformidade estrutural com projetos aprovados."""
    secao: str
    descricao: str
    presente: bool
    peso: float
    contribuicao: float
    evidencia: str


@dataclass
class DetalheInovacao:
    """Detalhe da avaliação de inovação/originalidade."""
    projeto_comparado: str
    similaridade_embedding: float
    classificacao: str  # Original, Evolução, Variação, Duplicata
    score_inovacao: float  # 0.0 a 1.0
    justificativa: str
    url_projeto: Optional[str] = None


@dataclass
class DetalhamentoPontuacao:
    """Detalhamento completo da pontuação."""
    # Pontuação geral
    pontuacao_total: float
    aprovado: bool
    limiar: float = 80.0
    
    # Componente A: Alinhamento com Chamada (35 pts)
    pontos_alinhamento: float = 0.0
    maximo_alinhamento: float = 35.0
    percentual_alinhamento: float = 0.0
    detalhes_alinhamento: list[DetalheAlinhamento] = field(default_factory=list)
    alinhamento_tematico: float = 0.0  # Sub-score: áreas temáticas
    alinhamento_chamada_completa: float = 0.0  # Sub-score: texto completo
    
    # Componente B1: Conformidade Estrutural (15 pts) - POSITIVO
    pontos_conformidade: float = 0.0
    maximo_conformidade: float = 15.0
    percentual_conformidade: float = 0.0
    detalhes_conformidade: list[DetalheConformidadeEstrutural] = field(default_factory=list)
    
    # Componente B2: Avaliação de Inovação (25 pts) - PENALIZAÇÃO
    pontos_inovacao: float = 0.0
    maximo_inovacao: float = 25.0
    percentual_inovacao: float = 0.0
    classificacao_inovacao: str = "Original"  # Original, Evolução, Variação, Duplicata
    detalhes_inovacao: list[DetalheInovacao] = field(default_factory=list)
    
    # Componente B (Legado): Similaridade Histórica (40 pts) - DEPRECATED
    pontos_similaridade: float = 0.0
    maximo_similaridade: float = 40.0
    percentual_similaridade: float = 0.0
    projetos_similares: list[DetalheProjetoSimilar] = field(default_factory=list)
    
    # Componente C: Elegibilidade (25 pts)
    pontos_elegibilidade: float = 0.0
    maximo_elegibilidade: float = 25.0
    percentual_elegibilidade: float = 0.0
    criterios_elegibilidade: list[DetalheCriterio] = field(default_factory=list)
    
    def to_dict(self) -> dict:
        """Converte para dicionário."""
        return {
            "pontuacao_total": round(self.pontuacao_total, 2),
            "aprovado": self.aprovado,
            "limiar": self.limiar,
            "alinhamento": {
                "pontos": round(self.pontos_alinhamento, 2),
                "maximo": self.maximo_alinhamento,
                "percentual": round(self.percentual_alinhamento, 1),
                "alinhamento_tematico": round(self.alinhamento_tematico, 2),
                "alinhamento_chamada_completa": round(self.alinhamento_chamada_completa, 2),
                "detalhes": [
                    {
                        "area": d.area,
                        "similaridade": round(d.similaridade, 3),
                        "peso": round(d.peso, 3),
                        "contribuicao": round(d.contribuicao, 3)
                    }
                    for d in self.detalhes_alinhamento
                ]
            },
            "conformidade_estrutural": {
                "pontos": round(self.pontos_conformidade, 2),
                "maximo": self.maximo_conformidade,
                "percentual": round(self.percentual_conformidade, 1),
                "detalhes": [
                    {
                        "secao": d.secao,
                        "descricao": d.descricao,
                        "presente": d.presente,
                        "peso": round(d.peso, 2),
                        "contribuicao": round(d.contribuicao, 2),
                        "evidencia": d.evidencia
                    }
                    for d in self.detalhes_conformidade
                ]
            },
            "inovacao": {
                "pontos": round(self.pontos_inovacao, 2),
                "maximo": self.maximo_inovacao,
                "percentual": round(self.percentual_inovacao, 1),
                "classificacao": self.classificacao_inovacao,
                "detalhes": [
                    {
                        "projeto": d.projeto_comparado,
                        "similaridade_embedding": round(d.similaridade_embedding, 3),
                        "classificacao": d.classificacao,
                        "score": round(d.score_inovacao, 3),
                        "justificativa": d.justificativa,
                        "url": d.url_projeto
                    }
                    for d in self.detalhes_inovacao
                ]
            },
            "similaridade_legado": {
                "pontos": round(self.pontos_similaridade, 2),
                "maximo": self.maximo_similaridade,
                "percentual": round(self.percentual_similaridade, 1),
                "projetos": [
                    {
                        "posicao": p.posicao,
                        "nome": p.nome,
                        "coordenador": p.coordenador,
                        "objetivo": p.objetivo,
                        "valor": p.valor,
                        "similaridade": round(p.similaridade, 3),
                        "peso": round(p.peso, 3),
                        "contribuicao": round(p.contribuicao, 3),
                        "trecho": p.trecho_relevante[:200] + "..." if len(p.trecho_relevante) > 200 else p.trecho_relevante,
                        "url": p.url
                    }
                    for p in self.projetos_similares
                ]
            },
            "elegibilidade": {
                "pontos": round(self.pontos_elegibilidade, 2),
                "maximo": self.maximo_elegibilidade,
                "percentual": round(self.percentual_elegibilidade, 1),
                "criterios": [
                    {
                        "nome": c.nome,
                        "descricao": c.descricao,
                        "atendido": c.atendido,
                        "confianca": round(c.confianca, 2),
                        "pontos": round(c.pontos, 2),
                        "maximo": c.maximo,
                        "evidencia": c.evidencia
                    }
                    for c in self.criterios_elegibilidade
                ]
            }
        }


class CalculadoraPontuacao:
    """
    Calculadora de pontuação para propostas de projetos.
    
    Sistema de pontuação:
    - Alinhamento com Chamada: 35 pontos (similaridade cosseno)
    - Similaridade Histórica: 40 pontos (FAISS inner product)
    - Elegibilidade: 25 pontos (checklist keywords)
    
    Total: 100 pontos | Limiar de aprovação: 80 pontos
    """
    
    # Pesos por posição para top-5 projetos
    PESOS_POSICAO = {
        1: 0.35,  # Melhor match = 35% do peso
        2: 0.25,  # Segundo = 25%
        3: 0.20,  # Terceiro = 20%
        4: 0.12,  # Quarto = 12%
        5: 0.08   # Quinto = 8%
    }
    
    # Critérios de elegibilidade com keywords
    CRITERIOS_ELEGIBILIDADE = {
        "parceria_ict": {
            "peso": 8,
            "descricao": "Parceria com ICT (Universidade/Instituto de Pesquisa)",
            "keywords": [
                "universidade", "ufmg", "usp", "unicamp", "ufrj", "ufscar",
                "instituto", "pesquisa", "ict", "instituição científica",
                "inpe", "inpa", "fiocruz", "embrapa", "cnpq", "capes"
            ]
        },
        "parceria_empresa": {
            "peso": 7,
            "descricao": "Parceria com empresa do setor automotivo",
            "keywords": [
                "empresa", "indústria", "montadora", "sistemista", "autopeças",
                "parceiro industrial", "contrapartida", "setor privado",
                "stellantis", "volkswagen", "toyota", "honda", "gm", "ford",
                "bosch", "continental", "denso", "marelli"
            ]
        },
        "valor_adequado": {
            "peso": 5,
            "descricao": "Valor solicitado dentro do limite da chamada",
            "tipo": "valor",
            "keywords": ["milhão", "milhões", "r$", "reais", "mil"]
        },
        "prazo_execucao": {
            "peso": 3,
            "descricao": "Prazo de execução adequado (12-36 meses)",
            "keywords": [
                "meses", "anos", "duração", "cronograma", "prazo",
                "12 meses", "18 meses", "24 meses", "36 meses"
            ]
        },
        "area_tematica": {
            "peso": 2,
            "descricao": "Menciona área temática relevante",
            "keywords": [
                "mobilidade", "elétrico", "sustentável", "descarbonização",
                "inovação", "tecnologia", "conectividade", "v2x",
                "bateria", "hidrogênio", "biocombustível", "etanol"
            ]
        }
    }
    
    def __init__(self, limiar: float = 80.0):
        """
        Inicializa a calculadora.
        
        Args:
            limiar: Pontuação mínima para aprovação (default: 80)
        """
        self.settings = get_settings()
        self.limiar = limiar
        self._client: Optional[AzureOpenAI] = None
    
    @property
    def client(self) -> AzureOpenAI:
        """Obtém cliente Azure OpenAI (lazy initialization)."""
        if self._client is None:
            self._client = AzureOpenAI(
                api_key=self.settings.azure_openai_api_key,
                api_version=self.settings.azure_openai_api_version,
                azure_endpoint=self.settings.azure_openai_endpoint
            )
        return self._client
    
    # text-embedding-3-large has an 8,191 token limit.
    # ~3.3 chars/token for Portuguese → 25,000 chars ≈ 7,575 tokens (safe margin).
    _MAX_EMBED_CHARS = 25_000

    def _embed_texto(self, texto: str) -> list[float]:
        """Gera embedding para um texto usando Azure OpenAI."""
        if len(texto) > self._MAX_EMBED_CHARS:
            logger.warning(
                "Texto truncado para caber no limite de tokens do modelo de embedding",
                original_len=len(texto),
                truncated_to=self._MAX_EMBED_CHARS,
            )
            texto = texto[: self._MAX_EMBED_CHARS]
        response = self.client.embeddings.create(
            input=[texto],
            model=self.settings.azure_openai_embedding_deployment,
            dimensions=self.settings.embedding_dimensions
        )
        return response.data[0].embedding
    
    def _similaridade_cosseno(self, vec_a: list[float], vec_b: list[float]) -> float:
        """Calcula similaridade cosseno entre dois vetores."""
        a = np.array(vec_a)
        b = np.array(vec_b)
        
        norma_a = np.linalg.norm(a)
        norma_b = np.linalg.norm(b)
        
        if norma_a == 0 or norma_b == 0:
            return 0.0
        
        return float(np.dot(a, b) / (norma_a * norma_b))
    
    def _softmax(self, valores: list[float], temperatura: float = 0.5) -> list[float]:
        """Aplica softmax com temperatura para calcular pesos."""
        arr = np.array(valores) / temperatura
        exp_arr = np.exp(arr - np.max(arr))  # Estabilidade numérica
        return (exp_arr / exp_arr.sum()).tolist()
    
    def calcular_alinhamento_chamada(
        self,
        proposta: str,
        areas_tematicas: list[str],
        chamada_texto_completo: Optional[str] = None
    ) -> tuple[float, float, float, list[DetalheAlinhamento]]:
        """
        Calcula pontuação de alinhamento com a chamada (0-35 pontos).
        
        Técnica: Similaridade cosseno entre embedding da proposta e:
        1. Embeddings das áreas temáticas (40% peso)
        2. Embedding do texto completo da chamada (60% peso)
        
        Args:
            proposta: Texto da proposta do usuário
            areas_tematicas: Lista de áreas temáticas da chamada
            chamada_texto_completo: Texto completo da chamada pública (opcional)
            
        Returns:
            Tupla (pontos_total, score_tematico, score_chamada_completa, detalhes)
        """
        if not areas_tematicas and not chamada_texto_completo:
            logger.warning("Nenhuma área temática ou texto de chamada fornecido")
            return 0.0, 0.0, 0.0, []
        
        # Gerar embedding da proposta (reusado)
        emb_proposta = self._embed_texto(proposta)
        
        # ===== PARTE 1: Alinhamento com áreas temáticas (40%) =====
        score_tematico = 0.0
        detalhes = []
        
        if areas_tematicas:
            similaridades = []
            
            for area in areas_tematicas:
                emb_area = self._embed_texto(area)
                sim = self._similaridade_cosseno(emb_proposta, emb_area)
                similaridades.append(sim)
            
            # Calcular pesos via softmax (áreas mais similares têm mais peso)
            pesos = self._softmax(similaridades, temperatura=0.5)
            
            # Score ponderado para áreas temáticas
            score_tematico = sum(s * p for s, p in zip(similaridades, pesos))
            
            # Montar detalhes
            for i, (area, sim, peso) in enumerate(zip(areas_tematicas, similaridades, pesos)):
                detalhes.append(DetalheAlinhamento(
                    area=area,
                    similaridade=sim,
                    peso=peso,
                    contribuicao=sim * peso
                ))
            
            # Ordenar por contribuição
            detalhes.sort(key=lambda x: x.contribuicao, reverse=True)
        
        # ===== PARTE 2: Alinhamento com texto completo da chamada (60%) =====
        score_chamada_completa = 0.0
        
        if chamada_texto_completo and chamada_texto_completo.strip():
            emb_chamada = self._embed_texto(chamada_texto_completo)
            score_chamada_completa = self._similaridade_cosseno(emb_proposta, emb_chamada)
            
            # Adicionar detalhe para chamada completa
            detalhes.append(DetalheAlinhamento(
                area="Texto Completo da Chamada",
                similaridade=score_chamada_completa,
                peso=0.6,  # 60% do peso final
                contribuicao=score_chamada_completa * 0.6
            ))
        
        # ===== AGREGAÇÃO FINAL =====
        # Se ambos existem: 40% temático + 60% chamada completa
        # Se só temático existe: 100% temático
        # Se só chamada completa existe: 100% chamada completa
        if areas_tematicas and chamada_texto_completo:
            score_final = (0.4 * score_tematico) + (0.6 * score_chamada_completa)
        elif areas_tematicas:
            score_final = score_tematico
        else:
            score_final = score_chamada_completa
        
        # Converter para escala 0-35
        pontos = score_final * 35.0
        
        logger.debug(
            "Alinhamento calculado",
            score_tematico=score_tematico,
            score_chamada_completa=score_chamada_completa,
            score_final=score_final,
            pontos=pontos
        )
        
        return pontos, score_tematico, score_chamada_completa, detalhes
    
    def calcular_similaridade_historica(
        self,
        projetos_similares: list[tuple[dict, float]]
    ) -> tuple[float, list[DetalheProjetoSimilar]]:
        """
        Calcula pontuação de similaridade histórica (0-40 pontos).
        
        Técnica: Ponderação por posição dos top-5 projetos retornados
        pelo FAISS (inner product = cosseno para vetores normalizados).
        
        Args:
            projetos_similares: Lista de (metadata, score) do FAISS, ordenada por score
            
        Returns:
            Tupla (pontos, detalhes)
        """
        if not projetos_similares:
            logger.warning("Nenhum projeto similar fornecido")
            return 0.0, []
        
        # Usar até top-5
        top5 = projetos_similares[:5]
        
        score_ponderado = 0.0
        detalhes = []
        
        for posicao, (metadata, similaridade) in enumerate(top5, 1):
            peso = self.PESOS_POSICAO.get(posicao, 0.05)
            contribuicao = similaridade * peso
            score_ponderado += contribuicao
            
            # Extrair informações do metadata
            detalhes.append(DetalheProjetoSimilar(
                posicao=posicao,
                nome=metadata.get("title", metadata.get("source_file", "Projeto sem nome")),
                coordenador=metadata.get("coordinator"),
                objetivo=metadata.get("objective"),
                valor=metadata.get("funding"),
                similaridade=similaridade,
                peso=peso,
                contribuicao=contribuicao,
                trecho_relevante=metadata.get("text", "")[:500],
                url=metadata.get("url", metadata.get("source_url"))
            ))
        
        # Converter para escala 0-40
        pontos = score_ponderado * 40.0
        
        logger.debug(
            "Similaridade histórica calculada",
            score_ponderado=score_ponderado,
            pontos=pontos,
            projetos=len(top5)
        )
        
        return pontos, detalhes
    
    @staticmethod
    def _keyword_match_result(
        keywords: list[str], proposta_lower: str
    ) -> tuple[bool, float, str]:
        """Evaluate keyword matches and return (atendido, confianca, evidencia)."""
        matches = [kw for kw in keywords if kw.lower() in proposta_lower]
        if not matches:
            return False, 0.0, "Nenhuma evidência encontrada"

        confianca_map = {1: 0.5, 2: 0.75}
        confianca = confianca_map.get(len(matches), 1.0)
        evidencia = f"Palavras encontradas: {', '.join(matches[:5])}"
        return True, confianca, evidencia

    def _check_valor_criterio(
        self, proposta: str, chamada: dict
    ) -> tuple[bool, float, str] | None:
        """Check valor_adequado criterion against chamada limits."""
        valor_proposta = self._extrair_valor(proposta)
        valor_max = self._extrair_valor(chamada.get("valor_por_projeto", ""))
        if not (valor_proposta and valor_max):
            return None
        if valor_proposta <= valor_max:
            return True, 1.0, f"R$ {valor_proposta:,.0f} ≤ R$ {valor_max:,.0f}"
        return False, 0.0, f"R$ {valor_proposta:,.0f} > limite R$ {valor_max:,.0f}"

    def calcular_elegibilidade(
        self,
        proposta: str,
        chamada: Optional[dict] = None
    ) -> tuple[float, list[DetalheCriterio]]:
        """
        Calcula pontuação de elegibilidade (0-25 pontos).
        
        Técnica: Verificação de keywords por critério com cálculo
        de confiança baseado em quantidade de matches.
        """
        proposta_lower = proposta.lower()
        pontos_total = 0.0
        detalhes = []
        
        for criterio_id, config in self.CRITERIOS_ELEGIBILIDADE.items():
            peso = config["peso"]
            descricao = config["descricao"]
            keywords = config.get("keywords", [])
            
            atendido, confianca, evidencia = self._keyword_match_result(
                keywords, proposta_lower
            )
            
            # Special check for valor adequado
            if criterio_id == "valor_adequado" and chamada:
                result = self._check_valor_criterio(proposta, chamada)
                if result is not None:
                    atendido, confianca, evidencia = result
            
            pontos_criterio = peso * confianca if atendido else 0
            pontos_total += pontos_criterio
            
            detalhes.append(DetalheCriterio(
                nome=criterio_id.replace("_", " ").title(),
                descricao=descricao,
                atendido=atendido,
                confianca=confianca,
                pontos=pontos_criterio,
                maximo=peso,
                evidencia=evidencia
            ))
        
        logger.debug(
            "Elegibilidade calculada",
            pontos=pontos_total,
            criterios_atendidos=sum(1 for d in detalhes if d.atendido)
        )
        
        return pontos_total, detalhes
    
    def _extrair_valor(self, texto: str) -> Optional[float]:
        """Extrai valor monetário do texto."""
        if not texto:
            return None
        
        texto = texto.lower()
        
        # Padrão: R$ X milhão/milhões
        match = re.search(r'r?\$?\s*([\d.,]+)\s*(milhão|milhões|mi)', texto)
        if match:
            valor_str = match.group(1).replace(".", "").replace(",", ".")
            try:
                return float(valor_str) * 1_000_000
            except ValueError:
                pass
        
        # Padrão: R$ X.XXX.XXX
        match = re.search(r'r?\$?\s*([\d.]+(?:,\d{2})?)', texto)
        if match:
            valor_str = match.group(1).replace(".", "").replace(",", ".")
            try:
                valor = float(valor_str)
                if valor > 1000:  # Provavelmente em reais
                    return valor
            except ValueError:
                pass
        
        return None
    
    def calcular_conformidade_estrutural(
        self,
        proposta: str,
        _projetos_similares: list[tuple[dict, float]] = None,
    ) -> tuple[float, list[DetalheConformidadeEstrutural]]:
        """
        Calcula pontuação de conformidade estrutural (0-15 pontos).
        
        Avalia se a proposta segue a estrutura e formato de projetos aprovados,
        SEM considerar a similaridade de ideação (que é avaliada em calcular_inovacao).
        
        Técnica: Verificação baseada em keywords de seções estruturais e elementos
        de formatação, não em embeddings de conteúdo.
        
        Args:
            proposta: Texto da proposta do usuário
            projetos_similares: Lista de (metadata, score) do FAISS
            
        Returns:
            Tupla (pontos, detalhes)
        """
        proposta_lower = proposta.lower()
        
        # Seções estruturais esperadas em propostas da Fundep
        SECOES_ESTRUTURAIS = {
            "resumo_executivo": {
                "peso": 3.0,
                "descricao": "Resumo Executivo ou Abstract",
                "keywords": ["resumo executivo", "abstract", "resumo", "síntese"]
            },
            "objetivos": {
                "peso": 3.5,
                "descricao": "Objetivos (Geral e Específicos)",
                "keywords": ["objetivo geral", "objetivos específicos", "objetivos", "finalidade"]
            },
            "justificativa": {
                "peso": 2.0,
                "descricao": "Justificativa e Relevância",
                "keywords": ["justificativa", "relevância", "importância", "problema"]
            },
            "metodologia": {
                "peso": 2.5,
                "descricao": "Metodologia ou Plano de Trabalho",
                "keywords": ["metodologia", "método", "plano de trabalho", "abordagem"]
            },
            "resultados_esperados": {
                "peso": 1.5,
                "descricao": "Resultados Esperados e Metas",
                "keywords": ["resultados esperados", "metas", "entregas", "produtos"]
            },
            "cronograma": {
                "peso": 1.0,
                "descricao": "Cronograma de Execução",
                "keywords": ["cronograma", "prazo", "etapas", "fases"]
            },
            "parcerias": {
                "peso": 1.0,
                "descricao": "Parcerias ICT-Empresa",
                "keywords": ["parceria", "ict", "empresa", "cooperação", "contrapartida"]
            },
            "orcamento": {
                "peso": 0.5,
                "descricao": "Orçamento ou Recursos",
                "keywords": ["orçamento", "recursos", "investimento", "financiamento"]
            }
        }
        
        pontos_total = 0.0
        detalhes = []
        
        for secao_id, config in SECOES_ESTRUTURAIS.items():
            peso = config["peso"]
            descricao = config["descricao"]
            keywords = config["keywords"]
            
            # Verificar presença de keywords da seção
            matches = [kw for kw in keywords if kw in proposta_lower]
            presente = len(matches) > 0
            
            if presente:
                # Mais matches = maior confiança na presença da seção
                confianca = min(1.0, len(matches) * 0.4)  # 1 match = 0.4, 3+ matches = 1.0
                contribuicao = peso * confianca
                pontos_total += contribuicao
                evidencia = f"Encontrado: {', '.join(matches[:3])}"
            else:
                confianca = 0.0
                contribuicao = 0.0
                evidencia = "Seção não identificada"
            
            detalhes.append(DetalheConformidadeEstrutural(
                secao=secao_id.replace("_", " ").title(),
                descricao=descricao,
                presente=presente,
                peso=peso,
                contribuicao=contribuicao,
                evidencia=evidencia
            ))
        
        # Normalizar para escala 0-15
        # Máximo possível é soma de todos os pesos
        max_possivel = sum(s["peso"] for s in SECOES_ESTRUTURAIS.values())
        pontos_normalizados = (pontos_total / max_possivel) * 15.0
        
        logger.debug(
            "Conformidade estrutural calculada",
            pontos=pontos_normalizados,
            secoes_presentes=sum(1 for d in detalhes if d.presente)
        )
        
        return pontos_normalizados, detalhes
    
    async def calcular_inovacao(
        self,
        proposta: str,
        projetos_similares: list[tuple[dict, float]],
        chamada_contexto: Optional[str] = None
    ) -> tuple[float, str, list[DetalheInovacao]]:
        """
        Calcula pontuação de inovação/originalidade (0-25 pontos).
        
        Sistema de duas etapas:
        1. Filtro rápido por embedding: identifica projetos com similaridade > 0.85
        2. Análise LLM: classifica a relação como Original/Evolução/Variação/Duplicata
        
        Args:
            proposta: Texto da proposta do usuário
            projetos_similares: Lista de (metadata, score) do FAISS
            chamada_contexto: Contexto da chamada pública (opcional)
            
        Returns:
            Tupla (pontos, classificacao_geral, detalhes)
        """
        if not projetos_similares:
            # Sem projetos para comparar = genuinamente original
            logger.info("Nenhum projeto similar encontrado - proposta considerada original")
            return 25.0, "Original", []
        
        # ===== ETAPA 1: Filtro rápido por embedding =====
        LIMIAR_ALTA_SIMILARIDADE = 0.85
        projetos_alto_overlap = [
            (meta, score) for meta, score in projetos_similares if score > LIMIAR_ALTA_SIMILARIDADE
        ]
        
        if not projetos_alto_overlap:
            # Nenhum projeto com alta similaridade embedding = provavelmente original
            # Mas vamos fazer uma verificação leve com LLM nos top-3
            logger.info("Nenhum projeto com similaridade > 0.85 - fazendo verificação leve")
            projetos_a_verificar = projetos_similares[:3]
        else:
            # Projetos com alta similaridade = precisam análise profunda
            logger.warning(
                f"Encontrados {len(projetos_alto_overlap)} projetos com similaridade > 0.85 - análise LLM necessária"
            )
            projetos_a_verificar = projetos_alto_overlap
        
        # ===== ETAPA 2: Análise LLM =====
        from src.shared.llm import get_chat_llm
        from src.config.prompts import PROMPT_AVALIACAO_INOVACAO_PT
        import json as json_lib
        
        # Preparar contexto dos projetos similares para o LLM
        projetos_context = ""
        for i, (meta, score) in enumerate(projetos_a_verificar, 1):
            titulo = meta.get("title", meta.get("source_file", "Projeto sem nome"))
            objetivo = meta.get("objective", meta.get("text", ""))[:500]
            
            projetos_context += f"""
### Projeto Similar {i}: {titulo}
- **Similaridade Embedding**: {score:.3f}
- **Objetivo**: {objetivo}
- **URL**: {meta.get("url", "N/A")}

"""
        
        # Construir prompt
        prompt_user = PROMPT_AVALIACAO_INOVACAO_PT.format(
            chamada_contexto=chamada_contexto or "Não fornecido",
            proposta_usuario=proposta[:3000],  # Limitar para evitar overflow
            projetos_similares=projetos_context
        )
        
        # Try providers in order: azure_openai (gpt-5.2) → gemini → groq → openrouter
        # Azure OpenAI and Gemini are prioritised because groq/openrouter
        # are blocked on many corporate networks and their connection
        # timeouts waste ~90s each.
        _INOVACAO_PROVIDERS = ["azure_openai", "gemini", "groq", "openrouter"]
        
        response = None
        last_error = None
        for _provider in _INOVACAO_PROVIDERS:
            try:
                llm = get_chat_llm(provider=_provider, temperature=0.2, timeout=60.0)
                messages = [("human", prompt_user)]
                logger.info(f"Tentando avaliação de inovação via {_provider}...")
                response = await llm.ainvoke(messages)
                logger.info(f"Avaliação de inovação via {_provider} concluída com sucesso")
                break
            except Exception as provider_err:
                last_error = provider_err
                logger.warning(f"Provider {_provider} falhou para inovação: {provider_err}")
                continue
        
        if response is None:
            raise RuntimeError(f"Todos os providers falharam para avaliação de inovação. Último erro: {last_error}")
        
        try:
            result = self._parse_inovacao_response(
                response.content, projetos_a_verificar
            )
            return result
        except Exception as e:
            logger.error(f"Erro na avaliação LLM de inovação: {e}")
            return self._inovacao_embedding_fallback(projetos_similares)
    
    @staticmethod
    def _parse_inovacao_response(
        content: str,
        projetos_a_verificar: list[tuple[dict, float]],
    ) -> tuple[float, str, list[DetalheInovacao]]:
        """Parse LLM JSON response for innovation scoring."""
        import json as json_lib

        response_text = content.strip()
        if response_text.startswith("```"):
            response_text = response_text.split("```")[1]
            if response_text.startswith("json"):
                response_text = response_text[4:]
        
        avaliacao = json_lib.loads(response_text)
        
        classificacao_geral = avaliacao.get("classificacao_geral", _DEFAULT_CLASSIFICACAO)
        score_inovacao_llm = avaliacao.get("score_inovacao", 0.75)
        comparacoes = avaliacao.get("comparacoes", [])
        
        detalhes = []
        for comp in comparacoes:
            detalhes.append(DetalheInovacao(
                projeto_comparado=comp.get("projeto_nome", "Desconhecido"),
                similaridade_embedding=next(
                    (score for meta, score in projetos_a_verificar 
                     if meta.get("title", "") == comp.get("projeto_nome", "")),
                    0.0
                ),
                classificacao=comp.get("classificacao", _DEFAULT_CLASSIFICACAO),
                score_inovacao=comp.get("score_inovacao", 0.75),
                justificativa=comp.get("justificativa", ""),
                url_projeto=comp.get("url")
            ))
        
        MAPA_PONTOS = {
            "Original": 1.0,
            "Evolução": 0.75,
            "Variação": 0.35,
            "Duplicata": 0.0,
        }
        
        multiplicador = MAPA_PONTOS.get(classificacao_geral, _DEFAULT_MULTIPLICADOR)
        pontos = multiplicador * 25.0
        
        logger.info(
            "Avaliação de inovação concluída",
            classificacao=classificacao_geral,
            score_llm=score_inovacao_llm,
            pontos=pontos,
        )
        
        return pontos, classificacao_geral, detalhes

    @staticmethod
    def _inovacao_embedding_fallback(
        projetos_similares: list[tuple[dict, float]],
    ) -> tuple[float, str, list[DetalheInovacao]]:
        """Fallback innovation scoring using embedding similarity heuristic."""
        max_score = max(score for _, score in projetos_similares)
            
        if max_score > 0.90:
            classificacao = "Variação"
            pontos = 8.75
        elif max_score > 0.80:
            classificacao = "Evolução"
            pontos = 18.75
        else:
            classificacao = "Original"
            pontos = 25.0
            
        detalhes = [
            DetalheInovacao(
                projeto_comparado=meta.get("title", "Projeto similar"),
                similaridade_embedding=score,
                classificacao=classificacao,
                score_inovacao=1.0 - score,
                justificativa=f"Avaliação automática baseada em similaridade embedding ({score:.3f})",
                url_projeto=meta.get("url")
            )
            for meta, score in projetos_similares[:3]
        ]
            
        return pontos, classificacao, detalhes
    
    async def calcular_pontuacao_completa(
        self,
        proposta: str,
        areas_tematicas: list[str],
        projetos_similares: list[tuple[dict, float]],
        chamada: Optional[dict] = None,
        chamada_texto_completo: Optional[str] = None
    ) -> DetalhamentoPontuacao:
        """
        Calcula a pontuação completa de uma proposta usando o sistema dual-axis.
        
        NOVO SISTEMA (Feb 2026):
        - A: Alinhamento com Chamada (35 pts) - agora com texto completo
        - B1: Conformidade Estrutural (15 pts) - formato/estrutura
        - B2: Avaliação de Inovação (25 pts) - originalidade vs. projetos passados
        - C: Elegibilidade (25 pts) - checklist keywords
        Total: 100 pontos
        
        Args:
            proposta: Texto da proposta do usuário
            areas_tematicas: Áreas temáticas da chamada
            projetos_similares: Top-N projetos do FAISS com scores
            chamada: Dados da chamada (opcional, para verificação de valor)
            chamada_texto_completo: Texto completo da chamada pública (opcional)
            
        Returns:
            DetalhamentoPontuacao com todos os detalhes
        """
        logger.info("Calculando pontuação completa (sistema dual-axis)")
        
        # Componente A: Alinhamento com Chamada (35 pts) - ENHANCED
        pontos_a, score_tematico, score_chamada_completa, detalhes_a = self.calcular_alinhamento_chamada(
            proposta, areas_tematicas, chamada_texto_completo
        )
        
        # Componente B (Legado): Similaridade Histórica (40 pts) - DEPRECATED mas mantido para compatibilidade
        pontos_b_legado, detalhes_b_legado = self.calcular_similaridade_historica(
            projetos_similares
        )
        
        # Componente B1: Conformidade Estrutural (15 pts) - NEW
        pontos_b1, detalhes_b1 = self.calcular_conformidade_estrutural(
            proposta, projetos_similares
        )
        
        # Componente B2: Avaliação de Inovação (25 pts) - NEW
        chamada_contexto = chamada_texto_completo or ""
        pontos_b2, classificacao_inovacao, detalhes_b2 = await self.calcular_inovacao(
            proposta, projetos_similares, chamada_contexto
        )
        
        # Componente C: Elegibilidade (25 pts)
        pontos_c, detalhes_c = self.calcular_elegibilidade(
            proposta, chamada
        )
        
        # Agregação final: A + B1 + B2 + C = 35 + 15 + 25 + 25 = 100
        pontuacao_total = pontos_a + pontos_b1 + pontos_b2 + pontos_c
        
        resultado = DetalhamentoPontuacao(
            pontuacao_total=pontuacao_total,
            aprovado=pontuacao_total >= self.limiar,
            limiar=self.limiar,
            
            # Componente A (enhanced)
            pontos_alinhamento=pontos_a,
            percentual_alinhamento=(pontos_a / 35.0) * 100,
            detalhes_alinhamento=detalhes_a,
            alinhamento_tematico=score_tematico,
            alinhamento_chamada_completa=score_chamada_completa,
            
            # Componente B1: Conformidade Estrutural
            pontos_conformidade=pontos_b1,
            percentual_conformidade=(pontos_b1 / 15.0) * 100,
            detalhes_conformidade=detalhes_b1,
            
            # Componente B2: Inovação
            pontos_inovacao=pontos_b2,
            percentual_inovacao=(pontos_b2 / 25.0) * 100,
            classificacao_inovacao=classificacao_inovacao,
            detalhes_inovacao=detalhes_b2,
            
            # Componente B (Legado) - mantido para compatibilidade
            pontos_similaridade=pontos_b_legado,
            percentual_similaridade=(pontos_b_legado / 40.0) * 100,
            projetos_similares=detalhes_b_legado,
            
            # Componente C
            pontos_elegibilidade=pontos_c,
            percentual_elegibilidade=(pontos_c / 25.0) * 100,
            criterios_elegibilidade=detalhes_c
        )
        
        logger.info(
            "Pontuação calculada (novo sistema)",
            total=pontuacao_total,
            aprovado=resultado.aprovado,
            alinhamento=pontos_a,
            conformidade=pontos_b1,
            inovacao=pontos_b2,
            classificacao_inovacao=classificacao_inovacao,
            elegibilidade=pontos_c
        )
        
        return resultado
