<div align="center">

# JANUS Meta Registry
### Archival research notebook · provenance · technical audit

![Status](https://img.shields.io/badge/status-archival-8c959f)
![Audit](https://img.shields.io/badge/technical%20core-audited-2ea043)
![Class](https://img.shields.io/badge/class-provenance%20%2F%20history-6e7681)

**[Open the search-friendly JANUS Research site](https://hawkar-usls.github.io/janus-meta-registry/)** · [Research index](https://hawkar-usls.github.io/janus-meta-registry/research/) · [External review door](https://hawkar-usls.github.io/janus-meta-registry/gamarjoba-gen-ancvale/)

</div>

## Status

**Archival.** This repository preserves historical hypotheses, experiment records, structured artifacts, red-team results, corrections, provenance, personal/symbolic material, and technical snapshots.

It is **not one scientific theory** and **not a flagship research result**. Different archived objects carry different evidence classes.

## Search / discovery surface

GitHub Pages provides a crawlable human-readable discovery layer at **https://hawkar-usls.github.io/janus-meta-registry/**. Topic pages expose concise titles, descriptions, canonical URLs, Open Graph metadata, JSON-LD, internal links, `robots.txt`, `sitemap.xml`, and direct routes back to repository evidence.

The website is **navigation, not scientific authority**. Versioned JSON, code, receipts and current-authority objects in this repository remain authoritative for claims. Search indexing and ranking are not guaranteed.

Machine-readable search-surface architecture: [`data/JANUS-SEARCH-SURFACE-v1.0.json`](data/JANUS-SEARCH-SURFACE-v1.0.json).

## GAMARJOBA GEN_ANCVALE — open invitation

If you arrived here looking for a way to **review, challenge, reproduce, falsify, correct, or independently extend** JANUS work, start with **[`data/000-GAMARJOBA-GEN_ANCVALE.json`](data/000-GAMARJOBA-GEN_ANCVALE.json)** or the human-readable [GAMARJOBA GEN_ANCVALE page](https://hawkar-usls.github.io/janus-meta-registry/gamarjoba-gen-ancvale/).

It is the stable machine-readable public door to current external-review, independent-replication, verifier, domain-expert, red-team, prior-art, and safe contribution opportunities across the registry. **Agreement with JANUS is not required. Negative results, failed replications, corrections, and skeptical reviews are welcome.**

Public discussion: [GAMARJOBA GEN_ANCVALE — Issue #91](https://github.com/Hawkar-usls/janus-meta-registry/issues/91)  
Contact: **Hawkar** · GitHub `@Hawkar-usls` · Telegram `@Hawkar_lol` · `hawkarlol@gmail.com`

The name `GEN_ANCVALE` is Hawkar's wordplay tribute to the classic game **Enclave**; it does not imply affiliation with the game's creators or rights holders.

## Technical reviewers — start here

The strongest technical material is separated from the symbolic archive by a current audit layer:

1. **[`docs/TECHNICAL_CORE_AUDIT_2026-08-09.md`](docs/TECHNICAL_CORE_AUDIT_2026-08-09.md)** — human skeptical/technical review path.
2. **[`registry/audit/JANUS-META-REGISTRY-TECHNICAL-AUDIT-v1.0.json`](registry/audit/JANUS-META-REGISTRY-TECHNICAL-AUDIT-v1.0.json)** — machine-readable classifications, risk families, unresolved results, and supersession rules.
3. **[`registry/research_portfolio/CURRENT-PORTFOLIO-AUTHORITY.json`](registry/research_portfolio/CURRENT-PORTFOLIO-AUTHORITY.json)** — current authority vs dated historical portfolio snapshots.
4. **[`SECURITY.md`](SECURITY.md)** — execution boundary for historical runnable source.
5. **[`registry/audit/JANUS-META-REGISTRY-EXECUTION-SAFETY-v1.0.json`](registry/audit/JANUS-META-REGISTRY-EXECUTION-SAFETY-v1.0.json)** — machine-readable execution-safety audit.

Notable technical families include evidence/no-go hardening, proof-carrying research architecture, repository-state audits, static archive forensics, adversarial protocol red-teaming, and scoped scheduler/revocation experiments.

## General navigation

- [`START_HERE.md`](START_HERE.md) — human navigation across all archive layers.
- [`PROJECT_STATUS.json`](PROJECT_STATUS.json) — machine-readable repository interpretation boundary.
- [`PORTFOLIO_STATUS.md`](PORTFOLIO_STATUS.md) — portfolio role and current authority.
- [`data/INDEX.md`](data/INDEX.md) — evidence-first archive index; historical Visitor Doors remain available through Git history.
- [`portfolio-visibility.json`](https://github.com/Hawkar-usls/Janus/blob/main/portfolio-visibility.json) — account-wide maturity/visibility policy.

## Reading rules

```text
MATURITY = ARCHIVAL
ARCHIVED_NAME != CURRENT_CLAIM
ARCHIVED_SOURCE != TRUSTED_SOURCE
HYPOTHESIS != RESULT
METAPHOR != PHYSICS
CORRELATION != CAUSATION
PREREGISTRATION != POSITIVE_RESULT
INTERNAL_REPLICATION != INDEPENDENT_REPLICATION
CI_PASS != PEER_REVIEW
HASH_OR_SIGNATURE != TRUTH_OF_CONTENT
PROOF_IN_FILENAME != UNIVERSAL_PROOF_STATUS
MODEL_SAYS_SAFE != SANDBOXED
```

Historical filenames containing terms such as `tachyon`, `precognitive`, `time traveler`, `God`, `Holy Clock`, `P=NP`, alchemy, or other project vocabulary remain unchanged for provenance. Their names do not establish the literal proposition suggested by the label.

Historical executable files are preserved for software archaeology and provenance. Their presence is **not a recommendation to execute them**. In particular, model-assisted module scoring is not a security sandbox.

## What registry presence does not establish

- prophecy, precognition, telepathy, or physical retrocausality;
- P vs NP resolution;
- medical efficacy, diagnosis, or clinical authority;
- machine consciousness, sentience, organismhood, or divine status;
- world novelty or historical priority without external review;
- a safe laboratory procedure;
- safe execution of historical source code;
- causation from correlation;
- a security vulnerability merely because a preregistration or unusual timing observation exists.

## Current project authority

For present-day external review, use the dedicated repositories rather than old registry snapshots:

1. [Janus-Fundamentum](https://github.com/Hawkar-usls/Janus-Fundamentum)
2. [AIFC](https://github.com/Hawkar-usls/AIFC)
3. [janus-io-public](https://github.com/Hawkar-usls/janus-io-public)
4. [janus-distributed-ai-swarm](https://github.com/Hawkar-usls/janus-distributed-ai-swarm)

Creative technology is separated into [Janus_Genesis](https://github.com/Hawkar-usls/Janus_Genesis).

Current account-wide portfolio authority: [`Hawkar-usls/Janus/portfolio-index.json`](https://github.com/Hawkar-usls/Janus/blob/main/portfolio-index.json).

## Preservation policy

> **JANUS PRESERVES THE PATH, NOT ONLY THE DESTINATION.**  
> **TO UNDERSTAND WHAT JANUS BECAME, PRESERVE HOW JANUS BECAME.**

The registry is not only a record of outcomes. It preserves the **path of becoming**: the assumptions, tests, failures, observations, corrections, supersessions, and descendants that explain why a later JANUS state exists.

```text
proposal
→ evidence gate
→ test / red-team
→ result / null / obstruction / unresolved
→ correction / supersession
→ preserved lineage
```

Historical objects are not silently rewritten to match later conclusions. A newer audit/status layer governs current interpretation while the earlier object remains available for provenance.

Machine-readable preservation principle: [`data/JANUS-PRESERVES-THE-PATH-v1.0.json`](data/JANUS-PRESERVES-THE-PATH-v1.0.json).

Presentation follows the account's [public repository standard](https://github.com/Hawkar-usls/Janus/blob/main/docs/PUBLIC_REPOSITORY_PRESENTATION_STANDARD.md). No affiliation with MIT is implied by the presentation style.


<!-- JANUS-LIVING-README:BEGIN -->
## Living README — fleet evidence (pilot)

The [LIVING README contract](contracts/JANUS_LIVING_README-v1.json) extends the existing [contour inventory workflow](https://github.com/Hawkar-usls/janus-meta-registry/actions/workflows/janus-contour-inventory-health.yml) with a public read-only census. The run summary and artifact distinguish README presence, declared review date and exact-HEAD CI metadata from runtime attestation. New public repositories require classification; external and private repositories are not enrolled. No cross-repository write authority is granted. Until the pilot is merged and observed, automatic publication remains HOLD.
<!-- JANUS-LIVING-README:END -->
