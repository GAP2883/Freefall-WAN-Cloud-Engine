# Freefall WAN Cloud Engine

A mobile-first control plane for running the real WAN 2.2 TI2V-5B generation pipeline in a user-authorized Google Colab runtime, with Google Drive as media storage.

## Stage 1 status

This repository starts with the backend foundation. It does not yet start Colab runtimes or generate videos. The existing tested notebook remains the generation reference and will be integrated in a later stage without replacing its working pipeline.

### Planned architecture

- **Dashboard:** mobile-first browser UI for scripts, scene review, jobs, logs and video library.
- **API:** FastAPI control plane with authenticated job records and worker endpoints.
- **Colab worker:** user-started notebook that registers, claims jobs, runs the existing WAN pipeline and reports real progress.
- **Storage:** Google Drive for reference images and MP4 outputs; API stores job metadata.
- **Termux helper:** optional secure status/notification integration using allowlisted actions only. No unrestricted remote shell.

## Stage 1: API foundation

Implemented:
- health and service metadata endpoint
- API-key protected job creation, listing, lookup and cancellation
- separate worker-key protected worker registration, job claiming, progress and completion/failure reporting
- SQLite persistence
- job lifecycle states and actual step-based progress fields

Not implemented yet:
- Colab notebook integration or automatic runtime startup
- WAN inference in the backend
- Drive OAuth or file upload
- dashboard frontend
- scene/script planning

## Run locally

Python 3.10+ recommended.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set strong API_KEY and WORKER_KEY values in .env
uvicorn app.main:app --host 0.0.0.0 --port 9090
```

The API listens on port 9090 by default. Keep it behind HTTPS/reverse-proxy when exposed publicly.

## API overview

- `GET /api/health` — health and version
- `POST /api/jobs` — create a job (owner API key)
- `GET /api/jobs` — list jobs (owner API key)
- `GET /api/jobs/{job_id}` — inspect a job (owner API key)
- `POST /api/jobs/{job_id}/cancel` — request cancellation (owner API key)
- `POST /api/worker/register` — register Colab worker (worker key)
- `POST /api/worker/claim` — claim next queued job (worker key)
- `POST /api/worker/jobs/{job_id}/progress` — report actual progress (worker key)
- `POST /api/worker/jobs/{job_id}/complete` — mark completed and attach output metadata (worker key)
- `POST /api/worker/jobs/{job_id}/fail` — report failure (worker key)

Authentication uses `X-API-Key` for owner routes and `X-Worker-Key` for worker routes. Configure distinct random secrets. Do not commit secrets.

## WAN baseline

The current test notebook uses `Wan-AI/Wan2.2-TI2V-5B-Diffusers`, Diffusers 0.36.0, and a low-memory experimental profile on a Tesla T4 (832×480, 49 frames, 30 steps). This is a short test profile, not a promise of production throughput or output quality. The notebook reports real inference steps; future worker integration must preserve this pipeline and its validation checks.
