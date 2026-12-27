"""Serviço de geração de imagens multi-provedor.

Ordem automática:
1. ComfyUI remoto (se COMFYUI_URL estiver configurado).
2. OpenAI-compatible Images API (se OPENAI_API_KEY estiver configurada).
3. Hugging Face Inference API - FLUX.1-schnell (se HF_TOKEN estiver configurado).
4. Pollinations.ai gratuito (sem chave — ideal para uso rápido no Android).
"""

from __future__ import annotations

import base64
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple

import httpx

from backend.config import OUTPUTS_DIR, settings


def _aspect_dims(aspect: str) -> Tuple[int, int]:
    return {
        "9:16": (720, 1280),
        "16:9": (1280, 720),
        "1:1": (1024, 1024),
    }.get(aspect, (720, 1280))


async def _gen_openai_image(prompt: str, aspect: str, out_path: Path) -> Path:
    size = {"9:16": "1024x1792", "16:9": "1792x1024", "1:1": "1024x1024"}.get(aspect, "1024x1024")
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(
            f"{settings.openai_base_url}/images/generations",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={"model": "gpt-image-1", "prompt": prompt, "size": size, "n": 1},
        )
        resp.raise_for_status()
        item = resp.json()["data"][0]
        if item.get("b64_json"):
            out_path.write_bytes(base64.b64decode(item["b64_json"]))
        elif item.get("url"):
            img_resp = await client.get(item["url"])
            img_resp.raise_for_status()
            out_path.write_bytes(img_resp.content)
        else:
            raise RuntimeError("Resposta sem imagem.")
    return out_path


async def _gen_hf_flux(prompt: str, out_path: Path) -> Path:
    url = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {settings.hf_token}"},
            json={"inputs": prompt},
        )
        resp.raise_for_status()
        out_path.write_bytes(resp.content)
    return out_path


async def _gen_pollinations(prompt: str, aspect: str, out_path: Path, seed: int | None = None) -> Path:
    width, height = _aspect_dims(aspect)
    encoded = urllib.parse.quote(prompt)
    params = f"width={width}&height={height}&nologo=true&model=flux"
    if seed is not None:
        params += f"&seed={seed}"
    url = f"https://image.pollinations.ai/prompt/{encoded}?{params}"
    async with httpx.AsyncClient(timeout=90.0, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        out_path.write_bytes(resp.content)
    return out_path


async def generate_image(
    prompt: str,
    *,
    aspect: str = "9:16",
    style: str = "",
    provider: str = "auto",
) -> Dict[str, Any]:
    """Gera uma imagem e salva em data/outputs/."""
    full_prompt = f"{prompt.strip()}, {style.strip()}".strip(", ")
    out_path = OUTPUTS_DIR / f"img_{uuid.uuid4().hex[:10]}.png"
    warnings: List[str] = []

    if provider in {"auto", "openai"} and settings.openai_api_key:
        try:
            await _gen_openai_image(full_prompt, aspect, out_path)
            return {
                "path": out_path,
                "url": f"/media/{out_path.name}",
                "provider": "openai-image",
                "prompt": full_prompt,
                "aspect": aspect,
                "warnings": warnings,
            }
        except Exception as exc:
            warnings.append(f"OpenAI Image indisponível ({exc}). Tentando próximo provedor.")

    if provider in {"auto", "hf"} and settings.hf_token:
        try:
            await _gen_hf_flux(full_prompt, out_path)
            return {
                "path": out_path,
                "url": f"/media/{out_path.name}",
                "provider": "huggingface-flux",
                "prompt": full_prompt,
                "aspect": aspect,
                "warnings": warnings,
            }
        except Exception as exc:
            warnings.append(f"Hugging Face FLUX indisponível ({exc}). Tentando Pollinations gratuito.")

    await _gen_pollinations(full_prompt, aspect, out_path)
    return {
        "path": out_path,
        "url": f"/media/{out_path.name}",
        "provider": "pollinations-flux (gratuito)",
        "prompt": full_prompt,
        "aspect": aspect,
        "warnings": warnings,
    }
