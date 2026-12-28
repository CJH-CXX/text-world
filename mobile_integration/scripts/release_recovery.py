"""TextWorld release recovery: public APK verification and owner-local key-copy proof.
No network, no credential upload, no signing, no automatic publication.
"""
import argparse
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import warnings
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'com.lumen.textworld.next'
STABLE_CODE = 17
PRODUCTION_CERT = '98cad21e14a6a56027fed9f2cc9456b24edceac7b0445e243c7159ad14bfced4'
MAX_APK = 100 * 1024 * 1024
MAX_KEYSTORE = 32 * 1024 * 1024
DIGEST = re.compile(r'[0-9a-f]{64}')
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+-m9')
PRIVATE_PEM = re.compile(rb'-----BEGIN (?:RSA |EC |DSA |ENCRYPTED |OPENSSH )?PRIVATE KEY-----')


class RecoveryError(ValueError):
    """Only safe, fixed diagnostic strings are exposed."""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def reject(condition, message):
    if condition:
        raise RecoveryError(message)


def tool(name):
    location = Path(os.environ.get('BUILD_TOOLS', ROOT.parent / 'toolchain/sdk/android-15')) / name
    for candidate in (location, location.with_suffix('.exe'), location.with_suffix('.bat')):
        if candidate.is_file():
            return str(candidate)
    available = shutil.which(name)
    if not available:
        raise RecoveryError(f'Please set BUILD_TOOLS to the Android directory containing {name}.')
    return available


def checked_run(args, *, env=None, message='Tool verification failed.', timeout=35):
    try:
        return subprocess.run(args, env=env, timeout=timeout, check=True, capture_output=True).stdout
    except (OSError, subprocess.SubprocessError, ValueError):
        # No command arguments, stdout/stderr, secrets, or sensitive paths.
        raise RecoveryError(message) from None


def check_signer(apk):
    output = checked_run([tool('apksigner'), 'verify', '--print-certs', str(apk)],
                         message='APK signature verification failed.').decode('utf-8', 'replace')
    certs = re.findall(r'^Signer #\d+ certificate SHA-256 digest:\s*([0-9a-fA-F]{64})\s*$', output, re.M)
    reject(len(certs) != 1, 'Expected exactly one verified APK signer.')
    return certs[0].lower()


def _no_duplicate_fields(pairs):
    result = {}
    for key, value in pairs:
        reject(key in result, 'Duplicate manifest field.')
        result[key] = value
    return result


def _read_json(path):
    try:
        reject(path.stat().st_size > 128 * 1024, 'Manifest too large.')
        result = json.loads(path.read_text('utf8'), object_pairs_hook=_no_duplicate_fields)
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise RecoveryError('Manifest cannot be read.') from None
    reject(not isinstance(result, dict), 'Manifest must be a JSON object.')
    return result


def _verified_file(root, item, path, maximum):
    reject(not isinstance(item, dict) or type(item.get('size')) is not int
           or not 0 < item['size'] <= maximum
           or not isinstance(item.get('sha256'), str) or not DIGEST.fullmatch(item['sha256']),
           'Invalid manifest size or hash.')
    target = root / path
    # Reject symlinked path components, not just traversal in the manifest.
    reject(any(p.is_symlink() for p in (target, *target.parents) if p != root and root in p.parents),
           'Symlink distribution path refused.')
    try:
        reject(not target.is_file() or target.stat().st_size != item['size'], 'APK or chunk size mismatch.')
        with target.open('rb') as handle:
            data = handle.read(item['size'] + 1)
    except OSError:
        raise RecoveryError('APK or chunk is missing or unreadable.') from None
    reject(len(data) != item['size'] or sha(data) != item['sha256'], 'APK or chunk integrity mismatch.')
    return data


def read_distribution(manifest):
    manifest = Path(manifest)
    reject(manifest.name != 'latest.json' or manifest.parent.name != 'releases-next'
           or manifest.is_symlink() or manifest.parent.is_symlink(), 'Expected releases-next/latest.json.')
    root = manifest.parent.parent.resolve()
    m = _read_json(manifest)
    reject(m.get('schema') != 'TW-release-1' or m.get('package') != PACKAGE or m.get('abi') != 'arm64-v8a',
           'Unexpected public release schema, package or ABI.')
    vn = m.get('versionName')
    reject(not isinstance(vn, str) or not VERSION.fullmatch(vn), 'Invalid version name.')
    reject(type(m.get('versionCode')) is not int or m['versionCode'] < STABLE_CODE, 'Stale or invalid public release version.')
    basename = 'TextWorld_M9_' + vn.removesuffix('-m9') + '_arm64.apk'
    reject(m.get('apk') != 'releases-next/' + basename, 'Invalid release APK path.')
    reject(type(m.get('size')) is not int or not 0 < m['size'] <= MAX_APK
           or not isinstance(m.get('sha256'), str) or not DIGEST.fullmatch(m['sha256']),
           'Invalid complete APK size or hash.')
    if 'chunks' not in m:
        data = _verified_file(root, m, m['apk'], MAX_APK)
    else:
        chunks = m['chunks']
        reject(not isinstance(chunks, list) or not 0 < len(chunks) <= 128, 'Invalid chunk count.')
        data = bytearray()
        for i, item in enumerate(chunks, 1):
            path = m['apk'] + f'.part{i:03d}'
            reject(not isinstance(item, dict) or item.get('path') != path, 'Chunk path/order mismatch.')
            fragment = _verified_file(root, item, path, MAX_APK - len(data))
            data.extend(fragment)
            reject(len(data) > m['size'], 'Chunk total exceeds expected APK size.')
        data = bytes(data)
        reject(len(data) != m['size'] or sha(data) != m['sha256'], 'Complete APK integrity mismatch.')
    return m, basename, data


def _archive_scan(data, *, depth=0, budget=None):
    """Targeted leak guard for recognizable credential files/private PEM; not a secret scanner."""
    reject(depth > 3, 'Nested archive depth exceeds audit limit.')
    if budget is None:
        budget = [256 * 1024 * 1024, 50_000]
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            seen = set()
            for entry in archive.infolist():
                name = entry.filename
                reject(name in seen or name.startswith(('/', '\\')) or '\\' in name
                       or '..' in name.split('/'), 'Unsafe or duplicate archive entry.')
                seen.add(name)
                reject((entry.external_attr >> 16) & 0o170000 == 0o120000, 'Symlink archive entry refused.')
                lower = name.lower().rstrip('/')
                leaf = lower.rsplit('/', 1)[-1]
                reject(leaf.endswith(('.p12', '.pfx', '.jks', '.keystore', '.pkcs12'))
                       or leaf.startswith('.env') or leaf.startswith('tw_provider_v1.enc')
                       or leaf in ('key.properties', 'keystore.properties', 'secrets.json'),
                       'Credential-like file refused in release artifact.')
                if entry.is_dir():
                    continue
                budget[0] -= entry.file_size
                budget[1] -= 1
                reject(budget[0] < 0 or budget[1] < 0, 'Archive audit size budget exceeded.')
                # PEM/key/text are scanned, as are nested ZIPs such as actual game.zip.
                if lower.endswith(('.zip', '.apk', '.pem', '.key', '.crt', '.txt', '.json',
                                   '.xml', '.properties', '.ini', '.toml', '.yaml', '.yml', '.md', '.py')):
                    raw = archive.read(entry)
                    reject(PRIVATE_PEM.search(raw) is not None, 'Private PEM material refused in release artifact.')
                    if lower.endswith(('.zip', '.apk')):
                        _archive_scan(raw, depth=depth + 1, budget=budget)
    except (OSError, RuntimeError, zipfile.BadZipFile, NotImplementedError):
        raise RecoveryError('Release archive unreadable.') from None


def verify_apk(apk, m, expected=PRODUCTION_CERT, *, arm=True):
    reject(check_signer(apk) != expected, 'Signer cannot update the production installation.')
    output = checked_run([tool('aapt2'), 'dump', 'badging', str(apk)],
                         message='APK identity verification failed.').decode('utf-8', 'replace')
    actual = re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", output, re.M)
    reject(not actual or (actual[1], int(actual[2]), actual[3]) != (PACKAGE, m['versionCode'], m['versionName']),
           'Actual APK identity disagrees with manifest.')
    abis = re.search(r'^native-code: (.+)$', output, re.M)
    expected_abis = {'arm64-v8a'} if arm else {'arm64-v8a', 'x86_64'}
    reject(not abis or set(re.findall(r"'([^']+)'", abis[1])) != expected_abis, 'Actual APK ABI mismatch.')
    return expected


def verify_channel(manifest, output=None):
    m, name, data = read_distribution(manifest)
    _archive_scan(data)
    with tempfile.TemporaryDirectory(prefix='tw-public-only-') as temporary:
        apk = Path(temporary) / name
        apk.write_bytes(data)
        verify_apk(apk, m)
        reject(sha(apk.read_bytes()) != m['sha256'], 'APK changed during signature verification.')
    if output is not None:
        destination = Path(output)
        reject(destination.exists() or destination.is_symlink(), 'Verified output must be a fresh directory.')
        # All checks pass before populating output; stage atomically.
        with tempfile.TemporaryDirectory(prefix='.tw-verify-', dir=destination.parent) as stage:
            staged = Path(stage) / 'verified'
            staged.mkdir()
            (staged / name).write_bytes(data)
            (staged / 'tag.txt').write_text('v' + m['versionName'], 'utf8')
            os.rename(staged, destination)
    return {'schema': 'TW-public-release-proof/1', 'package': PACKAGE,
            'versionCode': m['versionCode'], 'versionName': m['versionName'],
            'size': m['size'], 'sha256': m['sha256'], 'certificate_sha256': PRODUCTION_CERT}


def _local_copy(path, repository):
    path = Path(path)
    reject(path.is_symlink() or not path.is_file(), 'Key copy missing, unreadable or symlinked.')
    resolved = path.resolve()
    reject(resolved == repository or repository in resolved.parents, 'Private key copies must be outside the source repository.')
    reject(any(parent.is_symlink() for parent in path.absolute().parents), 'Symlinked private key directory refused.')
    try:
        size = resolved.stat().st_size
        reject(not 0 < size <= MAX_KEYSTORE, 'Unexpected key copy size.')
        with resolved.open('rb') as handle:
            data = handle.read(MAX_KEYSTORE + 1)
        reject(len(data) != size, 'Key copy changed during read.')
        return resolved, size, sha(data)
    except OSError:
        raise RecoveryError('Key copy cannot be read.') from None


def _restore_probe(path, alias, store_password, key_password, expected):
    # Only explicit owner-supplied files; no filesystem search, no key extraction.
    # Export just PUBLIC DER cert, then perform a CSR proof that private entry is usable.
    reject(not isinstance(alias, str) or not alias or len(alias) > 256 or alias.startswith('-'),
           'A valid key alias is required.')
    keytool = shutil.which('keytool')
    reject(keytool is None, 'Java keytool is required.')
    env = dict(os.environ)
    env.update(TW_RECOVERY_STOREPASS=store_password, TW_RECOVERY_KEYPASS=key_password or store_password)
    base = [keytool, '-J-Duser.language=en', '-J-Duser.country=US']
    cert = checked_run(base + ['-exportcert', '-alias', alias, '-keystore', str(path),
                               '-storepass:env', 'TW_RECOVERY_STOREPASS'], env=env,
                       message='Key copy cannot open or alias is unavailable.')
    reject(sha(cert) != expected, 'Restored certificate differs from original production certificate.')
    csr = checked_run(base + ['-certreq', '-alias', alias, '-keystore', str(path),
                              '-storepass:env', 'TW_RECOVERY_STOREPASS', '-keypass:env', 'TW_RECOVERY_KEYPASS'],
                      env=env, message='Private signing entry cannot be recovered.')
    reject(b'BEGIN NEW CERTIFICATE REQUEST' not in csr and b'BEGIN CERTIFICATE REQUEST' not in csr,
           'Private entry did not produce a certificate request.')
    # Certreq does not alter keystore. CSR never leaves memory or gets printed.


def prove_copies(first, second, alias, store_password, key_password=None, *,
                 expected=PRODUCTION_CERT, repository=ROOT.parent):
    repository = Path(repository).resolve()
    a, size_a, hash_a = _local_copy(first, repository)
    b, size_b, hash_b = _local_copy(second, repository)
    reject(a == b or os.path.samefile(a, b), 'Two independent copies are required; same file refused.')
    reject((size_a, hash_a) != (size_b, hash_b), 'Encrypted key copies differ; no verified backup.')
    _restore_probe(a, alias, store_password, key_password, expected)
    _restore_probe(b, alias, store_password, key_password, expected)
    reject(_local_copy(a, repository)[1:] != (size_a, hash_a)
           or _local_copy(b, repository)[1:] != (size_b, hash_b), 'Key copy changed during restoration proof.')
    return {'schema': 'TW-key-copy-proof/1', 'certificate_sha256': expected,
            'copy_count': 2, 'size': size_a, 'encrypted_copy_sha256': hash_a,
            'private_entry_probed': True,
            'physical_storage_separation_verified': False}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='operation', required=True)
    channel = sub.add_parser('verify-channel', help='Verify actual public package, chunks, certificate and ABI.')
    channel.add_argument('manifest', type=Path)
    channel.add_argument('--output', type=Path, help='New directory for verified APK (public only).')
    copies = sub.add_parser('prove-key-copies', help='Verify two explicit owner-managed encrypted key copies.')
    copies.add_argument('first', type=Path)
    copies.add_argument('second', type=Path)
    copies.add_argument('--alias', required=True)
    copies.add_argument('--separate-key-password', action='store_true')
    args = cli.parse_args(argv)
    try:
        if args.operation == 'verify-channel':
            proof = verify_channel(args.manifest, args.output)
        else:
            # Refuse redirected/noninteractive password entry; never accept password on command line.
            reject(not sys.stdin.isatty(), 'Run locally in an interactive terminal for hidden password input.')
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                store_password = getpass.getpass('Keystore password (hidden): ')
                key_password = getpass.getpass('Private entry password (hidden): ') if args.separate_key_password else None
            proof = prove_copies(args.first, args.second, args.alias, store_password, key_password)
        print(json.dumps(proof, sort_keys=True))
        return 0
    except (RecoveryError, EOFError, KeyboardInterrupt, OSError, getpass.GetPassWarning) as error:
        print('Recovery gate refused: ' + (str(error) if isinstance(error, RecoveryError) else 'Cancelled or local verification unavailable.'), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
