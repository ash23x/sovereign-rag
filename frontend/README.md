# JARVIS Shell — Frontend

Bentley-edition frontend for the JARVIS V2 Research Intelligence System.

## Quick Start (Dev Mode)

```bash
# 1. Start the API backend (in one terminal)
cd /path/to/jarvis
uvicorn jarvis.api:app --host 0.0.0.0 --port 8500

# 2. Start the frontend (in another terminal)
cd /path/to/jarvis/frontend
npm install
npm run dev
```

Open http://localhost:3000 — Vite proxies `/api/*` to the backend.

## Docker Deployment

```bash
cd /path/to/jarvis
docker compose up --build -d
```

- Frontend: http://localhost:8080
- API: http://localhost:8500
- nginx proxies `/api/*` to the backend container

## Architecture

```
┌─────────────────────────┐     ┌──────────────────────┐
│   jarvis-shell (:8080)  │────▶│  jarvis-api (:8500)  │
│   nginx + React SPA     │/api │  FastAPI + ChromaDB   │
└─────────────────────────┘     └──────────┬───────────┘
                                           │
                                ┌──────────▼───────────┐
                                │  Ollama (:11434)     │
                                │  Nomic + Qwen3-30B   │
                                └──────────────────────┘
```

## Stack

- React 18 + Vite 6
- Playfair Display / Inter / JetBrains Mono
- Multi-stage Docker build (node:20 → nginx:alpine)
- Zero runtime dependencies beyond React

## Design

Dark luxury aesthetic — charcoal (#0a0a0c) with gold (#c9a84c) accents.
Ambient radial gradient field. Typewriter effect on chat responses.
Similarity scoring visualisation. Expandable paper cards with abstracts.
