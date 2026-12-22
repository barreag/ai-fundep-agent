"""
Markdown Parser for Fundep Knowledge Base.
Extracts structured elements from scraped page content with metadata preservation.
"""
from pathlib import Path
from typing import List, Dict, Any, Optional
import uuid
import re

import structlog

from .pdf_parser import ParsedElement

logger = structlog.get_logger(__name__)


class MarkdownParser:
    """
    Parser for existing markdown files in the knowledge base.
    Extracts structured elements from scraped page content.
    """
    
    def __init__(self):
        """Initialize markdown parser."""
        logger.info("Initialized Markdown parser")
    
    def _extract_frontmatter(self, content: str) -> tuple[Dict[str, str], str]:
        """
        Extract YAML frontmatter from markdown content.
        
        Args:
            content: Raw markdown content
            
        Returns:
            Tuple of (frontmatter_dict, remaining_content)
        """
        frontmatter = {}
        
        if content.startswith('---'):
            parts = content.split('---', 2)
            if len(parts) >= 3:
                fm_text = parts[1]
                for line in fm_text.split('\n'):
                    line = line.strip()
                    if ':' in line:
                        key, value = line.split(':', 1)
                        frontmatter[key.strip()] = value.strip()
                content = parts[2]
        
        return frontmatter, content
    
    def _is_header(self, line: str) -> tuple[bool, int]:
        """
        Check if line is a markdown header.
        
        Args:
            line: Text line
            
        Returns:
            Tuple of (is_header, header_level)
        """
        line = line.strip()
        if line.startswith('#'):
            level = len(line) - len(line.lstrip('#'))
            return True, level
        return False, 0
    
    def _clean_text(self, text: str) -> str:
        """Clean markdown formatting from text."""
        # Remove markdown links but keep text
        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
        
        # Remove bold/italic markers
        text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
        text = re.sub(r'\*([^*]+)\*', r'\1', text)
        text = re.sub(r'__([^_]+)__', r'\1', text)
        text = re.sub(r'_([^_]+)_', r'\1', text)
        
        # Normalize whitespace
        text = ' '.join(text.split())
        
        return text.strip()
    
    def parse_markdown(self, file_path: Path) -> List[ParsedElement]:
        """
        Parse a markdown file and extract structured elements.
        
        Args:
            file_path: Path to markdown file
            
        Returns:
            List of ParsedElement objects
        """
        file_path = Path(file_path)
        
        try:
            content = file_path.read_text(encoding='utf-8', errors='ignore')
        except Exception as e:
            logger.error("Failed to read markdown", file=file_path.name, error=str(e))
            return []
        
        # Extract frontmatter
        frontmatter, content = self._extract_frontmatter(content)
        source_url = frontmatter.get('url', '')
        title = frontmatter.get('title', '')
        scraped_at = frontmatter.get('scraped_at', '')
        
        elements = []
        doc_element_idx = 0
        
        # Parse content into sections
        lines = content.split('\n')
        current_section_text = []
        current_header = None
        current_header_level = 0
        
        for line in lines:
            is_header, level = self._is_header(line)
            
            if is_header:
                # Save previous section
                if current_section_text:
                    text = '\n'.join(current_section_text)
                    text = self._clean_text(text)
                    
                    if text and len(text) >= 10:
                        doc_element_idx += 1
                        element = ParsedElement(
                            element_id=str(uuid.uuid4())[:8],
                            text=text,
                            element_type='paragraph',
                            page_number=1,
                            element_index=doc_element_idx,
                            document_element_index=doc_element_idx,
                            source_file=file_path.name,
                            file_path=str(file_path),
                            char_count=len(text),
                            word_count=len(text.split()),
                            source_url=source_url,
                            metadata={
                                "section_header": current_header,
                                "header_level": current_header_level,
                                "page_title": title,
                                "scraped_at": scraped_at
                            }
                        )
                        elements.append(element)
                
                # Start new section
                current_header = line.lstrip('#').strip()
                current_header_level = level
                current_section_text = []
                
                # Add header as its own element
                if current_header:
                    doc_element_idx += 1
                    element = ParsedElement(
                        element_id=str(uuid.uuid4())[:8],
                        text=current_header,
                        element_type='title',
                        page_number=1,
                        element_index=doc_element_idx,
                        document_element_index=doc_element_idx,
                        source_file=file_path.name,
                        file_path=str(file_path),
                        char_count=len(current_header),
                        word_count=len(current_header.split()),
                        source_url=source_url,
                        metadata={
                            "header_level": level,
                            "page_title": title
                        }
                    )
                    elements.append(element)
            else:
                # Add to current section
                stripped = line.strip()
                if stripped:
                    # Detect list items
                    if stripped.startswith(('- ', '* ', '• ', '► ')):
                        # Save previous paragraph content
                        if current_section_text:
                            text = '\n'.join(current_section_text)
                            text = self._clean_text(text)
                            if text and len(text) >= 10:
                                doc_element_idx += 1
                                element = ParsedElement(
                                    element_id=str(uuid.uuid4())[:8],
                                    text=text,
                                    element_type='paragraph',
                                    page_number=1,
                                    element_index=doc_element_idx,
                                    document_element_index=doc_element_idx,
                                    source_file=file_path.name,
                                    file_path=str(file_path),
                                    char_count=len(text),
                                    word_count=len(text.split()),
                                    source_url=source_url,
                                    metadata={"section_header": current_header}
                                )
                                elements.append(element)
                            current_section_text = []
                        
                        # Add list item
                        list_text = self._clean_text(stripped.lstrip('-*•► '))
                        if list_text and len(list_text) >= 5:
                            doc_element_idx += 1
                            element = ParsedElement(
                                element_id=str(uuid.uuid4())[:8],
                                text=list_text,
                                element_type='list_item',
                                page_number=1,
                                element_index=doc_element_idx,
                                document_element_index=doc_element_idx,
                                source_file=file_path.name,
                                file_path=str(file_path),
                                char_count=len(list_text),
                                word_count=len(list_text.split()),
                                source_url=source_url,
                                metadata={"section_header": current_header}
                            )
                            elements.append(element)
                    else:
                        current_section_text.append(stripped)
        
        # Don't forget last section
        if current_section_text:
            text = '\n'.join(current_section_text)
            text = self._clean_text(text)
            
            if text and len(text) >= 10:
                doc_element_idx += 1
                element = ParsedElement(
                    element_id=str(uuid.uuid4())[:8],
                    text=text,
                    element_type='paragraph',
                    page_number=1,
                    element_index=doc_element_idx,
                    document_element_index=doc_element_idx,
                    source_file=file_path.name,
                    file_path=str(file_path),
                    char_count=len(text),
                    word_count=len(text.split()),
                    source_url=source_url,
                    metadata={"section_header": current_header}
                )
                elements.append(element)
        
        logger.debug(
            "Markdown parsed",
            file=file_path.name,
            elements=len(elements),
            source_url=source_url[:50] if source_url else None
        )
        
        return elements
    
    def parse_multiple(
        self,
        file_paths: List[Path],
        progress_callback: callable = None
    ) -> Dict[str, List[ParsedElement]]:
        """
        Parse multiple markdown files.
        
        Args:
            file_paths: List of markdown file paths
            progress_callback: Optional callback(current, total, filename)
            
        Returns:
            Dictionary mapping file paths to their elements
        """
        results = {}
        total = len(file_paths)
        
        for idx, file_path in enumerate(file_paths, start=1):
            if progress_callback:
                progress_callback(idx, total, file_path.name)
            
            elements = self.parse_markdown(file_path)
            if elements:
                results[str(file_path)] = elements
        
        total_elements = sum(len(els) for els in results.values())
        logger.info(
            "Batch markdown parsing complete",
            files=len(results),
            total_elements=total_elements
        )
        
        return results


if __name__ == "__main__":
    import sys
    import logging
    
    logging.basicConfig(level=logging.INFO)
    
    if len(sys.argv) > 1:
        md_path = Path(sys.argv[1])
        if md_path.exists():
            parser = MarkdownParser()
            elements = parser.parse_markdown(md_path)
            
            print(f"\nParsed {len(elements)} elements from {md_path.name}")
            print("\nFirst 5 elements:")
            for i, elem in enumerate(elements[:5], 1):
                print(f"\n{i}. [{elem.element_type}]")
                print(f"   {elem.text[:100]}...")
    else:
        print("Usage: python markdown_parser.py <path_to_markdown>")
