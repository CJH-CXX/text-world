# V034 Android original-organization mapping (independent increment)

This is a strictly local, explicit migration of an already existing, verified structured external archive organization, not new formation, new joining, disciple acceptance, relocation, or reward settlement. No provider key, model request, real user archive, APK, signing material or generated live fixture is in this package. Requires the actual V034 merged core and mobile bridge, including the V1/V2 organization notice fix; not compatible with unmodified V033 backend.

## User flow

- `世界意识 → 原档组织映射` (also on world details) appears only for portable-world views with actual organization migration records support. Reads verified original source and current revision.
- Original aggregate population (e.g. 500) is explicitly not an actual running membership list. Each real named candidate shows original role/source association. Only required verified current player-manager row starts checked; every nonowner candidate explicitly individually confirmed. Search is available for large named lists; no bulk-selection action. Explicit deceased predecessor historical rows have original status and source date and are never checkbox/operational candidates. Uncertain authority, conflicting location/status or original source are read-only blocked.
- `核对明确具名名单` is read-only; a second sheet shows the exact selected/unselected/historical set, original locality, historical counts vs actual roster, unknown treasury (not zero), locked governance, and no new membership/reward/disciples. Selecting only owner creates proposed runtime status, not a fabricated viable roster. `返回修改明确名单` preserves explicitly chosen rows and invalidates old authorization on edits.
- Only explicit `确认登记原有组织` sends the server opaque token and exact source/candidate digests, world/revision/request. Actual response must contain committed=true, exact revision+1, matched persisted receipt and current group, no new join/reward, preserved plot/actor/time/owner ledgers. No automatic retry; uncertain result rereads world. Existing mapping history labels recorded-at-registration, not current live count. Current manager label comes from actual DTO. V5 disciple configuration may be opened separately, not automatically applied.

## Integration

From the independent increment copy the two Java files under `app/src/com/lumen/textworld/` and apply `integration.patch` from the V034 `mobile_integration` root (`patch -p1 < /path/to/integration.patch`). Patch changes only WorldPanels and StoryFlow entry/label, without changing the notice logic, core, JNI, old chapter/undo, or other V5 features. Add both source names, tests and this file to explicit public whitelist as appropriate. The target base is `v034_integrated`, after the actual `TW-org-migration-1`/`-2` notice fix; if the surrounding file changes, apply the two hunks manually rather than overwrite it.

Operations: `organization_import_inspect{id,revision}`, `organization_import_preview{id,revision,org_id,members}`, `organization_import_confirm{id,revision,token,request,candidate_sha256,source_digest,confirmed:true}`. Receipt and projected groups are from the real backend. `TW-org-migration-1` receipts remain supported for read/replay. No Java computes trusted hashes or claims counts not in source.

## Verified in real local host and compiler

- **8 synthetic actual integrated mobile.handle scenarios**, exercising ordinary named mapping and preexisting finite new-join-reward guard, confirmed historical predecessor separate, owner-only proposed, unknown locality, unknown leader, uncertain predecessor, actual predecessor present conflict, old V1 replay. Actual explicit token/source/candidate/revision errors rejected, preview untouched, single real receipt and duplicate replay not a new mutation. Kernel records prefix, actors, world, domain state unchanged; no new join/reward and empty runtime treasury. Native and portable export/re-import exact replay; 0 model calls. Real same-span notice registered/reward=false; actual named runtime card current manager and unknown original treasury.
- **97 actual DTO JVM assertions PASS**, **6 source contract tests PASS**.
- **Three synthetic raw external JSON device fixtures pass actual `portable_preview`/`portable_confirm`/migration mobile.handle**, zero provider calls. Fixture generator reads only the repository's synthetic sample. Historical, owner-only, uncertain source.
- Actual Android 35 SDK, ECJ Java 8 compilation, D8 and aapt2 link for all production classes (53 Java) plus separate V034 Instrumentation and synthetic assets: PASS. Production independent compilation DEX 790384 B SHA256 `359c266d8ef347c5cc3b2168faee9a88559af524d582f3c68456172d306d2802`; separate test DEX 23612 B SHA256 `7aa3654c0c7ce7af91d4b2a6770b7cb09fe325fd16b43d9592c4b13fe142660f`. These are compiled verification artifacts, not a released APK. **Actual Android device/emulator execution not run in this host** (no KVM); use the target test CI.

Host fixture and JVM from the independent directory (set `ROOT` to actual V034 merged source and `T` to official SDK toolchain):

    python -B tests/make_org_fixtures.py "$ROOT" /tmp/v034-org-dtos.json
    python -B tests/test_org_ui_contract.py
    java -jar "$T/ecj.jar" -17 -encoding UTF-8 -cp "$T/json.jar" -d /tmp/v034-org-jvm \
      "$ROOT/mobile_integration/app/src/com/lumen/textworld/RuleConfigProtocol.java" \
      "$ROOT/mobile_integration/app/src/com/lumen/textworld/DiscipleProtocol.java" \
      app/src/com/lumen/textworld/OrganizationMigrationProtocol.java tests/OrganizationMigrationProtocolTest.java
    java -cp "/tmp/v034-org-jvm:$T/json.jar" com.lumen.textworld.OrganizationMigrationProtocolTest /tmp/v034-org-dtos.json

## Standalone real Android QA instrumentation increment

Test `tests/keystore/V034OrganizationInstrumentation.java`, manifest `tests/keystore/V034OrganizationManifest.xml`, generator `tests/make_v034_org_device_assets.py`. Generate only synthetic assets with:

    python -B tests/make_v034_org_device_assets.py "$ROOT" "$D/org-assets"

Compile Java with `android-35/android.jar` and compiled V034 production classes, D8 `--min-api 29 --lib android.jar --classpath <production class dir>`, aapt2 link this test manifest with `-I android.jar --min-sdk-version 29 --target-sdk-version 34 -A "$D/org-assets"`, then add test DEX and sign using the target APK's disposable-test signing key. No real release key in this increment. Install only on disposable emulator; test has strict `disposable_emulator=true` and goldfish/ranchu guard, requires offline app setting.

    adb shell am instrument -w -r -e disposable_emulator true com.lumen.textworld.next.organizationqatest/com.lumen.textworld.V034OrganizationInstrumentation

Assert `INSTRUMENTATION_CODE: -1` and `historical_never_selectable=true`, `explicit_preview_no_commit=true`, `actual_named_mapping_no_reward=true`, `owner_only_proposed=true`, `uncertain_source_blocked=true`. Actual on-device code checks real checkbox defaults and disabled owner, deceased historical non-selectable row, back/preview no commit, actual one receipt and cardinality with separate count, real runtime group current management/notice, proposed owner-only, uncertain source read-only, prior save backup unchanged and API usage unchanged. Any failure returns stage and visible synthetic controls. No real private text is included.
