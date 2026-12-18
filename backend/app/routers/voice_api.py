"""
Grok Voice Session, Qdrant RAG Search, Long-Term Memory & Conversation History Endpoints.
"""

from typing import Dict

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request

from app.config import settings
from app.models.schemas import MemoryCreate, MemoryUpdate, RagSearchQuery
from app.services.memory import (
    add_memory,
    append_message,
    create_conversation,
    delete_conversation,
    delete_memory,
    get_conversation_messages,
    list_conversations,
    list_memories,
    update_memory,
)
from app.services.rag import rag_service
from app.services.security import check_patient_access, enforce_rate_limit, get_current_user, log_audit

router = APIRouter(prefix="/api", tags=["grok-voice-rag-memory"])

DEFAULT_PATIENT_ID = "PT-SR-0042"


@router.post("/voice/session")
async def create_grok_voice_session(
    request: Request,
    patient_id: str = DEFAULT_PATIENT_ID,
    user: Dict[str, str] = Depends(get_current_user),
) -> dict:
    """
    Mints a short-lived ephemeral xAI Realtime client secret (never exposes permanent XAI_API_KEY).
    Includes user memories and safety instructions for the voice session.
    """
    enforce_rate_limit(request, limit=30, window_seconds=60)
    check_patient_access(user, patient_id, mode="read")

    memories = list_memories(user["sub"], patient_id)
    memory_block = "\n".join(f"- [{m['category']}] {m['memory']}" for m in memories[:20]) or "None saved yet."

    system_instructions = (
        "You are the SUB ROSA Multilingual Healthcare Support Assistant.\n"
        "LANGUAGE: Automatically detect English, Hindi, Telugu, or mixed-language speech and reply naturally in the user's language.\n"
        "SAFETY: Never diagnose diseases or prescribe medication. Always distinguish patient-provided facts, extracted document text, and clinician-confirmed findings.\n"
        f"AUTHORIZED USER MEMORIES:\n{memory_block}"
    )

    if not settings.cloud_ai_enabled or not settings.xai_api_key:
        log_audit(user["sub"], user["role"], "voice_session_unconfigured", "voice_session", "", patient_id, "allowed")
        reason = (
            "Cloud AI providers are disabled by policy (local-first zero-spend mode)."
            if not settings.cloud_ai_enabled
            else "XAI_API_KEY is not configured in .env yet."
        )
        return {
            "configured": False,
            "cloud_ai_enabled": bool(settings.cloud_ai_enabled),
            "model": settings.grok_voice_model,
            "ws_url": f"wss://api.x.ai/v1/realtime?model={settings.grok_voice_model}",
            "instructions": system_instructions,
            "message": reason,
        }

    url = "https://api.x.ai/v1/realtime/client_secrets"
    headers = {
        "Authorization": f"Bearer {settings.xai_api_key}",
        "Content-Type": "application/json",
    }
    payload = {"expires_after": {"seconds": 60}}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code not in (200, 201):
            raise HTTPException(status_code=502, detail="Could not create Grok voice ephemeral token from xAI.")
        token_data = response.json()
        log_audit(user["sub"], user["role"], "voice_session_created", "voice_session", "", patient_id, "allowed")
        return {
            "configured": True,
            "model": settings.grok_voice_model,
            "ws_url": f"wss://api.x.ai/v1/realtime?model={settings.grok_voice_model}",
            "instructions": system_instructions,
            **token_data,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"xAI realtime token request failed: {exc}")


@router.post("/rag/search")
def search_patient_rag(
    payload: RagSearchQuery,
    request: Request,
    user: Dict[str, str] = Depends(get_current_user),
) -> dict:
    enforce_rate_limit(request, limit=60, window_seconds=60)
    check_patient_access(user, payload.patient_id, mode="read")
    chunks = rag_service.search_patient_knowledge(payload.patient_id, payload.query, limit=payload.limit)
    log_audit(user["sub"], user["role"], "rag_search", "qdrant_knowledge", payload.patient_id, payload.patient_id, "allowed")
    return {
        "patient_id": payload.patient_id,
        "query": payload.query,
        "chunks": chunks,
        "notice": "Untrusted extracted reference chunks; verify against original uploaded document.",
    }


@router.get("/memories")
def api_list_memories(patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="read")
    return {"memories": list_memories(user["sub"], patient_id)}


@router.post("/memories")
def api_add_memory(payload: MemoryCreate, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, payload.patient_id, mode="read")
    mem = add_memory(user["sub"], payload.patient_id, payload.category, payload.memory)
    return {"memory": mem}


@router.patch("/memories/{memory_id}")
def api_update_memory(memory_id: str, payload: MemoryUpdate, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    mem = update_memory(user["sub"], memory_id, payload.memory)
    if not mem:
        raise HTTPException(status_code=404, detail="Memory item not found for this user.")
    return {"memory": mem}


@router.delete("/memories/{memory_id}")
def api_delete_memory(memory_id: str, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    ok = delete_memory(user["sub"], memory_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Memory item not found for this user.")
    return {"deleted": memory_id}


@router.get("/conversations")
def api_list_conversations(patient_id: str = DEFAULT_PATIENT_ID, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    check_patient_access(user, patient_id, mode="read")
    return {"conversations": list_conversations(user["sub"], patient_id)}


@router.post("/conversations")
def api_create_conversation(
    title: str = "New Health Conversation",
    patient_id: str = DEFAULT_PATIENT_ID,
    user: Dict[str, str] = Depends(get_current_user),
) -> dict:
    check_patient_access(user, patient_id, mode="read")
    return {"conversation": create_conversation(user["sub"], patient_id, title)}


@router.get("/conversations/{conversation_id}")
def api_get_conversation(conversation_id: str, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    msgs = get_conversation_messages(user["sub"], conversation_id)
    if msgs is None:
        raise HTTPException(status_code=404, detail="Conversation not found or unauthorized.")
    return {"conversation_id": conversation_id, "messages": msgs}


@router.post("/conversations/{conversation_id}/messages")
def api_append_voice_message(
    conversation_id: str,
    role: str,
    content: str,
    language: str = "en",
    user: Dict[str, str] = Depends(get_current_user),
) -> dict:
    if role not in ("user", "assistant"):
        raise HTTPException(status_code=400, detail="Role must be 'user' or 'assistant'.")
    msg = append_message(user["sub"], conversation_id, role, content, language, provenance="ai_suggested" if role == "assistant" else "patient_provided")
    if not msg:
        raise HTTPException(status_code=404, detail="Conversation not found or unauthorized.")
    return {"message": msg}


@router.delete("/conversations/{conversation_id}")
def api_delete_conversation(conversation_id: str, user: Dict[str, str] = Depends(get_current_user)) -> dict:
    ok = delete_conversation(user["sub"], conversation_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversation not found or unauthorized.")
    return {"deleted": conversation_id}
