"""Pipeline de dublagem brasileira (PT-BR) inspirado no barateza/dubweave (MIT).

Etapas:
1. Extrai o áudio do vídeo enviado pelo celular Android.
2. Transcreve via Groq Whisper API / OpenAI Whisper API (ou usa o roteiro digitado pelo usuário!).
3. Traduz para PT-BR (ou adapta texto existente) aplicando regras brasileiras.
4. Sintetiza com voz brasileira neural (Edge TTS grátis) ou voz clonada (Colab / Projeto Morpheu / OmniVoice).
5. Sincroniza, reduz áudio original de fundo, gera legenda .srt e exporta MP4 pronto para baixar no celular.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from backend.config import OUTPUTS_DIR, UPLOADS_DIR, settings
from backend.ptbr_normalizer import normalize_ptbr, split_sentences_pt
from backend.services.llm_persona import translate_to_ptbr
from backend.services.media_ffmpeg import (
    build_estimated_srt,
    extract_audio_wav,
    get_duration,
    replace_video_audio,
)
from backend.services.voice_tts import generate_speech_ptbr


async def _transcribe_whisper_api(wav_path: Path, url: str, api_key: str, model: str, lang: str = "") -> str:
    data: Dict[str, str] = {"model": model}
    if lang and lang != "auto":
        data["language"] = lang
    with wav_path.open("rb") as fh:
        files = {"file": (wav_path.name, fh, "audio/wav")}
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {api_key}"},
                data=data,
                files=files,
            )
            resp.raise_for_status()
            return resp.json().get("text", "").strip()


async def transcribe_audio(wav_path: Path, source_lang: str = "auto") -> Dict[str, str]:
    """Transcreve áudio usando Groq Whisper (rápido e barato/grátis) ou OpenAI Whisper."""
    if settings.groq_api_key:
        try:
            text = await _transcribe_whisper_api(
                wav_path,
                "https://api.groq.com/openai/v1/audio/transcriptions",
                settings.groq_api_key,
                "whisper-large-v3-turbo",
                source_lang,
            )
            return {"text": text, "provider": "groq-whisper"}
        except Exception:
            pass

    if settings.openai_api_key:
        try:
            text = await _transcribe_whisper_api(
                wav_path,
                f"{settings.openai_base_url}/audio/transcriptions",
                settings.openai_api_key,
                "whisper-1",
                source_lang,
            )
            return {"text": text, "provider": "openai-whisper"}
        except Exception:
            pass

    return {"text": "", "provider": "manual-needed"}


async def dub_video_ptbr(
    video_path: Path,
    *,
    manual_text: str = "",
    source_lang: str = "en",
    voice: Optional[str] = None,
    persona: Optional[Dict[str, Any]] = None,
    original_volume: float = 0.08,
    burn_subtitles: bool = False,
) -> Dict[str, Any]:
    """Executa o pipeline completo de dublagem PT-BR sobre um arquivo de vídeo."""
    job_id = uuid.uuid4().hex[:10]
    warnings: List[str] = []

    text_source = manual_text.strip()
    transcribe_provider = "manual"

    if not text_source:
        wav_path = UPLOADS_DIR / f"extract_{job_id}.wav"
        try:
            extract_audio_wav(video_path, wav_path)
            tr = await transcribe_audio(wav_path, source_lang=source_lang)
            text_source = tr["text"]
            transcribe_provider = tr["provider"]
        finally:
            wav_path.unlink(missing_ok=True)

    if not text_source:
        raise ValueError(
            "Para transcrição automática do áudio do vídeo, configure GROQ_API_KEY ou OPENAI_API_KEY em Ajustes — "
            "ou cole/digite o roteiro que deseja dublar no campo de texto."
        )

    # Traduz se o usuário indicou idioma estrangeiro
    if source_lang and source_lang.lower() not in {"pt", "pt-br", "br"}:
        tr_result = await translate_to_ptbr(text_source, source_lang=source_lang, persona=persona)
        ptbr_text = tr_result["text"]
        translate_provider = tr_result["provider"]
    else:
        ptbr_text = normalize_ptbr(text_source)
        translate_provider = "nativo-ptbr"

    # Gera fala em Português do Brasil (com voz clonada se Colab/Morpheu estiver conectado)
    tts_result = await generate_speech_ptbr(
        ptbr_text,
        voice=voice,
        persona=persona,
        apply_persona_intro=False,
    )
    warnings.extend(tts_result.get("warnings", []))

    dub_audio_path: Path = tts_result["path"]
    dub_dur = get_duration(dub_audio_path)

    # Gera legenda SRT sincronizada estimada
    srt_path = OUTPUTS_DIR / f"dub_{job_id}.srt"
    sentences = split_sentences_pt(ptbr_text, max_chars=70)
    build_estimated_srt(sentences, dub_dur, srt_path)

    # Mixa dublagem no vídeo original
    out_mp4 = OUTPUTS_DIR / f"dub_{job_id}.mp4"
    replace_video_audio(
        video_path,
        dub_audio_path,
        out_mp4,
        original_volume=original_volume,
        srt_path=srt_path,
        burn_subtitles=burn_subtitles,
    )

    return {
        "video_url": f"/media/{out_mp4.name}",
        "audio_url": tts_result["url"],
        "srt_url": f"/media/{srt_path.name}",
        "original_text": text_source,
        "dubbed_text": ptbr_text,
        "transcribe_provider": transcribe_provider,
        "translate_provider": translate_provider,
        "tts_provider": tts_result["provider"],
        "voice": tts_result["voice"],
        "warnings": warnings,
    }
