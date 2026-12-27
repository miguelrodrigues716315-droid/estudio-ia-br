# 🎬 Estúdio IA BR — Tudo em um para Android

**Estúdio de IA em Português do Brasil, pensado para quem só tem celular Android.**

Crie **vídeos MP4/WebM**, **imagens**, **sons/efeitos sonoros (SFX)**, **músicas de fundo**, **dublagem brasileira (PT-BR)** e **perfis com a sua própria voz e personalidade** — direto no navegador, **sem precisar instalar nada**.

### 🌐 Abrir o site agora (sem instalar)
**[https://miguelrodrigues716315-droid.github.io/estudio-ia-br/](https://miguelrodrigues716315-droid.github.io/estudio-ia-br/)**

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/miguelrodrigues716315-droid/estudio-ia-br/blob/main/colab/estudio_gpu_gratis.ipynb)

---

## Como funciona sem computador?

Como um celular Android não consegue rodar modelos pesados de GPU localmente, o **Estúdio IA BR** separa tudo de forma inteligente:

- **No seu Android:** interface leve em Português do Brasil (instalável na tela inicial), gravação da sua voz pelo microfone, envio de vídeos/fotos da galeria e download dos resultados.
- **Na nuvem (grátis):** roda pelo navegador no **Google Colab** (1 clique) ou hospedado grátis no **Render** (`render.yaml`).
- **Modo gratuito sem chave:** já sai funcionando com **Voz Neural PT-BR** (`edge-tts`), **Imagens** (Pollinations FLUX), **Sons/SFX/trilhas ambiente** (FFmpeg), **Normalização Brasileira PT-BR** e **Montagem MP4 + Legendas SRT**.

---

## Projetos open source integrados / inspiração

| Módulo | Projetos GitHub integrados / compatíveis |
|---|---|
| **Vídeos & Imagens** | [krillinai/OpenCreator](https://github.com/krillinai/OpenCreator) · [Comfy-Org/ComfyUI](https://github.com/Comfy-Org/ComfyUI) (`COMFYUI_URL`) · Hugging Face FLUX · Pollinations |
| **Sons, SFX & Música** | [mirli-ai/soundbox](https://github.com/mirli-ai/soundbox) *(Mirli — API HTTP via `MIRLI_URL`)* · sintetizador FFmpeg embutido |
| **Dublagem Brasileira (PT-BR)** | Regras de normalização e pipeline inspirados em [barateza/dubweave](https://github.com/barateza/dubweave) (MIT) |
| **Voz & Personalidade (Clonagem)** | API compatível OpenAI `/v1/audio/speech` para [chiarorosa/projeto-morpheu](https://github.com/chiarorosa/projeto-morpheu) (MIT), [k2-fsa/OmniVoice](https://github.com/k2-fsa/OmniVoice) e [debpalash/VoiceStudio](https://github.com/debpalash/VoiceStudio) (`CUSTOM_TTS_URL`) |

---

## Passo a passo no Android (sem PC)

### Opção A — Google Colab (mais fácil e grátis)
1. Toque no botão **Open In Colab** no topo deste README.
2. Execute as células **1**, **2** *(opcional)* e **3** em ordem.
3. Toque no link `https://xxxx.trycloudflare.com` que aparecer no final.
4. No Chrome do Android, toque em `⋮` → **Adicionar à tela inicial** para usar como app!

### Opção B — Deixar sempre online grátis no Render
1. Acesse [render.com](https://render.com) pelo navegador do celular e faça login com o GitHub.
2. Toque em **New → Blueprint** e escolha este repositório (`estudio-ia-br`).
3. O Render lê automaticamente o `render.yaml` e o `Dockerfile` e publica sua URL fixa HTTPS!

---

## O que tem em cada aba do app

1. **Vídeo:** crie Shorts/Reels/TikTok (`9:16`), YouTube (`16:9`) ou Feed (`1:1`) juntando tema/roteiro PT-BR, cenas geradas por IA ou fotos da galeria, trilha de fundo e legendas queimadas.
2. **Imagem:** gere cenas, capas e thumbnails com estilo cinematográfico, 3D ou editorial.
3. **Som:** gere efeitos sonoros (`whoosh`, `impacto`, `chime`, `chuva`, `trilha ambiente`) ou conecte um servidor **Mirli/Soundbox**.
4. **Dublar:** envie um vídeo do celular, informe o idioma original (ou cole o roteiro), adapte para **Português do Brasil natural** e baixe o MP4 dublado + legenda `.srt`.
5. **Voz:** teste vozes brasileiras (`Antônio`, `Francisca`, `Thalita`), crie **perfis de personalidade** (saudação, bordão, energia e jeito de falar) e **grave sua própria voz pelo microfone do celular**.
6. **Ajustes:** cole URLs de servidores remotos (Colab/Mirli/Morpheu/ComfyUI) ou chaves opcionais (`GEMINI_API_KEY`, `GROQ_API_KEY`, `HF_TOKEN`, `OPENAI_API_KEY`) e veja suas criações recentes.

---

## Estrutura do projeto

```text
estudio-ia-br/
├── backend/
│   ├── main.py              # API FastAPI + servidor PWA
│   ├── config.py            # Configurações e integrações
│   ├── storage.py           # Perfis de voz, histórico e ajustes
│   ├── ptbr_normalizer.py   # Normalização e adaptação PT-BR
│   └── services/            # Vídeo, imagem, som, TTS, dublagem e persona
├── frontend/                # App mobile-first (HTML/CSS/JS + PWA)
├── colab/                   # Notebook Google Colab para Android
├── tests/                   # Testes automatizados (pytest)
├── Dockerfile               # Container com Python 3.12 + FFmpeg
├── render.yaml              # Deploy gratuito no Render
└── .github/workflows/ci.yml # Testes automáticos no GitHub Actions
```

---

## Licença

Distribuído sob a licença [MIT](LICENSE).
