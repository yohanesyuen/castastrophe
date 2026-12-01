# Post-fix full simulation smoke

Executed on 2026-12-01 after adding strict local truncation rejection, inbox
`request_id` instructions, startup provider environment support and simulation
snapshot/pause fixes:

```sh
uv run python scripts/smoke_simulation.py
```

The script creates fresh disposable **persistent** Evennia and narrative SQLite
databases beneath `.release-work/postfix-world-*`. It migrates that isolated
database, loads `examples/last-ferry.json`, and runs one real
`Simulation.step(force=True)` through Twisted's reactor and inference worker
threads. It does not connect to the running game, its clients or its databases.

The local provider was `http://localhost:8080/v1`, model
`mlx-community/Qwen3-8B-4bit`. The hard request budget is four, each request has
1,024 output tokens and no retries, and the simulation Deferred has a 180-second
timeout. LLM adapter request/read timeout remains 120 seconds. The timeout cancels
the simulation Deferred; an already running provider thread may take until its
provider timeout to finish. All database operations remain on the reactor thread.

| Observation | Actual result |
|---|---:|
| Provider requests | 3 |
| Maximum simultaneous requests | 3 |
| Wall time for the round | 17.90 seconds |
| Schema-valid proposals | 3 |
| Schema-invalid proposals | 0 |
| Provider failures/truncated responses | 0 |
| Actions accepted by Evennia | 1 |
| Actions rejected by Evennia | 2 |
| Accepted events recovered after metadata-store reopen | 1 |
| Events remaining in world outbox | 0 |
| Final world revision | 1 |
| Final world time | 60 seconds |

Rafi inspected the existing `ticket` object. Evennia recorded that discovery as
consequential and private to Rafi, with the canonical object description, and
persisted it to the separate append-only history. Mei and Evelyn each attempted
to inspect a nonexistent `water` object; both were rejected with `Target does not
exist`. Their failed attempts and outcomes persisted in their separate histories.
No character moved, acquired the ticket or obtained a fabricated discovery.
The director made no inference request because the bounded progression diagnosis
did not call for an intervention during this initial round.

This demonstrates actual parallel inference, structured validation, real Evennia
execution, accepted-state persistence and rejection feedback after the fixes.
The hallucinated object IDs also expose a remaining actor limitation. One initial
round does not establish sustained narrative progression, literary quality or
human approval. No manuscript was generated or approved by this run.

The complete synthetic report is saved locally to the ignored
`.release-work/postfix-smoke.json`; rerunning replaces that report but uses new
disposable world database files. The earlier
[five-request narrative smoke](inference-smoke.md) records separate pre-hardening
literary failures; this run does not supersede those findings.
