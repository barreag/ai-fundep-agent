"""AI Fundep Agent - Streamlit Web Interface.

A unified web interface for:
- Viewing MOVER news and public calls
- Analyzing and scoring project proposals
- Browsing the knowledge base
"""

import streamlit as st
import asyncio
import sys
from pathlib import Path
from datetime import date, datetime, timedelta
import json

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

# Page configuration
st.set_page_config(
    page_title="AI Fundep Agent",
    page_icon="🚗",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1.2rem;
        color: #666;
        margin-bottom: 2rem;
    }
    .metric-card {
        background-color: #f0f2f6;
        border-radius: 10px;
        padding: 1rem;
        margin: 0.5rem 0;
    }
    .score-approved {
        color: #28a745;
        font-weight: bold;
    }
    .score-pending {
        color: #ffc107;
        font-weight: bold;
    }
    .score-rejected {
        color: #dc3545;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)


def load_settings():
    """Load application settings."""
    try:
        from src.shared.settings import get_settings
        return get_settings()
    except Exception as e:
        st.warning(f"Could not load settings: {e}")
        return None


def get_open_calls():
    """Get open public calls from database."""
    try:
        from src.fundep.integration.mover_sync import SincronizadorMover
        sync = SincronizadorMover()
        return asyncio.run(sync.listar_chamadas_abertas())
    except Exception as e:
        st.error(f"Error loading calls: {e}")
        return []


def sync_public_calls():
    from src.fundep.integration.mover_sync import SincronizadorMover

    return asyncio.run(SincronizadorMover().sincronizar())


def get_days_remaining(call):
    deadline = call.get("prazo_submissao")
    if deadline:
        try:
            return (date.fromisoformat(deadline[:10]) - date.today()).days
        except ValueError:
            return None
    return None


def get_recent_news():
    """Get recent news from MOVER database."""
    try:
        from src.mover.storage import get_database
        import asyncio
        
        async def fetch_news():
            db = get_database()
            await db.initialize()
            # Get recent news items
            results = await db.execute(
                "SELECT * FROM news_items ORDER BY published_date DESC LIMIT 10"
            )
            await db.close()
            return results
        
        return asyncio.run(fetch_news())
    except Exception as e:
        return []


def page_home():
    """Home page with dashboard overview."""
    st.markdown('<p class="main-header">🚗 AI Fundep Agent</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Unified MOVER Monitoring & Proposal Analysis System</p>', unsafe_allow_html=True)
    
    # Quick stats
    col1, col2, col3, col4 = st.columns(4)
    
    calls = get_open_calls()
    
    with col1:
        st.metric("📋 Open Calls", len(calls))
    
    with col2:
        # Calculate total days remaining
        total_days = sum(get_days_remaining(c) or 0 for c in calls)
        avg_days = total_days // len(calls) if calls else 0
        st.metric("⏳ Avg. Days Left", avg_days)
    
    with col3:
        settings = load_settings()
        kb_size = "N/A"
        if settings:
            faiss_path = settings.faiss_index_path
            if faiss_path.exists():
                kb_size = f"{faiss_path.stat().st_size / 1024 / 1024:.1f} MB"
        st.metric("📚 Knowledge Base", kb_size)
    
    with col4:
        st.metric("🤖 Last Sync", datetime.now().strftime("%H:%M"))
    
    st.divider()
    
    # Open Calls Section
    st.subheader("📋 Open Public Calls")
    
    if not calls:
        st.info("No open calls found. Run sync to update the database.")
    else:
        for call in calls[:5]:
            days_remaining = get_days_remaining(call)
            with st.expander(f"**{call['titulo']}** {'🔴' if days_remaining and days_remaining < 7 else '🟢'}", expanded=False):
                col1, col2 = st.columns([2, 1])
                with col1:
                    if call['linha_programa']:
                        st.write(f"**Program Line:** {call['linha_programa']}")
                    if call['valor_por_projeto']:
                        st.write(f"**Maximum Value:** {call['valor_por_projeto']}")
                    st.write(f"**URL:** [{call['url']}]({call['url']})")
                with col2:
                    if days_remaining is not None:
                        if days_remaining < 7:
                            st.error(f"⏰ {days_remaining} days left")
                        elif days_remaining < 30:
                            st.warning(f"⏳ {days_remaining} days left")
                        else:
                            st.success(f"📅 {days_remaining} days left")
                    
                    if st.button("📝 Analyze Proposal", key=f"analyze_{call['id']}"):
                        st.session_state["selected_call"] = call
                        st.session_state["page"] = "analyze"
                        st.rerun()
    
    st.divider()
    
    # Quick Actions
    st.subheader("⚡ Quick Actions")
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if st.button("🔄 Sync Public Calls", use_container_width=True):
            with st.spinner("Syncing..."):
                try:
                    stats = sync_public_calls()
                    if stats["sucesso"]:
                        st.success(
                            f"Synced. {stats['chamadas_novas']} new, "
                            f"{stats.get('chamadas_atualizadas', 0)} updated."
                        )
                    else:
                        st.error(stats["erro"])
                except Exception as e:
                    st.error(f"Sync failed: {e}")
    
    with col2:
        if st.button("📊 View Statistics", use_container_width=True):
            st.session_state["page"] = "stats"
            st.rerun()
    
    with col3:
        if st.button("📝 New Analysis", use_container_width=True):
            st.session_state["page"] = "analyze"
            st.rerun()


def page_analyze():
    """Proposal analysis page."""
    st.markdown('<p class="main-header">📝 Proposal Analysis</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Score and improve your project proposal</p>', unsafe_allow_html=True)
    
    # Get open calls
    calls = get_open_calls()
    
    if not calls:
        st.warning("No open calls available. Please sync the database first.")
        if st.button("🔄 Sync Now"):
            try:
                stats = sync_public_calls()
                if stats["sucesso"]:
                    st.rerun()
                else:
                    st.error(stats["erro"])
            except Exception as e:
                st.error(f"Sync failed: {e}")
        return
    
    # Call selection
    st.subheader("1️⃣ Select Public Call")
    
    call_options = {call["id"]: call for call in calls}
    call_ids = list(call_options)
    previous = st.session_state.get("selected_call", {}).get("id")
    selected_id = st.selectbox(
        "Choose a public call to align your proposal with:",
        call_ids,
        index=call_ids.index(previous) if previous in call_options else 0,
        format_func=lambda call_id: str(call_options[call_id]["titulo"]),
    )
    selected_call = call_options[selected_id]
    selected_days_remaining = get_days_remaining(selected_call)

    # Show call details
    with st.expander("📋 Call Details", expanded=True):
        col1, col2 = st.columns(2)
        with col1:
            st.write(f"**Title:** {selected_call['titulo']}")
            if selected_call['linha_programa']:
                st.write(f"**Program Line:** {selected_call['linha_programa']}")
        with col2:
            if selected_call['valor_por_projeto']:
                st.write(f"**Maximum Value:** {selected_call['valor_por_projeto']}")
            if selected_days_remaining is not None:
                st.write(f"**Days Remaining:** {selected_days_remaining}")
        st.write(f"**URL:** [{selected_call['url']}]({selected_call['url']})")
    
    st.divider()
    
    # Proposal input
    st.subheader("2️⃣ Enter Your Proposal")
    
    input_method = st.radio(
        "How would you like to provide your proposal?",
        ["📝 Type/Paste Text", "📁 Upload File"],
        horizontal=True
    )
    
    proposal_text = ""
    
    if input_method == "📝 Type/Paste Text":
        proposal_text = st.text_area(
            "Paste your proposal text here:",
            height=300,
            placeholder="Enter your project proposal description, objectives, methodology, expected results, etc."
        )
    else:
        uploaded_file = st.file_uploader(
            "Upload a text file (.txt, .md)",
            type=["txt", "md"]
        )
        if uploaded_file:
            proposal_text = uploaded_file.read().decode("utf-8")
            st.text_area("Preview:", proposal_text, height=200, disabled=True)
    
    st.divider()
    
    # Analysis settings
    st.subheader("3️⃣ Analysis Settings")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        threshold = st.slider("Quality Threshold", 60, 100, 80)
    
    with col2:
        max_rewrites = st.slider("Max Rewrite Iterations", 1, 5, 3)
    
    with col3:
        output_formats = st.multiselect(
            "Output Formats",
            ["PDF", "DOCX"],
            default=["PDF", "DOCX"]
        )
    
    st.divider()
    
    # Run analysis
    if st.button("🚀 Analyze Proposal", type="primary", use_container_width=True):
        if not proposal_text.strip():
            st.error("Please enter a proposal text.")
            return
        
        with st.spinner("Analyzing your proposal... This may take a few minutes."):
            try:
                from src.fundep.agents.graph import run_analysis_pipeline
                
                result = asyncio.run(run_analysis_pipeline(
                    proposta=proposal_text,
                    chamada_id=selected_call['id'],
                    limiar=float(threshold),
                    max_iteracoes=max_rewrites,
                    formatos=[f.lower() for f in output_formats]
                ))
                
                st.session_state["analysis_result"] = result
                
            except Exception as e:
                st.error(f"Analysis failed: {e}")
                return
    
    # Display results
    if "analysis_result" in st.session_state:
        result = st.session_state["analysis_result"]
        
        st.divider()
        st.subheader("📊 Analysis Results")
        
        eligibility = result.get("elegibilidade", {})
        status = eligibility.get("status", "revisao_humana")
        st.subheader("Eligibility")
        if status == "elegivel":
            st.success("Eligible")
        elif status == "inelegivel":
            st.error("Ineligible")
        else:
            st.warning("Human review required")

        labels = {"atendido": "Met", "nao_atendido": "Failed", "desconhecido": "Unknown"}
        for criterion in eligibility.get("criterios", []):
            with st.expander(f"{labels[criterion['status']]} · {criterion['descricao']}"):
                for field in ("fonte_edital", "trecho_edital", "evidencia", "fonte_evidencia"):
                    if criterion[field]:
                        st.text(criterion[field])
        if eligibility.get("referencia"):
            st.caption(f"Review reference · {eligibility['referencia']}")

        st.subheader("Quality")
        score = result.get("pontuacao_atual")
        if "atingiu_limiar_qualidade" not in result or score is None:
            st.warning("Quality score unavailable.")
        else:
            threshold_met = result.get("atingiu_limiar_qualidade", False)
            st.metric("Quality Score", f"{score:.2f}/100")
            if threshold_met:
                st.caption(f"Quality threshold met ({result['limiar']:g}).")
            else:
                st.caption(f"Below the quality threshold ({result['limiar']:g}).")

            col1, col2, col3 = st.columns(3)
            col1.metric("Call Alignment", f"{result['pontos_alinhamento']:.1f}/35")
            col2.metric("Structural Conformity", f"{result['pontos_conformidade']:.1f}/15")
            col3.metric("Innovation", f"{result['pontos_inovacao']:.1f}/25")

        for error in result.get("erros", []):
            st.error(error)

        # Similar projects
        if result.get("projetos_similares"):
            st.subheader("🔍 Similar Projects")
            for proj in result["projetos_similares"][:5]:
                with st.expander(f"**{proj['nome']}** - {proj['similaridade']*100:.1f}% similar"):
                    if proj.get("trecho_relevante"):
                        st.text(proj["trecho_relevante"])
        
        # Generated files
        if result.get("arquivo_pdf") or result.get("arquivo_docx"):
            st.subheader("📄 Generated Reports")
            col1, col2 = st.columns(2)
            
            if result.get("arquivo_pdf"):
                with col1:
                    pdf_path = Path(result["arquivo_pdf"])
                    if pdf_path.exists():
                        with open(pdf_path, "rb") as f:
                            st.download_button(
                                "📥 Download PDF Report",
                                f,
                                file_name=pdf_path.name,
                                mime="application/pdf"
                            )
            
            if result.get("arquivo_docx"):
                with col2:
                    docx_path = Path(result["arquivo_docx"])
                    if docx_path.exists():
                        with open(docx_path, "rb") as f:
                            st.download_button(
                                "📥 Download DOCX Report",
                                f,
                                file_name=docx_path.name,
                                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                            )


def page_knowledge_base():
    """Knowledge base browser page."""
    st.markdown('<p class="main-header">📚 Knowledge Base</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Browse indexed documents and projects</p>', unsafe_allow_html=True)
    
    settings = load_settings()
    
    if not settings:
        st.error("Could not load settings.")
        return
    
    # Statistics
    col1, col2, col3 = st.columns(3)
    
    try:
        from src.fundep.storage.data_manager import get_data_manager
        data_manager = get_data_manager()
        stats = data_manager.get_storage_stats()
        
        with col1:
            st.metric("📁 Projects", stats['projects']['count'])
        
        with col2:
            st.metric("📋 Public Calls (Editais)", stats['editais']['count'])
        
        with col3:
            total_mb = sum([
                stats['projects']['size_mb'],
                stats['editais']['size_mb'],
                stats['raw_pages']['size_mb'],
                stats['pdfs']['size_mb'],
            ])
            st.metric("💾 Total Size", f"{total_mb:.1f} MB")
        
    except Exception as e:
        st.warning(f"Could not load statistics: {e}")
    
    st.divider()
    
    # Search the knowledge base
    st.subheader("🔍 Search Knowledge Base")
    
    search_query = st.text_input("Enter search query:", placeholder="e.g., mobilidade elétrica, veículos autônomos")
    top_k = st.slider("Number of results", 3, 20, 5)
    
    if st.button("🔍 Search", type="primary"):
        if not search_query.strip():
            st.warning("Please enter a search query.")
        else:
            with st.spinner("Searching..."):
                try:
                    from src.fundep.storage.vector_store import VectorStore
                    import asyncio
                    
                    async def search():
                        vs = VectorStore()
                        await vs.initialize()
                        results = await vs.search(search_query, top_k=top_k)
                        return results
                    
                    results = asyncio.run(search())
                    
                    if results:
                        st.success(f"Found {len(results)} results")
                        for i, result in enumerate(results, 1):
                            with st.expander(f"**{i}. {result.get('title', 'Untitled')}** (Score: {result.get('score', 0):.3f})"):
                                st.write(result.get('content', '')[:500] + "...")
                                if result.get('url'):
                                    st.write(f"**Source:** [{result['url']}]({result['url']})")
                    else:
                        st.info("No results found.")
                        
                except Exception as e:
                    st.error(f"Search failed: {e}")
    
    st.divider()
    
    # FAISS index info
    st.subheader("📊 Vector Index Status")
    
    faiss_path = settings.faiss_index_path
    metadata_path = settings.faiss_metadata_path
    
    if faiss_path.exists():
        st.success(f"✅ FAISS index exists: {faiss_path.stat().st_size / 1024 / 1024:.2f} MB")
        
        if metadata_path.exists():
            try:
                with open(metadata_path) as f:
                    metadata = json.load(f)
                st.write(f"**Vectors:** {metadata.get('total_vectors', 'N/A')}")
                st.write(f"**Documents:** {metadata.get('total_documents', 'N/A')}")
                st.write(f"**Last updated:** {metadata.get('last_updated', 'N/A')}")
            except:
                pass
    else:
        st.warning("⚠️ FAISS index not found. Run `python cli.py fundep --build-index` to create it.")


def page_settings():
    """Settings page."""
    st.markdown('<p class="main-header">⚙️ Settings</p>', unsafe_allow_html=True)
    
    st.info("Settings are configured via environment variables. Create a `.env` file in the project root.")
    
    st.subheader("Required Environment Variables")
    
    st.code("""
# Google Gemini (LLM)
GOOGLE_API_KEY=your_google_api_key

# Azure OpenAI (Embeddings)
AZURE_OPENAI_API_KEY=your_azure_key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/

# Search APIs
TAVILY_API_KEY=your_tavily_key
FIRECRAWL_API_KEY=your_firecrawl_key

# Notifications (optional)
TWILIO_ACCOUNT_SID=your_twilio_sid
TWILIO_AUTH_TOKEN=your_twilio_token
GMAIL_ADDRESS=your_email@gmail.com
GMAIL_APP_PASSWORD=your_app_password
    """, language="bash")
    
    st.subheader("Current Configuration Status")
    
    settings = load_settings()
    
    if settings:
        checks = [
            ("Google API Key", bool(settings.google_api_key)),
            ("Azure OpenAI Key", bool(settings.azure_openai_api_key)),
            ("Azure OpenAI Endpoint", bool(settings.azure_openai_endpoint)),
            ("Tavily API Key", bool(settings.tavily_api_key)),
            ("Firecrawl API Key", bool(settings.firecrawl_api_key)),
            ("Twilio (WhatsApp)", bool(settings.twilio_account_sid and settings.twilio_auth_token)),
            ("Gmail (Email)", bool(settings.gmail_address and settings.gmail_app_password)),
        ]
        
        for name, configured in checks:
            if configured:
                st.success(f"✅ {name} - Configured")
            else:
                st.warning(f"⚠️ {name} - Not configured")


def main():
    """Main application entry point."""
    
    # Sidebar navigation
    st.sidebar.title("🚗 AI Fundep Agent")
    st.sidebar.divider()
    
    requested_page = st.session_state.pop("page", None)
    if requested_page == "analyze":
        st.session_state["navigation"] = "📝 Analyze Proposal"
    elif requested_page == "stats":
        st.session_state["navigation"] = "📚 Knowledge Base"

    page = st.sidebar.radio(
        "Navigation",
        ["🏠 Home", "📝 Analyze Proposal", "📚 Knowledge Base", "⚙️ Settings"],
        key="navigation",
    )

    st.sidebar.divider()
    
    # Quick sync button in sidebar
    if st.sidebar.button("🔄 Quick Sync", use_container_width=True):
        with st.sidebar:
            with st.spinner("Syncing..."):
                try:
                    stats = sync_public_calls()
                    if stats["sucesso"]:
                        st.success(f"✅ {stats['chamadas_novas']} new")
                    else:
                        st.error(stats["erro"])
                except Exception as e:
                    st.error(f"Failed: {e}")
    
    st.sidebar.divider()
    st.sidebar.caption(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    
    # Route to page
    if page == "🏠 Home":
        page_home()
    elif page == "📝 Analyze Proposal":
        page_analyze()
    elif page == "📚 Knowledge Base":
        page_knowledge_base()
    elif page == "⚙️ Settings":
        page_settings()


if __name__ == "__main__":
    main()
