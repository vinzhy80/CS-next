# Product acceptance

A requirement is delivered only when the user-visible behavior works through the real connected system. A document, screen, button, endpoint, schema, prompt, mock, or isolated unit test alone does not establish product completion.

## 1. Evidence vocabulary

- **Implemented:** working source behavior exists and is connected to the product.
- **Tested:** the relevant automated or focused check actually ran and passed.
- **Built:** the intended product artifact was generated from the identified source revision.
- **Verified on device:** the feature was exercised on a physical device. This is useful evidence but is not a prerequisite for the personal-use debug APK target unless explicitly requested.
- **Not verified:** evidence is missing or incomplete.
- **SKIP:** a specific requirement cannot reasonably be completed now because of a material external blocker. Record the reason, user impact, and revisit condition.

Never convert one state into another by implication.

## 2. First-use acceptance

- A clean first launch presents a clear product welcome and a useful next action.
- A user can begin a content task before provider setup, API-key entry, account connection, or lengthy DNA configuration.
- Runtime provisioning and routine service startup are app-managed and do not expose shell commands, tokens, ports, or internal URLs.
- Setup is progressive, resumable, and explains only relevant requirements.
- A user can skip/defer optional setup and return later without losing work.
- Errors explain impact and recovery in plain Indonesian; diagnostic detail remains available separately.

## 3. Core product acceptance

- Workspace creation, switching, DNA editing, reusable resources, and persistence work.
- Project creation, brief/override, lifecycle, artifact lineage, and recovery work.
- Workspace data and Project data remain correctly scoped.
- Research captures accessible sources with provenance, evidence, locators, and honest inspection coverage.
- Reference analysis separates actual observations, inferences, and unknowns; no false modality claims.
- Adaptive workflow supports materially different content types and does not force irrelevant stages.
- Media discovery/import, rights review, attribution, and scene/artifact attachment behave honestly.
- Production and editing are non-destructive, revisioned, and connected to real output paths.
- Quality checks, export, checksum/manifest, open/share, and manual publishing handoff work for supported deliverables.
- Account performance uses actual connected data and clearly reports unavailable integrations.
- Provider errors, model catalog mismatches, costs, and capabilities are surfaced accurately.

## 4. UX acceptance

Every primary screen must have:
- a clear purpose and primary action;
- understandable Indonesian labels;
- appropriate information hierarchy and progressive disclosure;
- usable mobile/touch layout and accessibility semantics;
- preserved state across navigation/resume;
- loading, empty, success, warning, failure, and retry states as applicable;
- no dead controls, fake success, redundant setup, or exposed internal machinery.

The whole app must feel like one coherent Content Studio, not unrelated technical screens.

## 5. Technical acceptance

- Bridge is authenticated and loopback-only.
- Workspace/Project isolation and validation are enforced below the UI.
- Agent/MCP operations are scoped and allowlisted.
- Filesystem and media operations validate paths and content.
- Jobs, revisions, cancellation, recovery, and outputs maintain consistent identifiers and states.
- Security, rights, provenance, and cost boundaries are respected.
- Tests cover changed behavior and important regressions.

## 6. APK delivery

The intended artifact is the personal-use **product debug APK**, not a diagnostic-only package. Build it from the exact source revision reported. Verify build exit status, artifact existence, application/package identity, launcher/manifest, version, size, and SHA-256. Preserve the artifact and workflow evidence where available.

Release signing, owner keystore, signed-release APK, physical-device installation, and device-only acceptance are not prerequisites unless the owner explicitly changes the target.

## 7. Final report

Report:
- what changed and where;
- exact commit/source revision;
- focused and final checks actually run;
- product APK build status and artifact evidence, if built;
- remaining limitations and SKIP items;
- current completion estimate only when based on a fresh audit of implementation and acceptance evidence.

Do not repeat a historical percentage or call the product complete from documentation alone.
