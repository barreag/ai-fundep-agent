"""
Semantic Chunker for Fundep Knowledge Base.
Creates token-bounded chunks with overlap for optimal retrieval.
Based on sor_207697 implementation adapted for Google embeddings.
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Dict, Any, Optional, Iterator
import uuid
import json

import tiktoken
import structlog

from src.parser.pdf_parser import ParsedElement

logger = structlog.get_logger(__name__)


@dataclass
class Chunk:
    """
    Represents a text chunk ready for embedding.
    
    Attributes:
        chunk_id: Unique identifier
        text: Chunk content
        token_count: Number of tokens in chunk
        source_file: Original file name
        file_path: Full path to source file
        source_url: URL if scraped from web
        page_numbers: List of page numbers this chunk spans
        element_ids: List of element IDs that make up this chunk
        element_types: Types of elements in chunk
        metadata: Additional metadata
    """
    chunk_id: str
    text: str
    token_count: int
    source_file: str
    file_path: str
    source_url: str
    page_numbers: List[int]
    element_ids: List[str]
    element_types: List[str]
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "token_count": self.token_count,
            "source_file": self.source_file,
            "file_path": self.file_path,
            "source_url": self.source_url,
            "page_numbers": self.page_numbers,
            "element_ids": self.element_ids,
            "element_types": self.element_types,
            "metadata": self.metadata
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Chunk":
        """Create Chunk from dictionary."""
        return cls(**data)


class SemanticChunker:
    """
    Creates semantically coherent chunks from parsed elements.
    
    Features:
    - Token-based chunking using tiktoken (cl100k_base)
    - Configurable overlap for context preservation
    - Preserves element boundaries when possible
    - Groups by source file and page
    """
    
    def __init__(
        self,
        chunk_size: int = 1024,
        overlap_ratio: float = 0.2,
        min_chunk_size: int = 100,
        encoding_name: str = "cl100k_base"
    ):
        """
        Initialize semantic chunker.
        
        Args:
            chunk_size: Target chunk size in tokens
            overlap_ratio: Fraction of chunk to overlap (0.0-0.5)
            min_chunk_size: Minimum tokens for a valid chunk
            encoding_name: Tiktoken encoding name
        """
        self.chunk_size = chunk_size
        self.overlap_ratio = min(overlap_ratio, 0.5)  # Cap at 50%
        self.overlap_tokens = int(chunk_size * self.overlap_ratio)
        self.min_chunk_size = min_chunk_size
        
        try:
            self.tokenizer = tiktoken.get_encoding(encoding_name)
        except Exception as e:
            logger.warning(
                "Failed to load tiktoken encoding, using fallback",
                encoding=encoding_name,
                error=str(e)
            )
            self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
        logger.info(
            "Initialized SemanticChunker",
            chunk_size=chunk_size,
            overlap_ratio=overlap_ratio,
            overlap_tokens=self.overlap_tokens,
            encoding=encoding_name
        )
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        return len(self.tokenizer.encode(text))
    
    def _split_text_by_tokens(
        self,
        text: str,
        max_tokens: int
    ) -> List[str]:
        """
        Split text into chunks of max_tokens.
        
        Args:
            text: Text to split
            max_tokens: Maximum tokens per chunk
            
        Returns:
            List of text chunks
        """
        tokens = self.tokenizer.encode(text)
        
        if len(tokens) <= max_tokens:
            return [text]
        
        chunks = []
        start = 0
        
        while start < len(tokens):
            end = min(start + max_tokens, len(tokens))
            chunk_tokens = tokens[start:end]
            chunk_text = self.tokenizer.decode(chunk_tokens)
            chunks.append(chunk_text)
            
            # Move forward with overlap
            start = end - self.overlap_tokens if end < len(tokens) else end
        
        return chunks
    
    def chunk_elements(
        self,
        elements: List[ParsedElement],
        group_by_page: bool = True
    ) -> List[Chunk]:
        """
        Create chunks from parsed elements.
        
        Args:
            elements: List of ParsedElement objects
            group_by_page: Whether to group elements by page before chunking
            
        Returns:
            List of Chunk objects
        """
        if not elements:
            return []
        
        # Get source info from first element
        source_file = elements[0].source_file
        file_path = elements[0].file_path
        source_url = elements[0].source_url
        
        chunks = []
        
        if group_by_page:
            # Group elements by page
            pages: Dict[int, List[ParsedElement]] = {}
            for elem in elements:
                page = elem.page_number
                if page not in pages:
                    pages[page] = []
                pages[page].append(elem)
            
            # Process each page
            for page_num in sorted(pages.keys()):
                page_elements = pages[page_num]
                page_chunks = self._chunk_element_group(
                    page_elements,
                    source_file=source_file,
                    file_path=file_path,
                    source_url=source_url
                )
                chunks.extend(page_chunks)
        else:
            # Chunk all elements together
            chunks = self._chunk_element_group(
                elements,
                source_file=source_file,
                file_path=file_path,
                source_url=source_url
            )
        
        logger.debug(
            "Elements chunked",
            source=source_file,
            elements=len(elements),
            chunks=len(chunks)
        )
        
        return chunks
    
    def _chunk_element_group(
        self,
        elements: List[ParsedElement],
        source_file: str,
        file_path: str,
        source_url: str
    ) -> List[Chunk]:
        """
        Create chunks from a group of elements.
        
        Args:
            elements: Elements to chunk
            source_file: Source filename
            file_path: Full file path
            source_url: Source URL
            
        Returns:
            List of chunks
        """
        chunks = []
        current_text = ""
        current_tokens = 0
        current_elements = []
        current_pages = set()
        current_types = set()
        
        for elem in elements:
            elem_tokens = self.count_tokens(elem.text)
            
            # Check if element fits in current chunk
            if current_tokens + elem_tokens <= self.chunk_size:
                # Add to current chunk
                separator = "\n\n" if current_text else ""
                current_text += separator + elem.text
                current_tokens += elem_tokens
                current_elements.append(elem.element_id)
                current_pages.add(elem.page_number)
                current_types.add(elem.element_type)
            else:
                # Save current chunk if it has content
                if current_text and current_tokens >= self.min_chunk_size:
                    chunk = Chunk(
                        chunk_id=str(uuid.uuid4())[:12],
                        text=current_text,
                        token_count=current_tokens,
                        source_file=source_file,
                        file_path=file_path,
                        source_url=source_url,
                        page_numbers=sorted(list(current_pages)),
                        element_ids=current_elements.copy(),
                        element_types=list(current_types),
                        metadata={
                            "chunk_method": "semantic",
                            "overlap_ratio": self.overlap_ratio
                        }
                    )
                    chunks.append(chunk)
                
                # Handle oversized elements
                if elem_tokens > self.chunk_size:
                    # Split large element
                    split_texts = self._split_text_by_tokens(elem.text, self.chunk_size)
                    for split_text in split_texts:
                        split_tokens = self.count_tokens(split_text)
                        if split_tokens >= self.min_chunk_size:
                            chunk = Chunk(
                                chunk_id=str(uuid.uuid4())[:12],
                                text=split_text,
                                token_count=split_tokens,
                                source_file=source_file,
                                file_path=file_path,
                                source_url=source_url,
                                page_numbers=[elem.page_number],
                                element_ids=[elem.element_id],
                                element_types=[elem.element_type],
                                metadata={
                                    "chunk_method": "split_oversized",
                                    "original_tokens": elem_tokens
                                }
                            )
                            chunks.append(chunk)
                    
                    # Reset for next
                    current_text = ""
                    current_tokens = 0
                    current_elements = []
                    current_pages = set()
                    current_types = set()
                else:
                    # Start new chunk with overlap from previous
                    if current_text and self.overlap_tokens > 0:
                        # Get overlap from end of previous chunk
                        overlap_text = self._get_overlap_text(current_text)
                        overlap_tokens = self.count_tokens(overlap_text)
                        
                        current_text = overlap_text + "\n\n" + elem.text
                        current_tokens = overlap_tokens + elem_tokens
                    else:
                        current_text = elem.text
                        current_tokens = elem_tokens
                    
                    current_elements = [elem.element_id]
                    current_pages = {elem.page_number}
                    current_types = {elem.element_type}
        
        # Don't forget the last chunk
        if current_text and current_tokens >= self.min_chunk_size:
            chunk = Chunk(
                chunk_id=str(uuid.uuid4())[:12],
                text=current_text,
                token_count=current_tokens,
                source_file=source_file,
                file_path=file_path,
                source_url=source_url,
                page_numbers=sorted(list(current_pages)),
                element_ids=current_elements.copy(),
                element_types=list(current_types),
                metadata={
                    "chunk_method": "semantic",
                    "overlap_ratio": self.overlap_ratio
                }
            )
            chunks.append(chunk)
        
        return chunks
    
    def _get_overlap_text(self, text: str) -> str:
        """
        Get overlap portion from end of text.
        
        Args:
            text: Source text
            
        Returns:
            Overlap text (last N tokens)
        """
        tokens = self.tokenizer.encode(text)
        overlap_start = max(0, len(tokens) - self.overlap_tokens)
        overlap_tokens = tokens[overlap_start:]
        return self.tokenizer.decode(overlap_tokens)
    
    def chunk_multiple_documents(
        self,
        documents: Dict[str, List[ParsedElement]],
        progress_callback: callable = None
    ) -> Dict[str, List[Chunk]]:
        """
        Chunk multiple documents.
        
        Args:
            documents: Dict mapping file paths to elements
            progress_callback: Optional callback(current, total, filename)
            
        Returns:
            Dict mapping file paths to chunks
        """
        results = {}
        total = len(documents)
        
        for idx, (file_path, elements) in enumerate(documents.items(), start=1):
            if progress_callback:
                filename = Path(file_path).name
                progress_callback(idx, total, filename)
            
            chunks = self.chunk_elements(elements)
            if chunks:
                results[file_path] = chunks
        
        total_chunks = sum(len(c) for c in results.values())
        logger.info(
            "Batch chunking complete",
            documents=len(results),
            total_chunks=total_chunks
        )
        
        return results
    
    def save_chunks(
        self,
        chunks: List[Chunk],
        output_path: Path
    ) -> None:
        """
        Save chunks to JSON file.
        
        Args:
            chunks: Chunks to save
            output_path: Output file path
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        data = [c.to_dict() for c in chunks]
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        logger.info(
            "Chunks saved",
            path=str(output_path),
            count=len(chunks)
        )
    
    def load_chunks(self, input_path: Path) -> List[Chunk]:
        """
        Load chunks from JSON file.
        
        Args:
            input_path: Input file path
            
        Returns:
            List of Chunk objects
        """
        input_path = Path(input_path)
        
        with open(input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        chunks = [Chunk.from_dict(d) for d in data]
        
        logger.info(
            "Chunks loaded",
            path=str(input_path),
            count=len(chunks)
        )
        
        return chunks
    
    def get_statistics(self, chunks: List[Chunk]) -> Dict[str, Any]:
        """
        Get chunking statistics.
        
        Args:
            chunks: List of chunks
            
        Returns:
            Statistics dictionary
        """
        if not chunks:
            return {"total_chunks": 0}
        
        token_counts = [c.token_count for c in chunks]
        sources = set(c.source_file for c in chunks)
        
        return {
            "total_chunks": len(chunks),
            "unique_sources": len(sources),
            "total_tokens": sum(token_counts),
            "avg_tokens": sum(token_counts) / len(token_counts),
            "min_tokens": min(token_counts),
            "max_tokens": max(token_counts),
            "chunk_size_target": self.chunk_size,
            "overlap_ratio": self.overlap_ratio
        }


if __name__ == "__main__":
    import sys
    
    # Demo usage
    if len(sys.argv) > 1 and sys.argv[1] == "--demo":
        # Create sample elements
        elements = [
            ParsedElement(
                element_id="1",
                text="Este é um exemplo de texto do programa MOVER. " * 50,
                element_type="paragraph",
                page_number=1,
                element_index=1,
                document_element_index=1,
                source_file="demo.pdf",
                file_path="/demo/demo.pdf",
                char_count=1000,
                word_count=200
            ),
            ParsedElement(
                element_id="2",
                text="Outro parágrafo com informações sobre editais e chamadas públicas. " * 30,
                element_type="paragraph",
                page_number=1,
                element_index=2,
                document_element_index=2,
                source_file="demo.pdf",
                file_path="/demo/demo.pdf",
                char_count=600,
                word_count=100
            )
        ]
        
        chunker = SemanticChunker(chunk_size=512, overlap_ratio=0.2)
        chunks = chunker.chunk_elements(elements)
        
        print(f"Created {len(chunks)} chunks from {len(elements)} elements")
        
        stats = chunker.get_statistics(chunks)
        print(f"\nStatistics:")
        for k, v in stats.items():
            print(f"  {k}: {v}")
    else:
        print("Usage: python semantic_chunker.py --demo")
