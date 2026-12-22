"""Google GenAI embedding encoder using gemini-embedding-001."""

import asyncio
import numpy as np
import structlog
from functools import lru_cache
from typing import Optional

from google import genai
from google.genai import types

from src.config.settings import get_settings


logger = structlog.get_logger(__name__)


class EmbeddingEncoder:
    """Embedding encoder using Google's gemini-embedding-001 model.
    
    Features:
    - 1536 dimensions (configurable)
    - Task type optimization (RETRIEVAL_DOCUMENT vs RETRIEVAL_QUERY)
    - Batch embedding support
    - L2 normalization for cosine similarity
    """
    
    _instance: Optional["EmbeddingEncoder"] = None
    
    def __new__(cls) -> "EmbeddingEncoder":
        """Ensure singleton instance."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self.settings = get_settings()
        self.model = self.settings.embedding_model  # gemini-embedding-001
        self.dimensions = self.settings.embedding_dimensions  # 1536
        self.task_type_document = self.settings.embedding_task_type_document
        self.task_type_query = self.settings.embedding_task_type_query
        
        # Initialize Google GenAI client
        self.client = genai.Client(api_key=self.settings.google_api_key)
        
        self._initialized = True
        logger.info("EmbeddingEncoder initialized", 
                   model=self.model, 
                   dimensions=self.dimensions)
    
    def _normalize(self, embedding: list[float]) -> list[float]:
        """L2 normalize embedding for cosine similarity."""
        arr = np.array(embedding, dtype=np.float32)
        norm = np.linalg.norm(arr)
        if norm > 0:
            arr = arr / norm
        return arr.tolist()
    
    async def embed_text(
        self, 
        text: str, 
        task_type: Optional[str] = None,
        normalize: bool = True
    ) -> list[float]:
        """Generate embedding for a single text.
        
        Args:
            text: Text to embed
            task_type: Override task type (RETRIEVAL_DOCUMENT, RETRIEVAL_QUERY, etc.)
            normalize: Whether to L2 normalize the output
            
        Returns:
            1536-dimensional embedding vector
        """
        if not text or not text.strip():
            logger.warning("Empty text provided for embedding")
            return [0.0] * self.dimensions
        
        task = task_type or self.task_type_document
        
        try:
            result = self.client.models.embed_content(
                model=self.model,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type=task,
                    output_dimensionality=self.dimensions
                )
            )
            
            embedding = result.embeddings[0].values
            
            if normalize:
                embedding = self._normalize(embedding)
            
            logger.debug("Generated embedding", 
                        text_length=len(text),
                        task_type=task)
            
            return embedding
            
        except Exception as e:
            logger.error("Embedding generation failed", 
                        error=str(e),
                        text_preview=text[:100])
            raise
    
    async def embed_texts(
        self,
        texts: list[str],
        task_type: Optional[str] = None,
        normalize: bool = True,
        batch_size: int = 10
    ) -> list[list[float]]:
        """Generate embeddings for multiple texts with batching.
        
        Args:
            texts: List of texts to embed
            task_type: Override task type
            normalize: Whether to L2 normalize outputs
            batch_size: Number of texts per API call
            
        Returns:
            List of embedding vectors
        """
        if not texts:
            return []
        
        task = task_type or self.task_type_document
        all_embeddings = []
        
        # Process in batches
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            
            # Filter empty texts
            batch = [t if t and t.strip() else " " for t in batch]
            
            try:
                result = self.client.models.embed_content(
                    model=self.model,
                    contents=batch,
                    config=types.EmbedContentConfig(
                        task_type=task,
                        output_dimensionality=self.dimensions
                    )
                )
                
                for emb in result.embeddings:
                    embedding = emb.values
                    if normalize:
                        embedding = self._normalize(embedding)
                    all_embeddings.append(embedding)
                
                logger.debug("Embedded batch", 
                            batch_num=i // batch_size + 1,
                            batch_size=len(batch))
                
                # Rate limiting
                await asyncio.sleep(0.1)
                
            except Exception as e:
                logger.error("Batch embedding failed", 
                            error=str(e),
                            batch_start=i)
                # Return zero vectors for failed batch
                for _ in batch:
                    all_embeddings.append([0.0] * self.dimensions)
        
        logger.info("Batch embedding complete", 
                   total_texts=len(texts),
                   successful=sum(1 for e in all_embeddings if any(v != 0 for v in e)))
        
        return all_embeddings
    
    async def embed_document(self, text: str, normalize: bool = True) -> list[float]:
        """Embed text optimized for document indexing (RETRIEVAL_DOCUMENT)."""
        return await self.embed_text(
            text, 
            task_type=self.task_type_document,
            normalize=normalize
        )
    
    async def embed_query(self, text: str, normalize: bool = True) -> list[float]:
        """Embed text optimized for search queries (RETRIEVAL_QUERY)."""
        return await self.embed_text(
            text,
            task_type=self.task_type_query,
            normalize=normalize
        )
    
    async def embed_documents(
        self, 
        texts: list[str], 
        normalize: bool = True,
        batch_size: int = 10
    ) -> list[list[float]]:
        """Embed multiple documents for indexing."""
        return await self.embed_texts(
            texts,
            task_type=self.task_type_document,
            normalize=normalize,
            batch_size=batch_size
        )
    
    def compute_similarity(
        self, 
        embedding1: list[float], 
        embedding2: list[float]
    ) -> float:
        """Compute cosine similarity between two embeddings.
        
        For normalized vectors, this is equivalent to inner product.
        """
        arr1 = np.array(embedding1, dtype=np.float32)
        arr2 = np.array(embedding2, dtype=np.float32)
        
        # Normalize if not already
        norm1 = np.linalg.norm(arr1)
        norm2 = np.linalg.norm(arr2)
        
        if norm1 > 0 and norm2 > 0:
            return float(np.dot(arr1, arr2) / (norm1 * norm2))
        return 0.0


@lru_cache()
def get_encoder() -> EmbeddingEncoder:
    """Get cached encoder instance."""
    return EmbeddingEncoder()
