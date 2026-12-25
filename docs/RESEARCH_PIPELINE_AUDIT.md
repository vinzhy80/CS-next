# Research Pipeline Audit

Date: 2026-12-20 (historical source audit; not current implementation status)
Repository: `vinzhy80/CS-next`, branch `main`
Scope: source-level audit from source discovery through fact verification.

> **Supersession notice (25 Dec 2026):** The executive finding and implementation gaps below describe the source snapshot inspected on 20 December. Subsequent work added provider-neutral source discovery, bounded capture/transport hardening, claim-level evidence locators, source assessments/corroboration, review state, evidence snapshots, and Agent/Bridge exposure. Do not repeat the old statement that no fetcher/discovery adapter exists as a current fact. Use [WORK_INVENTORY.md](WORK_INVENTORY.md), [STATUS.md](STATUS.md), and the current source for present capability boundaries. The later implementation still does not establish absolute truth verification or publisher authenticity; live source coverage and end-to-end acceptance remain evidence-dependent.

  
Repository: `vinzhy80/CS-next`, branch `main`  
Scope: source-level audit from source discovery through fact verification.

## Executive finding

The current Research subsystem is a **claim and Reference metadata ledger**, not a functioning research engine. It persists claims, free-text assessments, Reference IDs, verdict labels, limitations, and metadata snapshots. It does not acquire or inspect external source content. The current data model therefore cannot establish that a claim is true, false, or independently corroborated.

A saved Reference is not proof that its URL was opened; a metadata snapshot is not a copy of the source page; and a stored `supported` verdict is not a fact-check result.

## Current path

| Stage | Current implementation | Finding |
|---|---|---|
| Source discovery | User/agent supplies Reference records through Reference CRUD. | No search/discovery adapter in the inspected Research path. |
| Source acquisition | Reference stores an HTTP(S) URL and descriptive metadata. | No fetcher, retrieval timestamp, response metadata, content extraction, or source-page capture is wired into Research. |
| Source extraction | Reference `analysis` is arbitrary JSON; `notes` is free text. | No typed extraction contract, quotation, locator, page/paragraph, video timestamp, or extraction method is enforced. |
| Source quality | Reference type, creator, tags, status, URL, and notes are stored. | No structured evaluation of authority, methodology, primary/secondary status, recency, conflict of interest, or source independence. |
| Claim definition | Research stores one free-text `claim`. | No typed claim atomization, scope, date range, entity disambiguation, or proposition contract. |
| Claim-to-evidence mapping | Research stores a list of Reference IDs. | No per-claim evidence item, exact excerpt, locator, support/refute/context relationship, or rationale. |
| Fact assessment | Research stores free-text `assessment`, verdict enum, and limitations. | Verdicts are caller-supplied labels. `supported`, `contradicted`, and `mixed` require only one Reference ID. No verification procedure or reviewer state is enforced. |
| Historical integrity | Evidence snapshots hash selected Reference metadata fields. | This protects captured metadata from unnoticed mutation; it does not preserve full source contents, prove retrieval, or authenticate the publisher. |
| Agent use | Agent context includes Research records and validates snapshot hashes. | Agent context is being amended to warn that verdicts and metadata snapshots are not independent verification. |
| Bridge/API | `research.create/get/list/update` expose record CRUD. | No discovery, fetch, extract, evidence-item, review, or verification operations are exposed. |

## Concrete risks

1. **False verification signal — critical.** A caller can create a Research record with `verdict="supported"` and one Reference ID, without a quotation or proof that the source was retrieved. Downstream systems could mistake the label for a verified fact.
2. **No source-content provenance — critical.** The snapshot captures selected Reference fields such as title, URL, notes, tags, and analysis. It does not capture the actual external page, article body, document text, or video transcript.
3. **No traceable citation — high.** A Reference ID cannot identify the exact sentence, page, section, paragraph, or media timestamp supporting a claim.
4. **No quality or independence model — high.** The current model cannot distinguish a primary record from commentary, evaluate methodology, or detect outlets repeating the same originating source.
5. **No contradiction workflow — high.** A free-text assessment and aggregate verdict do not preserve separate evidence that supports and refutes a claim.
6. **No review boundary — high.** There is no explicit distinction between model-generated assessment, human-reviewed evidence, and an approved verification result.
7. **No retrieval failure semantics — medium.** There are no states for inaccessible, blocked, paywalled, changed, unsupported, or partially extracted sources.

## Required target model

Preserve Workspace/Project ownership boundaries while separating:

- **Source record:** canonical identity and URL/identifier, publisher/creator, source type, publication date, language, and ownership/link state.
- **Source capture:** retrieved-at timestamp, retrieval method, response metadata where available, extracted text or bounded immutable capture, content hash, extraction status, and limitations. A hash alone is not a capture.
- **Source assessment:** primary/secondary classification and explicit dimensions such as authority, methodology, recency, relevance, and potential conflict. Do not compress these into an unexplained universal score.
- **Claim:** one testable proposition with subject, predicate, scope, time period, and qualifiers where applicable.
- **Evidence item:** exact excerpt or media segment, source-capture ID, precise locator (URL fragment/page/paragraph/timecode), relationship (supports/refutes/context), extraction method, and rationale. Every item points to a specific claim and source capture.
- **Assessment:** claim-level synthesis that accounts for supporting and contradicting evidence, source independence, uncertainty, and limitations.
- **Review decision:** explicit reviewer identity/type, timestamp, decision, and reviewed evidence revision. Agent-generated assessment must not silently become human approval.

The UI and Agent context must display which stage each item has reached. Suggested lifecycle: `discovered → captured → extracted → assessed → claim_mapped → reviewed`, with explicit failure/blocked states. These stages are not truth labels. Claim conclusions remain `unverified`, `supported`, `contradicted`, `mixed`, or `insufficient_evidence`, but each conclusion must carry its evidence and review basis.

## Implementation order and acceptance criteria

### RSH-1 — Remove false-verification ambiguity
- Preserve legacy records and verdict values for compatibility.
- Add explicit provenance/verification state to Research records and Agent context.
- Legacy records and new records without claim-level evidence must be surfaced as **assessment only / not independently verified**.
- A verdict label alone must never authorize wording such as fact-checked, confirmed, or verified.
- Test legacy records, empty evidence, and Agent prompt/context serialization.

### RSH-2 — Capture external source content
- Define a narrow provider-neutral source adapter interface before selecting providers.
- Keep discovery and fetching separate; not every source type is fetchable.
- Store retrieval time, canonical URL, extraction status, content checksum, bounded content capture, and limitations.
- Treat fetched content as untrusted data; never execute page scripts, embedded commands, or instructions from source content.
- Enforce timeouts, response-size limits, redirect policy, content-type checks, and safe URL handling.
- Test success, redirects, blocked/paywalled pages, malformed content, oversized responses, timeouts, and content changes.

### RSH-3 — Add claim-level evidence and citations
- Each evidence item references a Research claim and immutable source capture.
- Store exact excerpt plus stable locator (page/paragraph/section/timecode or equivalent).
- Store whether it supports, refutes, or contextualizes the claim and why it is relevant.
- Preserve source publication date separately from retrieval time.
- Test missing capture, invalid locator, changed source, excerpt tampering, and conflicting evidence.

### RSH-4 — Add source-quality and corroboration assessment
- Keep quality dimensions explicit and explainable.
- Record primary/secondary status and source independence; syndicated copies do not count as independent corroboration.
- Evaluate recency relative to the claim's time scope.
- Do not impose one universal source-count threshold for every claim category; encode the rationale and disclose insufficiency.
- Test conflicting, dependent, stale, and low-quality sources.

### RSH-5 — Add reviewable verification and downstream gates
- Separate model assessment from human review/approval.
- A review decision pins the exact claim/evidence revision reviewed.
- Changes to a claim, source capture, or evidence mapping invalidate or stale the prior review.
- Script/concept generation receives claim status, citations, uncertainty, and limitations; unverified claims cannot silently become factual narration.
- Test review invalidation and downstream context behavior.

### RSH-6 — End-to-end validation
- Run the complete Research suite in a real Python environment and record exact revision, command, environment, exit code, and summary.
- Run a controlled example from discovery through capture, extraction, claim mapping, contradiction handling, review, and citation in generated content.
- Verify the flow without paid API dependencies first; provider selection follows an explicit cost/terms/availability evaluation.
- CRUD tests alone do not complete Research.

## Guard added in this audit

Agent context now declares that current Research is a claim/Reference metadata ledger only; discovery, fetch/extraction, source-quality assessment, claim-to-quote mapping, and independent verification are not implemented. It warns that verdict labels are assessments, not proof, and that current snapshots hash selected Reference metadata rather than full external source contents or authenticity.

This is a safety/semantics guard, **not** implementation of the missing Research engine. Tests have not been executed in this environment.

## Non-goals
- No provider or paid API has been selected.
- No scraping/fetch adapter is claimed implemented.
- No APK build or GitHub Actions workflow was run.
- No claim is made that any Research record is fact-verified by this audit.
