# Changelog

## 0.1.1 — 2026-12-15

- Stop reporting maintainer CI secrets as user setup: `GITHUB_TOKEN` is
  provided by CI, and credentials mentioned only as a repository/release
  secret no longer count as required env vars.
- A self-generated `*_AUTH_TOKEN` (docs tell you to create it, e.g. with
  `openssl rand`, for an optional server mode) is now reported as optional
  instead of required.
- Changelog/history files are no longer scanned: their entries are
  historical, not runtime instructions.
- Found by rescanning a real 47-skill install: a verified-working scraping
  skill was graded `needs-setup` for its optional MCP auth token, and a
  verified-working media skill was listed as needing its maintainer's
  release tokens.

## 0.1.0 — 2026-12-14

- Initial release.
- Local, zero-dependency scanner for agent skill folders (`SKILL.md`).
- Grades each skill `ready` / `needs-setup` / `review` / `broken` with a score.
- Checks frontmatter metadata, required env vars, missing referenced files,
  license presence, and risky instruction patterns.
- Text, Markdown and JSON output; `--check-env`; `--fail-on` exit codes for CI.
