# Bootstrap migration

The manual `src/novel` package is retained. The root `bootstrap.py` and `bootstrap-spatial.py` entry points are retired; their original contents remain in the original local repository's baseline commit. They are absent from the sanitised publication history because their embedded story definitions are private.

| Legacy responsibility | Replacement and validation |
|---|---|
| CLI and chapter loop | `novel.cli`, real `__main__`, Evennia persistent simulation Script; CLI/workflow tests |
| Scene-label spatial state | Real Evennia rooms/exits/objects/inventories; ORM integration tests |
| Actor-specific histories, whispers and private memory | Witness-filtered observations and event reads, per-actor memory compaction; isolation tests |
| Independent parallel executors | Twisted worker inference with plain snapshots and reactor-side validation; orchestration tests |
| OpenAI Responses/local Qwen streaming | `infra.llm`; provider adapter tests and bounded real runs |
| Memory block/context bounds | Actor-only compaction after 80 new experiences, recent suffix, stable identity prefix |
| Config fingerprint and accepted state recovery | Scenario fingerprint guard, authoritative Evennia persistence, durable event outbox and idempotent journal replay |
| Decimal evidence checks | `infra.evidence.Calculation`; all four legacy arithmetic modes tested |
| Evidence ownership/delayed unlock/inspection | Evennia get/view/search/traverse/use locks, inventories, inspect-before-share and persistent scenario pressures |
| Director scene outlines | Separate supervisory context with explicit scenario-event allowlist; no compulsory chapter outcomes |
| Narrator and automatic chapter completion | Witnessed beat selection, scene composition, critique, targeted revision and exact-revision human approval |
| Atomic chapter/novel export | Atomic approved-only scene/chapter export |
| Rich terminal simulation display | Interactive Evennia web/telnet world and `sim status` |
| Hardcoded original novel/act/chapter definitions | External scenario JSON; safe declarative extraction script preserves original definitions privately |

`uv run python scripts/migrate_legacy_story.py SOURCE.py OUTPUT.json` extracts declarative story definitions without executing a bootstrap. It preserves the original novel, act and chapter definitions plus identity seeds. Its opening room is a configuration starting point, not an invented reconstruction of a previously simulated physical world. Configure the desired rooms, challenges and richer identities before continuing that story.

`uv run python scripts/import_legacy_events.py OLD.sqlite3 NEW-story.sqlite3 --source-id UNIQUE-STABLE-LABEL` archives accepted legacy events through a read-only connection, retaining witness boundaries and stable source IDs. Reruns are idempotent. It does not infer missing spatial facts, overwrite old databases or treat legacy machine prose as human-approved manuscripts.

The original local spatial history was successfully archived separately (85 events). Existing manuscripts and both original world databases are retained unchanged. New simulation state uses a new Evennia database, never either legacy SQLite world file. Existing source/CLI baseline failures and the final tests are recorded in [verification](verification.md).
