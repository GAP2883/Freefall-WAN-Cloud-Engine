# Freefall WAN Cloud Engine — Project Checkpoint

Date: 2026-12-29

## Verified working

- FastAPI backend health endpoint responds successfully on the Termux device at port `9090`.
- The dashboard is served from `/` and returned HTTP `200` on the local device.
- The dashboard opens through the active Cloudflare Quick Tunnel.
- The Colab WAN worker successfully registers with the backend and reports `status: online`.
- The worker polls for queued jobs while idle.
- Two real text-to-video jobs were claimed by the Colab worker, completed all 30 inference steps, and saved MP4 outputs in Google Drive:
  - Job `b59b49e0-1d80-4f5c-bd01-e95cb8767974` — 49 frames, 30 steps, seed 42; output `freefall_20261229_110400_b59b49e0.mp4` (253,106 bytes).
  - Job `3ef1ff22-43e7-4232-a612-eb6a3ec5af7b` — 49 frames, 30 steps, seed 42; output `freefall_20261229_111439_3ef1ff22.mp4` (247,233 bytes).

## Architecture

Browser dashboard → authenticated FastAPI job API on Termux → authenticated Colab worker polling/claiming jobs → WAN 2.2 inference → MP4 output saved in Google Drive.

## Remaining verification and improvements

- Confirm the generated MP4s can be played and retrieved through the dashboard (the Colab output confirms files were saved, not dashboard playback).
- The second job log shows model weights/checkpoint shards and pipeline components loading again, while downloads report 0.00B. This indicates the model files are cached but does not demonstrate pipeline reuse in GPU memory. Inspect and optimize the worker so the WAN pipeline is initialized once and reused across jobs, if compatible with the runtime and memory limits.
- Continue testing job failure, cancellation, and multiple queued jobs.

## Operating notes

- Keep the Termux FastAPI backend and Cloudflare tunnel running while the Colab worker is connected.
- Keep the Colab runtime and worker polling cell running to accept jobs.
- The tested conservative T4 profile is 49 frames and 30 steps.
- Flax deprecation and Hugging Face unauthenticated-rate-limit warnings appeared but did not prevent these two jobs from completing.
- Never commit `.env`, API keys, worker keys, tokens, or other credentials. Rotate any credential that has been exposed.
