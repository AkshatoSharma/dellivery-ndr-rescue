# Dellivery NDR Rescue

When a delivery fails, this app asks the customer what to do, in English, Hinglish, Hindi or Tamil. After the customer confirms, it writes the new slot, address, payment mode or return into the TMS. The ops desk sees every chat and can take over.

**Live app:** [add link] · [Discovery note](docs/discovery.md) · [Architecture](ARCHITECTURE.md) · [AI log](docs/AI_LOG.md)

```mermaid
flowchart LR
  F[Delivery fails] --> P[App reads it from the TMS]
  P --> C[Chat with the customer in their language]
  C --> Q{Clear yes to the exact plan?}
  Q -- yes --> W[Write to the TMS, once]
  Q -- no --> C
  C -- no reply after one reminder, or not understood --> D[Ops desk takes over]
  D --> W
  W --> T[Timeline and metrics]
```

**A typical chat**

> **Agent:** Dobara kis din aur kab aayein: subah, dopahar ya shaam?
>
> **Customer:** kal shaam, aur payment online karni hai
>
> **Agent:** Sunday ko delivery nahi hoti. Ek baar check karein: cash ki jagah ₹399 ka online payment; delivery Monday 28 Dec, shaam. Kya ye sahi hai?
>
> **Customer:** haan
>
> **Agent:** Aapka order online payment par switch ho gaya hai. Yahan pay karein: *(link)* Ho gaya. Aapki delivery Monday 28 Dec, shaam ke liye book hai.

## Where to look first

| To see | Do this |
|---|---|
| The agent | Start page, "Chat as a customer" |
| The desk | "Open as desk", pick a chat, "Take over" |
| Metrics and brand settings | "Open as admin" |

## Run it

Needs Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # add your TMS_API_KEY
uvicorn backend.main:app --no-access-log
```

Open http://127.0.0.1:8000. To work without the real TMS, run `python -m scripts.fake_tms_server` in a second terminal, then set `TMS_BASE_URL=http://127.0.0.1:8099` and any `TMS_API_KEY`.

## Test logins

| Role | Username | Password | Can open |
|---|---|---|---|
| Desk | `desk` | `demo-desk-2026` | Inbox, Shipments |
| Admin | `admin` | `demo-admin-2026` | Everything, plus Metrics and Brands |

These passwords are public on purpose, so that anyone reviewing the demo can open both roles. For real use, set `DEMO_LOGIN=0`, `DESK_PASSWORD` and `ADMIN_PASSWORD`.

The start page also has one-click demo buttons. "Chat as a customer" creates a test delivery and opens its chat. If the sandbox cannot make one, it reuses one of our own older test orders, never one of the other 2,000.

## Test hooks

On when `EVAL_HOOKS=1`. No login needed.

```
POST /api/eval/conversations                 {"awb": "...", "tms_api_key": "..."}
POST /api/eval/conversations/{id}/messages   {"text": "..."}
```

## What works

| Feature | Status |
|---|---|
| M1 Discovery note | Done |
| M2 TMS client: retries, rate limit, paging, idempotency | Done |
| M3 Agent: five reasons, four languages, confirmation, one reminder | Done |
| M4 Write back and timeline for each shipment | Done |
| M5 Console: inbox, filters, takeover, metrics | Done |
| M6 Safety: STOP, no promises, masking, no double booking | Done |
| G1 Evaluation and cost per rescue | Done |
| G2 Settings per brand | Done |
| Bonus: pincode check, Hindi and Tamil script | Done |
| Bonus: voice call | Not built |
| LLM reader (Gemini or Claude) | Done with Gemini free, off by default and on in `render.yaml`. Claude is built but only tested with fake replies |
| WhatsApp | Not built. Customers use a web chat link |

## Tests

```bash
pytest                              # unit, agent, worker and web tests
python -m scripts.eval_samples      # the 300 sample conversations
python -m scripts.hard_cases        # 109 harder ones we wrote
python -m scripts.hard_cases tests/fresh_cases.jsonl 6    # 60 newer ones, 6 seconds between LLM calls
python -m scripts.play              # try the app by hand with a fake TMS
python -m scripts.full_check        # pages, logins, chat, desk, STOP and hooks (APP_URL=... for a deployed app)
python -m scripts.compare_llms      # Gemini against Claude on 60 unseen messages
python -m scripts.live_check        # TMS client on the real sandbox
python -m scripts.live_eval         # full chats through the hooks on the real sandbox (app must be running)
```

| Test | Result |
|---|---|
| `pytest` | 705 passed |
| Sample conversations | 300/300 |
| Hard conversations, first run | 98/109 |
| Hard conversations, after fixes | 109/109 |
| 60 newer conversations, first run, rules only | 41/60 |
| 60 newer conversations, first run, with Gemini | 52/60 |
| 60 newer conversations, after fixes, with Gemini | 59/60 |
| `full_check` on a private copy | 34/34 |
| `live_check` on the real sandbox, 25 Dec | 7/7 |
| `live_eval` on the real sandbox, 25 Dec | 9/9 |

The rules were developed with the 300 samples in view, so the first runs on hard and newer conversations are the fairest scores.

## Deploy

`render.yaml` and `Dockerfile` run one process with a disk for the database. Set `TMS_API_KEY` and `LLM_API_KEY` in the Render dashboard. Keep one worker, because chat locks live in memory.

## AI usage

Claude wrote most of the code, tests and documents, from my requirements and decisions. I set the direction, questioned the design, ran every version on my own machine and on the real sandbox, and decided what shipped. [docs/AI_LOG.md](docs/AI_LOG.md) lists who did what, and what broke.

Inside the product, no AI text reaches a customer: replies are fixed templates.
