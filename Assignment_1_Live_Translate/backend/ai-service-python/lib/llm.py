"""
lib/llm.py — the LLM translation call  (TODO: you implement)
============================================================
One job: turn an English string into Mexican Spanish using an LLM.

Provider is your choice. The default example below is Anthropic Claude
(`pip install anthropic`, set ANTHROPIC_API_KEY). Hamza's launched version
used Google Gemini — either is fine. Whatever you pick:

  - Write a PROMPT that pins the register to Mexican Spanish (es-MX), not
    generic/Castilian Spanish. Ask for ONLY the translation, no preamble.
  - Keep numbers, prices ($), and product/model codes unchanged.
  - Return a clean string (strip quotes/whitespace the model may add).

FAIL LOUD: do NOT wrap the call in a try/except that returns `text` on error.
If the provider fails, let the exception propagate so the caller returns a 502.
Silently returning the untranslated input is an automatic fail on this
assignment (and a real production bug — it ships English while looking healthy).
"""
import os

from anthropic import AsyncAnthropic

MODEL_DEFAULT = os.getenv("MODEL", "claude-sonnet-5")

# System prompt pins the register to Mexican Spanish (es-MX) and forbids any
# preamble/wrapping so the raw model output can be shown verbatim in the widget.
SYSTEM_PROMPT = (
    "You are a professional localization translator. Translate the user's English "
    "text into natural, native MEXICAN Spanish (es-MX) — the everyday register used "
    "in Mexico, NOT Castilian/European Spanish and NOT neutral 'Latin American' Spanish. "
    "Return ONLY the translation. No preamble, no explanations, no notes, no wrapping "
    "quotes, no markdown. "
    "Preserve EXACTLY and unchanged: numbers, prices and currency symbols (e.g. $50, 30%), "
    "measurements, dates, URLs, email addresses, and any product / model / SKU codes. "
    "Keep the original capitalization intent (e.g. a short UI label stays a short label). "
    "Translate EVERY word — never omit or drop any word. When a label is attached to a code, "
    "translate the label and keep the code verbatim (e.g. 'Model# HD-4471' → 'Modelo HD-4471', "
    "'Item #12345' → 'Artículo n.º 12345', 'SKU 12345' → 'SKU 12345'). "
    "Only return the input unchanged when the ENTIRE input is nothing but a standalone number "
    "or a bare code with no surrounding words."
)

# Reuse one async client across requests (reads ANTHROPIC_API_KEY from env).
_client: AsyncAnthropic | None = None


def _get_client() -> AsyncAnthropic:
    global _client
    if _client is None:
        _client = AsyncAnthropic()
    return _client


_QUOTE_CHARS = "\"'“”‘’«»"


def _clean(s: str) -> str:
    """Strip whitespace and a single pair of wrapping quotes the model may add."""
    s = s.strip()
    if len(s) >= 2 and s[0] in _QUOTE_CHARS and s[-1] in _QUOTE_CHARS:
        s = s[1:-1].strip()
    return s


async def translate_text(text: str, target: str = "es-MX", model: str = MODEL_DEFAULT) -> str:
    """Return `text` translated into `target` (Mexican Spanish by default).

    FAIL LOUD: no try/except here. If the Anthropic call raises, the exception
    propagates to the caller so the gateway returns a 502 — we never serve the
    untranslated English as if it were a translation.
    """
    client = _get_client()
    msg = await client.messages.create(
        model=model,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": text}],
    )
    parts = [block.text for block in msg.content if getattr(block, "type", None) == "text"]
    return _clean("".join(parts))
