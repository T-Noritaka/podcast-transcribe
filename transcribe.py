import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI()

# ===== 設定 =====
MODEL = "gpt-4o-transcribe"
LANGUAGE = "ja"

# gpt-4o-transcribe の上限（エラー文より）：1400秒
MODEL_MAX_SECONDS = 1400

# 余裕を持って 10分（600秒）で分割
CHUNK_SEC = 10 * 60

# 再エンコード設定（安定・サイズ削減）
CHUNK_AR = "16000"
CHUNK_AC = "1"
CHUNK_BITRATE = "64k"

CHUNKS_DIR = Path("chunks")
CHUNKS_DIR.mkdir(exist_ok=True)
# =================


def run(cmd: List[str]) -> None:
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
    # 互換性・安定性優先で再エンコード（長尺でも 413 を避けやすい）
    run([
        "ffmpeg", "-y",
        "-ss", str(start_sec),
        "-t", str(dur_sec),
        "-i", input_audio,
        "-ac", CHUNK_AC,
        "-ar", CHUNK_AR,
        "-b:a", CHUNK_BITRATE,
        str(out_path),
    ])


def _call_transcribe_verbose_json(file_obj) -> Dict[str, Any]:
    """
    まず verbose_json を試す（segmentsを取りたい）
    モデル/SDK側で未対応なら例外になるので、呼び出し側でフォールバックする
    """
    res = client.audio.transcriptions.create(
        model=MODEL,
        file=file_obj,
        language=LANGUAGE,
        response_format="verbose_json",
    )
    return res.model_dump() if hasattr(res, "model_dump") else dict(res)


def _call_transcribe_text_only(file_obj) -> Dict[str, Any]:
    """
    verbose_json がダメな場合のフォールバック（textのみ）
    """
    res = client.audio.transcriptions.create(
        model=MODEL,
        file=file_obj,
        language=LANGUAGE,
    )
    return res.model_dump() if hasattr(res, "model_dump") else dict(res)


def transcribe_file(path: Path) -> Dict[str, Any]:
    with path.open("rb") as f:
        try:
            return _call_transcribe_verbose_json(f)
        except Exception:
            f.seek(0)
            return _call_transcribe_text_only(f)


def normalize_segments(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    返ってきた segments を dict list に正規化
    """
    segs = data.get("segments")
    if not segs:
        return []
    out = []
    for s in segs:
        if isinstance(s, dict):
            out.append(s)
        else:
            # pydantic object の可能性
            if hasattr(s, "model_dump"):
                out.append(s.model_dump())
            elif hasattr(s, "__dict__"):
                out.append(dict(s.__dict__))
            else:
                # 最後の手段
                out.append({"text": str(s)})
    return out


def offset_segments(segs: List[Dict[str, Any]], offset_sec: float) -> List[Dict[str, Any]]:
    out = []
    for s in segs:
        ss = s.copy()
        if "start" in ss:
            try:
                ss["start"] = float(ss["start"]) + offset_sec
            except Exception:
                pass
        if "end" in ss:
            try:
                ss["end"] = float(ss["end"]) + offset_sec
            except Exception:
                pass
        out.append(ss)
    return out


def resolve_output_paths(input_audio: Path, out_txt: Optional[Path], out_json: Optional[Path]) -> Tuple[Path, Path]:
    # 何も指定がなければ、入力音声と同じディレクトリに吐く
    base_dir = input_audio.parent if input_audio.parent != Path("") else Path(".")
    txt = out_txt if out_txt else (base_dir / "transcript_full.txt")
    js = out_json if out_json else (base_dir / "transcript_segments.json")
    return txt, js


def main():
    if len(sys.argv) < 2:
        print("使い方: python transcribe.py <audio_path> [out_txt] [out_segments_json]")
        sys.exit(1)

    input_audio = Path(sys.argv[1])
    if not input_audio.exists():
        raise FileNotFoundError(f"Audio not found: {input_audio}")

    out_txt = Path(sys.argv[2]) if len(sys.argv) >= 3 else None
    out_json = Path(sys.argv[3]) if len(sys.argv) >= 4 else None
    out_txt_path, out_json_path = resolve_output_paths(input_audio, out_txt, out_json)

    total_sec = get_duration_sec(str(input_audio))
    print(f"Audio seconds: {total_sec:.2f}")

    # 短尺（上限以内）ならそのまま
    if total_sec <= MODEL_MAX_SECONDS:
        print("Single-shot transcription...")
        data = transcribe_file(input_audio)
        text = (data.get("text") or "").strip()

        segs = normalize_segments(data)

        out_txt_path.write_text(text + "\n", encoding="utf-8")
        out_json_path.write_text(json.dumps(segs, ensure_ascii=False, indent=2), encoding="utf-8")

        print("✅ Done")
        print(" -", out_txt_path)
        print(" -", out_json_path)
        return

    # 長尺は分割
    n = math.ceil(total_sec / CHUNK_SEC)
    print(f"Chunking: {n} chunks (chunk_sec={CHUNK_SEC}, model_max={MODEL_MAX_SECONDS})")

    merged_text_parts: List[str] = []
    merged_segments: List[Dict[str, Any]] = []

    for i in range(n):
        start = i * CHUNK_SEC
        dur = min(CHUNK_SEC, int(math.ceil(total_sec - start)))
        chunk_path = CHUNKS_DIR / f"chunk_{i:03d}.mp3"

        print(f"\n--- chunk {i+1}/{n}: start={start}s dur={dur}s ---")
        make_chunk(str(input_audio), start, dur, chunk_path)

        data = transcribe_file(chunk_path)

        text = (data.get("text") or "").strip()
        if text:
            merged_text_parts.append(text)

        segs = normalize_segments(data)
        if segs:
            merged_segments.extend(offset_segments(segs, float(start)))

    out_txt_path.write_text("\n\n".join(merged_text_parts).strip() + "\n", encoding="utf-8")
    out_json_path.write_text(json.dumps(merged_segments, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n✅ Done")
    print(" -", out_txt_path)
    print(" -", out_json_path)


if __name__ == "__main__":
    main()
