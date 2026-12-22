"""
Knowledge Base Indexer for Fundep content.
Handles batch embedding and FAISS indexing of chunked content.
Uses Azure OpenAI for embeddings (text-embedding-3-large).
"""
import json
import asyncio
import numpy as np
import faiss
import structlog
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import asdict
import time

from openai import AzureOpenAI

from src.config.settings import get_settings
from src.chunking.semantic_chunker import Chunk

logger = structlog.get_logger(__name__)


class KnowledgeBaseIndexer:
    """
    FAISS-based knowledge base indexer for chunk retrieval.
    
    Features:
    - Batch embedding with Azure OpenAI (text-embedding-3-large)
    - Rate limiting for API calls
    - Chunk metadata persistence
    - Cosine similarity via normalized inner product
    """
    
    def __init__(
        self,
        index_name: str = "knowledge_base",
        batch_size: int = 16,  # Azure supports larger batches
        rate_limit_delay: float = 0.5,  # Shorter delay - Azure has higher limits
        requests_per_minute: int = 120  # Azure typically allows more requests
    ):
        """
        Initialize knowledge base indexer.
        
        Args:
            index_name: Name for the index files
            batch_size: Number of chunks to embed per API call (recommended 16-32)
            rate_limit_delay: Delay between embedding batches (seconds)
            requests_per_minute: Target requests per minute
        """
        self.settings = get_settings()
        self.index_name = index_name
        self.batch_size = min(batch_size, 100)  # Azure can handle up to ~100 per request
        self.rate_limit_delay = rate_limit_delay
        self.requests_per_minute = requests_per_minute
        
        # Embedding config - Azure OpenAI
        self.dimension = self.settings.embedding_dimensions  # 1536
        self.embedding_model = self.settings.azure_openai_embedding_deployment
        
        # Index components
        self.index: Optional[faiss.IndexFlatIP] = None
        self.chunks_metadata: List[Dict[str, Any]] = []
        self._initialized = False
        
        # Configure Azure OpenAI client
        if not self.settings.validate_azure_openai_credentials():
            raise ValueError("Azure OpenAI credentials not configured. Please set AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT in .env")
        
        self.client = AzureOpenAI(
            api_key=self.settings.azure_openai_api_key,
            api_version=self.settings.azure_openai_api_version,
            azure_endpoint=self.settings.azure_openai_endpoint
        )
        
        logger.info(
            "Initialized KnowledgeBaseIndexer",
            index_name=index_name,
            dimension=self.dimension,
            embedding_model=self.embedding_model,
            provider="azure_openai"
        )
    
    @property
    def index_path(self) -> Path:
        """FAISS index file path."""
        return self.settings.db_dir / f"{self.index_name}.faiss"
    
    @property
    def metadata_path(self) -> Path:
        """Chunk metadata file path."""
        return self.settings.db_dir / f"{self.index_name}_metadata.json"
    
    async def initialize(self) -> None:
        """Initialize or load the FAISS index."""
        if self._initialized:
            return
        
        if self.index_path.exists() and self.metadata_path.exists():
            await self._load_index()
        else:
            await self._create_index()
        
        self._initialized = True
    
    async def _create_index(self) -> None:
        """Create a new FAISS index."""
        logger.info("Creating new knowledge base index", dimension=self.dimension)
        
        # IndexFlatIP for cosine similarity on L2-normalized vectors
        self.index = faiss.IndexFlatIP(self.dimension)
        self.chunks_metadata = []
        
        logger.info("Knowledge base index created")
    
    async def _load_index(self) -> None:
        """Load existing FAISS index and metadata."""
        logger.info("Loading knowledge base index", path=str(self.index_path))
        
        try:
            self.index = faiss.read_index(str(self.index_path))
            
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                self.chunks_metadata = json.load(f)
            
            logger.info(
                "Knowledge base index loaded",
                total_vectors=self.index.ntotal,
                total_chunks=len(self.chunks_metadata)
            )
        except Exception as e:
            logger.error("Failed to load index, creating new", error=str(e))
            await self._create_index()
    
    async def save(self) -> None:
        """Persist index and metadata to disk."""
        if self.index is None:
            logger.warning("No index to save")
            return
        
        logger.info(
            "Saving knowledge base index",
            path=str(self.index_path),
            total_vectors=self.index.ntotal
        )
        
        # Save FAISS index
        faiss.write_index(self.index, str(self.index_path))
        
        # Save metadata
        with open(self.metadata_path, "w", encoding="utf-8") as f:
            json.dump(self.chunks_metadata, f, ensure_ascii=False, indent=2)
        
        logger.info("Knowledge base index saved successfully")
    
    def _normalize(self, vectors: np.ndarray) -> np.ndarray:
        """L2 normalize vectors for cosine similarity."""
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1, norms)
        return vectors / norms
    
    async def _embed_texts(
        self,
        texts: List[str],
        progress_callback: callable = None,
        max_retries: int = 5,
        base_delay: float = 2.0
    ) -> List[List[float]]:
        """
        Generate embeddings for texts using Azure OpenAI with exponential backoff.
        
        Args:
            texts: List of texts to embed
            progress_callback: Optional callback(current, total)
            max_retries: Maximum retry attempts per batch
            base_delay: Base delay for exponential backoff
            
        Returns:
            List of embedding vectors
        """
        all_embeddings = []
        total = len(texts)
        
        # Track timing for rate limiting
        request_times = []
        
        for i in range(0, total, self.batch_size):
            batch = texts[i:i + self.batch_size]
            batch_num = i // self.batch_size + 1
            total_batches = (total + self.batch_size - 1) // self.batch_size
            
            # Rate limiting: ensure we don't exceed requests_per_minute
            now = time.time()
            request_times = [t for t in request_times if now - t < 60]  # Keep last minute
            if len(request_times) >= self.requests_per_minute:
                wait_time = 60 - (now - request_times[0]) + 0.5
                if wait_time > 0:
                    logger.info(f"Rate limiting: waiting {wait_time:.1f}s to stay under {self.requests_per_minute} req/min")
                    await asyncio.sleep(wait_time)
            
            # Retry loop with exponential backoff
            success = False
            retry_count = 0
            
            while not success and retry_count < max_retries:
                try:
                    # Azure OpenAI embedding call
                    response = self.client.embeddings.create(
                        input=batch,
                        model=self.embedding_model,
                        dimensions=self.dimension
                    )
                    
                    # Track request time
                    request_times.append(time.time())
                    
                    # Extract embeddings from response
                    for item in response.data:
                        all_embeddings.append(item.embedding)
                    
                    if progress_callback:
                        progress_callback(min(i + self.batch_size, total), total)
                    
                    logger.debug(
                        "Batch embedded",
                        batch=batch_num,
                        total_batches=total_batches,
                        texts_in_batch=len(batch)
                    )
                    
                    success = True
                    
                    # Rate limiting between batches
                    if i + self.batch_size < total:
                        await asyncio.sleep(self.rate_limit_delay)
                        
                except Exception as e:
                    retry_count += 1
                    error_str = str(e)
                    
                    # Check if it's a rate limit error (429)
                    is_rate_limit = "429" in error_str or "rate" in error_str.lower()
                    
                    if is_rate_limit and retry_count < max_retries:
                        # Exponential backoff: 2, 4, 8, 16, 32 seconds
                        wait_time = base_delay * (2 ** (retry_count - 1))
                        
                        logger.warning(
                            "Rate limit hit, waiting before retry",
                            batch=batch_num,
                            retry=retry_count,
                            wait_seconds=wait_time
                        )
                        await asyncio.sleep(wait_time)
                    elif retry_count >= max_retries:
                        logger.error(
                            "Max retries exceeded for batch",
                            batch=batch_num,
                            error=error_str
                        )
                        # Return empty embeddings for failed batch
                        all_embeddings.extend([[0.0] * self.dimension] * len(batch))
                        break
                    else:
                        logger.error(
                            "Embedding batch failed (non-retryable)",
                            batch=batch_num,
                            error=error_str
                        )
                        all_embeddings.extend([[0.0] * self.dimension] * len(batch))
                        break
        
        return all_embeddings
    
    async def add_chunks(
        self,
        chunks: List[Chunk],
        progress_callback: callable = None
    ) -> int:
        """
        Add chunks to the knowledge base index.
        
        Args:
            chunks: List of Chunk objects to index
            progress_callback: Optional callback(current, total, stage)
            
        Returns:
            Number of chunks successfully added
        """
        if not chunks:
            return 0
        
        if not self._initialized:
            await self.initialize()
        
        # Extract texts for embedding
        texts = [chunk.text for chunk in chunks]
        
        logger.info(
            "Embedding chunks",
            count=len(chunks),
            batch_size=self.batch_size
        )
        
        # Generate embeddings
        def embed_progress(current, total):
            if progress_callback:
                progress_callback(current, total, "embedding")
        
        embeddings = await self._embed_texts(texts, progress_callback=embed_progress)
        
        if len(embeddings) != len(chunks):
            logger.error(
                "Embedding count mismatch",
                expected=len(chunks),
                got=len(embeddings)
            )
            return 0
        
        # Normalize and add to FAISS
        vectors = np.array(embeddings, dtype=np.float32)
        vectors = self._normalize(vectors)
        
        # Store metadata before adding (FAISS uses sequential IDs)
        start_id = self.index.ntotal
        
        for idx, chunk in enumerate(chunks):
            metadata = chunk.to_dict()
            metadata["faiss_id"] = start_id + idx
            self.chunks_metadata.append(metadata)
        
        # Add vectors to FAISS
        self.index.add(vectors)
        
        logger.info(
            "Chunks added to index",
            added=len(chunks),
            total=self.index.ntotal
        )
        
        return len(chunks)
    
    async def search(
        self,
        query: str,
        top_k: int = 10
    ) -> List[Tuple[Chunk, float]]:
        """
        Search for similar chunks.
        
        Args:
            query: Query text
            top_k: Number of results to return
            
        Returns:
            List of (Chunk, similarity_score) tuples
        """
        if not self._initialized:
            await self.initialize()
        
        if self.index is None or self.index.ntotal == 0:
            logger.warning("Index is empty")
            return []
        
        # Truncate query to stay within embedding model token limit (8191 tokens)
        # ~4 chars per token → 25 000 chars ≈ 6 250 tokens (safe margin)
        max_chars = 25_000
        if len(query) > max_chars:
            logger.warning(
                "Query truncated for embedding",
                original_len=len(query),
                truncated_to=max_chars,
            )
            query = query[:max_chars]
        
        # Embed query using Azure OpenAI
        response = self.client.embeddings.create(
            input=[query],
            model=self.embedding_model,
            dimensions=self.dimension
        )
        
        query_embedding = response.data[0].embedding
        
        # Normalize query
        query_vector = np.array([query_embedding], dtype=np.float32)
        query_vector = self._normalize(query_vector)
        
        # Search
        k = min(top_k, self.index.ntotal)
        scores, indices = self.index.search(query_vector, k)
        
        # Build results
        results = []
        for idx, score in zip(indices[0], scores[0]):
            if 0 <= idx < len(self.chunks_metadata):
                chunk_data = self.chunks_metadata[idx]
                chunk = Chunk.from_dict({
                    k: v for k, v in chunk_data.items()
                    if k != "faiss_id"
                })
                results.append((chunk, float(score)))
        
        logger.debug(
            "Search completed",
            query_preview=query[:50],
            results=len(results),
            top_score=results[0][1] if results else 0
        )
        
        return results
    
    async def search_batch(
        self,
        queries: List[str],
        top_k: int = 10
    ) -> List[List[Tuple[Chunk, float]]]:
        """
        Search for multiple queries in batch.
        
        Args:
            queries: List of query texts
            top_k: Number of results per query
            
        Returns:
            List of results per query
        """
        if not self._initialized:
            await self.initialize()
        
        if self.index is None or self.index.ntotal == 0:
            return [[] for _ in queries]
        
        # Embed all queries
        embeddings = await self._embed_texts(queries)
        
        # Normalize
        query_vectors = np.array(embeddings, dtype=np.float32)
        query_vectors = self._normalize(query_vectors)
        
        # Search
        k = min(top_k, self.index.ntotal)
        all_scores, all_indices = self.index.search(query_vectors, k)
        
        # Build results
        all_results = []
        for indices, scores in zip(all_indices, all_scores):
            results = []
            for idx, score in zip(indices, scores):
                if 0 <= idx < len(self.chunks_metadata):
                    chunk_data = self.chunks_metadata[idx]
                    chunk = Chunk.from_dict({
                        k: v for k, v in chunk_data.items()
                        if k != "faiss_id"
                    })
                    results.append((chunk, float(score)))
            all_results.append(results)
        
        return all_results
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get index statistics."""
        if not self._initialized or self.index is None:
            return {"status": "not_initialized"}
        
        # Gather source statistics
        sources = {}
        for meta in self.chunks_metadata:
            source = meta.get("source_file", "unknown")
            sources[source] = sources.get(source, 0) + 1
        
        total_tokens = sum(
            meta.get("token_count", 0)
            for meta in self.chunks_metadata
        )
        
        return {
            "status": "initialized",
            "total_vectors": self.index.ntotal,
            "total_chunks": len(self.chunks_metadata),
            "unique_sources": len(sources),
            "total_tokens": total_tokens,
            "dimension": self.dimension,
            "index_path": str(self.index_path),
            "metadata_path": str(self.metadata_path)
        }
    
    async def clear(self) -> None:
        """Clear the index completely."""
        logger.warning("Clearing knowledge base index")
        await self._create_index()
        
        if self.index_path.exists():
            self.index_path.unlink()
        if self.metadata_path.exists():
            self.metadata_path.unlink()
        
        logger.info("Knowledge base index cleared")


# Convenience function for quick access
async def get_knowledge_base_indexer() -> KnowledgeBaseIndexer:
    """Get initialized knowledge base indexer."""
    indexer = KnowledgeBaseIndexer()
    await indexer.initialize()
    return indexer
