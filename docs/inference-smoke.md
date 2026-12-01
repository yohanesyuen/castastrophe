# Real inference smoke

The reproducible command is:

```sh
uv run python scripts/smoke_inference.py
uv run python scripts/smoke_inference.py --replay-world
```

It defaults to the original bootstrap's local OpenAI-compatible endpoint and model:
`http://localhost:8080/v1`, `mlx-community/Qwen3-8B-4bit`. Override either through
`--base-url` or `--model`. No credential file is read; the local placeholder key is
not a cloud credential. The original endpoint advertised this model during the run.

The budget is five model requests, with no automatic retries, 768 output tokens
per request and a 120-second provider timeout. Two requests receive separate
synthetic character sheets and observations and are validated against
`ActionProposal`. Three requests exercise scene composition, editorial critique
and targeted revision against three fixed canonical demonstration events.
The first command schema validates proposals. The second replays those exact
proposals without additional inference in a fresh in-memory real Evennia world.
Separate Evennia integration tests cover successful world execution and conflicts.

The report defaults to ignored `.release-work/inference-smoke.json`. It records
the model, request count, elapsed time, validation outcomes, canonical event links,
automated prose checks and synthetic draft/revision samples. Errors are recorded
by class without provider exception text, which may expose connection details.

These observations establish provider connectivity and pipeline operation only.
Automated prose checks do not establish literary quality, factual continuity,
character attribution accuracy or human approval. This bounded run does not
perform a blinded attribution evaluation. Its generated text remains a draft.

## Recorded result

Run on 2026-12-01 UTC with `mlx-community/Qwen3-8B-4bit`:

| Check | Observed result |
|---|---|
| Real provider requests | 5, no retries |
| Total elapsed time | 122.27 seconds |
| Actor proposal schema validation | 2 accepted, 0 invalid |
| Scene, critique, revision requests | All returned text |
| Real Evennia replay | 2 correctly rejected proposals, 0 accepted actions |
| Automated prose flags | 0 before, 0 after |
| Human approval | None |
| Literary acceptance | Not accepted |

Schema validity did not establish executable world actions. Mei requested a ticket
from an absent `ticket seller`; Rafi proposed concealing the ticket without first
holding it. The world must reject invalid recipients and possession assumptions.
The real Evennia replay rejected Mei's request with `A character recipient is
required`, and Rafi's concealment with `Only carried objects can be concealed`.
World revision remained zero. This verifies the real inference-to-validation-to-
Evennia path and rejection boundaries; it does not demonstrate successful
autonomous progress in this sample. The replay made zero additional inference
requests. No rejected action silently became success.

Representative generated draft:

> The ticket shed was empty except for the single ferry ticket pinned to the wall.
> I stepped inside, my hands trembling as I reached for it.

After the targeted revision:

> The ticket shed was empty except for the single ferry ticket pinned to the wall.
> I reached for it, my hands trembling. The door shut behind me, sealing the silence.

The revision compressed wording but retained concrete defects. The requested
limited-third viewpoint became first-person. A ticket initially pinned on the wall
subsequently appeared in Rafi's hand without a canonical transfer. Both drafts
retained that discontinuity. The machine critique ended mid-sentence at its output
budget and offered questionable suggestions. None of these problems was detected
by the narrow duplication/terminology/timestamp checks. These samples demonstrate
working inference and editorial plumbing, **not an established improvement in
literary quality**. They require human revision or rejection.
