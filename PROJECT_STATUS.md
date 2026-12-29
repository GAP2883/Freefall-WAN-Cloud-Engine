# Freefall WAN Cloud Engine — Project Checkpoint

Date: 2026-12-29

## Verified working

- FastAPI backend health endpoint responds successfully on the Termux device at port `9090`.
- The dashboard is served from `/` and returned HTTP `200` on the local device.
- The dashboard opens through the active Cloudflare Quick Tunnel.
- The Colab WAN worker successfully registered with the backend and reported `status: online`.
- The worker polling loop is running and reports that no queued job is available while idle.

## Architecture

Browser dashboard → authenticated FastAPI job API on Termux → authenticated Colab worker polling/claiming jobs → WAN 2.2 inference → output MP4 storage.

## Not yet verified

- A complete dashboard-submitted job has not yet been confirmed through real WAN 2.2 inference.
- Successful MP4 creation, upload, and dashboard result display still need an end-to-end test.
- Model reuse between successive prompts has not yet been verified from the worker code/runtime.

## Operating notes

- Keep the Termux FastAPI backend and Cloudflare tunnel running while the Colab worker is connected.
- Keep the Colab runtime and worker polling cell running to accept jobs.
- The tested conservative T4 profile is 49 frames and 30 steps.
- Never commit `.env`, API keys, worker keys, tokens, or other credentials. Rotate any credential that has been exposed.
