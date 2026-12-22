"""
PDF Parser for Fundep Knowledge Base.
Extracts text from PDFs using PyMuPDF with OCR fallback via pytesseract.
Adapted from sor_207697 pipeline for Brazilian Portuguese documents.
"""
from pathlib import Path
from typing import List, Dict, Any, Optional
import json
import uuid
from dataclasses import dataclass, asdict, field
from datetime import datetime

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False

try:
    import pytesseract
    from PIL import Image
    import io
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False

import structlog

logger = structlog.get_logger(__name__)


@dataclass
class ParsedElement:
    """Represents a parsed text element from a document."""
    element_id: str
    text: str
    element_type: str  # 'title', 'paragraph', 'table', 'list_item'
    page_number: int
    element_index: int  # Index within page
    document_element_index: int  # Global index in document
    source_file: str
    file_path: str
    char_count: int
    word_count: int
    source_url: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class PDFParser:
    """
    PDF parser using PyMuPDF with OCR fallback.
    Extracts structured elements with metadata for citation tracking.
    """
    
    def __init__(self, use_ocr: bool = True, ocr_language: str = "por"):
        """
        Initialize PDF parser.
        
        Args:
            use_ocr: Use OCR for scanned PDFs (requires pytesseract)
            ocr_language: OCR language code (default: 'por' for Portuguese)
        """
        if not PYMUPDF_AVAILABLE:
            raise ImportError("PyMuPDF not installed. Run: pip install pymupdf")
        
        self.use_ocr = use_ocr and OCR_AVAILABLE
        self.ocr_language = ocr_language
        
        if use_ocr and not OCR_AVAILABLE:
            logger.warning("OCR requested but pytesseract not available. Install: pip install pytesseract pillow")
        
        logger.info(
            "Initialized PDF parser",
            pymupdf=PYMUPDF_AVAILABLE,
            ocr_enabled=self.use_ocr,
            ocr_language=ocr_language
        )
    
    def _is_likely_title(self, text: str, font_size: float = None) -> bool:
        """
        Heuristic to detect if text is likely a title/header.
        
        Args:
            text: Text content
            font_size: Font size if available
            
        Returns:
            True if text appears to be a title
        """
        text = text.strip()
        
        # Empty or too long = not a title
        if not text or len(text) > 150:
            return False
        
        # All caps or title case
        if text.isupper() or text.istitle():
            return True
        
        # Numbered sections (e.g., "1. Introdução", "2.1 Objetivos")
        if len(text) < 100 and any(text.startswith(f"{i}.") for i in range(1, 20)):
            return True
        
        # Common Portuguese section headers
        title_keywords = [
            'objetivo', 'introdução', 'metodologia', 'resultado',
            'conclusão', 'referência', 'anexo', 'sumário', 'resumo',
            'edital', 'chamada', 'termo', 'cronograma', 'requisito',
            'critério', 'avaliação', 'seleção', 'projeto', 'linha',
            'programa', 'rota 2030', 'mover', 'fundep'
        ]
        text_lower = text.lower()
        if any(kw in text_lower for kw in title_keywords) and len(text) < 80:
            return True
        
        return False
    
    def _extract_text_with_ocr(self, page: "fitz.Page") -> str:
        """
        Extract text from page using OCR.
        
        Args:
            page: PyMuPDF page object
            
        Returns:
            OCR-extracted text
        """
        if not self.use_ocr:
            return ""
        
        try:
            # Render page to image at high DPI for better OCR
            pix = page.get_pixmap(dpi=300)
            img_data = pix.tobytes("png")
            image = Image.open(io.BytesIO(img_data))
            
            # Run OCR with Portuguese language
            text = pytesseract.image_to_string(image, lang=self.ocr_language)
            return text
        except Exception as e:
            logger.warning("OCR extraction failed", error=str(e))
            return ""
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text."""
        if not text:
            return ""
        
        # Normalize whitespace
        text = ' '.join(text.split())
        
        # Remove common PDF artifacts
        text = text.replace('\x00', '')
        text = text.replace('\uf0b7', '•')  # Bullet character
        
        return text.strip()
    
    def parse_pdf(self, file_path: Path) -> List[ParsedElement]:
        """
        Parse a PDF file and extract structured elements.
        
        Args:
            file_path: Path to PDF file
            
        Returns:
            List of ParsedElement objects
        """
        file_path = Path(file_path)
        logger.info("Parsing PDF", file=file_path.name)
        
        elements = []
        doc_element_idx = 0
        ocr_pages = 0
        
        try:
            doc = fitz.open(file_path)
            total_pages = len(doc)
            
            for page_num, page in enumerate(doc, start=1):
                # Try regular text extraction first
                text = page.get_text("text")
                used_ocr = False
                
                # If no text or very little text, try OCR
                if len(text.strip()) < 50 and self.use_ocr:
                    logger.debug("Sparse text found, trying OCR", page=page_num)
                    ocr_text = self._extract_text_with_ocr(page)
                    if len(ocr_text.strip()) > len(text.strip()):
                        text = ocr_text
                        used_ocr = True
                        ocr_pages += 1
                
                if not text.strip():
                    continue
                
                # Split into paragraphs (double newline or significant spacing)
                paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
                
                # If no paragraph breaks, try single newlines with length heuristic
                if len(paragraphs) <= 1:
                    lines = text.split('\n')
                    paragraphs = []
                    current_para = []
                    
                    for line in lines:
                        line = line.strip()
                        if not line:
                            if current_para:
                                paragraphs.append(' '.join(current_para))
                                current_para = []
                        else:
                            current_para.append(line)
                    
                    if current_para:
                        paragraphs.append(' '.join(current_para))
                
                for para_idx, para in enumerate(paragraphs, start=1):
                    # Clean text
                    para = self._clean_text(para)
                    
                    if not para or len(para) < 3:
                        continue
                    
                    doc_element_idx += 1
                    
                    # Determine element type
                    if self._is_likely_title(para):
                        element_type = 'title'
                    elif para.startswith(('•', '-', '–', '*', '○', '►')):
                        element_type = 'list_item'
                    elif '|' in para and para.count('|') >= 2:
                        element_type = 'table'
                    else:
                        element_type = 'paragraph'
                    
                    element = ParsedElement(
                        element_id=str(uuid.uuid4())[:8],
                        text=para,
                        element_type=element_type,
                        page_number=page_num,
                        element_index=para_idx,
                        document_element_index=doc_element_idx,
                        source_file=file_path.name,
                        file_path=str(file_path),
                        char_count=len(para),
                        word_count=len(para.split()),
                        metadata={
                            "used_ocr": used_ocr,
                            "total_pages": total_pages
                        }
                    )
                    elements.append(element)
            
            doc.close()
            
            logger.info(
                "PDF parsed successfully",
                file=file_path.name,
                pages=total_pages,
                elements=len(elements),
                ocr_pages=ocr_pages
            )
            
            return elements
            
        except Exception as e:
            logger.error("Failed to parse PDF", file=file_path.name, error=str(e))
            raise
    
    def parse_multiple(
        self,
        file_paths: List[Path],
        progress_callback: callable = None
    ) -> Dict[str, List[ParsedElement]]:
        """
        Parse multiple PDF files.
        
        Args:
            file_paths: List of PDF paths
            progress_callback: Optional callback(current, total, filename)
            
        Returns:
            Dictionary mapping file paths to their elements
        """
        results = {}
        successful = 0
        failed = 0
        total = len(file_paths)
        
        for idx, file_path in enumerate(file_paths, start=1):
            if progress_callback:
                progress_callback(idx, total, file_path.name)
            
            try:
                elements = self.parse_pdf(file_path)
                if elements:
                    results[str(file_path)] = elements
                    successful += 1
                else:
                    logger.warning("No elements extracted", file=file_path.name)
                    failed += 1
            except Exception as e:
                logger.error("Skipping file due to error", file=file_path.name, error=str(e))
                failed += 1
                continue
        
        total_elements = sum(len(els) for els in results.values())
        logger.info(
            "Batch PDF parsing complete",
            successful=successful,
            failed=failed,
            total_elements=total_elements
        )
        
        return results
    
    def save_parsed_elements(
        self,
        elements: List[ParsedElement],
        output_path: Path
    ) -> None:
        """
        Save parsed elements to JSON file.
        
        Args:
            elements: List of ParsedElement objects
            output_path: Path to save JSON file
        """
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        data = {
            "parsed_at": datetime.now().isoformat(),
            "total_elements": len(elements),
            "elements": [e.to_dict() for e in elements]
        }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        logger.info("Saved parsed elements", path=str(output_path), count=len(elements))


if __name__ == "__main__":
    # Test the parser
    import sys
    import logging
    
    logging.basicConfig(level=logging.INFO)
    
    if len(sys.argv) > 1:
        pdf_path = Path(sys.argv[1])
        if pdf_path.exists():
            parser = PDFParser()
            elements = parser.parse_pdf(pdf_path)
            
            print(f"\nParsed {len(elements)} elements from {pdf_path.name}")
            print("\nFirst 5 elements:")
            for i, elem in enumerate(elements[:5], 1):
                print(f"\n{i}. [{elem.element_type}] Page {elem.page_number}")
                print(f"   {elem.text[:100]}...")
    else:
        print("Usage: python pdf_parser.py <path_to_pdf>")
