# From event history to an author-reviewed scene

The narrative pipeline consumes copied event records, never mutable Evennia objects or other characters' sheets. `extract_beats` selects consequential events; `compose_scene` selects only the viewpoint character's witnessed events at the scene location. A publicly recorded event elsewhere is not automatically known by that character. The narrator may compress time and reconstruct dialogue while the prompt requires the canonical outcomes and uncertainty to remain intact.

`compose_scene` calls the configured provider for prose and a separate editorial critique. `revise_scene` applies specific editorial notes and links the new revision to its parent. Drafts retain their source event IDs. Critique and revisions assist the author; approval is an explicit human decision attached to an exact revision. Changing prose requires a new approval. Exported autonomous drafts must remain labelled as drafts.

Perspectives: `limited-third`, `first-person`, and `objective`. Scene selection returns no draft when a batch has no witnessed consequential events. Quiet batches remain in the world log.

The director receives public recent transitions and explicitly public objective/request/delayed-event summaries. It diagnoses four-event stagnation, unanswered requests, delays, repetition and objectives without progress. It can select only an eligible scenario-defined environmental, deadline or institutional event. It has no API to rewrite a character's choice, reveal a secret or award victory.

## Synthetic before/after sample

These are deliberately constructed examples, not a measured improvement in generated fiction.

Before:

> “Preserve the record,” Ada said. “We should maintain the freeze.”
>
> “Maintain the freeze and preserve the record,” Bo said.
>
> Investigation tick 3 completed.

After:

> The ferry bell rang. Ada put her last ten dollars on the counter. “One ticket. I'll walk back.”
>
> Bo kept his hand on the envelope. “That's your rent.”
>
> “Half of it.”
>
> He let go. For once, he had no joke ready.

The after sample demonstrates consequential choice, a cost, competing priorities and an emotional change. Whether it works as fiction requires human reading. A narrator must only write such a sample if those choices and consequences occurred in the canonical world events; prompts cannot guarantee that a model follows this constraint.

## Evaluation and regression evidence

`evaluate_prose` reports paragraph duplication, lexical dialogue similarity, procedural vocabulary, raw timestamps and simulation terms. `event_progression` reports consequential-event ratios and actor-specific decision counts. These diagnostics do not measure literary merit, psychological depth, semantic continuity or factual fidelity.

The local original spatial Chapter 1 was inspected without including its prose in this release:

| Diagnostic | Original local chapter |
|---|---:|
| Whitespace words | 4,169 |
| Paragraphs | 162 |
| Exact normalized duplicated paragraphs | 0 |
| Similar dialogue pairs, threshold 0.82 | 4 of 1,653 |
| Simulation terminology | 2 |
| ISO timestamps | 10 |
| Procedural vocabulary matches | 116 |

The local chapter differs from the published Reddit version. A separately sourced minimal public excerpt in `tests/fixtures/published_ch1_repetition.txt` reproduces the actual repeated suffix across adjacent paragraphs and the investigation-tick leakage. It is taken from the public Reddit JSON; the unpublished local manuscript is not included. The deduplicator removes the adjacent sentence-length suffix repetition as well as exact paragraph repeats. `Draft.create` removes exact normalized paragraph duplicates. Terminology and timestamp checks flag leakage; they do not silently delete facts. Remaining issues must be revised and reviewed.

`blinded_attribution` shuffles dialogue samples, removes actor labels from each sample, supplies candidate identities separately and asks an independent judge to predict the speaker. It reports accuracy against a chance baseline. Supply public voice and behaviour profiles through the optional `profiles` argument so the judge can associate voices with candidate identities. Without reference profiles, name-only accuracy has an arbitrary label mapping and should not be interpreted as voice identification. The held-out samples themselves remain speakerless. Use held-out dialogue with enough samples per actor and a blinded human reader before drawing conclusions. No human editorial approval has been performed by the test suite.

## Criticism to implementation

| Criticism | Capability |
|---|---|
| Interchangeable voices | Persistent comprehensive sheets in actor engine; blinded dialogue attribution |
| Repeated announcements | Consequential beat selection and circumstance-aware action history; lexical diagnostics |
| No struggle or stakes | Scenario pressures and adversarial goals become canonical events; director can select eligible pressure events |
| Weak director | Public structured stagnation diagnosis and bounded scenario intervention |
| Simulation logs passed off as stories | Beat selection, POV composition, critique, targeted revision, separate raw log |
| Duplicated paragraph and tick leakage | Normalized exact deduplication and terminology/timestamp diagnostics |
| Author excluded | Revision-specific human decisions and separate approved exports; roleplay takeover in Evennia |

The original feedback is at https://www.reddit.com/r/WritingWithAI/comments/1y8z5ww/comment/19tf5l0z37z5w/?context=1 .

## Real-inference editorial acceptance

The bounded local inference run exercised transport and structured proposals, but **failed editorial acceptance**. The narrator used first-person narration despite a limited-third-person request and invented a ticket moving from a wall into a hand. The critique was truncated at its token limit. These are observed model failures, not literary improvements.

The engine now flags obvious first-person pronouns outside quoted dialogue for limited-third and objective perspectives, preserves the requested perspective with each revision's metadata, and rejects local completions whose provider reports a token-limit truncation. Immutable metadata stores critique, editorial notes, issue flags and source links per revision; approval refuses revisions with unresolved recorded issues. These checks catch the observed viewpoint/truncation failures. They do not automatically detect an invented physical action. Factual fidelity still needs source comparison and human review. See the bounded-run report in [verification](verification.md).

Author-mode drafting also runs a scoped semantic beat-selection pass, allowing consequential revelations, relationship changes and emotional developments in dialogue to enter scenes. Selected IDs and categories are validated against witnessed canonical events; generated replacement facts are rejected. Global witnessed deadlines remain eligible in local scenes.
