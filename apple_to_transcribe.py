#!/usr/bin/env python3
import sys
import re
import json
import subprocess
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import requests
import feedparser

# ========= 設定 =========
OUT_AUDIO = Path("input_from_apple.mp3")
import sys
TRANSCRIBE_CMD = [sys.executable, "transcribe.py"]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36",
    "Accept": "application/rss+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.1",
}
TIMEOUT = 30
# ========================

def log(*a):
    print(*a, flush=True)

def parse_apple_url(url: str):
    """
    Apple Podcasts URL から podcast_id と episode_id を取り出す
    """
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    episode_id = qs.get("i", [None])[0]

    m = re.search(r"/id(\d+)", parsed.path)
    podcast_id = m.group(1) if m else None

    if not podcast_id:
        raise ValueError("podcast_id が取得できませんでした（/idXXXX が見つからない）")

    return podcast_id, episode_id

def itunes_lookup_feed(podcast_id: str) -> str:
    """
    iTunes Lookup API で feedUrl を取得
    """
    url = "https://itunes.apple.com/lookup"
    params = {"id": podcast_id}
    log("Lookup:", url, params)

    r = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    data = r.json()

    results = data.get("results", [])
    if not results:
        raise RuntimeError("Lookup結果が空です")

    feed_url = results[0].get("feedUrl")
    if not feed_url:
        raise RuntimeError("feedUrl が見つかりません")

    log("Feed URL:", feed_url)
    return feed_url

def pick_audio_from_rss(feed_url: str, episode_id: str | None):
    """
    RSS を UA 付きで取得 → feedparser で解析 → enclosure(audio) を取得
    """
    log("Fetching RSS:", feed_url)
    r = requests.get(feed_url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    r.raise_for_status()

    feed = feedparser.parse(r.content)
    if not feed.entries:
        raise RuntimeError("RSSにエピソードが見つかりませんでした")

    def audio_url(entry):
        # enclosure / links 両対応
        for link in entry.get("links", []):
            if link.get("rel") == "enclosure" and link.get("href"):
                return link["href"]
        for enc in entry.get("enclosures", []):
            if enc.get("href"):
                return enc["href"]
        return None

    # episode_id があればそれっぽいものを優先
    entries = feed.entries
    if episode_id:
        cand = []
        for e in feed.entries:
            blob = " ".join(map(str, [
                e.get("id", ""), e.get("guid", ""), e.get("link", ""), e.get("title", "")
            ]))
            if episode_id in blob:
                cand.append(e)
        if cand:
            entries = cand

    for e in entries:
        au = audio_url(e)
        if au:
            title = (e.get("title") or "episode").strip()
            return title, au

    raise RuntimeError("enclosure(audio) が見つかりませんでした")

def download_audio(url: str, out: Path):
    """
    ストリーミングで mp3 を保存
    """
    log("Downloading audio:", url)
    with requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        with out.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
    log("Saved:", out.resolve())

def run_transcribe(audio_path: Path):
    """
    transcribe.py に投げる
    """
    cmd = TRANSCRIBE_CMD + [str(audio_path)]
    log("Run:", " ".join(cmd))
    subprocess.run(cmd, check=True)

def main():
    if len(sys.argv) < 2:
        print("Usage: python apple_to_transcribe.py <Apple Podcasts URL>")
        sys.exit(1)

    apple_url = sys.argv[1]
    log("Apple URL:", apple_url)

    podcast_id, episode_id = parse_apple_url(apple_url)
    log("Parsed podcast_id:", podcast_id, "episode_id:", episode_id)

    feed_url = itunes_lookup_feed(podcast_id)
    title, audio_url = pick_audio_from_rss(feed_url, episode_id)

    log("Episode title:", title)
    download_audio(audio_url, OUT_AUDIO)

    run_transcribe(OUT_AUDIO)

if __name__ == "__main__":
    main()
