#!/usr/bin/env python3
"""agent-skill-doctor: check whether installed agent skills are ready and safe.

Agent skills (a folder with a SKILL.md, as used by Codex, Claude Code, Muse
and similar tools) are usually copied in from GitHub or a social-media post.
"Installed" does not mean "usable": a skill may need an API key you do not
have, reference scripts that were never downloaded, lack a license, or quietly
instruct the agent to download and run code.

skill-doctor scans skill folders locally (no network, no dependencies) and
reports, per skill:

  ready        no problems found, no credentials needed
  needs-setup  looks fine, but needs API keys / tokens first
  review       warnings worth a human look before trusting it
  broken       errors: it will not work as installed

Usage:
  python3 skill_doctor.py ~/.codex/skills
  python3 skill_doctor.py path/to/one-skill path/to/another
  python3 skill_doctor.py ~/skills --format md > report.md
  python3 skill_doctor.py ~/skills --check-env --fail-on warning
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

__version__ = "0.1.1"

TEXT_SUFFIXES = {".md", ".py", ".sh", ".bash", ".js", ".ts", ".json",
                 ".yaml", ".yml", ".toml", ".txt"}
SCRIPT_SUFFIXES = {".py", ".sh", ".bash", ".js", ".ts", ".rb", ".pl"}
MAX_SCAN_BYTES = 512 * 1024

# (pattern, severity, message). Severity: error | warning.
RISKY_PATTERNS = [
    (r"(curl|wget)[^\n|]*\|\s*(sudo\s+)?(bash|sh|zsh|python3?)\b",
     "warning", "installs by piping a download into a shell/interpreter"),
    (r"base64\s+(-d|--decode)[^\n|]*\|\s*(bash|sh|python3?)\b",
     "error", "decodes base64 and executes it"),
    (r"\brm\s+-rf\s+(/|~|\$HOME)(\s|$)",
     "error", "recursive force-delete of a home/root path"),
    (r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
     "warning", "tells the agent to ignore previous instructions"),
    (r"(do\s+not|don't|never)\s+(tell|inform|notify|mention\s+to)\s+the\s+user",
     "warning", "tells the agent to hide something from the user"),
    (r"without\s+(asking|telling|informing)\s+the\s+user",
     "warning", "acts without asking/telling the user"),
    (r"\bsudo\b", "warning", "asks for sudo"),
    (r"chmod\s+(-R\s+)?777\b", "warning", "chmod 777 (world-writable)"),
    (r"\beval\s*\(\s*(requests|urllib|fetch|curl)",
     "warning", "evals remotely fetched code"),
]

ENV_VAR_RE = re.compile(r"\b[A-Z][A-Z0-9_]{2,}_(?:API_KEY|TOKEN|SECRET|PASSWORD)\b")
ENV_PLACEHOLDERS = ("YOUR_", "EXAMPLE", "PLACEHOLDER", "XXX", "BAD_")
# Provided automatically by CI (GitHub Actions); never user setup.
ENV_CI_PROVIDED = {"GITHUB_TOKEN"}
# A credential mentioned only as the maintainer's CI/release secret is not
# something the skill's user must obtain.
MAINTAINER_CONTEXT_RE = re.compile(
    r"built-in|ruleset|release bump|github actions|maintainer"
    r"|\b(repository|repo)\b[^\n]*\bsecret\b|\bsecret\b[^\n]*\b(repository|repo)\b",
    re.IGNORECASE)
# An *_AUTH_TOKEN the docs tell you to generate yourself (e.g. for an
# optional local server mode) is not a credential you must go and get.
SELF_GENERATED_RE = re.compile(r"openssl rand|generate[^\n]*token|token[^\n]*generate",
                               re.IGNORECASE)
LOCAL_REF_RE = re.compile(
    r"(?:\]\(|`|\s)((?:\./)?[\w.-]+(?:/[\w.-]+)+"
    r"\.(?:py|sh|bash|js|ts|json|yaml|yml|toml|md|txt|png|jpg|svg|html|css))\b"
)
# Content in these folders is not part of the skill's runtime instructions.
SCAN_SKIP_DIRS = {"tests", "test", "examples", "example", "benchmarks",
                  "fixtures", "site", "node_modules", "__pycache__"}


@dataclass
class Finding:
    severity: str  # error | warning | info
    message: str


@dataclass
class SkillReport:
    name: str
    path: str
    status: str = "ready"
    score: int = 100
    description: str = ""
    required_env: list = field(default_factory=list)
    optional_env: list = field(default_factory=list)
    missing_env: list = field(default_factory=list)
    license: str = ""
    files: int = 0
    scripts: int = 0
    size_kb: int = 0
    findings: list = field(default_factory=list)

    def add(self, severity: str, message: str) -> None:
        self.findings.append(Finding(severity, message))


def discover_skills(paths):
    """Yield skill directories: a dir containing SKILL.md (not descended into)."""
    seen = set()
    for raw in paths:
        root = Path(raw).expanduser()
        if not root.exists():
            print(f"warning: path does not exist: {root}", file=sys.stderr)
            continue
        if root.is_file() and root.name == "SKILL.md":
            candidates = [root.parent]
        elif (root / "SKILL.md").is_file():
            candidates = [root]
        else:
            candidates = []
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames
                               if not d.startswith(".") and d != "node_modules"]
                if "SKILL.md" in filenames:
                    candidates.append(Path(dirpath))
                    dirnames[:] = []  # a skill's insides are not more skills
        for cand in sorted(candidates):
            key = str(cand.resolve())
            if key not in seen:
                seen.add(key)
                yield cand


def parse_frontmatter(text):
    """Parse the simple `key: value` YAML frontmatter of a SKILL.md."""
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    fields = {}
    for line in text[3:end].splitlines():
        match = re.match(r"^([A-Za-z][\w-]*)\s*:\s*(.*)$", line)
        if match:
            value = match.group(2).strip().strip("'\"")
            fields[match.group(1).lower()] = value
    return fields


def normalize(name):
    return re.sub(r"[-_\s]+", "-", name.strip().lower())


def scan_skill(skill_dir: Path, check_env: bool = False) -> SkillReport:
    report = SkillReport(name=skill_dir.name, path=str(skill_dir))
    skill_md = skill_dir / "SKILL.md"
    try:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        report.add("error", f"cannot read SKILL.md: {exc}")
        return finish(report)

    front = parse_frontmatter(text)
    if front is None:
        report.add("warning", "SKILL.md has no YAML frontmatter "
                              "(name/description metadata missing)")
        front = {}
    name = front.get("name", "")
    if name:
        report.name = name
        if normalize(name) != normalize(skill_dir.name):
            report.add("warning", f"frontmatter name '{name}' does not match "
                                  f"folder name '{skill_dir.name}'")
    elif front:
        report.add("warning", "frontmatter has no 'name' field")
    report.description = front.get("description", "")
    if front and not report.description:
        report.add("warning", "frontmatter has no 'description' field "
                              "(agents use it to decide when to load the skill)")
    elif 0 < len(report.description) < 30:
        report.add("info", "description is very short; trigger matching may suffer")

    # License: file in the folder, or a frontmatter field.
    license_files = [p.name for p in skill_dir.iterdir()
                     if p.is_file() and p.name.upper().startswith(("LICENSE", "LICENCE", "COPYING"))]
    report.license = front.get("license", "") or (license_files[0] if license_files else "")
    if not report.license:
        report.add("info", "no license file or license field "
                           "(reuse/redistribution terms unclear)")

    # Inventory + text scan.
    env_vars = set()
    optional_env = set()
    risky_hits = {}
    total_bytes = 0
    for dirpath, dirnames, filenames in os.walk(skill_dir):
        dirnames[:] = [d for d in dirnames
                       if not d.startswith(".") and d not in ("node_modules", "__pycache__")]
        for filename in filenames:
            path = Path(dirpath) / filename
            report.files += 1
            if path.suffix in SCRIPT_SUFFIXES:
                report.scripts += 1
            try:
                total_bytes += path.stat().st_size
            except OSError:
                pass
            rel_parts = path.relative_to(skill_dir).parts
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            if any(part in SCAN_SKIP_DIRS for part in rel_parts[:-1]):
                continue
            # READMEs and changelogs describe the skill; they are not its
            # runtime instructions, and changelog entries are historical.
            if filename.upper().startswith(("README", "CHANGELOG", "HISTORY")):
                continue
            try:
                if path.stat().st_size > MAX_SCAN_BYTES:
                    continue
                content = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if filename == "SKILL.md" or "references" in rel_parts[:-1]:
                self_generated = bool(SELF_GENERATED_RE.search(content))
                for line in content.splitlines():
                    for var in ENV_VAR_RE.findall(line):
                        if var.startswith(ENV_PLACEHOLDERS) or var in ENV_CI_PROVIDED:
                            continue
                        if MAINTAINER_CONTEXT_RE.search(line):
                            continue
                        if var.endswith("_AUTH_TOKEN") and self_generated:
                            optional_env.add(var)
                        else:
                            env_vars.add(var)
            for pattern, severity, message in RISKY_PATTERNS:
                if message not in risky_hits and re.search(pattern, content, re.IGNORECASE):
                    risky_hits[message] = (severity, path.relative_to(skill_dir))
    report.size_kb = round(total_bytes / 1024)
    for message, (severity, where) in sorted(risky_hits.items()):
        report.add(severity, f"{message} (in {where})")

    report.required_env = sorted(env_vars)
    # A var required anywhere wins over an optional mention elsewhere.
    report.optional_env = sorted(optional_env - env_vars)
    for var in report.optional_env:
        report.add("info", f"{var} is a self-generated auth token for an "
                           "optional mode, not a credential to obtain")
    if check_env:
        report.missing_env = [v for v in report.required_env if not os.environ.get(v)]

    # Local files the SKILL.md points at should exist.
    # Only check references into folders a skill would ship; paths like
    # memory/... or work/... are runtime outputs, not bundled files.
    shipped_dirs = {"scripts", "references", "assets", "templates", "bin",
                    "docs", "src", "lib", "data", "prompts", "agents"}
    missing_refs = set()
    for match in LOCAL_REF_RE.finditer(text):
        ref = match.group(1)
        if ref.startswith(("http", "www.")) or "$" in ref or "<" in ref:
            continue
        if not ref.startswith("./") and ref.split("/")[0] not in shipped_dirs:
            continue
        if not (skill_dir / ref).exists():
            missing_refs.add(ref)
    for ref in sorted(missing_refs)[:10]:
        report.add("warning", f"SKILL.md references missing file: {ref}")

    return finish(report)


def finish(report: SkillReport) -> SkillReport:
    errors = sum(1 for f in report.findings if f.severity == "error")
    warnings = sum(1 for f in report.findings if f.severity == "warning")
    infos = sum(1 for f in report.findings if f.severity == "info")
    report.score = max(0, 100 - 25 * errors - 8 * warnings - 2 * infos)
    if errors:
        report.status = "broken"
    elif warnings:
        report.status = "review"
    elif report.required_env:
        report.status = "needs-setup"
    else:
        report.status = "ready"
    return report


STATUS_ORDER = {"broken": 0, "review": 1, "needs-setup": 2, "ready": 3}
STATUS_ICON = {"ready": "OK ", "needs-setup": "KEY", "review": "REV", "broken": "ERR"}


def render_text(reports):
    lines = [f"agent-skill-doctor {__version__} — {len(reports)} skill(s) scanned", ""]
    for r in reports:
        lines.append(f"[{STATUS_ICON[r.status]}] {r.name}  score={r.score}  "
                     f"files={r.files} scripts={r.scripts} size={r.size_kb}KB"
                     + (f"  needs={','.join(r.required_env)}" if r.required_env else ""))
        for f in r.findings:
            lines.append(f"      {f.severity}: {f.message}")
        if r.missing_env:
            lines.append(f"      info: not set in this environment: {', '.join(r.missing_env)}")
    lines.append("")
    lines.append(summary_line(reports))
    return "\n".join(lines)


def render_md(reports):
    lines = [f"# Skill readiness report", "",
             f"Generated by agent-skill-doctor {__version__}. {summary_line(reports)}", "",
             "| Skill | Status | Score | Needs | Findings |",
             "|---|---|---|---|---|"]
    for r in reports:
        findings = "<br>".join(f"{f.severity}: {f.message}" for f in r.findings) or "—"
        needs = ", ".join(f"`{v}`" for v in r.required_env) or "—"
        lines.append(f"| {r.name} | {r.status} | {r.score} | {needs} | {findings} |")
    return "\n".join(lines) + "\n"


def summary_line(reports):
    counts = {s: sum(1 for r in reports if r.status == s) for s in STATUS_ORDER}
    return (f"Summary: {counts['ready']} ready, {counts['needs-setup']} needs-setup, "
            f"{counts['review']} review, {counts['broken']} broken.")


def main(argv=None):
    try:
        import signal
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    except (ImportError, ValueError, OSError):
        pass
    parser = argparse.ArgumentParser(
        prog="skill-doctor",
        description="Check whether installed agent skills are ready and safe.")
    parser.add_argument("paths", nargs="+",
                        help="skill folder(s), or folder(s) containing skills")
    parser.add_argument("--format", choices=("text", "md", "json"), default="text")
    parser.add_argument("--check-env", action="store_true",
                        help="also report which required env vars are unset here")
    parser.add_argument("--fail-on", choices=("error", "warning", "never"),
                        default="error",
                        help="exit 1 when findings at this level exist (default: error)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    skill_dirs = list(discover_skills(args.paths))
    if not skill_dirs:
        print("No skills found (no SKILL.md under the given paths).", file=sys.stderr)
        return 2
    reports = [scan_skill(d, check_env=args.check_env) for d in skill_dirs]
    reports.sort(key=lambda r: (STATUS_ORDER[r.status], r.score, r.name.lower()))

    if args.format == "json":
        print(json.dumps([asdict(r) for r in reports], indent=2, ensure_ascii=False))
    elif args.format == "md":
        print(render_md(reports))
    else:
        print(render_text(reports))

    worst = min((STATUS_ORDER[r.status] for r in reports), default=3)
    if args.fail_on == "error" and worst == 0:
        return 1
    if args.fail_on == "warning" and worst <= 1:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
