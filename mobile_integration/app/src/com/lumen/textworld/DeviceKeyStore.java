package com.lumen.textworld;

import android.content.Context;
import android.os.Bundle;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.Key;
import java.security.KeyStore;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Device-only provider settings; stable over same-package in-place upgrades. */
public final class DeviceKeyStore {
    private static final String ALIAS = "com.lumen.textworld.next.provider.aes.v1";
    private static final String FILE_NAME = "tw_provider_v1.enc";
    private static final int MAGIC = 0x54574B31;
    private static final int VERSION = 1;
    private static final int IV_BYTES = 12;
    private static final int TAG_BITS = 128;
    private static final int MAX_KEY_BYTES = 4096;
    private static final int MAX_MODEL_BYTES = 128;
    private static final int MAX_CIPHER_BYTES = 8 + MAX_KEY_BYTES + MAX_MODEL_BYTES + TAG_BITS / 8;
    private DeviceKeyStore() {}

    private static AtomicFile vault(Context context) {
        File dir = context.getNoBackupFilesDir();
        if (dir == null) throw new IllegalStateException("Credential directory unavailable");
        return new AtomicFile(new File(dir, FILE_NAME));
    }
    private static KeyStore androidKeys() throws Exception {
        KeyStore store = KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        return store;
    }
    private static SecretKey encryptionKey(boolean create) throws Exception {
        KeyStore store = androidKeys();
        if (store.containsAlias(ALIAS)) {
            Key k = store.getKey(ALIAS, null);
            if (!(k instanceof SecretKey) || !KeyProperties.KEY_ALGORITHM_AES.equals(k.getAlgorithm())) {
                throw new IllegalStateException("Credential key unavailable");
            }
            return (SecretKey) k;
        }
        if (!create) return null;
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build());
        return generator.generateKey();
    }
    private static byte[] aad(Context context) {
        // Bind schema and application; do not bind versionCode.
        return ("TextWorld|device-provider|schema:" + VERSION + "|application:"
                + context.getPackageName()).getBytes(StandardCharsets.UTF_8);
    }
    private static boolean valid(String key, String model) {
        if (key == null || model == null || key.length() < 1 || key.length() > MAX_KEY_BYTES
                || model.length() < 1 || model.length() > MAX_MODEL_BYTES) return false;
        // Header-safe printable ASCII, no whitespace or controls.
        for (int i = 0; i < key.length(); i++) {
            char c = key.charAt(i);
            if (c <= 0x20 || c >= 0x7f) return false;
        }
        return model.matches("[A-Za-z0-9._:-]{1,128}");
    }
    private static byte[] encode(String key, String model) {
        byte[] k = key.getBytes(StandardCharsets.UTF_8);
        byte[] m = model.getBytes(StandardCharsets.UTF_8);
        try {
            return ByteBuffer.allocate(8 + k.length + m.length)
                    .putInt(k.length).put(k).putInt(m.length).put(m).array();
        } finally {
            Arrays.fill(k, (byte) 0);
            Arrays.fill(m, (byte) 0);
        }
    }
    private static Bundle decode(byte[] bytes) {
        ByteBuffer b = ByteBuffer.wrap(bytes);
        if (b.remaining() < 8) return null;
        int kLen = b.getInt();
        if (kLen < 1 || kLen > MAX_KEY_BYTES || b.remaining() < kLen + 4) return null;
        byte[] k = new byte[kLen];
        byte[] m = null;
        try {
            b.get(k);
            int mLen = b.getInt();
            if (mLen < 1 || mLen > MAX_MODEL_BYTES || b.remaining() != mLen) return null;
            m = new byte[mLen];
            b.get(m);
            String key = new String(k, StandardCharsets.UTF_8);
            String model = new String(m, StandardCharsets.UTF_8);
            if (!valid(key, model)) return null;
            Bundle result = new Bundle();
            result.putString("key", key);
            result.putString("model", model);
            // Return ephemeral memory only; never use as saved-instance-state.
            return result;
        } finally {
            Arrays.fill(k, (byte) 0);
            if (m != null) Arrays.fill(m, (byte) 0);
        }
    }

    /** Call after provider validation. False means persistence is unconfirmed. */
    public static synchronized boolean save(Context context, String key, String model) {
        if (context == null || !valid(key, model)) return false;
        AtomicFile file = null;
        FileOutputStream out = null;
        byte[] cleartext = null;
        byte[] encrypted = null;
        try {
            file = vault(context);
            SecretKey secret = encryptionKey(true);
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            // AndroidKeyStore generates a fresh random IV; never provide one for encryption.
            cipher.init(Cipher.ENCRYPT_MODE, secret);
            byte[] iv = cipher.getIV();
            if (iv == null || iv.length != IV_BYTES) return false;
            cipher.updateAAD(aad(context));
            cleartext = encode(key, model);
            encrypted = cipher.doFinal(cleartext);
            if (encrypted.length < TAG_BITS / 8 || encrypted.length > MAX_CIPHER_BYTES) return false;

            out = file.startWrite();
            DataOutputStream data = new DataOutputStream(out);
            data.writeInt(MAGIC);
            data.writeInt(VERSION);
            data.writeInt(iv.length);
            data.writeInt(encrypted.length);
            data.write(iv);
            data.write(encrypted);
            data.flush();
            out.getFD().sync();
            file.finishWrite(out);
            out = null;
            // AtomicFile.finishWrite returns void; verify committed readability.
            Bundle reopened = load(context);
            return reopened != null && key.equals(reopened.getString("key"))
                    && model.equals(reopened.getString("model"));
        } catch (Exception ignored) {
            if (file != null && out != null) {
                try { file.failWrite(out); } catch (Exception ignoredAgain) {}
            }
            return false;
        } finally {
            if (cleartext != null) Arrays.fill(cleartext, (byte) 0);
            if (encrypted != null) Arrays.fill(encrypted, (byte) 0);
        }
    }

    /** No networking, no key creation, no plaintext fallback. */
    public static synchronized Bundle load(Context context) {
        if (context == null) return null;
        byte[] cleartext = null;
        byte[] encrypted = null;
        try {
            AtomicFile file = vault(context);
            SecretKey secret = encryptionKey(false);
            if (secret == null) return null;
            try (DataInputStream data = new DataInputStream(file.openRead())) {
                if (data.readInt() != MAGIC || data.readInt() != VERSION) return null;
                int ivLen = data.readInt();
                int encryptedLen = data.readInt();
                if (ivLen != IV_BYTES || encryptedLen < TAG_BITS / 8 || encryptedLen > MAX_CIPHER_BYTES)
                    return null;
                byte[] iv = new byte[IV_BYTES];
                encrypted = new byte[encryptedLen];
                data.readFully(iv);
                data.readFully(encrypted);
                if (data.read() != -1) return null;
                Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
                cipher.init(Cipher.DECRYPT_MODE, secret, new GCMParameterSpec(TAG_BITS, iv));
                cipher.updateAAD(aad(context));
                cleartext = cipher.doFinal(encrypted);
                return decode(cleartext);
            }
        } catch (Exception ignored) {
            // Missing/invalidated key, corrupt blob, wrong tag/schema: fail closed.
            // Never log credentials, token text or exceptions.
            return null;
        } finally {
            if (cleartext != null) Arrays.fill(cleartext, (byte) 0);
            if (encrypted != null) Arrays.fill(encrypted, (byte) 0);
        }
    }

    /** Crypto-erase alias and remove AtomicFile state; never create replacement. */
    public static synchronized boolean clear(Context context) {
        if (context == null) return false;
        boolean aliasCleared = false;
        boolean fileCleared = false;
        try {
            KeyStore store = androidKeys();
            if (store.containsAlias(ALIAS)) store.deleteEntry(ALIAS);
            aliasCleared = !store.containsAlias(ALIAS);
        } catch (Exception ignored) {}
        try {
            AtomicFile file = vault(context);
            file.delete();
            File base = file.getBaseFile();
            fileCleared = !base.exists()
                    && !new File(base.getPath() + ".new").exists()
                    && !new File(base.getPath() + ".bak").exists();
        } catch (Exception ignored) {}
        return aliasCleared && fileCleared;
    }
}

