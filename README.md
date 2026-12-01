# Castastrophe

**Autonomous fictional characters. One shared world. Absolutely no agreement about the plot.**

Castastrophe is a Python multi-agent storytelling engine built on [Evennia](https://www.evennia.com/). Characters perceive a MUD world, make decisions in independent LLM contexts, and attempt real world actions. A separate director can apply scenario-defined pressure. A narrator selects consequential moments for prose; a human decides what belongs in the manuscript.

This grew out of a simulation that enthusiastically turned an urban fantasy opening into a financial audit. The response is a more useful creative instrument: persistent identities, conflicting goals, consequential actions, playable characters and an actual editorial workflow.

## Architecture

```mermaid
flowchart TD
    S[Scenario and character sheets] --> W[Evennia world: authoritative mutable state]
    W --> P[Actor-specific observation snapshots]
    P --> A[Parallel inference: independent contexts]
    A --> V[Validated proposals and conflict resolution]
    V --> W
    H[Human roleplay and character takeover] --> W
    W --> E[Append-only event history]
    E --> B[Consequential beats and viewpoint scene selection]
    B --> N[Narrator]
    N --> C[Editorial critique and targeted revision]
    C --> R[Human review]
    R --> M[Approved manuscript]
    E --> D[Separate bounded director]
    D --> I[Eligible scenario world events]
    I --> W
```

Rooms, exits, inventories, character locations, clocks and pressures belong to Evennia. Narrative metadata has its own SQLite store. Inference workers receive copied observations; database operations and world changes stay on the Evennia reactor thread. The engine does not run a second spatial simulation.

The import package remains `novel` to preserve the existing manual refactor. Main entry points are `novel.cli`, `novel.engine.simulation`, `novel.world` and `novel.infra`.

## Install and create a world

Requires Python 3.12 or newer, [uv](https://docs.astral.sh/uv/), and the dependencies in `uv.lock`.

```sh
git clone https://github.com/yohanesyuen/castastrophe.git
cd castastrophe
uv sync
uv run castastrophe --help
uv run castastrophe init-game runtime/harbour --scenario examples/last-ferry.json
```

Initialise the generated Evennia game using the activated project environment:

```sh
# From the repository root:
source .venv/bin/activate
cd runtime/harbour
evennia migrate
evennia createsuperuser
evennia start
```

Connect with the [Evennia web client](http://localhost:4001/webclient/) or a telnet MUD client at `localhost:4000`, then log in with the account you created. See [Evennia's running guide](https://www.evennia.com/docs/latest/) for server administration. The generated settings wire in Castastrophe's character and account command sets and service hooks; autonomous execution starts paused.

## Providers and autonomous simulation

Two existing provider integrations are retained:

- **OpenAI Responses:** streamed output, `store=False`, low reasoning effort and bounded request time. Set `OPENAI_API_KEY` in your shell.
- **Local OpenAI-compatible chat completions:** streamed output and removal of Qwen-style thinking wrappers. Set `NOVEL_PROVIDER=local`, `NOVEL_BASE_URL` and `NOVEL_MODEL` for your server.

```sh
# Example local endpoint; choose a model your server actually provides.
export NOVEL_PROVIDER=local
export NOVEL_BASE_URL=http://localhost:1234/v1
export NOVEL_MODEL=your-local-model
```

Provider keys and runtime state are not included in the repository. Prefixes remain stable while dynamic observations are appended separately. Actor memories are compacted and stored per character. Failed inference does not become a successful world action.

The in-world `sim` command controls the simulation (Builder permission):

```text
sim status
sim resume
sim pause
sim step
```

Resume runs autonomous rounds; pause stops scheduling new rounds; step advances one bounded round while paused. World-time waits and scenario deadlines produce consequences without requiring every round to become prose. Actor inference runs in parallel; competing actions are validated against current world state before execution.

## Interactive roleplay

Take control of an existing character and later return it to its agent:

```text
sim takeover mei
act {"kind":"move","target":"shed-door"}
act {"kind":"take","target":"ticket"}
sim release
```

`act` uses the same validated action mechanics as autonomous actors. Taking over an actor invalidates its pending agent proposal. Releasing returns control to its agent without deleting the character's world position. Other actors keep their independent observations and memories. You can pause the scheduler and intervene one step at a time, or leave the remaining cast autonomous while you play.

Keep the game bound to trusted local access until you configure Evennia account permissions and network deployment for your environment.

## Author and editorial mode

Author commands operate on the generated game's narrative database. Run these from the repository root, with the game stopped when performing offline editorial work if you want a stable snapshot:

```sh
uv run castastrophe --metadata runtime/harbour/story.sqlite3 events --limit 30
uv run castastrophe --metadata runtime/harbour/story.sqlite3 identity mei
uv run castastrophe --metadata runtime/harbour/story.sqlite3 draft opening --pov mei --location jetty
uv run castastrophe --metadata runtime/harbour/story.sqlite3 inspect opening
uv run castastrophe --metadata runtime/harbour/story.sqlite3 revise opening --notes "Keep the cost of leaving in focus. Compress the repeated warning."
```

Drafting selects consequential events witnessed by the chosen viewpoint character, calls the narrator, obtains a critique and creates a targeted revision. Nothing is automatically approved. Inspect the exact revision, its source events and critique. Then record your decision:

```sh
uv run castastrophe --metadata runtime/harbour/story.sqlite3 review opening approve --revision REVISION_ID --reviewer "Your name" --note "Read against the source events."
uv run castastrophe --metadata runtime/harbour/story.sqlite3 export opening --output runtime/approved-chapter.md
```

Use `reject` or `revise` instead of `approve` when appropriate. Approval belongs to an exact revision; editing the scene requires a new decision. Draft and review histories remain separate from approved exports. `--perspective limited-third`, `first-person` or `objective` configures drafting perspective. `evaluate FILE` prints transparent narrative diagnostics.

## Scenario and character configuration

`examples/last-ferry.json` is a synthetic Singapore-inspired harbour: a departing ferry, rising water, one ticket and three incompatible goals. Mei is a former paramedic and mechanic, Rafi a wary ticket seller, and Evelyn an institutional adversary with her own incentives. They may fail, refuse, bargain or change their minds.

Scenarios define rooms, exits, objects, actors, pressures and character sheets independently from engine code and runtime databases. For example:

```json
{
  "id": "jetty",
  "name": "Rain-soaked jetty",
  "description": "The last ferry sounds its horn. Water creeps over the boards."
}
```

A character sheet includes more than a voice instruction:

```json
{
  "id": "mei",
  "name": "Mei Tan",
  "history": "A former paramedic now repairing bicycles.",
  "occupation": "bicycle mechanic",
  "values": ["care", "practical honesty"],
  "fears": ["being too late"],
  "short_term_objectives": ["get the stranded child to safety"],
  "speech_register": "plain direct English, warm when nervous",
  "contradictions": ["protects strangers but avoids asking friends for help"],
  "secrets": ["has already spent the fare"]
}
```

The full schema also supports formative experiences, expertise and limitations, prejudices, aspirations, relationships, vocabulary, cadence, conversational habits, emotional tendencies, private knowledge and misconceptions. Before first starting a world, `castastrophe --metadata runtime/harbour/story.sqlite3 generate-identity examples/last-ferry.json mei` can elaborate a scenario seed once and persist it. It refuses to overwrite an established identity. Singapore dialogue follows individual background and context; the engine does not require every character to use Singlish.

## Tests and narrative validation

```sh
uv run pytest
uv run python -m django test tests --pattern=test_evennia_world.py --settings=novel.world.test_settings --noinput
uv run ruff check src tests scripts
```

See [verification](docs/verification.md) for integration commands and the bounded real-inference run, [narrative methodology](docs/narrative.md) for before/after examples and diagnostic limits, and the [criticism-to-fix mapping](docs/criticism-mapping.md).

The suite covers scoped knowledge, perceptions, actions, concurrent inference, persistence, takeover and editorial approval. A blinded attribution helper gives an independent judge shuffled, speakerless dialogue and reports accuracy against chance. Exact paragraph duplication, repeated phrasing, procedural vocabulary, timestamps and simulation terminology have explicit diagnostics. Passing these checks establishes behaviour, not good fiction. No machine critique constitutes human approval.

## Current limitations

This is an experimental engine, not a turnkey novel generator. LLM actions and prose can still be implausible or inconsistent. Canonical event provenance, constrained prompts and critiques help a human check continuity; they do not prove semantic fidelity. Dialogue similarity metrics are heuristic. Literary improvement requires reading and creative judgement. The bounded real-inference run failed editorial acceptance: it produced viewpoint drift and an invented physical action. Truncated completions are now rejected and obvious viewpoint drift is flagged, but semantic fidelity still requires review. No sample in this release is presented as an author-approved manuscript.

Existing private worlds and manuscripts are preserved locally, not published or automatically imported into a new Evennia world. Public publication uses a sanitised snapshot; the original bootstrap source remains in local Git history. Character and scenario scope is deliberately small; multiplayer hosting, broad MUD mechanics and provider-scale load testing need further validation.

## Attribution and licensing

[Evennia](https://github.com/evennia/evennia) provides the world engine under its BSD licence. [Twisted](https://twisted.org/) supplies its asynchronous runtime; [Django](https://www.djangoproject.com/) supplies persistence. The project also uses the [OpenAI Python SDK](https://github.com/openai/openai-python), [Pydantic](https://docs.pydantic.dev/), [PyYAML](https://pyyaml.org/), [python-dotenv](https://github.com/theskumar/python-dotenv), [pytest](https://pytest.org/), [Ruff](https://docs.astral.sh/ruff/) and [uv](https://docs.astral.sh/uv/). Dependency licences remain with their respective projects.

No licence was supplied with the original project. This release does not assign a new licence to that existing code; public visibility alone is not a permission grant to redistribute it.

## Legacy migration

See [migration parity and import tools](docs/migration.md). Original story definitions and accepted logs can be extracted through read-only tools; they are not part of the synthetic demonstration release. Characters explicitly configured without sheets are passive NPCs and are not inferred automatically.
