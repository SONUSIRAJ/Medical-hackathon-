"""
Future RAG Integration Contract (SET 03 Boundary — NOT Implemented Yet).

Defines the interfaces required for Phase 3 so medical knowledge retrieval
can plug in without rewriting the frontend or core API routes.
"""

from dataclasses import dataclass, field
from typing import List, Protocol


@dataclass(frozen=True)
class ReferenceChunk:
    chunk_id: str
    source_title: str
    source_version: str
    passage: str
    similarity_score: float


@dataclass(frozen=True)
class RetrievalResult:
    status: str  # "not_configured" | "ready" | "error"
    query_summary: str
    chunks: List[ReferenceChunk] = field(default_factory=list)
    notice: str = ""


class MedicalKnowledgeRetriever(Protocol):
    """Contract for future trusted medical corpus ingestion & vector search."""

    def ingest_reference(self, title: str, version: str, content: str) -> dict:
        ...

    def retrieve_evidence(self, patient_context: str, top_k: int = 4) -> RetrievalResult:
        ...


class StubMedicalKnowledgeRetriever:
    """Honest placeholder until curated medical corpus & vector store are connected."""

    def ingest_reference(self, title: str, version: str, content: str) -> dict:
        return {
            "status": "not_configured",
            "title": title,
            "version": version,
            "message": "RAG ingestion is scheduled for Phase 3; no vector store connected yet.",
        }

    def retrieve_evidence(self, patient_context: str, top_k: int = 4) -> RetrievalResult:
        return RetrievalResult(
            status="not_configured",
            query_summary=patient_context[:120],
            chunks=[],
            notice="RAG retrieval is not enabled in SET 03. Using clearly labelled demo reference placeholders only.",
        )
