"""
File Processing Adapter Implementation

This module provides adapter for file processing operations,
handling document ingestion, text extraction, and file management.
"""

import os
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import mimetypes

from ..core.config import settings
from ..core.exceptions import ExternalServiceException
from ..core.logging import get_logger

logger = get_logger(__name__)


class FileProcessingAdapter:
    """
    Adapter for file processing operations.

    Handles document ingestion, text extraction, and file management.
    """

    # Supported file types and their MIME types
    SUPPORTED_TYPES = {
        'text/plain': ['.txt', '.md', '.markdown', '.mdown', '.mdx'],
        'text/markdown': ['.md', '.markdown', '.mdown', '.mdx'],
        'application/pdf': ['.pdf'],
        'text/html': ['.html', '.htm'],
        'application/json': ['.json'],
        'text/csv': ['.csv'],
        'application/xml': ['.xml'],
        'text/xml': ['.xml']
    }

    def __init__(self):
        """Initialize the file processing adapter."""
        self.supported_extensions = self._get_supported_extensions()

    def _get_supported_extensions(self) -> List[str]:
        """Get list of supported file extensions."""
        extensions = []
        for exts in self.SUPPORTED_TYPES.values():
            extensions.extend(exts)
        return extensions

    def is_supported_file(self, file_path: str) -> bool:
        """
        Check if file type is supported.

        Args:
            file_path: Path to the file

        Returns:
            True if supported, False otherwise
        """
        _, ext = os.path.splitext(file_path.lower())
        return ext in self.supported_extensions

    def get_file_info(self, file_path: str) -> Dict[str, Any]:
        """
        Get information about a file.

        Args:
            file_path: Path to the file

        Returns:
            File information dictionary
        """
        try:
            path = Path(file_path)
            stat = path.stat()

            mime_type, _ = mimetypes.guess_type(file_path)

            return {
                "path": str(path),
                "name": path.name,
                "extension": path.suffix.lower(),
                "size": stat.st_size,
                "modified": stat.st_mtime,
                "mime_type": mime_type,
                "supported": self.is_supported_file(file_path)
            }

        except Exception as e:
            logger.error(f"Failed to get file info for {file_path}: {e}")
            raise ExternalServiceException(f"Failed to get file info: {e}")

    async def extract_text(self, file_path: str) -> str:
        """
        Extract text content from a file.

        Args:
            file_path: Path to the file

        Returns:
            Extracted text content
        """
        try:
            if not self.is_supported_file(file_path):
                raise ExternalServiceException(f"Unsupported file type: {file_path}")

            mime_type, _ = mimetypes.guess_type(file_path)

            if mime_type == 'text/plain' or mime_type == 'text/markdown':
                return await self._extract_text_file(file_path)
            elif mime_type == 'application/pdf':
                return await self._extract_pdf_file(file_path)
            elif mime_type == 'text/html':
                return await self._extract_html_file(file_path)
            elif mime_type == 'application/json':
                return await self._extract_json_file(file_path)
            else:
                # Default to text extraction
                return await self._extract_text_file(file_path)

        except Exception as e:
            logger.error(f"Failed to extract text from {file_path}: {e}")
            raise ExternalServiceException(f"Failed to extract text: {e}")

    async def _extract_text_file(self, file_path: str) -> str:
        """Extract text from plain text/markdown files."""
        loop = asyncio.get_event_loop()

        def _read_file():
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()
            except UnicodeDecodeError:
                # Try with different encoding
                with open(file_path, 'r', encoding='latin-1') as f:
                    return f.read()

        return await loop.run_in_executor(None, _read_file)

    async def _extract_pdf_file(self, file_path: str) -> str:
        """Extract text from PDF files."""
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ExternalServiceException("PDF processing requires pypdf package")

        loop = asyncio.get_event_loop()

        def _extract_pdf():
            with open(file_path, 'rb') as file:
                pdf_reader = PdfReader(file)
                text = ""
                for page in pdf_reader.pages:
                    text += page.extract_text() + "\n"
                return text

        return await loop.run_in_executor(None, _extract_pdf)

    async def _extract_html_file(self, file_path: str) -> str:
        """Extract text from HTML files."""
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            # Fallback to simple text extraction
            return await self._extract_text_file(file_path)

        loop = asyncio.get_event_loop()

        def _extract_html():
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                soup = BeautifulSoup(f.read(), 'html.parser')

                # Remove script and style elements
                for script in soup(["script", "style"]):
                    script.extract()

                # Get text
                text = soup.get_text()

                # Clean up whitespace
                lines = (line.strip() for line in text.splitlines())
                chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
                text = ' '.join(chunk for chunk in chunks if chunk)

                return text

        return await loop.run_in_executor(None, _extract_html)

    async def _extract_json_file(self, file_path: str) -> str:
        """Extract readable text from JSON files."""
        import json

        loop = asyncio.get_event_loop()

        def _extract_json():
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Convert JSON to readable text
            return json.dumps(data, indent=2, ensure_ascii=False)

        return await loop.run_in_executor(None, _extract_json)

    async def chunk_text(
        self,
        text: str,
        chunk_size: int = 1000,
        overlap: int = 100
    ) -> List[str]:
        """
        Split text into overlapping chunks.

        Args:
            text: Text to chunk
            chunk_size: Size of each chunk
            overlap: Overlap between chunks

        Returns:
            List of text chunks
        """
        if not text or chunk_size <= 0:
            return []

        words = text.split()
        if not words:
            return []

        chunks = []
        start = 0

        while start < len(words):
            end = min(start + chunk_size, len(words))
            chunk = " ".join(words[start:end])
            chunks.append(chunk)

            if end == len(words):
                break

            start = max(0, end - overlap)

        return chunks

    async def process_directory(
        self,
        directory_path: str,
        recursive: bool = True,
        file_filter: Optional[callable] = None
    ) -> List[Dict[str, Any]]:
        """
        Process all supported files in a directory.

        Args:
            directory_path: Path to directory
            recursive: Whether to process subdirectories
            file_filter: Optional filter function

        Returns:
            List of processed file information
        """
        try:
            path = Path(directory_path)
            if not path.exists() or not path.is_dir():
                raise ExternalServiceException(f"Directory not found: {directory_path}")

            processed_files = []
            loop = asyncio.get_event_loop()

            def _process_files():
                files = []
                pattern = "**/*" if recursive else "*"

                for file_path in path.glob(pattern):
                    if file_path.is_file() and self.is_supported_file(str(file_path)):
                        if file_filter and not file_filter(file_path):
                            continue

                        try:
                            file_info = self.get_file_info(str(file_path))
                            files.append(file_info)
                        except Exception as e:
                            logger.warning(f"Failed to process {file_path}: {e}")

                return files

            processed_files = await loop.run_in_executor(None, _process_files)

            logger.info(f"Processed {len(processed_files)} files from {directory_path}")
            return processed_files

        except Exception as e:
            logger.error(f"Failed to process directory {directory_path}: {e}")
            raise ExternalServiceException(f"Failed to process directory: {e}")

    async def validate_file(self, file_path: str) -> Dict[str, Any]:
        """
        Validate a file for processing.

        Args:
            file_path: Path to the file

        Returns:
            Validation result
        """
        try:
            if not os.path.exists(file_path):
                return {
                    "valid": False,
                    "error": "File does not exist"
                }

            if not os.path.isfile(file_path):
                return {
                    "valid": False,
                    "error": "Path is not a file"
                }

            file_info = self.get_file_info(file_path)

            if not file_info["supported"]:
                return {
                    "valid": False,
                    "error": f"Unsupported file type: {file_info['mime_type']}"
                }

            if file_info["size"] == 0:
                return {
                    "valid": False,
                    "error": "File is empty"
                }

            # Check file size limit (100MB)
            max_size = 100 * 1024 * 1024
            if file_info["size"] > max_size:
                return {
                    "valid": False,
                    "error": f"File too large: {file_info['size']} bytes (max: {max_size})"
                }

            return {
                "valid": True,
                "file_info": file_info
            }

        except Exception as e:
            return {
                "valid": False,
                "error": f"Validation failed: {str(e)}"
            }
