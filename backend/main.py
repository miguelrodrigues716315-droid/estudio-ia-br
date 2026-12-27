"""API principal do Estúdio IA BR (FastAPI + PWA mobile-first para Android)."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.config import FRONTEND_DIR, OUTPUTS_DIR, UPLOADS_DIR, VOICES_DIR, settings
from backend.ptbr_normalizer import normalize_ptbr
from backend.services.audio_gen import SFX_PRESETS, generate_audio
from backend.services.dubbing import dub_video_ptbr
from backend.services.image_gen import generate_image
from backend.services.llm_persona import generate_script_ptbr
from backend.services.media_ffmpeg import convert_audio_to_wav, ffmpeg_available
from backend.services.video_gen import create_complete_video
from backend.services.voice_tts import PTBR_VOICES, generate_speech_ptbr
from backend.storage import (
    add_history,
    attach_reference_audio,
    delete_persona,
    get_persona,
    list_history,
    list_personas,
    load_runtime_settings,
    save_runtime_settings,
    upsert_persona,
)

# Carrega ajustes persistidos (URL do Colab, Mirli, Morpheu, chaves opcionais)
settings.apply_overrides(load_runtime_settings())

app = FastAPI(
    title="Estúdio IA BR",
    description=(
        "Estúdio tudo-em-um mobile-first (Android/PWA) em Português do Brasil: "
        "vídeos, imagens, sons/SFX, música, dublagem PT-BR e perfis de voz/personalidade."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _safe_ext(filename: Optional[str], fallback: str) -> str:
    if not filename or "." not in filename:
        return fallback
    ext = "." + filename.rsplit(".", 1)[-1].lower()
    if len(ext) > 6 or not ext[1:].isalnum():
        return fallback
    return ext


async def _save_upload(upload: UploadFile, target_dir: Path, prefix: str, fallback_ext: str) -> Path:
    ext = _safe_ext(upload.filename, fallback_ext)
    dest = target_dir / f"{prefix}_{uuid.uuid4().hex[:10]}{ext}"
    max_bytes = settings.max_upload_mb * 1024 * 1024
    total = 0
    with dest.open("wb") as out:
        while True:
            chunk = await upload.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                dest.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail=f"Arquivo maior que o limite permitido ({settings.max_upload_mb} MB).",
                )
            out.write(chunk)
    return dest


# --- Modelos de requisição ---

class SettingsPayload(BaseModel):
    custom_tts_url: Optional[str] = None
    custom_tts_api_key: Optional[str] = None
    mirli_url: Optional[str] = None
    comfyui_url: Optional[str] = None
    hf_token: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    gemini_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    elevenlabs_api_key: Optional[str] = None
    llm_model: Optional[str] = None
    tts_default_voice: Optional[str] = None


class ScriptRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=400)
    duration_seconds: int = Field(default=30, ge=10, le=180)
    persona_id: Optional[str] = None


class NormalizeRequest(BaseModel):
    text: str


class ImageRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=800)
    aspect: str = "9:16"
    style: str = ""
    provider: str = "auto"


class AudioRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=400)
    mode: str = "sfx"
    preset: str = ""
    duration: float = Field(default=4.0, ge=0.5, le=30.0)


class TtsRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2500)
    voice: Optional[str] = None
    persona_id: Optional[str] = None
    rate: Optional[str] = None
    pitch: Optional[str] = None
    provider: str = "auto"
    apply_persona_intro: bool = False


class PersonaPayload(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=2, max_length=80)
    description: str = ""
    voice: str = "pt-BR-AntonioNeural"
    rate: str = "+0%"
    pitch: str = "+0Hz"
    emotion: str = "neutro"
    style: str = "descontraido"
    greeting: str = ""
    catchphrase: str = ""
    instructions: str = ""


# --- Rotas de status e configuração ---

@app.get("/api/health")
async def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "app": "Estúdio IA BR",
        "ffmpeg": ffmpeg_available(),
        "integrations": settings.public_status(),
        "voices": PTBR_VOICES,
        "sfx_presets": SFX_PRESETS,
    }


@app.get("/api/settings")
async def get_settings() -> Dict[str, Any]:
    return settings.public_status()


@app.post("/api/settings")
async def update_settings(payload: SettingsPayload) -> Dict[str, Any]:
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    saved = save_runtime_settings(updates)
    settings.apply_overrides(saved)
    return {"saved": True, "settings": settings.public_status()}


@app.get("/api/history")
async def api_history() -> List[Dict[str, Any]]:
    return list_history()


# --- Roteiro e normalização PT-BR ---

@app.post("/api/normalize")
async def api_normalize(payload: NormalizeRequest) -> Dict[str, str]:
    return {"original": payload.text, "normalized": normalize_ptbr(payload.text)}


@app.post("/api/script")
async def api_script(payload: ScriptRequest) -> Dict[str, Any]:
    persona = get_persona(payload.persona_id)
    return await generate_script_ptbr(
        payload.topic,
        duration_seconds=payload.duration_seconds,
        persona=persona,
    )


# --- Imagens ---

@app.post("/api/image")
async def api_image(payload: ImageRequest) -> Dict[str, Any]:
    try:
        res = await generate_image(
            payload.prompt,
            aspect=payload.aspect,
            style=payload.style,
            provider=payload.provider,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao gerar imagem: {exc}") from exc

    add_history("imagem", payload.prompt, res["url"], {"provider": res["provider"], "aspect": payload.aspect})
    return {
        "url": res["url"],
        "provider": res["provider"],
        "prompt": res["prompt"],
        "aspect": res["aspect"],
        "warnings": res["warnings"],
    }


# --- Sons, SFX e Música ---

@app.post("/api/audio")
async def api_audio(payload: AudioRequest) -> Dict[str, Any]:
    try:
        res = await generate_audio(
            payload.prompt,
            mode=payload.mode,
            preset=payload.preset,
            duration=payload.duration,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Falha ao gerar áudio: {exc}") from exc

    add_history("som", payload.prompt, res["url"], {"provider": res["provider"], "mode": res["mode"]})
    return {
        "url": res["url"],
        "provider": res["provider"],
        "mode": res["mode"],
        "duration": res["duration"],
        "warnings": res["warnings"],
    }


# --- Voz Brasileira & Clonagem ---

@app.post("/api/tts")
async def api_tts(payload: TtsRequest) -> Dict[str, Any]:
    persona = get_persona(payload.persona_id)
    try:
        res = await generate_speech_ptbr(
            payload.text,
            voice=payload.voice,
            persona=persona,
            rate=payload.rate,
            pitch=payload.pitch,
            provider=payload.provider,
            apply_persona_intro=payload.apply_persona_intro,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Falha ao sintetizar voz: {exc}") from exc

    add_history("voz", payload.text[:80], res["url"], {"provider": res["provider"], "voice": res["voice"]})
    return {
        "url": res["url"],
        "provider": res["provider"],
        "voice": res["voice"],
        "normalized_text": res["normalized_text"],
        "warnings": res["warnings"],
    }


# --- Perfis de Voz e Personalidade ---

@app.get("/api/personas")
async def api_list_personas() -> List[Dict[str, Any]]:
    return list_personas()


@app.post("/api/personas")
async def api_upsert_persona(payload: PersonaPayload) -> Dict[str, Any]:
    return upsert_persona(payload.model_dump())


@app.delete("/api/personas/{persona_id}")
async def api_delete_persona(persona_id: str) -> Dict[str, bool]:
    if not delete_persona(persona_id):
        raise HTTPException(status_code=404, detail="Perfil não encontrado ou é um perfil padrão.")
    return {"deleted": True}


@app.post("/api/personas/{persona_id}/reference")
async def api_upload_voice_reference(persona_id: str, file: UploadFile = File(...)) -> Dict[str, Any]:
    persona = get_persona(persona_id)
    if not persona:
        raise HTTPException(status_code=404, detail="Perfil não encontrado.")

    raw_path = await _save_upload(file, UPLOADS_DIR, "voiceref", ".webm")
    clean_wav = VOICES_DIR / f"ref_{persona_id}.wav"
    try:
        if ffmpeg_available():
            convert_audio_to_wav(raw_path, clean_wav)
        else:
            shutil.copy2(raw_path, clean_wav)
    finally:
        raw_path.unlink(missing_ok=True)

    updated = attach_reference_audio(persona_id, clean_wav.name)
    return {"saved": True, "persona": updated, "reference_url": f"/voice-refs/{clean_wav.name}"}


# --- Criação de Vídeo Completo (cenas + narração PT-BR + som + legenda) ---

@app.post("/api/video")
async def api_create_video(
    topic: str = Form(""),
    script: str = Form(""),
    scene_prompts: str = Form(""),
    aspect: str = Form("9:16"),
    voice: str = Form(""),
    persona_id: str = Form(""),
    add_bg_music: bool = Form(True),
    bg_preset: str = Form("lofi"),
    burn_subtitles: bool = Form(True),
    duration_seconds: int = Form(25),
    images: List[UploadFile] = File(default=[]),
) -> Dict[str, Any]:
    saved_imgs: List[Path] = []
    for img in images[:6]:
        if img.filename:
            saved_imgs.append(await _save_upload(img, UPLOADS_DIR, "scene", ".png"))

    prompts = [line.strip() for line in scene_prompts.splitlines() if line.strip()]
    persona = get_persona(persona_id or None)

    try:
        res = await create_complete_video(
            topic=topic,
            script=script,
            scene_prompts=prompts,
            uploaded_image_paths=saved_imgs,
            aspect=aspect,
            voice=voice or None,
            persona=persona,
            add_bg_music=add_bg_music,
            bg_preset=bg_preset,
            burn_subtitles=burn_subtitles,
            duration_seconds=duration_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Falha ao criar vídeo: {exc}") from exc
    finally:
        for p in saved_imgs:
            p.unlink(missing_ok=True)

    title = topic or script[:60] or "Vídeo IA BR"
    add_history("video", title, res["video_url"], {"aspect": aspect, "tts": res["tts_provider"]})
    return res


# --- Dublagem Brasileira (PT-BR) ---

@app.post("/api/dub")
async def api_dub_video(
    video: UploadFile = File(...),
    manual_text: str = Form(""),
    source_lang: str = Form("en"),
    voice: str = Form(""),
    persona_id: str = Form(""),
    original_volume: float = Form(0.08),
    burn_subtitles: bool = Form(False),
) -> Dict[str, Any]:
    saved_video = await _save_upload(video, UPLOADS_DIR, "dubin", ".mp4")
    persona = get_persona(persona_id or None)
    try:
        res = await dub_video_ptbr(
            saved_video,
            manual_text=manual_text,
            source_lang=source_lang,
            voice=voice or None,
            persona=persona,
            original_volume=original_volume,
            burn_subtitles=burn_subtitles,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Falha ao dublar vídeo: {exc}") from exc
    finally:
        saved_video.unlink(missing_ok=True)

    add_history("dublagem", video.filename or "Vídeo dublado", res["video_url"], {"voice": res["voice"]})
    return res


# --- Arquivos estáticos de mídia e frontend PWA ---

app.mount("/media", StaticFiles(directory=str(OUTPUTS_DIR)), name="media")
app.mount("/voice-refs", StaticFiles(directory=str(VOICES_DIR)), name="voice-refs")
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/manifest.json")
async def manifest() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
async def service_worker() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "sw.js", media_type="application/javascript")
