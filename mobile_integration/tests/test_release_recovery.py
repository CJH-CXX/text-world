"""Offline release recovery checks. Real synthetic private-entry proof; no production credentials."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import release_recovery as r


def archive(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as out:
        for name, payload in entries.items():
            out.writestr(name, payload)
    return buffer.getvalue()


class Distribution(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.dist = self.root / 'releases-next'
        self.dist.mkdir()
        self.name = 'TextWorld_M9_0.3.4_arm64.apk'
        self.path = self.dist / self.name
        self.manifest = self.dist / 'latest.json'
        self.data = archive({'AndroidManifest.xml': b'synthetic', 'assets/game.zip': archive({'hello.py': b'# harmless'})})

    def write(self, *, chunks=False, data=None, **extra):
        data = self.data if data is None else data
        m = {'schema': 'TW-release-1', 'package': r.PACKAGE, 'versionName': '0.3.4-m9',
             'versionCode': 17, 'abi': 'arm64-v8a', 'apk': 'releases-next/' + self.name,
             'size': len(data), 'sha256': r.sha(data)}
        if chunks:
            m['chunks'] = []
            for i, part in enumerate((data[:len(data)//2], data[len(data)//2:]), 1):
                name = self.name + f'.part{i:03d}'
                (self.dist / name).write_bytes(part)
                m['chunks'].append({'path': 'releases-next/' + name, 'size': len(part), 'sha256': r.sha(part)})
        else:
            self.path.write_bytes(data)
        m.update(extra)
        self.manifest.write_text(json.dumps(m), 'utf8')
        return m

    def test_full_and_chunked_restore(self):
        for chunked in (False, True):
            with self.subTest(chunked=chunked):
                self.write(chunks=chunked)
                output = self.root / ('verified-' + str(chunked))
                # No SDK available on pure Python host; this mocks only signed APK
                # metadata. Actual QA APK rejection is separately checked in Android CI.
                with patch.object(r, 'check_signer', return_value=r.PRODUCTION_CERT), \
                     patch.object(r, 'tool', return_value='aapt2'), \
                     patch.object(r, 'checked_run', return_value=(
                        b"package: name='com.lumen.textworld.next' versionCode='17' versionName='0.3.4-m9'\nnative-code: 'arm64-v8a'\n")):
                    proof = r.verify_channel(self.manifest, output)
                self.assertEqual(proof['certificate_sha256'], r.PRODUCTION_CERT)
                self.assertEqual((output / self.name).read_bytes(), self.data)
                self.assertEqual((output / 'tag.txt').read_text(), 'v0.3.4-m9')

    def test_missing_corrupt_wrong_order_and_symlink_chunks(self):
        m = self.write(chunks=True)
        part = self.dist / (self.name + '.part001')
        original = part.read_bytes()
        part.unlink()
        with self.assertRaises(r.RecoveryError):
            r.read_distribution(self.manifest)
        part.write_bytes(b'x' * len(original))
        with self.assertRaises(r.RecoveryError):
            r.read_distribution(self.manifest)
        part.write_bytes(original)
        self.manifest.write_text(json.dumps(dict(m, chunks=list(reversed(m['chunks'])))))
        with self.assertRaises(r.RecoveryError):
            r.read_distribution(self.manifest)
        self.manifest.write_text(json.dumps(m))
        part.unlink()
        (self.root / 'unrelated').write_bytes(original)
        try:
            part.symlink_to(self.root / 'unrelated')
        except (NotImplementedError, PermissionError, OSError):
            return
        with self.assertRaises(r.RecoveryError):
            r.read_distribution(self.manifest)

    def test_stale_traversal_duplicate_manifest_and_missing(self):
        for extra in ({'versionCode': 10}, {'versionCode': True}, {'apk': '../bad.apk'},
                      {'size': True}, {'abi': 'x86_64'}, {'package': 'wrong'}):
            with self.subTest(extra=extra):
                self.write(**extra)
                with self.assertRaises(r.RecoveryError):
                    r.read_distribution(self.manifest)
        self.write()
        original = self.manifest.read_text()
        self.manifest.write_text(original[:-1] + ', "schema":"TW-release-1"}')
        with self.assertRaises(r.RecoveryError):
            r.read_distribution(self.manifest)
        self.manifest.unlink()
        with self.assertRaises(r.RecoveryError):
            r.read_distribution(self.manifest)

    def test_wrong_signer_identity_and_abi_refuse_no_output(self):
        self.write()
        output = self.root / 'verified'
        with patch.object(r, 'check_signer', return_value='0' * 64):
            with self.assertRaisesRegex(r.RecoveryError, 'Signer cannot update'):
                r.verify_channel(self.manifest, output)
        self.assertFalse(output.exists())
        for metadata in (b"package: name='wrong' versionCode='17' versionName='0.3.4-m9'\nnative-code: 'arm64-v8a'",
                         b"package: name='com.lumen.textworld.next' versionCode='18' versionName='0.3.4-m9'\nnative-code: 'arm64-v8a'",
                         b"package: name='com.lumen.textworld.next' versionCode='17' versionName='0.3.4-m9'\nnative-code: 'x86_64'"):
            with patch.object(r, 'check_signer', return_value=r.PRODUCTION_CERT), patch.object(r,'tool', return_value='aapt2'), patch.object(r, 'checked_run', return_value=metadata):
                with self.assertRaises(r.RecoveryError):
                    r.verify_channel(self.manifest, output)
            self.assertFalse(output.exists())

    def test_secret_like_file_and_private_pem_rejected(self):
        # The string is deliberately synthetic, not a generated or real private key.
        marker = b'-----BEGIN PRIVATE KEY-----\nTEST-NOT-A-REAL-KEY'
        for data in (archive({'assets/sealed.p12':b'test'}), archive({'assets/.env':b'TEST'}),
                     archive({'assets/tw_provider_v1.enc':b'test'}),
                     archive({'assets/game.zip':archive({'nested/key.txt': marker})})):
            self.write(data=data)
            with patch.object(r, 'check_signer') as signer:
                with self.assertRaisesRegex(r.RecoveryError, 'Credential-like file|Private PEM material'):
                    r.verify_channel(self.manifest, self.root/'verified')
                signer.assert_not_called()
        r._archive_scan(archive({'public-certificate.pem': b'-----BEGIN CERTIFICATE-----\nPUBLIC-TEST'}))


@unittest.skipUnless(shutil.which('keytool'), 'Java keytool required for actual synthetic restore proof')
class KeyCopyRestoration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / 'source'
        self.repo.mkdir()
        self.first = self.base / 'synthetic-first.p12'
        self.second = self.base / 'synthetic-second.p12'
        self.password = 'offline-synthetic-test-only'
        self.alias = 'synthetic-ci'
        self.env = dict(os.environ, TW_SYNTHETIC_PASSWORD=self.password)
        self.keytool('-genkeypair', '-alias', self.alias, '-keystore', str(self.first),
                     '-storetype', 'PKCS12', '-keyalg', 'RSA', '-keysize', '2048',
                     '-validity', '2', '-dname', 'CN=TextWorld Synthetic Recovery QA',
                     '-storepass:env', 'TW_SYNTHETIC_PASSWORD', '-keypass:env', 'TW_SYNTHETIC_PASSWORD')
        self.certificate = self.keytool('-exportcert', '-alias', self.alias, '-keystore', str(self.first),
                                       '-storepass:env', 'TW_SYNTHETIC_PASSWORD')
        self.expected = r.sha(self.certificate)
        shutil.copyfile(self.first, self.second)

    def keytool(self, *args):
        return subprocess.run(['keytool', *args], check=True, env=self.env,
                              capture_output=True, timeout=35).stdout

    def proof(self, **kwargs):
        return r.prove_copies(self.first, self.second, self.alias, self.password,
                              expected=self.expected, repository=self.repo, **kwargs)

    def test_actual_restore_proof_preserves_files_and_hides_password(self):
        before = self.first.read_bytes()
        proof = self.proof()
        self.assertTrue(proof['private_entry_probed'])
        self.assertEqual(proof['copy_count'], 2)
        self.assertFalse(proof['physical_storage_separation_verified'])
        self.assertEqual(proof['encrypted_copy_sha256'], r.sha(before))
        self.assertEqual(self.first.read_bytes(), before)
        self.assertEqual(self.second.read_bytes(), before)
        self.assertNotIn(self.password, json.dumps(proof))

    def test_wrong_password_and_wrong_production_fingerprint_rejected(self):
        for password, fingerprint in (('incorrect-only-synthetic', self.expected), (self.password, r.PRODUCTION_CERT)):
            with self.assertRaises(r.RecoveryError) as error:
                r.prove_copies(self.first, self.second, self.alias, password, expected=fingerprint, repository=self.repo)
            self.assertNotIn(password, str(error.exception))

    def test_absent_corrupted_samefile_and_inside_repo_refused(self):
        self.second.unlink()
        with self.assertRaises(r.RecoveryError):
            self.proof()
        self.second.write_bytes(b'bad')
        with self.assertRaises(r.RecoveryError):
            self.proof()
        self.second.unlink()
        os.link(self.first, self.second)
        with self.assertRaisesRegex(r.RecoveryError, 'same file'):
            self.proof()
        self.second.unlink()
        inside = self.repo / 'copied.p12'
        shutil.copyfile(self.first, inside)
        with self.assertRaisesRegex(r.RecoveryError, 'outside the source'):
            r.prove_copies(self.first, inside, self.alias, self.password, expected=self.expected, repository=self.repo)

    def test_public_certificate_without_private_entry_cannot_restore(self):
        cert_file = self.base / 'public.der'
        cert_file.write_bytes(self.certificate)
        self.first.unlink()
        self.second.unlink()
        self.keytool('-importcert', '-noprompt', '-alias', self.alias, '-keystore', str(self.first),
                     '-file', str(cert_file), '-storetype', 'PKCS12',
                     '-storepass:env', 'TW_SYNTHETIC_PASSWORD')
        shutil.copyfile(self.first, self.second)
        with self.assertRaisesRegex(r.RecoveryError, 'Private signing entry cannot be recovered'):
            self.proof()


if __name__ == '__main__':
    unittest.main(verbosity=2)
