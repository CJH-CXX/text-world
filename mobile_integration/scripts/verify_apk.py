from pathlib import Path
from zipfile import ZipFile
import io,tempfile,re,hashlib,json,subprocess,sys,os
p=Path(__file__).resolve().parents[1]
from release_identity import BASE,verify
qa=os.environ.get('TW_QA_ONLY')=='1'
universal=p/'dist'/(BASE+'.apk')
arm=p/'dist'/(BASE+'_arm64.apk')
digest,cert=verify(universal,qa=qa,arm=False)
other,arm_cert=verify(arm,qa=qa)
if arm_cert!=cert: raise SystemExit('Different signers in one Android build.')
with ZipFile(universal) as apk,ZipFile(arm) as arm_apk:
 if arm_apk.testzip() is not None: raise SystemExit('Corrupt arm64 APK.')
 def payload(z):
  return {n:hashlib.sha256(z.read(n)).digest() for n in z.namelist() if not n.endswith('/') and not n.startswith(('lib/x86_64/','META-INF/')) and n!='assets/x86_64.zip'}
 if payload(arm_apk)!=payload(apk) or 'assets/x86_64.zip' in arm_apk.namelist():
  raise SystemExit('Arm64 payload differs from tested universal APK.')
 proof='\n'.join(('QA ONLY' if qa else 'PRODUCTION SIGNATURE',f'signer sha256 {cert}',f'{digest}  {universal.name}',f'{other}  {arm.name}'))
 print(proof,flush=True)
 (p/'evidence').mkdir(exist_ok=True)
 (p/'evidence/runtime-upgrade-apk.txt').write_text(proof+'\n')
 assert apk.testzip() is None
 dex=apk.read('classes.dex')
 for k in ('NativeIntentProtocol','ArchiveSections','AuthorDesk','SectionTabs','SceneMenu','ReaderLine','OrganizationMigrationProtocol','OrganizationMigrationFlow','DiscipleProtocol','DiscipleFlow','AdvisorRuleProtocol','AdvisorRuleFlow','PracticeGoalFlow','PracticeGoalProtocol','GiftFlow','GiftProtocol','RuntimeBundle','SharedDocumentActivity','RuleConfigProtocol','RuleConfigSheet','SummonRuleProtocol','SummonRuleUi','ReaderSheet','RewriteSheet','RewriteTarget','WritingProfile','WritingStyleSheet','RewriteReceipt','ImportFlow','ArchiveReader','ImportedSceneUi','ReadingPolicy','ReadingActionSheet','UpdateDownloadService','GameBackup','StoryFlow','WorldPanels','DeviceKeyStore','SettingsFlow','Landscape','ThemePalette','ThemeFlow','ChoiceSheet','PythonBridge','ShelfFlow','WorldDetailCard','CardRenderer','CardHistory','CardGallery'): assert ('Lcom/lumen/textworld/'+k+';').encode() in dex,k
 assert not [k for k in apk.namelist() if re.search(r'\.(db|sqlite|p12|jks|pem|keystore)$',k,re.I)]
 with ZipFile(io.BytesIO(apk.read('assets/game.zip'))) as game:
  for required in ('ane_engine/native_continuity.py','ane_engine/native_writer.py','ane_engine/native_memory.py','ane_engine/native_scene.py','organization_migration.py','ane_engine/archive_org.py','ane_engine/archive_org_guard.py','domain_disciples.py','rule_config/discipleship.py','advisor_rule.py','ane_engine/disciple_facts.py','ane_engine/disciple_guard.py','ane_engine/scene_material.py','ane_engine/organization_facts.py','save_publish.py','portable_runtime_replay.py','domain_gifts.py','rule_config/commit.py','ane_engine/settlement_facts.py','actor_projection.py','domain_spawn.py','rule_config/preview.py','ane_engine/actor_views.py','portable_runtime.py','portable_projection.py','portable_engine/portable.py','portable_engine/archive.py','portable_engine/natural_import.py','domain_ledger.py','domain_rules_v2.py','engine/practice.py','ane_engine/portable_history.py','ane_engine/skills/v4/release.json','genesis_system/shop_catalog.py','presentation_units.py','ane_engine/skills/v3/release.json','auto_advance.py','ane_engine/style_presets.py','ane_engine/style_quality.py','ane_engine/episode_span.py','ane_engine/chapter_cards.py','mobile_episode.py','ane_engine/longform.py','ane_engine/streaming.py','genesis_system/genre_templates.py','world_delete.py','world_backup.py','performance.py','world_advisor.py','billing.py','engine/acwk.py','engine/narrative.py','lite.py','mobile.py','genesis_system/catalog.json','ane_engine/schema.sql','ane_engine/skills/perspective_control.md','notices/CPython-LICENSE.txt'):assert required in game.namelist(),required
  for abi in ('arm64-v8a','x86_64'):
   assert apk.read('lib/'+abi+'/libtwbridge.so')[:4]==b'\x7fELF'
   assert apk.read('lib/'+abi+'/libpython3.14.so')[:4]==b'\x7fELF'
   with ZipFile(io.BytesIO(apk.read('assets/'+abi+'.zip'))) as d:assert any(x.startswith('_sqlite3.') for x in d.namelist()) and any(x.startswith('_ssl.') for x in d.namelist())
  with tempfile.TemporaryDirectory() as t:
   t=Path(t);game.extractall(t)
   tests=(p/'tests/test_mobile.py').read_text().replace("sys.path[:0]=[str(base/'assets'),str(base.parent),str(base.parent/'lite_engine')]","sys.path.insert(0,"+repr(str(t))+")")
   (t/'test_packaged.py').write_text(tests,encoding='utf8')
   subprocess.run([sys.executable,'-B',str(t/'test_packaged.py')],check=True)
   for case in ('test_native_writer','test_native_evolution','test_v2_native_freeform','test_native_mode_bridge','test_v2_native_comparison','test_v2_narrative_e2e','test_v2_reader_language','test_v033_advisor_rule','test_save_publish','test_publication_bridge','test_v031_mobile_config_gifts','test_v030_mobile_spawn','test_v029_mobile_portable','test_portable_runtime','test_v028_bridge','test_v028_multiverse','test_v028_rich_chapters','test_card_bridge','test_stream_recovery','test_stream_bridge','test_advisor_stream','test_world_delete','test_world_shelf','test_world_editor','test_world_backup_compat','test_v025_end_to_end','test_v025_editor_e2e','test_episode_bridge','test_new_paths','test_budget_bridge','test_billing','test_world_advisor','test_save_bridge','test_world_backup'):
    subprocess.run([sys.executable,'-B',str(p/'tests'/(case+'.py'))],env=dict(os.environ,TW_TEST_PACKAGE_ROOT=str(t)),check=True)
   # V032 requires its actual stage kernel and prose guard to be evaluated
   # from game.zip rather than testing accidentally against the source tree.
   embedded_env=dict(os.environ,TW_TEST_PACKAGE_ROOT=str(t),PYTHONPATH=str(t))
   for case in ('ane_engine/tests/test_focused_dialogue.py','lite_engine/tests/test_practice_teaching_continuation.py','ane_engine/tests/test_native_memory.py','ane_engine/tests/test_native_scene.py','lite_engine/tests/test_v2_npc_response.py','lite_engine/tests/test_v2_native_transaction.py','ane_engine/tests/test_v034_portable_pending_confirmation.py','lite_engine/tests/test_org_migration_v034.py','lite_engine/tests/test_org_predecessor_v034.py','ane_engine/tests/test_v034_archive_organization_narrative.py','lite_engine/tests/test_domain_disciples.py','rule_config/tests/test_v033_discipleship_upgrade.py','ane_engine/tests/test_v033_disciple_configuration_narrative.py','ane_engine/tests/test_v033_disciple_narrative.py','lite_engine/tests/test_goal_advance_v032.py','ane_engine/tests/test_v032_goal_narration.py','ane_engine/tests/test_v032_scene_material.py'):
    subprocess.run([sys.executable,'-B',str(p.parent/case)],env=embedded_env,check=True)

print("Verified the actual APK's assets, ABI libraries, independent archived M9/WGS/ANE game data on host Python. Does not replace device install/launch.")
