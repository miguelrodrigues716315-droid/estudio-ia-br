"""Armazenamento local leve em JSON para perfis de voz/personalidade, histórico e ajustes."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import DATA_DIR, VOICES_DIR

_LOCK = threading.Lock()
_SETTINGS_FILE = DATA_DIR / "runtime_settings.json"
_PERSONAS_FILE = DATA_DIR / "personas.json"
_HISTORY_FILE = DATA_DIR / "history.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_runtime_settings() -> Dict[str, str]:
    with _LOCK:
        data = _read_json(_SETTINGS_FILE, {})
        return data if isinstance(data, dict) else {}


def save_runtime_settings(updates: Dict[str, str]) -> Dict[str, str]:
    with _LOCK:
        current = _read_json(_SETTINGS_FILE, {})
        if not isinstance(current, dict):
            current = {}
        for k, v in updates.items():
            if v is not None:
                current[k] = str(v).strip()
        _write_json(_SETTINGS_FILE, current)
        return current


DEFAULT_PERSONAS: List[Dict[str, Any]] = [
    {
        "id": "br-criador",
        "name": "Criador Natural BR",
        "description": "Tom próximo, direto e acolhedor para Reels, Shorts e TikTok.",
        "voice": "pt-BR-AntonioNeural",
        "rate": "+4%",
        "pitch": "+0Hz",
        "emotion": "neutro",
        "style": "descontraido",
        "greeting": "",
        "catchphrase": "",
        "reference_audio": None,
        "instructions": "Fale como um criador brasileiro conversando de perto com a audiência, usando frases curtas e linguagem simples.",
        "is_default": True,
    },
    {
        "id": "br-narradora",
        "name": "Narradora Envolvente BR",
        "description": "Voz feminina clara e calorosa para histórias, curiosidades e tutoriais.",
        "voice": "pt-BR-FranciscaNeural",
        "rate": "+0%",
        "pitch": "+0Hz",
        "emotion": "alegria",
        "style": "storyteller",
        "greeting": "",
        "catchphrase": "",
        "reference_audio": None,
        "instructions": "Narre de forma envolvente, com pausas naturais e foco em retenção nos primeiros 3 segundos.",
        "is_default": True,
    },
    {
        "id": "br-energetico",
        "name": "Viral / Shorts Energético",
        "description": "Ritmo rápido e empolgante para cortes, games e vídeos de impacto.",
        "voice": "pt-BR-AntonioNeural",
        "rate": "+14%",
        "pitch": "+2Hz",
        "emotion": "empolgado",
        "style": "energetico",
        "greeting": "E aí, bora nessa!",
        "catchphrase": "Já salva esse vídeo e segue pra mais!",
        "reference_audio": None,
        "instructions": "Ritmo dinâmico, gancho forte no início e chamada para ação leve no final.",
        "is_default": True,
    },
]


def list_personas() -> List[Dict[str, Any]]:
    with _LOCK:
        stored = _read_json(_PERSONAS_FILE, None)
        if not stored:
            _write_json(_PERSONAS_FILE, DEFAULT_PERSONAS)
            return list(DEFAULT_PERSONAS)
        return stored


def get_persona(persona_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not persona_id:
        return None
    for item in list_personas():
        if item.get("id") == persona_id:
            return item
    return None


def upsert_persona(payload: Dict[str, Any]) -> Dict[str, Any]:
    with _LOCK:
        items = _read_json(_PERSONAS_FILE, None)
        if not items:
            items = list(DEFAULT_PERSONAS)

        pid = payload.get("id") or f"persona-{uuid.uuid4().hex[:8]}"
        entry = {
            "id": pid,
            "name": (payload.get("name") or "Minha Voz BR").strip(),
            "description": (payload.get("description") or "").strip(),
            "voice": (payload.get("voice") or "pt-BR-AntonioNeural").strip(),
            "rate": (payload.get("rate") or "+0%").strip(),
            "pitch": (payload.get("pitch") or "+0Hz").strip(),
            "emotion": (payload.get("emotion") or "neutro").strip(),
            "style": (payload.get("style") or "natural").strip(),
            "greeting": (payload.get("greeting") or "").strip(),
            "catchphrase": (payload.get("catchphrase") or "").strip(),
            "reference_audio": payload.get("reference_audio"),
            "instructions": (payload.get("instructions") or "").strip(),
            "is_default": False,
            "updated_at": _now_iso(),
        }

        replaced = False
        for i, existing in enumerate(items):
            if existing.get("id") == pid:
                if entry["reference_audio"] is None:
                    entry["reference_audio"] = existing.get("reference_audio")
                items[i] = entry
                replaced = True
                break
        if not replaced:
            items.insert(0, entry)

        _write_json(_PERSONAS_FILE, items)
        return entry


def attach_reference_audio(persona_id: str, filename: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        items = _read_json(_PERSONAS_FILE, list(DEFAULT_PERSONAS))
        for item in items:
            if item.get("id") == persona_id:
                item["reference_audio"] = filename
                item["updated_at"] = _now_iso()
                _write_json(_PERSONAS_FILE, items)
                return item
        return None


def delete_persona(persona_id: str) -> bool:
    with _LOCK:
        items = _read_json(_PERSONAS_FILE, list(DEFAULT_PERSONAS))
        new_items = []
        removed = False
        for item in items:
            if item.get("id") == persona_id and not item.get("is_default"):
                removed = True
                ref = item.get("reference_audio")
                if ref:
                    ref_path = VOICES_DIR / ref
                    if ref_path.exists():
                        ref_path.unlink(missing_ok=True)
                continue
            new_items.append(item)
        if removed:
            _write_json(_PERSONAS_FILE, new_items)
        return removed


def add_history(kind: str, title: str, url: str, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    with _LOCK:
        items = _read_json(_HISTORY_FILE, [])
        if not isinstance(items, list):
            items = []
        record = {
            "id": uuid.uuid4().hex[:10],
            "kind": kind,
            "title": title[:120],
            "url": url,
            "meta": meta or {},
            "created_at": _now_iso(),
        }
        items.insert(0, record)
        items = items[:60]
        _write_json(_HISTORY_FILE, items)
        return record


def list_history(limit: int = 30) -> List[Dict[str, Any]]:
    with _LOCK:
        items = _read_json(_HISTORY_FILE, [])
        return items[:limit] if isinstance(items, list) else []
