# Changelog

## 0.1.0 — 2026-12-14

- Initial release.
- Local, zero-dependency scanner for agent skill folders (`SKILL.md`).
- Grades each skill `ready` / `needs-setup` / `review` / `broken` with a score.
- Checks frontmatter metadata, required env vars, missing referenced files,
  license presence, and risky instruction patterns.
- Text, Markdown and JSON output; `--check-env`; `--fail-on` exit codes for CI.
