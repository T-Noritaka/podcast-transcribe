from pathlib import Path
from openai import OpenAI

def transcribe_audio_file(audio_path: Path, language: str = "ja") -> str:
    client = OpenAI()
    with audio_path.open("rb") as f:
        r = client.audio.transcriptions.create(
            file=f,
            model="gpt-4o-mini-transcribe",  # 例。あなたの環境に合わせて変更OK
            language=language,
        )
    return r.text
