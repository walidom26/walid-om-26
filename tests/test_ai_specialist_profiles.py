#!/usr/bin/env python3
"""Validate WISE CITY RP GitHub Copilot specialist profile metadata and least privilege."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / ".github" / "agents"
DOC = ROOT / "docs" / "AI_SPECIALIST_TEAM.md"

profiles = sorted(AGENT_DIR.glob("*.agent.md"))
assert len(profiles) == 46, f"Expected 46 specialist profiles, found {len(profiles)}"

names = []
for path in profiles:
    content = path.read_text(encoding="utf-8")
    assert content.startswith("---\n"), f"Missing YAML frontmatter: {path.name}"
    parts = content.split("---", 2)
    assert len(parts) == 3, f"Malformed YAML frontmatter: {path.name}"
    fields = {}
    for line in parts[1].splitlines():
        key, separator, value = line.partition(":")
        if separator:
            fields[key.strip()] = value.strip()
    assert fields.get("name"), f"Missing name: {path.name}"
    assert fields.get("description"), f"Missing description: {path.name}"
    assert fields.get("target") == "github-copilot", f"Unexpected target: {path.name}"
    names.append(fields["name"])

assert len(names) == len(set(names)), "Agent names must be unique"

read_only_profiles = [
    "security-review.agent.md",
    "integration-review.agent.md",
    "privacy-compliance.agent.md",
]
expected_read_only = 'tools: ["read", "search", "github/*"]'
for filename in read_only_profiles:
    content = (AGENT_DIR / filename).read_text(encoding="utf-8")
    frontmatter = content.split("---", 2)[1]
    assert expected_read_only in frontmatter, f"{filename} must be read-only"

lead = (AGENT_DIR / "wise-city-lead.agent.md").read_text(encoding="utf-8")
lead_frontmatter = lead.split("---", 2)[1]
assert 'tools: ["read", "search", "edit", "execute", "agent", "github/*"]' in lead_frontmatter, (
    "The lead must have explicit delegation and integration tools"
)

doc = DOC.read_text(encoding="utf-8")
assert "46 profiles" in doc, "Specialist handbook count must match the repository"

print("PASS: 46 Copilot profiles have valid metadata, unique names, scoped review tools and delegation access for the lead.")
