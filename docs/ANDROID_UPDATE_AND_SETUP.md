# CS-next Android APK updates and first-run setup

## Update identity

- Product application ID is fixed as `app.csnext.product`.
- Product version codes come from the monotonically increasing GitHub Actions workflow run number.
- Android preserves the app-private `filesDir` when an APK is installed as an update with the same application ID and signing certificate. This preserves Debian/PRoot, the CS engine, Cybara, Workspace preferences, and local service configuration.
- Uninstalling the app deletes that private data. Never instruct the owner to uninstall for ordinary updates.

## Why a persistent signing key is mandatory

GitHub-hosted runners are ephemeral. The default Android debug keystore is generated on a runner and is not guaranteed to be the same on the next run. Two product artifacts were inspected:
- Previous product artifact (run 52204771931): SHA-256 signing certificate fingerprint `04b05aaf3869b74c02e7eb2ecb2550b92f8b883cffe832329c3c8d729c631a50`.
- Later product artifact (run 52218254742): SHA-256 signing certificate fingerprint `8a98b4e9ebb2e18373f6d9021cd211a617a27908450470e5b0d9be756ba1668f`.

The certificates differ, so Android correctly refuses an in-place update between those artifacts. The old private signing key was not retained by CI and cannot be reconstructed from an APK.

Do not commit a signing keystore or its password to this public repository. Configure these repository Actions secrets once:
- `CSNEXT_DEBUG_KEYSTORE_BASE64`: base64 encoding of the owner-controlled JKS/PKCS12 keystore.
- `CSNEXT_DEBUG_KEYSTORE_PASSWORD`: keystore password.
- `CSNEXT_DEBUG_KEY_ALIAS`: key alias.

Use the same password for the JKS store and private key. Add the three values in GitHub: repository **Settings → Secrets and variables → Actions → New repository secret**. Set `CSNEXT_DEBUG_KEYSTORE_BASE64` to the contents of the supplied Base64 text file, `CSNEXT_DEBUG_KEYSTORE_PASSWORD` to the supplied password, and `CSNEXT_DEBUG_KEY_ALIAS` to `csnext-product`. The generated owner-controlled update key currently has SHA-256 certificate fingerprint `02b5e9e141f90c4b30364871fe55079ee872c11021963c922e534905806af0ba`. Keep a secure backup of the `.jks` file and never regenerate it after installation. The product APK workflow intentionally stops if these secrets are absent. This is a private sideload update key, not Play Store/release signing.

## One-time migration

Because the currently installed APKs were signed with ephemeral keys that CI no longer possesses, one final uninstall may be unavoidable when moving to the first APK signed by the persistent key. Android cannot preserve app-private data across that uninstall, so the initial runtime setup will need to run once more. After installing the persistent-key APK, future builds must use the same key and higher version code; they must install over the existing app and must not repeat Debian/PRoot provisioning.

## First-run progress UI

The product UI must show named setup stages and human-readable explanations. Raw shell output remains in internal logs only. A percentage may be shown only when the downloader reports a measured byte-based percentage; do not invent an ETA or overall percentage for APT/PRoot stages whose duration is unknown.
