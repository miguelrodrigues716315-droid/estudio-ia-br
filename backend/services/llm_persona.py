"""Roteirista e tradutor com personalidade brasileira (PT-BR).

Usa Gemini ou OpenAI-compatible quando configurado; caso contrário, oferece
geração inteligente de roteiros e tradução básica via MyMemory (grátis sem chave).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import httpx

from backend.config import settings
from backend.ptbr_normalizer import apply_persona_tone, normalize_ptbr


async def _chat_openai(system_prompt: str, user_prompt: str) -> str:
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{settings.openai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.llm_model,
                "temperature": 0.7,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()


async def _chat_gemini(system_prompt: str, user_prompt: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={settings.gemini_api_key}"
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"parts": [{"text": user_prompt}]}],
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()


async def generate_script_ptbr(
    topic: str,
    *,
    duration_seconds: int = 30,
    persona: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Cria roteiro curto em PT-BR adaptado à personalidade escolhida."""
    p_name = (persona or {}).get("name", "Criador Natural BR")
    p_style = (persona or {}).get("style", "descontraido")
    p_instructions = (persona or {}).get("instructions", "Linguagem simples, brasileira e próxima.")
    words_target = max(35, min(220, int(duration_seconds * 2.4)))

    system_prompt = (
        f"Você é um roteirista brasileiro criando narração para vídeo curto (Reels/Shorts/TikTok). "
        f"Persona: {p_name}. Estilo: {p_style}. Instruções: {p_instructions}. "
        f"Escreva APENAS o texto falado em Português do Brasil natural (sem rubricas, sem emojis, sem títulos), "
        f"com cerca de {words_target} palavras."
    )
    user_prompt = f"Tema do vídeo: {topic}"

    if settings.gemini_api_key:
        try:
            text = await _chat_gemini(system_prompt, user_prompt)
            return {"script": apply_persona_tone(normalize_ptbr(text), persona), "provider": "gemini"}
        except Exception:
            pass

    if settings.openai_api_key:
        try:
            text = await _chat_openai(system_prompt, user_prompt)
            return {"script": apply_persona_tone(normalize_ptbr(text), persona), "provider": "openai-compatible"}
        except Exception:
            pass

    # Fallback local pronto para uso imediato sem chave
    draft = (
        f"Olha só o que quase ninguém te conta sobre {topic.strip()}. "
        f"Se você quer resultados mais rápidos, começa aplicando isso ainda hoje de forma simples. "
        f"O segredo está em testar, ajustar o que funciona para o seu público e manter consistência todos os dias. "
        f"Curtiu essa dica?"
    )
    return {
        "script": apply_persona_tone(normalize_ptbr(draft), persona),
        "provider": "modelo-local-gratuito",
    }


async def translate_to_ptbr(
    text: str,
    *,
    source_lang: str = "en",
    persona: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Traduz texto para Português do Brasil mantendo o tom da personalidade."""
    if not text.strip():
        return {"text": "", "provider": "empty"}

    p_instructions = (persona or {}).get(
        "instructions",
        "Tradução natural de Português do Brasil falado, evitando termos de Portugal.",
    )
    system_prompt = (
        "Traduza e adapte o texto abaixo para Português do Brasil (PT-BR) natural para dublagem. "
        "Mantenha o comprimento próximo ao original para sincronização labial/temporal. "
        f"Estilo/personalidade: {p_instructions}. Responda apenas com o texto traduzido."
    )

    if settings.gemini_api_key:
        try:
            out = await _chat_gemini(system_prompt, text)
            return {"text": normalize_ptbr(out), "provider": "gemini"}
        except Exception:
            pass

    if settings.openai_api_key:
        try:
            out = await _chat_openai(system_prompt, text)
            return {"text": normalize_ptbr(out), "provider": "openai-compatible"}
        except Exception:
            pass

    # Fallback gratuito sem chave via MyMemory API + normalização PT-BR do projeto
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                "https://api.mymemory.translated.net/get",
                params={"q": text[:480], "langpair": f"{source_lang}|pt-BR"},
            )
            resp.raise_for_status()
            translated = resp.json().get("responseData", {}).get("translatedText", "")
            if translated:
                return {"text": normalize_ptbr(translated), "provider": "mymemory-ptbr"}
    except Exception:
        pass

    return {"text": normalize_ptbr(text), "provider": "original-normalizado"}
