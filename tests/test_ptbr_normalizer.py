from backend.ptbr_normalizer import apply_persona_tone, int_to_pt, normalize_ptbr, split_sentences_pt


def test_int_to_pt():
    assert int_to_pt(0) == "zero"
    assert int_to_pt(15) == "quinze"
    assert int_to_pt(100) == "cem"
    assert int_to_pt(245) == "duzentos e quarenta e cinco"
    assert int_to_pt(1000) == "mil"
    assert int_to_pt(1500) == "mil e quinhentos"


def test_normalize_currency_percent_time():
    text = "Custa R$ 19,90 com 40% de desconto às 14:30."
    out = normalize_ptbr(text)
    assert "dezenove reais e noventa centavos" in out
    assert "quarenta por cento" in out
    assert "quatorze e trinta" in out


def test_normalize_pt_to_br_vocab():
    text = "No teu telemóvel, estás a criar um ficheiro muito fixe!"
    out = normalize_ptbr(text)
    assert "celular" in out
    assert "arquivo" in out
    assert "muito legal" in out


def test_apply_persona_tone():
    persona = {
        "style": "energetico",
        "greeting": "Fala, beleza?",
        "catchphrase": "Tamo junto!",
    }
    out = apply_persona_tone("Olá, veja essa dica", persona)
    assert out.startswith("Fala, beleza?")
    assert out.endswith("Tamo junto!")


def test_split_sentences():
    chunks = split_sentences_pt("Primeira frase. Segunda frase bem legal! Terceira?")
    assert len(chunks) == 3
