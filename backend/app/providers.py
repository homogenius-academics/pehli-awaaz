"""Languages and the optional translation provider.

Speech-to-text is NOT done here: the constable and witnesses dictate with
Wispr Flow on the phone, which types cleaned-up text straight into the app's
text boxes (Hindi, Hinglish, English and 100+ other languages).

Translation of witness statements is OFF by default, so the app needs no
keys. Turn it on with TRANSLATE_PROVIDER=openai and OPENAI_API_KEY
(OPENAI_BASE_URL may point at any OpenAI-compatible server).
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from .config import get_settings

log = logging.getLogger("pehli_awaaz.providers")

LANGUAGES: dict[str, dict[str, str]] = {
    "hi": {"name": "Hindi", "tts": "hi-IN"},
    "hinglish": {"name": "Hinglish", "tts": "hi-IN"},
    "en": {"name": "English", "tts": "en-IN"},
    "bho": {"name": "Bhojpuri", "tts": "hi-IN"},
    "mr": {"name": "Marathi", "tts": "mr-IN"},
    "bn": {"name": "Bengali", "tts": "bn-IN"},
    "ta": {"name": "Tamil", "tts": "ta-IN"},
    "te": {"name": "Telugu", "tts": "te-IN"},
    "kn": {"name": "Kannada", "tts": "kn-IN"},
    "ml": {"name": "Malayalam", "tts": "ml-IN"},
    "gu": {"name": "Gujarati", "tts": "gu-IN"},
    "pa": {"name": "Punjabi", "tts": "pa-IN"},
    "or": {"name": "Odia", "tts": "or-IN"},
    "ur": {"name": "Urdu", "tts": "ur-IN"},
}

# Languages the IO can read without translation.
NO_TRANSLATION_NEEDED = {"hi", "hinglish", "en"}


def translate(text: str, source_lang: str, target_lang: str = "hi") -> dict[str, Any]:
    settings = get_settings()
    if not text.strip() or source_lang in NO_TRANSLATION_NEEDED or source_lang == target_lang:
        return {"text": None, "provider": "none", "message": None}
    if not settings.translate_active:
        return {"text": None, "provider": "none",
                "message": "Translation is off in this build; the witness's original words are kept."}
    source = LANGUAGES.get(source_lang, {}).get("name", source_lang)
    target = LANGUAGES.get(target_lang, {}).get("name", target_lang)
    try:
        resp = httpx.post(
            f"{settings.openai_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_translate_model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": "You translate witness statements for police records. "
                     "Translate faithfully, keep names, numbers and vehicle registration numbers exactly, "
                     "add nothing. Return only the translation."},
                    {"role": "user", "content": f"Translate from {source} to {target}:\n\n{text}"},
                ],
            },
            timeout=60,
        )
        resp.raise_for_status()
        out = resp.json()["choices"][0]["message"]["content"].strip()
        return {"text": out, "provider": "openai", "message": None}
    except Exception as exc:  # never block the witness flow
        log.warning("Translation failed: %s", exc)
        return {"text": None, "provider": "openai", "message": f"Translation failed ({exc.__class__.__name__})."}
