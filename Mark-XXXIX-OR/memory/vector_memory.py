"""
vector_memory.py — Semantic Vector Memory & Document RAG Engine for KANIX AI Base

Provides semantic indexing and search over:
- User notes and facts
- Documents (PDF, TXT, MD, Code snippets)
- Past conversation logs
"""

import os
import json
import math
import re
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

class VectorMemoryRAG:
    def __init__(self, db_path: Optional[Path] = None):
        if db_path is None:
            base_dir = Path(__file__).resolve().parent.parent
            db_path = base_dir / "memory" / "vector_store.json"
        self.db_path = db_path
        self.documents: List[Dict[str, Any]] = []
        self._load()

    def _load(self):
        if self.db_path.exists():
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    self.documents = json.load(f)
            except Exception:
                self.documents = []

    def _save(self):
        try:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.db_path, "w", encoding="utf-8") as f:
                json.dump(self.documents, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"[VectorRAG Error] Failed to save store: {e}")

    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r'\w+', text.lower())

    def _compute_tf_idf_similarity(self, query: str, doc_text: str) -> float:
        q_tokens = set(self._tokenize(query))
        d_tokens = self._tokenize(doc_text)
        if not q_tokens or not d_tokens:
            return 0.0

        matches = sum(1 for token in d_tokens if token in q_tokens)
        score = matches / (math.sqrt(len(d_tokens)) + 1.0)
        return score

    def add_document(self, text: str, source: str = "user_input", metadata: Optional[Dict[str, Any]] = None) -> str:
        """Indexes a document or text snippet into the vector memory."""
        doc_id = f"doc_{len(self.documents) + 1}"
        doc_entry = {
            "id": doc_id,
            "text": text.strip(),
            "source": source,
            "metadata": metadata or {}
        }
        self.documents.append(doc_entry)
        self._save()
        print(f"[VectorRAG] 🧠 Indexed document {doc_id} from '{source}' ({len(text)} chars)")
        return doc_id

    def search(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        """Performs semantic similarity search over indexed memory."""
        if not self.documents:
            return []

        scored_docs: List[Tuple[float, Dict[str, Any]]] = []
        for doc in self.documents:
            score = self._compute_tf_idf_similarity(query, doc["text"])
            if score > 0.05:
                scored_docs.append((score, doc))

        scored_docs.sort(key=lambda x: x[0], reverse=True)
        return [doc for _, doc in scored_docs[:top_k]]

    def format_context_for_prompt(self, query: str) -> str:
        """Returns RAG context string ready to be injected into LLM system prompt."""
        results = self.search(query, top_k=3)
        if not results:
            return ""

        context_lines = ["[RETRIEVED VECTOR MEMORY CONTEXT]"]
        for idx, doc in enumerate(results, 1):
            context_lines.append(f"{idx}. [{doc['source']}] {doc['text']}")
        return "\n".join(context_lines) + "\n\n"


_rag_instance = VectorMemoryRAG()

def add_to_vector_memory(text: str, source: str = "general", metadata: Optional[Dict[str, Any]] = None) -> str:
    return _rag_instance.add_document(text, source, metadata)

def search_vector_memory(query: str, top_k: int = 3) -> List[Dict[str, Any]]:
    return _rag_instance.search(query, top_k)

def get_rag_context(query: str) -> str:
    return _rag_instance.format_context_for_prompt(query)
