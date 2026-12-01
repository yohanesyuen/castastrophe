# Reddit feedback and implemented responses

Source: [the reviewed feedback thread](https://www.reddit.com/r/WritingWithAI/comments/1y8z5ww/comment/19tf5l0z37z5w/?context=1). This records product capabilities and validation limits, not a claim that an AI has replaced the author's judgement.

| Criticism or suggestion | Implementation | Evidence and remaining judgement |
|---|---|---|
| Four indistinguishable speakers | Persistent comprehensive `CharacterSheet`; private actor-specific context; scenario-constrained elaboration; `blinded_attribution` | Tests check isolated sheets and shuffled speakerless judge inputs. Voice distinctiveness requires held-out generated dialogue and human attribution. |
| Characters announce compliance repeatedly | Broader action proposals and real Evennia objects/movement; circumstance-aware repeated-action handling; consequential-event selection | Action and simulation tests check resulting state and repetition conditions. Lexical dialogue similarity is a diagnostic, not semantic equivalence. |
| No adversary or struggle | Synthetic last-ferry scenario with incompatible objectives, scarce ticket, environmental pressure and institutional actor | Real world actions may fail or compromise. The director cannot award victory. Whether the struggle is compelling requires reading. |
| Director fails to notice stagnation | `diagnose` and independent `supervise` context with public transitions, objectives, requests and delays | `test_director.py` checks private exclusion, eligible-event constraints, stagnation and fabricated-event refusal. |
| A log is not a story | Consequential beat extraction, witnessed viewpoint selection, narrator, critique, targeted revision, then human review | `test_narrative.py` checks quiet-batch omission, source IDs, hidden-event exclusion and linked revision history. |
| Duplicate paragraph | Normalized exact paragraph deduplication | Both a synthetic exact repeat and the actual published adjacent repeated suffix are regression fixtures. The local spatial chapter has zero exact normalized duplicates; it differs from the published version. |
| Investigation ticks and procedural exposition | Terminology/timestamp flags and editorial prompts; ordinary events need not become prose | Local baseline has two simulation terms, ten ISO timestamps and 116 procedural vocabulary matches. Counts do not establish writing quality. |
| Author outside the creative process | Takeover/release roleplay; pause/step/resume; author notes; revision-specific approve/reject/revise; approved-only exports | Tests exercise control invalidation and editorial guards. The software cannot establish that someone has actually read a scene. |
| Independent agents become contaminated | Evennia observations filtered to witnesses; own sheet and memory; plain scoped inference snapshots | Knowledge and perception tests check boundaries. Omniscient author inspection is separate from actor prompts. |

The before/after examples in [narrative methodology](narrative.md) are synthetic demonstrations. Automated tests and machine critiques do not show that a revised manuscript is artistically better, and no human editorial approval is claimed.
