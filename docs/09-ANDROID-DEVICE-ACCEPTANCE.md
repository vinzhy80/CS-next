# 09 — Android device acceptance checklist

This checklist is the release gate for the current Android APK. CI build success proves that the selected source revision can be packaged; it does not prove installation, Android service lifecycle, media-provider behavior, rendering performance, or real provider access.

## Required evidence

Record the APK workflow run URL, source commit SHA, APK artifact name, package version, device model, Android version, free storage before/after, and the result of each scenario. Do not mark a scenario passed from screenshots of source code or from a CI build alone.

## On-device scenarios

| ID | Scenario | Procedure | Pass condition |
|---|---|---|---|
| A-01 | Install and launch | Install the APK from the build artifact using Android's package installer; launch normally. | Installation completes without signature/package conflict; app opens without crash. |
| A-02 | Workspace continuity | Create/open a Workspace and Project; navigate between all Project tabs; background and reopen the app. | Correct Workspace/Project remains selected; no cross-project data leakage. |
| A-03 | Media import | Import one image, one audio file, and one video from Android's document picker. | Each file imports once; title, MIME type, size and checksum persist; original files remain unchanged. |
| A-04 | Rights handling | Review an asset as unknown, verified with license/evidence, and restricted. | Unknown stays unresolved; verified requires evidence; restricted media is blocked from handoff. |
| A-05 | Research | Search Wikipedia, Crossref and OpenAlex; advance a page; promote a candidate; capture source and add a quote. | Candidate provenance persists; pagination advances; captured source/evidence remains linked to the selected claim. |
| A-06 | Planning and validation | Create a concept, script and scenes; deliberately mismatch target duration and leave one media requirement unassigned; run validation. | Findings identify the correct scene/field and do not silently modify the plan. |
| A-07 | Agent runtime | Configure a real available provider; start local gateway; send a prompt; leave an unsent draft and recreate the Activity. | Gateway is reachable only through authenticated loopback; session history and unsent draft recover; no fabricated reply is shown. |
| A-08 | Timeline | Build from Scene Plan; add compatible tracks; move a clip across compatible tracks; trim/split; change gain/fades/transitions. | Operations persist after reopening; incompatible/locked moves are rejected; source media is not modified. |
| A-09 | Render and QC | Render a representative short project and inspect the generated artifact and QC report. | Output is playable; dimensions, duration, codecs, audio peaks/clipping, streams and checksums match the artifact. |
| A-10 | Export | Approve content after QC, create handoff ZIP, save it through Android's document picker, then reopen the ZIP. | ZIP opens; embedded manifest and checksums verify; rights/provenance warnings remain visible; no remote publish is claimed. |
| A-11 | Lifecycle and pressure | Background app during a long render; return; test low free storage and gateway unavailable. | Job state recovers without duplicate output; failures are explicit; existing assets remain intact. |

## Current limitation

No physical Android device session is available to this implementation run. A-01 through A-11 remain **BLOCKED / NOT VERIFIED** until an APK built from the latest source is installed and these scenarios are executed on the target phone. Do not convert CI build success into a device-verification claim.
