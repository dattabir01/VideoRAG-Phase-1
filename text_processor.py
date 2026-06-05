"""
Text processing utilities for document parsing and chunking.
"""
import re
from typing import List, Dict, Any
from pathlib import Path
import PyPDF2
import docx
from bs4 import BeautifulSoup


class TextProcessor:
    """Process and chunk text documents"""
    
    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 200):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    def extract_text(self, file_path: str, file_type: str) -> str:
        """Extract text from various file formats"""
        path = Path(file_path)

        # Explicit file_type takes priority; suffix is only a fallback when file_type is empty.
        resolved = (file_type or path.suffix.lstrip(".")).lower()

        if resolved == "txt":
            return self._extract_txt(file_path)
        elif resolved == "pdf":
            return self._extract_pdf(file_path)
        elif resolved in ("docx", "doc"):
            return self._extract_docx(file_path)
        elif resolved == "html":
            return self._extract_html(file_path)
        else:
            raise ValueError(f"Unsupported file type: {resolved!r}")
    
    def _extract_txt(self, file_path: str) -> str:
        """Extract text from TXT file"""
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()
    
    def _extract_pdf(self, file_path: str) -> str:
        """Extract text from PDF file"""
        text = []
        with open(file_path, 'rb') as f:
            pdf_reader = PyPDF2.PdfReader(f)
            for page in pdf_reader.pages:
                text.append(page.extract_text())
        return "\n\n".join(text)
    
    def _extract_docx(self, file_path: str) -> str:
        """Extract text from DOCX file"""
        doc = docx.Document(file_path)
        return "\n\n".join([para.text for para in doc.paragraphs])
    
    def _extract_html(self, file_path: str) -> str:
        """Extract text from HTML file"""
        with open(file_path, 'r', encoding='utf-8') as f:
            soup = BeautifulSoup(f.read(), 'html.parser')
            return soup.get_text(separator='\n', strip=True)
    
    def clean_text(self, text: str) -> str:
        """Clean and normalize text"""
        # Remove multiple whitespaces
        text = re.sub(r'\s+', ' ', text)
        
        # Remove special characters but keep basic punctuation
        text = re.sub(r'[^\w\s\.\,\!\?\-\:\;]', '', text)
        
        # Remove multiple newlines
        text = re.sub(r'\n+', '\n', text)
        
        return text.strip()
    
    def chunk_text(self, text: str) -> List[Dict[str, Any]]:
        """
        Split text into overlapping chunks.
        Returns list of dicts with chunk text and metadata.
        """
        # Split by sentences (simple approach)
        sentences = re.split(r'(?<=[.!?])\s+', text)
        
        chunks = []
        current_chunk = []
        current_length = 0
        
        for i, sentence in enumerate(sentences):
            sentence_length = len(sentence)
            
            if current_length + sentence_length > self.chunk_size and current_chunk:
                # Save current chunk
                chunk_text = " ".join(current_chunk)
                chunks.append({
                    "text": chunk_text,
                    "chunk_index": len(chunks),
                    "start_sentence": i - len(current_chunk),
                    "end_sentence": i - 1,
                    "char_count": len(chunk_text),
                })
                
                # Start new chunk with overlap
                overlap_size = 0
                overlap_chunk = []
                for sent in reversed(current_chunk):
                    overlap_size += len(sent)
                    overlap_chunk.insert(0, sent)
                    if overlap_size >= self.chunk_overlap:
                        break
                
                current_chunk = overlap_chunk
                current_length = overlap_size
            
            current_chunk.append(sentence)
            current_length += sentence_length
        
        # Add remaining chunk
        if current_chunk:
            chunk_text = " ".join(current_chunk)
            chunks.append({
                "text": chunk_text,
                "chunk_index": len(chunks),
                "start_sentence": len(sentences) - len(current_chunk),
                "end_sentence": len(sentences) - 1,
                "char_count": len(chunk_text),
            })
        
        return chunks
    
    def get_metadata(self, file_path: str) -> Dict[str, Any]:
        """Extract metadata from file"""
        path = Path(file_path)
        stat = path.stat()
        
        return {
            "filename": path.name,
            "file_type": path.suffix[1:] if path.suffix else "unknown",
            "file_size": stat.st_size,
            "created_at": stat.st_ctime,
            "modified_at": stat.st_mtime,
        }
