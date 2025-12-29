import json
import math
import subprocess
from pathlib import Path
from openai import OpenAI

client = OpenAI()

INPUT_AUDIO = "sample_long.mp3"   # ここを1時間音声に
CHUNK_SEC = 10 * 60               # 10分ごと
MODEL = "gpt-4o-transcribe"       # ←変更

OUT_DIR = Path("chunks")
OUT_DIR.mkdir(exist_ok=True)

def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)

def get_duration_sec(path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        path,
    ]
    out = subprocess.check_output(cmd).decode().strip()
    return float(out)

def make_chunk(input_audio: str, start_sec: int, dur_sec: int, out_path: Path) -> None:
    run([
        "ffmpeg", "-y",
        "-ss", str(start_sec),
        "-t", str(dur_sec),
        "-i", input_audio,
        "-ac", "1",
        "-ar", "16000",
        "-b:a", "64k",
        str(out_path),
    ])

def transcribe_text(path: Path) -> str:
    with path.open("rb") as f:
        res = client.audio.transcriptions.create(
            model=MODEL,
            file=f,
            language="ja",
        )
    return (res.text or "").strip()

def main():
    input_path = Path(INPUT_AUDIO)
    if not input_path.exists():
        raise FileNotFoundError(f"Input not found: {INPUT_AUDIO}")

    total_sec = get_duration_sec(INPUT_AUDIO)
    n = math.ceil(total_sec / CHUNK_SEC)

    merged_text_parts = []
    meta = {
        "input_audio": INPUT_AUDIO,
        "chunk_sec": CHUNK_SEC,
        "model": MODEL,
        "total_sec": total_sec,
        "chunks": [],
    }

    for i in range(n):
        start = i * CHUNK_SEC
        dur = min(CHUNK_SEC, int(math.ceil(total_sec - start)))
        chunk_path = OUT_DIR / f"chunk_{i:03d}.mp3"

        print(f"\n--- chunk {i+1}/{n}: start={start}s dur={dur}s ---")
        make_chunk(INPUT_AUDIO, start, dur, chunk_path)

        text = transcribe_text(chunk_path)
        if text:
            merged_text_parts.append(text)

        meta["chunks"].append({
            "index": i,
            "start_sec": start,
            "duration_sec": dur,
            "chunk_path": str(chunk_path),
            "text_len": len(text),
        })

    Path("transcript_full.txt").write_text("\n\n".join(merged_text_parts) + "\n", encoding="utf-8")
    Path("transcript_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n✅ Done")
    print(" - transcript_full.txt")
    print(" - transcript_meta.json")

if __name__ == "__main__":
    main()
