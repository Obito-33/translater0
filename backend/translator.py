"""Translation adapter: Groq first when configured, with Gemini fallback."""
from __future__ import annotations

import asyncio
import os
import random
import httpx


def _retry_delay(response: httpx.Response | None, attempt: int) -> float:
    if response is not None:
        value = response.headers.get("Retry-After")
        if value:
            try:
                return max(2.0, min(90.0, float(value)))
            except ValueError:
                pass
    return min(60.0, 3.0 * (2 ** attempt)) + random.uniform(0.0, 1.0)


def _translation_prompt(source: str) -> str:
    return f"""
Translate this English spoken dialogue into natural, simple, contemporary spoken Tamil.
Keep the meaning, emotion, names, and speaker intent. Do not summarize or add explanations.
Use conversational Tamil, not literary Tamil. Preserve sentence order and dialogue intent.
Return only the Tamil dialogue in Tamil script.

English dialogue:
{source}
"""


async def _translate_with_groq(source: str, api_key: str) -> str:
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are an expert English-to-Tamil dialogue translator. Output only natural spoken Tamil."},
            {"role": "user", "content": _translation_prompt(source)},
        ],
        "temperature": 0.2,
        "max_completion_tokens": 2048,
    }
    timeout = httpx.Timeout(connect=20.0, read=120.0, write=30.0, pool=20.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        last_error = None
        for attempt in range(6):
            response = None
            try:
                response = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json=payload,
                )
                if response.status_code in {408, 429, 500, 502, 503, 504}:
                    if attempt == 5:
                        response.raise_for_status()
                    await asyncio.sleep(_retry_delay(response, attempt))
                    continue
                response.raise_for_status()
                data = response.json()
                choices = data.get("choices") or []
                result = choices[0].get("message", {}).get("content", "") if choices else ""
                result = (result or "").strip()
                if not result:
                    raise RuntimeError("Groq returned an empty Tamil translation.")
                return result
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt == 5:
                    break
                await asyncio.sleep(_retry_delay(response, attempt))
        raise RuntimeError(
            f"Groq translation failed after retries: {last_error or 'provider unavailable'}"
        )


async def _translate_with_gemini(source: str, api_key: str) -> str:
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = _translation_prompt(source)
    timeout = httpx.Timeout(connect=20.0, read=120.0, write=30.0, pool=20.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        last_error = None
        for attempt in range(6):
            response = None
            try:
                response = await client.post(
                    url, headers={"x-goog-api-key": api_key},
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"temperature": 0.2}},
                )
                if response.status_code in {429, 500, 502, 503, 504}:
                    if attempt == 5:
                        response.raise_for_status()
                    await asyncio.sleep(_retry_delay(response, attempt))
                    continue
                response.raise_for_status()
                data = response.json()
                candidates = data.get("candidates") or []
                parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
                result = "".join(part.get("text", "") for part in parts).strip()
                if not result:
                    raise RuntimeError("Gemini returned an empty Tamil translation.")
                return result
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt == 5:
                    break
                await asyncio.sleep(_retry_delay(response, attempt))
        raise RuntimeError(
            f"Gemini translation failed after retries: {last_error or 'provider unavailable'}"
        )


async def translate_to_tamil(text: str) -> str:
    source = (text or "").strip()
    if not source:
        raise ValueError("No English text was supplied for translation.")

    # Automatic mode keeps the live service working until the Groq key is added.
    provider = os.getenv("TRANSLATION_PROVIDER", "auto").strip().lower()
    groq_key = os.getenv("GROQ_API_KEY")
    gemini_key = os.getenv("GEMINI_API_KEY")

    if provider in {"groq", "auto"} and groq_key:
        try:
            return await _translate_with_groq(source, groq_key)
        except Exception as groq_error:
            if provider != "auto" or not gemini_key:
                raise
            print(f"Groq translation failed; trying Gemini fallback: {groq_error}")
    if provider == "groq" and not groq_key:
        raise RuntimeError("GROQ_API_KEY is missing. Add it to the Render environment.")
    if provider in {"gemini", "auto"} and gemini_key:
        return await _translate_with_gemini(source, gemini_key)
    if provider == "auto":
        raise RuntimeError("Add GROQ_API_KEY to Render to enable Groq, or configure GEMINI_API_KEY.")
    if provider == "gemini":
        raise RuntimeError("GEMINI_API_KEY is missing.")
    raise RuntimeError("TRANSLATION_PROVIDER must be 'auto', 'groq', or 'gemini'.")
