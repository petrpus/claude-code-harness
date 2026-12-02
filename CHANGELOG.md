# Changelog

All notable changes to the harness (the `code-harness` plugin, named
`claude-code-harness` up to 0.6.x). Semver via git tags.

## [0.10.0] — 2026-12-01

Minor release: `/worklog --workoholic` logs the commit digest to Workoholic on
the same local review page, through the Workoholic MCP connector.

### Added

- `worklog-app.py --service workoholic`. Workoholic has no script: only the
  agent can call its connector. The agent writes the connector's listings
  to disk before the server starts (`~/.config/workoholic/catalog.json`, the
  relay directory's `entries.json`); the server appends each entry the user
  sends to `requests.jsonl` and holds the page's request until the agent
  answers. `worklog-app.py --watch DIR` prints the open requests for the
  agent, `--answer DIR ID` stores its answer.
- Before each write the agent lists the day again and refuses when
  Workoholic holds entries the page did not show. A send nobody answers
  times out after 180 s (`--relay-timeout`), stays open, and blocks that day
  until it is answered. An answer that comes later is still reported on
  stdout (`"late": true`) and written back to the proposals file. A request
  the watch prints a second time is recognised by its own entry in the day's
  listing instead of being refused as a stale page.
- The server keeps a heartbeat in the relay directory (`server.pid`, touched
  every 5 s, removed on exit). `--watch` hands out requests only while it is
  fresh, so a watch started alongside the server neither ends on the previous
  run's `closed` file nor serves its requests, and a crashed server is noticed
  even when its pid is reused.
- The server refuses to start, with a message, on a catalog of the wrong
  shape or one without a work type named by `--task-name`.
- `scripts/test-workoholic.sh` and `scripts/test-workoholic-app.py`: offline
  tests that play the agent on the relay directory, run by
  `scripts/verify.sh`.

### Changed

- The page takes `can_update` from the server. The connector cannot change a
  time entry, so for Workoholic an existing entry shows as final and a day
  only offers “New entry” beside it. Harvest and Clockify are unchanged.
- The page sends the entry ids it showed for the day with every write, and
  the server refuses a create when the tracker holds one that is not among
  them. For all three trackers this closes the case where “New entry” is
  sent from a page that has not yet shown an entry added meanwhile.
- `worklog-app.py` reaches a tracker through a backend, `script` or `relay`.
  A `workoholic.sh` with the scripts' command contract would replace the
  relay by changing the service's backend.

## [0.9.0] — 2026-11-01

Minor release: `/worklog --clockify` logs the commit digest to Clockify on the
same local review page that `--harvest` uses for Harvest.

### Added

- `skills/worklog/clockify.sh`, a Clockify API v1 client with the same
  commands and output shapes as `harvest.sh`: `setup [workspace]`,
  `workspaces`, `me`, `projects`, `entries`, `log`, `update`, `delete`. The
  API key goes to curl on stdin, never argv, and lives in
  `~/.config/clockify/env` (mode 0600) with the workspace, the user id and
  the profile's time zone. `CLOCKIFY_API_BASE` selects a regional server.
- Clockify keeps intervals, not hours. A new entry starts at 09:00 in the
  user's Clockify time zone (`CLOCKIFY_DAY_START`), or right after that
  day's last entry; new hours keep the start and move the end. An update
  sends back the entry's tags, billable flag and custom fields, since
  Clockify's PUT replaces the whole entry. A new entry is billable when its
  project is. A project without any task is logged without one.
- `scripts/test-clockify.sh` and `scripts/test-clockify-app.py`: offline
  tests against a stub Clockify API, run by `scripts/verify.sh`.

### Changed

- `harvest-app.py` / `.html` are now `worklog-app.py` / `.html`, serving
  either tracker (`--service harvest|clockify`, default `harvest`). Ids are
  opaque on the page and in the server, and the page names the tracker it
  talks to. Harvest behaviour is unchanged.

## [0.8.8] — 2026-10-29

Patch release: an issue can declare the feature flag its change ships behind,
and the verifier then treats a default-off flag as spec instead of as the
"feature flagged off" shortcut (#132).

### Added

- A line `Flag: <NAME> (default off|on)` in an issue body declares a flag.
  `/deliver` carries it into each issue's charter under `## Declared flags`,
  and `--plan-only` lists declared flags per issue (`flags: [{name, default}]`
  in `--json`), so the human sees what ships dark before approving the run.
  A `Flag:` line inside a fenced code block is an example, not a
  declaration, and a name declared twice keeps its first declaration.
  The autopilot charter template has the same section, and `/to-issues`,
  `/implement-issue` and the code reviewer's checklist describe the line.

### Changed

- The verifier's shortcut 8 ("feature flagged off") now applies only when the
  charter declares no flag. For a declared flag it checks the name and
  default, a test that forces the flag on, and the flag-off path; a missing
  flag-on test is shortcut 12.

## [0.8.7] — 2026-10-22

Patch release: `/deliver`'s review stops leaving a plugin install record
behind for every reviewed PR.

### Fixed

- `/deliver`'s review no longer leaves a plugin install record behind for
  every reviewed PR. Its headless `claude -p` runs in a throwaway worktree,
  and in a project whose `.claude/settings.json` enables a plugin, Claude
  Code registers that plugin for the worktree's path in
  `installed_plugins.json`. The runner now removes exactly the records naming
  that path when it removes the worktree.

## [0.8.6] — 2026-10-20

Patch release: `/deliver` lets you choose the work branch, the branch it
integrates into and how, and never launches (or starts `/to-prd`) without an
approved procedure; the `pre-bash` hook lets a release one-liner push the tag
it just created.

### Added

- `deliver.sh --work-branch <branch> --into <branch> --via pr|ff|none`
  (ADR-0016). `--work-branch` switches to the branch per-issue PRs merge
  into, or cuts it off `origin/<into>` and pushes it. `--into` (default: the
  default branch) and `--via` (default: `pr`) choose the end of the run:
  `pr` is the final PR, now aimed at `--into`; `ff` fast-forwards `--into` to
  the work branch with an unforced push once every Delivery line merged (a
  partial run leaves it alone); `none` integrates nothing. `--via ff` into
  the default branch, or into a branch that has commits the work branch
  lacks, is refused before the run starts. Both are recorded in
  `state.json` (`integration`) for `--resume`; `--plan-only --json` reports
  them as `integration`, with `given[]`.
- `/deliver` has an `argument-hint`, so the flags show in the slash-command
  menu.

### Changed

- `/deliver` settles the procedure first: any of work branch / `--into` /
  `--via` the user did not pass, it proposes (the project's documented
  convention first) and launches only after an explicit approval, with all
  three passed. `--yes` skips that only when all three were given. Without a
  Map it proposes the path to one and starts no `/to-prd`, `/start-feature`
  or `/to-issues` on its own.
- `--create-integration` cuts its branch off `origin/<into>` (unchanged
  unless `--into` is passed); `deliver.sh --help` prints the whole header.

### Fixed

- `pre-bash.sh` lets a tag push from `main` through when the same command
  creates the tag first (`git tag -a v1 -m … && git push origin v1`). The
  hook runs before the command, so the bare name could not resolve to a tag
  yet and the release one-liner was blocked as a possible branch push. A name
  an earlier `git tag` segment creates passes only while nothing by that name
  exists — no branch, tag, `HEAD` or commit.

## [0.8.5] — 2026-10-18

Patch release: `/worklog --harvest` reviews and logs on a local page, beside
the entries Harvest already holds, instead of a static table and a yes in the
chat.

### Changed

- `worklog --harvest` reviews and logs on a local page instead of a static
  table and a yes in the chat. `skills/worklog/harvest-app.py` (python3,
  standard library) serves it on 127.0.0.1: a project select preset from
  context (a project chosen earlier for the repo wins, remembered in
  `~/.config/harvest/projects.json`), the task fixed to Programming, the
  user's Harvest entries for that project and task in the window, and an
  editable proposal per day whose button creates the entry or updates the
  existing one; “Send all changes” sends every changed row after an inline
  confirm. Every Harvest call still goes through `harvest.sh`, so the token
  never reaches the page or the server's responses; the API answers only to
  a loopback Host and a per-run key from the URL fragment, sent in a custom
  header no cross-site page can add. The server re-reads the day before every
  write and refuses a plain create on a day that already has an entry (409;
  a second entry needs an explicit “New entry”), and the page keeps every
  button disabled while the entries cannot be read, so a stale or failed read
  cannot log a day twice. Applied rows get their `entry_id` written back into
  the proposals file; an open page pings the server so its idle exit only
  fires once the tab is gone.
- `harvest.sh update <entry_id> [--hours H] [--notes …]` changes an existing
  entry; `entries` now includes `task_id`.

### Removed

- `skills/worklog/harvest-review.sh` — the page replaces the static table.

## [0.8.0] — 2026-10-18

Minor release: `/worklog --harvest` turns the commit digest into Harvest time
entries, after the user reviews them and confirms.

### Added

- `worklog --harvest`: the digest becomes one Harvest time entry per day.
  `skills/worklog/harvest.sh` talks to the Harvest v2 API with curl + jq (no
  MCP server, no third-party code holding the token; the token reaches curl
  through a config on stdin, never argv): `setup` takes the token on a hidden
  prompt, resolves the account by name and writes `~/.config/harvest/env`
  (0600), `projects` /
  `entries` read, `log` / `log-batch` write, `delete` undoes. A batch is
  validated whole before the first request, every created `entry_id` is
  written back into the batch file row by row, and a rerun skips logged rows,
  so a batch stopped by a refused row resumes without double-logging (the one
  window left — a kill or dropped connection between Harvest's reply and the
  write-back — is documented in the skill, with how to reconcile).
  `harvest-review.sh` renders the batch as a static review table (no script, no token) whose cells are
  labelled `<date> · notes|hours` for the `human-review` skill; the skill
  applies the user's edits to the batch, asks for an explicit yes, and only
  then logs.
  Requests time out (`HARVEST_MAX_TIME`, default 60 s), and
  `scripts/test-harvest.sh` runs both scripts against a stub `curl` in
  `verify.sh`.

## [0.7.1] — 2026-10-18

Patch release: a large review diff no longer parks an issue.

### Fixed

- **The model prompt goes in on stdin, not argv** (#119). `agent_run` passed
  the whole prompt to `claude -p` as one argument, and Linux caps one argument
  at 128 KiB (`MAX_ARG_STRLEN`). A `/deliver` review prompt that inlines a
  larger diff failed with `Argument list too long` before claude started. The
  runner read that as "no usable verdict" and parked the issue, and issues
  blocked behind it were skipped. `verify.sh` now sends a 200 KB prompt through
  `agent_run`.

## [0.7.0] — 2026-10-02

Housekeeping release: the plugin passes `claude plugin validate --strict` and
the harness checks itself against it. The plugin is renamed (breaking), the paid
runners start only on a human keystroke, and the vendor sync log is corrected.
ADR-0014, ADR-0015.

### Migration (breaking)

- **The plugin is now `code-harness`**; the marketplace and the repo stay
  `claude-code-harness`. Claude Code reserves plugin names that start with
  `claude-`: `claude plugin validate` failed on the old name and `claude plugin
  tag` refused it. The marketplace's new `renames` map migrates installs on
  Claude Code ≥ 2.1.193 (it rewrites `enabledPlugins` / `pluginConfigs` in the
  user, project and local scopes); run `/plugin install
  code-harness@claude-code-harness` once per machine afterwards. Older Claude
  Code: uninstall `claude-code-harness` and install the new id.
  Steps: `docs/install.md` § Migrating.
- **Namespaces change**: `/claude-code-harness:<skill>` → `/code-harness:<skill>`,
  agents `code-harness:code-reviewer` / `code-harness:verifier`. Permission rules
  such as `Skill(claude-code-harness:…)` must be renamed; `/harness-doctor` flags
  leftovers.
- **`autopilot`, `deliver` and `harness-init` are user-invoked only**
  (`disable-model-invocation`, ADR-0015): "spusť autopilota" or "doruč mapu" no
  longer starts a run — Claude answers with the command to type
  (`/code-harness:deliver #<map>`).

### Added

- `scripts/check-consistency.sh`:
  - a frontmatter lint for every skill and agent (python3 + PyYAML; required
    in CI): the header must parse as YAML, `name` equals the directory and
    matches the Agent Skills name rule, `description` ≤ 1024 characters, keys
    are known Agent Skills / Claude Code fields, `disable-model-invocation`
    only on ADR-0015's set, and the always-on skill descriptions fit
    `LISTING_BUDGET` (7200 characters; 6849 at release);
  - plugin name and marketplace checks: no reserved name form, the marketplace
    lists `plugin.json`'s name, the `renames` chain from `claude-code-harness`
    resolves to the current name (append-only: a later rename adds a hop), no
    `CLAUDE.md` at the plugin root;
  - `claude plugin validate --strict` on the marketplace, the plugin, `skills/`
    and `agents/` when the `claude` CLI on `PATH` is ≥ 2.1.233 — older CLIs
    fail `--strict` on a clean tree, so they skip with a note;
  - hooks.json commands must be `bash "${CLAUDE_PLUGIN_ROOT}/…"`, and the CI
    workflow must keep its `scripts/verify.sh` and `plugin validate --strict`
    steps — checked on the lines a step runs, since the header comment and the
    steps' `name:` lines mention both.
- `scripts/test-consistency-lint.sh` (run by `verify.sh`): breaks a copy of the
  repo on purpose and asserts every new check reports it; asserts a two-hop
  `renames` chain, a second marketplace plugin and an old `claude` CLI stay
  green; pins both sides of the CLI gate (2.1.232 skips; 2.1.233, 2.1.1000,
  2.2.0 and 3.0.0 reach the validator); runs every hooks.json command from a plugin path with a
  space and no exec bits. Its fixtures fail loudly instead of testing an
  unmodified tree.
- CI (`.github/workflows/verify.yml`) installs PyYAML, runs
  `claude plugin validate --strict` through `npx` — so a new platform rule
  fails a PR instead of a user's install — and drops the token to
  `permissions: contents: read`.
- `CONTEXT.md`: plugin id, renames map, user-invoked-only skill, listing
  budget.
- `harness-doctor`: §1b leftovers of the old plugin id and namespace, §1c
  Claude Code older than 2.1.193, §3b Matt Pocock's `mattpocock-skills` plugin
  enabled next to the harness (every shared skill loads twice); §8 accepts
  `.claude/CLAUDE.md`; §3's stale-skill list names `resolving-merge-conflicts`.
- `code-reviewer`, autopilot's PROMPT template and `/deliver`'s charter point at
  `CLAUDE.md` or `.claude/CLAUDE.md`.
- `skills/deliver/SKILL.md` opens with an Invariants block (user-only start,
  run-state files, stop/resume, exit codes, the human merges the final PR):
  compaction re-attaches only a skill's first 5,000 tokens.
- ADR-0014 (plugin renamed, marketplace kept), ADR-0015 (paid runners and the
  bootstrap are user-invoked only).

### Changed

- `.claude-plugin/plugin.json` / `marketplace.json`: plugin `name`
  `code-harness`, marketplace `renames` `{"claude-code-harness": "code-harness"}`.
- `hooks/hooks.json`: every hook runs as `bash "${CLAUDE_PLUGIN_ROOT}/hooks/<name>.sh"`
  — quoted (the validator warned on all six unquoted placeholders; a space in the
  plugin path split the command) and through `bash` (survives stripped exec
  bits). Exec form (`args`) is deliberately not used: a Claude Code without it
  would run a bare `bash` that reads the hook JSON as a script.
- The contributor `CLAUDE.md` moved to `.claude/CLAUDE.md`: Claude Code never
  loads a `CLAUDE.md` at a plugin root, and the validator warns about it.
- Descriptions of `code-map`, `cost-discipline`, `openapi-sync`, `project-infra`
  and `repo-map` cut to about 250 characters; `autopilot` and `deliver` lose
  their trigger phrases. Always-on skill descriptions: ≈ 8,540 → 6,849
  characters. `start-feature` and `next` hand `/deliver` to the user instead of
  "calling" it.
- `docs/pocock-sync-log.md`: survey @ `d81f3a1` (v1.3 content). "Vendored SHA"
  values that were tree hashes (11 of 18) are now the commits that introduced
  that content, with the tree kept as a checksum; corrected the `diagnose` (no
  own additions), `grilling` (behaviour drift since `a4b2009`) and `to-prd` (two
  undocumented local additions) rows; recorded upstream drift the earlier
  surveys missed; `resolving-merge-conflicts` Frozen (removed upstream);
  find-skills reviewed @ `18f96ea`, Loopkit @ `5ae033e`; the
  `disable-model-invocation` question closed against the Claude Code docs. The
  procedure now clones with `git clone --filter=blob:none` and records commit
  SHAs. The `CONTEXT.md` → `GLOSSARY.md` rename is deferred to 0.8.0.
- Hook messages, templates and docs say `code-harness`.

### Fixed

- `skills/project-infra/SKILL.md`: the frontmatter was not valid YAML (an
  unquoted `: ` in the description). Claude Code still loaded it, but
  `npx skills` skipped the skill (34 of 35 installed) and `skills-ref` rejected
  it.

## [0.6.0] — 2026-09-29

`/deliver`: a Map issue in, one merged PR per issue out, into an integration
branch, with one final PR into `main` left for a human. Autopilot gets the
seams and fixes that make it safe to run unattended. PRD
`docs/prd/0003-deliver.md`, ADR-0007/0008 and ADR-0009…0013.

### Added

- `/deliver` (`skills/deliver/deliver.sh`): walks a Map issue's Delivery
  graph in blocking-edge order. Each issue becomes its own branch and an
  autopilot `loop.sh` run, then a verify of the exact head with no forge
  credentials, then a PR and an independent review. The runner squash-merges
  it (`--match-head-commit`) and ticks the Map. Only the runner holds
  forge operations (ADR-0007); the Map issue is the contract (ADR-0008).
  (#57, #70)
- Parking: an issue that cannot make it is labelled `needs-human`, its PR
  goes back to draft and a comment says why. Its dependents are skipped and
  independent issues continue. Exit 2 means partial. (#58, #73)
- Independent review in a throwaway worktree (`code-reviewer`, no shell, no
  write tool). The runner snapshots refs, config, hooks and `tmp/` around the
  call, and any change ends the run. The runner recomputes the verdict from
  the findings. (#59, #72; the `/deliver` half of #52)
- Bounded fix rounds on the same PR: in-scope review findings become plan
  items and autopilot runs again. Out-of-scope findings become deduplicated
  `needs-triage` follow-up issues listed on the Map. (#63, #95; ADR-0011)
- CI wait before merge (`gh pr checks`; "no CI" after a grace period), with
  one fix round for a red check. Review and CI fix rounds share one
  per-issue budget, `--max-fix-rounds` (default 2). A base that moved is
  merged in and re-verified, and a refused merge is retried once. (#60, #97;
  ADR-0010)
- Final integration PR into the default branch with one `Closes #N` per
  delivered issue, merged by a human with a merge commit. Base-branch
  options include `--create-integration`. (#62, #99)
- The `/deliver` skill: pre-flight, tmux launch and monitoring. `--plan-only`
  and `--stop`. (#65, #103)
- `--max-turns` (default 200 for `/deliver`) reaches every `loop.sh` run. A
  BUILD that ends on the turn limit is logged as `turn-limit` (call row,
  iteration row, FEEDBACK), and its next attempt is told to continue the
  checkpointed work. (#96, #98)
- `--extra-allowed-tools` reaches autopilot's BUILD allowlist. Forge-capable
  rules are refused. (#75, #76)
- Autopilot seams: `loop.sh --state-dir` and `--stop-file` (#53, #69); the
  `agent.sh` model-call core (#55, #71); `--plan-max-items` and
  `--verify-at-completion` / `--iteration-verify-cmd`, so an issue-sized plan
  runs its full verify once (#88, #90; ADR-0009).
- Every model call runs without forge credentials: gh tokens are unset, git
  credential helpers cleared, no ssh agent. It also runs without MCP
  servers. (#77, #80; #83, #85)
- Docs: architecture, user guide (`docs/guide.html`) and glossary for
  `/deliver`. (#66, #104)
- `/deliver --review-max-turns <n>` (default 80): the independent review's
  own turn cap, separate from `--max-turns` (#102, #108).
- `/deliver` names a turn-limited review reply `turn-limit` in the run log and
  retry message, and the park reason says the reviewer ran out of turns
  instead of "no usable verdict twice" (#102).
- Map format and label alignment across the workflow skills (#64, #100).
  `skills/deliver/MAP-FORMAT.md` documents the Map issue per ADR-0008;
  `to-issues` publishes a Map, `to-prd` labels the PRD `prd`, `start-feature`
  uses `prd` / `ready-for-agent` with a Blocked-by DAG and ends with
  `/deliver #<map>`, `next` points to `/deliver`. `/implement-issue` follows the
  same contract (`ready-for-agent`, `--base`, commit before review, reviewer
  `--base` / `--head`, `gh pr create --base`, out-of-scope findings → `needs-triage`
  issues). `harness-init` bootstraps the `map`, `prd`, `ready-for-agent`,
  `needs-human` and `needs-triage` labels. `check-consistency.sh` asserts it all.
  `CLAUDE.md` lists triage's dangling `/setup-matt-pocock-skills` reference as a
  known upstream mismatch.
- `/deliver`: run state, resume, stop and global caps (#61, #92). Every run writes
  `tmp/deliver/<run-id>/state.json` (atomic; the resume truth — map, base,
  runner version, active time, per-issue state/branch/PR/round/head),
  `events.jsonl` (one row per issue-state transition), `status.json` (the
  run's current headline) and a `lock` (pid, removed on exit); `run-<run-id>.jsonl`
  stays in `loop.sh`'s schema so `/usage-report` reads it. A `STOP` file at
  `tmp/deliver/<run-id>/STOP` is checked between phases and passed to every
  `loop.sh` call as `--stop-file`, ending the run with exit 6 (`stopped`).
  `--budget-usd` / `--max-minutes` cap the whole run (summing every inner
  `loop.sh` run's cost and this run's accumulated active time, which survives
  a resume); tripping one ends the run with exit 4 or 3. Each issue's own
  `--issue-budget-usd` / `--issue-max-minutes` is clipped to what the global
  cap has left. `--resume` picks the newest run for the map, clears a stale
  lock (refusing a live one), re-copies the runner (warning on a plugin
  version change) and reconciles every non-terminal issue against GitHub —
  GitHub wins (`docs/adr/0012-*.md`) — before continuing the graph walk
  exactly where that issue's own state left it. `--retry '#N'` (with
  `--resume`) discards a parked issue's recorded branch/PR and gives it a
  fresh inner run. `forge_pr_comment_has_marker` / `forge_issue_comment_has_marker`
  / `forge_pr_for_branch` (`skills/deliver/forge.sh`) make review, park and
  merged-issue comments idempotent across a resume.

### Changed

- Autopilot iteration gates see the whole iteration. BUILD no longer runs
  `git add`/`git commit`. The runner stages everything before the gates
  (`git diff --cached <pre-BUILD sha>`), fails closed when it cannot stage,
  stages again after verify, and commits after the gates. `files_changed`
  counts from the same base. (#54, #93)
- The autopilot stuck ladder does not escalate a slice whose last failure was
  a turn limit: a stronger model hits the same cap. (#101, #110)
- `scripts/test-deliver.sh`: independent end-to-end fixtures now run in
  parallel — each already had its own `$WORK/<name>/` dir (remote, repo, gh
  store, XDG state), so every fixture's `new_fixture` + `run_deliver` launches
  as a background job, capped at `${TEST_DELIVER_JOBS:-$(nproc)}` concurrent
  jobs via a `wait -n` semaphore; `TEST_DELIVER_JOBS=1` reruns them
  sequentially. The two `park` reruns that mutate and re-read the first
  `park` job's state stay foreground calls. Wall time drops from ~48 s to a
  few seconds on a multi-core box, with the same assertion count (plus one
  new check that the happy path's own run log shows `loop.sh` actually ran a
  `plan` and a `build` phase, closing the "real loop.sh at least once" gap).
  (#74)

### Fixed

- `loop.sh --resume-run` restores the run's iteration, cost and start time,
  and `detect_verify_cmd` is shared by autopilot and `/deliver`. (#56, #89)
- A failed clock read at start no longer reports a time cap. (#78, #81)
- BUILD can see a verify command that outlasts the Bash tool's 2-minute
  default. (#86, #87)
- The secret scan judges only added lines, not unified-diff context. (#94,
  #107)
- `/deliver` tidy-ups from the live runs (#84, #109):
  - a timed-out call's cost is recorded as unknown, not zero;
  - branch slugs are cut at a word boundary and no longer mangled under a
    Czech locale;
  - `status.json` names the issue in flight;
  - verify-command detection is shared.
- A long conventional Map title keeps its own type instead of getting a
  second one. The description is cut at a word boundary to fit 72 bytes.
  (#111, #112)
- `/deliver` no longer counts a review's cost twice (CI log rows). (#92)
- `/deliver --allow-main`: each issue PR says `Closes #N` (there is no final
  PR to close them), so delivered issues no longer stay open (ADR-0013).
  (#113)
- e2e fixtures skip the 120 s "no CI" grace: `test-deliver.sh` takes about
  1 minute again (#74, #91).

## [0.5.2] — 2026-09-13

A deny glob that matched a flag inside branch names, and the L2 gap that
narrowing it exposed.

### Fixed

- `templates/project-settings.template.json`: `Bash(git push *-f*)` matched
  `-f` anywhere in the command, not just as a flag, so pushing any branch whose
  name contained `-f` was denied — `feat/…-full`, `fix/…-first`,
  `feat/…-filter`. The denial surfaces as a plain permission error with no hint
  about the rule, so it looks like the user declined the action. Replaced with
  three whitespace-anchored patterns (`git push -f*`, `git push * -f *`,
  `git push * -f`). `*--force*` is unchanged: it is prefix-shaped and cannot
  match inside a ref name, and `--force-with-lease` shares the prefix on
  purpose. (#49)
- `hooks/pre-bash.sh`: the force check (`seg_has_force()`, now
  `seg_has_force_flag()`) tested for a literal `" -f "`, so a
  bundled short-option cluster — `git push -fu origin main`, as much a force
  push as `-f` alone — was missed at L2 and caught only by the accident of L1's
  over-broad glob. With L1 anchored, that accident is gone, so the hook now
  reads single-dash clusters for what they are. `--` long options are skipped,
  which keeps `--follow-tags` from being mistaken for a force flag.

- `hooks/pre-bash.sh`: forceful `git clean` had no L2 guard at all, and L1
  cannot supply one. A deny glob can anchor `-f` as its own token or at the
  head of a cluster, but not in the middle of one, so `git clean -df` and
  `git clean -xdf` — delete untracked files *and* directories — matched no
  pattern and reached git unguarded. `git clean` now gets the same backstop
  force-push has.
- `hooks/pre-bash.sh`: `seg_is_tag_only_push()` split its arguments with an
  unquoted `for word in $after`, which pathname-expands. In a directory holding
  a file named `tag`, `git push origin *` expanded to `origin tag`, was read as
  a tag-only push, and skipped the push-from-main guard entirely for a plain
  branch push. A guard must read the command it was given, not the working
  directory it happens to run in.
- `hooks/pre-bash.sh`: a force-flag cluster is walked letter by letter instead
  of searched for an `f`. A short option carrying an attached value swallows
  the rest of its token, so `git push -oci.skip-if-forked=true` is one `-o`
  option, not a force push — searching the token would deny it, which is the
  #49 false-positive class reappearing one layer down. Everything after a bare
  `--` is an operand too, so `git push origin -- -f` pushes a ref named `-f`.

- `templates/project-settings.template.json`: `Read(.env.*)` matched the two
  env files a project is *supposed* to commit — `.env.example`, which
  `/project-infra env` writes and `npm run setup` copies from, and `.env.test`,
  which Vitest/Playwright read. Write/Edit derive from the Read deny, so both
  were uncreatable ("File is covered by a Read deny rule…") and the
  `Edit(.env.example)`/`Write(.env.example)` allows a few lines above were
  dead, because deny wins. Deny now enumerates the names that actually hold
  secrets: `.env`, `.env.local`, `.env.*.local`, `.env.production`,
  `.env.staging`. A deny pattern has no negation, so a project adding its own
  secret-bearing name must add it here. (#50)
- `hooks/pre-edit.sh`: `.env.test` joins the committed-file allow list.
  Narrowing L1 alone would not have made it writable — L2 blocked every
  `.env.*` that wasn't an example/template/sample, so the file would have been
  permitted by settings and still refused by the hook. `.env.test.local` stays
  blocked: matching is on the full basename, and `.local` is the conventional
  marker for the uncommitted, secret-bearing variant.

### Changed

- `templates/project-settings.template.json`: `git clean`'s deny was the
  opposite bug — `Bash(git clean -f*)` is prefix-shaped, so it missed
  `git clean -d -f` and `git clean --force` entirely. Widened with the same
  three anchored shapes plus `*--force*`; bundled clusters are the hook's job,
  above. The breadth of `rm -rf /*` is left alone and now documented as
  deliberate: over-denying a destructive command costs a permission prompt,
  under-denying costs the machine.
- `scripts/check-consistency.sh`: new section asserting no deny entry contains
  an unanchored `*-f`, and that the anchored `git push` / `git clean` patterns
  are present. Claude Code's matcher can't be exercised from a test, so the
  invariant is checked as shape.
- `scripts/verify.sh`: hook matrix covers `-f` in every position, both bundled
  forms, the three branch names from the issue, and `--follow-tags`.
- `skills/harness-doctor/SKILL.md`: new check 6b flags a project still carrying
  `Bash(git push *-f*)`, and check 6c flags a deny pattern that matches
  `.env.example` or `.env.test`, each naming its replacement. Existing projects
  need the edit in their own `.claude/settings.json`.
- `skills/project-infra/SKILL.md`: `env` mode states the permission it needs and
  what the failure looks like, instead of failing opaquely on a project whose
  deny list swallows `.env.example`.

## [0.5.1] — 2026-08-29

Guard fix found while tagging 0.5.0 — the release step blocked itself.

### Fixed

- `hooks/pre-bash.sh`: a redirection is shell plumbing, not a ref name.
  `seg_is_tag_only_push()` counted every non-flag word after `push` as an
  operand, so `2>&1` and `>/dev/null` landed among the ref names and the guard
  asked git to resolve a tag called `2>&1`. It cannot, so a tag-only push was
  classified as a branch push and blocked — meaning the release step documented
  in `CLAUDE.md` failed in the form nearly everyone writes it. Dropping
  redirections cannot weaken the guard: a redirection can never name a branch.
  The whole tag-push matrix had been written without redirections, so it passed
  a guard that blocked the real command; both directions are now covered.

## [0.5.0] — 2026-08-28

CI for the harness itself, dependency-aware autopilot plans, a holdout gate
hidden by location, run metrics that make repo-map and model tiering
measurable, and the five-rung stuck ladder with per-slice state (PRD 0002,
slices S0–S6).

### Added
- **CI for the harness** (S0) — `.github/workflows/verify.yml` runs `bash
  scripts/verify.sh` on `pull_request` and `push` to `main`, installing `jq`
  so the hook test matrix doesn't fail open in CI (no `pull_request_target`,
  no secrets). `check-consistency.sh` gained the invariant that the workflow
  exists and invokes `scripts/verify.sh`.
- **Plan DAG** (S1A/S1B, `docs/adr/0005-plan-dag-in-implementation-plan.md`)
  — `IMPLEMENTATION_PLAN.md` checklist lines may carry plan-local ids and
  `(after: <id>, ...)` blocking edges; new `skills/autopilot/plan.sh`'s
  `select_next_slice()` picks the first unblocked, unparked slice each
  iteration and injects its id + line into the BUILD prompt ("do exactly
  this item; do not start any other"). A cycle, or an `after:` naming an
  unknown id, is a **Plan-dependency failure** — fingerprinted `plan_dag`,
  replans immediately, bypassing the stuck ladder entirely, since no amount
  of retrying fixes a broken plan. A plan with no annotations behaves
  exactly as 0.4.0 ("first unchecked box"). `agents/verifier.md` gained
  shortcut #14 (ticked a slice other than the one assigned).
- **Holdout scenarios** (S2, `docs/adr/0006-holdout-scenarios-hidden-by-location.md`)
  — `--holdout <path>` (default outside the worktree, at
  `${XDG_STATE_HOME:-$HOME/.local/state}/autopilot/<run-id>/HOLDOUT.md`)
  inlines Given/When/Then scenarios into the verifier prompt only; BUILD's
  `--allowedTools` allowlist is completely unchanged (no new denial, no
  `Grep` narrowing, no `pre-edit.sh` rule). A missed scenario is shortcut
  #15, fingerprinted `holdout`, distinct from `verify_agent`.
  `agents/verifier.md` also gained #16 (tautological test) and #17
  (off-spec done).
- **Runner self-reload** (R1) — a slice whose own job is to fix `loop.sh`,
  `plan.sh`, `allowlist.sh` or `slices.sh` now takes effect on the run that
  committed it: the loop hashes its sourced files each iteration and
  re-`exec`s itself with `--resume-run` on a change, handing run id,
  iteration count and accumulated cost across via env vars so the
  concurrency lock and dirty-tree guard don't re-trip. `--resume-run` also
  now correctly adopts a killed run's iteration count and summed cost from
  its `run-*.jsonl` instead of silently resetting both to zero.
- **Five-rung stuck ladder** (S4A/S4B) — retry → escalate
  (`--escalate-model`, default `opus`, `none` disables) → park → replan
  (once, unparking everything) → abort, driven by a per-slice `fails`
  counter in the new runner-owned `tmp/autopilot/slices.json` (never named
  in any prompt). Escalation is never applied to the verifier and doesn't
  reset stuck detection.
- **Run metrics** (S3A/S3B) — per-call `turns`, `cache_read_input_tokens`,
  `cache_creation_input_tokens`; per-iteration `slice_id`, `gate_failed`,
  `wall_s`, `cost_usd`, `files_changed`, `verify_s`, `dag_width`,
  `parked_count`, `escalated`, `repo_map`; `verify_agent` rows record
  violation shortcut numbers. `status.json` gains run aggregates
  (`iterations`, `gate_fail_rate`, `cost_per_ticked_slice`, `replans`,
  `mean_dag_width`, `parked_total`, `escalations`). Still plain
  `--output-format json`, no `stream-json` anywhere — the budget cap's only
  cost source stays `total_cost_usd`.
- **Repo-map digest into BUILD** (S5, ADR-0004 item 7) — new
  `skills/repo-map/digest.sh` emits a ≤40-line `stats` / top-10 `hotspots` /
  per-file `deps`+`rdeps` digest appended to `build_prompt()` only, never to
  PLAN or the verifier (a grep-backend phantom edge would otherwise freeze
  into a hard `after:` dependency `select_next_slice()` then enforces).
  `--no-repo-map` disables it; whether BUILD actually got one is logged per
  iteration.
- **`no_verdict` gate malfunction** (R2) — `parse_verdict()` now
  distinguishes a real `{"pass": false}` verdict from a verifier that
  declined to render one at all (refusal prose, an unanswerable clarifying
  question). The latter retries gate (d) once against the unchanged diff
  before it's held against the slice; the raw refusal text is never quoted
  into `FEEDBACK.md` as a finding. Adds no new gate.
- New `skills/usage-report/report.sh` — a per-run table, a per-shortcut
  violation histogram, and a repo-map on/off token comparison, rendered
  straight from the JSONL run logs and read by `/usage-report`.
- `scripts/check-consistency.sh` gained two more invariants: every `--flag`
  parsed in `loop.sh`'s `case` block is documented in
  `skills/autopilot/SKILL.md`, and `docs/*.html` stay free of external
  resource references (`src=`, `<link`, `@import`, `url(http...)`).

### Changed
- README, `docs/architecture.md`, `skills/autopilot/SKILL.md`,
  `LOOP-PROTOCOL.md`, `docs/guide.html` and `docs/index.html` refreshed for
  0.5.0, settling on **four Iteration gates** (verify, secret, semantic,
  holdout) with a **Plan-dependency failure** as a distinct, non-gate defect
  in the plan itself, not a fifth gate. The guide's pipeline diagram now
  shows slice selection by the runner as an explicit stage before BUILD.
- `agents/verifier.md` restructured from "11 shortcuts + two harness
  invariants" into one flat, renumbered list, now 17 shortcuts.

### Compatibility
- A 0.4.0-era `tmp/autopilot/` still loads unchanged: a plan with no `after:`
  annotations keeps the old "first unchecked box" selection, and a missing
  `HOLDOUT.md` or `slices.json` means that gate is disabled / that state is
  empty — never an error.

## [0.4.0] — 2026-08-01

The repo-map layer (PRD 0001, M-slices M1–M2) plus a round of hardening on the
autopilot loop and the guard hooks.

Note on scope: `skills/repo-map/` ships here for the first time, so the defects
found and fixed while building it are not listed as fixes — no released version
ever had them. Its accuracy limits are documented in the skill itself. The
Fixed section below is regressions against 0.3.0 only.

### Added
- **`skills/repo-map/`** — a machine-readable file-level import graph on disk
  (`tmp/repo-map.json`, Schema v1) that agents query instead of grepping the
  tree: `deps`, `rdeps`, `hotspots`, `entry-points`, `stats`, all jq-expressible.
  Two backends under one schema — a zero-dependency scan of our own (JS/TS and
  Python, tsconfig/jsconfig alias resolution, comment-aware), and an adapter
  over an existing [Graphify](https://graphify.net) `graph.json` when a project
  already has one. Detection only, never an install; Graphify's MCP server stays
  out of scope per ADR-0001. Staleness is a provenance stamp plus lazy
  regeneration — including a `worktree_sig` so uncommitted edits, the state an
  agent queries from for most of a task, don't serve a stale map. Scanning and
  resolution run in batched `awk`: 6,000 files in about a second, which is what
  makes "regenerate on any drift" affordable. See
  `docs/adr/0004-graphify-as-optional-repo-map-backend.md`.
- **Three test harnesses**, each for a class the repo had no coverage for:
  - `scripts/test-fault-injection.sh` — every tool the repo-map generator shells
    out to, times three fault modes, asserting it can never produce a wrong
    graph at exit 0. Written after the same "broken dependency → plausible,
    silently wrong output" defect recurred three times in different clothes.
  - `scripts/test-hook-faults.sh` — the same sweep with the contract inverted,
    since hooks fail open by design: guards must block or announce, advisory
    hooks must always exit 0, never hang, and never write to stdout.
  - `scripts/test-autopilot-loop.sh` — drives `loop.sh` end-to-end against a
    stub `claude`, so the runner's gating decisions are exercised without cost.
    The loop previously had no test at all.
- **Runtime self-checks in `build-repo-map.sh`** — rather than predict how a
  tool can break, it runs its real awk programs and jq expression over a known
  input and compares the known answer, and cross-checks enumeration against
  `git ls-files`. Catches the mode that defeats every dependency guard: a tool
  that exits 0 and prints nothing.
- `skills/autopilot/allowlist.sh` — the BUILD phase's tool-grant derivation,
  extracted so `verify.sh` can assert it directly. It is a permission surface
  and had no test.

### Changed
- `skills/code-map/` stops running its own import scan and becomes a renderer
  over `tmp/repo-map.json`, so there is one scan implementation and two outputs.
- `scripts/verify.sh` grows the three sweeps above plus a grants assertion.
- README and `docs/guide.html` refreshed for 0.4.0 — they still described 0.3.0
  and made no mention of `repo-map`, which is the release's headline addition.
  The guide's autopilot pipeline was worse than stale: it still showed the
  four-gate shape with the completion sentinel as GATE A, which #21 removed.
  It now describes three gates plus a progress check, and the terminal mockup
  shows a `progressed` iteration rather than implying every iteration is
  pass/fail.

### Fixed
- **autopilot could not finish a plan of more than three slices.** BUILD does
  exactly one plan item per iteration, so `STATUS: done` is false by
  construction until the last one — and the loop counted that as a gate failure.
  Every intermediate iteration looked identical to a real failure, carried the
  same fingerprint, and tripped the stuck detector after three. The loop
  rewarded doing everything at once, inverting the slice-by-slice discipline it
  exists to enforce. Progress is measured from ticked checkboxes now, and
  `STATUS: done` only ends the run.
- **Intermediate autopilot iterations were never verified.** The completion
  check short-circuited machine verify, the secret scan and the semantic
  verifier, so incremental work was committed as "wip" with none of them having
  run. All three run every iteration.
- **autopilot's BUILD allowlist named only a JS toolchain**, so in a repo whose
  verify is its own script the call the BUILD prompt tells the model to make was
  denied outright, leaving every slice unprovable. The resolved verify command
  is granted explicitly — and narrowly: an interpreter-prefixed command
  (`bash scripts/verify.sh`) no longer widens the grant into arbitrary shell.
  New `--extra-allowed-tools` for run-specific grants.
- **Guard hooks stopped guarding, silently, when a tool they use broke.**
  Failing open without `jq` is deliberate; failing open quietly was not. And
  `jq` was never the only way in — `pre-bash.sh` split its input with
  `tr | sed`, so a broken `sed` produced no segments, nothing matched, and
  `rm -rf /` was allowed at exit 0 without a word. The segmenter is pure bash
  now, and any remaining fall-open path announces itself on stderr.
- **A broken `git` disabled the push-from-main guard with no trace** — the one
  rule `settings.json` deny cannot express, since it needs the branch. A `git`
  printing nonsense returned a branch name that merely looked valid, making
  "not main" indistinguishable from "safe".
- **`pre-commit-gate.sh` could exit non-zero**, which an advisory hook must never
  do: a `stat` or `date` exiting 0 while printing nothing fed a bare word into
  `$(( ))`, and `set -u` killed the hook on the unset result. `mtime_of` and the
  new `now_epoch` always return an integer.

- **The push-from-main guard blocked pushing a tag**, which is this repo's own
  documented release step (`v0.x.0` on the merge commit on `main`) — found by
  hitting it while cutting 0.4.0. A tag doesn't advance a branch, so the rule
  has nothing to say about it. Tag-only pushes are recognised in their common
  forms (`origin v1.2.3`, `origin refs/tags/v1.2.3`, `--tags`, `origin tag
  v1.2.3`) and allowed; anything that could still move a branch is not —
  `--follow-tags` (which pushes commits too), a mixed branch+tag push, a bare
  name that resolves to a branch or is ambiguous, and force-pushing a tag all
  stay blocked.

## [0.3.0] — 2026-07-24

Upstream re-sync + the harness's own verify gate + agentic doctrine (PRD 0001,
slices S0–S5).

### Added
- `scripts/verify.sh` — the harness's own Verify gate: `check-consistency.sh` +
  a stdin-JSON **hook test matrix** (guard exit codes asserted — block=2,
  allow=0, via throwaway repos so branch-dependent guards are deterministic) +
  a `bash -n` syntax floor. Writes `tmp/.last-verify-status` (`ok`) in the
  format the freshness hooks read. Run before every PR; autopilot's
  machine-verify gate.
- `skills/resolving-merge-conflicts/` — new vendored Pocock skill.
- `templates/require-verify-before-stop.sh` — **opt-in** Stop-hook verify gate
  for unattended runs (exit 2 until verify is a fresh `ok`). Never wired into
  `hooks/hooks.json`; opt-in only (ADR-0002).
- `docs/architecture.md`: "Verifying the harness itself", "Verification tiers",
  and "Decomposition doctrine" (single agent by default; subagents only for
  context protection / parallelization / specialization; `verifier` as the
  sanctioned verification-subagent pattern; cites official Anthropic sources).

### Changed
- **Vendor re-sync to `ed37663`** (pocock) / `e173b8c` (vercel):
  - `to-issues` (← upstream `to-tickets`): blocking edges, one-context-window
    slice sizing, prefactoring-first, expand–contract for wide refactors (incl.
    integration-branch variant); dropped HITL/AFK typing. Kept the `to-issues`
    name (local patch) and GitHub-Issues-via-`gh` wording.
  - `to-prd` (← upstream `to-spec`): seams-first step (prefer existing seams,
    highest possible, ideal one). Kept PRD terminology + name.
  - `find-skills`: `--owner` scope flag; dropped the removed `skills check` line.
  - `docs/pocock-sync-log.md`: re-survey at `ed37663`, rename local patches,
    `disable-model-invocation` decision (not adopted), watch list.
- `skills/implement-issue/`: BUILD adopts the test cadence — typecheck + single
  test files continuously; full suite once at end of BUILD.
- `skills/write-a-skill/`: progressive-disclosure checklist — SKILL.md < 500
  lines, reference files one level deep, TOC in long refs, third-person
  description, gerund naming.
- `skills/autopilot/`: MAY enable the opt-in Stop gate for a run, MUST remove it
  on run end.
- README + `docs/guide.html` refreshed for 0.3.0.

## [0.2.1] — 2026-07-06

Documentation & distribution polish on top of 0.2.0.

### Added
- `docs/guide.html` — self-contained, offline, theme-aware visual guide (content
  map, install, six typical workflows, the autopilot gate pipeline, model-tiering
  table, best practices), with a repo link in the topbar and footer.
- `docs/index.html` — forwards to the guide so a GitHub Pages site served from
  `/docs` lands on it.
- README: Credits & acknowledgements crediting Matt Pocock (`mattpocock/skills`),
  Vercel Labs (`vercel-labs/skills`), Archive228 (`loopkit`, ideas re-engineered),
  and Anthropic (Claude Code); link to the guide.

### Notes
- GitHub Pages must be enabled once by the repo owner (Settings → Pages → Deploy
  from a branch → `main` / `/docs`). An Actions-based auto-enable was attempted
  and removed: the default `GITHUB_TOKEN` can't create a Pages site.

## [0.2.0] — 2026-07-06

The "autonomous harness" release — fuses a re-sync of the vendored Pocock skills
with ideas re-engineered from `Archive228/loopkit` and a set of own skills for
safe, cost-conscious long autonomous runs.

### Fixed
- **Guard hooks were silent no-ops.** `pre-edit`/`pre-bash`/`pre-commit-gate`
  read `$CLAUDE_TOOL_*` env vars that Claude Code never sets and "blocked" with
  exit 1 (which doesn't block). Rewritten against the real contract: tool input
  is JSON on stdin; PreToolUse blocks with exit 2. New `hooks/lib.sh` parses
  stdin via jq (fail-open without jq). Portable `stat`, no `set -e`.
- `pre-bash` guards now catch compound-command evasions (`cd x && git push`,
  `git -C . push`, `env FOO=1 git push`) via segment-split + word-boundary
  matching, and `.env.example` is no longer mis-blocked as a secret.
- `implement-issue` referenced a `typescript-expert` subagent that was never
  shipped — removed.
- `harness-doctor`'s stale-skill list omitted `codebase-design`,
  `domain-modeling`, and `worklog` — fixed, plus new skills, the verifier agent,
  and a jq check.

### Added
- **autopilot** — controlled long autonomous runs: fresh `claude -p` per
  iteration with state on disk, hard gates (sentinel, machine verify, secret
  scan, adversarial haiku verifier), iteration/time/budget caps, per-call
  timeout, git checkpoints, stuck-detection with auto-replan, concurrency lock,
  and a JSONL run log. `loop.sh` + `LOOP-PROTOCOL.md` + templates.
- **verifier** agent (haiku) — adversarial 11-shortcuts checklist, fail-closed
  JSON verdict; used as autopilot's semantic gate.
- **cost-discipline** (doctrine), **usage-report** (ccusage + run-log spend),
  **project-infra** (verify/env/CI/devcontainer provisioning), **openapi-sync**
  and **code-map** (documentation), and **docs/model-policy.md** (model tiering).
- **session-log.sh** Stop hook → `tmp/session-log.jsonl`; `/worklog` folds it in.
- Vendored **grilling** + **research** from Pocock `66f92b6`; `caveman` frozen
  (removed upstream).
- `LICENSE` (MIT), this `CHANGELOG.md`, and `scripts/check-consistency.sh`
  (repo self-verify).

### Changed
- `code-reviewer` agent pinned to `model: sonnet`.
- Vendored Pocock skills reviewed against upstream `66f92b6`; see
  `docs/pocock-sync-log.md` for per-skill status, local-patch dir renames, and
  the duplicated-resource lockstep table.
- Removed the stale internal `HANDOFF.md` (superseded by this changelog + docs).

## [0.1.0] — 2026-05/06

Initial harness: 15 vendored Pocock skills, 1 Vercel skill (find-skills), own
orchestration (next, commit-agent, implement-issue, start-feature,
migration-check, worklog, harness-init, harness-doctor), the code-reviewer
agent, git/dev hooks, and the self-marketplace manifest.
