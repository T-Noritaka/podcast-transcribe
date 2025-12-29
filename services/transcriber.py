from pathlib import Path
import subprocess
from openai import OpenAI

def _split_audio_ffmpeg(audio_path: Path, out_dir: Path, segment_sec: int = 1200) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_pattern = out_dir / "chunk_%03d.mp3"

    cmd = [
        "ffmpeg",
        "-y",
        "-i", str(audio_path),
        "-f", "segment",
        "-segment_time", str(segment_sec),
        "-reset_timestamps", "1",
        "-c", "copy",
        str(out_pattern),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    chunks = sorted(out_dir.glob("chunk_*.mp3"))
    if not chunks:
        raise RuntimeError("ffmpeg split produced no chunks")
    return chunks

def transcribe_audio_file(audio_path: Path, language: str = "ja", segment_sec: int = 1200) -> str:
    client = OpenAI()

    chunks_dir = audio_path.parent / "chunks"
    chunks = _split_audio_ffmpeg(audio_path, chunks_dir, segment_sec=segment_sec)

    texts: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        with chunk.open("rb") as f:
            r = client.audio.transcriptions.create(
                file=f,
                model="gpt-4o-mini-transcribe",
                language=language,
            )
        texts.append(f"[chunk {idx}/{len(chunks)}]\n{r.text}\n")

    return "\n".join(texts)
