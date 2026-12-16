# agent-skill-doctor

[![tests](https://github.com/rsxdcnqy-max/agent-skill-doctor/actions/workflows/tests.yml/badge.svg)](https://github.com/rsxdcnqy-max/agent-skill-doctor/actions/workflows/tests.yml)

**Installed is not the same as usable.** Check whether your agent skills are
ready — and safe — before you trust them.

Agent skills (a folder with a `SKILL.md`, used by Codex, Claude Code, Muse
and similar tools) usually arrive by copying a folder from GitHub or following
a post on social media. That copy can quietly be incomplete or risky:

- it needs an API key you do not have, so it fails the first time you use it;
- its `SKILL.md` references scripts that were never downloaded;
- it has no license, so reuse terms are unclear;
- it instructs the agent to `curl … | bash`, use `sudo`, or hide things
  from you.

`skill-doctor` scans skill folders **locally, with no network access and no
dependencies** (Python 3.9+ standard library only) and grades each skill:

| Status | Meaning |
|---|---|
| `ready` | No problems found, no credentials needed |
| `needs-setup` | Looks fine, but needs API keys / tokens first |
| `review` | Warnings worth a human look before trusting it |
| `broken` | Errors: it will not work (or should not run) as installed |

## Quick start

```bash
git clone https://github.com/rsxdcnqy-max/agent-skill-doctor
cd agent-skill-doctor

# scan a folder of skills
python3 skill_doctor.py ~/.codex/skills

# scan specific skills, and check which required keys are unset here
python3 skill_doctor.py path/to/skill-a path/to/skill-b --check-env

# markdown report (for issues / PRs) or JSON (for CI)
python3 skill_doctor.py ~/skills --format md > report.md
python3 skill_doctor.py ~/skills --format json --fail-on warning
```

Example output:

```
agent-skill-doctor 0.1.1 — 47 skill(s) scanned

[REV] video-subtitle-translator  score=90  files=20 scripts=0 size=97494KB
      warning: installs by piping a download into a shell/interpreter (in SKILL.md)
[REV] dubbing  score=92  files=3 scripts=0 size=30KB  needs=ELEVENLABS_API_KEY
[OK ] frontend-design  score=100  files=2 scripts=0 size=19KB

Summary: 32 ready, 7 needs-setup, 8 review, 0 broken.
```

## What it checks

- **Metadata** — YAML frontmatter present, `name` matches the folder,
  `description` exists (agents use it to decide when to load the skill)
- **Credentials** — env vars the skill mentions (`*_API_KEY`, `*_TOKEN`, …),
  optionally whether they are set in your current environment
- **Completeness** — local files referenced from `SKILL.md` actually exist
- **License** — a license file or frontmatter license field is present
- **Risky instructions** — pipe-to-shell installs, base64-and-execute,
  `rm -rf` of home/root, `sudo`, `chmod 777`, "ignore previous
  instructions", "do not tell the user", and similar patterns in
  `SKILL.md` and bundled scripts
- **Inventory** — file/script counts and total size

It never executes skill code and never touches the network. Findings are
heuristics for a human to review, not a verdict: a `sudo` mention in a
troubleshooting section is different from one in an install step, and the
report tells you which file each finding came from.

## Exit codes

`0` clean · `1` findings at or above `--fail-on` level (default: `error`) ·
`2` no skills found. Handy as a CI gate for skill collections.

## Development

```bash
python3 -m unittest discover -s tests -v
```

## Roadmap

- Check whether the upstream repo is archived/deprecated or has moved
- Verify pinned commits / checksums against upstream
- Detect skills that shadow or duplicate each other
- Optional `--deep` mode: actually dry-run a skill's entry script in a sandbox

Issues and PRs welcome — especially false positives from real skill folders.

## License

MIT. See [LICENSE](LICENSE).

中文说明见 [README.zh-CN.md](README.zh-CN.md)。
