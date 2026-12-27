"""Serviço unificado de TTS Brasileiro (PT-BR) e Clonagem de Voz.

Suporta:
1. Servidor remoto OpenAI-compatible (/v1/audio/speech) — ideal para Projeto Morpheu,
   OmniVoice, VoiceStudio ou Mirli rodando no Google Colab com GPU grátis.
2. ElevenLabs (opcional via ELEVENLABS_API_KEY).
3. Edge TTS neural gratuito sem chave (vozes PT-BR nativas!).
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from backend.config import OUTPUTS_DIR, settings
from backend.ptbr_normalizer import apply_persona_tone, normalize_ptbr


PTBR_VOICES: List[Dict[str, str]] = [
    {"id": "pt-BR-AntonioNeural", "label": "Antônio (BR · Masculina natural)", "gender": "M"},
    {"id": "pt-BR-FranciscaNeural", "label": "Francisca (BR · Feminina calorosa)", "gender": "F"},
    {"id": "pt-BR-ThalitaMultilingualNeural", "label": "Thalita (BR · Multilíngue expressiva)", "gender": "F"},
]


async def _synthesize_custom_openai_tts(
    text: str,
    voice: str,
    output_path: Path,
    *,
    model: str = "omnivoice",
) -> Path:
    url = f"{settings.custom_tts_url}/v1/audio/speech"
    headers = {"Content-Type": "application/json"}
    if settings.custom_tts_api_key:
        headers["Authorization"] = f"Bearer {settings.custom_tts_api_key}"

    payload = {
        "model": model,
        "input": text,
        "voice": voice,
        "response_format": "wav",
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        output_path.write_bytes(resp.content)
    return output_path


async def _synthesize_elevenlabs(text: str, voice_id: str, output_path: Path) -> Path:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": settings.elevenlabs_api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.45, "similarity_boost": 0.8},
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        output_path.write_bytes(resp.content)
    return output_path


async def _synthesize_edge_tts(
    text: str,
    voice: str,
    output_path: Path,
    *,
    rate: str = "+0%",
    pitch: str = "+0Hz",
) -> Path:
    import edge_tts

    # Normaliza sinais para o formato exigido pelo edge-tts
    safe_rate = rate if rate.endswith("%") else "+0%"
    if not safe_rate.startswith(("+", "-")):
        safe_rate = f"+{safe_rate}"
    safe_pitch = pitch if pitch.endswith("Hz") else "+0Hz"
    if not safe_pitch.startswith(("+", "-")):
        safe_pitch = f"+{safe_pitch}"

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=safe_rate, pitch=safe_pitch)
    await communicate.save(str(output_path))
    return output_path


async def generate_speech_ptbr(
    text: str,
    *,
    voice: Optional[str] = None,
    persona: Optional[Dict[str, Any]] = None,
    rate: Optional[str] = None,
    pitch: Optional[str] = None,
    provider: str = "auto",
    apply_persona_intro: bool = False,
) -> Dict[str, Any]:
    """Gera fala natural PT-BR usando o melhor motor disponível."""
    prepared = normalize_ptbr(text)
    if apply_persona_intro and persona:
        prepared = apply_persona_tone(prepared, persona)

    selected_voice = voice or (persona.get("voice") if persona else None) or settings.tts_default_voice
    selected_rate = rate or (persona.get("rate") if persona else None) or "+0%"
    selected_pitch = pitch or (persona.get("pitch") if persona else None) or "+0Hz"

    file_id = uuid.uuid4().hex[:10]
    used_provider = "edge-tts"
    warnings: List[str] = []

    # 1. Clonagem remota (Projeto Morpheu / OmniVoice / VoiceStudio / Colab)
    if provider in {"auto", "custom", "clone"} and settings.custom_tts_url:
        clone_voice = (persona.get("name") if persona and persona.get("reference_audio") else None) or selected_voice
        out_wav = OUTPUTS_DIR / f"voz_{file_id}.wav"
        try:
            await _synthesize_custom_openai_tts(prepared, clone_voice, out_wav)
            return {
                "path": out_wav,
                "url": f"/media/{out_wav.name}",
                "provider": "custom-clone (Colab/Morpheu/OmniVoice)",
                "voice": clone_voice,
                "normalized_text": prepared,
                "warnings": warnings,
            }
        except Exception as exc:
            warnings.append(f"Servidor de voz remoto indisponível ({exc}). Usando Edge TTS PT-BR gratuito.")

    # 2. ElevenLabs se explicitamente pedido e configurado
    if provider == "elevenlabs" and settings.elevenlabs_api_key:
        out_mp3 = OUTPUTS_DIR / f"voz_{file_id}.mp3"
        try:
            await _synthesize_elevenlabs(prepared, selected_voice, out_mp3)
            return {
                "path": out_mp3,
                "url": f"/media/{out_mp3.name}",
                "provider": "elevenlabs",
                "voice": selected_voice,
                "normalized_text": prepared,
                "warnings": warnings,
            }
        except Exception as exc:
            warnings.append(f"ElevenLabs falhou ({exc}). Usando Edge TTS PT-BR gratuito.")

    # 3. Edge TTS neural gratuito (zero-key!)
    if not selected_voice.startswith("pt-BR-"):
        selected_voice = settings.tts_default_voice
    out_mp3 = OUTPUTS_DIR / f"voz_{file_id}.mp3"
    await _synthesize_edge_tts(prepared, selected_voice, out_mp3, rate=selected_rate, pitch=selected_pitch)

    return {
        "path": out_mp3,
        "url": f"/media/{out_mp3.name}",
        "provider": used_provider,
        "voice": selected_voice,
        "normalized_text": prepared,
        "warnings": warnings,
    }
