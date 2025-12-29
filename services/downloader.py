import sys
import subprocess
from pathlib import Path

def download_apple_podcasts_audio(url: str, out_tpl: Path) -> Path:
    out_tpl = Path(out_tpl)
    out_tpl.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable, "-m", "yt_dlp",
        "-x", "--audio-format", "mp3",
        "--no-playlist",
        "-o", str(out_tpl),
        url,
    ]

    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(
            "yt-dlp failed\n"
            f"cmd: {cmd}\n"
            f"stdout:\n{p.stdout}\n"
            f"stderr:\n{p.stderr}\n"
        )

    # audio.%(ext)s -> audio.mp3 を返す
    return out_tpl.with_suffix(".mp3")
