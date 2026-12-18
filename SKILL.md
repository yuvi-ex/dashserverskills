---
name: persona-metrics
description: Derive the metrics a persona needs from whatever dataset is loaded, then build a dashboard from them. Works for any persona and any schema — nothing is looked up from a list. Use when a request names a role rather than naming metrics or SQL, such as "build a dashboard for the CFO", "what should ops see from this data", or "make a view for our warehouse shift leads".
---

# Persona-driven metric derivation

## What this is

A **procedure**, not a catalogue. There is no file of pre-written CFO metrics,
because a catalogue only answers for the personas someone remembered to write
down, on the schemas they had in mind. This derives the answer for an arbitrary
persona against an arbitrary dataset.

Read that as a constraint on you: never satisfy a persona request by recalling
metrics that "a CFO usually wants". Run the pipeline against the data in front
of you.

## The pipeline

Six stages. Stages 3 and 5 are code because they are where a plausible wrong
answer is easy to produce and hard to notice. Stages 1, 2 and 4 are judgement
and are yours.

### 1. Resolve the persona onto axes  → `references/persona-axes.md`
Personas are infinite; the axes that decide dashboard shape are five. Never
match a job title against a list.

### 2. Elicit decisions  → `references/persona-axes.md`
Write 2–5 decisions in the form
*"Given `<signal>`, I will `<action>` on `<object>` within `<horizon>`."*
If the sentence will not complete, it is not a decision and any metric
supporting it is decoration. Then declare, per decision, the **semantic roles
its subject requires** — a revenue decision requires a monetary role. This is
what stops a revenue persona being served survival flags.

### 3. Profile the dataset  → `assets/profile_schema.py`
```bash
python assets/profile_schema.py <SCHEMA> --json card.json
```
Produces a **schema card**: every column's semantic role, additivity class and
the evidence for both; each table's role and grain; an inferred and
data-verified join graph; capabilities and gaps. It re-types text columns from
their contents, because uploaded files routinely carry numbers and dates as
strings. Read `references/semantic-roles.md` to interpret it.

**The card is the only thing you may consult about a dataset.** Not table names,
not your memory of a similar schema.

### 4. Derive and check coverage  → `assets/derive_metrics.py`
```bash
python assets/derive_metrics.py --card card.json --persona persona.json
```
Composes candidate metrics from the grammar, refuses what the data cannot
support, and enforces the additivity legality matrix so an illegal aggregation
cannot be emitted. Exit code 3 means refused. Then apply
`references/coverage-checklist.md` yourself.

### 5. Validate signal  → `references/signal-check.md`
Run each surviving metric against the data. A metric that is flat across every
dimension and every period is noise. Cut it, and report the finding.

### 6. Build  → `assets/prelude.py`, and the `dash-server` skill
Scaffold with `app_create_exasol_dashboard` **before** writing the built
files: the builder does not emit `dash_server_exasol.py` and app creation
fails without it. Prerequisites and the full recipe → `DEPLOY.md`.

If the build prints that no model key is configured, tell the user — the
Ask-the-data panel falls back to keyword matching, and the key is theirs to
supply with `setup_llm_key.py`. Never use a key of your own on their behalf,
and never ask them to paste one into a chat.

After every deploy, and after any kit reinstall or update, run
`python <skill-dir>/repair_ask_runtime.py`. A reinstall rebuilds dash-server's
Python and drops `anthropic`, and every health probe still passes. The Ask panel
then says "Model unavailable". The script checks for the package and reinstalls it
pinned, so nothing else in the server's environment changes. Never pin `dash`,
`plotly` or `pyexasol` in an app's requirements.txt: dash-server refuses the whole
install when a pin excludes the version it runs on.

### The look, units and federated sources  → `assets/exa_board.py`

Every generated dashboard uses the Exasol house look from `exa_board.py`, which
`build_dashboard.py` copies into the workspace: brand bar with the Exasol logo,
white headline card (one number, its move, the recommended move, and an "At a
glance" list of facts with share bars),
KPI strip, Insights | Action plan (priority + owner, tick-off), 2×2
charts, tables, and "Not derivable from this dataset". Navy `#002E40` with ONE
green accent `#5FC33B`, Figtree + JetBrains Mono. Do not restyle a generated app;
change `exa_board.py` so every dashboard changes together.

- **Currency: never guess a symbol.** The builder shows one only when a currency
  column holds exactly one ISO code (`EUR` → €) or you pass `--currency '$'` because
  the user said so. Otherwise amounts stay bare and a note under the KPI strip
  says the source records no currency. A column with several codes gets no symbol
  and the note names them (amounts are not converted).
- **Ask panel is opt-in** (`--ask`): off by default, so no key warning on the page.
- **No fake comparisons.** "vs prior" shows only when the data covers the whole
  prior window; a year of data has no prior year, so the tiles show no pill.
- **Readable text.** Secondary text is dark slate (`#3F5562`/`#4A5C67`), never the
  faint grey on the tinted header band.
- **Virtual schemas.** When the schema is a virtual schema (Databricks, Snowflake
  …) every round trip costs ~6 s, so the builder caches each query result per
  filter combination for 10 minutes (`--cache-minutes` overrides; 0 disables).

## Non-negotiables

- **Refuse rather than substitute.** If the persona's subject is not in the
  data, stop and say so. → `references/refusal.md`
- **Additivity decides aggregation.** Never sum a rate, a level across time, or
  an attribute across a join. The matrix in `derive_metrics.py` is the authority.
- **State the gaps.** A derivation that cannot list what the dataset cannot
  answer has not finished.
- **Anything guessed is labelled.** Low-confidence classifications carry the
  check a human needs to make. Never launder them into confident output.
- **Scale changes the query, never the metric.** → `references/scale-patterns.md`
