# AI log

I brought the ideas and made the decisions. AI turned them into code. Then I tested the result and decided what to change next. A large part of the code was written by AI, which the rules allow, but the product was not left to AI.

```mermaid
flowchart LR
  I[My idea or question] --> O[AI explains the options]
  O --> D[I decide]
  D --> B[AI writes the code and tests]
  B --> T[I run it on my Mac and the real sandbox]
  T -- problem found --> I
  T -- good --> P[I commit and push]
```

## From my idea to the code

| My idea or question | What I decided | What AI built from it |
|---|---|---|
| Agree the design first. I stopped an early build that skipped this | Architecture and stack before any code | One FastAPI server with SQLite |
| The code must be easy to follow | Separate `frontend/`, `backend/` and `services/`, short code, few comments | This folder layout |
| The desk and the manager need different views | Desk and admin logins, dark mode, voice call later | The ops console |
| What do we get for free, and what is worth paying for? | Compare both, then choose | The comparison in ARCHITECTURE.md |
| Can an LLM help with messages the rules miss? | Gemini as a second reader, on the free plan | 41 of 60 right became 52 of 60 on new messages |
| The free Gemini plan works, but what if many judges test at the same moment? | A small prepaid balance, no automatic top-up | The real price in the settings, so the metrics show the true cost per rescue |
| How much power should the LLM have? I asked what we would lose first | It may help to understand, it may not act alone | A wrong LLM answer can no longer return a parcel or stop messages |
| What if someone asks about cricket, sends adult messages or shares bank details? | The bot needs guardrails and must protect private data | Filters before the LLM, and handling for abuse, threats and self-harm |
| Will it hold for 2,000 clients? | Test it before we claim it | A load test, and a fix for the freeze it found |
| A customer may ask for two things at once | Take any request at any time | Address, payment and slot can change in one chat |

## The business rules I chose

I looked at the options and trade-offs for each, and chose these.

| Rule | My choice | Why |
|---|---|---|
| Reminder to a silent customer | After 45 minutes, once | Time to answer, and still inside the 2 hour goal |
| Hours for messages the bot starts | 9:00 to 21:00 | Nobody is messaged at night |
| When the bot gives up | After 3 messages it cannot use, the desk gets the chat | A person takes over before the customer is annoyed |
| What STOP covers | In production, every order on that phone | The client said never message them again. The demo uses one order, because all sandbox test orders share a phone |

## What I tested myself

- The test suite on my Mac, before I pushed each round of fixes.
- The TMS client and full conversations on the real sandbox. This found the empty landmark bug.
- The 60 new messages with my own Gemini key, before and after the fixes.
- The test hooks by hand with `curl`, as the automated tests would call them.
- The chat as a customer. I booked a slot, then asked to pay online, and the agent did not understand. That is where "two things at once" came from.
- When the sandbox began to answer 500, I asked for proof that our code was not the cause. The request from every past version was compared and was identical.

## Where I kept control

- Claude Code did the QA and could only report. It was not allowed to change code.
- I made every commit and push. The AI had no access to push or deploy.
- Money, keys and accounts stayed with me.

## AI tools used

| Tool | Work |
|---|---|
| Claude (chat) | Explained options, wrote most of the code, tests and documents, fixed bugs |
| Claude Code | Independent QA, four rounds |
| Gemini Flash-Lite | Inside the product: names the intent of unclear messages |

## What broke, and how it was fixed

| Found by | Problem | Fix |
|---|---|---|
| My first runs on the real sandbox | An empty landmark comes back as `null`, so a correct write looked wrong | Compare the two as equal |
| QA round 1 | 13 bugs, such as an unclear "yes" and long dates | Fixed, each with a test |
| QA round 2 | 15 bugs. Replies like "ok wait" could count as a yes | Turned the rule around: only a message made of clear yes words can write |
| Load test | 70 waiting chats froze the site | More worker threads and time limits |
| First runs with Gemini | A 3 second limit was too short, and calls came too fast | 8 second limit, then the rules go on alone |
| QA round 3 | A wrong LLM label could return a parcel with no yes from the customer | The LLM can only make the bot ask, or call a person |
| QA round 3 | An address without digits could reach the LLM | Such messages are now never sent |
| Me, chatting by hand | After booking a slot, "change my payment" was not understood | The agent takes any request at any time, also two in one message |
| Last QA round, submission day | A stranger could lock the desk out with wrong passwords. "tomorrow or Saturday" was booked without asking which | Higher limit per account. The agent now asks which day |
| Me, on the real sandbox | `POST /v1/sandbox/ndr` started to answer 500 | Compared the request from every version: identical. Added a fallback for demo chats. The organisers then confirmed an outage and moved the sandbox to a new address |
| My test chat on the live app, submission day | After the desk gave a booked chat back, the agent asked for a day again | It now repeats the booking and sends no reminder |
| Check of the live app after that | The page still said "on delivery" after a switch to online payment | The order card now follows the payment |

## Where the AI was wrong
- It said an address could never reach the LLM. QA showed that it could.
- It said a wrong LLM label could not cause a return. QA showed that it could.

Both claims were in the documents until testing disproved them. We corrected the documents and added tests for both.

## Where I did not use AI in the product
- **Dates, slots, pincodes and addresses:** rules, because they must be exact.
- **Replies:** fixed templates, so nothing can promise a refund.
- **Decisions to book, return or stop:** only the customer's own clear words.
