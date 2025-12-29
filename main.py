from dotenv import load_dotenv
load_dotenv()

import os
import json
import hashlib
from uuid import uuid4
from datetime import datetime
from pathlib import Path
from typing import Optional, Any

from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import PlainTextResponse, FileResponse
from pydantic import BaseModel

from services.downloader import download_apple_podcasts_audio
from services.transcriber import transcribe_audio_file
from services.summarizer import summarize_transcript

app = FastAPI()

RUNS_DIR = Path("runs")
RUNS_DIR.mkdir(exist_ok=True)

INDEX_PATH = RUNS_DIR / "index.json"


class CreateJobRequest(BaseModel):
    url: str


def now_iso() -> str:
    return datetime.utcnow().isoformat()


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()


def job_dir(job_id: str) -> Path:
    d = RUNS_DIR / job_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def job_path(job_id: str) -> Path:
    return job_dir(job_id) / "job.json"


def save_job(job: dict) -> None:
    job_path(job["job_id"]).write_text(
        json.dumps(job, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_job(job_id: str) -> Optional[dict]:
    p = RUNS_DIR / job_id / "job.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def load_index() -> dict:
    if not INDEX_PATH.exists():
        return {}
    return json.loads(INDEX_PATH.read_text(encoding="utf-8"))


def save_index(index: dict) -> None:
    INDEX_PATH.write_text(
        json.dumps(index, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def job_links(job_id: str) -> dict:
    return {
        "self": f"/jobs/{job_id}",
        "files": f"/jobs/{job_id}/files",
        "audio": f"/jobs/{job_id}/audio",
        "transcript": f"/jobs/{job_id}/transcript",
        "summary": f"/jobs/{job_id}/summary",
    }


def file_meta(p: Path) -> Optional[dict]:
    if not p.exists():
        return None
    st = p.stat()
    return {
        "size_bytes": st.st_size,
        "mtime_epoch": int(st.st_mtime),
        "path": str(p),
    }


def list_job_ids() -> list[str]:
    ids: list[str] = []
    for p in RUNS_DIR.iterdir():
        if p.is_dir() and (p / "job.json").exists():
            ids.append(p.name)
    return ids


def safe_get(job: dict, key: str, default: Any = None) -> Any:
    return job.get(key, default)


@app.get("/")
def hello():
    return {"message": "FastAPI is running"}


def run_job(job_id: str, url: str):
    job = load_job(job_id)
    if not job:
        return

    try:
        job["status"] = "running"
        job["started_at"] = now_iso()
        job["progress"] = 5
        save_job(job)

        d = job_dir(job_id)

        job["progress"] = 10
        save_job(job)

        # ここが今回の本題：ディレクトリではなく「ファイル名テンプレ」を渡す
        out_tpl = d / "audio.%(ext)s"
        audio_path = download_apple_podcasts_audio(url, out_tpl)

        job["progress"] = 40
        job["result"] = {"audio_file": str(audio_path)}
        save_job(job)

        transcript = transcribe_audio_file(audio_path, language="ja")
        (d / "transcript.txt").write_text(transcript, encoding="utf-8")

        job["progress"] = 70
        job["result"]["transcript_file"] = str(d / "transcript.txt")
        save_job(job)

        summary = summarize_transcript(transcript)
        (d / "summary.md").write_text(summary, encoding="utf-8")

        job["status"] = "done"
        job["progress"] = 100
        job["finished_at"] = now_iso()
        job["result"]["summary_file"] = str(d / "summary.md")
        save_job(job)

    except Exception as e:
        job["status"] = "error"
        job["error"] = str(e)
        job["finished_at"] = now_iso()
        save_job(job)


@app.post("/jobs")
def create_job(req: CreateJobRequest, background_tasks: BackgroundTasks):
    if not os.getenv("OPENAI_API_KEY"):
        raise HTTPException(
            status_code=500,
            detail="OPENAI_API_KEY is not set. Put it in .env and restart uvicorn.",
        )

    h = url_hash(req.url)
    index = load_index()

    existing_id = index.get(h)
    if existing_id:
        existing = load_job(existing_id)
        if existing:
            existing["links"] = job_links(existing_id)
            return existing

    job_id = str(uuid4())
    job = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "input_url": req.url,
        "source_hash": h,
        "created_at": now_iso(),
    }
    save_job(job)

    index[h] = job_id
    save_index(index)

    background_tasks.add_task(run_job, job_id, req.url)

    job["links"] = job_links(job_id)
    return job


@app.get("/jobs")
def get_jobs(limit: int = 20, status: Optional[str] = None):
    limit = max(1, min(limit, 200))

    items = []
    for job_id in list_job_ids():
        job = load_job(job_id)
        if not job:
            continue
        if status and job.get("status") != status:
            continue
        items.append(job)

    items.sort(key=lambda j: j.get("created_at", ""), reverse=True)
    items = items[:limit]

    for j in items:
        j["links"] = job_links(j["job_id"])

    return {"items": items}


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = load_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    job["links"] = job_links(job_id)
    return job


@app.get("/jobs/{job_id}/files")
def get_job_files(job_id: str):
    job = load_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")

    d = job_dir(job_id)
    audio_p = d / "audio.mp3"
    transcript_p = d / "transcript.txt"
    summary_p = d / "summary.md"

    return {
        "job_id": job_id,
        "files": {
            "audio": {"meta": file_meta(audio_p), "url": job_links(job_id)["audio"]},
            "transcript": {"meta": file_meta(transcript_p), "url": job_links(job_id)["transcript"]},
            "summary": {"meta": file_meta(summary_p), "url": job_links(job_id)["summary"]},
        },
    }


@app.get("/jobs/{job_id}/transcript")
def get_transcript(job_id: str):
    job = load_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")

    p = job_dir(job_id) / "transcript.txt"
    if not p.exists():
        raise HTTPException(status_code=404, detail="transcript not ready")
    return PlainTextResponse(p.read_text(encoding="utf-8"))


@app.get("/jobs/{job_id}/summary")
def get_summary(job_id: str):
    job = load_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")

    p = job_dir(job_id) / "summary.md"
    if not p.exists():
        raise HTTPException(status_code=404, detail="summary not ready")
    return PlainTextResponse(p.read_text(encoding="utf-8"))


@app.get("/jobs/{job_id}/audio")
def get_audio(job_id: str):
    job = load_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")

    p = job_dir(job_id) / "audio.mp3"
    if not p.exists():
        raise HTTPException(status_code=404, detail="audio not ready")
    return FileResponse(str(p), media_type="audio/mpeg", filename="audio.mp3")
