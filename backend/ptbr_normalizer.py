"""Normalização de texto em Português do Brasil (PT-BR) para TTS e dublagem.

Inspirado nas regras de adaptação brasileira do barateza/dubweave (MIT)
e na leitura natural de números, moedas e abreviações do chiarorosa/projeto-morpheu (MIT).
"""

from __future__ import annotations

import re
from typing import List, Tuple


_UNITS = [
    "zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove",
    "dez", "onze", "doze", "treze", "quatorze", "quinze", "dezesseis", "dezessete",
    "dezoito", "dezenove",
]
_TENS = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
_HUNDREDS = [
    "", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos",
    "seiscentos", "setecentos", "oitocentos", "novecentos",
]

# Substituições de abreviações comuns em legendas e roteiros PT-BR
_ABBREVIATIONS: List[Tuple[str, str]] = [
    (r"\bvc\b", "você"),
    (r"\bvcs\b", "vocês"),
    (r"\bpq\b", "porque"),
    (r"\btbm?\b", "também"),
    (r"\bqdo\b", "quando"),
    (r"\bqnt\b", "quanto"),
    (r"\bmt\b", "muito"),
    (r"\bobs\.", "observação"),
    (r"\bex\.", "por exemplo"),
    (r"\bdr\.", "doutor"),
    (r"\bdra\.", "doutora"),
    (r"\bsr\.", "senhor"),
    (r"\bsra\.", "senhora"),
    (r"\bprof\.", "professor"),
    (r"\bprofa\.", "professora"),
    (r"\betc\.", "etcétera"),
    (r"\bkm/h\b", "quilômetros por hora"),
    (r"\bkm\b", "quilômetros"),
    (r"\bcm\b", "centímetros"),
    (r"\bmin\b", "minutos"),
    (r"\bseg\b", "segundos"),
    (r"\bGB\b", "gigabytes"),
    (r"\bMB\b", "megabytes"),
    (r"\bIA\b", "inteligência artificial"),
]

# Adaptações leves de Portugal -> Brasil para textos traduzidos automaticamente
_PT_TO_BR_VOCAB: List[Tuple[str, str]] = [
    (r"\btelemóvel\b", "celular"),
    (r"\btelemóveis\b", "celulares"),
    (r"\bautocarro\b", "ônibus"),
    (r"\bcomboio\b", "trem"),
    (r"\becrã\b", "tela"),
    (r"\bficheiro\b", "arquivo"),
    (r"\bficheiros\b", "arquivos"),
    (r"\butilizador\b", "usuário"),
    (r"\butilizadores\b", "usuários"),
    (r"\bpalavra-passe\b", "senha"),
    (r"\bequipa\b", "equipe"),
    (r"\bcontacto\b", "contato"),
    (r"\bprojecto\b", "projeto"),
    (r"\bvídeo-jogo\b", "videogame"),
    (r"\bpequeno-almoço\b", "café da manhã"),
    (r"\bcasa de banho\b", "banheiro"),
    (r"\bgelado\b", "sorvete"),
    (r"\brato\b", "mouse"),
    (r"\bsubscreva\b", "se inscreva"),
    (r"\bsubscrever\b", "se inscrever"),
    (r"\bclica\b", "clica"),
    (r"\bpartilha\b", "compartilha"),
    (r"\bpartilhar\b", "compartilhar"),
    (r"\baceder\b", "acessar"),
    (r"\bdescarregar\b", "baixar"),
    (r"\bguarda\b", "salva"),
    (r"\bfazer download\b", "baixar"),
    (r"\bestás a\s+([a-záéíóúâêôãõç]+)r\b", r"tá \1ndo"),
    (r"\bestou a\s+([a-záéíóúâêôãõç]+)r\b", r"tô \1ndo"),
    (r"\bestá a\s+([a-záéíóúâêôãõç]+)r\b", r"está \1ndo"),
    (r"\ba fazer\b", "fazendo"),
    (r"\ba falar\b", "falando"),
    (r"\ba ver\b", "vendo"),
    (r"\ba criar\b", "criando"),
    (r"\bmuito fixe\b", "muito legal"),
    (r"\bfixe\b", "legal"),
]


def _int_to_pt_under_1000(n: int) -> str:
    if n < 20:
        return _UNITS[n]
    if n < 100:
        t, u = divmod(n, 10)
        return _TENS[t] if u == 0 else f"{_TENS[t]} e {_UNITS[u]}"
    if n == 100:
        return "cem"
    h, rem = divmod(n, 100)
    return _HUNDREDS[h] if rem == 0 else f"{_HUNDREDS[h]} e {_int_to_pt_under_1000(rem)}"


def int_to_pt(n: int) -> str:
    """Converte inteiros até 999.999 para extenso em português brasileiro."""
    if n < 0:
        return f"menos {int_to_pt(-n)}"
    if n < 1000:
        return _int_to_pt_under_1000(n)
    if n < 1_000_000:
        th, rem = divmod(n, 1000)
        prefix = "mil" if th == 1 else f"{_int_to_pt_under_1000(th)} mil"
        if rem == 0:
            return prefix
        connector = " e " if rem < 100 or rem % 100 == 0 else " "
        return f"{prefix}{connector}{_int_to_pt_under_1000(rem)}"
    return str(n)


def _match_case(original: str, replacement: str) -> str:
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original and original[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


def normalize_ptbr(text: str, *, expand_abbreviations: bool = True, brazilianize: bool = True) -> str:
    """Normaliza texto para fala natural e dublagem em Português do Brasil."""
    if not text:
        return ""

    out = re.sub(r"\s+", " ", text).strip()

    # Valores em reais: R$ 10,50 -> dez reais e cinquenta centavos
    def _replace_brl(match: re.Match[str]) -> str:
        raw_int = match.group(1).replace(".", "")
        raw_cents = match.group(2)
        value = int(raw_int)
        unit = "real" if value == 1 else "reais"
        result = f"{int_to_pt(value)} {unit}"
        if raw_cents is not None:
            cents = int(raw_cents)
            if cents > 0:
                c_unit = "centavo" if cents == 1 else "centavos"
                result += f" e {int_to_pt(cents)} {c_unit}"
        return result

    out = re.sub(r"R\$\s*(\d{1,3}(?:\.\d{3})*|\d+)(?:,(\d{2}))?", _replace_brl, out)

    # Porcentagens: 25% -> vinte e cinco por cento
    out = re.sub(
        r"\b(\d+)\s*%",
        lambda m: f"{int_to_pt(int(m.group(1)))} por cento",
        out,
    )

    # Horários: 14:30 -> quatorze e trinta / 18:00 -> dezoito horas
    def _replace_time(match: re.Match[str]) -> str:
        hh, mm = int(match.group(1)), int(match.group(2))
        if hh > 23 or mm > 59:
            return match.group(0)
        h_word = "uma hora" if hh == 1 else f"{int_to_pt(hh)} horas"
        if mm == 0:
            return h_word
        return f"{int_to_pt(hh)} e {int_to_pt(mm)}"

    out = re.sub(r"\b(\d{1,2}):(\d{2})\b", _replace_time, out)

    # Adaptação PT-PT -> PT-BR
    if brazilianize:
        for pattern, repl in _PT_TO_BR_VOCAB:
            out = re.sub(
                pattern,
                lambda m, r=repl: r if "\\" in r else _match_case(m.group(0), r),
                out,
                flags=re.IGNORECASE,
            )

    # Abreviações
    if expand_abbreviations:
        for pattern, repl in _ABBREVIATIONS:
            out = re.sub(
                pattern,
                lambda m, r=repl: _match_case(m.group(0), r),
                out,
                flags=re.IGNORECASE if pattern != r"\bIA\b" else 0,
            )

    # Limpa pontuação duplicada e espaços antes de pontuação
    out = re.sub(r"\s+([,.!?;:])", r"\1", out)
    out = re.sub(r"([,.!?;:])\1+", r"\1", out)
    return out.strip()


def apply_persona_tone(text: str, persona: dict | None) -> str:
    """Ajusta levemente o texto com saudação/bordão/energia do perfil de personalidade."""
    if not text or not persona:
        return text

    out = text.strip()
    greeting = (persona.get("greeting") or "").strip()
    catchphrase = (persona.get("catchphrase") or "").strip()
    style = (persona.get("style") or "natural").lower()

    if greeting and not out.lower().startswith(greeting.lower()[:10]):
        out = f"{greeting} {out}"

    if style in {"descontraido", "energetico", "youtuber"}:
        out = re.sub(r"\bOlá\b", "E aí", out)
        out = re.sub(r"\bpor favor\b", "por favor", out, flags=re.IGNORECASE)

    if catchphrase and catchphrase.lower() not in out.lower():
        if not out.endswith((".", "!", "?")):
            out += "."
        out = f"{out} {catchphrase}"

    return out


def split_sentences_pt(text: str, max_chars: int = 240) -> List[str]:
    """Divide textos longos em frases curtas para TTS/legendas estáveis."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []

    raw_parts = re.split(r"(?<=[.!?])\s+", cleaned)
    chunks: List[str] = []
    for part in raw_parts:
        part = part.strip()
        if not part:
            continue
        if len(part) <= max_chars:
            chunks.append(part)
        else:
            words = part.split()
            current = ""
            for w in words:
                candidate = f"{current} {w}".strip()
                if len(candidate) <= max_chars:
                    current = candidate
                else:
                    if current:
                        chunks.append(current)
                    current = w
            if current:
                chunks.append(current)
    return chunks
