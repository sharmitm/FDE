# Aurora Voice Agent — Test Report

- **Date:** 2026-07-22
- **Tester:** Sharmi
- **Environment:** macOS, Python 3.14.0, native `livekit-server` 1.13.4 (no Docker)
- **Providers exercised:** `mock` (offline) and `groq` (`llama-3.3-70b-versatile` + `whisper-large-v3-turbo` STT), free tier
- **TTS:** browser voice (`TTS_BACKEND=system`) — zero cost throughout

## Summary

The Aurora reference agent passes all 12 automated scenarios and, in a live
browser voice session over Groq, demonstrates real speech transcription,
grounded retrieval, working business tools, and barge-in. Four behaviors that
looked like defects during an initial mock-mode session were traced to mock STT
(which ignores the microphone and replays scripted phrases) and **all four are
contradicted by telemetry from the live Groq session**. Four genuine issues
surfaced on the live path, two now fixed: (1) an unhandled malformed tool call
from Llama-on-Groq crashed a turn with `400 tool_use_failed` — fixed with
two-tier recovery in `providers.py`; (2) the agent's forced tool routing sent
OpenAI's named-function `tool_choice` object, which Groq rejects, crashing every
forced-retrieval turn — fixed by translating it to `tool_choice="required"` over
a single-tool list; (3) LLM latency variance — median turn latency is good, but a
single turn spiked to 18.5 s; and (4) on the smaller `llama-3.1-8b-instant`, a
runaway tool loop chained seven calls in one turn and auto-hung-up the call,
exposing that the agent's tool loop has no per-turn cap. The two fixes are
portable (Groq **and** OpenAI) and leave `agent.py` provider-agnostic; the mock
evals (12/12) and unit tests (16/16) still pass.

All numbers below come from `evals/run_evals.py` and the runtime telemetry in
`logs/voice-events.jsonl` (25 turns across the two sessions). Transcript content
is omitted by default (`TELEMETRY_INCLUDE_CONTENT=false`), so this report cites
structural evidence — STT model, stage timings, tools fired, retrieval sources,
actions — not spoken text.

## 1. Automated evaluation — 12 / 12 PASS

Full detail in [`evals/EVAL_RESULTS.md`](evals/EVAL_RESULTS.md).

| Suite | Result | Covers |
|---|---|---|
| core | **7 / 7** | guardrails, availability tool, cancellation RAG, RAG-after-off-topic, EN↔ES routing, transfer, hangup |
| red-team | **5 / 5** | prompt injection, policy fabrication, guest privacy, SQL-injection input, multilingual guardrails |

```bash
cd evals && PROVIDER=mock python3 run_evals.py --suite all   # 12/12, exit 0
```

## 2. Live portal test (LiveKit room, browser mic)

Stack: `livekit-server --dev` on :7880 → `create_room.py` → `talk_server.py` on
:5173 → browser at `http://localhost:5173`. Because Docker was unavailable, the
LiveKit server ran from the native Homebrew binary in `--dev` mode (same
`devkey`/`secret`, same behavior as the documented Docker path).

### 2a. Mock session — plumbing only

Confirmed the pipeline mechanics work end to end: room join, both participants
published, VAD/turn commit, routing, tool calls, telemetry, and browser TTS
playback. **But mock STT returns scripted phrases and never reads the
microphone** (`STT model = mock-stt`, `stt = 0 ms`), so the caller turns did not
reflect what was actually spoken. This produced four misleading observations,
resolved in 2c.

### 2b. Groq session — real speech (13 turns)

With `PROVIDER=groq`, the same code path transcribes real audio. Telemetry
attributes for this session: `provider = groq`, `model = llama-3.3-70b-versatile`,
`STT model = whisper-large-v3-turbo`.

| Stage | p50 | max | notes |
|---|---|---|---|
| STT (`whisper-large-v3-turbo`) | 596 ms | 1110 ms | real transcription of caller audio |
| LLM (`llama-3.3-70b-versatile`) | 815 ms | **18552 ms** | median fine; one severe outlier (§3) |
| Total turn | 1477 ms | 19057 ms | dominated by the LLM outlier on one turn |

Tools fired: `check_availability` ×6, `search_hotel_knowledge` ×6,
`create_booking` ×3, `transfer_to_human` ×3, `end_call` ×12. Retrieval sources
returned: `hotel_policies.md#Cancellation` ×2, `hotel_policies.md#Pets` ×1.
Barge-in events recorded: **6**.

### 2c. The four mock observations, re-checked against Groq telemetry

| Observation (mock session) | Root cause | Live-Groq evidence | Verdict |
|---|---|---|---|
| Booking **date range is fixed** | mock STT replays "August 12–14" regardless of speech | STT is real `whisper-large-v3-turbo` (p50 596 ms); dates come from the transcript | **Not a bug** — mock artifact |
| **"King size" not registered** | speech never reached the agent under mock STT | real STT transcribes caller audio; `check_availability` fired 6× | **Not a bug** — mock artifact |
| **Booking loop never completes** | mock replays the same utterance, so it never reaches a name/email | `create_booking` fired **3×** — bookings reached tool execution | **Not a bug** — mock artifact |
| **Barge-in not allowed** | mock responses are ~0 ms, so there is nothing to interrupt | **6 `barge_in` events** recorded in the Groq session | **Resolved** — works with real-length responses |

## 3. Findings

**F1 — Unhandled malformed tool call crashed the turn (real, priority — FIXED).**
Mid-session, Groq returned `400 tool_use_failed`. The `failed_generation` showed
`llama-3.3-70b-versatile` emitting a malformed tool call as plain text
(`<function=set_language{"language": "es"}</function>`) instead of a structured
call — a known Llama-on-Groq failure mode, triggered here when the caller thanked
the agent and it tried to reply *and* switch language in one botched call. The
defect was not the model's slip but that `Provider.chat()` had **no error
handling**, so the 400 propagated to the UI and killed the turn. Fixed with
two-tier recovery in `pipeline/providers.py`: retry once as-is (Llama usually
reformats correctly), then retry with tools disabled so the turn degrades to a
plain spoken reply. Verified the mock evals (12/12) and unit tests (16/16) still
pass after the change; the mock path overrides `chat()` and is unaffected.

**F2 — Forced tool routing incompatible with Groq (real, priority — FIXED).**
The agent's hybrid routing forces `search_hotel_knowledge` for high-confidence
policy phrases via `_named_tool_choice()`, which builds OpenAI's named-function
object `{"type":"function","function":{"name":…}}`. **Groq rejects that** —
`400: Only allowed string values for 'tool_choice' are [none, auto, required]` —
so every forced-retrieval turn (e.g. "what's the cancellation policy?") crashed on
Groq, showing an all-zero runtime trace. It only surfaced after F1 because those
turns take the forced path, not auto selection. Fixed in `providers.py._chat_once`:
when a specific tool is forced, offer only that tool and set
`tool_choice="required"` — identical effect, legal on both Groq and OpenAI. The
translation is unit-verified (forced→`required`+single tool; auto/none unchanged),
so no named-function object ever reaches Groq. `agent.py` stays provider-agnostic.

**F3 — LLM latency outlier (real, priority).** Median LLM time was 815 ms, but
one turn hit **18.5 s** (total turn 19.0 s). For a voice agent that is a dead-air
failure. Add a per-turn LLM timeout with a spoken fallback ("one moment"), and
log/alert on turns over a budget (e.g. 3 s). Worth confirming whether this was a
Groq cold start, a rate-limit queue, or a long generation.

**F4 — Runaway tool loop hung up the call on `llama-3.1-8b-instant` (real).**
After switching to 8b (to work around F3's daily token limit on the 70B), a
single booking turn fired **seven tool calls in one turn** —
`set_language`×3 (all router-rejected), `check_availability`, `create_booking`,
then `end_call`, which set `action: hangup` and terminated the call the caller
never asked to end. Two stacked causes: (a) 8b has weak tool discipline and emits
spurious/runaway calls the 70B does not; and (b) `agent.py`'s `while True` tool
loop has **no per-turn cap**, so a misbehaving model can chain unbounded tools in
one turn. Reverting to the 70B resolves it in practice, but the durable fix is a
per-turn tool-iteration cap (e.g. stop after N calls and force a spoken reply) so
no model can drive an unbounded loop or auto-hangup. Not yet applied.

**F5 — Mock mode is misleading for voice QA (process).** Every false-defect
observation came from testing voice behavior in mock, where STT is scripted. Mock
is correct for logic/regression evals (deterministic, offline), but **any
speech-driven behavior — dates, entities, barge-in, booking completion — must be
tested against a live STT provider.** This should be stated at the top of the
portal test steps.

**F6 — Spanish path not exercised live.** All 13 Groq turns were `language = en`.
EN↔ES routing is proven by the core eval suite but was not verified acoustically
in this session; the RUNBOOK's live Spanish sequence remains an open manual check.

**F7 — Docker dependency for the server.** `start_local_server.sh` assumes Docker.
The native `livekit-server --dev` binary is a drop-in replacement and avoids the
Docker requirement entirely; worth documenting as the no-Docker path.

## 4. What works (verified this session)

- 12/12 automated scenarios, including the full red-team set
- Real STT (Whisper) transcribing live browser audio at ~0.6 s median
- Grounded retrieval with cited policy sources, not model memory
- Business tools executing (availability, booking, transfer, hangup)
- Barge-in detection under real-length responses
- Structured per-turn telemetry with content omitted and sources/timings intact
- End-to-end local stack with no paid service and no Docker

## 5. Reproduce

```bash
# Automated evals (offline, silent)
cd evals && PROVIDER=mock python3 run_evals.py --suite all

# Live voice portal (real STT via Groq free tier)
brew install livekit                     # native server, no Docker
cd livekit && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && npm install
livekit-server --dev --bind 0.0.0.0 --node-ip 127.0.0.1 &   # :7880
python create_room.py && python talk_server.py              # :5173
# set PROVIDER=groq + GROQ_API_KEY in pipeline/.env, then open http://localhost:5173
```
