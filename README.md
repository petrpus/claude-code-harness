# code-harness

Universal code-dev harness for [Claude Code](https://docs.claude.com/claude-code). One repo, distributed as a Claude Code plugin, used across all code-development projects.

The plugin is **`code-harness`**; this repository is its marketplace, **`claude-code-harness`**. Up to 0.6.x the plugin was also named `claude-code-harness` — Claude Code reserves `claude-` plugin names, so 0.7.0 renamed it (ADR-0014; migration steps in [`docs/install.md`](docs/install.md#migrating-from-claude-code-harness-06x-and-earlier)).

## What's inside

| Area | What |
|---|---|
| **Skills (Pocock-derived, vendored)** | `caveman`, `codebase-design`, `diagnose`, `domain-modeling`, `grill-me`, `grill-with-docs`, `grilling`, `handoff`, `improve-codebase-architecture`, `prototype`, `research`, `resolving-merge-conflicts`, `tdd`, `to-issues`, `to-prd`, `triage`, `write-a-skill`, `zoom-out` |
| **Skills (Vercel Labs)** | `find-skills` |
| **Skills (own — workflow)** | `next`, `commit-agent`, `implement-issue`, `start-feature`, `migration-check`, `worklog` (commit digest; `--harvest`, `--clockify` or `--workoholic` opens a local page to create or update the entries in that time tracker; Workoholic goes through its connector and only creates), `harness-init`, `harness-doctor` |
| **Skills (own — autonomy & infra)** | `autopilot` (controlled long autonomous runs), `deliver` (a Map issue → per-issue autopilot runs → one integration PR), `cost-discipline` (token/tool/fanout doctrine), `usage-report` (spend), `project-infra` (verify/CI/devcontainer), `openapi-sync`, `repo-map` (queryable import graph), `code-map` |
| **Agents** | `code-reviewer` (independent cold-diff review, sonnet), `verifier` (adversarial 17-shortcuts gate, haiku) |
| **Hooks** | `inject-git-context` (UserPromptSubmit), `on-stop` + `session-log` (Stop), `pre-bash` (push-from-main / force-push / rm -rf guards), `pre-commit-gate` (verify freshness warn), `pre-edit` (`.env` + lockfile blocks); all parse stdin JSON via `hooks/lib.sh` |
| **Own verify** | `scripts/verify.sh` — the harness's own gate: check-consistency, a stdin-JSON hook test matrix, fault-injection sweeps for the repo-map generator and the hooks, an end-to-end autopilot loop test, and a `bash -n` floor. Run before every PR. |
| **Templates** | `project-settings.template.json` (baseline permissions/deny) + `require-verify-before-stop.sh` (opt-in Stop-hook gate for unattended runs — never wired by default; ADR-0002) |

Pocock-derived content is vendored ad-hoc from [`mattpocock/skills`](https://github.com/mattpocock/skills). Ideas (not files) from [`Archive228/loopkit`](https://github.com/Archive228/loopkit) were re-engineered into `autopilot`, `verifier`, and `cost-discipline`. See `docs/pocock-sync-log.md` for provenance and upstream SHAs.

## Long autonomous runs (autopilot)

For controlled multi-step work that runs unattended without risking quality or
safety:

```bash
/project-infra verify          # ensure an objective verify command exists
# scaffold tmp/autopilot/PROMPT.md from a PRD or issue, then:
${CLAUDE_PLUGIN_ROOT}/skills/autopilot/loop.sh --max-iterations 10 --budget-usd 10
```

Each iteration is a fresh `claude -p` with state on disk. Before building, the
runner walks the plan as a **Plan DAG** (`(after: id, id)` edges on a slice's
checkbox — plain unannotated plans behave exactly as before) and picks the one
unblocked, unparked slice to build. The runner then enforces four Iteration
gates — machine verify, secret scan, an adversarial haiku verifier, and
(optionally) hidden holdout scenarios the build model never sees — plus caps
(iteration/time/budget), git checkpoints, and a JSONL run log. A slice that
keeps failing climbs a five-rung stuck ladder: retry → escalate to a stronger
model (`--escalate-model`) → park it for a sibling to run → replan once
everything is parked → abort. Cheap models verify, mid implements, top plans —
see `docs/model-policy.md` and `skills/autopilot/LOOP-PROTOCOL.md`.

## Install

In any code-dev project:

```bash
/plugin marketplace add git@github.com:petrpus/claude-code-harness.git
/plugin install code-harness@claude-code-harness
```

That's it. Skills, agents, and hooks become available immediately, namespaced as
`code-harness:<name>`. `harness-init`, `autopilot` and `deliver` are user-invoked
only (ADR-0015) — Claude won't start a paid or long-running run on its own, so
type `/code-harness:deliver` (etc.) yourself.

## Per-project layout (after install)

The project's own `.claude/` keeps **only** project-specific:

```
your-project/.claude/
├── settings.json                 # permissions + WebFetch allowlist + project hook wiring
├── settings.local.json           # per-machine ad-hoc allows (gitignored)
├── skills/                       # project-specific skills only (domain stuff)
├── agents/                       # project-specific agents only
└── hooks/                        # project-specific hook wrappers (e.g. *.local.sh)
```

Generic skills/agent/hooks come from the plugin.

For project settings baseline (code-dev permissions: git/pnpm/gh/docker/playwright/vitest), see `templates/project-settings.template.json` — copy-merge into your project `settings.json`.

## Conventions baked in

The skills assume:

- **Issue tracker**: GitHub Issues (uses `gh` CLI). Skills like `to-issues`, `triage`, `next`, `implement-issue` call `gh issue ...`.
- **Domain language**: `CLAUDE.md` at repo root + `CONTEXT.md` (optional) + `docs/adr/` for architectural decisions.
- **Build / verify**: `npm run verify` or `pnpm verify`. Hooks read `tmp/.last-verify-status` for freshness.
- **Branch model**: feature branches off `main`. Pre-bash hook blocks `git push` from `main`/`master`. `/deliver` adds an integration level: `integration/<slug>` off `main`, per-issue branches off it, and one final integration PR into `main` (see `skills/deliver/SKILL.md`).

If your project doesn't match these, you can still install the plugin and ignore individual skills. Hooks can be disabled per-project via project `settings.json`.

## Cherry-picking from upstream Pocock

Manual, on demand. When you want to check for updates:

1. Open the upstream repo: `https://github.com/mattpocock/skills`
2. Compare against `docs/pocock-sync-log.md` SHAs.
3. For each skill, decide: take new version, take diff, or skip.
4. Update `docs/pocock-sync-log.md` with new SHA + date.

We don't use Pocock's `setup-matt-pocock-skills` installer — conventions are baked into the skills directly (see above).

## Guide

A full visual guide — content map, usage, typical workflows, and best practices —
lives at [`docs/guide.html`](docs/guide.html) (self-contained, offline, open it
in any browser).

## Credits & acknowledgements

This harness stands on the work of others. Vendored skills keep their upstream
authorship; the sync log (`docs/pocock-sync-log.md`) records exactly what came
from where and at which commit.

- **[Matt Pocock](https://github.com/mattpocock) — [`mattpocock/skills`](https://github.com/mattpocock/skills)**
  — the vendored engineering & productivity skills (`codebase-design`,
  `domain-modeling`, `diagnose`, `tdd`, `to-prd`, `to-issues`, `triage`,
  `grill-*`, `grilling`, `research`, `resolving-merge-conflicts`,
  `improve-codebase-architecture`, `prototype`, `handoff`, `write-a-skill`,
  `zoom-out`, `caveman`) and the CONTEXT.md + ADR + verify-loop conventions the
  harness assumes.
- **[Vercel Labs](https://github.com/vercel-labs) — [`vercel-labs/skills`](https://github.com/vercel-labs/skills)**
  — the `find-skills` skill and the `npx skills` ecosystem.
- **[Archive228](https://github.com/Archive228) — [`loopkit`](https://github.com/Archive228/loopkit) (MIT)**
  — the adversarial-verify "shortcuts" checklist, the fresh-context loop with
  state on disk, and the context-budget / tool-restraint / subagent-fanout
  doctrine. These **ideas were re-engineered** (not copied) into `autopilot`,
  the `verifier` agent, and `cost-discipline`.
- **[Anthropic](https://www.anthropic.com) — [Claude Code](https://docs.claude.com/claude-code)**
  — the platform this plugin extends (skills, agents, hooks, headless `claude -p`).

Own skills, agents, hooks, and the loop engine are authored in this repo.
Licensed under [MIT](LICENSE).

## Versioning

Semver in `plugin.json` + git tags; `CHANGELOG.md` is the human record and
`scripts/check-consistency.sh` asserts the two agree. Tag on the merge commit on
`main`, never on a feature branch. The harness can generate CI/CD for *consumer*
projects (`/project-infra ci`); the harness repo runs its own CI too —
`.github/workflows/verify.yml` runs `scripts/verify.sh` on every PR and on push
to `main`. Requiring that check on branch protection is a human step taken once
at PR time, not something this repo automates on itself.
