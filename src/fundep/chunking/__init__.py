"""
Chunking module for Fundep Knowledge Base.
Provides semantic chunking with configurable overlap for RAG pipelines.
"""
from .semantic_chunker import SemanticChunker, Chunk

__all__ = ["SemanticChunker", "Chunk"]
