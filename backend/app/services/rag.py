"""
RAG & PDF Knowledge Service using pypdf + Qdrant (Local On-Disk or Qdrant URL).

- Uses zero-Docker local on-disk Qdrant by default (or QDRANT_URL if configured).
- Keeps patient documents strictly scoped by `patient_id` metadata filters.
- Uses lightweight deterministic 256-dim hashed n-gram vector embeddings in pure Python
  (replaceable via `embed_text` with xAI embeddings or sentence-transformers).
"""

import hashlib
import io
import math
import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from pypdf import PdfReader
from qdrant_client import QdrantClient, models

from app.config import settings

COLLECTION_NAME = "subrosa_patient_knowledge"



# Begin clean implementation

import hashlib
import io
import math
import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Any

from pypdf import PdfReader
from qdrant_client import QdrantClient, models

from app.config import settings
from app.ai.provider_manager import ai_manager

# Constants
PATIENT_COLLECTION = "subrosa_patient_knowledge"
MEDICAL_COLLECTION = "aditya_medical_knowledge"
DEFAULT_VECTOR_SIZE = 256  # fallback for patient hash embeddings

# ---------------------------------------------------------------------------
# Embedding helper – uses Ollama embeddings via ai_manager
# ---------------------------------------------------------------------------

def embed_text(text: str) -> List[float]:
    """Obtain a semantic embedding via the global AI provider manager.

    Raises:
        RuntimeError: If the embedding provider fails to return a vector.
        ValueError: If the returned vector dimension does not match the expected collection size.
    """
    from app.ai.provider_manager import ai_manager
    vectors = ai_manager.embed([text])
    if not vectors or not isinstance(vectors[0], list):
        raise RuntimeError("Embedding generation failed for the provided text.")
    vec = vectors[0]
    # Determine expected dimension from the collection configuration.
    # For patient collection we use VECTOR_SIZE (256); for medical collection we will
    # validate against the collection's actual size at indexing time.
    # Here we simply return the raw vector; dimension checks happen where vectors are stored.
    return vec
    """Generate a semantic embedding for *text* using the global AI manager.
    The returned vector is normalized to unit length. If the embedding size differs
    from ``DEFAULT_VECTOR_SIZE`` it is returned as‑is (no truncation). For legacy
    patient documents we fall back to the deterministic hash embedding.
    """
    if not text:
        return [0.0] * DEFAULT_VECTOR_SIZE
    # Try semantic embedding via Ollama (or any configured provider)
    vectors = ai_manager.embed([text])
    if vectors and isinstance(vectors[0], list):
        vec = vectors[0]
    else:
        # Fallback deterministic hash embedding (preserves old behaviour)
        vec = _hash_embedding(text)
    # Normalize
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]

def _hash_embedding(text: str) -> List[float]:
    """Legacy deterministic 256‑dim bag‑of‑ngrams embedding.
    Kept for backward compatibility with existing patient vectors.
    """
    vec = [0.0] * DEFAULT_VECTOR_SIZE
    tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
    for tok in tokens:
        h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest()[:8], 16)
        vec[h % DEFAULT_VECTOR_SIZE] += 1.0
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3]
                ht = int(hashlib.md5(tri.encode("utf-8")).hexdigest()[:8], 16)
                vec[ht % DEFAULT_VECTOR_SIZE] += 0.35
    return vec

# ---------------------------------------------------------------------------
# PDF extraction and simple chunking
# ---------------------------------------------------------------------------

def extract_pdf_with_pypdf(data: bytes) -> str:
    """Return plain text from a PDF binary, collapsing whitespace."""
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [page.extract_text() or "" for page in reader.pages]
        return re.sub(r"\s+", " ", "\n".join(pages)).strip()
    except Exception:
        return ""

def chunk_text(text: str, size: int = 650, overlap: int = 100) -> List[str]:
    """Simple sliding‑window chunker.
    For production you may replace with a smarter semantic chunker.
    """
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return []
    chunks: List[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + size)
        chunks.append(clean[start:end])
        if end >= len(clean):
            break
        start = max(0, end - overlap)
    return chunks

# ---------------------------------------------------------------------------
# Patient‑specific RAG service (unchanged semantics, uses PATIENT_COLLECTION)
# ---------------------------------------------------------------------------
class PatientKnowledgeRAG:
    def __init__(self) -> None:
        self._client: Optional[QdrantClient] = None

    def _client_instance(self) -> QdrantClient:
        if self._client is None:
            if settings.qdrant_url:
                self._client = QdrantClient(url=settings.qdrant_url)
            else:
                path = Path(settings.qdrant_path)
                path.mkdir(parents=True, exist_ok=True)
                self._client = QdrantClient(path=str(path))
            if not self._client.collection_exists(PATIENT_COLLECTION):
                self._client.create_collection(
                    collection_name=PATIENT_COLLECTION,
                    vectors_config=models.VectorParams(
                        size=DEFAULT_VECTOR_SIZE,
                        distance=models.Distance.COSINE,
                    ),
                )
        return self._client

    def _patient_vector(self, text: str) -> List[float]:
        vec = _hash_embedding(text)
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        normalized = [v / norm for v in vec]
        if len(normalized) != DEFAULT_VECTOR_SIZE:
            raise ValueError(f"Expected {DEFAULT_VECTOR_SIZE}-dim patient vector, got {len(normalized)}")
        return normalized

    def index_document(self, patient_id: str, document_id: str, file_name: str, text: str) -> int:
        chunks = chunk_text(text)
        if not chunks:
            return 0
        points = []
        for idx, chunk in enumerate(chunks):
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{patient_id}:{document_id}:{idx}"))
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=self._patient_vector(chunk),
                    payload={
                        "patient_id": patient_id,
                        "document_id": document_id,
                        "file_name": file_name,
                        "chunk_index": idx,
                        "text": chunk,
                    },
                )
            )
        self._client_instance().upsert(collection_name=PATIENT_COLLECTION, points=points)
        return len(points)

    def delete_document_vectors(self, patient_id: str, document_id: str) -> None:
        self._client_instance().delete(
            collection_name=PATIENT_COLLECTION,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(key="patient_id", match=models.MatchValue(value=patient_id)),
                        models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id)),
                    ]
                )
            ),
        )

    def search_patient_knowledge(self, patient_id: str, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        if not query.strip():
            return []
        vector = self._patient_vector(query)
        res = self._client_instance().query_points(
            collection_name=PATIENT_COLLECTION,
            query=vector,
            query_filter=models.Filter(
                must=[models.FieldCondition(key="patient_id", match=models.MatchValue(value=patient_id))]
            ),
            limit=limit,
        )
        return [
            {
                "document_id": item.payload.get("document_id", ""),
                "file_name": item.payload.get("file_name", ""),
                "chunk_index": item.payload.get("chunk_index", 0),
                "text": item.payload.get("text", ""),
                "score": round(float(item.score or 0.0), 3),
            }
            for item in res.points
        ]

# ---------------------------------------------------------------------------
# General medical knowledge RAG service (uses MEDICAL_COLLECTION)
# ---------------------------------------------------------------------------
class MedicalKnowledgeRAG:
    def __init__(self) -> None:
        self._client: Optional[QdrantClient] = None
        self._vector_size: Optional[int] = None

    def _client_instance(self) -> QdrantClient:
        if self._client is None:
            if settings.qdrant_url:
                self._client = QdrantClient(url=settings.qdrant_url)
            else:
                path = Path(settings.qdrant_path)
                path.mkdir(parents=True, exist_ok=True)
                self._client = QdrantClient(path=str(path))
            # Determine vector size from a sample embedding if not known
            if self._vector_size is None:
                sample = embed_text("sample")
                self._vector_size = len(sample)
            if not self._client.collection_exists(MEDICAL_COLLECTION):
                self._client.create_collection(
                    collection_name=MEDICAL_COLLECTION,
                    vectors_config=models.VectorParams(
                        size=self._vector_size,
                        distance=models.Distance.COSINE,
                    ),
                )
        return self._client

    def index_document(self, source_id: str, title: str, text: str, metadata: Optional[Dict[str, Any]] = None) -> int:
        """Ingest a medical knowledge document.
        ``source_id`` should be a stable identifier (e.g., DOI).
        """
        chunks = chunk_text(text)
        if not chunks:
            return 0
        points = []
        for idx, chunk in enumerate(chunks):
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{source_id}:{idx}"))
            payload: Dict[str, Any] = {
                "source_id": source_id,
                "title": title,
                "chunk_index": idx,
                "text": chunk,
            }
            if metadata:
                payload.update(metadata)
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector=embed_text(chunk),
                    payload=payload,
                )
            )
        self._client_instance().upsert(collection_name=MEDICAL_COLLECTION, points=points)
        return len(points)

    def delete_document(self, source_id: str) -> None:
        self._client_instance().delete(
            collection_name=MEDICAL_COLLECTION,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[models.FieldCondition(key="source_id", match=models.MatchValue(value=source_id))]
                )
            ),
        )

    def search(self, query: str, limit: int = 5, filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        if not query.strip():
            return []
        vector = embed_text(query)
        q_filter = None
        if filters:
            must = [models.FieldCondition(key=k, match=models.MatchValue(value=v)) for k, v in filters.items()]
            q_filter = models.Filter(must=must)
        res = self._client_instance().query_points(
            collection_name=MEDICAL_COLLECTION,
            query=vector,
            query_filter=q_filter,
            limit=limit,
        )
        return [
            {
                "source_id": item.payload.get("source_id", ""),
                "title": item.payload.get("title", ""),
                "chunk_index": item.payload.get("chunk_index", 0),
                "text": item.payload.get("text", ""),
                "score": round(float(item.score or 0.0), 3),
                **{k: v for k, v in item.payload.items() if k not in {"source_id", "title", "chunk_index", "text"}},
            }
            for item in res.points
        ]

    def answer_query(self, patient_id: str, query: str, limit: int = 5) -> Dict[str, Any]:
        """Combine patient‑specific and generic knowledge, then ask the LLM.
        Returns ``answer`` string and the raw chunks used for context.
        """
        patient_chunks = rag_service.search_patient_knowledge(patient_id, query, limit=limit)
        knowledge_chunks = self.search(query, limit=limit * 2)
        # Build prompt with citations
        citation_parts = []
        for c in patient_chunks:
            citation_parts.append(f"[Patient:{c['document_id']}:{c['chunk_index']}] {c['text']}")
        for c in knowledge_chunks:
            citation_parts.append(f"[Source:{c['source_id']}:{c['chunk_index']}] {c['text']}")
        context = "\n".join(citation_parts)
        prompt = (
            "You are a medical assistant. Use the following context to answer the user query. "
            "Cite sources using the format [[source_id:chunk_index]]. If uncertain, say so.\n"
            f"Context:\n{context}\n\nUser query: {query}\n"
        )
        from app.ai.provider_manager import ai_manager
        response = ai_manager.chat(
            ChatRequest(
                request_id=str(uuid.uuid4()),
                messages=[{"role": "user", "content": prompt}],
                model=None,
            )
        )
        return {"answer": response.content, "patient_chunks": patient_chunks, "knowledge_chunks": knowledge_chunks}

# Global service instances
rag_service = PatientKnowledgeRAG()
medical_knowledge_rag = MedicalKnowledgeRAG()
# End clean implementation
