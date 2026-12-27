# DeviceKeyStore synthetic Android instrumented test

The app class uses AndroidKeyStore AES-256 GCM, provider-generated random 96-bit IV,
schema/application AAD, no-backup application-private AtomicFile, exact format bounds,
GCM tag verification, safe null for load failure and bool for save/clear.
No provider network requests. Do not put the returned Bundle in activity instance state,
normal preferences, exported games, logs, diagnostics or backups.
Saving an explicit validated replacement can recover after a lost alias, but load never creates one.
Same package and signing certificate must be retained across upgrades. Uninstalling, clearing
app data, transferring to another device, deleting the key or corrupting the file requires re-entry.

This instrumentation is for an isolated CI emulator with no real provider credentials.
Compile DeviceKeyStoreInstrumentation.java against the app class and Android SDK; use
AndroidManifest.xml for the separate instrumentation APK, signed with the same test key.
Install app + instrumentation, then on that disposable emulator:

    adb shell am instrument -w -e disposable_emulator true com.lumen.textworld.next.keystoretest/com.lumen.textworld.DeviceKeyStoreInstrumentation

It refuses to overwrite an existing vault or alias. It tests exact reload, encryption envelope,
fresh IV, no plaintext marker, invalid inputs, interrupted AtomicFile write, wrong AAD, tamper, truncation, lost Keystore alias,
re-save and clear. No production APK or signing operation is performed by this test source.

For a credential persistence smoke test across two versions implementing this same schema,
1. invoke with additional flags `-e phase before_upgrade` on a clean emulator;
2. install the newer same-signature application via `adb install -r` (do **not** uninstall/clear);
3. invoke the test with `-e phase after_upgrade`, which verifies and clears the synthetic credential.

The Android CI smoke workflow builds the real SDK instrumentation and runs it on a disposable emulator.
Device results apply only to a completed CI run of the same source revision.
Only the synthetic marker appears in source; no genuine credential was created or inspected.

