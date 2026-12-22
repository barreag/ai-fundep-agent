"""
Parser module for Fundep Knowledge Base.
Extracts text from PDFs and Markdown files with citation metadata.
"""
from .pdf_parser import PDFParser, ParsedElement
from .markdown_parser import MarkdownParser

__all__ = ["PDFParser", "MarkdownParser", "ParsedElement"]
