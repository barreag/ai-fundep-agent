"""LangGraph workflow definitions."""

import asyncio
import structlog
from datetime import datetime, timezone

from langgraph.graph import StateGraph, END

from src.agents.state import IngestionState, ScoringState
from src.agents.nodes import (
    # Ingestion nodes
    search_historical_node,
    scrape_pages_node,
    embed_and_store_node,
    # Scoring nodes
    ingest_project_node,
    embed_query_node,
    faiss_search_node,
    retrieve_context_node,
    rewrite_proposal_node,
)


logger = structlog.get_logger(__name__)


def build_ingestion_graph() -> StateGraph:
    """Build the knowledge base ingestion pipeline.
    
    Pipeline:
        START → search_historical → scrape_pages → embed_and_store → END
    
    Returns:
        Compiled LangGraph StateGraph
    """
    logger.info("Building ingestion graph")
    
    # Create graph with state schema
    graph = StateGraph(IngestionState)
    
    # Add nodes
    graph.add_node("search_historical", search_historical_node)
    graph.add_node("scrape_pages", scrape_pages_node)
    graph.add_node("embed_and_store", embed_and_store_node)
    
    # Define edges
    graph.set_entry_point("search_historical")
    graph.add_edge("search_historical", "scrape_pages")
    graph.add_edge("scrape_pages", "embed_and_store")
    graph.add_edge("embed_and_store", END)
    
    # Compile and return
    return graph.compile()


def build_graph() -> StateGraph:
    """Build the scoring and rewriting pipeline.
    
    Pipeline:
        START → ingest_project → embed_query → faiss_search → retrieve_context → rewrite_proposal → END
    
    Returns:
        Compiled LangGraph StateGraph
    """
    logger.info("Building scoring graph")
    
    # Create graph with state schema
    graph = StateGraph(ScoringState)
    
    # Add nodes
    graph.add_node("ingest_project", ingest_project_node)
    graph.add_node("embed_query", embed_query_node)
    graph.add_node("faiss_search", faiss_search_node)
    graph.add_node("retrieve_context", retrieve_context_node)
    graph.add_node("rewrite_proposal", rewrite_proposal_node)
    
    # Conditional routing based on phase
    def route_after_ingest(state: ScoringState) -> str:
        """Route based on phase after ingestion."""
        phase = state.get("phase", "")
        if phase == "error":
            return END
        return "embed_query"
    
    def route_after_embed(state: ScoringState) -> str:
        """Route based on phase after embedding."""
        phase = state.get("phase", "")
        if phase == "error":
            return END
        return "faiss_search"
    
    def route_after_search(state: ScoringState) -> str:
        """Route based on phase after search."""
        phase = state.get("phase", "")
        if phase == "error":
            return END
        return "retrieve_context"
    
    # Define edges
    graph.set_entry_point("ingest_project")
    
    graph.add_conditional_edges(
        "ingest_project",
        route_after_ingest,
        {
            "embed_query": "embed_query",
            END: END,
        }
    )
    
    graph.add_conditional_edges(
        "embed_query",
        route_after_embed,
        {
            "faiss_search": "faiss_search",
            END: END,
        }
    )
    
    graph.add_conditional_edges(
        "faiss_search",
        route_after_search,
        {
            "retrieve_context": "retrieve_context",
            END: END,
        }
    )
    
    graph.add_edge("retrieve_context", "rewrite_proposal")
    graph.add_edge("rewrite_proposal", END)
    
    # Compile and return
    return graph.compile()


def build_quick_search_graph() -> StateGraph:
    """Build a simplified search-only pipeline (no rewriting).
    
    Pipeline:
        START → ingest_project → embed_query → faiss_search → retrieve_context → END
    
    Useful for quickly finding similar projects without rewriting.
    
    Returns:
        Compiled LangGraph StateGraph
    """
    logger.info("Building quick search graph")
    
    graph = StateGraph(ScoringState)
    
    # Add nodes (without rewrite)
    graph.add_node("ingest_project", ingest_project_node)
    graph.add_node("embed_query", embed_query_node)
    graph.add_node("faiss_search", faiss_search_node)
    graph.add_node("retrieve_context", retrieve_context_node)
    
    # Define edges
    graph.set_entry_point("ingest_project")
    graph.add_edge("ingest_project", "embed_query")
    graph.add_edge("embed_query", "faiss_search")
    graph.add_edge("faiss_search", "retrieve_context")
    graph.add_edge("retrieve_context", END)
    
    return graph.compile()


# =============================================================================
# High-level API
# =============================================================================

async def run_ingestion_pipeline() -> dict:
    """Run the full knowledge base ingestion pipeline.
    
    Returns:
        Final state dict with results
    """
    graph = build_ingestion_graph()
    
    initial_state = {
        "phase": "search",
        "search_results": [],
        "search_urls": [],
        "scraped_pages": [],
        "scraped_count": 0,
        "extracted_projects": [],
        "embedded_count": 0,
        "errors": [],
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    
    logger.info("Starting ingestion pipeline")
    result = await graph.ainvoke(initial_state)
    logger.info("Ingestion pipeline complete",
               embedded=result.get("embedded_count", 0),
               errors=len(result.get("errors", [])))
    
    return result


async def run_scoring_pipeline(
    project_text: str,
    top_k: int = 5
) -> dict:
    """Run the project scoring and rewriting pipeline.
    
    Args:
        project_text: User's project description
        top_k: Number of similar projects to retrieve
        
    Returns:
        Final state dict with similarity results and rewritten proposal
    """
    graph = build_graph()
    
    initial_state = {
        "phase": "ingest",
        "user_project_text": project_text,
        "top_k": top_k,
        "query_embedding": None,
        "similar_project_ids": [],
        "similarity_scores": [],
        "similar_projects": [],
        "rewritten_proposal": "",
        "errors": [],
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    
    logger.info("Starting scoring pipeline", top_k=top_k)
    result = await graph.ainvoke(initial_state)
    logger.info("Scoring pipeline complete",
               similar_found=len(result.get("similar_projects", [])),
               errors=len(result.get("errors", [])))
    
    return result


async def run_quick_search(
    project_text: str,
    top_k: int = 5
) -> dict:
    """Run quick similarity search without rewriting.
    
    Args:
        project_text: User's project description
        top_k: Number of similar projects to retrieve
        
    Returns:
        State dict with similar projects and scores
    """
    graph = build_quick_search_graph()
    
    initial_state = {
        "phase": "ingest",
        "user_project_text": project_text,
        "top_k": top_k,
        "query_embedding": None,
        "similar_project_ids": [],
        "similarity_scores": [],
        "similar_projects": [],
        "errors": [],
    }
    
    logger.info("Starting quick search", top_k=top_k)
    result = await graph.ainvoke(initial_state)
    
    return result


# =============================================================================
# Pipeline de Análise de Propostas (Sistema de Pontuação)
# =============================================================================

from src.agents.state import EstadoAnaliseProposta


async def _load_chamadas_from_sync() -> list[dict]:
    """Try loading chamadas from mover_agent sync."""
    from src.integration.mover_sync import SincronizadorMover

    sync = SincronizadorMover()
    await sync.inicializar()
    if sync.precisa_sincronizar():
        await sync.sincronizar()
    chamadas = await sync.listar_chamadas_abertas()
    logger.info(f"Encontradas {len(chamadas)} chamadas via sync")
    return chamadas


async def _build_synthetic_chamada_from_kb() -> list[dict]:
    """Build a synthetic chamada from Knowledge Base chunks."""
    from src.storage.kb_indexer import KnowledgeBaseIndexer

    indexer = KnowledgeBaseIndexer()
    await indexer.initialize()

    results = await indexer.search(
        "Chamada Pública PD&I 02/2025 Agentes de IA Linha VI FUNDEP",
        top_k=20,
    )

    if not results:
        return []

    chamada_texto = "\n\n".join(chunk.text for chunk, _score in results)
    areas_keywords = [
        "Robótica e automação de processos",
        "Sistemas multiagentes para cadeia produtiva",
        "Tecnologia da privacidade e segurança de dados",
        "Manutenção preditiva e diagnóstico inteligente",
        "Simulação e gêmeos digitais",
        "Conformidade legal e regulamentar",
    ]

    chamada_sintetica = {
        "id": "chamada-02-2025-agentes-ia",
        "titulo": "Chamada Pública de PD&I 02/2025 – Agentes de Inteligência Artificial",
        "linha_programa": "Linha VI – Agentes de Inteligência Artificial",
        "url": "https://mover.fundep.ufmg.br/linha6/chamada-02-2025/",
        "areas_tematicas_lista": areas_keywords,
        "areas_tematicas": "; ".join(areas_keywords),
        "valor_total": "R$ 24.000.000,00",
        "valor_maximo": "R$ 2.000.000,00",
        "prazo_submissao": "2025-06-30",
        "status": "aberta",
        "agencia": "FUNDEP",
        "texto_completo": chamada_texto,
        "fonte": "knowledge_base",
    }
    logger.info(
        "Chamada sintética construída a partir da KB",
        chunks_usados=len(results),
        texto_len=len(chamada_texto),
    )
    return [chamada_sintetica]


def _auto_select_chamada(
    chamadas: list[dict], chamada_id: object | None
) -> dict | None:
    """Auto-select a chamada by id or default to the first one."""
    if not chamadas:
        return None

    if chamada_id is not None:
        chamada_id_str = str(chamada_id)
        for c in chamadas:
            if str(c.get("id", "")) == chamada_id_str:
                return c
        logger.info(
            "chamada_id não encontrado, usando primeira disponível",
            chamada_id=chamada_id,
            selecionada=chamadas[0].get("titulo"),
        )
    return chamadas[0]


async def node_carregar_chamadas(state: EstadoAnaliseProposta) -> dict:
    """Nó: Carrega chamadas públicas abertas do mover_agent.

    Attempts to sync with the mover_agent database first.  When no
    chamadas are available from the sync (e.g. the ``public_calls``
    table is empty), falls back to searching the knowledge base for
    chamada-related chunks and constructs a synthetic chamada dict.
    If ``chamada_id`` is present in the state, auto-selects the
    matching chamada into ``chamada_selecionada``.
    """
    logger.info("Carregando chamadas públicas...")

    chamadas_dict: list[dict] = []

    # 1) Try loading from mover_agent sync
    try:
        chamadas_dict = await _load_chamadas_from_sync()
    except Exception as e:
        logger.warning(f"Sync não disponível, usando fallback: {e}")

    # 2) Fallback: build a synthetic chamada from Knowledge Base
    if not chamadas_dict:
        logger.info("Nenhuma chamada via sync – buscando na knowledge base...")
        try:
            chamadas_dict = await _build_synthetic_chamada_from_kb()
        except Exception as e:
            logger.error(f"Fallback KB também falhou: {e}")

    # 3) Auto-select chamada
    chamada_selecionada = _auto_select_chamada(
        chamadas_dict, state.get("chamada_id")
    )

    if chamada_selecionada:
        logger.info(
            "Chamada selecionada",
            titulo=chamada_selecionada.get("titulo"),
        )

    return {
        "fase": "selecionar_chamada",
        "chamadas_disponiveis": chamadas_dict,
        "chamada_selecionada": chamada_selecionada,
    }


async def node_analisar_proposta(state: EstadoAnaliseProposta) -> dict:
    """Nó: Analisa a proposta e calcula pontuação completa."""
    from src.scoring.calculator import CalculadoraPontuacao
    from src.storage.kb_indexer import KnowledgeBaseIndexer

    logger.info("Analisando proposta...")

    proposta = state.get("proposta_atual") or state.get("proposta_original", "")
    chamada = state.get("chamada_selecionada")

    if not proposta:
        return {"fase": "erro", "erros": ["Proposta não fornecida"]}

    try:
        # ------------------------------------------------------------------
        # 1) Initialise the KB indexer and search for similar projects
        # ------------------------------------------------------------------
        indexer = KnowledgeBaseIndexer()
        await indexer.initialize()

        # Search FAISS for projects similar to the proposal
        search_results = await indexer.search(proposta, top_k=5)

        # Convert Chunk objects → (dict, float) for the calculator
        projetos_similares_raw: list[tuple[dict, float]] = [
            (chunk.to_dict(), score) for chunk, score in search_results
        ]

        # ------------------------------------------------------------------
        # 2) Extract áreas temáticas and chamada full-text
        # ------------------------------------------------------------------
        areas_tematicas: list[str] = []
        chamada_texto_completo: str | None = None

        if chamada:
            areas_tematicas = chamada.get("areas_tematicas_lista", [])
            chamada_texto_completo = chamada.get("texto_completo")

        # If the chamada dict has no full text, try KB search
        if not chamada_texto_completo:
            chamada_search = await indexer.search(
                "Chamada Pública PD&I 02/2025 Agentes de IA Linha VI chamada edital",
                top_k=10,
            )
            if chamada_search:
                chamada_texto_completo = "\n\n".join(
                    c.text for c, _s in chamada_search
                )

        # ------------------------------------------------------------------
        # 3) Initialise calculator with the correct constructor
        # ------------------------------------------------------------------
        calculadora = CalculadoraPontuacao(limiar=state.get("limiar", 80.0))

        # ------------------------------------------------------------------
        # 4) Score the proposal (dual-axis system)
        # ------------------------------------------------------------------
        detalhamento = await calculadora.calcular_pontuacao_completa(
            proposta=proposta,
            areas_tematicas=areas_tematicas,
            projetos_similares=projetos_similares_raw,
            chamada=chamada,
            chamada_texto_completo=chamada_texto_completo,
        )
        
        # Converter projetos similares para dict
        projetos_similares = [
            {
                "posicao": p.posicao,
                "nome": p.nome,
                "similaridade": p.similaridade,
                "peso_ponderado": p.peso,
                "contribuicao_pontos": p.contribuicao,
                "trecho_relevante": p.trecho_relevante,
                "coordenador": p.coordenador,
                "valor": p.valor,
            }
            for p in detalhamento.projetos_similares
        ]
        
        # Converter critérios para dict
        criterios = [
            {
                "nome": c.nome,
                "codigo": c.descricao,
                "atendido": c.atendido,
                "pontos": c.pontos,
                "maximo": c.maximo,
                "evidencia": c.evidencia,
            }
            for c in detalhamento.criterios_elegibilidade
        ]
        
        # Registrar no histórico
        historico_entry = {
            "iteracao": state.get("iteracao_atual", 0),
            "pontuacao": detalhamento.pontuacao_total,
            "alinhamento": detalhamento.pontos_alinhamento,
            "conformidade": detalhamento.pontos_conformidade,
            "inovacao": detalhamento.pontos_inovacao,
            "similaridade": detalhamento.pontos_similaridade,
            "elegibilidade": detalhamento.pontos_elegibilidade,
        }
        
        logger.info(f"Pontuação calculada: {detalhamento.pontuacao_total:.1f}/100")
        
        return {
            "fase": "verificar_limiar",
            "pontuacao_atual": detalhamento.pontuacao_total,
            "pontos_alinhamento": detalhamento.pontos_alinhamento,
            "pontos_conformidade": detalhamento.pontos_conformidade,
            "pontos_inovacao": detalhamento.pontos_inovacao,
            "classificacao_inovacao": detalhamento.classificacao_inovacao,
            "pontos_similaridade": detalhamento.pontos_similaridade,
            "pontos_elegibilidade": detalhamento.pontos_elegibilidade,
            "projetos_similares": projetos_similares,
            "criterios_elegibilidade": criterios,
            "aprovado": detalhamento.aprovado,
            "historico_pontuacoes": [historico_entry],
        }
        
    except Exception as e:
        logger.error(f"Erro na análise: {e}")
        return {"fase": "erro", "erros": [f"Erro na análise: {str(e)}"]}


async def node_verificar_limiar(state: EstadoAnaliseProposta) -> dict:
    """Nó: Verifica se atingiu o limiar ou precisa reescrever."""
    await asyncio.sleep(0)  # yield to event loop (LangGraph requires async)
    pontuacao = state.get("pontuacao_atual", 0)
    limiar = state.get("limiar", 80.0)
    iteracao = state.get("iteracao_atual", 0)
    max_iteracoes = state.get("max_iteracoes", 3)
    
    if pontuacao >= limiar:
        logger.info(f"✅ Proposta APROVADA: {pontuacao:.1f}% >= {limiar}%")
        return {
            "fase": "gerar_relatorio",
            "aprovado": True,
        }
    elif iteracao >= max_iteracoes:
        logger.warning(f"⚠️ Máximo de iterações atingido ({max_iteracoes})")
        return {
            "fase": "gerar_relatorio",
            "aprovado": False,
            "gaps_identificados": [f"Pontuação final: {pontuacao:.1f}% (limiar: {limiar}%)"],
        }
    else:
        logger.info(f"🔄 Reescrita necessária: {pontuacao:.1f}% < {limiar}%")
        return {
            "fase": "reescrever",
            "aprovado": False,
        }


async def node_reescrever_proposta(state: EstadoAnaliseProposta) -> dict:
    """Nó: Reescreve a proposta para melhorar a pontuação."""
    from langchain_core.messages import SystemMessage, HumanMessage
    from langchain_google_genai import ChatGoogleGenerativeAI
    from src.config.settings import get_settings
    from src.config.prompts import SISTEMA_ANALISE_PT, TEMPLATE_REESCRITA_PT
    
    logger.info("Reescrevendo proposta...")
    
    settings = get_settings()
    proposta = state.get("proposta_atual") or state.get("proposta_original", "")
    chamada = state.get("chamada_selecionada", {})
    projetos = state.get("projetos_similares", [])
    criterios = state.get("criterios_elegibilidade", [])
    iteracao = state.get("iteracao_atual", 0)
    
    try:
        # Preparar contexto para reescrita
        areas_tematicas = chamada.get("areas_tematicas_lista", [])
        areas_str = "\n".join([f"- {a}" for a in areas_tematicas]) or "Não especificadas"
        
        # Projetos similares formatados
        projetos_str = ""
        for p in projetos[:3]:  # Top-3 para contexto
            projetos_str += f"\n### {p['posicao']}. {p['nome']}\n"
            projetos_str += f"Similaridade: {p['similaridade']*100:.1f}%\n"
            projetos_str += f"Trecho: \"{p['trecho_relevante'][:300]}...\"\n"
        
        # Critérios fracos
        criterios_fracos = [c for c in criterios if not c.get("atendido", True)]
        criterios_str = "\n".join([
            f"- {c['nome']}: {c.get('sugestao', 'Reforçar este aspecto')}"
            for c in criterios_fracos
        ]) or "Todos os critérios atendidos"
        
        # Gaps do histórico
        gaps = state.get("gaps_identificados", [])
        gaps_str = "\n".join([f"- {g}" for g in gaps]) or "Nenhum gap específico identificado"
        
        # Formatar prompt
        prompt_reescrita = TEMPLATE_REESCRITA_PT.format(
            proposta_original=proposta,
            chamada_titulo=chamada.get("titulo", "Não especificada"),
            chamada_linha=chamada.get("linha_programa", "Não especificada"),
            areas_tematicas=areas_str,
            projetos_similares=projetos_str,
            gaps=gaps_str,
            criterios_fracos=criterios_str,
        )
        
        # Chamar LLM para reescrita (auto-selects Groq or Gemini)
        from src.shared.llm import get_chat_llm
        llm = get_chat_llm(
            provider=settings.llm_provider,
            temperature=0.7,
        )
        
        messages = [
            SystemMessage(content=SISTEMA_ANALISE_PT),
            HumanMessage(content=prompt_reescrita),
        ]
        
        response = await llm.ainvoke(messages)
        proposta_reescrita = response.content
        
        logger.info(f"Proposta reescrita (iteração {iteracao + 1})")
        
        return {
            "fase": "analisar",
            "proposta_reescrita": proposta_reescrita,
            "proposta_atual": proposta_reescrita,
            "iteracao_atual": iteracao + 1,
        }
        
    except Exception as e:
        logger.error(f"Erro na reescrita: {e}")
        return {
            "fase": "gerar_relatorio",
            "erros": [f"Erro na reescrita: {str(e)}"],
        }


async def node_gerar_relatorio(state: EstadoAnaliseProposta) -> dict:
    """Nó: Gera relatórios em PDF e DOCX."""
    await asyncio.sleep(0)  # yield to event loop (LangGraph requires async)
    from datetime import datetime, timezone
    from src.reports.gerador import GeradorRelatorio, DadosRelatorio
    from src.scoring.calculator import DetalhamentoPontuacao, DetalheProjetoSimilar, DetalheCriterio
    
    logger.info("Gerando relatórios...")
    
    formatos = state.get("formatos_relatorio", ["pdf", "docx"])
    chamada = state.get("chamada_selecionada") or {}
    
    try:
        # Reconstruir detalhamento
        projetos_similares = [
            DetalheProjetoSimilar(
                posicao=p["posicao"],
                nome=p["nome"],
                similaridade=p["similaridade"],
                peso=p.get("peso_ponderado", 0.0),
                contribuicao=p.get("contribuicao_pontos", 0.0),
                trecho_relevante=p.get("trecho_relevante", ""),
                coordenador=p.get("coordenador"),
                objetivo=p.get("objetivo"),
                valor=p.get("valor"),
                url=p.get("url"),
            )
            for p in state.get("projetos_similares", [])
        ]
        
        criterios = [
            DetalheCriterio(
                nome=c["nome"],
                descricao=c.get("codigo", c.get("descricao", "")),
                atendido=c["atendido"],
                confianca=c.get("confianca", 1.0),
                pontos=c["pontos"],
                maximo=c["maximo"],
                evidencia=c.get("evidencia", ""),
            )
            for c in state.get("criterios_elegibilidade", [])
        ]
        
        detalhamento = DetalhamentoPontuacao(
            pontuacao_total=state.get("pontuacao_atual", 0),
            pontos_alinhamento=state.get("pontos_alinhamento", 0),
            pontos_conformidade=state.get("pontos_conformidade", 0),
            pontos_inovacao=state.get("pontos_inovacao", 0),
            classificacao_inovacao=state.get("classificacao_inovacao", "Original"),
            pontos_similaridade=state.get("pontos_similaridade", 0),
            pontos_elegibilidade=state.get("pontos_elegibilidade", 0),
            limiar=state.get("limiar", 80.0),
            aprovado=state.get("aprovado", False),
            projetos_similares=projetos_similares,
            criterios_elegibilidade=criterios,
        )
        
        # Preparar dados do relatório
        dados = DadosRelatorio(
            titulo_proposta=state.get("titulo_proposta", "Proposta de Projeto"),
            data_analise=datetime.now(),
            chamada_titulo=chamada.get("titulo", "Não selecionada"),
            chamada_linha=chamada.get("linha_programa"),
            chamada_valor=chamada.get("valor_maximo"),
            chamada_prazo=str(chamada.get("prazo_inscricao")) if chamada.get("prazo_inscricao") else None,
            chamada_url=chamada.get("url"),
            proposta_original=state.get("proposta_original", ""),
            proposta_reescrita=state.get("proposta_reescrita"),
            detalhamento=detalhamento,
            iteracoes_reescrita=state.get("iteracao_atual", 0),
        )
        
        # Gerar relatórios
        gerador = GeradorRelatorio()
        arquivos = gerador.gerar_relatorio(dados, formatos)
        
        resultado = {
            "fase": "finalizado",
            "finalizado_em": datetime.now().isoformat(),
        }
        
        if "pdf" in arquivos:
            resultado["arquivo_pdf"] = str(arquivos["pdf"])
        if "docx" in arquivos:
            resultado["arquivo_docx"] = str(arquivos["docx"])
        
        logger.info(f"Relatórios gerados: {list(arquivos.keys())}")
        return resultado
        
    except Exception as e:
        logger.error(f"Erro ao gerar relatório: {e}")
        return {
            "fase": "finalizado",
            "erros": [f"Erro ao gerar relatório: {str(e)}"],
            "finalizado_em": datetime.now().isoformat(),
        }


def build_analysis_graph() -> StateGraph:
    """
    Constrói o pipeline de análise de propostas com reescrita iterativa.
    
    Pipeline:
        START → carregar_chamadas → analisar → verificar_limiar 
                                              ↓ (aprovado)     ↓ (reescrever)
                                       gerar_relatorio ← reescrever_proposta
                                              ↓
                                             END
    
    Returns:
        Compiled LangGraph StateGraph
    """
    logger.info("Building analysis graph")
    
    graph = StateGraph(EstadoAnaliseProposta)
    
    # Adicionar nós
    graph.add_node("carregar_chamadas", node_carregar_chamadas)
    graph.add_node("analisar", node_analisar_proposta)
    graph.add_node("verificar_limiar", node_verificar_limiar)
    graph.add_node("reescrever", node_reescrever_proposta)
    graph.add_node("gerar_relatorio", node_gerar_relatorio)
    
    # Roteamento condicional após verificar limiar
    def route_after_limiar(state: EstadoAnaliseProposta) -> str:
        """Decide se gera relatório ou reescreve."""
        fase = state.get("fase", "")
        if fase == "gerar_relatorio":
            return "gerar_relatorio"
        elif fase == "reescrever":
            return "reescrever"
        else:
            return "gerar_relatorio"
    
    def route_after_rewrite(state: EstadoAnaliseProposta) -> str:
        """Após reescrita, volta para análise."""
        fase = state.get("fase", "")
        if fase == "analisar":
            return "analisar"
        else:
            return "gerar_relatorio"
    
    # Definir edges
    graph.set_entry_point("carregar_chamadas")
    graph.add_edge("carregar_chamadas", "analisar")
    graph.add_edge("analisar", "verificar_limiar")
    
    graph.add_conditional_edges(
        "verificar_limiar",
        route_after_limiar,
        {
            "gerar_relatorio": "gerar_relatorio",
            "reescrever": "reescrever",
        }
    )
    
    graph.add_conditional_edges(
        "reescrever",
        route_after_rewrite,
        {
            "analisar": "analisar",
            "gerar_relatorio": "gerar_relatorio",
        }
    )
    
    graph.add_edge("gerar_relatorio", END)
    
    return graph.compile()


async def run_analysis_pipeline(
    proposta: str,
    chamada_id: int = None,
    limiar: float = 80.0,
    max_iteracoes: int = 3,
    formatos: list[str] = None,
) -> dict:
    """
    Executa o pipeline completo de análise de proposta.
    
    Args:
        proposta: Texto da proposta do usuário
        chamada_id: ID da chamada pública (opcional, se None mostra lista)
        limiar: Limiar de aprovação (default: 80%)
        max_iteracoes: Máximo de iterações de reescrita (default: 3)
        formatos: Formatos de relatório ["pdf", "docx"]
    
    Returns:
        Estado final com resultados da análise
    """
    graph = build_analysis_graph()
    
    initial_state = {
        "fase": "carregar_chamadas",
        "proposta_original": proposta,
        "proposta_atual": proposta,
        "limiar": limiar,
        "iteracao_atual": 0,
        "max_iteracoes": max_iteracoes,
        "top_k": 5,
        "formatos_relatorio": formatos or ["pdf", "docx"],
        "idioma": "pt-BR",
        "transparencia": 100.0,
        "chamadas_disponiveis": [],
        "projetos_similares": [],
        "criterios_elegibilidade": [],
        "gaps_identificados": [],
        "recomendacoes": [],
        "historico_pontuacoes": [],
        "erros": [],
        "iniciado_em": datetime.now(timezone.utc).isoformat(),
    }
    
    # Se chamada_id fornecido, adicionar ao estado
    if chamada_id:
        initial_state["chamada_id"] = chamada_id
    
    logger.info("Starting analysis pipeline", limiar=limiar, max_iteracoes=max_iteracoes)
    result = await graph.ainvoke(initial_state)
    
    logger.info("Analysis pipeline complete",
               pontuacao=result.get("pontuacao_atual", 0),
               aprovado=result.get("aprovado", False),
               iteracoes=result.get("iteracao_atual", 0))
    
    return result
