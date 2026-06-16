# Gym AI Coach

API-first personal fitness tracker with a minimal web chat. It stores meals, workouts, calories/macros, steps, sleep, weight, goals, AI proposals, and future import sources such as Garmin or Android Health Connect.

## Local Setup

### Docker

```bash
cp .env.example .env
docker compose up --build
```

Open `http://127.0.0.1:8000` for the chat UI.

### Host Python

```bash
cp .env.example .env
docker compose up -d postgres
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If your Python install has no `pip` or `venv`, install the distro packages first, for example `sudo apt install python3-pip python3.12-venv`.

## AI Providers

The default `LLM_PROVIDER=mock` works offline and returns structured proposals from simple text heuristics.

For an OpenAI-compatible local or hosted server, set:

```env
LLM_PROVIDER=openai-compatible
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=replace-with-your-key
LLM_MODEL=openai/gpt-oss-20b
VISION_MODEL=your-vision-model
```

For local OpenAI-compatible servers such as Ollama, LM Studio, or llama.cpp, use their local `/v1` base URL instead.

The app keeps text and vision behind provider interfaces, so Ollama, LM Studio, llama.cpp servers, or hosted free tiers can be added without changing the API.

## API Highlights

- `POST /chat/messages`: send chat text and receive assistant text plus pending structured proposals.
- `POST /meals/photo`: upload a food photo with optional notes and receive a pending nutrition proposal.
- `GET /ai/proposals`: list pending proposals.
- `POST /ai/proposals/{id}/accept`: persist a pending proposal into final tables.
- `POST /ai/proposals/{id}/reject`: reject a pending proposal.
- `GET /coach/today`: get today's strength/hypertrophy recommendation.
- CRUD-ish endpoints exist for goals, meals, workout sessions, weight, daily metrics, and sleep.

## Garmin

Garmin is intentionally modeled as a future import connector, not a hard dependency. Records store their source, and import metadata can later support Garmin export/import or an Android Health Connect mobile bridge.
