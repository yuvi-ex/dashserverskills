# 2026-12-18: "At a glance" replaces the headline sparkline

- The headline card's right side is now a short list of facts with share bars
  (`exa_board.glance`): best and weakest period, latest against the average, the
  largest group's share, the top-10 share. The sparkline repeated the trend chart
  further down and said nothing on its own.

# 2026-12-17 (later): white headline, Ask opt-in, honest "vs prior"

- The headline card is white like every other section (navy stood out as the odd
  one), with a green top accent, a navy sparkline and a light-green recommended move.
- The Ask-the-data panel is off by default; `--ask` puts it back.
- "vs prior" is shown only when the data covers the whole prior window (new
  `PRIOR_FULL` column in kpi.sql). One year of data printed "+12466.7% vs prior".

# 2026-12-17: the Exasol house look, honest currency, federated cache

- **New look for every generated dashboard** (`assets/exa_board.py`, copied into
  each workspace): Exasol logo and brand bar, navy headline card with sparkline and
  recommended move, KPI strip with ▲/▼ vs-prior pills, Ask panel, Insights | Action
  plan with priority/owner, 2×2 charts, tables. Replaces the warm-paper palette and
  the blue/orange/green/amber chart series.
- **Currency was hard-coded to `$`** on every money-looking column, so euro or rupee
  data read as dollars. Now: symbol only from a single-valued currency column or
  `--currency`; otherwise bare amounts plus a note under the KPIs.
- **Federated sources:** a schema that is a virtual schema gets a 10-minute
  per-filter-combination cache (`--cache-minutes`), because each Databricks or
  Snowflake round trip costs ~6 s and a page runs ~6 queries.
- **Readability:** no faint-grey text on the tinted header band.
- Chart value labels no longer clipped at the plot edge (`156.9K` showed as `156`).

# Ask panel: "anthropic package is not installed" after a kit reinstall

Seen in a live demo on 2026-11-16. The package was missing from dash-server's
Python even though requirements.txt listed it. There were three causes, and the
old error message pointed at none of them:

1. **`build_dashboard.py` pinned `pyexasol>=2.2.2,<3.0`.** dash-server refuses
   requirements that exclude a version it already runs on (it has 3.0.1). The
   whole dependency install failed, so `anthropic` was never installed on the
   current kit. requirements.txt now holds only `anthropic>=0.40`.
2. **A kit reinstall recreates `dash-server-venv`.** That silently drops
   `anthropic`, and dash-server's dependency cache keeps answering `cached`, so a
   plain redeploy cannot restore it.
3. **`except ImportError` reported every failure as "not installed".** That
   included a broken half-install.

Fixes: `llm_sql.py` now repairs itself. It runs `ensurepip` if pip is missing,
does a pinned `pip install` with the running interpreter, calls
`invalidate_caches`, and retries without a restart. It warms up in the
background when the app loads and reports the real error plus the exact
command if the repair fails. New `repair_ask_runtime.py` does the same from
outside, and `preflight.py`/`install.py` run it.

# Batched queries, and one implementation for every platform

Two problems, both measured rather than assumed.

**Profiling was 91% process startup.** Every query was its own `exapump`
process: 63 of them for TPCH, 8.7s, of which 8.0s was spawning. The median
query took 0.12s against a bare `SELECT 1` baseline of 0.13s, so the queries
were free and the process was the whole cost.

1. **`assets/db.py` (new)** batches statements through one process. 200
   statements run in 1.1s where they used to cost ~26s.

2. **Failure had to survive batching.** `exapump` aborts the rest of a batch at
   the first failing statement, and callers depend on a single failed probe
   being survivable — `signal_check.py` tests dimensions that may not be
   comparable. `run_many` records the failed index, re-runs the remainder, and
   repeats: one process when nothing fails, and never worse than the old
   one-process-per-query behaviour when everything does.

3. **`profile_schema.py` runs a fixpoint.** Its queries are not independent —
   the catalog decides which columns get profiled, and text re-typing decides
   which get profiled again — so it walks the whole build collecting SQL,
   batches it, and walks again. Each round resolves one dependency layer.
   **TPCH: 63 processes to 2, 8.7s to 1.9s, card byte-identical.**
   `signal_check.py` does the same in a single pass: **1 process, 0.48s.**

**The skill assumed POSIX.** Three defects were correct on macOS and silently
wrong on Windows:

4. **Encoding.** `build_dashboard.py` emits em-dashes and arrows, and its 12
   `open()` calls named no encoding, so on a cp1252 machine the build died with
   `UnicodeEncodeError` partway through writing `app.py`. Every read and write
   is explicit UTF-8 now.

5. **The key could never be read on Windows.** The generated `llm_sql.py`
   rejected any key file whose `S_IRGRP|S_IROTH` bits were set — but Python
   synthesises `st_mode` as `0o666` for every regular file on Windows, so the
   guard rejected *every* key and told the user to run `chmod 600`, which
   cannot change an NTFS ACL. The check is now POSIX-only.

6. **The SQL guard refused valid SQL.** `EXTRACT(YEAR FROM "T"."C")` was parsed
   as a table reference, giving "reads from schema T, outside this dashboard".
   The `FROM` keyword is blanked inside `EXTRACT`/`SUBSTRING`/`TRIM`/`OVERLAY`/
   `POSITION` before the scan. Cross-schema, unqualified, multi-statement and
   DDL SQL are still refused.

7. **Historical datasets.** The model answered "last year" with `CURRENT_DATE`,
   which on TPC-H falls outside the data and returns an empty table that reads
   like a real answer. The prompt now carries the dataset's own last date.

**Installers: four shell scripts became three Python ones.** `install.sh`,
`preflight.sh` and `setup-llm-key.sh` are replaced by `install.py`,
`preflight.py` and `setup_llm_key.py`, with `get.sh` and `get.ps1` as thin
bootstraps. Python was already a hard dependency, so this is one implementation
instead of one per shell.

8. **`--clipboard` works off macOS.** It was `pbpaste`-only, so the documented
   escape hatch for agent consoles did not exist on Linux, WSL or Windows. It
   now tries `wl-paste`/`xclip`/`xsel`, `powershell.exe Get-Clipboard` under
   WSL, and `Get-Clipboard` on Windows.

9. **Two preflight checks were wrong, not just unportable.** `command -v exakit`
   fails in Git Bash because the launcher is `exakit.cmd`; and the key's mode
   was compared against `-rw-------`, which no Windows file reports. The port
   uses `shutil.which` and skips mode bits where they mean nothing. The port
   detector also now reads only lines naming dash-server — scanning for "a
   port-shaped number" found the database's 8563 and declared dash-server down.

10. **`python3` is no longer assumed.** On Windows that name can resolve to the
    Microsoft Store stub; `sys.executable` is the interpreter already running.

`DEPLOY.md` gains a platform table and documents one defect this repo cannot
fix: dash-server's `sql_smoke` probe compares OS-separator paths against
forward-slash config keys, so `app_deploy_draft` is blocked on Windows. Build,
check that `data_layer` passes, then `app_promote_revision`.

# One line from nothing to ready, and four lines of output

`git clone` cannot collect the key. Git has no post-clone hook — by design,
since it would make every clone remote code execution — so no amount of work
inside the repo makes a bare `git clone <url>` prompt for anything. The clone
has to happen inside something that can also ask.

1. **`get.sh` (new).** `sh -c "$(curl -fsSL .../get.sh)"` clones, asks for the
   key hidden, installs, verifies, prints four lines. Git's progress output is
   collapsed to one redrawn percentage line instead of its six-line preamble.

2. **The prompt reads `/dev/tty`, not stdin.** A controlling terminal can be
   opened directly even when stdin is a pipe, which is what lets the bootstrap
   above still ask interactively. Where there is no controlling terminal the
   open fails immediately with ENXIO rather than blocking, so it is safe to
   attempt everywhere.

3. **`read` at EOF aborted the script.** Under `set -e`, Ctrl-D made `read`
   return non-zero and the script exited 1 having printed nothing and written
   nothing — indistinguishable from a crash. EOF is now treated as an empty
   line, which is a skip.

4. **Echo is disabled before the prompt is drawn**, not after, so input typed
   ahead of the prompt is not echoed in the clear.

5. **Quiet by default.** `install.sh` prints two lines; `--verbose` restores the
   old step-by-step output and `--quiet` silences it. The key script gained
   `--quiet` so its guidance does not leak through, and a bad key value now
   exits 3, distinct from 2 for "no terminal", so the summary can say which
   happened.

6. **"all checks passed" was reported when checks had not passed.** `preflight.sh`
   exits 0 on a warning, so testing its exit status called a missing key a pass.
   The warning lines are counted instead, from a single run.

Verified on a real pty (`pty.fork`, typing only after the prompt appears): the
key is not echoed, the file is written `0600`, its contents match exactly, and
the exit code is 0. The non-interactive routes were re-tested for two-line
output in all three outcomes — key stored, no terminal, bad value.

# The key can now be collected without a terminal

The previous round fixed a script that *lied* about not reading input, but left
the underlying dead end: a hidden TTY prompt was the only way in. Claude Code's
`!` prefix and its Bash tool both hand the script a pipe, so from an agent
console the honest refusal was still a refusal, and `install.sh` skipped the key
entirely. Text-to-SQL stayed on keyword matching with no reachable way forward.

The constraint was never "the key needs a terminal". It is "the key must not
transit a chat transcript", since one that does has to be rotated. That rules
out *typing* the key into a console, not every non-TTY route.

1. **`setup-llm-key.sh` — four intake routes.** The TTY prompt as before, plus
   `--clipboard` (via `pbpaste`), `--key-file PATH`, and piped stdin
   (`pbpaste | setup-llm-key.sh`). None requires the key to be typed where it
   would be captured, and none passes it as an argument — arguments are visible
   in `ps` and land in shell history. `umask 077` + `chmod 600` unchanged.
   `--force` replaces an existing key; without a TTY to confirm on, an existing
   key is left alone rather than silently overwritten.

2. **Piped stdin needs a real pipe.** `[ ! -t 0 ]` is also true for a *closed*
   descriptor, where `cat` blocks forever. The stdin route now additionally
   requires `[ -p /dev/stdin ] || [ -f /dev/stdin ]`; a closed descriptor falls
   through to the message naming the routes that work. Caught by testing
   `./setup-llm-key.sh --force 0<&-`, which hung for two minutes.

3. **Whitespace is trimmed.** A clipboard or file copy carries a trailing
   newline, which `read_key()` would otherwise pass to the API padded.

4. **`install.sh` forwards the flags** and no longer skips the key when stdin is
   not a terminal. It interprets nothing itself, so the two scripts cannot drift
   on what they accept.

5. **The in-app notice named the one route that could not work** where it is
   read. The banner and the post-build CLI notice now lead with
   `--clipboard`, mention `--key-file`, and keep the "don't paste it into a
   chat" warning as the reason rather than as a dead end.

Verified in a sandboxed `EXAKIT_HOME`: stored via pipe, refused an existing key
without `--force`, replaced with `--key-file --force`, rejected a non-`sk-ant-`
value, handled an empty pipe and a closed descriptor, and a full `install.sh`
run from a pipe installed the skill, stored the key, and turned preflight's
`model key present and owner-only` check green.

# Install is now one command, and the key prompt happens at install time

Three defects, all with the same root: the model key was documented rather than
collected, so it was routinely never set.

1. **`install.sh` (new).** Clone then run it in a terminal. It installs the
   skill where the agent looks for it — `DEPLOY.md` noted that `.claude/` is
   gitignored so cloning does not deliver the skill, and left the reader to
   solve it — then prompts for the key with the input hidden, then runs the
   preflight. One command from clone to ready.

2. **`setup-llm-key.sh` reported success when it could not read input.** Under a
   non-TTY stdin (an editor or agent console) `read` returns an empty line
   immediately, so the script took its "user pressed Enter to skip" branch and
   exited 0. Indistinguishable from a deliberate skip. It now detects
   `[ ! -t 0 ]`, explains that a hidden prompt needs a real terminal, prints its
   own absolute path, writes nothing, and exits 2.

3. **The in-app notice pointed at `./setup-llm-key.sh`.** A relative path, shown
   in a browser, with no working directory — unusable. `build_dashboard.py` now
   threads the repo-root absolute path into the generated app as
   `SETUP_KEY_CMD`, and the notice says the command must be run in a real
   terminal.

**`preflight.sh` (new)** checks exapump, the `starter-kit` profile, dash-server's
HTTP page, its MCP control plane, the key file and its mode, and python3 —
each with the exact fix command. Exit 0 ready, exit 1 blocking.

The key is never collected through an agent: a hidden prompt cannot be read
without a TTY, and a key pasted into a transcript has to be rotated.

Verified on 2026-08-26: install into a temp skills dir, non-TTY key step refuses
cleanly, preflight passes 5/6 with the key warning, `support-manager` rebuilt and
redeployed as revision 3 — healthy, 0 failed probes, new notice text confirmed in
the live `_dash-layout`.

# persona-metrics — changes, 2026-08-26

Eleven fixes to the metric-derivation pipeline, found while building three
dashboards (Global Superstore sales, Global Superstore fulfilment, Titanic).
Every one is a defect in the generator, not in a single dashboard, so each
applies to whatever is built next.

## Correctness — wrong numbers reached the page

1. **`build_dashboard.py` — a derived rate was summed.**
   Persona-declared measures were pushed into `self.measures` regardless of
   additivity, so a `non_additive` measure emitted `SUM("Profit"/"Sales")` —
   the one aggregation the skill's own additivity matrix forbids. Non-additive
   derived measures now route to `self.rates` and are averaged.

2. **`build_dashboard.py` — the margin insight divided by a subset of revenue.**
   `revenue` was chosen by first name containing "sales", which matched
   `Loss-making sales` before `Sales`, reporting margin as 62.2% instead of
   11.7%. Selection now prefers an exact name, then the largest candidate.

3. **`build_dashboard.py` — every rate was formatted as a percentage.**
   Rate tiles were hardcoded to `:.1%`, so an average of 4.24 *days* displayed
   as "424.4%". Rates now format by their declared kind; the `monetary_rate`
   role maps to percent so discounts still read 14.3%, not 0.14.

## The chat panel produced broken or misleading SQL

4. **`build_dashboard.py` — derived measures were quoted as columns.**
   The fallback built `SUM("Slow shipments")`, but that measure is an
   expression, not a column: the database answered *object not found* and the
   panel showed nothing. It now aggregates the measure's real SQL via a new
   `MEASURE_SQL` map.

5. **`profile_schema.py` + `build_dashboard.py` — questions naming a value were
   answered as if they had not.** "what is apac region sales" matched the
   measure and the dimension and silently discarded "apac", answering a
   different question under a caption claiming otherwise. The profiler now
   records each listable dimension's actual values (`index_dimension_values`,
   ≤200 distinct, high-cardinality columns skipped) and the fallback turns a
   named value into a `WHERE` clause.

6. **`build_dashboard.py` — unused words are now reported.** When the template
   cannot account for part of a question, an amber note names the dropped words
   and says to check the SQL. Silently narrowing the question was the real
   defect; matching more of it is only half the fix.

7. **`build_dashboard.py` — substring collisions.** `Category` is a substring of
   `Sub-Category`, so first-match order answered sub-category questions with
   categories. Measure and dimension matching now take the longest name.

8. **`build_dashboard.py` — the chat could name a column it could not query.**
   The fallback emits a single-table query, but `DIMS` may include columns from
   joined tables. A new `CHAT_DIMS` restricts the fallback's vocabulary to the
   fact table so it can never generate an unresolvable reference.

9. **`build_dashboard.py` — an empty result rendered as silence.** Zero rows
   drew nothing, indistinguishable from a hang. It now says so.

## Persona intent was being dropped between stages

10. **`derive_metrics.py` — builder hints never crossed the stage boundary.**
    `derive()` assembles its output from an explicit key list, so
    `prefer_entities`, `prefer_time` and `show_measures` were silently absent
    and the builder read them as unset. Consequences seen in practice: the
    concentration entity was Postal Code instead of Customer ID, and a
    fulfilment dashboard carried Profit and Shipping Cost, which that persona
    has no lever over. All three now pass through. (`prefer_entities` is also
    new — see 11.)

11. **`build_dashboard.py` — `prefer_slices` was applied after truncation.**
    Dimensions were cut to six in column order *before* preference was read, so
    `Category` and `Sub-Category` — named third and fourth by the persona — were
    dropped from a sales dashboard entirely. Truncation now happens after
    ranking. A matching `prefer_entities` knob was added, because cardinality
    alone picks the wrong entity often enough to need overriding.

## Shareable HTML

12. **`build_dashboard.py` — Download PDF in the shared snapshot.**
    The Share page gained a Download button calling `window.print()`, plus the
    print stylesheet that makes the output usable: `@page` A4 landscape,
    `print-color-adjust: exact` (browsers strip backgrounds by default),
    `break-inside: avoid` on cards, tiles, insight blocks and table rows,
    repeating table headers, `overflow: visible` so wide tables are not clipped,
    the button hidden in print, and a `beforeprint` hook that re-runs
    `Plotly.Plots.resize()` so charts do not keep their screen width.
    Output is vector with selectable text; it is not a silent download — the
    browser's print dialog appears and "Save as PDF" is the destination.

## What was verified

Against the live database, not by inspection:

- Global Superstore, 51,291 rows, single table with time and money.
  Trailing 12 months: Sales $4.30M, Profit $504K (11.7% margin), loss-making
  sales $811K, 1,590 customers, 25,035 orders.
- Titanic, 891 rows, single table with **no temporal column and no additive
  measure**. The pipeline degrades rather than failing: `HAS_TIME=False`, trend
  and period_change are refused with reasons, six queries instead of seven.
  Chat returns female survival 74.2% and by class 63%/47%/24%.
- Generated chat SQL was executed for both, and the fulfilment cycle by ship
  mode (Standard 5.00 days, Second 3.23, First 2.18, Same Day 0.04) matches the
  190% spread the signal check independently reported.

## Known limits — read before assuming dataset independence

- **The chat fallback is English keyword matching**, not language understanding.
  `QUESTION_NOISE`, measure/dimension name matching and value matching all
  assume English word order and Latin word boundaries. Real natural language
  requires `ANTHROPIC_API_KEY` in the dash-server process environment, which
  switches on the model path in `llm_sql.py`; the guard there already restricts
  whatever the model writes to one bounded, schema-qualified, read-only SELECT.
- **The value index covers dimensions with ≤200 distinct values** and skips
  high-cardinality ones. A question naming a City, State or Ticket value will
  not filter on it.
- **A derived rate should declare `kind` explicitly.** Without it, formatting
  falls back to a name heuristic over English money words.
- **The margin insight keys off English commercial naming** ("profit",
  "revenue", "sales"). On a dataset without them it does not fire at all, which
  is the intended degradation, not an error.
- **The chat fallback queries the fact table only** (see 8). Dimensions on
  joined tables are available to the charts and to the model path, not to the
  template fallback.
- **SQL is Exasol dialect** (`TO_DATE`, `ADD_MONTHS`, `DAYS_BETWEEN`). Portable
  across datasets, not across databases.
- **Multi-table joins were not re-tested** after these changes. Both datasets
  used for verification are single flat tables; the TPC-H dashboards built
  before these fixes have not been rebuilt.

## Semantic chat (added after the first packaging)

13. **`build_dashboard.py` — the fallback no longer guesses a measure.**
    With no measure named, it defaulted to `MEASURES[0]`, so "revenue by market"
    reported *loss-making sales* — a confident number against the wrong measure.
    It now refuses, names the measures it does have, and lists the words it
    could not match. Guessing was worse than answering nothing.

14. **`llm_sql.py` — rewritten onto the official Anthropic SDK, and reachable.**
    - Uses `anthropic.Anthropic` rather than hand-rolled `urllib`, with
      `anthropic>=1.0` added to each app's `requirements.txt` (dash-server
      installs per-app requirements; the shared venv now carries 1.0.0).
    - Model moved from `claude-sonnet-4-5` to **`claude-opus-5`**, with
      server-side refusal fallbacks (`server-side-fallback-2026-07-01`,
      `fallbacks: "default"`) and an explicit `stop_reason == "refusal"` check
      before the response content is read.
    - Typed error handling (rate limit / auth / status / connection) instead of
      one broad catch, each mapped to a message a dashboard reader can act on.
    - **Key resolution now has two steps**: `ANTHROPIC_API_KEY`, then
      `~/.exasol-starter-kit/credentials/anthropic_api_key`. The second exists
      because dash-server is started by a launchd boot entry carrying no
      `EnvironmentVariables` — a key exported in a login shell never reaches it.
      This mirrors how the kit already resolves the database password. The file
      is refused if it is group- or world-readable, and the key is never logged,
      echoed, or written into app source. `read_key()` runs per question, so a
      key added later takes effect without restarting dash-server.
    - **A model failure is no longer silent.** `propose_sql`'s error was
      discarded, so a misconfigured key looked identical to no key at all. The
      panel now says the model path was configured but did not answer, and why,
      above the template result.

    Neither the launcher (`~/.local/bin/dash-server`) nor the LaunchAgent plist
    was edited: `exakit update dash-server` regenerates both, so a change there
    would be silently reverted on the next kit update.

## Second sweep — found while demo-testing on Walmart weekly sales

15. **`build_dashboard.py` — names were matched raw but displayed prettified.**
    The column is `Weekly_Sales`; the panel prints "Weekly Sales". Matching
    compared the question against the raw name, so "what is the overall weekly
    sales" could never match — and the refusal then listed the prettified names,
    asking the reader to type the words they had just typed. Names are now
    compared on their words, padded so `Sales` cannot match inside `wholesales`.

16. **`build_dashboard.py` — "top 5" was read as a dimension value.**
    `Store` runs 1-45 and `Pclass` 1-3, so "top 5 store by weekly sales"
    filtered to store 5 ($45M) instead of ranking (store 20, $301M); "top 3
    survived by pclass" returned Pclass 3. Four of six dashboards. A row limit
    is now stripped before value matching, and a bare number counts as a value
    only when the question also names its column ("store 5" yes, "top 5" no).

17. **`build_dashboard.py` — the cards and the chat used different windows.**
    KPI cards report a trailing twelve months; the chat panel answered over all
    history. On the Walmart set that put **$2.5B** on a card and **$6.7B** in the
    panel under the same label, with nothing on screen to explain the gap. Both
    numbers were correct and the page was incoherent. The chat now applies the
    same window, says so, and the reconciled figure is $2,544,229,137.75.

18. **`build_dashboard.py` — the period now travels with the number.**
    Each KPI card carries its own window ("Nov 2011 - Oct 2012") under the
    label, rather than the page header alone carrying it. Year rollover
    verified; a dataset with no temporal column shows no period rather than an
    invented one.

19. **`build_dashboard.py` — the concentration insight called everything
    "accounts".** A Walmart dashboard read "the ten largest of 45 accounts".
    The noun is now derived from the entity in play — stores, customers,
    orders, cabins — preferring a dimension with enough members for a ranking
    to mean anything.

## Making the model key discoverable

20. **`setup-llm-key.sh` — nothing ever asked for a key.**
    Semantic text-to-SQL was reachable only by someone who read to the end of a
    README, which is how a key ends up pasted into a chat window. The script
    prompts with hidden input, rejects anything that is not `sk-ant-`, writes
    the file `600`, and never echoes or logs it. Skipping is a supported
    answer: the dashboards work, the panel falls back to keyword matching.

21. **The build and the app both say when no model is configured.**
    `build_dashboard.py` prints what is missing, what it costs and where to get
    a key at the moment a user builds their first dashboard — the one step
    nobody can skip. The Ask-the-data panel repeats it for whoever was handed a
    URL rather than a terminal. Both are silent once a key exists.

    **Every user supplies their own key.** A shared key in a public repository
    is scraped and billed to whoever committed it, and there is no way to
    delegate an Anthropic key safely.
