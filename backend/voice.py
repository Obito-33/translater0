import edge_tts
import asyncio
import os

VOICE = "ta-IN-ValluvarNeural"

async def generate_tamil_voice(text, output_file):
    communicate = edge_tts.Communicate(
        text=text,
        voice=VOICE,
        rate="-10%",
        pitch="+0Hz"
    )

    await communicate.save(output_file)

def create_voice(text, output_file):
    asyncio.run(generate_tamil_voice(text, output_file))
    return output_file
