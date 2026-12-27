from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("ESTUDIO_DATA_DIR", BASE_DIR / "data"))
OUTPUTS_DIR = DATA_DIR / "outputs"
UPLOADS_DIR = DATA_DIR / "uploads"
VOICES_DIR = DATA_DIR / "voices"
FRONTEND_DIR = BASE_DIR / "frontend"

for _folder in (DATA_DIR, OUTPUTS_DIR, UPLOADS_DIR, VOICES_DIR):
    _folder.mkdir(parents=True, exist_ok=True)


@dataclass
class Settings:
    """Configurações do Estúdio IA BR (lidas de variáveis de ambiente)."""

    # Provedor de voz/clonagem remoto (OpenAI-compatible /v1/audio/speech)
    # Compatível com: Projeto Morpheu, OmniVoice, VoiceStudio, Mirli ou Google Colab
    custom_tts_url: str = field(default_factory=lambda: os.getenv("CUSTOM_TTS_URL", "").rstrip("/"))
    custom_tts_api_key: str = field(default_factory=lambda: os.getenv("CUSTOM_TTS_API_KEY", ""))

    # Servidor Mirli / Soundbox (SFX + Música + Voz)
    mirli_url: str = field(default_factory=lambda: os.getenv("MIRLI_URL", "").rstrip("/"))

    # Servidor ComfyUI remoto (Imagem / Vídeo / Áudio)
    comfyui_url: str = field(default_factory=lambda: os.getenv("COMFYUI_URL", "").rstrip("/"))

    # Chaves opcionais de nuvem (nenhuma é obrigatória para usar o modo gratuito)
    hf_token: str = field(default_factory=lambda: os.getenv("HF_TOKEN", ""))
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    openai_base_url: str = field(
        default_factory=lambda: os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    )
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    elevenlabs_api_key: str = field(default_factory=lambda: os.getenv("ELEVENLABS_API_KEY", ""))

    # Modelos padrão
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-4o-mini"))
    image_provider: str = field(default_factory=lambda: os.getenv("IMAGE_PROVIDER", "auto"))
    tts_default_voice: str = field(default_factory=lambda: os.getenv("TTS_DEFAULT_VOICE", "pt-BR-AntonioNeural"))

    # Limites de segurança para uso em nuvem gratuita / celular
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "100")))
    default_dub_max_seconds: int = field(default_factory=lambda: int(os.getenv("MAX_DUB_SECONDS", "300")))

    def apply_overrides(self, overrides: Dict[str, str]) -> None:
        """Aplica overrides salvos pelo usuário na tela de Ajustes do app."""
        allowed = {
            "custom_tts_url",
            "custom_tts_api_key",
            "mirli_url",
            "comfyui_url",
            "hf_token",
            "openai_api_key",
            "openai_base_url",
            "gemini_api_key",
            "groq_api_key",
            "elevenlabs_api_key",
            "llm_model",
            "image_provider",
            "tts_default_voice",
        }
        for key, value in overrides.items():
            if key in allowed and isinstance(value, str):
                cleaned = value.strip()
                if key.endswith("_url"):
                    cleaned = cleaned.rstrip("/")
                setattr(self, key, cleaned)

    def public_status(self) -> Dict[str, object]:
        """Retorna status seguro sem expor chaves secretas."""
        return {
            "custom_tts_connected": bool(self.custom_tts_url),
            "custom_tts_url": self.custom_tts_url,
            "mirli_connected": bool(self.mirli_url),
            "mirli_url": self.mirli_url,
            "comfyui_connected": bool(self.comfyui_url),
            "comfyui_url": self.comfyui_url,
            "hf_configured": bool(self.hf_token),
            "openai_configured": bool(self.openai_api_key),
            "openai_base_url": self.openai_base_url,
            "gemini_configured": bool(self.gemini_api_key),
            "groq_configured": bool(self.groq_api_key),
            "elevenlabs_configured": bool(self.elevenlabs_api_key),
            "llm_model": self.llm_model,
            "image_provider": self.image_provider,
            "tts_default_voice": self.tts_default_voice,
            "max_upload_mb": self.max_upload_mb,
        }


settings = Settings()
