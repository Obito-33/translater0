"""Resilient Gemini translation into natural spoken Tamil."""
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


async def translate_to_tamil(text: str) -> str:
    source = (text or "").strip()
    if not source:
        raise ValueError("No English text was supplied for translation.")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = f"""
Translate this English spoken dialogue into natural, simple, contemporary spoken Tamil.
Keep the meaning, emotion, names, and speaker intent. Do not summarize or add explanations.
Use conversational Tamil, not literary Tamil. Return only the Tamil dialogue.

English dialogue:
{source}
"""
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
