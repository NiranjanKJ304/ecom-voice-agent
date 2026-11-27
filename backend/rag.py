"""
Lightweight RAG (Retrieval-Augmented Generation) engine for knowledge_docs/*.md.

Uses scikit-learn TF-IDF + cosine similarity for fast, dependency-light semantic search
over the warehouse SOP and incident Markdown documents.

No external embedding API calls or vector databases needed.
"""

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# ============================================================================
# Document Loading & Chunking
# ============================================================================

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_KNOWLEDGE_DIR = _PROJECT_ROOT / "knowledge_docs"

# Chunk separator: split on markdown H2 (## ) headings
_SECTION_SPLIT_PATTERN = re.compile(r"(?=^## )", re.MULTILINE)


def _load_documents(knowledge_dir: Optional[Path] = None) -> List[Dict]:
    """
    Loads all .md files from knowledge_docs/, splits them into section-level chunks,
    and returns a list of dicts with metadata.

    Each chunk dict:
        {
            "file": "fulfillment_sop.md",
            "title": "Fulfillment Standard Operating Procedure (SOP)",
            "section": "2.2 Picking",
            "content": "... full section text ...",
            "chunk_id": "fulfillment_sop.md::2.2 Picking"
        }
    """
    docs_dir = knowledge_dir or _KNOWLEDGE_DIR
    chunks: List[Dict] = []

    if not docs_dir.exists():
        return chunks

    for md_file in sorted(docs_dir.glob("*.md")):
        raw_text = md_file.read_text(encoding="utf-8")
        file_name = md_file.name

        # Extract document title from first H1 heading
        title_match = re.match(r"^#\s+(.+)", raw_text)
        doc_title = title_match.group(1).strip() if title_match else file_name

        # Split into sections by H2 headings
        sections = _SECTION_SPLIT_PATTERN.split(raw_text)

        for section in sections:
            section = section.strip()
            if not section:
                continue

            # Extract section heading
            heading_match = re.match(r"^##\s+(.+)", section)
            if heading_match:
                section_heading = heading_match.group(1).strip()
            else:
                section_heading = doc_title  # Preamble before first H2

            chunk_id = f"{file_name}::{section_heading}"

            chunks.append({
                "file": file_name,
                "title": doc_title,
                "section": section_heading,
                "content": section,
                "chunk_id": chunk_id,
            })

    return chunks


# ============================================================================
# TF-IDF Index
# ============================================================================

class KnowledgeBase:
    """
    In-memory TF-IDF index over knowledge document chunks.
    Thread-safe for reads after build().
    """

    def __init__(self, knowledge_dir: Optional[Path] = None):
        self._knowledge_dir = knowledge_dir
        self._chunks: List[Dict] = []
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._tfidf_matrix = None
        self._built = False

    def build(self) -> "KnowledgeBase":
        """Loads documents, builds TF-IDF matrix. Call once at startup."""
        self._chunks = _load_documents(self._knowledge_dir)
        if not self._chunks:
            self._built = True
            return self

        corpus = [chunk["content"] for chunk in self._chunks]

        self._vectorizer = TfidfVectorizer(
            stop_words="english",
            max_features=5000,
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        self._tfidf_matrix = self._vectorizer.fit_transform(corpus)
        self._built = True
        return self

    def search(self, query: str, top_k: int = 3, min_score: float = 0.05) -> List[Dict]:
        """
        Searches the knowledge base for chunks relevant to the query.

        Returns list of dicts sorted by relevance:
            [
                {
                    "file": "fulfillment_sop.md",
                    "title": "Fulfillment Standard Operating Procedure (SOP)",
                    "section": "2.2 Picking",
                    "content": "...",
                    "score": 0.42,
                    "chunk_id": "fulfillment_sop.md::2.2 Picking"
                },
                ...
            ]
        """
        if not self._built:
            self.build()

        if not self._chunks or self._vectorizer is None:
            return []

        query_vec = self._vectorizer.transform([query])
        similarities = cosine_similarity(query_vec, self._tfidf_matrix).flatten()

        # Get top-k indices above min_score threshold
        scored_indices = [
            (idx, float(score))
            for idx, score in enumerate(similarities)
            if score >= min_score
        ]
        scored_indices.sort(key=lambda x: x[1], reverse=True)
        top_results = scored_indices[:top_k]

        results = []
        for idx, score in top_results:
            chunk = self._chunks[idx].copy()
            chunk["score"] = round(score, 4)
            results.append(chunk)

        return results

    @property
    def chunk_count(self) -> int:
        return len(self._chunks)

    @property
    def file_count(self) -> int:
        return len(set(c["file"] for c in self._chunks))


# ============================================================================
# Module-Level Singleton
# ============================================================================

_kb_instance: Optional[KnowledgeBase] = None


def get_knowledge_base() -> KnowledgeBase:
    """Returns the module-level singleton KnowledgeBase, building it on first access."""
    global _kb_instance
    if _kb_instance is None:
        _kb_instance = KnowledgeBase().build()
    return _kb_instance


def search_knowledge_base(query: str, top_k: int = 3) -> List[Dict]:
    """
    Convenience function: searches the global knowledge base.
    Returns list of relevant chunks with file, section, content, and score.
    """
    return get_knowledge_base().search(query, top_k=top_k)
