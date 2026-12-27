"""Strict, offline import of user-authored world checkpoints.

A portable archive is not a trusted native event chain. Parse/normalize/preview
never mutate a world. An explicitly confirmed compile initializes a NEW M9
world with conservative physical conditions, and stores the original archive
and separately validated domain seed within immutable genesis metadata.
"""
from copy import deepcopy
import hashlib
import json
import math
import re
from collections import Counter

SCHEMA="textworld.portable-world/1"
ROOT_SCHEMA="textworld.portable-root/1"
PLAN_SCHEMA="textworld.portable-plan/1"
NATIVE="textworld.world.backup"
MAX_BYTES=16*1024*1024
MAX_RAW_WORLD=2_000_000
MAX_DEPTH=36
MAX_NODES=100_000
MAX_ACTORS=199  # M9 maximum 200 including player
MAX_ITEMS=2048
MAX_HISTORY=2048
MAX_INT=10**9
IDENT=re.compile(r"[A-Za-z0-9_.-]{1,80}\Z")
HASH=re.compile(r"[a-f0-9]{64}\Z")
TOP={"schema","metadata","world","timeline","player","characters","relationships","organizations",
     "locations","rules","systems","resources","inventory","historical_archive","current_state",
     "pending_events","narrative_preferences","extensions"}
QSTATES={"known","unknown","last_reported","conflict"}
HIST_KINDS={"original","summary_only","missing","unknown"}
VISIBILITY={"private","public","actor_private","author"}
ATTR_TYPES={"integer","number","text","boolean","json"}


class PortableError(ValueError):
    def __init__(self,code,message):
        self.code=code
        super().__init__(message)


def need(ok,code,message):
    if not ok:raise PortableError(code,message)


def canonical(value):
    try:return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
    except (ValueError,TypeError,OverflowError,RecursionError) as exc:
        raise PortableError("invalid_json","数据不是有限的普通 JSON。") from None


def sha(text):
    return hashlib.sha256(text.encode("utf-8") if isinstance(text,str) else text).hexdigest()


def digest(value):
    return sha(canonical(value))


def _unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"duplicate_key","文件包含重复 JSON 字段，无法安全确定来源。")
        out[k]=v
    return out


def _bad_constant(_):
    raise PortableError("non_finite","文件包含非有限数值。")


def _check_tree(value):
    """No executable types, cyclic object graphs, unbounded nesting, or NaN."""
    todo=[(value,0)];count=0
    while todo:
        v,d=todo.pop();count+=1
        need(d<=MAX_DEPTH and count<=MAX_NODES,"size_limit","世界文件嵌套或字段数量超过安全上限。")
        t=type(v)
        if t is dict:
            for k,x in v.items():
                need(type(k)is str and len(k)<=512,"invalid_json","JSON 字段名称无效。")
                todo.append((x,d+1))
        elif t is list:todo.extend((x,d+1) for x in v)
        elif t is float:need(math.isfinite(v),"non_finite","文件包含非有限数值。")
        elif t is int:need(abs(v)<=10**18,"invalid_number","整数超过进口安全范围。")
        elif t is str:
            need(len(v)<=MAX_RAW_WORLD and not re.search(r"[\ud800-\udfff]",v),"invalid_text","文本过长或含非法 Unicode。")
        else:need(t in (bool,type(None)),"invalid_json","文件必须是普通 JSON。")


def _str(value,n=512):
    if not isinstance(value,str) or len(value)>n or not value.strip():return None
    # Reject control characters except normal whitespace. Do not edit source.
    if any(ord(ch)<32 and ch not in "\r\n\t" for ch in value):return None
    return value.strip()


def _integer(value):
    return value if type(value)is int and 0<=value<=MAX_INT else None


def _path(*parts):
    # RFC6901 pointer, including Unicode keys exactly.
    return "/" + "/".join(str(x).replace("~","~0").replace("/","~1") for x in parts)


def _id(prefix,*parts):
    return prefix+"_"+digest([str(x) for x in parts])[:16]


def _list(value):return value if isinstance(value,list) else []
def _map(value):return value if isinstance(value,dict) else {}


def _decode(content,format_hint="auto"):
    need(format_hint in ("auto","json","text","markdown","md","txt",None),"unsupported_format","不支持该文件格式。")
    if type(content)is bytes:
        raw=content
        need(0<len(raw)<=MAX_BYTES,"size_limit","文件为空或超过 16 MiB。")
        try:text=raw.decode("utf-8-sig",errors="strict")
        except UnicodeDecodeError:raise PortableError("invalid_utf8","仅支持有效 UTF-8 文件。") from None
    elif type(content)is str:
        text=content
        try:raw=text.encode("utf-8")
        except UnicodeEncodeError:raise PortableError("invalid_utf8","文本 Unicode 编码无效。") from None
        need(0<len(raw)<=MAX_BYTES,"size_limit","文件为空或超过 16 MiB。")
        text=text.removeprefix("\ufeff")
    elif type(content)is dict:
        _check_tree(content);text=canonical(content);raw=text.encode("utf-8")
        need(len(raw)<=MAX_BYTES,"size_limit","文件超过 16 MiB。")
        return deepcopy(content),text,sha(raw),len(raw)
    else:raise PortableError("invalid_input","请选择 UTF-8 JSON 或文字文档。")
    need(text.strip(),"empty","文件没有内容。")
    if text.lstrip().startswith(("{","[")) or format_hint=="json":
        try:value=json.loads(text,object_pairs_hook=_unique,parse_constant=_bad_constant)
        except PortableError:raise
        except (json.JSONDecodeError,ValueError,RecursionError,OverflowError):
            raise PortableError("invalid_json","JSON 结构或编码无效，未尝试猜测修复。") from None
        need(type(value)is dict,"invalid_json","世界档案必须为 JSON 对象。");_check_tree(value)
        return value,raw.decode("utf-8",errors="strict"),sha(raw),len(raw)
    need(format_hint!="json","invalid_json","所选 JSON 内容无效。")
    _check_tree(text)
    return None,raw.decode("utf-8",errors="strict"),sha(raw),len(raw)


def parse(content,format_hint="auto"):
    """Private parsed document; do not send its raw fields to a model or UI."""
    raw,text,hash_value,size=_decode(content,format_hint)
    if raw is None:
        return {"source_type":"natural","source_format":"markdown" if format_hint in ("markdown","md") else "text",
                "source_digest":hash_value,"source_bytes":size,"content_text":text,"document":None,
                "canonical_sha256":sha(text)}
    # Native recognizable formats MUST stay on strict native replay route,
    # even if damaged or unsupported revision. Never downgrade to external.
    if isinstance(raw.get("format"),str) and raw["format"].startswith(NATIVE) or ("events" in raw and "chain_sha256" in raw and "engine" in raw):
        kind="native";fmt="native"
    elif raw.get("schema")==SCHEMA:
        kind="portable";fmt=SCHEMA
    elif isinstance(raw.get("schema"),str) and raw["schema"].startswith("textworld.portable-world/"):
        raise PortableError("unsupported_version","暂不支持这个 portable-world 版本，不能按其他格式强行迁移。")
    elif isinstance(raw.get("player"),dict) and any(k in raw for k in ("save","current_state","timeline","world","characters")):
        version=raw.get("schema_version")
        need(version in (None,"1.0","1",1),"unsupported_external_version","外部档案版本未验证，请转换为明确的 portable-world/1。")
        kind="external";fmt="external-1.0" if version is not None else "external-unversioned"
    else:
        raise PortableError("unrecognized_json","无法识别此 JSON 世界结构；请提供角色、当前状态、世界与人物档案。")
    return {"source_type":kind,"source_format":fmt,"source_digest":hash_value,
            "source_bytes":size,"canonical_sha256":digest(raw),"document":raw,"content_text":text}


def inspect_source(content,format_hint="auto"):
    p=parse(content,format_hint)
    return {k:p[k] for k in ("source_type","source_format","source_digest","source_bytes","canonical_sha256")}


def _quantity(value,state=None):
    n=_integer(value)
    if state=="last_reported" and n is not None:return n,"last_reported"
    if state=="conflict":return None,"conflict"
    if n is None:return None,"unknown"
    return n,"known"


def _attributes(raw,exclude=()):
    # Portable authored facts only; don't infer numeric scales, jobs,
    # permissions or traits by interpreting prose. Unknown fields retained.
    return {k:deepcopy(v) for k,v in raw.items() if k not in exclude}


def _source_of(p,kind=None):
    return {"format":kind or p["source_format"],"source_digest":p["source_digest"],
            "canonical_sha256":p["canonical_sha256"],"byte_length":p["source_bytes"]}


def _legacy(p):
    original=p["document"];raw=deepcopy(original)
    sav=_map(raw.get("save"));cur=_map(raw.get("current_state"));world=_map(raw.get("world"));tl=_map(raw.get("timeline"))
    player_raw=_map(raw.get("player"));system_raw=raw.get("system");sect_raw=_map(raw.get("sect"))
    inv_raw=raw.get("inventory")
    issues=[]
    def issue(path,code,message,blocking=False):
        x={"path":path,"code":code,"message":message,"severity":"blocking" if blocking else "warning"}
        if x not in issues:issues.append(x)
    if p["source_format"]=="external-unversioned":
        issue("/schema_version","version_unspecified","外部来源没有版本号；只迁移明确提供的结构化字段。")
    title=_str(raw.get("title") or _map(raw.get("metadata")).get("title"),160)
    name=_str(player_raw.get("name"),160);role=_str(player_raw.get("role") or player_raw.get("identity"),512)
    chapter=_integer(sav.get("chapter",cur.get("chapter",tl.get("chapter"))))
    chapter_title=_str(sav.get("chapter_title") or cur.get("chapter_title") or tl.get("chapter_title"),256)
    date=_str(sav.get("date") or cur.get("date") or tl.get("date"),512)
    location_reports=[x for x in (_str(sav.get("location"),512),_str(cur.get("location"),512),_str(player_raw.get("current_location"),512)) if x]
    location=location_reports[0] if location_reports else None
    if len(set(location_reports))>1:
        issue("/current_state/location","location_conflict","当前地点的多个明确字段存在冲突，需用户确认。",True)
    mode=_str(sav.get("mode") or cur.get("mode"),160)
    for val,path,label in ((title,"/title","档案标题"),(name,"/player/name","玩家姓名"),(location,"/save/location","当前地点")):
        if val is None:issue(path,"required_unknown",label+"未明确提供，不能虚构后创建。",True)
    if chapter is None:issue("/save/chapter","unknown","当前章节未提供或不合法；不编造章节数。")
    if date is None:issue("/save/date","unknown","来源未提供精确当前日期，模拟起始时钟与故事日期分开。")
    places={};loc_paths={}
    def location_row(label,path):
        label=_str(label,512)
        if not label:return None
        lid=_id("loc",label)
        if lid not in places:places[lid]={"id":lid,"label":label,"source_paths":[],"routes":[]}
        if path not in places[lid]["source_paths"]:places[lid]["source_paths"].append(path)
        return lid
    current_lid=location_row(location,"/save/location" if sav.get("location") else "/current_state/location" if cur.get("location") else "/player/current_location")
    # Record actual named places (never connect routes or assign positions
    # from geographical/narrative descriptions).
    for k in ("sect_location","location","continent","kingdom","geography"):
        if k in world:location_row(world[k],_path("world",k))
    source_characters=raw.get("characters",[])
    if source_characters is None:source_characters=[]
    need(isinstance(source_characters,list) and len(source_characters)<=MAX_ACTORS,"actor_limit","角色档案必须为不超过199项的列表。")
    # IDs stable for repeated imports of this named roster. Duplicate labels
    # stay separate; ambiguous references are never silently matched.
    candidates=[_str(x.get("name"),160) if isinstance(x,dict) else None for x in source_characters]
    duplicate=Counter(x for x in candidates if x)
    charlist=[];by_name={name:["a"]} if name else {};explicit_ids={"a"};source_actors=[]
    continuation=_str(raw.get("continuation_instruction"),4000) or ""
    current_scene=["a"] if current_lid else []
    for i,c in enumerate(source_characters):
        if not isinstance(c,dict):
            issue(_path("characters",i),"invalid_character","角色项不是有效对象；原数据保留，未创建角色。");continue
        cname=candidates[i]
        if not cname:
            issue(_path("characters",i,"name"),"unnamed_character","匿名/缺名人物原档保留，不虚构名字或实例。");continue
        # A named entry matching the player is a duplicate source profile
        # only when explicitly has player role or ID. Otherwise keep separate.
        if c.get("id")=="a" or c.get("is_player") is True:
            need(cname==name,"actor_conflict","玩家档案和角色表的角色身份冲突。")
            issue(_path("characters",i),"player_duplicate","角色表中的明确玩家重复档案保留源数据，不重复实例。");continue
        # Prefer a valid unique original ID; otherwise deterministic derived ID.
        given=c.get("id");aid=given if isinstance(given,str) and IDENT.fullmatch(given) and given not in explicit_ids else _id("npc",cname,i if duplicate[cname]>1 or cname==name else "")
        need(aid not in explicit_ids,"actor_conflict","角色标识重复。");explicit_ids.add(aid)
        by_name.setdefault(cname,[]).append(aid)
        reported=_str(c.get("current_location") or c.get("location"),512)
        rp=location_row(reported,_path("characters",i,"current_location" if c.get("current_location") else "location"))
        relation=_str(c.get("relationship"),4000)
        own_dialogue=_str(c.get("current_dialogue"),4000)
        position=rp;position_status="reported" if rp else "unknown";evidence=[_path("characters",i,"current_location" if c.get("current_location") else "location")] if rp else []
        # Only an explicit current dialogue anchor in the source, both named
        # participants and a compatible named location, can establish a shared
        # scene despite differing place granularity (building vs room).
        # Retain the precise original location report and flag scene projection.
        same_location=bool(current_lid and rp==current_lid)
        shared_dialogue=bool(current_lid and rp and reported and location and reported!=location
            and (reported in location or location in reported) and name and cname!=name and name in continuation and cname in continuation
            and own_dialogue and any(w in own_dialogue for w in ("就在这里","就在这","在你面前","就在你面前"))
            and any(w in continuation for w in ("询问","对话","交谈","场景","回应")))
        if shared_dialogue:
            position=current_lid;position_status="dialogue_scene";evidence+=["/continuation_instruction",_path("characters",i,"current_dialogue")]
            issue(_path("characters",i,"current_location"),"scene_granularity","报告地点粒度不同，明确当前对话双方投影为同一场景；原始地点保留，不推断精确楼层。")
        if same_location or shared_dialogue:current_scene.append(aid)
        if position is None:issue(_path("characters",i,"current_location"),"unknown_location","人物当前地点未提供；内核隔离，不能视为同场或添加路径。")
        row={"id":aid,"name":cname,"role":_str(c.get("role") or c.get("identity"),512),"attributes":_attributes(c,{"id","name","role","identity","current_location","location"}),
             "location_id":position,"reported_location_id":rp,"position_status":position_status,"source_path":_path("characters",i),
             "position_evidence":evidence}
        charlist.append(row);source_actors.append((i,c,row))
    # Relationships preserve direction and textual quality, not a made-up
    # numerical affinity. The single legacy relationship field concerns the
    # player only when it is the checkpoint's explicitly active dialogue.
    relationships=[]
    for i,c,row in source_actors:
        text=_str(c.get("relationship"),4000)
        if text and row["id"] in current_scene:
            relationships.append({"from":row["id"],"to":"a","description":text,"source_path":_path("characters",i,"relationship"),"kind":"declared","visibility":"actor_private","metrics":None})
        elif text:
            issue(_path("characters",i,"relationship"),"relation_target_unknown","关系描述原样保留，但对象不明确，不推断具体人物。")
    for i,r in enumerate(_list(raw.get("relationships"))):
        if not isinstance(r,dict):continue
        f=r.get("from");t=r.get("to")
        def person(ref):
            if not isinstance(ref,str):return None
            if ref in explicit_ids:return ref
            ids=by_name.get(ref,[])
            return ids[0] if len(ids)==1 else None
        s=person(f);d=person(t);desc=_str(r.get("description") or r.get("text"),4000)
        if s and d and s!=d and desc:
            relationships.append({"from":s,"to":d,"description":desc,"source_path":_path("relationships",i),"kind":"declared",
                                  "visibility":"actor_private","metrics":_map(r.get("metrics")) or None})
        else:issue(_path("relationships",i),"ambiguous_relationship","关系对象/描述不足，原始条目保留但不实例化。")
    organizations=[]
    if sect_raw:
        orgname=_str(sect_raw.get("name"),160)
        if orgname:
            orgid=_id("org",orgname);counts=deepcopy(_map(sect_raw.get("disciples")));members=[]
            # Confirm declared named role, not an invented roster. Preserve
            # aggregate disciples separately, and distinguish manual roles
            # from pending appointments, residents, and other organizations.
            if role and orgname in role and any(x in role for x in ("宗主","掌门","领袖")):
                members.append({"actor":"a","role":role,"membership_state":"explicit_role","source_path":"/player/role"})
            explicit_roles={"大弟子","二弟子","三弟子","亲传弟子","内门弟子","外门弟子","大长老","二长老","三长老","炼丹执事","灵植执事","内务总管","炼器执事"}
            for i,c,row in source_actors:
                r=row["role"] or ""
                if r in explicit_roles or (orgname in r and "尚未" not in r and any(word in r for word in ("宗主","掌门","弟子","长老","执事"))):
                    members.append({"actor":row["id"],"role":r,"membership_state":"explicit_role","source_path":_path("characters",i,"role")})
            total=_integer(counts.get("total"))
            if total is not None:
                issue("/sect/disciples/total","aggregate_not_roster","总弟子人数是来源统计，与有名角色/具名弟子档案不同；不创建未提供姓名的弟子。")
            if total is not None and all(_integer(counts.get(k)) is not None for k in ("direct","inner","outer")):
                if total!=sum(counts[k] for k in ("direct","inner","outer")):
                    issue("/sect/disciples","count_conflict","弟子分项与总数不一致，原数据保留，等待核对。")
            organizations.append({"id":orgid,"name":orgname,"kind":"sect","attributes":_attributes(sect_raw,{"name","disciples"}),
                                  "declared_counts":counts,"declared_member_count":total,"registered_members":members,
                                  "source_path":"/sect","location_id":location_row(world.get("sect_location"),"/world/sect_location")})
        else:issue("/sect/name","unknown","宗门名称未提供；保留原始组织信息但不虚构组织。")
    for i,o in enumerate(_list(raw.get("organizations"))):
        if isinstance(o,dict) and _str(o.get("name"),160):
            orgname=_str(o["name"],160);orgid=_id("org",orgname)
            if any(r["id"]==orgid for r in organizations):continue
            organizations.append({"id":orgid,"name":orgname,"kind":_str(o.get("type"),80) or "organization","attributes":_attributes(o,{"name"}),
                                  "declared_counts":{},"declared_member_count":None,"registered_members":[],"source_path":_path("organizations",i),"location_id":location_row(o.get("location"),_path("organizations",i,"location"))})
    systems=[];balances=[];rules=[]
    sr=_map(system_raw)
    if sr:
        sysname=_str(sr.get("name"),160)
        sysid=_id("system",sysname or "provided-system")
        amount,state=_quantity(sr.get("contribution_points"))
        # This source has a recent checkpoint ledger, not native replay.
        # Validate numeric sequence and latest snapshot; never credit deltas
        # twice or reconcile a mismatch by guessing.
        ledger=_list(raw.get("contribution_ledger_recent"));last=None;ledger_ok=True
        for entry in ledger:
            if not isinstance(entry,dict) or _integer(entry.get("balance")) is None:
                ledger_ok=False;break
            balance=entry["balance"];delta=entry.get("delta")
            if last is not None and (type(delta)is not int or last+delta!=balance):ledger_ok=False;break
            last=balance
        if ledger and (not ledger_ok or (amount is not None and amount!=last)):
            state="conflict";amount=None;issue("/contribution_ledger_recent","ledger_conflict","最近账本与现有余额不一致；保存原值作为待确认，不建立可支配贡献点。")
        if amount is None and state=="unknown":issue("/system/contribution_points","unknown_balance","贡献点余额未明确，不使用0替代。")
        balances.append({"id":"contribution","label":"贡献点","quantity":amount,"quantity_state":state,"owner":"a","source_path":"/system/contribution_points"})
        systems.append({"id":sysid,"label":sysname or "已提供系统（名称待确认）","enabled":sr.get("enabled") is not False,"owner":"a",
                        "attributes":_attributes(sr,{"name","enabled","contribution_points"}),
                        "currency_id":"contribution","source_path":"/system","rules_state":"source_descriptions_only"})
        rules.extend({"kind":"system_constraint","text":v,"source_path":_path("system","constraints",i),"execution":"not_implemented"} for i,v in enumerate(_list(sr.get("constraints"))) if isinstance(v,str))
    ir=_map(inv_raw)
    for key,label,id_,fixed in (("upper_spirit_stones_last_reported","上品灵石","upper_spirit_stones","last_reported"),
                                 ("lower_spirit_stones_exact","下品灵石","lower_spirit_stones",None)):
        if key in ir:
            number,state=_quantity(ir[key],fixed);balances.append({"id":id_,"label":label,"quantity":number,"quantity_state":state,"owner":"a","source_path":_path("inventory",key)})
            if state!="known":issue(_path("inventory",key),"balance_not_exact","仅最后报告/未知的货币数量不能直接作为可消耗资产。")
    # Generic explicit currency value, retained only with an integer amount
    # and identifiable label. A description or currency conversion table is
    # not a wallet balance.
    for i,x in enumerate(_list(_map(raw.get("resources")).get("balances"))):
        if not isinstance(x,dict):continue
        label=_str(x.get("label") or x.get("name"),160)
        if not label:continue
        raw_id=x.get("id")
        ident=raw_id if isinstance(raw_id,str) and IDENT.fullmatch(raw_id) else _id("balance",label,i)
        n,state=_quantity(x.get("amount",x.get("quantity")),x.get("quantity_state"))
        balances.append({"id":ident,"label":label,"quantity":n,"quantity_state":state,"owner":"a","source_path":_path("resources","balances",i)})
    inv_rows=_list(inv_raw) if isinstance(inv_raw,list) else _list(ir.get("items"))
    need(len(inv_rows)<=MAX_ITEMS,"item_limit","物品数量超过安全转换上限。")
    items=[]
    for i,raw_item in enumerate(inv_rows):
        path=_path("inventory",i) if isinstance(inv_raw,list) else _path("inventory","items",i)
        if isinstance(raw_item,str):raw_item={"name":raw_item}
        if not isinstance(raw_item,dict) or not _str(raw_item.get("name") or raw_item.get("label"),160):
            issue(path,"item_unknown","物品名称缺失，保留原始条目而不生成可消耗物资。");continue
        label=_str(raw_item.get("name") or raw_item.get("label"),160)
        amount,state=_quantity(raw_item.get("quantity",raw_item.get("amount")),raw_item.get("quantity_state"))
        if state!="known":issue(path+"/quantity","quantity_unknown","数量未明确，保留未知，不默认一件或零件。")
        rs=raw_item.get("reserved_for_gift")
        reserved=_integer(rs)
        if reserved is not None and amount is not None and reserved>amount:
            issue(path+"/reserved_for_gift","reservation_conflict","预留数量超过明确库存，暂不可消耗。");amount=None;state="conflict"
        raw_id=raw_item.get("id")
        item_id=raw_id if isinstance(raw_id,str) and IDENT.fullmatch(raw_id) else _id("item",label,i)
        items.append({"id":item_id,"label":label,"quantity":amount,"quantity_state":state,"owner":"a",
                      "reserved_quantity":reserved,"reserved_flag":rs if type(rs)is bool else None,
                      "attributes":_attributes(raw_item,{"name","label","quantity","amount","quantity_state","reserved_for_gift"}),"source_path":path})
    archived=[]
    history_raw=raw.get("history",[])
    need(isinstance(history_raw,list) and len(history_raw)<=MAX_HISTORY,"history_limit","历史档案列表过长或格式无效。")
    for i,h in enumerate(history_raw):
        path=_path("history",i)
        if isinstance(h,str):h={"event":h}
        if not isinstance(h,dict):continue
        text=_str(h.get("event") or h.get("summary") or h.get("text"),MAX_RAW_WORLD)
        k=h.get("kind")
        kind=k if k in HIST_KINDS else "summary_only" if text else "unknown"
        # Legacy history with 'event' is a summary, even if the label says
        # chapter; do not relabel it original unless explicit true text type.
        if "event" in h and kind=="original":kind="summary_only"
        hs=_integer(h.get("chapter"));hd=_str(h.get("date"),512);ht=_str(h.get("title"),256)
        archived.append({"id":_id("history",i),"chapter":hs,"title":ht,"date":hd,"kind":kind,
                         "text":text,"source_path":path,"known_to":[]})
    if archived and any(h["kind"]!="original" for h in archived):
        issue("/history","summaries_only","提供的历史为摘要/部分记录，不是整部小说逐字原文；未提供的章节不补写。")
    pend=[]
    for i,row in enumerate(_list(raw.get("pending_actions"))):
        txt=_str(row.get("text"),4000) if isinstance(row,dict) else _str(row,4000)
        if txt:
            pend.append({"id":_id("choice",i),"kind":"pending_choice","source_id":str(row.get("id",i))[:80] if isinstance(row,dict) else None,
                         "text":txt,"status":"pending_not_executed","source_path":_path("pending_actions",i)})
    for i,row in enumerate(_list(raw.get("open_threads"))):
        txt=_str(row,4000) if isinstance(row,str) else _str(_map(row).get("text"),4000)
        if txt:pend.append({"id":_id("thread",i),"kind":"open_thread","source_id":None,"text":txt,"status":"pending_not_executed","source_path":_path("open_threads",i)})
    narrative_rules=_list(raw.get("narrative_rules"))
    rules.extend({"kind":"narrative_preference","text":v,"source_path":_path("narrative_rules",i),"execution":"preference_only"} for i,v in enumerate(narrative_rules) if isinstance(v,str))
    # Executable domain rules are a separate, explicitly authored machine
    # configuration. Story descriptions, incomplete odds tables and natural
    # extraction output MUST NOT turn into any executable payout or draw.
    domain_version="TW-domain-1";domain_reserves={};m9_reserves={}
    configured=raw.get("domain_config")
    if configured is not None:
        if isinstance(raw.get("source_document"),dict):
            issue("/domain_config","unverified_model_domain","语义提取不能自行配置领域规则或奖励储备；原文保留，未注册执行。")
        else:
            need(isinstance(configured,dict) and configured.get("schema") in ("TW-domain-1","TW-domain-2","TW-domain-3","TW-domain-4","TW-domain-5")
                 and set(configured)==({"schema","rules","reserves","m9_reserves","gift_policy","discipleship_policy"} if configured.get("schema")=="TW-domain-5" else {"schema","rules","reserves","m9_reserves","gift_policy"} if configured.get("schema")=="TW-domain-4" else {"schema","rules","reserves","m9_reserves"} if configured.get("schema")=="TW-domain-3" else {"schema","rules","reserves"})
                 and isinstance(configured.get("rules"),list) and len(configured["rules"])<=128 and isinstance(configured.get("reserves"),dict),
                 "invalid_domain_config","明确领域配置须含支持版本、规则列表与真实储备。")
            domain_version=configured["schema"];domain_reserves=deepcopy(configured["reserves"])
            need(domain_version in ("TW-domain-2","TW-domain-3","TW-domain-4","TW-domain-5") or not domain_reserves,"invalid_domain_config","V1不能携带V2领域储备。")
            if domain_version in ("TW-domain-3","TW-domain-4","TW-domain-5"):m9_reserves=deepcopy(configured["m9_reserves"])
            for i,d in enumerate(configured["rules"]):
                need(isinstance(d,dict) and _str(d.get("title"),240),"invalid_domain_config","明确领域规则缺有效标题或结构。")
                rules.append({"kind":"domain_rule","text":d["title"],"source_path":_path("domain_config","rules",i),
                              "execution":"author_configured","definition":deepcopy(d)})
    ext={"original":raw,"original_text":p["content_text"],"original_kind":"external_json","source_data_limitations":deepcopy(_list(raw.get("data_limitations"))),
         "unresolved":issues,"history_chapter_coverage":"unknown","contribution_ledger_recent":deepcopy(_list(raw.get("contribution_ledger_recent"))),
         "prepared_gifts":deepcopy(ir.get("prepared_gifts"))}
    # Runtime migration is intentionally conservative. All exact resources
    # remain in the domain ledger; the legacy generic units aren't the
    # story's currency. No invented route durations or NPC positions.
    return {"schema":SCHEMA,
        "metadata":{"title":title,"source":_source_of(p),"provenance":"user_imported","normalization_version":1},
        "world":deepcopy(world),
        "timeline":{"chapter":chapter,"chapter_title":chapter_title,"date":date,"source_path":"/save","chronology":"source_checkpoint"},
        "player":{"id":"a","name":name,"role":role,"attributes":_attributes(player_raw,{"id","name","role","identity","current_location","location"}),
                  "location_id":current_lid,"source_path":"/player"},
        "characters":charlist,"relationships":relationships,"organizations":organizations,
        "locations":list(places.values()),"rules":rules,"systems":systems,
        "resources":{"balances":balances,"currency_rules":deepcopy(_map(world.get("currency"))),"stocks":[],
                     "domain_version":domain_version,"domain_reserves":domain_reserves,**({"m9_reserves":m9_reserves} if domain_version in ("TW-domain-3","TW-domain-4","TW-domain-5") else {}),**({"gift_policy":deepcopy(configured["gift_policy"])} if domain_version in ("TW-domain-4","TW-domain-5") else {}),**({"discipleship_policy":deepcopy(configured["discipleship_policy"])} if domain_version=="TW-domain-5" else {})},
        "inventory":items,
        "historical_archive":{"kind":"summary_only" if archived and all(x["kind"]=="summary_only" for x in archived) else "mixed" if archived else "unknown",
                              "entries":archived,"coverage":"unknown"},
        "current_state":{"chapter":chapter,"chapter_title":chapter_title,"date":date,"location":location,"location_id":current_lid,"mode":mode,
                         "scene_actor_ids":current_scene,"continuation_instruction":continuation or None,"source_path":"/save"},
        "pending_events":pend,
        "narrative_preferences":{"rules":deepcopy(narrative_rules),"continuation_instruction":continuation or None},
        "extensions":ext}


def _source_integrity(portable):
    ext=portable["extensions"];meta=portable["metadata"];source=meta.get("source")
    need(isinstance(ext.get("original"),dict) and isinstance(ext.get("original_text"),str),"source_integrity",
         "规范化档案需保留实际来源对象与原始UTF-8文本；作者可在导入时由程序补建收据。")
    if ext.get("original_kind")=="external_json":
        need(isinstance(ext.get("original"),dict) and isinstance(ext.get("original_text"),str),"source_integrity","外部快照必须保留原始 JSON 和精确来源文本。")
    if "original" in ext and source:
        need(isinstance(source,dict) and isinstance(source.get("canonical_sha256"),str)
             and source["canonical_sha256"]==digest(ext["original"]),
             "source_integrity","规范档案中的原始来源校验不一致。")
        if "original_text" in ext:
            original_text=ext["original_text"]
            need(isinstance(original_text,str),"source_integrity","原始来源文本格式无效。")
            raw=original_text.encode("utf-8")
            need(sha(raw)==source.get("source_digest") and len(raw)==source.get("byte_length"),
                 "source_integrity","原始来源文件字节哈希或长度不一致。")
            try:decoded=json.loads(original_text.removeprefix("\ufeff"),object_pairs_hook=_unique,parse_constant=_bad_constant)
            except (ValueError,TypeError,RecursionError,OverflowError):raise PortableError("source_integrity","原始来源文本无法重新解析。") from None
            need(decoded==ext["original"],"source_integrity","原始来源文本与原始JSON对象不同。")


def normalize(parsed):
    """External 1.0/unversioned JSON → portable/1; valid portable/1 is kept
    structurally intact. Source digest generated by this process, not a
    prerequisite for an author-edited external JSON file."""
    need(isinstance(parsed,dict) and parsed.get("source_type") in ("external","portable"),"unsupported_source",
         "自然文档需补充结构化事实；原生备份必须走原生严格验证。")
    if parsed["source_type"]=="external":
        p=_legacy(parsed)
    else:
        p=deepcopy(parsed["document"])
        # A standalone standard document does not have to contain an origin
        # hash. The importer computes a receipt. If it embeds an original
        # source with a claimed digest that digest must be consistent.
        if not isinstance(p.get("metadata"),dict) or not isinstance(p.get("extensions"),dict):
            raise PortableError("invalid_portable","规范档案缺少 metadata/extensions。")
        if "source" not in p["metadata"] or "original" not in p["extensions"]:
            # Standalone authored portable JSON does not need any supplied
            # hash. Preserve the exact input object as its own source and
            # replace unsupported receipt claims with locally computed data.
            fill=deepcopy(p)
            p["extensions"]["original"]=fill
            p["extensions"]["original_text"]=parsed["content_text"]
            p["metadata"]["source"]={"format":SCHEMA,"source_digest":parsed["source_digest"],
                "canonical_sha256":digest(fill),"byte_length":parsed["source_bytes"]}
        p["metadata"].setdefault("provenance","user_authored_portable")
        p["metadata"].setdefault("normalization_version",1)
        p["metadata"]["last_import_receipt"]=_source_of(parsed)
        p["extensions"].setdefault("unresolved",[])
        _source_integrity(p)
    result=validate(p)
    need(result["ok"],"invalid_portable","规范世界字段或引用无效："+(result["errors"][0] if result["errors"] else ""))
    return p


def requires_event_replay(p):
    """Settled runtime evidence must not be flattened into a fresh root."""
    if not isinstance(p,dict):return False
    ext=p.get('extensions',{});rt=ext.get('runtime_checkpoint',{}) if isinstance(ext,dict) else {}
    if not isinstance(rt,dict):rt={}
    return bool(isinstance(ext,dict) and 'runtime_replay' in ext or rt.get('requires_event_replay') is True or
                p.get('metadata',{}).get('provenance')=='runtime_export' and (p.get('resources',{}).get('domain_version') in ('TW-domain-3','TW-domain-4','TW-domain-5') or any(rt.get(k) for k in ('domain_receipts','configuration_history','gift_receipts','gifts','gift_accounts','organization_migrations'))))

def _validate(p):
    """Strict local schema checks, provenance consistency and references.
    Unknown author metadata is permitted only inside structured attributes
    or extensions, never as executable fields."""
    errors=[]
    def check(ok,message):
        if not ok:errors.append(message)
    try:_check_tree(p)
    except PortableError as exc:return {"ok":False,"errors":[str(exc)],"warnings":[]}
    if not isinstance(p,dict) or set(p)!=TOP or p.get("schema")!=SCHEMA:
        return {"ok":False,"errors":["规范档案顶层字段或版本不匹配。"],"warnings":[]}
    for key in ("metadata","world","timeline","player","resources","historical_archive","current_state","narrative_preferences","extensions"):
        check(type(p[key])is dict,key+" 必须是对象。")
    for key in ("characters","relationships","organizations","locations","rules","systems","inventory","pending_events"):
        check(type(p[key])is list,key+" 必须是列表。")
    if errors:return {"ok":False,"errors":errors,"warnings":[]}
    meta=p["metadata"];player=p["player"];cur=p["current_state"];history=p["historical_archive"]
    source=meta.get("source")
    check(isinstance(source,dict) and set(source)=={"format","source_digest","canonical_sha256","byte_length"}
          and isinstance(source.get("format"),str) and all(isinstance(source.get(k),str) and HASH.fullmatch(source[k]) for k in ("source_digest","canonical_sha256"))
          and type(source.get("byte_length"))is int and 0<source["byte_length"]<=MAX_BYTES,"来源收据必须由导入器计算、格式有效。")
    check(meta.get("title") is None or _str(meta["title"],160) is not None,"标题必须是短文本或明确未知。")
    check(type(meta.get("normalization_version",1))is int and meta.get("normalization_version",1)==1,"规范化版本无效。")
    check(all(k in player for k in ("id","name","role","attributes","location_id","source_path")),"玩家档案缺必要字段。")
    for field in ("chapter","chapter_title","date","location","location_id","mode","scene_actor_ids","continuation_instruction","source_path"):
        check(field in cur,"当前节点缺少字段："+field)
    check(cur.get("chapter") is None or _integer(cur["chapter"])is not None,"当前章节号无效。")
    check(p["timeline"].get("chapter")==cur.get("chapter"),"时间线章节与当前节点不一致。")
    check(player.get("id")=="a","玩家唯一绑定标识必须是 a。")
    check(player.get("name") is None or _str(player["name"],160) is not None,"玩家姓名无效。")
    ids={"a"};locids=set();unique=set()
    check(len(p["characters"])<=MAX_ACTORS,"具名NPC超过上限。")
    for loc in p["locations"]:
        if not isinstance(loc,dict) or not isinstance(loc.get("id"),str) or not IDENT.fullmatch(loc["id"]) or loc["id"] in locids or not _str(loc.get("label"),512):
            errors.append("地点标识或名称无效。");continue
        locids.add(loc["id"])
        check(isinstance(loc.get("routes",[]),list),"路线必须列表。")
    check(player.get("location_id") is None or player.get("location_id") in locids,"玩家地点引用无效。")
    for row in p["characters"]:
        if not isinstance(row,dict) or not isinstance(row.get("id"),str) or not IDENT.fullmatch(row["id"]) or row["id"] in ids or not _str(row.get("name"),160):
            errors.append("人物标识或姓名无效。");continue
        ids.add(row["id"])
        check(row.get("location_id") is None or row.get("location_id") in locids,"人物位置引用无效。")
        check(row.get("reported_location_id") is None or row.get("reported_location_id") in locids,"人物报告位置引用无效。")
        check(type(row.get("attributes",{}))is dict,"人物属性必须对象。")
    check(type(player.get("attributes",{}))is dict,"玩家属性必须对象。")
    check(cur.get("location_id")==player.get("location_id"),"当前节点与玩家起点不一致。")
    check(cur.get("location_id") is None or cur.get("location_id") in locids,"当前地点无效。")
    scene=cur.get("scene_actor_ids",[])
    check(isinstance(scene,list) and all(isinstance(x,str) and x in ids for x in scene) and len(scene)==len(set(scene))
          and (cur.get("location_id") is None or "a" in scene),"当前场景人物范围无效。")
    for row in p["characters"]:
        if isinstance(row,dict) and row.get("id") in scene and row.get("location_id")!=cur.get("location_id"):
            errors.append("当前场景角色位置不一致。")
    for row in p["relationships"]:
        check(isinstance(row,dict) and isinstance(row.get("from"),str) and isinstance(row.get("to"),str)
              and row["from"] in ids and row["to"] in ids and row["from"]!=row["to"] and _str(row.get("description"),4000),"关系引用或描述无效。")
    for o in p["organizations"]:
        if not isinstance(o,dict):errors.append("组织字段无效。");continue
        check(isinstance(o.get("id"),str) and IDENT.fullmatch(o["id"]) and o["id"] not in unique and o["id"] not in ids and _str(o.get("name"),160),"组织标识无效。")
        if isinstance(o.get("id"),str):unique.add(o["id"])
        members=o.get("registered_members",[])
        check(isinstance(members,list) and all(isinstance(q,dict) and isinstance(q.get("actor"),str) and q["actor"] in ids for q in members),"组织成员引用无效。")
        check(o.get("declared_member_count") is None or _integer(o["declared_member_count"]) is not None,"组织统计无效。")
        check(o.get("location_id") is None or o.get("location_id") in locids,"组织地点引用无效。")
    domain_version=p["resources"].get("domain_version","TW-domain-1")
    domain_reserves=p["resources"].get("domain_reserves",{})
    check(domain_version in ("TW-domain-1","TW-domain-2","TW-domain-3","TW-domain-4","TW-domain-5") and isinstance(domain_reserves,dict)
          and (domain_version in ("TW-domain-2","TW-domain-3","TW-domain-4","TW-domain-5") or not domain_reserves),"领域账本版本或储备配置无效。")
    m9_reserves=p["resources"].get("m9_reserves",{})
    check((domain_version in ("TW-domain-3","TW-domain-4","TW-domain-5") and isinstance(m9_reserves,dict)) or (domain_version not in ("TW-domain-3","TW-domain-4","TW-domain-5") and "m9_reserves" not in p["resources"]),"M9召唤储备仅限明确V3配置。")
    if domain_version in ("TW-domain-4","TW-domain-5"):
        from domain_gifts import validate_policy
        try:validate_policy(p["resources"].get("gift_policy"))
        except ValueError:errors.append("显式赠礼规则无效。")
    else:check("gift_policy" not in p["resources"],"旧领域不支持赠礼政策。")
    if domain_version=="TW-domain-5":
        check(isinstance(p["resources"].get("discipleship_policy"),dict),"缺少明确师徒规则配置。")
    else:check("discipleship_policy" not in p["resources"],"旧领域不支持师徒规则。")
    if isinstance(m9_reserves,dict):
        for loc,stock in m9_reserves.items():
            check(loc in locids and isinstance(stock,dict) and all(isinstance(k,str) and k!="tw_merit" and _integer(v) is not None for k,v in stock.items()),"M9储备地点或物资数量无效。")
    for rule in p["rules"]:
        if not isinstance(rule,dict):errors.append("规则必须是对象。");continue
        if rule.get("kind")=="domain_rule":
            check(set(rule)=={"kind","text","source_path","execution","definition"} and rule.get("execution")=="author_configured"
                  and isinstance(rule.get("definition"),dict) and rule.get("text")==rule["definition"].get("title"),"可执行规则须为明确作者结构化配置。")
        else:
            check(rule.get("execution") in ("not_implemented","preference_only","pending") and isinstance(rule.get("text"),str)
                  and "definition" not in rule,"来源描述不能声明为可执行规则。")
    if isinstance(_map(p["extensions"].get("original")).get("source_document"),dict) and not requires_event_replay(p) and (domain_reserves or m9_reserves or domain_version in ("TW-domain-4","TW-domain-5") or any(isinstance(r,dict) and r.get("kind")=="domain_rule" for r in p["rules"])):
        errors.append("自然语义提取原档不能自动生成可执行领域奖池或规则。")
    balances=p["resources"].get("balances")
    check(isinstance(balances,list),"货币余额必须列表。")
    if not isinstance(balances,list):balances=[]
    check(len(p["inventory"])<=MAX_ITEMS and len(balances)<=MAX_ITEMS,"资源条目超过上限。")
    for kind,rows in (("balance",balances),("item",p["inventory"])):
        seen=set()
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or not IDENT.fullmatch(row["id"]) or row["id"] in seen:
                errors.append("资源标识无效或重复。");continue
            seen.add(row["id"]);state=row.get("quantity_state");amt=row.get("quantity")
            check(state in QSTATES and ((state in ("known","last_reported") and _integer(amt) is not None) or (state in ("unknown","conflict") and amt is None)),"资源数量必须区分已知、未知与最后报告。")
            check(row.get("owner")=="a" or row.get("owner") in ids,"资源所有者无效。")
            check(_str(row.get("label"),160) is not None,"资源标签无效。")
            if kind=="item":
                reserved=row.get("reserved_quantity")
                check(reserved is None or _integer(reserved)is not None,"预留物资数量无效。")
                if amt is not None and reserved is not None:check(reserved<=amt,"预留物资超过存量。")
    balance_ids={r["id"] for r in balances if isinstance(r,dict) and isinstance(r.get("id"),str)}
    systemids=set()
    for row in p["systems"]:
        if not isinstance(row,dict) or not isinstance(row.get("id"),str) or not IDENT.fullmatch(row["id"]) or row["id"] in systemids:
            errors.append("系统标识无效。");continue
        systemids.add(row["id"])
        check(type(row.get("enabled"))is bool and row.get("owner")=="a","系统绑定或开关字段无效。")
        check(row.get("currency_id") is None or row.get("currency_id") in balance_ids,"系统货币绑定无效。")
    entries=history.get("entries")
    check(isinstance(entries,list) and len(entries)<=MAX_HISTORY,"历史列表超过上限或无效。")
    if isinstance(entries,list):
        hid=set()
        for r in entries:
            if not isinstance(r,dict) or not isinstance(r.get("id"),str) or not IDENT.fullmatch(r["id"]) or r["id"] in hid:
                errors.append("历史条目标识无效。");continue
            hid.add(r["id"])
            check(r.get("kind") in HIST_KINDS,"历史类型必须明确原文/摘要/缺失/未知。")
            check(r.get("chapter") is None or _integer(r.get("chapter"))is not None,"历史章节号无效。")
            check(r.get("text") is None or isinstance(r["text"],str),"历史正文格式无效。")
            if r.get("kind") in ("original","summary_only"):check(bool(_str(r.get("text"),MAX_RAW_WORLD)),"有内容的历史条目缺原始正文/摘要。")
            if r.get("kind")=="missing":check(r.get("text") is None,"缺失章节不得填入猜测文本。")
            known=r.get("known_to",[])
            check(isinstance(known,list) and all(isinstance(x,str) and x in ids for x in known) and len(known)==len(set(known)),"历史知情范围无效。")
    for r in p["pending_events"]:
        check(isinstance(r,dict) and r.get("kind") in ("pending_choice","open_thread","pending_event") and r.get("status")=="pending_not_executed"
              and _str(r.get("text"),4000),"待选或待处理事件不能声明为已执行。")
    for loc in p["locations"]:
        if isinstance(loc,dict) and isinstance(loc.get("routes",[]),list):
            for route in loc.get("routes",[]):
                check(isinstance(route,dict) and isinstance(route.get("to"),str) and route["to"] in locids
                      and type(route.get("minutes"))is int and 1<=route["minutes"]<=MAX_INT,"可达路线须明确目标和实际分钟，不能猜测。")
    try:_source_integrity(p)
    except PortableError as exc:errors.append(str(exc))
    warnings=[]
    for x in _list(p["extensions"].get("unresolved")):
        if isinstance(x,dict) and isinstance(x.get("message"),str):warnings.append(x["message"][:180])
    return {"ok":not errors,"errors":errors,"warnings":warnings}


def validate(p):
    try:return _validate(p)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return {"ok":False,"errors":["规范档案字段类型或引用不合法。"],"warnings":[]}


def _field(label,value,scope="private"):
    t=type(value)
    kind="boolean" if t is bool else "integer" if t is int else "number" if t is float else "text" if t is str or value is None else "json"
    return {"label":label,"type":kind,"value":deepcopy(value),"scope":scope}


def domain_seed(p):
    """Typed, separate domain ledger initial conditions. No legacy tw_merit,
    no guessed quantities, and no executable rule inferred from story prose."""
    report=validate(p);need(report["ok"],"invalid_portable","领域账本不能从不一致档案初始化。")
    attrs={}
    for k,v in _map(p["player"].get("attributes")).items():
        key=k if IDENT.fullmatch(k) else _id("attr",k)
        attrs[key]=_field(k,v)
    for sys in p["systems"]:
        for k,v in _map(sys.get("attributes")).items():
            key="system_"+k if IDENT.fullmatch(k) and len(k)<=65 else _id("system_attr",k)
            attrs[key]=_field(k,v)
    balances={x["id"]:{"label":x["label"],"amount":x["quantity"] if x["quantity_state"]=="known" else None}
              for x in p["resources"]["balances"] if x["owner"]=="a"}
    inventory={x["id"]:{"label":x["label"],"amount":x["quantity"] if x["quantity_state"]=="known" else None}
               for x in p["inventory"] if x["owner"]=="a"}
    for x in p["inventory"]:
        if x["owner"]=="a" and (x.get("reserved_quantity") is not None or x.get("reserved_flag") is not None):
            attrs[_id("reserved",x["id"])]=_field(x["label"]+"预留",x.get("reserved_quantity") if x.get("reserved_quantity") is not None else x.get("reserved_flag"))
    entities={}
    for char in p["characters"]:
        # Domain entities remain owner-private by default; no accidental NPC
        # psychology exposure. Runtime own NPC profile is separately scoped.
        own={"role":_field("身份",char.get("role"))}
        for k,v in _map(char.get("attributes")).items():
            key=k if IDENT.fullmatch(k) else _id("attr",k)
            own[key]=_field(k,v)
        entities[char["id"]]={"label":char["name"],"kind":"character","attributes":own}
    for org in p["organizations"]:
        data={"declared_member_count":_field("来源组织人数统计",org.get("declared_member_count")),
              "registered_members":_field("具名成员",org.get("registered_members",[])),
              "declared_counts":_field("人数分项",org.get("declared_counts",{}))}
        for k,v in _map(org.get("attributes")).items():
            key=k if IDENT.fullmatch(k) else _id("attr",k);data[key]=_field(k,v)
        entities[org["id"]]={"label":org["name"],"kind":"organization","attributes":data}
    cfg=p["resources"];version=cfg.get("domain_version","TW-domain-1")
    machine=[deepcopy(r["definition"]) for r in p["rules"] if r.get("kind")=="domain_rule" and r.get("execution")=="author_configured"]
    # Source prose never enters rule execution. Concrete author-configured
    # machine definitions are strictly checked by domain_ledger at preview
    # and again before the actual root write.
    seed={"schema":version,"owner":"a","attributes":attrs,"balances":balances,"inventory":inventory,"entities":entities,"rules":machine}
    if version in ("TW-domain-2","TW-domain-3","TW-domain-4","TW-domain-5"):seed["reserves"]=deepcopy(cfg.get("domain_reserves",{}))
    if version in ("TW-domain-4","TW-domain-5"):seed["gift_policy"]=deepcopy(cfg["gift_policy"])
    if version=="TW-domain-5":seed["discipleship_policy"]=deepcopy(cfg["discipleship_policy"])
    return seed


def _hist_counts(p):
    h=p["historical_archive"];cnt=Counter(x["kind"] for x in h["entries"])
    return {"original":cnt["original"],"summary_only":cnt["summary_only"],
            "missing":cnt["missing"] if cnt["missing"] or h.get("coverage")=="complete" else None,
            "unknown":cnt["unknown"]}


def history_page(portable,offset=0,limit=20):
    r=validate(portable);need(r["ok"],"invalid_portable","世界档案尚未通过验证。")
    need(type(offset)is int and offset>=0 and type(limit)is int and 1<=limit<=50,"invalid_page","历史分页参数无效。")
    archive=portable["historical_archive"];items=archive["entries"]
    return {"kind":archive.get("kind","unknown"),"total":len(items),"offset":offset,"items":deepcopy(items[offset:offset+limit]),
            "next_offset":offset+limit if offset+limit<len(items) else None,"counts":_hist_counts(portable)}


def _profile(row):
    """Actor's own known fields only. No raw-world, all-NPC or secret source."""
    own=_map(row.get("attributes"));role=row.get("role") or "身份待确认"
    prof={"name":row["name"],"occupation":role,"aspirations":[]}
    for a in ("goal","goals","aspirations","long_term_goal"):
        values=[own[a]] if isinstance(own.get(a),str) else _list(own.get(a))
        for v in values:
            if _str(v,500) and v not in prof["aspirations"]:prof["aspirations"].append(v)
    history=own.get("history")
    if isinstance(history,str) and _str(history,4000):prof["background"]={"personal":history}
    facts={"name":{"value":row["name"],"origin":"user"}}
    if row.get("role"):facts["identity"]={"value":row["role"],"origin":"user"}
    if type(own.get("age"))is int and 0<=own["age"]<=2000:facts["age"]={"value":own["age"],"origin":"user"}
    if _str(own.get("gender"),20):facts["gender"]={"value":own["gender"],"origin":"user"}
    if _str(history,600):facts["background"]={"value":history,"origin":"user"}
    prof["creation_details"]=facts
    known={}
    # Scalar own-world attribute information is descriptive, not a new
    # engine action permission. Don't include unknown nested data.
    for k in ("realm","root","physique","aptitude","body_strength","soul_strength","fortune","cultivation","goal","relationship","current_dialogue"):
        v=own.get(k)
        if isinstance(v,str) and _str(v,500):known[k]=v
    if known:prof["portable_self_facts"]=known
    return prof


def _genre(p):
    world=p["world"];template=p["metadata"].get("genre")
    if template in ("urban","cultivation","future"):return template
    if isinstance(world.get("realms"),list) and world["realms"]:return "cultivation"
    if isinstance(world.get("technology"),dict):return "future"
    return "urban"


def _make_manifest(p):
    from engine import genesis
    player=p["player"];current=p["current_state"];meta=p["metadata"];title=meta.get("title")
    need(_str(title,160) and _str(player.get("name"),160) and isinstance(player.get("location_id"),str),
         "missing_required","必须提供档案标题、玩家姓名与明确当前地点，才能迁移为可运行世界。")
    need(_str(title,80) is not None,"title_limit","实际M9存档标题最大80字；原始长标题未删除，请先明确短标题。")
    blockers=[x for x in _list(p["extensions"].get("unresolved")) if isinstance(x,dict) and x.get("severity")=="blocking"]
    need(not blockers,"unresolved_required","当前档案还有必须确认的事实冲突，不能自动创建。")
    actors={"a":_profile(player)}
    positions={"a":player["location_id"]}
    places={loc["id"]:{"label":loc["label"]} for loc in p["locations"]}
    edges=[]
    for loc in p["locations"]:
        for r in loc.get("routes",[]):
            if r["to"]!=loc["id"]:edges.append({"from":loc["id"],"to":r["to"],"minutes":r["minutes"]})
    for row in p["characters"]:
        aid=row["id"];actors[aid]=_profile(row)
        loc=row.get("location_id")
        if loc is None:
            # INTERNAL private scheduling placeholder, never geographic fact
            # or route. Distinct per actor so no unobserved social contact.
            loc="unlocated_"+aid
            if len(loc)>80:loc=_id("unlocated",aid)
            need(loc not in places,"location_conflict","地点标识与内部位置隔离发生冲突。")
            places[loc]={"label":"位置待确认","description":"仅内核隔离占位；不是已知真实地点或可达路径。","portable_unlocated":True}
        positions[aid]=loc
    ws={"places":places,"edges":edges,"positions":positions,"items":{},"accounts":dict.fromkeys(actors,0),"organizations":{}}
    # Story wealth lives exclusively in the imported domain ledger. Empty
    # generic M9 ledgers are not claims of zero spirit stones or food.
    civ={"cash":dict.fromkeys(actors,0),"inventories":{a:{} for a in actors},"stocks":{},"reserves":{},"regeneration":{},
         "knowledge":{},"recipes":{},"experiments":{},"jobs":{},"relations":{},"groups":{}}
    if p["resources"].get("domain_version") in ("TW-domain-3","TW-domain-4","TW-domain-5"):civ["reserves"]=deepcopy(p["resources"].get("m9_reserves",{}))
    for r in p["relationships"]:
        metrics=r.get("metrics")
        if isinstance(metrics,dict) and set(metrics)=={"trust","affinity","interactions"} and all(type(metrics[k]) in (int,float) and math.isfinite(metrics[k]) and 0<=metrics[k]<=1 for k in ("trust","affinity")) and _integer(metrics["interactions"]) is not None:
            civ["relations"].setdefault(r["from"],{})[r["to"]]=deepcopy(metrics)
    scenario={"actors":actors,"resources":{},"world_state":ws,"civilization":civ}
    archives=[];queue=[]
    # Retain full chapters only in the portable historical archive.
    # M9 history is a bounded *source anchor*, not simulated replay. Only a
    # few explicitly short, acknowledged summaries may enter personal
    # memory. Unscoped archival prose never goes into a model packet.
    current_chapter=current.get("chapter")
    short=[h for h in p["historical_archive"]["entries"] if h["kind"]=="summary_only"
           and isinstance(h.get("text"),str) and 0<len(h["text"])<=280
           and (type(h.get("chapter"))is not int or type(current_chapter)is not int or h["chapter"]<=current_chapter)]
    for h in short[-12:]:
        known=[a for a in h.get("known_to",[]) if a in actors]
        archives.append({"id":h["id"],"time":0,"text":h["text"],"known_to":known,"origin":"user","status":"confirmed"})
    per_actor={}
    for h in archives[-8:]:
        for a in h["known_to"]:
            if per_actor.get(a,0)>=2:continue
            per_actor[a]=per_actor.get(a,0)+1
            queue.append({"actor":a,"time":0,"text":"开局前我已知的历史："+h["text"],"origin":"user","status":"confirmed","source_id":h["id"]})
    # Explicitly current dialogue is the only personal conversation copied
    # into the active scene. Other NPCs' histories stay their own profiles.
    loc=places[player["location_id"]]["label"];opening=f"继续已保存的当前故事节点：{loc}。"
    if current.get("date"):opening=f"{current['date']}，"+opening
    if type(current.get("chapter"))is int:opening=f"第{current['chapter']}章 · "+opening
    for row in p["characters"]:
        if row["id"] in current.get("scene_actor_ids",[]) and row.get("position_status") in ("reported","dialogue_scene"):
            speech=_str(_map(row.get("attributes")).get("current_dialogue"),1000)
            if speech:
                opening+=row["name"]+"当前对话：「"+speech+"」"
                queue.append({"actor":"a","time":0,"text":row["name"]+"先前在当前场景说：「"+speech+"」","origin":"user","status":"confirmed"})
    opening+="等待玩家明确选择；未执行存档中的任何待选行动。"
    # Original structured source and canonical digest retained. No executable
    # instructions, media bytes or unreviewed model output are introduced.
    original=p["extensions"].get("original",p)
    source_text=p["extensions"].get("original_text") if isinstance(p["extensions"].get("original_text"),str) else canonical(original)
    need(len(source_text)<=MAX_RAW_WORLD,"size_limit","档案原文超过单世界安全初始化上限；请保留源文件并拆分原文。")
    g=_genre(p)
    family="东方仙侠" if g=="cultivation" else "科幻" if g=="future" else "自定义"
    subtype="宗门收徒" if g=="cultivation" and p["organizations"] else "凡人修仙" if g=="cultivation" else "人工智能" if g=="future" else "导入世界设定"
    # WGS-native hard rules remain the supported M9 set. Narrative source
    # conditions that lack domain executable rules are pending, never enforced.
    constraints={k:[] for k in genesis.CLASSES}
    for code,label in (("private_actor","人物私有信息不能自动公开"),("causal_single_writer","仅内核提交事件"),("finite_material","资源来源必须记账"),("spatial_access","实际空间可达性")):
        constraints["hard_rules"].append({"code":code,"text":label,"origin":"kernel","status":"enforced"})
    for r in p["rules"]:
        if isinstance(r,dict) and r.get("kind")=="narrative_preference" and isinstance(r.get("text"),str):
            constraints["creative_tendencies"].append({"text":r["text"],"origin":"user","status":"preference"})
    constraints["initial_facts"].append({"text":"继续来源档案最新确认节点；原历史为来源档案，不伪造成新内核事件。","origin":"user","status":"confirmed"})
    assumptions=["未提供精确位置的人物分别隔离在内核待确认位置；无真实地理路径、同场关系或移动权限。","原档未列出的内核普通现金/食物/水/资源池为空；不表示剧情资产为零。剧情货币及库存由独立领域账本保存。","未提供的内核行为数值使用中性运行基线，不视为原始人物性格/忠诚/能力数据。","旧历史摘要和当前待选项不作为已执行内核行动；不补造原文或人物。"]
    pending=["原档描述的修仙境界、功法、商城、招募等领域机制未经明确结构化可执行规则确认时只作为资料；不自动执行。"]
    manifest={"schema":genesis.VERSION,"title":title,"genre":g,"opening_mode":"existing" if archives else "specified",
              "source":{"text":source_text,"format":"json","sha256":sha(source_text),"origin":"user"},
              "status":"draft","time_origin":current.get("date") or "待确认","assumptions":assumptions,"constraints":constraints,
              "scenario":scenario,"scenario_origin":"user","initial_events":queue,"historical_archive":archives,
              "relations":civ["relations"],"opening":{"text":opening,"origin":"user","status":"confirmed"},
              "narrative":{"perspective":"third_limited","focus_actor":"a","tone":"继续来源档案，不编造未执行事实","chapter_event_limit":20},
              "pending":pending}
    # The native legacy system stays disabled. Portable systems and domain
    # balances will be rendered by the domain adapter, not the old 12-pool.
    manifest["textworld"]={"schema":"textworld.genesis/1","family":family,"subgenre":subtype,"template":g if family!="自定义" else "general","actor":"a",
        "entry":"原住民","resolved_entry":"原住民","entry_note":"从外部已存档节点继续，不使用随机开篇。",
        "difficulty":"普通","difficulty_effect":"来源状态优先；领域规则未提供的数值保留未知。",
        "tags":[],"system":{"enabled":False,"owner":"a","station":player["location_id"]},
        "random_seed":0,"character_fields":{},"source_sha256":manifest["source"]["sha256"],
        "genre_pending":"外部存档迁移，原始资料和独立领域账本保留；未经验证的机制不执行。",
        "provenance":{k:"user" for k in ("family","subgenre","title","entry","difficulty","system","tags")}}
    from genesis_system.adapter import validate as validate_m9
    result=validate_m9(manifest)
    need(result["ok"],"m9_validation","M9 迁移候选未通过一致性校验："+"；".join(result["errors"])[:300])
    return manifest,result["warnings"]


def compile(portable):
    """Compile/validate a fresh M9 plan without writing a save.
    Caller MUST retain the exact plan on the server and request confirmation."""
    result=validate(portable);need(result["ok"],"invalid_portable","规范档案尚未通过校验。")
    need(not requires_event_replay(portable),"requires_runtime_replay","此运行快照含已结算领域凭证，须完整原生事件重演；不能重建根后再次发放。")
    from .archive import verify_embedded
    verify_embedded(portable)
    from .natural_import import verify_natural_archive
    try:verify_natural_archive(portable)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):raise PortableError("natural_source_integrity","自然语义档案的来源章节与原始文本不一致。") from None
    manifest,warnings=_make_manifest(portable)
    seed=domain_seed(portable)
    # Domain validator exists in integrated V029; when absent the standalone
    # parser/compiler still produces the explicit typed candidate (actual
    # initialize below refuses to attach without domain validation).
    try:
        import domain_ledger
    except ImportError:raise PortableError("domain_not_ready","领域账本验证模块未安装，不能确认迁移。") from None
    try:domain_ledger.initialize(seed)
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):raise PortableError("domain_validation","领域初始快照超出安全边界或数值类型无效，未创建世界。") from None
    p=deepcopy(portable);source=p["metadata"]["source"]
    extension={"schema":ROOT_SCHEMA,"portable":p,"portable_sha256":digest(p),
               "source_digest":source["source_digest"],"domain_seed":seed}
    return {"schema":PLAN_SCHEMA,"portable_sha256":extension["portable_sha256"],"manifest":manifest,
            "extension":extension,"requires_confirmation":True,"warnings":list(warnings),
            "plan_sha256":digest({"manifest":manifest,"extension":extension})}


def _preview_info(p,parsed):
    current=p["current_state"];player=p["player"];history=p["historical_archive"];counts=_hist_counts(p)
    member_counts=[o["declared_member_count"] for o in p["organizations"] if o.get("declared_member_count") is not None]
    declared=member_counts[0] if len(member_counts)==1 else None
    people=[{"name":r["name"],"role":r.get("role")} for r in p["characters"][:8]]
    return {"source_type":parsed["source_type"],"source_format":parsed["source_format"],"source_digest":parsed["source_digest"],
        "title":p["metadata"].get("title"),"player_name":player.get("name"),"major_people":people,
        "current":{k:current.get(k) for k in ("chapter","chapter_title","date","location","mode")},
        "actor_count":1+len(p["characters"]),"named_npc_count":len(p["characters"]),"declared_member_count":declared,
        "history_count":len(history["entries"]),"history_kind":history.get("kind"),"history_counts":counts,
        "pending_choice_count":sum(e["kind"]=="pending_choice" for e in p["pending_events"]),
        "known_inventory_count":sum(x["quantity_state"]=="known" for x in p["inventory"]),
        "unknown_inventory_count":sum(x["quantity_state"]!="known" for x in p["inventory"]),
        "unresolved_count":len(_list(p["extensions"].get("unresolved"))),
        "warnings":validate(p)["warnings"],"requires_confirmation":True,"uses_model":False}


def preview(content,format_hint="auto"):
    """Author-visible safe preview without source contents or a save ID.
    External/portable: actual local parse, normalize and validate M9 plan.
    Natural text and native inputs must not impersonate a valid migration."""
    parsed=parse(content,format_hint)
    base={"source_type":parsed["source_type"],"source_format":parsed["source_format"],"source_digest":parsed["source_digest"],
          "title":None,"player_name":None,"major_people":[],"current":{},"actor_count":None,"named_npc_count":None,
          "declared_member_count":None,"history_count":None,"history_kind":"unknown",
          "history_counts":{"original":None,"summary_only":None,"missing":None,"unknown":None},
          "pending_choice_count":None,"known_inventory_count":None,"unknown_inventory_count":None,
          "unresolved_count":None,"requires_confirmation":True,"can_confirm":False,"uses_model":False}
    stages=[{"id":"read","status":"done"},{"id":"parse","status":"done"}]
    if parsed["source_type"]=="native":
        return {**base,"requires_native_validation":True,"requires_input":False,
                "warnings":["这是 TextWorld 原生备份，必须使用原生哈希与事件重放验证，不可转为外部迁移。"],
                "stages":stages+[{"id":"migrate","status":"not_applicable"},{"id":"validate","status":"blocked"}]}
    if parsed["source_type"]=="natural":
        return {**base,"requires_input":True,"missing_fields":["档案标题","玩家姓名与身份","当前日期和地点","已知人物与归属","已知库存/货币","已发生历史与未执行选项"],
                "warnings":["文字全文已读取，无法仅从自然语言可靠确定最新世界状态。请提供结构化事实或另行明确授权 AI 整理；本次没有模型调用，也没有创建世界。"],
                "stages":stages+[{"id":"migrate","status":"blocked"},{"id":"validate","status":"blocked"}]}
    p=normalize(parsed);dto=_preview_info(p,parsed);stages.append({"id":"migrate","status":"done"})
    try:
        plan=compile(p)
    except PortableError as e:
        return {**dto,"can_confirm":False,"requires_input":True,"error_code":e.code,"missing_fields":[x["message"] for x in _list(p["extensions"].get("unresolved")) if isinstance(x,dict) and x.get("severity")=="blocking"],
                "warnings":dto["warnings"]+[str(e)],"stages":stages+[{"id":"validate","status":"blocked"}]}
    return {**dto,"can_confirm":True,"requires_input":False,"plan_sha256":plan["plan_sha256"],
            "stages":stages+[{"id":"validate","status":"done"}]}


def verify_root_extension(extension):
    """Represents actual source facts, not a maker-authentication claim.
    Domain seed is deterministic from normalized portable source."""
    need(isinstance(extension,dict) and set(extension)=={"schema","portable","portable_sha256","source_digest","domain_seed"}
        and extension.get("schema")==ROOT_SCHEMA,"invalid_root_extension","迁移根扩展无效。")
    p=extension["portable"];v=validate(p)
    need(v["ok"] and extension["portable_sha256"]==digest(p),"source_integrity","迁移规范档案或哈希不一致。")
    ext=p["extensions"];meta=p["metadata"]
    if ext.get("original_kind")=="external_json" and meta.get("provenance")=="user_imported":
        fresh=_legacy(parse(ext["original_text"],"json"))
        # Original merge only adds actual verified history; it never changes
        # actor identity, balances, rule descriptions or the current node.
        fields=TOP-{"metadata","historical_archive","extensions","resources"}
        prior_resources={**p["resources"]};prior_resources.setdefault("domain_version","TW-domain-1");prior_resources.setdefault("domain_reserves",{})
        need(all(p[k]==fresh[k] for k in fields) and prior_resources==fresh["resources"],"source_integrity","迁移字段与明确原始外部快照不同。")
        old=fresh["historical_archive"]["entries"]
        retained=[h for h in p["historical_archive"]["entries"] if str(h.get("source_path","")).startswith("/history/")]
        need(old==retained,"source_integrity","原有历史摘要已被篡改。")
    need(extension["source_digest"]==p["metadata"]["source"]["source_digest"],"source_integrity","迁移来源哈希不一致。")
    need(extension["domain_seed"]==domain_seed(p),"source_integrity","领域初始账本与来源规范化结果不一致。")
    from .archive import verify_embedded
    verify_embedded(p)
    from .natural_import import verify_natural_archive
    try:verify_natural_archive(p)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):raise PortableError("natural_source_integrity","自然语义档案的来源章节与原始文本不一致。") from None
    return True


def initial_revision(portable):
    """Deterministic initial schedule boundary. Read only the bounded source
    scopes/current dialogue; do not recompile a large chapter archive."""
    ar=portable["historical_archive"]["entries"]
    current_chapter=portable["current_state"].get("chapter")
    recent=[h for h in ar if h.get("kind")=="summary_only" and isinstance(h.get("text"),str) and 0<len(h["text"])<=280
            and (type(h.get("chapter"))is not int or type(current_chapter)is not int or h["chapter"]<=current_chapter)][-8:]
    ids={"a",*(r["id"] for r in portable["characters"])};per_actor={};count=1
    for h in recent:
        for a in h.get("known_to",[]):
            if a in ids and per_actor.get(a,0)<2:per_actor[a]=per_actor.get(a,0)+1;count+=1
    for row in portable["characters"]:
        if row["id"] in portable["current_state"].get("scene_actor_ids",[]) and row.get("position_status") in ("reported","dialogue_scene") and _str(_map(row.get("attributes")).get("current_dialogue"),1000):
            count+=1
    return count


def validate_portable_root(root):
    """For verified native backup replay. Reconstruct the legal initial
    scenario from portable facts and compare *actual* original root fields,
    not just a supplied digest. Original native roots without extension
    should be handled by the existing native validator, not this function."""
    need(isinstance(root,dict) and root.get("kind")=="root" and isinstance(root.get("textworld_genesis"),dict)
         and "portable_world" in root["textworld_genesis"],"invalid_root_extension","没有有效迁移根扩展。")
    meta=root["textworld_genesis"];ext=meta["portable_world"];verify_root_extension(ext)
    plan=compile(ext["portable"]);m=plan["manifest"];sc=m["scenario"]
    from engine import world,civilization
    expected_world=world.initialize(sc["world_state"],sc["actors"])
    expected_civ=civilization.initialize(sc["civilization"],sc["actors"],expected_world)
    need(root.get("actors")==sc["actors"] and root.get("resources")==sc["resources"] and root.get("secret") is None
         and root.get("world")==expected_world and root.get("civilization")==expected_civ,
         "root_mismatch","实际迁移根的人物、位置或普通账本与规范快照不一致。")
    for key in ("textworld","title","source","constraints","pending","assumptions","opening","historical_archive","time_origin","scenario_origin"):
        need(meta.get(key)==m[key],"root_mismatch","迁移根元数据与经过验证的规范快照不同。")
    import domain_ledger
    seed=domain_ledger.seed_at(root)
    need(seed==ext["domain_seed"],"root_mismatch","领域账本根或其绑定不一致。")
    domain_ledger.initialize(seed)
    return True


def initialize(world,plan,*,confirmed=False):
    """Explicit fresh-save initialization, in actual Kernel.init transaction.

    Existing SQLite streams are never edited or bypassed. Mobile integration
    should allocate a new stage file, fsync/rename after verify, and retain
    the exact server-side plan token. No paid provider is invoked.
    """
    need(confirmed is True,"confirmation_required","须明确确认迁移预览，未创建存档。")
    need(isinstance(plan,dict) and plan.get("schema")==PLAN_SCHEMA and plan.get("requires_confirmation") is True,"invalid_plan","迁移计划无效或过期。")
    ext=plan.get("extension");verify_root_extension(ext)
    again=compile(ext["portable"])
    need(plan.get("plan_sha256")==again["plan_sha256"] and plan.get("manifest")==again["manifest"] and ext==again["extension"],
         "plan_changed","迁移候选已改变，请重新预览和确认。")
    try:import domain_ledger
    except ImportError:raise PortableError("domain_not_ready","领域账本验证模块尚未安装，未创建存档。") from None
    from engine import genesis
    from engine.acwk import Kernel
    m=again["manifest"];sc,queue=genesis.compile_manifest(m,True)
    metadata={k:deepcopy(m[k]) for k in ("textworld","title","source","constraints","pending","assumptions","opening","historical_archive","time_origin","scenario_origin")}
    metadata["portable_world"]=deepcopy(ext)
    metadata["portable_world"].pop("domain_seed",None)
    kernel=world.kernel if hasattr(world,"kernel") else world
    class RootPort:
        db=kernel.db;records=staticmethod(kernel.records)
        def append(self,root):
            need(root.get("kind")=="root","invalid_plan","只允许在新根事务中写迁移快照。")
            root["textworld_genesis"]=deepcopy(metadata)
            # Domain validator is explicitly invoked. It must store one
            # canonical seed under this same root extension, not duplicate
            # old native merit inventory.
            attached=domain_ledger.attach_root(root,deepcopy(ext["domain_seed"]))
            if isinstance(attached,dict) and attached.get("kind")=="root":root=attached
            verify_root_extension(root["textworld_genesis"]["portable_world"])
            kernel.append(root)
            for i,event in enumerate(queue,1):kernel.append({"kind":"schedule","id":"e"+str(i),**event})
    # Exact Kernel.init validation/reducer and single initial transaction.
    Kernel.init(RootPort(),**sc)
    kernel.verify()
    return {"actor":"a","revision":len(kernel.records()),"title":m["title"],
            "source_digest":ext["source_digest"],"portable_sha256":ext["portable_sha256"],"warnings":again["warnings"]}


def parse_portable(content,archive=None,format_hint="auto"):
    """Convenience wrapper for external/portable structured migration."""
    p=normalize(parse(content,format_hint))
    if archive is not None:
        from .archive import merge_archive
        p=merge_archive(p,archive)
    return p


def preview_portable(portable):
    """Preview an already normalized object, without reserializing private
    source material into a public DTO or a model context."""
    report=validate(portable);need(report["ok"],"invalid_portable","规范档案无效。")
    source=portable["metadata"]["source"]
    dto=_preview_info(portable,{"source_type":"portable","source_format":source["format"],"source_digest":source["source_digest"]})
    stages=[{"id":"read","status":"done"},{"id":"parse","status":"done"},{"id":"migrate","status":"done"}]
    try:plan=compile(portable)
    except PortableError as e:
        return {**dto,"can_confirm":False,"requires_input":True,"error_code":e.code,
                "warnings":dto["warnings"]+[str(e)],"stages":stages+[{"id":"validate","status":"blocked"}]}
    return {**dto,"can_confirm":True,"requires_input":False,"plan_sha256":plan["plan_sha256"],
            "stages":stages+[{"id":"validate","status":"done"}]}


def initialize_portable(world,portable,confirmed=False):
    return initialize(world,compile(portable),confirmed=confirmed)
