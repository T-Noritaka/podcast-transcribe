from pathlib import Path
import subprocess

def download_apple_podcasts_audio(url: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)

    # yt-dlp が拡張子を決めるので %(ext)s
    out_tpl = str(out_dir / "audio.%(ext)s")

    cmd = [
        "yt-dlp",
        "-x", "--audio-format", "mp3",
        "--no-playlist",
        "-o", out_tpl,
        url,
    ]

    subprocess.run(cmd, check=True)

    # 生成されたファイルを探す（audio.mp3 想定）
    candidates = sorted(out_dir.glob("audio.*"))
    if not candidates:
        raise RuntimeError("audio file was not created by yt-dlp")
    # mp3 を優先
    for p in candidates:
        if p.suffix.lower() == ".mp3":
            return p
    return candidates[0]
