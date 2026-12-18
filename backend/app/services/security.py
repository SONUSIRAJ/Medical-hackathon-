"""
Security, Authentication, Session Management, RBAC, Rate Limiting,
Permission Expiry & Audit Logging for SUB ROSA.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict, Optional

from fastapi import Header, HTTPException, Request

from app.config import settings
from app.db.sqlite_db import now_iso, sqlite_db

_RUNTIME_SECRET = secrets.token_hex(24)
_RATE_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)


def _get_secret() -> str:
    return settings.session_secret or os.environ.get("SESSION_SECRET") or _RUNTIME_SECRET


def hash_password(password: str, salt: Optional[str] = None) -> str:
    actual_salt = salt or secrets.token_hex(8)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), actual_salt.encode("utf-8"), 120000)
    return f"pbkdf2${actual_salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if stored_hash.startswith("pbkdf2$"):
        _, salt, digest = stored_hash.split("$", 2)
        candidate = hash_password(password, salt)
        return hmac.compare_digest(candidate, stored_hash)
    legacy = hashlib.sha256(f"subrosa_demo_salt:{password}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored_hash)


def sanitize_text(val: Optional[str], max_len: int = 1000) -> str:
    if not val:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(val)).strip()
    return cleaned[:max_len]


def create_session_record(user_id: str, role: str, email: str, device_label: str = "Web Client") -> Dict[str, str]:
    sess_id = f"sess-{secrets.token_hex(8)}"
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO authentication_sessions (id, user_id, device_label, ip_hint, revoked, expires_at, created_at) VALUES (?,?,?,?,0,?,?)",
            (sess_id, user_id, sanitize_text(device_label, 80), "local", expires_at, now_iso()),
        )
    payload = json.dumps({"sub": user_id, "role": role, "email": email, "sid": sess_id}, separators=(",", ":"))
    sig = hmac.new(_get_secret().encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return {"token": f"{payload.encode('utf-8').hex()}.{sig}", "session_id": sess_id, "expires_at": expires_at}


def verify_session_token(token: str) -> Optional[Dict[str, str]]:
    try:
        hex_payload, sig = token.split(".", 1)
        payload_bytes = bytes.fromhex(hex_payload)
        expected = hmac.new(_get_secret().encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        claims = json.loads(payload_bytes.decode("utf-8"))
        sid = claims.get("sid")
        if sid:
            with sqlite_db.connect() as conn:
                row = conn.execute(
                    "SELECT revoked, expires_at FROM authentication_sessions WHERE id = ?",
                    (sid,),
                ).fetchone()
                if not row or row["revoked"] == 1:
                    return None
                if row["expires_at"] < now_iso():
                    return None
        return claims
    except Exception:
        return None


def enforce_rate_limit(request: Request, limit: int = 120, window_seconds: int = 60) -> None:
    ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    bucket = _RATE_BUCKETS[ip]
    while bucket and (now - bucket[0]) > window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait before retrying.")
    bucket.append(now)


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    x_demo_role: Optional[str] = Header(default=None),
) -> Dict[str, str]:
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        claims = verify_session_token(token)
        if not claims:
            raise HTTPException(status_code=401, detail="Invalid, revoked, or expired session token.")
        return claims

    if settings.app_env != "production" and x_demo_role in ("patient", "clinician", "caregiver", "admin"):
        mapping = {
            "patient": ("DEMO-PT-042", "demo.patient@subrosa.example"),
            "clinician": ("DEMO-DR-09", "dr.rao@subrosa.example"),
            "caregiver": ("DEMO-CG-01", "caregiver.meera@subrosa.example"),
            "admin": ("DEMO-ADM-01", "admin@subrosa.example"),
        }
        sub, email = mapping[x_demo_role]
        return {"sub": sub, "role": x_demo_role, "email": email, "sid": f"sess-{sub.lower()}"}

    raise HTTPException(status_code=401, detail="Authentication required.")


def log_audit(
    actor_id: str,
    actor_role: str,
    action: str,
    resource_type: str,
    resource_id: str = "",
    patient_id: Optional[str] = None,
    outcome: str = "allowed",
) -> None:
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO security_audit_logs VALUES (?,?,?,?,?,?,?,?,?)",
            (
                f"aud-{secrets.token_hex(6)}",
                actor_id,
                actor_role,
                patient_id,
                action,
                resource_type,
                resource_id,
                outcome,
                now_iso(),
            ),
        )


def log_activity(patient_id: str, actor_name: str, actor_role: str, section: str, summary: str, provenance: str = "patient_provided") -> None:
    with sqlite_db.connect() as conn:
        conn.execute(
            "INSERT INTO activity_events VALUES (?,?,?,?,?,?,?,?)",
            (f"act-{secrets.token_hex(6)}", patient_id, actor_name, actor_role, section, summary, provenance, now_iso()),
        )


def check_patient_access(user: Dict[str, str], patient_id: str, mode: str = "read") -> None:
    """
    Independent server-side authorization:
    - patient: full read/write on own patient_id only
    - clinician: active, non-expired assignment in patient_clinician_assignments
    - caregiver: active, non-expired authorization in caregiver_authorizations (respects scope)
    - admin: cannot read raw clinical data without explicit clinical/patient role (security-only admin)
    """
    role = user.get("role", "")
    uid = user.get("sub", "")
    now = now_iso()

    with sqlite_db.connect() as conn:
        if role == "patient":
            row = conn.execute(
                "SELECT patient_id FROM patient_profiles WHERE patient_id = ? AND user_id = ?",
                (patient_id, uid),
            ).fetchone()
            if row:
                return

        elif role == "clinician":
            row = conn.execute(
                """
                SELECT a.id, a.expires_at, a.status
                FROM patient_clinician_assignments a
                JOIN clinician_profiles c ON c.clinician_id = a.clinician_id
                WHERE a.patient_id = ? AND c.user_id = ? AND a.status = 'active'
                """,
                (patient_id, uid),
            ).fetchone()
            if row and (not row["expires_at"] or row["expires_at"] > now):
                return

        elif role == "caregiver":
            row = conn.execute(
                """
                SELECT ca.permission_scope, ca.expires_at, ca.status
                FROM caregiver_authorizations ca
                JOIN caregiver_profiles cg ON cg.caregiver_id = ca.caregiver_id
                WHERE ca.patient_id = ? AND cg.user_id = ? AND ca.status = 'active'
                """,
                (patient_id, uid),
            ).fetchone()
            if row and (not row["expires_at"] or row["expires_at"] > now):
                if mode == "read":
                    return
                if mode == "upload" and row["permission_scope"] in ("upload_documents", "full_assist"):
                    return
                if mode == "write" and row["permission_scope"] == "full_assist":
                    return

    log_audit(uid, role, f"unauthorized_{mode}", "patient_profiles", patient_id, patient_id, "denied")
    raise HTTPException(status_code=403, detail=f"Access denied for role '{role}' on patient '{patient_id}'.")


def require_clinician(user: Dict[str, str]) -> Dict[str, str]:
    if user.get("role") != "clinician":
        log_audit(user.get("sub", ""), user.get("role", ""), "clinician_only_op", "clinical_review", "", None, "denied")
        raise HTTPException(status_code=403, detail="Authorized clinician role required.")
    return user


def require_admin(user: Dict[str, str]) -> Dict[str, str]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator role required.")
    return user
