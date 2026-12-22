"""Data manager for on-prem file-based storage.

Handles persistent storage of:
- Scraped projects (JSON)
- Raw pages (Markdown/HTML)
- Search results (JSON)
- PDFs (binary)
- Embeddings backup (numpy)
"""

import json
import hashlib
import shutil
import structlog
from datetime import datetime
from pathlib import Path
from typing import Optional, Union
import numpy as np

from src.config.settings import get_settings
from src.storage.models import FundepProject, SearchResult, ScrapedPage


logger = structlog.get_logger(__name__)


class DataManager:
    """Manages file-based storage for the RAG pipeline.
    
    Directory Structure:
        data/
        └── knowledge_base/
            ├── projects/          # Extracted project JSONs
            │   └── {id}.json
            ├── editais/           # Edital-specific data
            │   └── {id}.json
            ├── search_results/    # Search API results
            │   └── {source}_{date}.json
            ├── raw_pages/         # Scraped HTML/Markdown
            │   └── {domain}/
            │       └── {hash}.md
            └── pdfs/              # Downloaded PDFs
                └── {hash}.pdf
        
        db/
        ├── fundep.db              # SQLite database
        ├── vectors.faiss          # FAISS index
        ├── vectors_metadata.json  # FAISS ID mappings
        └── backups/               # Database backups
            └── {date}/
    """
    
    def __init__(self):
        self.settings = get_settings()
        self._ensure_directories()
    
    def _ensure_directories(self) -> None:
        """Create all required directories."""
        dirs = [
            self.projects_dir,
            self.editais_dir,
            self.search_results_dir,
            self.raw_pages_dir,
            self.pdfs_dir,
            self.backups_dir,
            self.settings.logs_dir,
        ]
        for d in dirs:
            d.mkdir(parents=True, exist_ok=True)
    
    # =========================================================================
    # Directory Properties
    # =========================================================================
    
    @property
    def knowledge_base_dir(self) -> Path:
        """Root directory for knowledge base data."""
        return self.settings.base_dir / "data" / "knowledge_base"
    
    @property
    def projects_dir(self) -> Path:
        """Directory for project JSON files."""
        return self.knowledge_base_dir / "projects"
    
    @property
    def editais_dir(self) -> Path:
        """Directory for edital JSON files."""
        return self.knowledge_base_dir / "editais"
    
    @property
    def search_results_dir(self) -> Path:
        """Directory for search result JSONs."""
        return self.knowledge_base_dir / "search_results"
    
    @property
    def raw_pages_dir(self) -> Path:
        """Directory for raw scraped pages."""
        return self.knowledge_base_dir / "raw_pages"
    
    @property
    def pdfs_dir(self) -> Path:
        """Directory for downloaded PDFs."""
        return self.knowledge_base_dir / "pdfs"
    
    @property
    def backups_dir(self) -> Path:
        """Directory for database backups."""
        return self.settings.db_dir / "backups"
    
    # =========================================================================
    # Project Storage
    # =========================================================================
    
    def save_project(
        self, 
        project: FundepProject, 
        source: Optional[str] = None
    ) -> Union[Path, bool]:
        """Save a project to JSON file.
        
        Args:
            project: FundepProject to save
            source: Optional source identifier (scraping, search, etc.)
            
        Returns:
            Path to saved file, or False if save failed
        """
        try:
            filepath = self.projects_dir / f"{project.id}.json"
            
            data = project.model_dump(mode="json")
            data["_saved_at"] = datetime.utcnow().isoformat()
            if source:
                data["_source"] = source
            
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            
            logger.debug("Project saved", id=project.id, path=str(filepath), source=source)
            return filepath
        except Exception as e:
            logger.error("Failed to save project", id=project.id, error=str(e))
            return False
    
    def load_project(self, project_id: str) -> Optional[FundepProject]:
        """Load a project from JSON file.
        
        Args:
            project_id: Project ID to load
            
        Returns:
            FundepProject or None if not found
        """
        filepath = self.projects_dir / f"{project_id}.json"
        
        if not filepath.exists():
            return None
        
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        # Remove metadata fields
        data.pop("_saved_at", None)
        
        return FundepProject.model_validate(data)
    
    def list_projects(self) -> list[str]:
        """List all saved project IDs."""
        return [f.stem for f in self.projects_dir.glob("*.json")]
    
    def load_all_projects(self) -> list[FundepProject]:
        """Load all projects from disk."""
        projects = []
        for project_id in self.list_projects():
            project = self.load_project(project_id)
            if project:
                projects.append(project)
        return projects
    
    # =========================================================================
    # Search Results Storage
    # =========================================================================
    
    def save_search_results(
        self, 
        results: list[SearchResult], 
        source: str,
        query: Optional[str] = None
    ) -> Path:
        """Save search results to JSON file.
        
        Args:
            results: List of SearchResult objects
            source: Search source (tavily, duckduckgo, etc.)
            query: Optional query string for reference
            
        Returns:
            Path to saved file
        """
        timestamp = datetime.utcnow().strftime("%Y-%m-%d_%H%M%S")
        filename = f"{source}_{timestamp}.json"
        filepath = self.search_results_dir / filename
        
        data = {
            "source": source,
            "query": query,
            "timestamp": datetime.utcnow().isoformat(),
            "count": len(results),
            "results": [r.model_dump(mode="json") for r in results],
        }
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        logger.info("Search results saved", 
                   source=source, 
                   count=len(results),
                   path=str(filepath))
        return filepath
    
    def load_search_results(self, filepath: Union[str, Path]) -> list[SearchResult]:
        """Load search results from JSON file."""
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        return [SearchResult.model_validate(r) for r in data.get("results", [])]
    
    def list_search_result_files(self) -> list[Path]:
        """List all search result files."""
        return sorted(self.search_results_dir.glob("*.json"), reverse=True)
    
    # =========================================================================
    # Raw Pages Storage
    # =========================================================================
    
    def _url_to_path(self, url: str) -> Path:
        """Convert URL to filesystem path."""
        from urllib.parse import urlparse
        
        parsed = urlparse(url)
        domain = parsed.netloc.replace(":", "_")
        
        # Create hash of full URL for filename
        url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
        
        # Use path components if available
        path_parts = [p for p in parsed.path.split("/") if p]
        if path_parts:
            subdir = "_".join(path_parts[:2])[:50]  # Limit length
        else:
            subdir = "root"
        
        return self.raw_pages_dir / domain / subdir / f"{url_hash}.md"
    
    def save_raw_page(self, page: ScrapedPage) -> Path:
        """Save scraped page content to markdown file.
        
        Args:
            page: ScrapedPage with content
            
        Returns:
            Path to saved file
        """
        filepath = self._url_to_path(page.url)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        # Build markdown with metadata header
        content = f"""---
url: {page.url}
title: {page.title or 'N/A'}
scraped_at: {page.scraped_at.isoformat()}
source: {page.source}
---

# {page.title or 'Untitled'}

**URL:** {page.url}

---

{page.content or 'No content extracted.'}
"""
        
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
        
        logger.debug("Raw page saved", url=page.url, path=str(filepath))
        return filepath
    
    def load_raw_page(self, url: str) -> Optional[str]:
        """Load raw page content by URL."""
        filepath = self._url_to_path(url)
        
        if not filepath.exists():
            return None
        
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()
    
    def page_exists(self, url: str) -> bool:
        """Check if a page has been saved."""
        return self._url_to_path(url).exists()
    
    # =========================================================================
    # PDF Storage
    # =========================================================================
    
    def save_pdf(self, url: str, content: bytes) -> Optional[Path]:
        """Save PDF content to file.
        
        Args:
            url: Source URL for naming
            content: PDF binary content
            
        Returns:
            Path to saved file or None if failed
        """
        try:
            url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
            
            # Extract original filename from URL
            from urllib.parse import urlparse
            parsed = urlparse(url)
            original_name = parsed.path.split('/')[-1]
            if not original_name.endswith('.pdf'):
                original_name = f"{url_hash}.pdf"
            
            filepath = self.pdfs_dir / f"{url_hash}_{original_name}"
            
            with open(filepath, "wb") as f:
                f.write(content)
            
            # Save metadata
            meta_path = self.pdfs_dir / f"{url_hash}.meta.json"
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump({
                    "url": url,
                    "hash": url_hash,
                    "original_name": original_name,
                    "filepath": str(filepath),
                    "size_bytes": len(content),
                    "saved_at": datetime.utcnow().isoformat(),
                }, f, indent=2)
            
            logger.info("PDF saved", url=url, path=str(filepath), size_kb=len(content)//1024)
            return filepath
            
        except Exception as e:
            logger.error("Failed to save PDF", url=url, error=str(e))
            return None
    
    def pdf_exists(self, url: str) -> bool:
        """Check if a PDF has been saved for this URL."""
        url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
        meta_path = self.pdfs_dir / f"{url_hash}.meta.json"
        return meta_path.exists()
    
    def get_pdf_path(self, url: str) -> Optional[Path]:
        """Get path to saved PDF by URL."""
        url_hash = hashlib.sha256(url.encode()).hexdigest()[:16]
        meta_path = self.pdfs_dir / f"{url_hash}.meta.json"
        
        if not meta_path.exists():
            return None
        
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
            filepath = Path(meta.get("filepath", ""))
            return filepath if filepath.exists() else None
    
    # =========================================================================
    # Embeddings Backup
    # =========================================================================
    
    def backup_embeddings(self, embeddings: np.ndarray, project_ids: list[str]) -> Path:
        """Backup embeddings to numpy file.
        
        Args:
            embeddings: Numpy array of embeddings
            project_ids: Corresponding project IDs
            
        Returns:
            Path to backup directory
        """
        timestamp = datetime.utcnow().strftime("%Y-%m-%d_%H%M%S")
        backup_dir = self.backups_dir / timestamp
        backup_dir.mkdir(parents=True, exist_ok=True)
        
        # Save embeddings
        np.save(backup_dir / "embeddings.npy", embeddings)
        
        # Save project IDs mapping
        with open(backup_dir / "project_ids.json", "w") as f:
            json.dump(project_ids, f)
        
        logger.info("Embeddings backed up", 
                   count=len(project_ids),
                   path=str(backup_dir))
        return backup_dir
    
    def load_embeddings_backup(self, backup_path: Union[str, Path]) -> tuple[np.ndarray, list[str]]:
        """Load embeddings from backup."""
        backup_dir = Path(backup_path)
        
        embeddings = np.load(backup_dir / "embeddings.npy")
        
        with open(backup_dir / "project_ids.json", "r") as f:
            project_ids = json.load(f)
        
        return embeddings, project_ids
    
    # =========================================================================
    # Database Backup
    # =========================================================================
    
    def backup_database(self) -> Path:
        """Create a backup of the SQLite database.
        
        Returns:
            Path to backup file
        """
        timestamp = datetime.utcnow().strftime("%Y-%m-%d_%H%M%S")
        backup_dir = self.backups_dir / timestamp
        backup_dir.mkdir(parents=True, exist_ok=True)
        
        # Copy database file
        db_path = self.settings.database_path
        if db_path.exists():
            shutil.copy2(db_path, backup_dir / "fundep.db")
        
        # Copy FAISS index
        faiss_path = self.settings.faiss_index_path
        if faiss_path.exists():
            shutil.copy2(faiss_path, backup_dir / "vectors.faiss")
        
        # Copy metadata
        meta_path = self.settings.faiss_metadata_path
        if meta_path.exists():
            shutil.copy2(meta_path, backup_dir / "vectors_metadata.json")
        
        logger.info("Database backed up", path=str(backup_dir))
        return backup_dir
    
    # =========================================================================
    # Statistics
    # =========================================================================
    
    def get_storage_stats(self) -> dict:
        """Get statistics about stored data."""
        def count_files(directory: Path, pattern: str = "*") -> int:
            return len(list(directory.rglob(pattern)))
        
        def dir_size_mb(directory: Path) -> float:
            total = sum(f.stat().st_size for f in directory.rglob("*") if f.is_file())
            return round(total / (1024 * 1024), 2)
        
        return {
            "projects": {
                "count": count_files(self.projects_dir, "*.json"),
                "size_mb": dir_size_mb(self.projects_dir),
            },
            "editais": {
                "count": count_files(self.editais_dir, "*.json"),
                "size_mb": dir_size_mb(self.editais_dir),
            },
            "search_results": {
                "count": count_files(self.search_results_dir, "*.json"),
                "size_mb": dir_size_mb(self.search_results_dir),
            },
            "raw_pages": {
                "count": count_files(self.raw_pages_dir, "*.md"),
                "size_mb": dir_size_mb(self.raw_pages_dir),
            },
            "pdfs": {
                "count": count_files(self.pdfs_dir, "*.pdf"),
                "size_mb": dir_size_mb(self.pdfs_dir),
            },
            "database": {
                "size_mb": round(self.settings.database_path.stat().st_size / (1024 * 1024), 2) 
                          if self.settings.database_path.exists() else 0,
            },
            "faiss_index": {
                "size_mb": round(self.settings.faiss_index_path.stat().st_size / (1024 * 1024), 2)
                          if self.settings.faiss_index_path.exists() else 0,
            },
        }


# Singleton instance
_data_manager: Optional[DataManager] = None


def get_data_manager() -> DataManager:
    """Get singleton DataManager instance."""
    global _data_manager
    if _data_manager is None:
        _data_manager = DataManager()
    return _data_manager
