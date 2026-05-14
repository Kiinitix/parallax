"""
MemoryStore — ChromaDB-backed vector store for persistent RAG memory.

Handles:
  - Storing decisions and documents as embeddings
  - Retrieving relevant context for any query
  - Using nomic-embed-text via Ollama for embeddings (fully local)

Usage:
    from src.memory.store import MemoryStore
    mem = MemoryStore()
    mem.add("web apps are cheaper to build than mobile apps", source="decision-001")
    results = mem.retrieve("should I build mobile or web?")
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
from langchain_ollama import OllamaEmbeddings

from src.config import cfg
from src.logger import get_logger

logger = get_logger("memory.store")


class MemoryStore:
    """
    Persistent vector memory backed by ChromaDB + Ollama embeddings.
    All data is stored locally — no external services required.
    """

    def __init__(self):
        mem_cfg = cfg.memory["vector_store"]
        persist_dir = mem_cfg.get("persist_dir", str(Path("data") / "chroma"))
        collection_name = mem_cfg.get("collection_name", "decision_memory")
        embedding_model = mem_cfg.get("embedding_model", "nomic-embed-text")
        embedding_url = mem_cfg.get("embedding_base_url", cfg.ollama_base_url)

        # Ensure persist directory exists
        Path(persist_dir).mkdir(parents=True, exist_ok=True)

        # ChromaDB client
        self._client = chromadb.PersistentClient(
            path=persist_dir,
            settings=Settings(anonymized_telemetry=False),
        )

        # Ollama embeddings
        self._embeddings = OllamaEmbeddings(
            model=embedding_model,
            base_url=embedding_url,
        )

        # Get or create collection
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

        logger.info(
            f"MemoryStore ready — collection '{collection_name}' "
            f"({self._collection.count()} docs) at {persist_dir}"
        )

    # ── Write ──────────────────────────────────────────────────────────────

    def add(
        self,
        text: str,
        source: str = "unknown",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """
        Embed and store a piece of text.

        Args:
            text:     The text to store.
            source:   An identifier for where this came from (session ID, filename, etc.)
            metadata: Optional extra metadata dict.

        Returns:
            The document ID assigned.
        """
        doc_id = hashlib.md5(f"{source}:{text[:100]}".encode()).hexdigest()
        meta = {
            "source": source,
            "timestamp": datetime.utcnow().isoformat(),
            **(metadata or {}),
        }

        embedding = self._embeddings.embed_query(text)

        self._collection.upsert(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[text],
            metadatas=[meta],
        )
        logger.debug(f"Stored doc {doc_id[:8]} from source '{source}'")
        return doc_id

    def add_many(self, items: list[dict]) -> list[str]:
        """
        Batch add multiple documents.

        Each item should be: {"text": "...", "source": "...", "metadata": {...}}
        """
        return [
            self.add(
                item["text"],
                source=item.get("source", "unknown"),
                metadata=item.get("metadata"),
            )
            for item in items
        ]

    # ── Read ───────────────────────────────────────────────────────────────

    def retrieve(self, query: str, top_k: int | None = None) -> list[str]:
        """
        Retrieve the most relevant documents for a query.

        Args:
            query: Natural language query.
            top_k: Number of results (defaults to config value).

        Returns:
            List of document text strings, most relevant first.
        """
        if self._collection.count() == 0:
            logger.debug("Memory store is empty — skipping retrieval")
            return []

        k = top_k or cfg.memory["retrieval"]["top_k"]
        threshold = cfg.memory["retrieval"]["score_threshold"]

        query_embedding = self._embeddings.embed_query(query)

        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=min(k, self._collection.count()),
            include=["documents", "distances", "metadatas"],
        )

        docs = []
        for doc, distance, meta in zip(
            results["documents"][0],
            results["distances"][0],
            results["metadatas"][0],
        ):
            # ChromaDB cosine distance: 0 = identical, 2 = opposite
            # Convert to similarity score: 1 - (distance / 2)
            similarity = 1 - (distance / 2)
            if similarity >= threshold:
                source = meta.get("source", "unknown")
                docs.append(f"[source: {source}]\n{doc}")
                logger.debug(f"Retrieved doc (similarity={similarity:.2f}) from '{source}'")

        logger.info(f"Retrieved {len(docs)} relevant docs for query")
        return docs

    def retrieve_with_scores(self, query: str, top_k: int | None = None) -> list[dict]:
        """Like retrieve() but returns dicts with text, score, and metadata."""
        if self._collection.count() == 0:
            return []

        k = top_k or cfg.memory["retrieval"]["top_k"]
        threshold = cfg.memory["retrieval"]["score_threshold"]
        query_embedding = self._embeddings.embed_query(query)

        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=min(k, self._collection.count()),
            include=["documents", "distances", "metadatas"],
        )

        output = []
        for doc, distance, meta in zip(
            results["documents"][0],
            results["distances"][0],
            results["metadatas"][0],
        ):
            similarity = 1 - (distance / 2)
            if similarity >= threshold:
                output.append({
                    "text": doc,
                    "score": round(similarity, 4),
                    "source": meta.get("source", "unknown"),
                    "timestamp": meta.get("timestamp", ""),
                })
        return output

    # ── Store decision outcomes ────────────────────────────────────────────

    def store_decision(self, session_id: str, state: dict) -> None:
        """
        Persist a completed decision run into memory so future runs can learn from it.
        Call this after a graph run completes.
        """
        texts = []

        if state.get("problem_statement"):
            texts.append({
                "text": f"Problem: {state['problem_statement']}",
                "source": session_id,
                "metadata": {"type": "problem"},
            })

        if state.get("recommendation"):
            texts.append({
                "text": f"Recommendation: {state['recommendation']}",
                "source": session_id,
                "metadata": {"type": "recommendation"},
            })

        if state.get("research_summary"):
            texts.append({
                "text": state["research_summary"],
                "source": session_id,
                "metadata": {"type": "research"},
            })

        if texts:
            self.add_many(texts)
            logger.info(f"Stored {len(texts)} items from session {session_id}")

    # ── Maintenance ────────────────────────────────────────────────────────

    def count(self) -> int:
        return self._collection.count()

    def clear(self) -> None:
        """Delete all documents from the collection. Use with care."""
        self._client.delete_collection(self._collection.name)
        self._collection = self._client.get_or_create_collection(
            name=self._collection.name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.warning("Memory store cleared")
