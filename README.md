# VaaniDesk: real-time AI call support

**Live demo:** https://vaanidesk-6tb2.onrender.com (free hosting: the first load after idle takes ~50 s to wake up)

VaaniDesk is a contact-centre platform that listens to every support call as it happens and gives the agent, the supervisor and the QA team what they need in real time:

- **Live transcription** in the browser (Web Speech API, 9 Indian and English locales), with server-side Whisper (Groq) and Sarvam AI `saaras:v3` for recorded audio in Indian languages.
- **Per-utterance AI analysis** streamed over WebSockets: PII redaction, sentiment, intent and escalation risk.
- **Agent assist**: next-best-action coaching and knowledge-base suggestions that update after every sentence.
- **Automatic QA scoring** of 100% of calls against a weighted 17-criterion scorecard. Every criterion cites the transcript line that justified it.
- **Supervisor live monitor**: every active call sorted by risk, escalation alerts, listen-in, and a callback queue.
- **Customer self-service assistant** that answers from the knowledge base, detects frustration and hands off to a human callback.
- **Searchable call history, post-call summaries and analytics**: agent leaderboard, coaching focus, criterion pass rates and intent and sentiment trends.

It merges two earlier projects into one product: a customer-support chat and voice front end, and **CallIQ**, a call-quality analyser with a weighted, explainable QA framework.

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    A[Agent console<br/>mic captions]
    S[Supervisor monitor]
    C[Customer self-service]
  end
  A <-->|/ws/calls/:id| API
  S <-->|/ws/supervisor| API
  C -->|REST| API
  subgraph API[FastAPI service]
    P[Pipeline<br/>PII → sentiment → intent → risk<br/>→ live QA → coaching + KB retrieval]
    H[WebSocket hub<br/>call + supervisor channels]
    F[Post-call: QA scorecard,<br/>resolution, summary]
  end
  API --> DB[(PostgreSQL / Neon)]
  API -. optional .-> G[Groq: Llama 3.3 + Whisper]
  API -. optional .-> V[Sarvam AI STT]
```

One utterance takes this path through the system:

1. The browser captures speech and finalises a segment, then sends `{"type":"utterance","speaker":"customer","text":...}` on the call's WebSocket.
2. `LiveCall.add` redacts PII (Luhn-checked cards, Aadhaar, PAN, phone, e-mail, UPI, OTPs) before anything is stored or broadcast.
3. Sentiment is scored by VADER with a support-domain and Hinglish lexicon plus multi-word complaint cues ("been down", "third time", "nahi aaya").
4. Intent comes from a TF-IDF (word 1-2 grams + char 2-5 grams) → logistic-regression classifier with 10 classes. Call-level intent is a confidence-weighted vote across turns.
5. Escalation risk is scored from mood, trajectory, escalation phrases and shouting. Crossing 70 fires a supervisor alert.
6. A live QA scorecard, coaching rules and TF-IDF knowledge retrieval run on the transcript so far.
7. The utterance and the insights fan out to everyone on the call channel. A compact update goes to the supervisor channel.

When the call ends, the full scorecard runs. VaaniDesk then decides whether the call was resolved or escalated, and writes the summary and action items, using an LLM when configured and an extractive method otherwise.

## The AI, and how it is measured

| Component | Approach | Measured |
|---|---|---|
| Intent (10 classes) | TF-IDF word+char n-grams, logistic regression, trained at start-up | 95% on a hand-written held-out set; 64% grouped 5-fold CV on *unseen seed phrasings* (the harder number) |
| Sentiment | VADER + domain/Hinglish lexicon + phrase cues | direction tests incl. Hinglish (`bakwas service hai` < 0) |
| Escalation risk | mood + trend + weighted escalation phrases + shouting | angry repeat-caller ≥ 70, calm caller < 20 (tests) |
| QA scorecard | 17 weighted criteria in 5 sections, N/A redistribution, critical-fail cap at 50 | good demo call 98, poor call 22 |
| Knowledge retrieval | TF-IDF cosine over title, tags, content | top-1 relevance tests |
| PII | regex + Luhn check | cards, Aadhaar, PAN, phone, e-mail, UPI, OTP |

Run `python -m app.ai.evaluate` in `backend/` to reproduce the numbers. The rule-based parts are deliberate: they are explainable, deterministic and cost nothing per call. The LLM is optional, and VaaniDesk falls back to the local result whenever a provider fails, so an outage never breaks a live call.

### QA scorecard

| Section (weight) | Criteria |
|---|---|
| Call Opening (15) | greeting, self-introduction, customer verification |
| Discovery (20) | probing questions, confirmed understanding |
| Resolution (35) | concrete solution, ownership, resolution check, customer sentiment improvement |
| Communication (20) | empathy, courtesy, talk ratio (35-65%), no dismissive language |
| Compliance (10) | hold etiquette, closing, **no unauthorised guarantees**, **never asks for card/OTP** (critical) |

## Tech stack

**Backend:** Python 3.12, FastAPI, WebSockets, SQLAlchemy 2 (async), PostgreSQL (Neon) via asyncpg (SQLite locally), scikit-learn, VADER, httpx
**Frontend:** React 19, TypeScript, Vite, Tailwind CSS 4, Recharts, Web Speech API
**AI providers (optional):** Groq (Llama 3.3 70B, Whisper large-v3-turbo), Sarvam AI (saaras:v3)
**Infra:** Docker (multi-stage), Render, Neon Postgres, GitHub Actions CI

## Run locally

```bash
# backend (http://localhost:8000, API docs at /docs)
cd backend
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest                                            # 26 tests
uvicorn app.main:app --reload

# frontend (http://localhost:5173, proxies /api and /ws to :8000)
cd web
npm install
npm run dev
```

Without `DATABASE_URL`, VaaniDesk uses a local SQLite file. On first start it seeds 8 agents, 20 knowledge-base articles and 160 generated call transcripts, each analysed by the real pipeline. See `.env.example` for the optional AI keys.

Or build the whole thing as one container:

```bash
docker build -t vaanidesk .
docker run -p 8000:8000 -e DATABASE_URL=postgresql://... vaanidesk
```

## API

| Method | Path | Purpose |
|---|---|---|
| `WS` | `/ws/calls/{id}` | stream utterances in, receive `utterance` / `insights` / `call_ended` |
| `WS` | `/ws/supervisor` | floor-wide feed: `call_started`, `call_update`, `alert`, `callback_created`, `call_ended` |
| `POST` | `/api/calls` | start a live call |
| `POST` | `/api/calls/{id}/utterances` | REST alternative to the WebSocket |
| `POST` | `/api/calls/{id}/end` | finalise: scorecard, summary, CSAT |
| `POST` | `/api/calls/import` | analyse a recorded "Agent:/Customer:" transcript |
| `GET` | `/api/calls?q=&intent=&sentiment=&agent_id=&escalated=&sort=` | search call history |
| `POST` | `/api/transcribe` | audio → text (Sarvam for Indian languages, Whisper otherwise) |
| `POST` | `/api/analyze` | stateless single-utterance analysis |
| `GET` | `/api/analytics/overview`, `/agents`, `/qa` | dashboards |
| `*` | `/api/knowledge`, `/api/callbacks`, `/api/assistant/*` | knowledge base, callback queue, self-service bot |

Interactive docs are served at `/docs`.

## Production notes

- The WebSocket hub runs in a single process. To scale horizontally, swap `Hub.broadcast` for Redis pub/sub; the channel names stay the same.
- Analytics aggregate in Python over the selected window, which is fine at demo scale. At volume, move them to SQL materialised views.
- Demo mode has no authentication, so that reviewers can click straight in. Put the API behind your SSO or an API gateway before using it with real customer data.

## Acknowledgements

The customer self-service flow (chat, voice input, human callback, rating) builds on ideas from [SuppotAI](https://github.com/dhairya150805/SuppotAI).
