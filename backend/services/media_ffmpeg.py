"""Utilitários reais de FFmpeg para vídeo, legenda, mixagem e síntese básica de SFX."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple


class MediaError(RuntimeError):
    """Erro ao processar mídia com FFmpeg."""


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def _run(cmd: List[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise MediaError("FFmpeg não está instalado neste servidor.") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Tempo limite excedido ao processar mídia com FFmpeg.") from exc

    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-400:]
        raise MediaError(f"FFmpeg falhou: {tail}")
    return proc


def get_duration(path: Path) -> float:
    """Retorna a duração (em segundos) de um arquivo de áudio ou vídeo."""
    proc = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        timeout=30,
    )
    try:
        return max(0.0, float(proc.stdout.strip()))
    except ValueError:
        return 0.0


def extract_audio_wav(video_path: Path, output_wav: Path, sample_rate: int = 16000) -> Path:
    """Extrai faixa de áudio mono 16 kHz ideal para Whisper/transcrição."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-c:a",
            "pcm_s16le",
            str(output_wav),
        ]
    )
    return output_wav


def convert_audio_to_wav(src: Path, dest: Path, sample_rate: int = 24000) -> Path:
    """Converte áudio gravado no Android (webm/ogg/m4a/mp3) em WAV limpo."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-af",
            "loudnorm=I=-18:TP=-1.5:LRA=11",
            "-c:a",
            "pcm_s16le",
            str(dest),
        ]
    )
    return dest


def format_srt_timestamp(seconds: float) -> str:
    seconds = max(0.0, seconds)
    ms = int(round((seconds - int(seconds)) * 1000))
    total = int(seconds)
    hh, rem = divmod(total, 3600)
    mm, ss = divmod(rem, 60)
    if ms >= 1000:
        ss += 1
        ms = 0
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def write_srt(segments: List[Tuple[float, float, str]], output_srt: Path) -> Path:
    """Grava arquivo SRT UTF-8 a partir de tuplas (início, fim, texto)."""
    lines: List[str] = []
    for idx, (start, end, text) in enumerate(segments, start=1):
        clean = " ".join(text.strip().split())
        if not clean:
            continue
        lines.append(str(idx))
        lines.append(f"{format_srt_timestamp(start)} --> {format_srt_timestamp(max(end, start + 0.4))}")
        lines.append(clean)
        lines.append("")
    output_srt.parent.mkdir(parents=True, exist_ok=True)
    output_srt.write_text("\n".join(lines), encoding="utf-8")
    return output_srt


def build_estimated_srt(sentences: List[str], total_duration: float, output_srt: Path) -> Path:
    """Distribui frases proporcionalmente ao número de caracteres sobre a duração do áudio."""
    valid = [s.strip() for s in sentences if s.strip()]
    if not valid or total_duration <= 0:
        return write_srt([], output_srt)

    weights = [max(1, len(s)) for s in valid]
    total_w = sum(weights)
    cursor = 0.0
    segments: List[Tuple[float, float, str]] = []
    for text, weight in zip(valid, weights):
        dur = total_duration * (weight / total_w)
        segments.append((cursor, cursor + dur, text))
        cursor += dur
    return write_srt(segments, output_srt)


def _aspect_resolution(aspect: str) -> Tuple[int, int]:
    mapping = {
        "9:16": (720, 1280),
        "16:9": (1280, 720),
        "1:1": (1080, 1080),
    }
    return mapping.get(aspect, (720, 1280))


def _escape_subtitles_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def render_slideshow_video(
    image_paths: List[Path],
    voice_path: Path,
    output_mp4: Path,
    *,
    aspect: str = "9:16",
    bg_audio_path: Optional[Path] = None,
    bg_volume: float = 0.16,
    srt_path: Optional[Path] = None,
    burn_subtitles: bool = True,
) -> Path:
    """Monta vídeo MP4 (H.264/AAC) pronto para Reels/TikTok/Shorts/YouTube a partir de imagens + narração + som."""
    if not image_paths:
        raise MediaError("Nenhuma imagem fornecida para montar o vídeo.")
    if not voice_path.exists():
        raise MediaError("Arquivo de narração não encontrado.")

    width, height = _aspect_resolution(aspect)
    total_dur = max(2.0, get_duration(voice_path) + 0.35)
    per_scene = total_dur / len(image_paths)

    inputs: List[str] = []
    filter_parts: List[str] = []
    v_labels: List[str] = []

    for i, img in enumerate(image_paths):
        inputs.extend(["-loop", "1", "-t", f"{per_scene:.3f}", "-i", str(img)])
        # Efeito leve de movimento (scale/crop estável para baixo uso de RAM em nuvem gratuita)
        filter_parts.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,format=yuv420p[v{i}]"
        )
        v_labels.append(f"[v{i}]")

    voice_idx = len(image_paths)
    inputs.extend(["-i", str(voice_path)])

    filter_parts.append("".join(v_labels) + f"concat=n={len(image_paths)}:v=1:a=0[vbase]")

    if burn_subtitles and srt_path and srt_path.exists() and srt_path.stat().st_size > 0:
        escaped = _escape_subtitles_path(srt_path)
        style = "FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00121210,Outline=2,Alignment=2,MarginV=48"
        filter_parts.append(f"[vbase]subtitles='{escaped}':force_style='{style}'[vout]")
        final_v = "[vout]"
    else:
        final_v = "[vbase]"

    if bg_audio_path and bg_audio_path.exists():
        bg_idx = voice_idx + 1
        inputs.extend(["-stream_loop", "-1", "-i", str(bg_audio_path)])
        filter_parts.append(
            f"[{voice_idx}:a]aresample=44100,volume=1.0[avoice];"
            f"[{bg_idx}:a]aresample=44100,volume={bg_volume:.2f}[abg];"
            f"[avoice][abg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        final_a = "[aout]"
    else:
        filter_parts.append(f"[{voice_idx}:a]aresample=44100[aout]")
        final_a = "[aout]"

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        *inputs,
        "-filter_complex",
        ";".join(filter_parts),
        "-map",
        final_v,
        "-map",
        final_a,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "24",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-t",
        f"{total_dur:.3f}",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]
    _run(cmd, timeout=240)
    return output_mp4


def replace_video_audio(
    video_path: Path,
    dub_audio_path: Path,
    output_mp4: Path,
    *,
    original_volume: float = 0.08,
    srt_path: Optional[Path] = None,
    burn_subtitles: bool = False,
) -> Path:
    """Substitui o áudio de um vídeo pela dublagem PT-BR (mantendo fundo original baixo se existir)."""
    vid_dur = max(1.0, get_duration(video_path))
    dub_dur = max(0.5, get_duration(dub_audio_path))

    # Ajusta velocidade da dublagem suavemente se exceder bastante o vídeo
    tempo = 1.0
    if dub_dur > vid_dur * 1.05:
        tempo = min(1.35, dub_dur / vid_dur)

    af_dub = f"atempo={tempo:.3f},aresample=44100,loudnorm=I=-16:TP=-1.5:LRA=11"

    cmd = ["ffmpeg", "-y", "-i", str(video_path), "-i", str(dub_audio_path)]

    # Verifica se o vídeo original tem faixa de áudio
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(video_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    has_orig_audio = bool(probe.stdout.strip())

    filters: List[str] = []
    if has_orig_audio and original_volume > 0.01:
        filters.append(f"[0:a]aresample=44100,volume={original_volume:.2f}[orig]")
        filters.append(f"[1:a]{af_dub}[dub]")
        filters.append("[orig][dub]amix=inputs=2:duration=first:dropout_transition=2[aout]")
    else:
        filters.append(f"[1:a]{af_dub}[aout]")

    v_map = "0:v:0"
    v_codec = ["-c:v", "copy"]
    if burn_subtitles and srt_path and srt_path.exists() and srt_path.stat().st_size > 0:
        escaped = _escape_subtitles_path(srt_path)
        style = "FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00121210,Outline=2,Alignment=2,MarginV=36"
        filters.append(f"[0:v:0]subtitles='{escaped}':force_style='{style}'[vout]")
        v_map = "[vout]"
        v_codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            v_map,
            "-map",
            "[aout]",
            *v_codec,
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )
    _run(cmd, timeout=240)
    return output_mp4


def synthesize_fallback_sfx(preset: str, duration: float, output_wav: Path) -> Path:
    """Sintetiza efeitos sonoros e ambientes reais via FFmpeg quando Mirli/HF não estão conectados."""
    dur = max(0.4, min(30.0, float(duration)))
    kind = (preset or "ambience").lower()

    if kind == "whoosh":
        source = f"anoisesrc=color=pink:amplitude=0.55:d={dur:.2f}"
        af = f"bandpass=f=700:width_type=h:w=900,afade=t=in:st=0:d={dur*0.45:.2f},afade=t=out:st={dur*0.5:.2f}:d={dur*0.5:.2f}"
    elif kind in {"boom", "impact", "impacto"}:
        source = f"sine=f=68:d={dur:.2f}"
        af = f"lowpass=f=180,afade=t=in:st=0:d=0.02,afade=t=out:st=0.06:d={max(0.2, dur-0.06):.2f},volume=0.95"
    elif kind in {"chime", "notificacao", "beep"}:
        source = f"sine=f=880:d={dur:.2f}"
        af = f"afade=t=in:st=0:d=0.01,afade=t=out:st=0.05:d={max(0.2, dur-0.05):.2f},volume=0.5"
    elif kind in {"chuva", "rain"}:
        source = f"anoisesrc=color=brown:amplitude=0.28:d={dur:.2f}"
        af = f"highpass=f=220,lowpass=f=4200,afade=t=in:st=0:d=0.5,afade=t=out:st={max(0.2, dur-0.6):.2f}:d=0.6"
    elif kind in {"lofi", "musica", "pad", "trilha"}:
        # Acorde ambiente quente (Lá menor suave) para fundo de narração
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        _run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"sine=f=220:d={dur:.2f}",
                "-f",
                "lavfi",
                "-i",
                f"sine=f=261.63:d={dur:.2f}",
                "-f",
                "lavfi",
                "-i",
                f"sine=f=329.63:d={dur:.2f}",
                "-f",
                "lavfi",
                "-i",
                f"anoisesrc=color=pink:amplitude=0.03:d={dur:.2f}",
                "-filter_complex",
                f"[0:a][1:a][2:a][3:a]amix=inputs=4:normalize=1,"
                f"lowpass=f=1100,afade=t=in:st=0:d=0.8,"
                f"afade=t=out:st={max(0.2, dur-0.9):.2f}:d=0.9,volume=0.65[aout]",
                "-map",
                "[aout]",
                "-ar",
                "44100",
                "-ac",
                "2",
                str(output_wav),
            ]
        )
        return output_wav
    else:
        source = f"anoisesrc=color=pink:amplitude=0.22:d={dur:.2f}"
        af = f"lowpass=f=1600,afade=t=in:st=0:d=0.4,afade=t=out:st={max(0.2, dur-0.5):.2f}:d=0.5"

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            source,
            "-af",
            af,
            "-ar",
            "44100",
            "-ac",
            "2",
            str(output_wav),
        ]
    )
    return output_wav
