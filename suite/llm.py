"""Optional BYO LLM enrichment (OpenAI, Anthropic, OpenRouter, or local Ollama).

100% optional — the entire SEO Suite works deterministically without any AI key.
Uses Python stdlib urllib only (zero pip packages).
"""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def generate_ai_brief(provider: str, api_key: str, model: str, site: str, group: dict, base_brief: dict) -> dict:
    """Call the user's chosen LLM provider to upgrade a deterministic brief with bespoke SEO copy strategy."""
    provider = (provider or "openai").strip().lower()
    api_key = (api_key or "").strip()
    model = (model or "").strip()

    prompt = (
        f"You are an elite SEO strategist advising the owner of {site}.\n"
        f"Review this verified keyword gap cluster and produce a crisp, zero-fluff execution brief in Markdown:\n"
        f"1. Verdict (Build now / Title tweak / Skip — and why in 2 lines)\n"
        f"2. 3 high-CTR <title> tag options (<=60 chars each) + best <h1>\n"
        f"3. Exact page outline (H2s + what specific proof/products/tables to put in each section so it beats the listed rivals)\n"
        f"4. 5 natural FAQ questions & concise answers\n"
        f"5. First 120 words of above-the-fold intro copy ready to ship.\n\n"
        f"DATA:\n{base_brief.get('agent_prompt', '')}"
    )

    if provider == "anthropic":
        if not api_key:
            raise ValueError("Enter your Anthropic API key.")
        use_model = model or "claude-sonnet-4-5"
        req = Request(
            "https://api.anthropic.com/v1/messages",
            data=json.dumps({
                "model": use_model,
                "max_tokens": 1200,
                "messages": [{"role": "user", "content": prompt}],
            }).encode("utf-8"),
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            method="POST",
        )
        data = _send_json(req, "Anthropic")
        blocks = data.get("content") or []
        text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
        return {"provider": provider, "model": use_model, "markdown": text}

    if provider == "ollama":
        use_model = model or "llama3.1"
        req = Request(
            "http://127.0.0.1:11434/api/chat",
            data=json.dumps({
                "model": use_model,
                "stream": False,
                "messages": [{"role": "user", "content": prompt}],
            }).encode("utf-8"),
            headers={"content-type": "application/json"},
            method="POST",
        )
        data = _send_json(req, "Ollama (localhost:11434)")
        text = ((data.get("message") or {}).get("content") or "").strip()
        return {"provider": provider, "model": use_model, "markdown": text}

    # OpenAI / OpenRouter (OpenAI-compatible chat completions)
    if not api_key:
        raise ValueError(f"Enter your {provider.title()} API key.")
    if provider == "openrouter":
        url = "https://openrouter.ai/api/v1/chat/completions"
        use_model = model or "anthropic/claude-sonnet-4.5"
    else:
        url = "https://api.openai.com/v1/chat/completions"
        use_model = model or "gpt-4.1-mini"

    req = Request(
        url,
        data=json.dumps({
            "model": use_model,
            "temperature": 0.4,
            "max_tokens": 1200,
            "messages": [{"role": "user", "content": prompt}],
        }).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    data = _send_json(req, provider.title())
    choices = data.get("choices") or [{}]
    text = ((choices[0].get("message") or {}).get("content") or "").strip()
    return {"provider": provider, "model": use_model, "markdown": text}


def _send_json(req: Request, label: str) -> dict:
    try:
        with urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="ignore")[:240]
        except Exception:
            pass
        raise ValueError(f"{label} HTTP {exc.code}: {body or 'Check your API key and model name.'}") from None
    except URLError:
        raise ValueError(f"Could not connect to {label}. Check your network or local Ollama server.") from None
