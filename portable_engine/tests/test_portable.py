"""Portable import's public fixtures are purely synthetic; no actual user file."""
import copy,hashlib,json,sys,tempfile,unittest,uuid
from pathlib import Path
from contextlib import closing
R=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(R),str(R/"lite_engine")]
from portable_engine import (SCHEMA,PortableError,parse,inspect_source,normalize,validate,preview,preview_portable,
    parse_portable,compile,initialize,initialize_portable,domain_seed,merge_archive,history_page,
    verify_root_extension,validate_portable_root,initial_revision)
from portable_engine.portable import digest
from lite import LiteWorld
from engine import civilization
import domain_ledger

EX=R/"portable_engine"/"examples"
def source():return (EX/"synthetic_external_world.json").read_bytes()
def source_v2():return (EX/"synthetic_domain_config_world.json").read_bytes()
def hash_(text):return hashlib.sha256(text.encode("utf-8")).hexdigest()


def archive_for(p):
    """Two miniature original-visible synthetic chapters, one explicit missing.
    Inline markup is valid original input; it is not fabricated prose."""
    messages=[];chapters=[]
    for i,cn in enumerate(("一","二"),1):
        heading=f"# 第{cn}章 合成段落"
        text=heading+"\n这个纯合成测试章节保留作者的正文。"+("\ue200widget-note\ue201" if i==1 else "")
        reader=text.replace("\ue200widget-note\ue201","")
        mid=f"synthetic-message-{i}"
        m={"message_id":mid,"role":"assistant","text":text,"sha256":hash_(text),"start_offset":0,"end_offset":len(text),
           "created_at":f"2000-01-0{i}T00:00:00Z","url":"https://example.invalid/synthetic","content_omitted":i==1,"attachments":[]}
        part={"kind":"numbered_original","heading":heading,"message_id":mid,"text":text,"reader_text":reader,"sha256":hash_(text),
              "source_message_sha256":hash_(text),"start_offset":0,"end_offset":len(text),"content_omitted":i==1,
              "omitted_inline_widgets":1 if i==1 else 0,"created_at":m["created_at"],"source_url":m["url"]}
        chapters.append({"number":i,"title":f"合成章{i}","status":"recovered_original_visible_text","source_parts":[part],
                         "text":text,"reader_text":reader,"text_sha256":hash_(text),"reader_text_sha256":hash_(reader),
                         "source_text_codepoints":len(text),"content_omitted":i==1,"player_message_ids":[]})
        messages.append(m)
    return {"schema":"textworld.private.original_conversation_archive/1","title":"合成证据","scope":"synthetic",
            "source":{},"snapshot_import_evidence":{"sha256":p["metadata"]["source"]["source_digest"],
              "reported_history_summary_count":len(p["extensions"]["original"]["history"]),
              "history_summaries_from_snapshot":copy.deepcopy(p["extensions"]["original"]["history"])},
            "coverage":{"chapters_expected":3,"chapters_recovered_visible_text":2,"missing_numbered_chapters":[3],
                        "complete_original_rich_media":False},
            "chapters":chapters,"source_messages":messages,"player_messages":[],"other_original_context":[],
            "later_reconstruction_not_original":[]}

class Tests(unittest.TestCase):
 def world(self):
    w=LiteWorld(":memory:",offline=True);self.addCleanup(w.close);return w
 def test_parse_dispatch_and_strict_input(self):
    self.assertEqual(inspect_source(source())["source_type"],"external")
    # Wrong-version native must still be routed only to old strict native path.
    native=preview({"format":"textworld.world.backup","version":99})
    self.assertTrue(native["requires_native_validation"]);self.assertFalse(native["can_confirm"])
    blocked=preview("一段没有明确当前节点的小说。",format_hint="text")
    self.assertFalse(blocked["can_confirm"]);self.assertTrue(blocked["requires_input"]);self.assertFalse(blocked["uses_model"])
    for x in ('{"a":1,"a":2}','{"x":NaN}',b"\xff",{"schema":"textworld.portable-world/2"},{"schema_version":"9.0","player":{},"save":{}}):
        with self.assertRaises(PortableError):parse(x)
 def test_external_exact_source_and_unknown_preserved(self):
    n=parse_portable(source());again=parse_portable(source())
    self.assertEqual(n,again);self.assertEqual(n["schema"],SCHEMA)
    self.assertEqual(n["extensions"]["original"],json.loads(source()))
    self.assertEqual(n["extensions"]["original_text"].encode(),source())
    self.assertEqual(len(n["characters"]),2)
    self.assertEqual(n["organizations"][0]["declared_member_count"],4)
    self.assertEqual(len(n["current_state"]["scene_actor_ids"]),2)
    self.assertEqual([q["quantity_state"] for q in n["inventory"]],["known","unknown"])
    self.assertEqual(n["inventory"][0]["reserved_quantity"],1)
    balances=domain_seed(n)["balances"]
    self.assertEqual(balances["contribution"]["amount"],10)
    self.assertIsNone(balances["upper_spirit_stones"]["amount"])
    self.assertIsNone(balances["lower_spirit_stones"]["amount"])
    self.assertEqual(domain_seed(n)["rules"],[],"source prose cannot be executable")
    self.assertEqual(n["historical_archive"]["entries"][0]["kind"],"summary_only")
    self.assertTrue(all(e["status"]=="pending_not_executed" for e in n["pending_events"]))
 def test_preview_blocks_unknown_required_identity_no_save(self):
    missing=json.loads(source());missing["player"].pop("name");missing["save"].pop("location")
    r=preview(missing);self.assertFalse(r["can_confirm"]);self.assertTrue(r["requires_input"])
    self.assertEqual(r["error_code"],"missing_required")
    w=self.world()
    with self.assertRaises(PortableError):initialize_portable(w,parse_portable(missing),confirmed=True)
    self.assertEqual(w.kernel.records(),[])
 def test_ledger_conflict_preserves_raw_without_spendable_guess(self):
    value=json.loads(source());value["contribution_ledger_recent"][-1]["balance"]=999
    p=parse_portable(value)
    self.assertEqual(p["extensions"]["original"]["system"]["contribution_points"],10)
    balance=next(x for x in p["resources"]["balances"] if x["id"]=="contribution")
    self.assertEqual(balance["quantity_state"],"conflict");self.assertIsNone(domain_seed(p)["balances"]["contribution"]["amount"])
 def test_fresh_real_root_boundary_and_npc_isolation(self):
    n=parse_portable(source());w=self.world();plan=compile(n)
    with self.assertRaises(PortableError):initialize(w,plan)
    self.assertFalse(w.kernel.records())
    r=initialize(w,plan,confirmed=True);root=w.kernel.records()[0]
    self.assertTrue(validate_portable_root(root));self.assertEqual(r["revision"],initial_revision(n))
    self.assertEqual(len(root["actors"]),3);self.assertEqual(root["world"]["edges"],[])
    self.assertEqual(root["civilization"]["inventories"]["a"],{})
    self.assertEqual(root["civilization"]["reserves"][root["world"]["positions"]["a"]],{})
    self.assertFalse(root["textworld_genesis"]["textworld"]["system"]["enabled"])
    actors=n["characters"];known,unknown=actors[0]["id"],actors[1]["id"]
    self.assertEqual(root["world"]["positions"][known],root["world"]["positions"]["a"])
    self.assertNotEqual(root["world"]["positions"][unknown],root["world"]["positions"]["a"])
    self.assertNotIn(unknown,w.view("a")["world"]["nearby"])
    self.assertNotIn("负责日常整理",json.dumps(w.view("a"),ensure_ascii=False))
    self.assertEqual(domain_ledger.view(w.kernel,"a")["balances"]["contribution"]["amount"],10)
    before=r["revision"]
    result=w.player_turn("a",{"kind":"wait"},before)
    self.assertEqual(result["revision"],before+1)
    self.assertTrue(civilization.conservation(w.kernel.verify()["civilization"])["ok"])
    with self.assertRaises(PortableError):validate_portable_root({**root,"resources":{"forged":1}})
    with self.assertRaises(ValueError):initialize(w,plan,confirmed=True)
 def test_root_resealed_external_cannot_change_source_facts(self):
    n=parse_portable(source());w=self.world();initialize_portable(w,n,confirmed=True)
    root=copy.deepcopy(w.kernel.records()[0]);ext=root["textworld_genesis"]["portable_world"]
    ext["portable"]["player"]["name"]="篡改示例";ext["portable_sha256"]=digest(ext["portable"])
    ext["domain_seed"]=domain_seed(ext["portable"])
    with self.assertRaises(PortableError):verify_root_extension(ext)
    source_missing=copy.deepcopy(n);source_missing["extensions"]["original_text"]+=' '
    self.assertFalse(validate(source_missing)["ok"])
 def test_archive_real_source_slice_integrity_summary_and_missing(self):
    n=parse_portable(source());a=archive_for(n);merged=merge_archive(n,a)
    self.assertEqual(history_page(merged)["counts"],{"original":2,"summary_only":1,"missing":1,"unknown":0})
    entries=merged["historical_archive"]["entries"]
    self.assertEqual(entries[-1],n["historical_archive"]["entries"][0])
    self.assertEqual(entries[2]["kind"],"missing");self.assertIsNone(entries[2]["text"])
    self.assertNotIn("\ue200",entries[0]["text"])
    self.assertTrue(entries[0]["content_omitted"])
    self.assertEqual(merge_archive(merged,a),merged)
    self.assertEqual(merged["pending_events"],n["pending_events"])
    self.assertEqual(compile(merged)["manifest"]["initial_events"],compile(n)["manifest"]["initial_events"])
    tampered=copy.deepcopy(a);c=tampered["chapters"][0];part=c["source_parts"][0]
    part["reader_text"]=part["reader_text"][:-1];c["reader_text"]=part["reader_text"];c["reader_text_sha256"]=hash_(c["reader_text"])
    with self.assertRaises(PortableError):merge_archive(n,tampered)
    forged=copy.deepcopy(a);forged["chapters"][0]["source_parts"][0]["start_offset"]+=1
    with self.assertRaises(PortableError):merge_archive(n,forged)
    forged=copy.deepcopy(a);forged["later_reconstruction_not_original"]=[{"message_id":forged["source_messages"][0]["message_id"],"start_offset":0,"end_offset":len(forged["source_messages"][0]["text"])}]
    with self.assertRaises(PortableError):merge_archive(n,forged)
 def test_portable_roundtrip_and_formal_schema(self):
    n=parse_portable(source());n=merge_archive(n,archive_for(n))
    back=parse_portable(json.dumps(n,ensure_ascii=False))
    self.assertEqual(n["historical_archive"],back["historical_archive"])
    self.assertEqual(n["extensions"]["original"],back["extensions"]["original"])
    self.assertEqual(n["characters"],back["characters"]);self.assertTrue(preview_portable(back)["can_confirm"])
    try:import jsonschema
    except ImportError:self.skipTest("optional formal schema validator unavailable in host; runtime uses stdlib")
    schema=json.loads((R/"portable_engine"/"schema"/"portable-world-1.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.validate(back,schema)
    jsonschema.validate(parse_portable(source_v2()),schema)
 def test_standalone_standard_does_not_require_author_hash(self):
    existing=parse_portable(source())
    authored=copy.deepcopy(existing);authored["metadata"].pop("source");authored["metadata"]["provenance"]="user_authored_portable"
    for key in ("original","original_text","original_kind"):authored["extensions"].pop(key,None)
    result=parse_portable(json.dumps(authored,ensure_ascii=False))
    self.assertTrue(validate(result)["ok"]);self.assertTrue(preview_portable(result)["can_confirm"])
    self.assertEqual(result["metadata"]["source"]["format"],SCHEMA)
    self.assertEqual(result["characters"],authored["characters"])
 def test_author_authored_v2_real_domain_exchange_draw_finite(self):
    n=parse_portable(source_v2());seed=domain_seed(n);self.assertEqual(seed["schema"],"TW-domain-2");self.assertEqual(len(seed["rules"]),2)
    w=self.world();initialize_portable(w,n,confirmed=True);k=w.kernel
    self.assertTrue(validate_portable_root(k.records()[0]))
    first=domain_ledger.apply(k,"a","shop1",len(k.records()),"shop")
    self.assertEqual(first,domain_ledger.apply(k,"a","shop1",1,"shop"))
    domain_ledger.apply(k,"a","shop2",len(k.records()),"shop")
    vals=domain_ledger.view(k,"a")
    self.assertEqual(vals["balances"]["contribution"]["amount"],6);self.assertEqual(vals["inventory"]["guide"]["amount"],2)
    before=len(k.records())
    with self.assertRaises(ValueError):domain_ledger.apply(k,"a","overshop",before,"shop")
    self.assertEqual(before,len(k.records()))
    for i in range(3):domain_ledger.apply(k,"a","draw"+str(i),len(k.records()),"draw")
    vals=domain_ledger.view(k,"a")
    self.assertEqual(vals["balances"]["contribution"]["amount"],3)
    self.assertEqual(vals["inventory"]["gem"]["amount"],2);self.assertEqual(vals["inventory"]["rare"]["amount"],1)
    self.assertEqual(k.verify()["domain"]["reserves"]["inventory:guide"]["amount"],0)
 def test_v2_native_sqlite_backup_replays_all_domain_evidence(self):
    # Deliberately a real on-disk save in temporary storage, not a mocked replay.
    sys.path.insert(0,str(R/"mobile_integration"/"assets"))
    import world_backup as backup
    from engine.acwk import dump
    with tempfile.TemporaryDirectory(prefix="portable-v2-native-") as temp:
        root=Path(temp);original=uuid.uuid4().hex;path=root/(original+".sqlite")
        with closing(LiteWorld(path,offline=True,mode="multi")) as w:
            initialize_portable(w,parse_portable(source_v2()),confirmed=True);k=w.kernel
            domain_ledger.apply(k,"a","native-shop1",len(k.records()),"shop")
            domain_ledger.apply(k,"a","native-shop2",len(k.records()),"shop")
            for i in range(3):domain_ledger.apply(k,"a","native-draw"+str(i),len(k.records()),"draw")
            w.player_turn("a",{"kind":"wait"},len(k.records()))
            original_events=k.records();original_state=k.verify()
        self.assertEqual(sum(e["kind"]=="domain_tx" for e in original_events),5)
        exported=backup.export_world(root,original)
        restored=backup.import_world(root,exported["content"].encode("utf-8"))
        self.assertNotEqual(restored["id"],original)
        with closing(LiteWorld(root/(restored["id"]+".sqlite"),offline=True)) as w:
            self.assertEqual(w.kernel.records(),original_events)
            self.assertEqual(w.kernel.verify(),original_state)
            self.assertTrue(civilization.conservation(w.kernel.verify()["civilization"])["ok"])
            vals=domain_ledger.view(w.kernel,"a")
            self.assertEqual(vals["balances"]["contribution"]["amount"],3)
            self.assertEqual(vals["inventory"]["guide"]["amount"],2)
            self.assertEqual(vals["inventory"]["gem"]["amount"],2)
            self.assertEqual(vals["inventory"]["rare"]["amount"],1)
        self.assertEqual(backup.export_world(root,restored["id"])["content"],exported["content"])
        forged=copy.deepcopy(original_events)
        tx=next(e for e in forged if e["kind"]=="domain_tx")
        tx["command"]["rule"]="nonexistent-rule"
        before=set(root.glob("*.sqlite"))
        with self.assertRaises(backup.BackupError):backup.import_world(root,dump(backup._seal(forged,"multi")))
        self.assertEqual(set(root.glob("*.sqlite")),before)
 def test_author_machine_rule_unfunded_or_prose_rejected(self):
    raw=json.loads(source_v2());raw["domain_config"]["rules"][0]["effects"].pop()
    r=preview(raw);self.assertFalse(r["can_confirm"]);self.assertEqual(r["error_code"],"domain_validation")
    raw=json.loads(source_v2());raw["domain_config"]["reserves"]["inventory:guide"]["amount"]=None
    r=preview(raw);self.assertFalse(r["can_confirm"])
    raw=json.loads(source());raw["system"]["elder_draw_probabilities"]={"a":0.9,"b":0.1}
    n=parse_portable(raw);self.assertEqual(domain_seed(n)["schema"],"TW-domain-1");self.assertEqual(domain_seed(n)["rules"],[])

if __name__=="__main__":unittest.main()
