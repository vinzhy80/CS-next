# OpenCode ARM64 experiment

**Status:** Experimental compatibility probe; not a production integration.
**Scope:** Determine whether the official OpenCode CLI can run in the Linux ARM64 Debian userspace used by CS-next and whether a currently free OpenCode model can answer a live request.
**Architecture boundary:** Cybara remains the selected production agent runtime. OpenCode is a coding-agent runtime, not a drop-in Cybara provider/API. Do not add it to the production provider picker or replace Cybara based on CLI installation alone.

## Why this is a separate experiment

OpenCode publishes standalone Linux ARM64 CLI builds and its official product page describes a set of free models. Its model documentation defines free as an OpenCode/OpenCode Go catalog model with zero input price. However, the OpenCode provider is not available while signed out: the user must connect an OpenCode Console account or provide an OpenCode API key. A visible free model in the catalog is not proof that the account can invoke it.

OpenCode Console free models are temporary and may have region, availability, retention, or data-use conditions. Never assume that every model is free, permanently available, or suitable for private content. The experiment selects only a model whose current public catalog input price is zero and does not configure paid fallback.

## Run the probe

Inside the CS-next Debian ARM64 guest (or an equivalent Linux ARM64 Debian environment):

```bash
bash spikes/opencode/run-linux-arm64-smoke.sh
```

The script:
1. Requires Linux ARM64 and installs the official OpenCode CLI if it is absent.
2. Verifies that the CLI starts and reports its version.
3. Reads the public OpenCode inference model catalog and confirms at least one model has zero input price.
4. Selects a current zero-input-price model, or validates `OPENCODE_FREE_MODEL_ID` if supplied.
5. Runs a real inference only when an OpenCode Console OAuth account is already connected and `OPENCODE_RUN_LIVE=1`, or `OPENCODE_API_KEY` is supplied. It checks for an exact response marker and fails on provider errors. It never falls back to a paid model.

A successful CLI startup and free-model catalog check with no account is **PASS for installation/catalog only; live inference is SKIPPED**, not PASS. For an interactive OAuth setup, connect OpenCode using its supported `/connect` flow or `opencode auth` commands, then rerun the script with `OPENCODE_RUN_LIVE=1` in the same user environment so the saved account database is available.

## GitHub Actions

`.github/workflows/opencode-arm64-smoke.yml` runs the installation/catalog probe on a GitHub-hosted ARM64 runner when these experiment files change or when manually dispatched. To enable a real CI inference check, configure repository secret `OPENCODE_API_KEY`; optionally set repository variable `OPENCODE_FREE_MODEL_ID` to a currently listed zero-input-price model. Without credentials, the workflow must report live inference as SKIPPED.

The CI runner is Linux ARM64, not the Android phone. It does not prove PRoot compatibility, app lifecycle behavior, storage/RAM impact, UI integration, or a working product-app agent workflow. Those require a separate device test.

## Acceptance and decision rules

- **PASS — CLI:** official CLI installs and starts on Linux ARM64.
- **PASS — free catalog:** public catalog currently includes at least one zero-input-price model.
- **PASS — live inference:** an authenticated account invokes a verified zero-input-price model and returns the expected marker.
- **SKIP — live inference:** no account/key is configured. Do not report this as a successful provider test.
- **FAIL:** unsupported architecture, CLI startup failure, no free model in catalog, model not actually zero-priced, provider error, or unexpected response.

Even if all three checks pass, this only validates OpenCode as an optional standalone coding-agent experiment. It does not make OpenCode a compatible Cybara provider. Production adoption requires a separate, explicit architecture decision and a real adapter/integration acceptance test.

## Upstream references

- https://opencode.ai/docs/
- https://opencode.ai/docs/models
- https://opencode.ai/docs/providers
- https://opencode.ai/docs/console/models
- https://opencode.ai/docs/cli/providers


## Latest CI evidence — 28 December 2026

GitHub Actions run [#5](https://github.com/vinzhy80/CS-next/actions/runs/52208315857) completed **PASS** on the GitHub-hosted `ubuntu-24.04-arm` runner for source commit `44c09dde4cd49f28c0cdcb8e35668e7f025b789c`.

- Official installer successfully installed OpenCode **v2.6.7** on Linux ARM64.
- The binary started and returned its version successfully.
- The public inference catalog returned **10 zero-input-price models**; the script selected `big-pickle` and verified its catalog price was zero.
- **Live model inference: SKIPPED**, because no OpenCode Console OAuth session or `OPENCODE_API_KEY` was configured in CI.

This is a verified Linux ARM64 install/catalog result, not a live inference pass and not an Android-device test. The remaining acceptance step is to connect an OpenCode Console account through OAuth in the same Debian user environment and rerun with `OPENCODE_RUN_LIVE=1`, or provide a valid OpenCode API key through a protected environment variable. The live test must pass before OpenCode can be reported as a working free inference route.
