package com.lumen.textworld;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.ContextWrapper;
import android.os.Bundle;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.KeyStore;
import java.util.Arrays;

/**
 * Run on a disposable, freshly installed emulator only. Never against a user's
 * configured device. Uses synthetic values; no external requests or real keys.
 */
public final class DeviceKeyStoreInstrumentation extends Instrumentation {
    private static final String ALIAS = "com.lumen.textworld.next.provider.aes.v1";
    private static final String FILE_NAME = "tw_provider_v1.enc";
    private static final String SAMPLE = "SYNTHETIC-LOCAL-TEST-NOT-A-REAL-CREDENTIAL-3bb0";
    private static final String MODEL = "synthetic-test-model";
    private String mode = "";

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        if (args != null && "true".equals(args.getString("disposable_emulator"))) {
            mode = args.getString("phase", "full");
        }
        start();
    }

    private static void need(boolean ok, String msg) throws Exception {
        if (!ok) throw new Exception(msg);
    }
    private static KeyStore keys() throws Exception {
        KeyStore k = KeyStore.getInstance("AndroidKeyStore");k.load(null);return k;
    }
    private static File file(Context c) { return new File(c.getNoBackupFilesDir(), FILE_NAME); }
    private static boolean existing(Context c) throws Exception {
        File f = file(c);
        return f.exists() || new File(f.getPath()+".new").exists()
                || new File(f.getPath()+".bak").exists() || keys().containsAlias(ALIAS);
    }
    private static boolean expected(Bundle b) {
        return b != null && SAMPLE.equals(b.getString("key")) && MODEL.equals(b.getString("model"));
    }
    private static boolean contains(byte[] haystack, byte[] needle) {
        for (int i=0;i<=haystack.length-needle.length;i++) {
            boolean equal=true;
            for (int j=0;j<needle.length;j++) if (haystack[i+j]!=needle[j]) {equal=false;break;}
            if (equal) return true;
        }
        return false;
    }
    private static void saveSynthetic(Context c) throws Exception {
        need(DeviceKeyStore.save(c,SAMPLE,MODEL),"synthetic_save");
        need(expected(DeviceKeyStore.load(c)),"reload");
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        Context c = getTargetContext();
        boolean syntheticOwned = false;
        int exit = Activity.RESULT_CANCELED;
        try {
            need(mode.equals("full") || mode.equals("before_upgrade") || mode.equals("after_upgrade"),"disposable_test_flag_required");
            if (mode.equals("after_upgrade")) {
                // Only clean/preserve this exact test marker, not any other configuration.
                need(expected(DeviceKeyStore.load(c)),"upgrade_synthetic_value_not_found");
                syntheticOwned = true;
                need(DeviceKeyStore.clear(c),"upgrade_clear");
                need(!existing(c)&&DeviceKeyStore.load(c)==null,"upgrade_clear_reload");
            } else {
                need(!existing(c),"refusing_to_touch_existing_vault");
                syntheticOwned = true;
                need(DeviceKeyStore.load(c)==null,"initial_empty");
                need(!DeviceKeyStore.save(c,"bad key",MODEL),"reject_header_space");
                need(!existing(c),"invalid_input_created_vault");
                saveSynthetic(c);
                byte[] first=Files.readAllBytes(file(c).toPath());
                need(!contains(first,SAMPLE.getBytes(StandardCharsets.UTF_8))
                        && !contains(first,MODEL.getBytes(StandardCharsets.UTF_8)),"no_plaintext");
                if (mode.equals("before_upgrade")) {
                    syntheticOwned=false;
                    result.putString("stream","Synthetic vault saved for same-signature upgrade check.");
                    finish(Activity.RESULT_OK,result);return;
                }
                saveSynthetic(c);
                byte[] second=Files.readAllBytes(file(c).toPath());
                need(!Arrays.equals(first,second),"fresh_ciphertext");
                need(!Arrays.equals(Arrays.copyOfRange(first,16,28),Arrays.copyOfRange(second,16,28)),"fresh_iv");
                need(!DeviceKeyStore.save(c,SAMPLE,"bad/model"),"reject_model");
                need(expected(DeviceKeyStore.load(c)),"invalid_save_preserved_old_vault");

                AtomicFile atomic = new AtomicFile(file(c));
                FileOutputStream interrupted = atomic.startWrite();
                interrupted.write(new byte[]{1,2,3,4});
                atomic.failWrite(interrupted);
                need(expected(DeviceKeyStore.load(c)), "interrupted_atomic_write_preserved");
                Context wrongAad = new ContextWrapper(c) {
                    @Override public String getPackageName() {return "com.lumen.textworld.different";}
                };
                need(DeviceKeyStore.load(wrongAad)==null,"aad_mismatch");
                byte[] damaged=second.clone();damaged[damaged.length-1]^=1;
                Files.write(file(c).toPath(),damaged);
                need(DeviceKeyStore.load(c)==null,"reject_tamper");

                saveSynthetic(c);
                byte[] truncated=Files.readAllBytes(file(c).toPath());
                Files.write(file(c).toPath(),Arrays.copyOf(truncated,25));
                need(DeviceKeyStore.load(c)==null,"reject_truncation");
                saveSynthetic(c);
                keys().deleteEntry(ALIAS);
                need(DeviceKeyStore.load(c)==null,"lost_key");
                need(!keys().containsAlias(ALIAS),"load_did_not_generate_key");
                saveSynthetic(c);
                need(DeviceKeyStore.clear(c),"clear");
                need(!existing(c)&&DeviceKeyStore.load(c)==null,"clear_reopen");
            }
            result.putString("stream","DeviceKeyStore synthetic-only instrumented checks passed.");
            exit = Activity.RESULT_OK;
        } catch (Exception problem) {
            // Never return exception details from encryption/credentials.
            result.putString("stream","DeviceKeyStore test failed; inspect sanitized test assertions.");
        } finally {
            if (syntheticOwned) DeviceKeyStore.clear(c);
        }
        finish(exit,result);
    }
}

