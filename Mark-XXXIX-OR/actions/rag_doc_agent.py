"""
actions/rag_doc_agent.py — Smart RAG Document Q&A System for KANIX AI Base

Provides capability to index PDF, Word (.docx), TXT, and Markdown files
into Vector Memory and perform semantic question answering (RAG).
"""

import os
from pathlib import Path
from typing import Dict, Any, Optional

from memory.vector_memory import add_to_vector_memory, search_vector_memory, get_rag_context
from core.smart_router import route_llm_query

def _read_file_content(file_path: str) -> str:
    """Extracts raw text content from PDF, DOCX, TXT, or MD files."""
    path = Path(file_path)
    if not path.exists():
        return ""

    ext = path.suffix.lower()

    if ext in [".txt", ".md", ".json", ".py", ".csv", ".html"]:
        try:
            return path.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            print(f"[RAGDocAgent] Error reading text file: {e}")
            return ""

    elif ext == ".pdf":
        try:
            import pypdf
            reader = pypdf.PdfReader(str(path))
            text = ""
            for page in reader.pages:
                text += (page.extract_text() or "") + "\n"
            return text
        except Exception:
            # Fallback if pypdf not available or fails
            try:
                import fitz  # PyMuPDF
                doc = fitz.open(str(path))
                text = ""
                for page in doc:
                    text += page.get_text()
                return text
            except Exception as e:
                print(f"[RAGDocAgent] PDF extraction error: {e}")
                return ""

    elif ext in [".docx", ".doc"]:
        try:
            import docx
            doc = docx.Document(str(path))
            return "\n".join([p.text for p in doc.paragraphs if p.text])
        except Exception as e:
            print(f"[RAGDocAgent] DOCX extraction error: {e}")
            return ""

    return ""


def index_document(file_path: str) -> str:
    """Indexes a document into Vector RAG memory."""
    path = Path(file_path)
    if not path.exists():
        return f"File not found: {file_path}"

    content = _read_file_content(file_path)
    if not content:
        return f"Could not extract readable text from '{path.name}'."

    # Split into chunks (~500 chars)
    chunk_size = 500
    chunks = [content[i:i+chunk_size] for i in range(0, len(content), chunk_size)]
    
    indexed_count = 0
    for idx, chunk in enumerate(chunks[:20]):  # Index up to 20 chunks
        add_to_vector_memory(chunk, source=path.name, metadata={"chunk": idx, "file": str(path)})
        indexed_count += 1

    return f"Indexed '{path.name}' ({indexed_count} chunks) into RAG Vector Store."


def query_document(query: str, file_path: Optional[str] = None) -> str:
    """Queries vector memory or specific file using RAG + LLM."""
    if file_path and Path(file_path).exists():
        index_document(file_path)

    context = get_rag_context(query)
    prompt = (
        f"You are Shrimati Document Q&A Agent.\n"
        f"Based on the following retrieved context, answer the user question accurately.\n\n"
        f"{context}\n"
        f"User Question: {query}"
    )

    res = route_llm_query(prompt)
    return res.get("text", "No response generated.")


def rag_doc_agent(parameters: dict, player=None, speak=None) -> str:
    """
    Called from main.py / api.py.
    
    parameters:
        action: index | query | summarize
        file_path: Path to PDF/DOCX/TXT file
        question: Question to ask about document
    """
    params = parameters or {}
    action = params.get("action", "query").lower().strip()
    file_path = params.get("file_path", "")
    question = params.get("question", params.get("query", ""))

    if action == "index":
        if not file_path:
            return "Please specify file_path to index."
        res = index_document(file_path)
        if player: player.write_log(f"[RAG] {res}")
        return res

    elif action == "summarize":
        if not file_path:
            return "Please specify file_path to summarize."
        return query_document("Provide a detailed summary of this document.", file_path=file_path)

    else:
        if not question:
            return "Please specify a question to ask about the document."
        res = query_document(question, file_path=file_path)
        if player: player.write_log(f"[RAG] Q: {question[:30]}...")
        if speak: speak(res[:150])
        return res
