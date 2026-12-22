"""Similarity search engine combining embeddings and vector store."""

import structlog
from typing import Optional

from src.config.settings import get_settings
from src.embeddings.encoder import get_encoder
from src.storage.vector_store import VectorStore
from src.storage.database import Database
from src.storage.repository import FundepProjectRepository
from src.storage.models import FundepProject, SimilarityResult


logger = structlog.get_logger(__name__)


class SimilarityEngine:
    """High-level similarity search combining encoder, vector store, and database."""
    
    def __init__(
        self,
        encoder: Optional[object] = None,
        vector_store: Optional[VectorStore] = None,
        db: Optional[Database] = None
    ):
        self.encoder = encoder or get_encoder()
        self.vector_store = vector_store or VectorStore()
        self.db = db or Database()
        self.settings = get_settings()
    
    async def initialize(self) -> None:
        """Initialize all components."""
        await self.db.initialize()
        await self.vector_store.initialize()
        logger.info("SimilarityEngine initialized")
    
    async def search_similar(
        self,
        query_text: str,
        top_k: int = 5
    ) -> list[SimilarityResult]:
        """Search for projects similar to the query text.
        
        Args:
            query_text: User's project description or query
            top_k: Number of results to return
            
        Returns:
            List of SimilarityResult with project and score
        """
        if not query_text or not query_text.strip():
            logger.warning("Empty query text provided")
            return []
        
        # Generate query embedding (optimized for search)
        query_embedding = await self.encoder.embed_query(query_text)
        
        # Search vector store
        project_ids, scores = await self.vector_store.search(
            query_embedding, 
            top_k=top_k
        )
        
        if not project_ids:
            logger.info("No similar projects found")
            return []
        
        # Retrieve full project data from database
        repo = FundepProjectRepository(self.db)
        results = []
        
        for rank, (project_id, score) in enumerate(zip(project_ids, scores), 1):
            project = await repo.get_by_id(project_id)
            if project:
                results.append(SimilarityResult(
                    project=project,
                    score=score,
                    rank=rank
                ))
        
        logger.info("Similarity search complete",
                   query_length=len(query_text),
                   results=len(results),
                   top_score=results[0].score if results else 0)
        
        return results
    
    async def search_similar_by_embedding(
        self,
        query_embedding: list[float],
        top_k: int = 5
    ) -> list[SimilarityResult]:
        """Search for similar projects using pre-computed embedding.
        
        Args:
            query_embedding: Pre-computed embedding vector
            top_k: Number of results to return
            
        Returns:
            List of SimilarityResult
        """
        project_ids, scores = await self.vector_store.search(
            query_embedding,
            top_k=top_k
        )
        
        if not project_ids:
            return []
        
        repo = FundepProjectRepository(self.db)
        results = []
        
        for rank, (project_id, score) in enumerate(zip(project_ids, scores), 1):
            project = await repo.get_by_id(project_id)
            if project:
                results.append(SimilarityResult(
                    project=project,
                    score=score,
                    rank=rank
                ))
        
        return results
    
    async def index_project(self, project: FundepProject) -> int:
        """Index a single project in the vector store.
        
        Args:
            project: FundepProject to index
            
        Returns:
            FAISS embedding ID assigned
        """
        # Skip if already indexed
        if self.vector_store.has_project(project.id):
            logger.debug("Project already indexed", project_id=project.id)
            return self.vector_store.get_project_embedding_id(project.id)
        
        # Generate embedding from project's full text
        embedding = await self.encoder.embed_document(project.full_text)
        
        # Add to vector store
        embedding_id = await self.vector_store.add_single(embedding, project.id)
        
        # Update project record with embedding ID
        repo = FundepProjectRepository(self.db)
        await repo.update_embedding_id(project.id, embedding_id)
        
        logger.debug("Project indexed", 
                    project_id=project.id,
                    embedding_id=embedding_id)
        
        return embedding_id
    
    async def index_projects(
        self, 
        projects: list[FundepProject],
        batch_size: int = 10
    ) -> list[int]:
        """Index multiple projects in batches.
        
        Args:
            projects: List of FundepProject to index
            batch_size: Batch size for embedding generation
            
        Returns:
            List of FAISS embedding IDs assigned
        """
        if not projects:
            return []
        
        # Filter out already indexed projects
        to_index = [p for p in projects if not self.vector_store.has_project(p.id)]
        
        if not to_index:
            logger.info("All projects already indexed")
            return []
        
        logger.info("Indexing projects", 
                   total=len(projects),
                   new=len(to_index))
        
        # Generate embeddings in batches
        texts = [p.full_text for p in to_index]
        embeddings = await self.encoder.embed_documents(texts, batch_size=batch_size)
        
        # Add to vector store
        project_ids = [p.id for p in to_index]
        embedding_ids = await self.vector_store.add_vectors(embeddings, project_ids)
        
        # Update project records
        repo = FundepProjectRepository(self.db)
        for project, emb_id in zip(to_index, embedding_ids):
            await repo.update_embedding_id(project.id, emb_id)
        
        # Persist index
        await self.vector_store.save()
        
        logger.info("Projects indexed successfully",
                   indexed=len(embedding_ids),
                   total_in_store=self.vector_store.total_vectors)
        
        return embedding_ids
    
    async def reindex_all(self) -> int:
        """Reindex all projects in the database.
        
        Returns:
            Number of projects indexed
        """
        repo = FundepProjectRepository(self.db)
        projects = await repo.get_all(limit=10000)
        
        if not projects:
            logger.info("No projects to index")
            return 0
        
        # Clear existing index
        await self.vector_store.clear()
        
        # Index all projects
        embedding_ids = await self.index_projects(projects)
        
        return len(embedding_ids)
    
    async def get_index_stats(self) -> dict:
        """Get statistics about the vector index."""
        repo = FundepProjectRepository(self.db)
        total_projects = await repo.count()
        
        return {
            "total_projects_in_db": total_projects,
            "total_vectors_in_index": self.vector_store.total_vectors,
            "embedding_dimensions": self.settings.embedding_dimensions,
            "embedding_model": self.settings.embedding_model,
        }


async def search_similar(
    query_text: str,
    top_k: int = 5
) -> list[SimilarityResult]:
    """Convenience function for similarity search.
    
    Args:
        query_text: User's project description or query
        top_k: Number of results to return
        
    Returns:
        List of SimilarityResult with project and score
    """
    engine = SimilarityEngine()
    await engine.initialize()
    return await engine.search_similar(query_text, top_k)
