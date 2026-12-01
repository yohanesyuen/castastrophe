# Release verification

Verified locally on 1 December 2026 with Python 3.13.14 and locked Evennia 6.1.0.

## Baseline and preservation

The discovered manual refactor had `src/novel/cli.py` importing the root bootstrap module; the installed entry point failed with `ModuleNotFoundError`, and the empty `__main__.py` silently exited. There were no tests. No pre-existing Git repository or project licence was present.

The original code was committed to a local baseline before retirement. Runtime databases and all four manuscript files retain their original SHA-256 hashes. Private story inputs were extracted separately without executing the scripts. Eighty-five accepted legacy events were archived through a read-only, idempotent importer. The public repository has clean snapshot history, excluding the original embedded story, manuscripts, runtime databases and private configuration.

## Deterministic validation

| Check | Result |
|---|---|
| `uv run pytest -q` | 48 passed, 1 skipped; the skipped module is deliberately run with Django below |
| `uv run python -m django test tests --pattern=test_evennia_world.py --settings=novel.world.test_settings --noinput` | 16 passed; real Evennia ORM, accounts, sessions, commands and persistence |
| `uv run ruff check src tests scripts` | Passed |
| `uv build` | Wheel and source distribution built |
| Fresh installed wheel outside source directory | CLI help and import path verified |
| CLI/module entry points | `castastrophe`, compatibility `novel`, and `python -m novel` work |
| Original source retirement | Both root bootstrap scripts removed; local baseline history preserved |

Tests cover scoped actor knowledge/memory, locks and communication, competing inventory actions, invalid/stale proposals, parallel orchestration, repetition under changed circumstances, deadlines, director allowlists, real puppeting and release, native command event logging, scenario fingerprint guards, durable outbox replay, immutable editorial history, exact-revision approval, semantic beat-selection source bounds, global witnessed stakes and migration tools. The published Reddit suffix repetition and investigation-tick excerpt is a separate regression fixture from the unpublished local chapter.

The graph was refreshed after migration. Source and test paths had no recorded parse gaps. Scripts were excluded by the indexer's fast-mode rules and were read directly. This is task-scoped verification, not proof of every possible behaviour.

## Real inference

The first bounded five-call local Qwen run completed in 122.27 seconds. Both actor proposals passed schema validation and were correctly rejected by real Evennia for invalid recipient/possession assumptions. Narration, critique and revision exposed first-person drift, an invented ticket transfer and a truncated critique. Editorial acceptance failed. This run motivated stricter truncation rejection and perspective flags; it is not a post-fix literary pass. See [full findings and representative generated excerpts](inference-smoke.md).

The post-fix full-engine run used the actual `Simulation.step(force=True)` with three concurrent local Qwen requests in an isolated on-disk Evennia world. It completed in 17.90 seconds: three schema-valid proposals, one accepted private discovery, two rejected nonexistent-object attempts, no provider failures. The accepted event and all attempt outcomes persisted; reopening the metadata store recovered the event and the outbox was empty. No live user world was modified. See [reproduction and results](postfix-smoke.md).

## Live integration

A generated game was migrated and started using the package's actual setup CLI. The web client returned HTTP 200; telnet authentication and owner controls worked. A real server reload preserved world time, revision and inventory. An actual reload exposed Evennia nested saver containers in the outbox; conversion to plain values fixed replay, and a dedicated restart regression now covers it. The development world is left running for the author, with local-only interfaces and a local inference backend. Development credentials and its databases are excluded from publication.

## Narrative limits

The local original chapter had 4,169 words, 162 paragraphs, two simulation terms, ten ISO timestamps and 116 procedural-vocabulary matches. It differs from the public post, which contains an adjacent repeated suffix. [Narrative methodology](narrative.md) shows synthetic before/after examples and explains the diagnostic limits.

No revised chapter has received human editorial approval. Speaker attribution has a blinded evaluation interface and deterministic boundary tests; no held-out human attribution score or statistically supported voice improvement is claimed. The engine does not prove semantic continuity or artistic merit. Real generated prose still needs source comparison and human revision. Provider-scale load and public multiplayer hosting were not tested. No project licence was supplied or invented; dependency licences remain their own.

## Hosted CI status

The public `main` branch and pushed commit were verified, including anonymous Git access. The initial GitHub Actions job did not start because of an account-level runner restriction; it executed no test steps. Hosted CI is therefore blocked externally, and the test results above are local results from both the development checkout and the sanitised publication checkout.
