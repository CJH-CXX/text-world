"""Deliberately closed public release manifest; refuse silent expansion."""
SKILLS=('anti_mechanical','character_behavior','emotion_evolution','narrative_style','natural_dialogue','perspective_control','world_causality')
ENGINE=('__init__','acwk','civilization','cognition','genesis','memory','narrative','runtime','social','world')
NOTICE=('CPython-LICENSE.txt','OpenSSL-LICENSE.txt','THIRD-PARTY.txt','M9-ATTRIBUTION.txt')
GAME=('mobile.py','lite.py',*('engine/'+n+'.py' for n in ENGINE),'genesis_system/__init__.py','genesis_system/adapter.py','genesis_system/catalog.json','ane_engine/__init__.py','ane_engine/studio.py','ane_engine/repository.py','ane_engine/schema.sql','ane_engine/seeds.json',*('ane_engine/skills/'+s+'.md' for s in SKILLS),*('notices/'+v for v in NOTICE))
JAVA=('Contracts','GithubUpdate','MainActivity','PythonBridge','UpdateProvider','WorldDb')
SOURCE=('README.md','build.sh','app/AndroidManifest.xml','app/res/drawable/ic_textworld.xml','app/res/values/styles.xml',*('app/src/com/lumen/textworld/'+v+'.java' for v in JAVA),'native/bridge.c','scripts/public_files.py','scripts/package_runtime.py','scripts/public_manifest.py','scripts/source_bundle.py','scripts/fetch_runtime.py','scripts/verify_apk.py','tests/test_mobile.py','tests/UpdateChannelTest.java','evidence/runtime-sha256.txt',*('notices/'+v for v in NOTICE))

EXTRA=('lite_engine/__main__.py','lite_engine/tests/test_lite.py','lite_engine/README.md','lite_engine/THIRD_PARTY_NOTICES.md','genesis_system/tests/test_genesis_system.py','genesis_system/README.md','ane_engine/tests/test_ane.py','ane_engine/README.md','ane_engine/__main__.py','ane_engine/benchmark.py','ane_engine/run_replay.py')
