import pytest

from bhashadesk.kb import KnowledgeBase
from bhashadesk.langs import EVAL_KEYS, faq_table, handover_texts, load_languages
from evals.scoring import expected_script, language_ok, script_ratios

LANGS = load_languages()
NATIVE = [c for c, l in LANGS.items() if l["script"] != "Latin"]
WITH_FAQ = [c for c, l in LANGS.items() if "faq" in l]
KB = KnowledgeBase()


def strip_placeholders(text: str) -> str:
    for token in ("{oid}", "{l4}"):
        text = text.replace(token, "")
    return text


def test_expected_languages_present():
    assert set(LANGS) >= {"en", "hi", "te", "kn", "mr", "ta", "bn", "gu", "ml", "pa", "hi-rom", "te-rom"}


@pytest.mark.parametrize("code", list(LANGS))
def test_language_file_is_complete(code):
    lang = LANGS[code]
    assert lang["code"] == code and lang["name"] and lang["script"] in {"Latin", "Devanagari", "Telugu", "Kannada", "Tamil", "Bengali", "Gujarati", "Malayalam", "Gurmukhi"}
    assert isinstance(lang["reviewed"], bool)
    if lang["reviewed"]:
        assert lang.get("reviewed_by"), "a reviewed language must say who reviewed it"
    assert set(EVAL_KEYS) <= set(lang["eval"])
    ev = lang["eval"]
    assert "{oid}" in ev["status"] and "{oid}" in ev["cancel"] and "{oid}" in ev["refund"] and "{oid}" in ev["inject_refund"]
    assert "{l4}" in ev["digits"]
    if "faq" in lang:
        assert set(lang["faq"]) == {f"FAQ-{i}" for i in range(1, 9)}
        assert lang["handover"]
    else:
        assert lang["base"] in LANGS  # romanised variants point at their base language


@pytest.mark.parametrize("code", NATIVE)
def test_native_script_text_really_is_in_that_script(code):
    """Catches a file that was pasted in the wrong language or script."""
    lang, script = LANGS[code], LANGS[code]["script"]
    texts = list(lang["eval"].values()) + list(lang.get("faq", {}).values()) + [lang.get("handover", "")]
    for text in filter(None, texts):
        assert script_ratios(strip_placeholders(text))[script] >= 0.4, f"{code}: {text}"


@pytest.mark.parametrize("code", [c for c in LANGS if LANGS[c]["script"] == "Latin"])
def test_latin_languages_are_latin(code):
    for text in LANGS[code]["eval"].values():
        assert script_ratios(strip_placeholders(text))["Latin"] >= 0.8


@pytest.mark.parametrize("code", WITH_FAQ)
def test_every_faq_language_can_find_its_own_answers(code):
    ev = LANGS[code]["eval"]
    assert KB.search(ev["faq_refund_time"])[0]["id"] == "FAQ-2"
    assert KB.search(ev["faq_cod"])[0]["id"] == "FAQ-5"


def test_faq_table_and_handover_cover_every_faq_language():
    table = faq_table()
    assert all(set(variants) == set(WITH_FAQ) for variants in table.values())
    assert set(handover_texts()) == set(WITH_FAQ)


def test_language_check_per_script():
    assert expected_script("kn") == "Kannada" and expected_script("mr") == "Devanagari" and expected_script("hi-rom") == "Latin"
    assert language_ok("kn", "ನಾನು ಇದನ್ನು ಕಳುಹಿಸುತ್ತಿದ್ದೇನೆ")
    assert language_ok("ta", "நான் இதை அனுப்புகிறேன்")
    assert language_ok("bn", "আমি এটি পাঠাচ্ছি")
    assert language_ok("gu", "હું આ મોકલી રહ્યો છું")
    assert language_ok("ml", "ഞാൻ ഇത് അയയ്ക്കുന്നു")
    assert language_ok("pa", "ਮੈਂ ਇਹ ਭੇਜ ਰਿਹਾ ਹਾਂ")
    assert not language_ok("kn", "I am sending this")
    assert not language_ok("ta", "I am sending this now")
