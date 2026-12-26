# Architecture

One Python process serves the pages, runs the agent and polls the TMS. One SQLite file holds the data.

![Architecture: customers, desk and tests talk to one server, which writes safely to the TMS](docs/images/architecture.svg)

- **Blue:** who uses it. **Green:** our code. **Yellow:** our data. **Purple:** Dellivery's system.
- The dashed line is optional. If Gemini is slow or down, the rules go on alone.

## How one message is handled

```mermaid
flowchart TD
  M[Customer message] --> S{STOP?}
  S -- yes --> O[Block messages, opt out in TMS, one last reply]
  S -- no --> U[Rules read date, slot, address, intent]
  U --> Q{Free text without personal data?}
  Q -- yes --> LLM[LLM names the intent only]
  Q -- no --> P[Update the plan]
  LLM --> P
  P --> V[Check date, Sunday, 3 days, pincode]
  V --> X{Anything missing?}
  X -- yes --> ASK[Ask one question]
  X -- no --> CF[Show the exact plan and ask for a yes]
  CF -- yes --> OUT[Save the decision, then write to the TMS]
  OUT --> CK[Check the state the TMS returned, then tell the customer]
  CF -- change --> P
```

## One booking, when the TMS loses its reply

```mermaid
sequenceDiagram
  participant C as Customer
  participant A as Agent
  participant DB as SQLite
  participant T as TMS
  C->>A: yes
  A->>DB: save the decision
  A->>T: read the shipment
  T-->>A: no slot booked yet
  A->>T: book the slot (key K)
  Note over T: booked, but the reply is lost
  A->>T: same request, same key K
  T-->>A: old result, no second booking
  A->>A: is this the slot we asked for?
  A->>DB: mark as done, add to the timeline
  A-->>C: Done, booked for Monday evening
```

## The life of a chat

```mermaid
stateDiagram-v2
  [*] --> open: first message sent
  open --> open: question, answer, one reminder
  open --> resolved: customer confirms a plan
  resolved --> open: customer wants another change
  open --> returned: customer confirms the return
  open --> closed: abuse, ended politely
  open --> ops: asks for a person, no reply, or not understood
  ops --> open: desk gives it back
  ops --> resolved: desk books
  open --> opted_out: STOP
  resolved --> opted_out: STOP
  ops --> opted_out: STOP
  opted_out --> [*]
```

**The main rule:** a misread message can cost one extra question. It cannot book anything until the customer confirms the exact plan.

**What counts as a yes:** every word in the message must belong in a clear yes ("haan ji", "yes, tomorrow evening"). "ok wait", "is it ok?" or "yes but" get the plan shown again. We first tried a list of doubtful words, and testing kept finding new ones, so we turned the rule around. After three replies that bring nothing new, the desk gets the chat.

## Folders

| Path | Job |
|---|---|
| `backend/api/` | HTTP routes: login, console, customer chat, test hooks |
| `backend/services/agent.py` | What to ask next and when to act |
| `backend/services/language/` | Vocabulary, parser and reply templates for four languages |
| `backend/services/llm.py`, `merge.py`, `masking.py` | Optional second reader |
| `backend/services/writer.py`, `tms.py` | Safe writes |
| `backend/services/worker.py` | Background jobs |
| `backend/services/desk.py`, `metrics.py`, `timeline.py`, `auth.py` | Console logic |
| `backend/db/` | Schema and queries |
| `frontend/` | Templates, CSS and small scripts |

## Data model

```mermaid
erDiagram
  shipments ||--o{ conversations : "has chats"
  conversations ||--o{ messages : contains
  conversations ||--o{ tms_writes : causes
  shipments ||--o{ events : "timeline"
  brands ||--o{ shipments : "settings for"
  users ||--o{ sessions : "logs in"
  conversations ||--o{ llm_usage : "costs"
```

| Table | Holds |
|---|---|
| `shipments` | One row per failed delivery, with its current status |
| `conversations` | The chat state (plan, what we asked, language), the secret link token, timestamps |
| `messages` | Customer, agent and desk messages |
| `events` | The timeline of each shipment |
| `tms_writes` | Every write, saved before it is sent |
| `opt_outs` | Who must not be messaged |
| `brands`, `users`, `sessions`, `llm_usage` | Settings, logins and LLM cost |

`source` is `live`, `demo` or `eval`. Automated tests never appear in the inbox or the metrics.

## Why a delivery cannot be booked twice
1. The decision is saved in `tms_writes` before the request.
2. We read the shipment first. If the slot is already booked, we do not write.
3. The idempotency key is built from the shipment, action, decision number and body. Retries reuse it.
4. If every reply is lost, we read the shipment again to see whether the write landed.
5. After a crash, the worker resumes the same decision with the same key.
6. One lock per shipment stops two messages from acting at the same time.

The TMS returns the old result with a 200 if a key is reused with a different body. So the client also checks that the returned state is what we asked for.

## TMS limits
The client sends at most 28 requests in any 60 seconds (the limit is 30), waits as long as `Retry-After` asks, and backs off on 5xx. New NDRs are added at the end of the list, so the poll reads the last two pages each minute, and a full sweep runs every 30 minutes. A customer waits at most about 20 seconds. After that we say the change is being saved, and the worker finishes it. The test hooks wait up to 90 seconds instead, because they must answer after the write. After five failed rounds the desk gets it.

**Capacity:** a full booking needs about four TMS requests, so one key handles about seven bookings a minute. Extra chats wait in line. In a local load test, 30 chats at once on one key were all booked, none twice, but the last one took about four minutes. 50 chats at once on separate keys finished in 4 seconds, so the TMS limit is the bottleneck, not the app.

## Privacy and safety
- A message that may hold an address, a name or a secret (password, CVV, OTP) is not sent to the LLM at all. In every other message all numbers, emails and the customer's first name are masked. **Limit:** a name we cannot recognise, such as an uncommon one typed in small letters, can still get through.
- The LLM can make the bot ask a question or call a person. Only the rules, on the customer's own words, can book, return, stop messages or close a chat. `tests/test_llm_power.py` tries all 11 labels in 6 places of a chat.
- Logins are limited to 20 tries in 5 minutes per IP address, and wrong passwords to 200 in 15 minutes per account. So changing the IP does not allow endless guessing, and one stranger cannot easily lock the desk out.
- A message about self-harm gets the Tele-MANAS helpline (14416) and goes to a person at once. So does a threat to our staff, without the helpline. Neither is sent to the LLM.
- App logs contain route patterns and error types, never message text, phone numbers, keys or chat links.
- The customer link is a 32 byte random token, valid for 7 days, plus the last four digits of the phone. Five wrong tries lock it for 15 minutes.
- Passwords use scrypt. Sessions are random and only their hash is stored. Form posts are checked for origin.
- TMS keys sent to the test hooks are kept in the database to continue the chat, and removed after 7 days.

## Trade-offs

| Choice | Why | What we give up |
|---|---|---|
| Rules first, LLM second | Dates and addresses must be exact and testable. Works with no key and no cost | New slang needs the LLM or a vocabulary change |
| Fixed replies | They cannot promise a discount | They sound less natural |
| No agent framework or RAG | The flow is a small state machine, and there are no documents to search | Nothing we need today |
| SQLite and one process | Simple, no extra cost, enough for a pilot | More than one server needs Postgres and shared locks |
| Polling | The webhook drops events | Up to a minute of delay |
| Server pages with little JavaScript | Quick to build and easy to explain | Less instant than a single page app |
| Web chat, not WhatsApp | No business approval needed | Somebody must send the link |

## Deployment

```mermaid
flowchart LR
  G[GitHub main] -- push --> R[Render builds the Dockerfile]
  R --> S[One web server, always on]
  S --> D[(1 GB disk: ndr.db)]
  S --> T[Dellivery TMS sandbox]
  S -. masked text .-> L[Gemini]
  K[Render settings: keys] --> S
```

Keys live only in the Render settings. A push to `main` deploys again, with a short pause because the disk can belong to one server at a time.

## Free and paid versions
Same code, different settings.

| | Free | Paid (what we deploy) |
|---|---|---|
| Server | Render free: sleeps after 15 idle minutes, about a minute to wake | Render paid, always on, $7 a month |
| Database | SQLite, lost on every restart | SQLite on a 1 GB disk, $0.25 a month |
| Reminders and retries | Stop while the server sleeps | Always run |
| Fits | A quick demo | The pilot |

The LLM is a separate choice. We wrote 60 new messages after the rules were finished and ran them once each way:

| | Rules only | Rules plus Gemini (free plan) |
|---|---|---|
| Right outcome, first run | 41 of 60 | 52 of 60 |
| Wrong booking or return | 0 | 0 |
| Extra time per message | None | 2.1 s on average, 6 s at worst |
| Cost | ₹0 | ₹0, with a limit on calls per minute |

So the LLM is on. All of our own tests ran on the free plan. It limits calls per minute, so the live app uses a small prepaid balance with the same key and code, in case many people test at once. If the balance runs out, the rules go on alone.

**Cost per rescue** = Gemini cost of the chats ÷ deliveries booked again. Gemini reports the tokens of every call and we store them. The price is $0.30 for a million input tokens and $2.50 for a million output tokens. One call uses roughly 350 and 30 tokens, so it costs about 2 paise. The server is not part of this number.

When it is slow, full or down, the app goes on with the rules. After three failures in a row it is left alone for a minute. We then fixed the rules for some of the misses, so a new run on the same 60 messages is no longer a fair test.

**Before real customers:** the free Gemini plan may use what we send to improve Google products. We hold back addresses, names and secrets as far as we can recognise them, but a real rollout must stay on a paid plan.

## Next steps
Get the real delivery result, send the chat link through WhatsApp, move to Postgres, and review the messages that ended with "Could not understand the customer" every week.
