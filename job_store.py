# job_store.py
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

@dataclass
class JobRow:
    id: str
    source_url: str
    source_hash: str
    status: str
    progress: int
    run_dir: str
    audio_path: Optional[str]
    transcript_path: Optional[str]
    summary_path: Optional[str]
    error_code: Optional[str]
    error_message: Optional[str]
    created_at: str
    updated_at: str

class JobStore:
    def __init__(self, db_path: str = "jobs.db"):
        self.db_path = db_path
        self._init()

    def _conn(self):
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self):
        conn = self._conn()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    source_url TEXT NOT NULL,
                    source_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    run_dir TEXT NOT NULL,

                    audio_path TEXT,
                    transcript_path TEXT,
                    summary_path TEXT,

                    error_code TEXT,
                    error_message TEXT,

                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_source_hash ON jobs(source_hash)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON jobs(created_at)")
            conn.commit()
        finally:
            conn.close()

    def create_job(self, row: JobRow) -> None:
        conn = self._conn()
        try:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, source_url, source_hash, status, progress, run_dir,
                    audio_path, transcript_path, summary_path,
                    error_code, error_message, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row.id, row.source_url, row.source_hash, row.status, row.progress, row.run_dir,
                    row.audio_path, row.transcript_path, row.summary_path,
                    row.error_code, row.error_message, row.created_at, row.updated_at
                ),
            )
            conn.commit()
        finally:
            conn.close()

    def get_job(self, job_id: str) -> Optional[JobRow]:
        conn = self._conn()
        try:
            cur = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,))
            r = cur.fetchone()
            return JobRow(**dict(r)) if r else None
        finally:
            conn.close()

    def find_active_by_hash(self, source_hash: str) -> Optional[JobRow]:
        conn = self._conn()
        try:
            cur = conn.execute(
                """
                SELECT * FROM jobs
                WHERE source_hash = ?
                  AND status IN ('queued', 'running')
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (source_hash,),
            )
            r = cur.fetchone()
            return JobRow(**dict(r)) if r else None
        finally:
            conn.close()

    def list_jobs(self, limit: int = 20, status: Optional[str] = None) -> List[JobRow]:
        conn = self._conn()
        try:
            if status:
                cur = conn.execute(
                    "SELECT * FROM jobs WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                )
            else:
                cur = conn.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                )
            rows = cur.fetchall()
            return [JobRow(**dict(r)) for r in rows]
        finally:
            conn.close()

    def update_job(
        self,
        job_id: str,
        *,
        status: Optional[str] = None,
        progress: Optional[int] = None,
        audio_path: Optional[str] = None,
        transcript_path: Optional[str] = None,
        summary_path: Optional[str] = None,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        fields: Dict[str, Any] = {"updated_at": now_iso()}
        if status is not None: fields["status"] = status
        if progress is not None: fields["progress"] = int(progress)
        if audio_path is not None: fields["audio_path"] = audio_path
        if transcript_path is not None: fields["transcript_path"] = transcript_path
        if summary_path is not None: fields["summary_path"] = summary_path
        if error_code is not None: fields["error_code"] = error_code
        if error_message is not None: fields["error_message"] = error_message

        if len(fields) == 1:
            return

        sets = ", ".join([f"{k} = ?" for k in fields.keys()])
        values = list(fields.values()) + [job_id]

        conn = self._conn()
        try:
            conn.execute(f"UPDATE jobs SET {sets} WHERE id = ?", values)
            conn.commit()
        finally:
            conn.close()
