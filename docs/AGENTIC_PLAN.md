# Agentic Band-Deck Plan

> **Status:** Phases 1–5 implemented (skill layer, deterministic G1 flow, optional AI assist, G2 fix flow with approval, G3 setlist build with order suggestion, G4 source and rights review export, and Phase 5 offline evaluation, prompt-injection guards, retries, and limits).
> **Goal:** Add an optional agent layer on top of the current pipeline. Agents use small skills to reach user goals. The current deterministic flow stays as the fallback when AI is off, missing, or fails.

---

## 1. What the platform must do

These are the user goals the product serves. Each goal must work with AI off.

| Goal | User result | Main steps |
|---|---|---|
| **G1 — Make a deck** | A ready-to-project deck for one song | Parse request → find song → collect metadata and chart → normalise → transpose → plan arrangement → build and validate deck → preview, save, download |
| **G2 — Fix or improve a deck** | A saved or open deck with fewer errors | Validate → find overflow, missing metadata, bad chords, missing sections → propose edits → re-validate → apply on approval |
| **G3 — Build a set** | One compiled deck for a concert or rehearsal | Pick saved songs → propose order → compile → download |
| **G4 — Check sources and rights** | A clear review list before use | List sources, confidence, licence status, and items that need human review |

G1 is the first target. G2–G4 build on the same skills.

---

## 2. Design rules

1. **Deterministic core first.** Existing Python utilities remain the source of truth for parsing, transposition, validation, rendering, storage, and compilation.
2. **Agents propose and coordinate. Tools change data.** An agent never writes final chord data, licence facts, or HTML by free text. It calls a skill or a tool, and the tool validates the result.
3. **Every AI step has a fallback.** A failed model call, a missing key, a timeout, or an invalid response falls back to the deterministic path for that step, not the whole run.
4. **No silent fallback.** Each step result records `source: deterministic` or `source: deterministic-fallback`, with a short reason.
5. **No invented facts.** Missing lyrics, chords, authors, licence numbers, keys, BPM, time signatures, or copyright details become `unknown` or a review item. Lyric text is never rewritten.
6. **Human approval for side effects.** Saving, overwriting, downloading, and compiling run only after the user asks or approves.
7. **Scraped text is untrusted data.** Agents must ignore instructions found in web pages or song text. The model never chooses or calls tools directly. The runtime selects a fixed skill path for each goal, and each skill runs one deterministic executor. Skill manifest `tools` lists are descriptive metadata, not model-callable tools. Add an enforced tool allow-list before adding any model-selected tool calling.
8. **AI mode is visible.** The app shows when a result came from AI, deterministic code, or fallback.

### AI modes

| Mode | Behaviour |
|---|---|
| `off` (default) | Current deterministic flow only. No AI code runs. |
| `assist` | Optional AI help on fixed steps in the G1-G4 pipeline: request parsing, candidate checks, metadata extraction, arrangement suggestions, fix notes, and setlist order suggestions. Deterministic code checks every result, and side effects stop at approval gates. |
| `agent` | Currently an alias for `assist`. It uses the same plan, skills, AI roles, checks, limits, and approval gates. It does not select or call tools by itself. |

Mode comes from `BAND_DECK_AI_MODE`. An unset value means `off`.

Both `assist` and `agent` currently behave the same. The model never picks a skill or calls a raw tool, shell command, or HTTP endpoint. The runtime picks the skill path from the goal, and each skill has one fixed executor. Skill manifest `tools` entries list the utilities that the skill wraps; they are not tools that the model can call. If future work lets the model choose tools, add an enforced per-skill allow-list and limit that new behavior to `agent` mode.

---

## 3. System components

```
Browser (goal box + existing editor)
        │
        ▼
Flask routes (thin)  ──►  Run manager  ──►  Conductor / Planner
                                             │
                                             ├── Skill registry (contracts)
                                             ├── Agents (limited skill sets)
                                             ├── LLM adapter (optional, provider-neutral)
                                             ├── Deterministic tools (existing src/utils)
                                             ├── Run log and artefacts (data/runs/<id>.json)
                                             └── Policy and validation gates
```

| Component | Purpose |
|---|---|
| **Run manager** | Creates a run, stores state, enforces time and cost limits, and exposes progress and results. |
| **Conductor** | Turns a goal into an ordered plan of skill calls. Chooses AI or deterministic path per step. Stops and asks when input is ambiguous. |
| **Skill registry** | One manifest per skill with input/output schema, tool list, checks, fallback, and stop conditions. |
| **Agents** | Named workers with a clear goal, a fixed set of allowed skills, and a prompt or policy. They do not call raw shell or arbitrary HTTP. |
| **LLM adapter** | One small interface (`complete_json`) over an OpenAI-compatible HTTP API. Provider and model come from environment variables. Missing config disables AI. The model does not choose or call tools. |
| **Tools** | Thin wrappers over existing utilities and strict endpoints. Each returns typed data or a typed error. |
| **Run store** | `data/runs/<run_id>.json` plus artefact references. Records step, inputs, outputs, model, prompt version, duration, and fallback reason. Never stores API keys. |
| **Policy gates** | Schema checks, chord grammar checks, arrangement reference checks, licensing review flags, and approval gates. |

Suggested code layout: `src/agents/` for the runtime and agent definitions, `src/agents/skills/` for skill contracts and tool wrappers, and existing `src/utils/` import paths kept stable as facades over the shared `band_deck_core/` package. Route handlers call one run-manager function.

---

## 4. Skill contract

Each skill is one small, testable unit. The registry entry has these fields:

```yaml
name: chart-normalise
version: 1
goal: Convert a raw chart into sectioned ChordPro and sourced metadata.
inputs: { raw_content, metadata_hint, source }
outputs: { sections, warnings }
tools: [chordpro_parser, yaml_converter, schema_validate]
ai_role: Extract sections and chord positions from messy text only.
ai_allowed: true
checks: [valid_chord_grammar, lyrics_text_preserved, schema_valid]
fallback: deterministic parse; else fail with a clear error
stop_if: [no_sections, ambiguous_section_labels]
side_effects: none
```

Skills fall into two groups:

- **Pure skills** (`chart-normalise`, `transpose-key`, `deck-validate`, `deck-build`, `library-store`, `setlist-compile`) are deterministic. AI may later add helper output, but it does not own the result.
- **AI-assist skills** (`request-intake`, `song-research`, `metadata-source`, `arrangement-plan`) can use a model for ambiguity, extraction, or suggestions. Each has a deterministic fallback.

---

## 5. Essential skills

| Skill | Goal | Input → output | Deterministic core (today) | AI role (optional) | Fallback |
|---|---|---|---|---|---|
| `request-intake` | Turn a free-text request into a structured request | Text → `DeckRequest` (title, artist, key, style, outputs, notes) | Existing form fields; simple parsing | Parse natural language, detect missing fields | Ask the user or keep form defaults |
| `song-research` | Find the best matching song source | `DeckRequest` → candidates + source records | `search.py` scraper, `/api/search` | Rank candidates, resolve title/artist matches, find alternate public source URL | Use the current registered scraper; stop if none |
| `metadata-source` | Fill authors, licence, copyright, key, BPM, time signature, capo | Candidate + hints → metadata + sources | Page metadata, `yaml_api.py` | Extract facts from supplied source pages; never guess | Leave fields empty/`unknown` and flag review |
| `chart-normalise` | Turn raw chart text into sectioned ChordPro | Raw content → canonical sections + warnings | `chordpro_parser.py`, `yaml_converter.py`, skill package parser | Extract messy or unusual layouts | Existing parser; fail if no valid section |
| `transpose-key` | Move chords to the requested key | Sections + keys → transposed sections | `chord_parser.py` | **None** | Deterministic only |
| `arrangement-plan` | Propose or check section order | Sections + request → ordered sequence + source | `arrangement_engine.propose_arrangement`, validation | Suggest arrangement for an explicit draft request; explain a user edit | Deterministic proposal; preserve user order when given |
| `deck-build` | Produce canonical YAML, Marp, and HTML/PDF | Song + render options → deck artefacts | `yaml_models.py`, skill package generator, `marp_generator.py`, `html_renderer.py` | **None** in the first version | Deterministic only |
| `deck-validate` | Check schema, chords, arrangement, fit, licence, review items | Song + rendered deck → errors, warnings, review list | `song_validator.py`, schema validation, overflow estimate | Rewrite warnings into plain-language fix suggestions | Deterministic results only |
| `library-store` | Save, update, and download saved slides | Song + formats → slide metadata | `slide_storage.py` | **None** | Deterministic only |
| `setlist-compile` | Build one HTML deck from saved slides | Ordered slide IDs → compiled HTML | `compiler.py` | Suggest an order only when asked | User-supplied order; deterministic compile |

### Reuse of the existing skill package

`band-deck-slide-generator/` already defines the pipeline, canonical schema, render options, and validation checklist. This plan uses it as the **canonical contract** for the deck-building skills. The adapter work in `docs/SKILL_INTEGRATION.md` Phase 1 is a prerequisite for `deck-build` and `chart-normalise`.

---

## 6. Agents and their steps

Each agent has one goal, a short list of allowed skills, and an exit condition. Agents do not run forever. The conductor sets a step limit and a time limit.

### A1. Conductor (Planner)

**Goal:** Reach the user's goal with the fewest steps, using AI only where it adds value.

**Steps:**
1. Read the user goal and current state (open deck, saved slides, mode).
2. Call `request-intake`. If required fields are missing or two songs match, ask the user and stop.
3. Build a plan from the goal catalogue (G1–G4), listing skill calls and AI/deterministic choice for each.
4. Run steps in order. On a step error, use that skill's fallback. If the fallback also fails, stop and report.
5. Before a side effect, ask for approval.
6. Return the preview, validation summary, review items, and run trace.

**Exit conditions:** deck previewed or saved; or a clear question/error.

### A2. Research Agent

**Goal:** Find a trustworthy chart and metadata for the requested song, with sources.

**Steps:**
1. Call `song-research` to get candidates and source records.
2. If no candidate or several candidates are close, stop and ask.
3. Call `metadata-source` with the chosen source. Record a source and confidence for every field.
4. Return the raw chart, metadata, source list, and any review flags.

**Rules:** Never invent missing facts. Flag every internet-sourced lyric/chord set for licence review. Stop if the only source cannot be cited.

### A3. Music Preparation Agent

**Goal:** Turn a raw chart into a clean, playable song structure.

**Steps:**
1. Call `chart-normalise`. Check chord grammar and that lyric text is unchanged.
2. If a target key was requested, call `transpose-key` and record from-key and to-key.
3. Call `arrangement-plan`. Preserve a supplied order; mark a generated draft as `generated`.
4. Return sections, arrangement, and warnings.

**Rules:** Never change lyrics. Never transpose silently. Keep chord/lyric pairs together.

### A4. Deck and Review Agent

**Goal:** Build the requested deck and tell the user what needs a human check.

**Steps:**
1. Call `deck-build` with style and render options.
2. Call `deck-validate`.
3. If errors exist, return them with a proposed fix list. Apply fixes only after approval, then validate again.
4. Produce a review summary: sources, metadata gaps, licence status, overflow, and unresolved arrangement items.
5. Ask before save, download, or overwrite.

**Rules:** AI can explain the issues. It cannot mark a licence as approved or hide a warning.

### A5. Library Agent (later phase)

**Goal:** Organise and compile saved songs into sets.

**Steps:**
1. List saved slides.
2. Resolve the requested songs to slide IDs. Ask if a match is unclear.
3. If the user asks for an order suggestion, propose one; otherwise keep the given order.
4. On approval, call `setlist-compile` and return the file.

---

## 7. G1 flow with fallback example

Goal: *"Make a musician deck for Amazing Grace in G."*

| Step | Skill | AI path | Fallback |
|---|---|---|---|
| 1 | `request-intake` | Extracts title, key, style | Form defaults + simple parse |
| 2 | `song-research` | Ranks matches | Current source lookup |
| 3 | `metadata-source` | Extracts facts from the page | Page metadata only; unknown fields flagged |
| 4 | `chart-normalise` | Repairs unusual layout | Existing parser |
| 5 | `transpose-key` | Not used | Deterministic |
| 6 | `arrangement-plan` | Proposes draft if asked | Current arrangement engine |
| 7 | `deck-build` | Not used | Deterministic |
| 8 | `deck-validate` | Rewrites fix notes in plain words | Deterministic warnings |
| 9 | `library-store` | Not used; approval required | Deterministic |

If step 3's model call fails, step 3 returns page metadata and a "needs review" flag. Steps 4–9 continue. The run shows "step 3 used fallback".

---

## 8. Fallback rules

Fall back for one step when any of these is true:

- AI mode is `off`, or the model key/config is missing.
- The model call errors, times out, or returns invalid JSON that fails schema checks after one retry.
- The model result conflicts with a deterministic check, such as an invalid chord or a missing section reference.
- Confidence is below the threshold set for that skill.
- The request is ambiguous and the deterministic path can still produce a safe result.

Do **not** use AI fallback for transposition, rendering, storage, compilation, or licence approval. Those are always deterministic.

---

## 9. API, data, and UI surface (proposed)

| Piece | Proposal |
|---|---|
| `POST /api/agent/plan` | Body: user goal + current context. Returns a plan and questions; no side effects. |
| `POST /api/agent/runs` | Starts a run. `assist` and `agent` currently use the same behavior. Returns `run_id`. |
| `GET /api/agent/runs/<id>` | Returns status, step list, results, fallback markers, and review items. |
| `POST /api/agent/runs/<id>/approve` | Approves one pending action (save, overwrite, download, compile). |
| Run record | `data/runs/<run_id>.json`: goal, mode, plan, steps, sources, fallback reasons, artefacts, timestamps. |
| Skill manifests | Declared in Python or YAML under `src/agents/skills/`; validated by tests. |
| UI | A goal input and run panel above the existing editor. The current form and editor stay unchanged. |

Existing endpoints and saved-slide files stay unchanged in the first phases.

---

## 10. Phased steps

### Phase 0 — Decide the first slice and provider

- Confirm G1 as the first goal and the approval rule.
- Choose an OpenAI-compatible provider or decide to use a local model later.
- Add config names for mode, base URL, API key, and model; add an ADR.

### Phase 1 — Skill layer, no AI yet (done)

- Add skill manifests, registry, typed results, and policy checks.
- Wrap existing deterministic utilities as the ten skills.
- Add run records and `POST /api/agent/plan` using deterministic planning only.
- Add the adapter to the canonical skill package from `docs/SKILL_INTEGRATION.md` Phase 1.

**Done when:** existing tests pass, every skill has a contract test, and a G1 plan runs end to end with AI off.

### Phase 2 — First agent slice (G1 assist) (done)

- Add the LLM adapter and a fake provider for tests.
- Add Conductor + Research Agent in `assist` mode.
- Add the goal input and run panel in the UI.
- Show sources, AI/fallback labels, and review items on the preview.

**Done when:** a free-text G1 request produces a validated preview. With AI off or a failing model, the same request uses the deterministic flow and is marked as fallback.

### Phase 3 — Improvement and review agents (done)

- Add Metadata Sourcing and Arrangement suggestions with validation.
- Add plain-language fix notes from `deck-validate`.
- Add G2 (fix a deck) with approval before edits.

**Done when:** every AI-proposed change is validated by a deterministic tool before the user can apply it.

### Phase 4 — Library and setlist goal (G3/G4) (done)

- Add Library Agent, order suggestions, and setlist compilation on approval.
- Add source/rights review summary export.

**Done when:** saved slides resolve without guessing, an AI order suggestion must be a full permutation (else fallback), and no deck is compiled and no review file is written before approval.

### Phase 5 — Evaluation and hardening (done)

- Build a fixed offline set of song requests and fixtures (`src/agents/eval_fixtures.json`).
- Measure match rate, validation pass rate, edit count, fallback rate, latency, and cost (`src/agents/evaluation.py`).
- Test prompt-injection cases from scraped pages (`src/agents/guardrails.py`, `tests/test_agent_hardening.py`).
- Add step/time/cost limits and retry rules (`src/agents/config.py`, `llm.py`, `runtime.py`).

**Done when:** the offline fixtures report all six measures without network or Marp calls, prompt-injection tests pass, and step, time, AI call, and AI cost limits stop the run or fall back per step with clear labels.

---

## 11. Tests and success measures

| Check | Pass condition |
|---|---|
| AI off | Current app tests and flows still pass; no AI call is made. |
| Fallback drill | With a forced model failure, each AI step falls back and the run finishes with fallback labels. |
| No invented content | Tests confirm missing metadata stays empty/`unknown` and lyrics are byte-identical after normalisation. |
| Validation gate | No AI-produced change reaches preview/save without passing schema, chord, and arrangement checks. |
| Instrumentation | Tests use a fake provider; no real network calls. |
| Product measures | Song match correct; validation pass with few manual edits; fallback rate low; latency and cost within set limits. |

---

## 12. Open decisions

1. **First slice:** G1 (one song → deck) is recommended. Confirm before Phase 1.
2. **Approval rule:** recommend approval before save, overwrite, download, and compile; no approval needed for a preview.
3. **Provider:** choose an OpenAI-compatible provider now, or keep AI off until Phase 2 starts.
4. **AI boundary:** recommend AI for intake, research, metadata extraction, arrangement suggestions, and plain-language notes. Keep transposition, rendering, validation verdicts, licence, storage, and compile deterministic.
