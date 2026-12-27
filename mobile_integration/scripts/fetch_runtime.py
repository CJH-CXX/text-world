"""Fetch fixed PSF Android builds and Android NDK r28c, verify SHA-256, then extract under cache/.
No credentials or APIs are used by this setup step. Python 3.12+ is required for tar safe extraction.
"""
from pathlib import Path
import hashlib,urllib.request,tarfile,zipfile,os,shutil
root=Path(__file__).resolve().parents[1]; cache=root/'cache';cache.mkdir(exist_ok=True)
digests={}
for line in (root/'evidence'/'runtime-sha256.txt').read_text().splitlines():
 h,p=line.split();digests[Path(p).name]=h
uris={**{abi+'.tgz':'https://www.python.org/ftp/python/3.14.11/python-3.14.11-'+t+'-linux-android.tar.gz' for abi,t in [('arm','aarch64'),('x86','x86_64')]},'ndk.zip':'https://dl.google.com/android/repository/android-ndk-r28c-linux.zip'}
for fn,url in uris.items():
 dest=cache/fn
 if not dest.is_file():
  stage=dest.with_suffix('.download')
  with urllib.request.urlopen(url,timeout=90) as r,stage.open('wb') as w:shutil.copyfileobj(r,w)
  os.replace(stage,dest)
 with dest.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
 if actual!=digests[fn]:raise SystemExit('Wrong checksum: '+fn)
 if fn.endswith('.tgz'):
  d=cache/fn[:-4];d.mkdir(exist_ok=True)
  with tarfile.open(dest) as t:t.extractall(d,filter='data')
 else:
  # Use unzip to retain UNIX executable permission bits and compiler symlinks.
  import subprocess
  subprocess.run(['unzip','-qo',str(dest),'android-ndk-r28c/toolchains/llvm/prebuilt/linux-x86_64/*','android-ndk-r28c/source.properties','-d',str(cache)],check=True)
