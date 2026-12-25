# Codex Task — Research Source Transport SSRF Hardening

> **Superseded task handoff (25 Dec 2026):** The original queued Stage A dependency is obsolete. Research source transport, SSRF/DNS-rebinding safeguards, source discovery/capture, and claim evidence have since received implementation work. Do not execute this task verbatim or assume its old starting state. First inspect current `main`, [WORK_INVENTORY.md](WORK_INVENTORY.md), and [RESEARCH_PIPELINE_AUDIT.md](RESEARCH_PIPELINE_AUDIT.md); create a new narrowly scoped task only for a concrete remaining defect evidenced in current source. The old “wait for Stage A” instruction is not an active project gate.

Status: SUPERSEDED — do not execute verbatim; inspect current source and inventory for any newly evidenced defect.
Repository: `vinzhy80/CS-next`
Branch: `main`
Starting source: `engine/source_capture.py` (inspect current HEAD; do not assume a stale SHA).
Owner: Codex running in a real terminal attached to this repository.

## Objective

Remove the DNS time-of-check/time-of-use gap in Research source fetching. The current code resolves a hostname in `_validate_public_http_url()`, checks that the returned addresses are global, and then lets `urllib.request` open the hostname independently. The actual socket connection can therefore resolve to a different address after validation. A second DNS lookup is not proof that the connected peer is the address that was checked.

## Allowed scope

- `engine/source_capture.py`
- `tests/test_source_capture.py`
- Add a narrowly scoped helper module only if necessary and document why.

Do not change Research record schemas, Bridge routes, Agent context, provider selection, Workspace/Project semantics, dependencies or unrelated modules.

## Required implementation properties

1. Resolve each hostname once for each connection attempt and validate every returned address. Reject non-global, loopback, private, link-local, multicast, reserved, unspecified and IPv4-mapped unsafe addresses.
2. Pin the actual TCP connection to one of the validated IP addresses. Preserve the original hostname for HTTP Host routing and, for HTTPS, TLS SNI and certificate hostname verification. Do not disable certificate verification.
3. Revalidate and independently pin every redirect destination. Enforce the redirect count and reject HTTPS-to-HTTP downgrade unless a deliberate, documented policy explicitly allows it (default must reject downgrade).
4. Do not silently use environment-configured HTTP proxies unless the proxy itself is an explicitly supported and safely validated transport. Prefer a direct pinned connection for this adapter; document the behavior.
5. Preserve connection timeout, response-size limit, content-type allowlist and existing return schema.
6. Avoid connecting to an address that was not among the validated DNS answers. If trying multiple validated addresses, pin each attempt separately and apply the same validation.
7. Keep fetched content untrusted. Do not execute scripts, embedded instructions or active content.
8. Keep the implementation provider-neutral and dependency-free unless a concrete standard-library limitation is demonstrated.

Do not claim that DNS pinning alone solves every network-layer threat. Document residual risks and the exact transport guarantee.

## Tests required

Use deterministic local fake resolver/connection tests; do not depend on public internet or live DNS.

- Resolver returns a public IP then a private IP on a later call: assert the implementation does not perform an unchecked second lookup and never connects to the private address.
- Resolver returns only private/loopback/link-local/reserved/multicast/unspecified addresses: reject before connection.
- Mixed public and unsafe DNS answers: reject the hostname rather than selecting only the public answer.
- IPv4-mapped IPv6 unsafe address: reject.
- HTTPS connection uses original hostname for SNI and certificate hostname verification while socket connects to the pinned IP.
- HTTP Host header remains the original hostname.
- Redirect to a public host is resolved, validated and pinned independently.
- Redirect to private IP/localhost and HTTPS-to-HTTP downgrade are rejected before connection.
- Redirect limit, timeout, oversized body, invalid Content-Length and unsupported content type remain enforced.
- Existing capture success, HTML extraction, digest and empty-extraction tests still pass.

## Execution sequence

1. First report current HEAD, Python/platform version and dependency installation state. This task is assigned only after Stage A's no-source-change environment proof has passed.
2. Inspect current implementation and existing tests.
3. Implement the smallest transport change.
4. Run focused tests: `python -m unittest tests.test_source_capture -v` (adjust only if repository test package layout requires it; report exact command).
5. Run the full suite: `python -m unittest discover -s tests -v`.
6. Report each command, environment, exit code, pass/fail count and full relevant failure output.
7. Commit only the scoped changes. GitHub Actions may be used for relevant tests; the diagnostic APK workflow remains subject to the APK readiness gate and must not run for unrelated source changes.

## Forbidden

- Do not replace the transport with an unbounded generic scraper.
- Do not add paid services or network proxy services.
- Do not weaken TLS verification.
- Do not mark Research as independently fact-verified.
- Do not modify the product roadmap or Android project.
- Do not report tests as passed unless commands actually ran and exit codes were captured.

## Return format

- Starting and ending commit SHA.
- Changed files and concise implementation summary.
- Exact transport guarantee and residual limitations.
- Exact test commands, environment, exit codes and counts.
- Any unaddressed risk.
