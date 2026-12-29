# Freefall WAN Cloud Engine

A mobile-first control plane for running the real WAN 2.2 TI2V-5B generation pipeline in a user-authorized Google Colab runtime, with Google Drive as media storage.

## Current status

- **Stage 1 API:** implemented and running locally on the phone (FastAPI, SQLite, separate owner/worker authentication).
- **Stage 2 Colab worker:** worker notebook created in Google Drive at `Colab Notebooks/Freefall_WAN_Cloud_Worker.ipynb`.
- **Real video generation:** the original WAN test notebook has successfully generated a T4 test clip. The new worker notebook has been saved and verified, but has not yet been run against the live phone API.
- **Dashboard:** not implemented yet.

## Architecture

- **Dashboard:** planned mobile-first browser UI for scripts, scene review, jobs, logs and video library.
- **API:** FastAPI control plane with authenticated job records and worker endpoints.
- **Colab worker:** user-started notebook polls the API, claims jobs, runs the tested WAN pipeline, and reports actual progress and output metadata.
- **Storage:** Google Drive for reference images and MP4 outputs; API stores job metadata.
- **Termux helper:** optional secure status/notification integration using allowlisted actions only. No unrestricted remote shell.

## Stage 1: API foundation

Implemented:
- health and service metadata endpoint
- API-key protected job creation, listing, lookup and cancellation
- separate worker-key protected worker registration, job claiming, progress and completion/failure reporting
- SQLite persistence
- job lifecycle states and actual step-based progress fields

## Stage 2: Colab worker

The worker notebook uses the existing tested model pipeline:
- Model: `Wan-AI/Wan2.2-TI2V-5B-Diffusers`
- Diffusers: `0.36.0`
- T4 profile: experimental 832×480, 49 frames, 30 steps
- Larger profile: 1280×704, 121 frames, 50 steps when GPU VRAM is at least 21 GB
- Saves verified MP4 files to `MyDrive/Freefall/videos`
- Reports real inference-step progress to the API
- Uses Colab Secrets named `FREEFALL_API_URL` and `FREEFALL_WORKER_KEY`; no credentials are embedded in the notebook

**Network requirement:** Colab cannot access the phone's `127.0.0.1`. Before running the worker, expose the phone API through a secured public HTTPS tunnel or reverse proxy. Do not expose the owner API key. The worker only needs the worker key. The notebook has not yet been end-to-end tested against a reachable public API.

## Run the API locally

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

The original test notebook has completed a real T4 run using 832×480, 49 frames and 30 steps. This is a short experimental profile, not a promise of production throughput or output quality. The worker notebook preserves its model, prompt-encoding, inference, VAE decode, blank-output validation and MP4 export stages.
