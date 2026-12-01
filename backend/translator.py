import asyncio
import os
import httpx


async def translate_to_tamil(text: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing")

    url = (
        "https://generativelanguage.googleapis.com/v1beta/"
        "models/gemini-3.5-flash-lite:generateContent"
    )
    prompt = f"""
Translate the following English speech into natural, simple, modern Tamil.
Preserve the original meaning. Do not summarize. Return only the Tamil translation.

English:
{text}
"""

    async with httpx.AsyncClient(timeout=60) as client:
        for attempt in range(4):
            try:
                response = await client.post(
                    url,
                    headers={"x-goog-api-key": api_key},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                if response.status_code == 429:
                    if attempt == 3:
                        raise RuntimeError(
                            "Gemini free quota/rate limit is exhausted. Wait for quota reset or add an available translation provider."
                        )
                    retry_after = response.headers.get("Retry-After")
                    try:
                        delay = max(2, min(60, int(float(retry_after)))) if retry_after else 5 * (2 ** attempt)
                    except ValueError:
                        delay = 5 * (2 ** attempt)
                    await asyncio.sleep(delay)
                    continue
                response.raise_for_status()
                data = response.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    raise RuntimeError("Gemini returned no translation candidate.")
                parts = candidates[0].get("content", {}).get("parts", [])
                result = "".join(part.get("text", "") for part in parts).strip()
                if not result:
                    raise RuntimeError("Gemini returned an empty Tamil translation.")
                return result
            except httpx.HTTPStatusError:
                raise
    raise RuntimeError("Tamil translation failed after retrying Gemini.")
