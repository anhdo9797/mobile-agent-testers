# Mobile QA skill library (v2)

This replaces the six short flat prompt files with eight Agent Skills-format
bundles. Each contains SKILL.md (name/description + procedure), references,
optional examples/assets and UI metadata. The content is authored for this
repository; upstream MIT brief concepts and public testing documentation are
referenced rather than importing unrelated or unlicensed skill packs.

## Runtime activation
The restricted Claude adapter uses --safe-mode and --tools "". It cannot
discover or read skill files itself. harness/skill_loader.py selects entrypoints
and bounded local references at the host, supplies their text as instructions,
and logs path + SHA-256 to skill-usage.jsonl. It does not enable shell, network,
MCP or arbitrary file reads. External URLs are for maintainers/standalone QA,
not fetched by the runner. See each SKILL.md for source and evidence contracts.

| Phase | Activated skills |
|---|---|
| Plan | feature-analysis, test-design, android-testing; monetization-testing when applicable |
| Review | test-plan-review, evidence-validation |
| Action | android-testing, execution, evidence-validation; bug-reproduction for regression cases |

The router selects Android planning risk matrix vs execution playbook.
Other reference files load only with their owning skill. Example assets are
linked, not injected on each request. This is host-mediated selective loading,
not native Claude Code auto-discovery. For standalone use copy a complete
skill directory to a compatible client's skills directory; follow that
client's permission rules. Do not grant arbitrary tools just to load a skill.

## Quality policy
Agent instructions cannot guarantee a business oracle, fixture, permission,
network/monetization execution, independent visual validation, repro or resume.
The library describes actual supported capabilities and explicitly flags
missing ones. Skills do not replace runtime safety or deterministic validation.
For every planning output record source grounding and risks; every model
action records a host observation ID and observed state. See QA_BENCHMARK.md
for real device acceptance. A separate manual skill eval is still required.

## Sources and reuse
Agent Skills specification: https://agentskills.io/specification
Claude Code skill guidance: https://code.claude.com/docs/en/skills
ISTQB CTFL v4.0.1: https://istqb.org/wp-content/uploads/2024/11/ISTQB_CTFL_Syllabus_v4.0.1.pdf
Android / Google Play / AdMob official docs are linked in each relevant reference.
Repository AGENT_BRIEF.md and briefs/reproduce.md are existing MIT material;
LICENSE remains intact. Test-design/review pattern inspiration: general BA
test-generation and validation methods; no third-party skill text copied.
