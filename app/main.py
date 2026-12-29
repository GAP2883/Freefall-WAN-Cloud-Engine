from __future__ import annotations

import os
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

VERSION = "0.2.0"
DATABASE_PATH = os.getenv("DATABASE_PATH", "./data/freefall.db")
API_KEY = os.getenv("API_KEY", "")
WORKER_KEY = os.getenv("WORKER_KEY", "")

ACTIVE_STATUSES = {"claimed", "running"}
CANCELLABLE_STATUSES = ACTIVE_STATUSES


app = FastAPI(
    title="Freefall WAN Cloud Engine API",
    version=VERSION,
    description="Authenticated job control plane for a user-authorized WAN 2.2 Colab worker.",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def db():
    path = Path(DATABASE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                phase TEXT NOT NULL DEFAULT '',
                prompt TEXT NOT NULL,
                negative_prompt TEXT NOT NULL DEFAULT '',
                image_path TEXT,
                seed INTEGER NOT NULL DEFAULT 42,
                frames INTEGER,
                steps INTEGER,
                progress_step INTEGER NOT NULL DEFAULT 0,
                progress_total INTEGER,
                worker_id TEXT,
                output_path TEXT,
                output_url TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        # Upgrade databases created by v0.1.0 without discarding existing jobs.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()}
        if "phase" not in columns:
            conn.execute("ALTER TABLE jobs ADD COLUMN phase TEXT NOT NULL DEFAULT ''")
            # Preserve the old phase-like status for inspection while restoring
            # a valid lifecycle status for jobs affected by the v0.1.0 bug.
            conn.execute("""
                UPDATE jobs
                SET phase=status, status='running'
                WHERE status NOT IN (
                    'queued','claimed','running','completed','failed',
                    'cancel_requested','cancelled'
                )
            """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_jobs_status_created
            ON jobs(status, created_at)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS workers (
                worker_id TEXT PRIMARY KEY,
                runtime TEXT NOT NULL DEFAULT '',
                gpu TEXT NOT NULL DEFAULT '',
                vram_gb REAL,
                status TEXT NOT NULL,
                last_seen TEXT NOT NULL
            )
        """)


@app.on_event("startup")
def startup() -> None:
    init_db()


def require_owner(x_api_key: str | None = Header(default=None)) -> None:
    if not API_KEY or not x_api_key or not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Invalid owner API key")


def require_worker(x_worker_key: str | None = Header(default=None)) -> None:
    if not WORKER_KEY or not x_worker_key or not secrets.compare_digest(x_worker_key, WORKER_KEY):
        raise HTTPException(status_code=401, detail="Invalid worker key")


class JobCreate(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    negative_prompt: str = Field(default="", max_length=4000)
    image_path: str | None = Field(default=None, max_length=1000)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    frames: int | None = Field(default=None, ge=5, le=241)
    steps: int | None = Field(default=None, ge=1, le=100)


class WorkerRegister(BaseModel):
    worker_id: str = Field(min_length=1, max_length=100)
    runtime: str = Field(default="Google Colab", max_length=100)
    gpu: str = Field(default="", max_length=200)
    vram_gb: float | None = Field(default=None, ge=0, le=512)


class ProgressUpdate(BaseModel):
    step: int = Field(ge=0)
    total: int = Field(ge=1)
    phase: str = Field(default="generating", min_length=1, max_length=80)


class JobComplete(BaseModel):
    output_path: str = Field(min_length=1, max_length=2000)
    output_url: str | None = Field(default=None, max_length=3000)


class JobFail(BaseModel):
    error: str = Field(min_length=1, max_length=4000)


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "online",
        "service": "freefall-wan-cloud-engine",
        "version": VERSION,
        "time": now_iso(),
    }


@app.post("/api/jobs", dependencies=[Depends(require_owner)])
def create_job(payload: JobCreate) -> dict[str, Any]:
    job_id = str(uuid.uuid4())
    stamp = now_iso()
    with db() as conn:
        conn.execute(
            """INSERT INTO jobs
               (id,status,phase,prompt,negative_prompt,image_path,seed,frames,steps,created_at,updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (job_id, "queued", "", payload.prompt, payload.negative_prompt, payload.image_path,
             payload.seed, payload.frames, payload.steps, stamp, stamp),
        )
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return row_to_dict(row)


@app.get("/api/jobs", dependencies=[Depends(require_owner)])
def list_jobs(limit: int = 50) -> dict[str, Any]:
    limit = max(1, min(limit, 200))
    with db() as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return {"jobs": [row_to_dict(row) for row in rows]}


@app.get("/api/jobs/{job_id}", dependencies=[Depends(require_owner)])
def get_job(job_id: str) -> dict[str, Any]:
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return row_to_dict(row)


@app.post("/api/jobs/{job_id}/cancel", dependencies=[Depends(require_owner)])
def cancel_job(job_id: str) -> dict[str, Any]:
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Job not found")
        if row["status"] == "queued":
            conn.execute(
                "UPDATE jobs SET status='cancelled',updated_at=? WHERE id=?",
                (now_iso(), job_id),
            )
        elif row["status"] in CANCELLABLE_STATUSES:
            conn.execute(
                "UPDATE jobs SET status='cancel_requested',updated_at=? WHERE id=?",
                (now_iso(), job_id),
            )
        else:
            raise HTTPException(status_code=409, detail=f"Cannot cancel job in state {row['status']}")
        updated = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return row_to_dict(updated)


@app.post("/api/worker/register", dependencies=[Depends(require_worker)])
def register_worker(payload: WorkerRegister) -> dict[str, Any]:
    stamp = now_iso()
    with db() as conn:
        conn.execute(
            """INSERT INTO workers(worker_id,runtime,gpu,vram_gb,status,last_seen)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(worker_id) DO UPDATE SET runtime=excluded.runtime,gpu=excluded.gpu,
               vram_gb=excluded.vram_gb,status='online',last_seen=excluded.last_seen""",
            (payload.worker_id, payload.runtime, payload.gpu, payload.vram_gb, "online", stamp),
        )
    return {"worker_id": payload.worker_id, "status": "online", "last_seen": stamp}


@app.post("/api/worker/claim", dependencies=[Depends(require_worker)])
def claim_job(payload: WorkerRegister) -> dict[str, Any]:
    stamp = now_iso()
    with db() as conn:
        conn.execute(
            """INSERT INTO workers(worker_id,runtime,gpu,vram_gb,status,last_seen)
               VALUES(?,?,?,?,?,?)
               ON CONFLICT(worker_id) DO UPDATE SET status='online',last_seen=excluded.last_seen""",
            (payload.worker_id, payload.runtime, payload.gpu, payload.vram_gb, "online", stamp),
        )
        row = conn.execute(
            "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1"
        ).fetchone()
        if row is None:
            return {"job": None}
        changed = conn.execute(
            """UPDATE jobs SET status='claimed',phase='claiming',worker_id=?,updated_at=?
               WHERE id=? AND status='queued'""",
            (payload.worker_id, stamp, row["id"]),
        ).rowcount
        if not changed:
            return {"job": None}
        claimed = conn.execute("SELECT * FROM jobs WHERE id=?", (row["id"],)).fetchone()
    return {"job": row_to_dict(claimed)}


@app.post("/api/worker/jobs/{job_id}/progress", dependencies=[Depends(require_worker)])
def report_progress(
    job_id: str,
    payload: ProgressUpdate,
    x_worker_id: str = Header(alias="X-Worker-ID"),
) -> dict[str, Any]:
    if payload.step > payload.total:
        raise HTTPException(status_code=422, detail="step cannot exceed total")
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Job not found")
        if row["worker_id"] != x_worker_id:
            raise HTTPException(status_code=403, detail="Job is assigned to another worker")
        if row["status"] == "cancel_requested":
            conn.execute(
                "UPDATE jobs SET status='cancelled',updated_at=? WHERE id=?",
                (now_iso(), job_id),
            )
            return {"job_id": job_id, "status": "cancelled", "cancel_requested": True}
        if row["status"] not in ACTIVE_STATUSES:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot report progress for job in state {row['status']}",
            )
        stamp = now_iso()
        conn.execute(
            """UPDATE jobs SET status='running',phase=?,progress_step=?,
               progress_total=?,updated_at=? WHERE id=?""",
            (payload.phase, payload.step, payload.total, stamp, job_id),
        )
    return {
        "job_id": job_id,
        "status": "running",
        "phase": payload.phase,
        "step": payload.step,
        "total": payload.total,
    }


@app.post("/api/worker/jobs/{job_id}/complete", dependencies=[Depends(require_worker)])
def complete_job(
    job_id: str,
    payload: JobComplete,
    x_worker_id: str = Header(alias="X-Worker-ID"),
) -> dict[str, Any]:
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Job not found")
        if row["worker_id"] != x_worker_id:
            raise HTTPException(status_code=403, detail="Job is assigned to another worker")
        if row["status"] == "cancel_requested":
            conn.execute(
                "UPDATE jobs SET status='cancelled',updated_at=? WHERE id=?",
                (now_iso(), job_id),
            )
            return {"job_id": job_id, "status": "cancelled"}
        if row["status"] not in ACTIVE_STATUSES:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot complete job in state {row['status']}",
            )
        conn.execute(
            """UPDATE jobs SET status='completed',phase='completed',
               progress_step=COALESCE(progress_total,progress_step),
               output_path=?,output_url=?,updated_at=? WHERE id=?""",
            (payload.output_path, payload.output_url, now_iso(), job_id),
        )
    return {"job_id": job_id, "status": "completed", "output_path": payload.output_path}


@app.post("/api/worker/jobs/{job_id}/fail", dependencies=[Depends(require_worker)])
def fail_job(
    job_id: str,
    payload: JobFail,
    x_worker_id: str = Header(alias="X-Worker-ID"),
) -> dict[str, Any]:
    with db() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Job not found")
        if row["worker_id"] != x_worker_id:
            raise HTTPException(status_code=403, detail="Job is assigned to another worker")
        if row["status"] == "cancel_requested":
            conn.execute(
                "UPDATE jobs SET status='cancelled',updated_at=? WHERE id=?",
                (now_iso(), job_id),
            )
            return {"job_id": job_id, "status": "cancelled"}
        if row["status"] not in ACTIVE_STATUSES:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot fail job in state {row['status']}",
            )
        conn.execute(
            "UPDATE jobs SET status='failed',phase='failed',error=?,updated_at=? WHERE id=?",
            (payload.error, now_iso(), job_id),
        )
    return {"job_id": job_id, "status": "failed"}


# Serve the mobile-first dashboard after API routes so /api/* remains routed to FastAPI.
DASHBOARD_DIR = Path(__file__).resolve().parent.parent / "public"
if DASHBOARD_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(DASHBOARD_DIR), html=True), name="dashboard")
