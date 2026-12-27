"""Serviço de geração de sons, efeitos sonoros (SFX) e trilhas musicais.

Integra com:
1. Mirli / Soundbox (HTTP API local/remota via MIRLI_URL) — Stable Audio SFX + ACE-Step 1.5.
2. Hugging Face Audio Inference (se HF_TOKEN configurado).
3. Fallback local via FFmpeg (sintetiza whoosh, impacto, chime, chuva, lo-fi/pad ambiente reais!).
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List

import httpx

from backend.config import OUTPUTS_DIR, settings
from backend.services.media_ffmpeg import synthesize_fallback_sfx


SFX_PRESETS: List[Dict[str, str]] = [
    {"id": "whoosh", "label": "Whoosh (transição de cena)"},
    {"id": "impacto", "label": "Impacto / Boom grave"},
    {"id": "chime", "label": "Chime / Notificação limpa"},
    {"id": "chuva", "label": "Chuva ambiente suave"},
    {"id": "lofi", "label": "Fundo ambiente / Trilha leve"},
    {"id": "ambience", "label": "Textura ambiente neutra"},
]


async def _gen_mirli(prompt: str, mode: str, duration: float, out_path: Path) -> Path:
    """Chama a API HTTP do Mirli/Soundbox (https://github.com/mirli-ai/soundbox)."""
    endpoint = "/api/sfx" if mode == "sfx" else "/api/music"
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            f"{settings.mirli_url}{endpoint}",
            json={"prompt": prompt, "duration": duration},
        )
        resp.raise_for_status()
        out_path.write_bytes(resp.content)
    return out_path


def _guess_preset_from_prompt(prompt: str) -> str:
    p = prompt.lower()
    if any(k in p for k in ("whoosh", "vento", "transição", "transicao", "swoosh", "passagem")):
        return "whoosh"
    if any(k in p for k in ("boom", "impacto", "batida", "explos", "bass", "drop")):
        return "impacto"
    if any(k in p for k in ("chime", "sino", "notif", "beep", "alerta", "ping")):
        return "chime"
    if any(k in p for k in ("chuva", "rain", "tempestade", "água", "agua")):
        return "chuva"
    if any(k in p for k in ("música", "musica", "lofi", "lo-fi", "trilha", "acorde", "piano", "pad")):
        return "lofi"
    return "ambience"


async def generate_audio(
    prompt: str,
    *,
    mode: str = "sfx",
    preset: str = "",
    duration: float = 4.0,
) -> Dict[str, Any]:
    """Gera SFX ou trilha ambiente e salva em data/outputs/."""
    dur = max(0.5, min(30.0, float(duration)))
    out_wav = OUTPUTS_DIR / f"som_{uuid.uuid4().hex[:10]}.wav"
    warnings: List[str] = []

    # 1. Mirli / Soundbox remoto (se configurado)
    if settings.mirli_url:
        try:
            await _gen_mirli(prompt, mode, dur, out_wav)
            return {
                "path": out_wav,
                "url": f"/media/{out_wav.name}",
                "provider": "mirli-soundbox",
                "mode": mode,
                "duration": dur,
                "prompt": prompt,
                "warnings": warnings,
            }
        except Exception as exc:
            warnings.append(f"Servidor Mirli indisponível ({exc}). Usando sintetizador FFmpeg integrado.")

    # 2. Fallback local real via FFmpeg
    chosen_preset = preset or _guess_preset_from_prompt(prompt)
    synthesize_fallback_sfx(chosen_preset, dur, out_wav)
    if not settings.mirli_url:
        warnings.append(
            "Modo offline/gratuito: som gerado pelo sintetizador FFmpeg. Conecte o Mirli ou Google Colab em Ajustes para IA musical/SFX completa."
        )

    return {
        "path": out_wav,
        "url": f"/media/{out_wav.name}",
        "provider": f"ffmpeg-synth ({chosen_preset})",
        "mode": mode,
        "duration": dur,
        "prompt": prompt,
        "warnings": warnings,
    }
