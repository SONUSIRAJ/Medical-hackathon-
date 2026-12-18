"""
Separate Long-Term User Memory Service & Conversation History Service.
Strictly scoped by user_id and patient_id.
"""

import json
import secrets
from typing import Dict, List, Optional

from app.db.sqlite_db import now_iso, sqlite_db
from app.services.security import sanitize_text


def list_memories(user_id: str, patient_id: str) -> List[dict]:
    with sqlite_db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM user_memories WHERE user_id = ? AND patient_id = ? ORDER BY updated_at DESC LIMIT 50",
            (user_id, patient_id),
        ).fetchall()
        return [dict(r) for r in rows]


def add_memory(user_id: str, patient_id: str, category: str, memory_text: str) -> dict:
    mem_id = f"mem-{secrets.token_hex(6)}"
    ts = now_iso()
    clean_cat = sanitize_text(category, 40) or "preference"
    clean_mem = sanitize_text(memory_text, 400)
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO user_memories (id, user_id, patient_id, category, memory, source, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (mem_id, user_id, patient_id, clean_cat, clean_mem, "user_confirmed", ts, ts),
        )
        row = conn.execute("SELECT * FROM user_memories WHERE id = ?", (mem_id,)).fetchone()
        return dict(row)


def update_memory(user_id: str, memory_id: str, memory_text: str) -> Optional[dict]:
    ts = now_iso()
    with sqlite_db.connect() as conn:
        cur = conn.execute(
            "UPDATE user_memories SET memory = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (sanitize_text(memory_text, 400), ts, memory_id, user_id),
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM user_memories WHERE id = ?", (memory_id,)).fetchone()
        return dict(row)


def delete_memory(user_id: str, memory_id: str) -> bool:
    with sqlite_db.connect() as conn:
        cur = conn.execute("DELETE FROM user_memories WHERE id = ? AND user_id = ?", (memory_id, user_id))
        return cur.rowcount > 0


def list_conversations(user_id: str, patient_id: str) -> List[dict]:
    with sqlite_db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM conversations WHERE user_id = ? AND patient_id = ? ORDER BY updated_at DESC",
            (user_id, patient_id),
        ).fetchall()
        return [dict(r) for r in rows]


def create_conversation(user_id: str, patient_id: str, title: str = "New Health Conversation") -> dict:
    conv_id = f"conv-{secrets.token_hex(6)}"
    ts = now_iso()
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO conversations (id, user_id, patient_id, title, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (conv_id, user_id, patient_id, sanitize_text(title, 120) or "New Health Conversation", ts, ts),
        )
        row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
        return dict(row)


def get_conversation_messages(user_id: str, conversation_id: str) -> Optional[List[dict]]:
    with sqlite_db.connect() as conn:
        owner = conn.execute(
            "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if not owner:
            return None
        rows = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
            (conversation_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["citations"] = json.loads(d.pop("citations_json", "[]") or "[]")
            except Exception:
                d["citations"] = []
            out.append(d)
        return out


def append_message(
    user_id: str,
    conversation_id: str,
    role: str,
    content: str,
    language: str = "en",
    provenance: str = "ai_suggested",
    citations: Optional[List[Dict[str, object]]] = None,
) -> Optional[dict]:
    with sqlite_db.connect() as conn:
        owner = conn.execute(
            "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        ).fetchone()
        if not owner:
            return None
        msg_id = f"msg-{secrets.token_hex(6)}"
        ts = now_iso()
        conn.execute(
            "INSERT INTO messages (id, conversation_id, role, content, language, provenance, citations_json, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                msg_id,
                conversation_id,
                role,
                sanitize_text(content, 4000),
                language,
                provenance,
                json.dumps(citations or []),
                ts,
            ),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (ts, conversation_id))
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (msg_id,)).fetchone()
        d = dict(row)
        d["citations"] = citations or []
        return d


def delete_conversation(user_id: str, conversation_id: str) -> bool:
    with sqlite_db.connect() as conn:
        cur = conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?",
            (conversation_id, user_id),
        )
        return cur.rowcount > 0
