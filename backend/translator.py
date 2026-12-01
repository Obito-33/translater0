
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
    Translate the following English speech into natural,
    simple, modern Tamil.
    Preserve the original meaning.
    Do not summarize.
    Return only the Tamil translation.

    English:
    {text}
    """

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            url,
            headers={"x-goog-api-key": api_key},
            json={
                "contents": [
                    {"parts": [{"text": prompt}]}
                ]
            }
        )

    response.raise_for_status()
    data = response.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]
