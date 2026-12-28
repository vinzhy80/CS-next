# CS-next Android APK updates and first-run setup

## Update identity

- Product application ID is fixed as `app.csnext.product`.
- Product version codes come from the monotonically increasing GitHub Actions workflow run number.
- Android preserves the app-private `filesDir` when an APK is installed as an update with the same application ID and signing certificate. This preserves Debian/PRoot, the CS engine, Cybara, Workspace preferences, and local service configuration.
- Uninstalling the app deletes that private data. Never instruct the owner to uninstall for ordinary updates.

## Product APK signing and update compatibility

The product workflow builds a personal-use **debug APK** and does not require a release keystore or repository signing secrets. GitHub's default Android debug key is sufficient to produce and install the APK.

A stable owner-controlled debug key is optional but recommended when the owner needs to install future APK builds over an existing installation without uninstalling. GitHub-hosted runners are ephemeral, so their default debug key may change between runs. Android rejects an in-place update when the signing certificate differs.

If stable in-place updates are required, configure an owner-controlled JKS/PKCS12 key using GitHub Actions secrets:
- `CSNEXT_DEBUG_KEYSTORE_BASE64`: Base64-encoded keystore.
- `CSNEXT_DEBUG_KEYSTORE_PASSWORD`: keystore password.
- `CSNEXT_DEBUG_KEY_ALIAS`: key alias.

Keep a secure backup of the keystore and never regenerate it after installing an APK signed with it. These secrets are optional for building the APK; they are not release signing credentials and are not required for private first-time installation.

## One-time migration

Because the currently installed APKs were signed with ephemeral keys that CI no longer possesses, one final uninstall may be unavoidable when moving to the first APK signed by the persistent key. Android cannot preserve app-private data across that uninstall, so the initial runtime setup will need to run once more. After installing the persistent-key APK, future builds must use the same key and higher version code; they must install over the existing app and must not repeat Debian/PRoot provisioning.

## First-run progress UI

The product UI must show named setup stages and human-readable explanations. Raw shell output remains in internal logs only. A percentage may be shown only when the downloader reports a measured byte-based percentage; do not invent an ETA or overall percentage for APT/PRoot stages whose duration is unknown.
