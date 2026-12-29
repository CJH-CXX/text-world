"""Local, read-only checks for the Android update channel. Never opens a private key."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
from release_recovery import PACKAGE, STABLE_CODE, PRODUCTION_CERT, tool, check_signer
NS = '{http://schemas.android.com/apk/res/android}'


def identity():
    app = ElementTree.parse(ROOT / 'app/AndroidManifest.xml').getroot()
    version = int(app.get(NS + 'versionCode', '0'))
    name = app.get(NS + 'versionName', '')
    if app.get('package') != PACKAGE or not re.fullmatch(r'\d+\.\d+\.\d+-m9', name) or version <= STABLE_CODE:
        raise ValueError('Invalid Android update identity or version not above 0.3.4.')
    java = (ROOT / 'app/src/com/lumen/textworld/GithubUpdate.java').read_text('utf-8')
    current = re.search(r'\bCURRENT\s*=\s*(\d+)\s*;', java)
    if not current or int(current[1]) != version or f'PACKAGE="{PACKAGE}"' not in java:
        raise ValueError('Updater identity disagrees with AndroidManifest.')
    return version, name


VERSION, VERSION_NAME = identity()
BASE = 'TextWorld_M9_' + VERSION_NAME.removesuffix('-m9')


def verify(apk, *, qa=False, arm=True):
    kind = '_arm64' if arm else ''
    if apk.name != BASE + kind + '.apk':
        raise ValueError('Unexpected Android APK filename.')
    digest = sha256(apk.read_bytes()).hexdigest()
    badging = subprocess.run([tool('aapt2'), 'dump', 'badging', str(apk)],
                             check=True, text=True, capture_output=True).stdout
    actual = re.search(r"^package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'", badging, re.M)
    if not actual or (actual[1], int(actual[2]), actual[3]) != (PACKAGE, VERSION, VERSION_NAME):
        raise ValueError('Actual APK package/version mismatches AndroidManifest.')
    abis = re.search(r'^native-code: (.+)$', badging, re.M)
    if not abis or set(re.findall(r"'([^']+)'", abis[1])) != ({'arm64-v8a'} if arm else {'arm64-v8a', 'x86_64'}):
        raise ValueError('Unexpected ABI set.')
    cert = check_signer(apk)
    if qa and cert == PRODUCTION_CERT:
        raise ValueError('Refuse production signer in QA.')
    if not qa and cert != PRODUCTION_CERT:
        raise ValueError('Signer cannot update the production 0.3.4 installation. No public manifest allowed.')
    if digest != sha256(apk.read_bytes()).hexdigest():
        raise ValueError('APK changed during verification.')
    return digest, cert


if __name__ == '__main__':
    print(BASE)
