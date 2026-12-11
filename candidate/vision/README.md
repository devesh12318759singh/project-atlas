# Level 3 Workspace — Live Prompt-Driven Object Segmentation & Localization

This directory contains the Level 3 vision pipeline for PROJECT ATLAS.

## Overview

Level 3 is an **independent Computer Vision task** — no local validator is required.
It is evaluated live with an unseen video or frame stream, a plain-English object
description, and an evaluator-supplied VLM/LLM API key.

The pipeline is placed entirely under `candidate/vision/` and does **not**
modify `packages/` or tie into `SimulationEngine`.

## Directory Layout

```
candidate/vision/
├── README.md              ← This file (install & run commands)
├── grounder.py            ← Pluggable VLM/LLM grounding adapter
├── segmenter_tracker.py   ← Fast mask tracker + morphological cleaning
├── runner.py              ← CLI entry point (--prompt, --video, --live)
├── .env.example           ← Environment variable template
├── out/                   ← Sample outputs (tracks.jsonl, annotated.mp4)
└── test_and_benchmark.py  ← Unit tests + FPS benchmark
````

## Quick Start

### 1. Install dependencies

```bash
pip install opencv-python numpy
```

### 2. Set up environment variables

Copy `.env.example` and fill in your VLM/LLM credentials:

```bash
cp .env.example .env
# Edit .env with your API key and model
export VISION_API_URL="https://api.openai.com/v1"
export VISION_API_KEY="sk-2pyour..."
export VISION_MODEL="gpt-4o-mini"
```

### 3. Run with a prompt

```bash
# With a sample video:
python -m candidate.vision.runner --prompt "the red ball" --video data/sample.mp4

# With live camera:
python -m candidate.vision.runner --prompt "the red ball" --live 0

# In mock mode (no API key needed):
python -m candidate.vision.runner --prompt "the red ball" --mock
```

### 4. Output files

- `out/tracks.jsonl` — Per-frame results with centroid, bounding box, orientation, status, FPS
- `out/annotated.mp4` — Video overlay with mask, centroid, orientation arrow, status badge, FPS counter

## Architecture

The pipeline is **modular** and **decoupled**:

1. **Grounder** (`grounder.py`) — Async plain-English → object class grounding.
   - Configurable via `VISION_API_URL`, `VISION_API_KEY`, `VISION_MODEL` env vars
   - Mock mode available for development/benchmarking without API keys
   - Runs asynchronously — does not block the frame processing loop

2. **Segmenter-Tracker** (`segmenter_tracker.py`) — High-FPS local segmentation
   - Mask propagation across frames
   - Morphological cleaning (opening + closing)
   - Largest connected component extraction
   - Jitter filtering (rejects impossible frame-to-frame teleports)
   - Status: `TRACKING` / `REACQUIRING` / `LOST`
   - Spatial geometry: centroid, bounding box, oriented bounding box, area

3. **Runner** (`runner.py`) — CLI entry point
   - Accepts `--prompt "description"` with `--video` or `--live` mode
   - Processes frames and writes `out/tracks.jsonl` + `out/annotated.mp4`
   - Produces FPS benchmark statistics

## Output Format (`tracks.jsonl`)

One JSON object per sampled frame:

```json
{
  "frame_idx": 0,
  "timestamp_ms": 0.0,
  "status": "TRACKING",
  "centroid_px": [320, 240],
  "centroid_norm": [0.5, 0.5],
  "bbox": [300, 200, 80, 80],
  "orientation_deg": 15.2,
  "area_px": 6400,
  "area_pct": 5.2,
  "fps_instant": 24.5
}
```

## FPS Benchmark

The pipeline is designed to sustain **≥15 FPS on CPU** at 640×480 resolution.
Include a benchmark report in your demo:

```
Average FPS: 23.7
P95 frame latency: 38ms
```

## Development & Debug

- Run in mock mode (`--mock`) to develop and benchmark without API keys
- Use `--video` with a short clip to test end-to-end processing
- Run `python -m candidate.vision.runner --prompt "description" --mock` for quick tests
- Check `out/tracks.jsonl` for per-frame results
- Check `out/annotated.mp4` for the visual overlay

## Demo Preparation

Before your live evaluation demo:

1. Run `python -m candidate.vision.runner --prompt "the red ball" --mock` to verify the pipeline runs
2. Verify `out/tracks.jsonl` has valid per-frame results
3. Verify `out/annotated.mp4` plays correctly with overlay
4. Run the FPS benchmark and report results
5. Be ready to plug in your API key and provide a live frame stream or video file
