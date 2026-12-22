"""FAISS vector store for similarity search."""

import json
import numpy as np
import faiss
import structlog
from pathlib import Path
from typing import Optional

from src.config.settings import get_settings


logger = structlog.get_logger(__name__)


class VectorStore:
    """FAISS-based vector store with metadata persistence.
    
    Uses IndexFlatIP (inner product) for cosine similarity on L2-normalized vectors.
    Metadata (project IDs) stored separately in JSON for persistence.
    """
    
    _instance: Optional["VectorStore"] = None
    
    def __new__(cls) -> "VectorStore":
        """Ensure singleton instance."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self.settings = get_settings()
        self.dimension = self.settings.embedding_dimensions  # 1536
        self.index: Optional[faiss.IndexFlatIP] = None
        self.id_to_project: dict[int, str] = {}  # FAISS ID -> Project ID
        self.project_to_id: dict[str, int] = {}  # Project ID -> FAISS ID
        self._next_id: int = 0
        self._initialized = True
    
    @property
    def index_path(self) -> Path:
        """FAISS index file path."""
        return self.settings.faiss_index_path
    
    @property
    def metadata_path(self) -> Path:
        """Metadata JSON file path."""
        return self.settings.faiss_metadata_path
    
    async def initialize(self) -> None:
        """Initialize or load the FAISS index."""
        if self.index is not None:
            return
        
        if self.index_path.exists() and self.metadata_path.exists():
            await self._load_index()
        else:
            await self._create_index()
    
    async def _create_index(self) -> None:
        """Create a new FAISS index."""
        logger.info("Creating new FAISS index", dimension=self.dimension)
        
        # IndexFlatIP = Inner Product (equivalent to cosine similarity for normalized vectors)
        self.index = faiss.IndexFlatIP(self.dimension)
        self.id_to_project = {}
        self.project_to_id = {}
        self._next_id = 0
        
        logger.info("FAISS index created")
    
    async def _load_index(self) -> None:
        """Load existing FAISS index and metadata."""
        logger.info("Loading FAISS index", path=str(self.index_path))
        
        try:
            self.index = faiss.read_index(str(self.index_path))
            
            with open(self.metadata_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)
            
            # Convert string keys back to int for id_to_project
            self.id_to_project = {int(k): v for k, v in metadata.get("id_to_project", {}).items()}
            self.project_to_id = metadata.get("project_to_id", {})
            self._next_id = metadata.get("next_id", 0)
            
            logger.info("FAISS index loaded", 
                       total_vectors=self.index.ntotal,
                       mapped_projects=len(self.id_to_project))
        except Exception as e:
            logger.error("Failed to load FAISS index, creating new", error=str(e))
            await self._create_index()
    
    async def save(self) -> None:
        """Persist FAISS index and metadata to disk."""
        if self.index is None:
            logger.warning("No index to save")
            return
        
        logger.info("Saving FAISS index", 
                   path=str(self.index_path),
                   total_vectors=self.index.ntotal)
        
        # Save FAISS index
        faiss.write_index(self.index, str(self.index_path))
        
        # Save metadata
        metadata = {
            "id_to_project": self.id_to_project,
            "project_to_id": self.project_to_id,
            "next_id": self._next_id,
            "dimension": self.dimension,
        }
        
        with open(self.metadata_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)
        
        logger.info("FAISS index saved successfully")
    
    def _normalize(self, vectors: np.ndarray) -> np.ndarray:
        """L2 normalize vectors for cosine similarity via inner product."""
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        # Avoid division by zero
        norms = np.where(norms == 0, 1, norms)
        return vectors / norms
    
    async def add_vectors(
        self, 
        embeddings: list[list[float]], 
        project_ids: list[str]
    ) -> list[int]:
        """Add vectors to the index with project ID mapping.
        
        Args:
            embeddings: List of embedding vectors (1536-dim each)
            project_ids: Corresponding project IDs
            
        Returns:
            List of FAISS vector IDs assigned
        """
        if self.index is None:
            await self.initialize()
        
        if len(embeddings) != len(project_ids):
            raise ValueError("embeddings and project_ids must have same length")
        
        if not embeddings:
            return []
        
        # Convert to numpy and normalize
        vectors = np.array(embeddings, dtype=np.float32)
        vectors = self._normalize(vectors)
        
        # Assign IDs and update mappings
        assigned_ids = []
        for project_id in project_ids:
            if project_id in self.project_to_id:
                # Skip duplicates
                assigned_ids.append(self.project_to_id[project_id])
                continue
            
            faiss_id = self._next_id
            self.id_to_project[faiss_id] = project_id
            self.project_to_id[project_id] = faiss_id
            assigned_ids.append(faiss_id)
            self._next_id += 1
        
        # Add to FAISS index (uses sequential IDs internally)
        self.index.add(vectors)
        
        logger.debug("Added vectors to index", 
                    count=len(embeddings),
                    total=self.index.ntotal)
        
        return assigned_ids
    
    async def add_single(self, embedding: list[float], project_id: str) -> int:
        """Add a single vector to the index.
        
        Args:
            embedding: 1536-dim embedding vector
            project_id: Project ID to associate
            
        Returns:
            FAISS vector ID assigned
        """
        ids = await self.add_vectors([embedding], [project_id])
        return ids[0] if ids else -1
    
    async def search(
        self, 
        query_embedding: list[float], 
        top_k: int = 5
    ) -> tuple[list[str], list[float]]:
        """Search for similar vectors.
        
        Args:
            query_embedding: Query vector (1536-dim)
            top_k: Number of results to return
            
        Returns:
            Tuple of (project_ids, similarity_scores)
        """
        if self.index is None or self.index.ntotal == 0:
            logger.warning("Index is empty, no results")
            return [], []
        
        # Normalize query vector
        query = np.array([query_embedding], dtype=np.float32)
        query = self._normalize(query)
        
        # Search (returns scores in descending order for IndexFlatIP)
        k = min(top_k, self.index.ntotal)
        scores, indices = self.index.search(query, k)
        
        # Map FAISS indices to project IDs
        project_ids = []
        similarity_scores = []
        
        for idx, score in zip(indices[0], scores[0]):
            if idx >= 0 and idx in self.id_to_project:
                project_ids.append(self.id_to_project[idx])
                # Inner product of normalized vectors = cosine similarity
                similarity_scores.append(float(score))
        
        logger.debug("Search completed", 
                    results=len(project_ids),
                    top_score=similarity_scores[0] if similarity_scores else 0)
        
        return project_ids, similarity_scores
    
    async def search_batch(
        self,
        query_embeddings: list[list[float]],
        top_k: int = 5
    ) -> list[tuple[list[str], list[float]]]:
        """Search for multiple queries in batch.
        
        Args:
            query_embeddings: List of query vectors
            top_k: Number of results per query
            
        Returns:
            List of (project_ids, scores) tuples per query
        """
        if self.index is None or self.index.ntotal == 0:
            return [([], []) for _ in query_embeddings]
        
        # Normalize all queries
        queries = np.array(query_embeddings, dtype=np.float32)
        queries = self._normalize(queries)
        
        k = min(top_k, self.index.ntotal)
        all_scores, all_indices = self.index.search(queries, k)
        
        results = []
        for indices, scores in zip(all_indices, all_scores):
            project_ids = []
            similarity_scores = []
            for idx, score in zip(indices, scores):
                if idx >= 0 and idx in self.id_to_project:
                    project_ids.append(self.id_to_project[idx])
                    similarity_scores.append(float(score))
            results.append((project_ids, similarity_scores))
        
        return results
    
    def get_project_embedding_id(self, project_id: str) -> Optional[int]:
        """Get the FAISS ID for a project."""
        return self.project_to_id.get(project_id)
    
    def has_project(self, project_id: str) -> bool:
        """Check if a project is already in the index."""
        return project_id in self.project_to_id
    
    @property
    def total_vectors(self) -> int:
        """Total number of vectors in the index."""
        return self.index.ntotal if self.index else 0
    
    async def clear(self) -> None:
        """Clear the index and metadata."""
        logger.warning("Clearing FAISS index")
        await self._create_index()
        
        # Remove files
        if self.index_path.exists():
            self.index_path.unlink()
        if self.metadata_path.exists():
            self.metadata_path.unlink()
