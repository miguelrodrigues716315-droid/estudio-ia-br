"""Orquestrador de vídeo completo a partir de roteiro/tema + imagens + narração PT-BR + trilha/SFX + legendas."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import OUTPUTS_DIR
from backend.ptbr_normalizer import normalize_ptbr, split_sentences_pt
from backend.services.audio_gen import generate_audio
from backend.services.image_gen import generate_image
from backend.services.llm_persona import generate_script_ptbr
from backend.services.media_ffmpeg import build_estimated_srt, get_duration, render_slideshow_video
from backend.services.voice_tts import generate_speech_ptbr


async def create_complete_video(
    *,
    topic: str = "",
    script: str = "",
    scene_prompts: Optional[List[str]] = None,
    uploaded_image_paths: Optional[List[Path]] = None,
    aspect: str = "9:16",
    voice: Optional[str] = None,
    persona: Optional[Dict[str, Any]] = None,
    add_bg_music: bool = True,
    bg_preset: str = "lofi",
    burn_subtitles: bool = True,
    duration_seconds: int = 25,
) -> Dict[str, Any]:
    """Cria um vídeo MP4 completo com narração PT-BR, imagens, som de fundo e legendas."""
    job_id = uuid.uuid4().hex[:10]
    warnings: List[str] = []

    # 1. Roteiro em PT-BR
    final_script = script.strip()
    script_provider = "manual"
    if not final_script:
        if not topic.strip():
            raise ValueError("Informe um tema ou digite o roteiro do vídeo.")
        res = await generate_script_ptbr(topic, duration_seconds=duration_seconds, persona=persona)
        final_script = res["script"]
        script_provider = res["provider"]
    else:
        final_script = normalize_ptbr(final_script)

    # 2. Narração PT-BR (ou voz clonada se Colab/Morpheu estiver conectado)
    tts = await generate_speech_ptbr(
        final_script,
        voice=voice,
        persona=persona,
        apply_persona_intro=False,
    )
    warnings.extend(tts.get("warnings", []))
    voice_path: Path = tts["path"]
    voice_dur = max(2.0, get_duration(voice_path))

    # 3. Cenas visuais (imagens enviadas do celular ou geradas automaticamente por IA)
    image_paths: List[Path] = list(uploaded_image_paths or [])
    generated_urls: List[str] = []

    prompts = [p.strip() for p in (scene_prompts or []) if p and p.strip()]
    if not image_paths and not prompts:
        base_subject = topic.strip() or final_script[:80]
        prompts = [
            f"{base_subject}, cinematic lighting, ultra detailed, vertical framing, no text",
            f"{base_subject}, dynamic close-up editorial photography, warm color grading, no text",
        ]

    for prompt in prompts[:4]:
        try:
            img = await generate_image(prompt, aspect=aspect)
            image_paths.append(img["path"])
            generated_urls.append(img["url"])
            warnings.extend(img.get("warnings", []))
        except Exception as exc:
            warnings.append(f"Não foi possível gerar cena '{prompt[:30]}...': {exc}")

    if not image_paths:
        raise RuntimeError(
            "Nenhuma imagem disponível para montar o vídeo. Envie uma foto da galeria do celular ou tente novamente."
        )

    # 4. Fundo musical / ambiente opcional
    bg_path: Optional[Path] = None
    if add_bg_music:
        try:
            bg = await generate_audio(
                f"gentle background {bg_preset} track",
                mode="music",
                preset=bg_preset,
                duration=min(30.0, voice_dur + 1.0),
            )
            bg_path = bg["path"]
        except Exception as exc:
            warnings.append(f"Trilha de fundo ignorada: {exc}")

    # 5. Legendas SRT
    srt_path = OUTPUTS_DIR / f"video_{job_id}.srt"
    sentences = split_sentences_pt(final_script, max_chars=52 if aspect == "9:16" else 76)
    build_estimated_srt(sentences, voice_dur, srt_path)

    # 6. Renderização final MP4
    out_mp4 = OUTPUTS_DIR / f"video_{job_id}.mp4"
    render_slideshow_video(
        image_paths,
        voice_path,
        out_mp4,
        aspect=aspect,
        bg_audio_path=bg_path,
        bg_volume=0.14,
        srt_path=srt_path,
        burn_subtitles=burn_subtitles,
    )

    return {
        "video_url": f"/media/{out_mp4.name}",
        "audio_url": tts["url"],
        "srt_url": f"/media/{srt_path.name}",
        "images": generated_urls,
        "script": final_script,
        "script_provider": script_provider,
        "tts_provider": tts["provider"],
        "voice": tts["voice"],
        "duration": round(voice_dur, 2),
        "aspect": aspect,
        "warnings": warnings,
    }
