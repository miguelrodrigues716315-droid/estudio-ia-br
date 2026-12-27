import io
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.services.media_ffmpeg import (
    build_estimated_srt,
    ffmpeg_available,
    render_slideshow_video,
    synthesize_fallback_sfx,
)

client = TestClient(app)


def test_health_and_frontend():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert len(data["voices"]) >= 3

    home = client.get("/")
    assert home.status_code == 200
    assert "Estúdio IA BR" in home.text

    manifest = client.get("/manifest.json")
    assert manifest.status_code == 200
    assert manifest.json()["short_name"] == "Estúdio IA"


def test_normalize_and_script_endpoints():
    resp = client.post("/api/normalize", json={"text": "Pague R$ 10,00 com vc às 09:00"})
    assert resp.status_code == 200
    norm = resp.json()["normalized"]
    assert "dez reais" in norm
    assert "você" in norm

    script_resp = client.post("/api/script", json={"topic": "dicas de Android", "duration_seconds": 25})
    assert script_resp.status_code == 200
    assert "dicas de Android" in script_resp.json()["script"]


def test_persona_crud_and_reference_upload():
    created = client.post(
        "/api/personas",
        json={
            "name": "Teste Voz BR",
            "voice": "pt-BR-AntonioNeural",
            "style": "descontraido",
            "greeting": "E aí!",
            "catchphrase": "Valeu!",
        },
    )
    assert created.status_code == 200
    pid = created.json()["id"]

    listing = client.get("/api/personas")
    assert any(p["id"] == pid for p in listing.json())

    # Upload fake wav or skip conversion if ffmpeg unavailable
    if ffmpeg_available():
        tmp_wav = Path("/tmp/test_ref.wav")
        synthesize_fallback_sfx("chime", 0.6, tmp_wav)
        files = {"file": ("minha_voz.wav", io.BytesIO(tmp_wav.read_bytes()), "audio/wav")}
        up = client.post(f"/api/personas/{pid}/reference", files=files)
        assert up.status_code == 200
        assert up.json()["saved"] is True
        tmp_wav.unlink(missing_ok=True)

    deleted = client.delete(f"/api/personas/{pid}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_audio_sfx_generation():
    resp = client.post(
        "/api/audio",
        json={"prompt": "whoosh suave", "mode": "sfx", "preset": "whoosh", "duration": 1.2},
    )
    if not ffmpeg_available():
        pytest.skip("FFmpeg indisponível")
    assert resp.status_code == 200
    url = resp.json()["url"]
    assert url.startswith("/media/")
    file_resp = client.get(url)
    assert file_resp.status_code == 200
    assert len(file_resp.content) > 1000


def test_render_slideshow_video_ffmpeg(tmp_path: Path):
    if not ffmpeg_available():
        pytest.skip("FFmpeg indisponível")

    img = tmp_path / "scene.png"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "color=c=#1a1916:s=720x1280:d=1",
            "-frames:v", "1", str(img),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    voice = tmp_path / "voice.wav"
    synthesize_fallback_sfx("chime", 1.5, voice)
    bg = tmp_path / "bg.wav"
    synthesize_fallback_sfx("lofi", 2.0, bg)
    srt = tmp_path / "subs.srt"
    build_estimated_srt(["Teste de legenda em português."], 1.5, srt)
    out = tmp_path / "video.mp4"

    render_slideshow_video(
        [img],
        voice,
        out,
        aspect="9:16",
        bg_audio_path=bg,
        srt_path=srt,
        burn_subtitles=False,
    )
    assert out.exists()
    assert out.stat().st_size > 2000
