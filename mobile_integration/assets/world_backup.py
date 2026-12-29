"""Portable, offline single-world M9 backup.

Only the immutable world stream and the local mode are exported. The backup is
plain JSON (not a SQLite database or executable archive), with a canonical
hash envelope and an event chain. Hashes detect corruption, not authenticity:
a party able to construct a fully self-consistent world can reseal it.
"""
import hashlib
import hmac
import json
import math
import os
import re
import sqlite3
import tempfile
import uuid
from pathlib import Path

from engine import civilization, genesis
from engine.acwk import Kernel, dump
from genesis_system.adapter import VERSION as GENESIS_VERSION, system_command
from lite import MODES, validate as validate_reply
from save_publish import seal_sqlite, publish_new, PublishError

FORMAT = 'textworld.world.backup'
VERSION = 1
ENGINE = 'M9-kernel-v4.1'
MAX_BYTES = 16 * 1024 * 1024
MAX_EVENTS = 512
MAX_DEPTH = 40
MAX_TIME = 10**9
_ID = re.compile(r'[a-f0-9]{32}\Z')
_HASH = re.compile(r'[a-f0-9]{64}\Z')
_ASSET_ID = re.compile(r'[A-Za-z0-9_.\-]{1,80}\Z')
_META_KEYS = {'daily_life', 'textworld', 'title', 'source', 'constraints', 'pending', 'assumptions',
              'opening', 'historical_archive', 'time_origin', 'scenario_origin',
              'world_context', 'relation_evidence', 'model_initialization', 'portable_world'}
_META_REQUIRED = _META_KEYS - {'daily_life', 'world_context', 'relation_evidence', 'model_initialization', 'portable_world'}
_CFG_KEYS = {'schema', 'family', 'subgenre', 'template', 'actor', 'entry', 'resolved_entry',
             'entry_note', 'difficulty', 'difficulty_effect', 'tags', 'system', 'random_seed',
             'character_fields', 'source_sha256', 'genre_pending', 'provenance'}
_SYSTEM_LEGACY_KEYS = {'enabled','owner','station'}
_SYSTEM_V2_KEYS = _SYSTEM_LEGACY_KEYS | {'generation','quest_profile','quest_group'}
_MODEL_KEYS = {'schema', 'status', 'response_sha256', 'proposal_sha256'}
_ENVELOPE = {'format', 'version', 'engine', 'genesis_schema', 'mode',
             'revision', 'events', 'chain_sha256', 'sha256'}


class BackupError(ValueError):
    pass


def need(ok, msg):
    if not ok:
        raise BackupError(msg)


def _digest(data):
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def _hash_ok(value, expected):
    return isinstance(value, str) and _HASH.fullmatch(value) is not None and hmac.compare_digest(value, expected)


def _unique(pairs):
    out = {}
    for key, value in pairs:
        need(key not in out, '备份含重复 JSON 字段')
        out[key] = value
    return out


def _bad_constant(_):
    raise BackupError('备份含非有限数值')


def _number(s):
    # Bounding giant integer literals before conversion avoids excessive CPU.
    need(len(s.lstrip('-')) <= 19, '备份整数超出支持范围')
    n = int(s)
    need(abs(n) <= 2**63 - 1, '备份整数超出支持范围')
    return n


def _shape(root):
    stack = [(root, 0)]
    while stack:
        obj, depth = stack.pop()
        need(depth <= MAX_DEPTH, '备份结构过深')
        if isinstance(obj, dict):
            need(len(obj) <= 3000, '备份对象过大')
            stack.extend((value, depth + 1) for value in obj.values())
        elif isinstance(obj, list):
            need(len(obj) <= 10000, '备份列表过大')
            stack.extend((value, depth + 1) for value in obj)
        elif type(obj) is float:
            need(math.isfinite(obj), '备份含非有限数值')
        elif type(obj) is int:
            need(abs(obj) <= 2**63 - 1, '备份整数超出支持范围')


def _load(raw):
    try:
        if isinstance(raw, str):
            need(len(raw) <= MAX_BYTES, '备份超过16 MiB限制')
            raw = raw.encode('utf-8', errors='strict')
        need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, '备份为空或超过16 MiB限制')
        result = json.loads(raw.decode('utf-8', errors='strict'), object_pairs_hook=_unique,
                            parse_constant=_bad_constant, parse_int=_number)
        _shape(result)
        # Reject escaped lone surrogate code points even though json.loads accepts them.
        dump(result).encode('utf-8', errors='strict')
        return result
    except BackupError:
        raise
    except (UnicodeError, ValueError, TypeError, OverflowError, RecursionError):
        raise BackupError('不是有效的 UTF-8 世界备份 JSON') from None


def _equal(expected, actual):
    """Exact discrete data; tolerate only libm-scale float rounding across ABIs.

    The original validated event is persisted, never the locally rounded value.
    """
    if type(expected) is not type(actual):
        return False
    if isinstance(expected, dict):
        return expected.keys() == actual.keys() and all(_equal(expected[k], actual[k]) for k in expected)
    if isinstance(expected, list):
        return len(expected) == len(actual) and all(_equal(a, b) for a, b in zip(expected, actual))
    if type(expected) is float:
        return math.isclose(expected, actual, rel_tol=1e-13, abs_tol=1e-14)
    return expected == actual


def _system_metadata(root, cfg):
    """Two exact system generations, not a permissive schema relaxation.

    Old three-field root bindings must remain byte-for-byte unchanged, and
    use the legacy claim/exchange implementation during replay. A new root
    encodes only the program-owned, immutable generation-2 quest selection.
    """
    sy = cfg['system']
    need(isinstance(sy, dict) and set(sy) in (_SYSTEM_LEGACY_KEYS,_SYSTEM_V2_KEYS)
         and type(sy['enabled']) is bool and sy['owner'] == cfg['actor']
         and sy['station'] == root['world']['positions'][cfg['actor']],
         '世界系统绑定不一致')
    if set(sy) == _SYSTEM_LEGACY_KEYS:
        return
    need(sy['enabled'] is True and type(sy['generation']) is int and sy['generation'] == 2
         and sy['quest_profile'] in ('common','sect_founder'), '世界系统代际或主线类型无效')
    from genesis_system.system_quests import sect_title
    profile, group = sy['quest_profile'], sy['quest_group']
    founder = sect_title(cfg, root)
    need((profile == 'sect_founder') == founder, '世界主线与初始身份不一致')
    if profile == 'common':
        need(group is None, '通用主线不得绑定私有宗门')
    else:
        need(isinstance(group,str) and _ASSET_ID.fullmatch(group), '宗门主线绑定无效')
        groups = root['civilization']['groups']
        candidates = [gid for gid,g in groups.items() if g.get('founder') == sy['owner']
                      and g.get('place') == sy['station'] and g.get('type') == 'religious']
        need(candidates == [group] and groups[group].get('members',{}).get(sy['owner']) == 'founder',
             '宗门主线必须绑定玩家拥有的唯一初始宗门')



def _metadata(root, *, exporting=False):
    m = root.get('textworld_genesis')
    need(isinstance(m, dict) and _META_REQUIRED <= m.keys() <= _META_KEYS, '世界元数据缺失或版本不支持')
    if 'daily_life' in m:
        need(m['daily_life'] in ('story-v1','survival-v1'),'无法识别该存档的起居规则')
    cfg = m['textworld']
    need(isinstance(cfg, dict) and cfg.keys() == _CFG_KEYS and cfg.get('schema') == GENESIS_VERSION,
         '世界创世版本不支持')
    # The mobile player identity is fixed; never accept a backup that binds a
    # different actor while the mobile app still dispatches as 'a'.
    need(cfg['actor'] == 'a' and 'a' in root['actors'], '备份玩家身份不支持')
    need(isinstance(m['title'], str) and 0 < len(m['title'].strip()) <= 80, '世界标题无效')
    src = m['source']
    need(isinstance(src, dict) and set(src) == {'text', 'format', 'sha256', 'origin'}
         and isinstance(src['text'], str) and src['format'] in ('text','markdown','json','yaml')
         and src['origin'] == 'user' and _hash_ok(src['sha256'], _digest(src['text']))
         and cfg['source_sha256'] == src['sha256'], '世界原始设定校验失败')
    need(isinstance(cfg['family'], str) and cfg['family'] and isinstance(cfg['subgenre'], str)
         and cfg['subgenre'] and cfg['template'] in ('urban','cultivation','future','general'),
         '世界题材元数据无效')
    _system_metadata(root, cfg)
    if 'portable_world' in m:
        # Versioned external root is validated independently; this does NOT
        # weaken any pre-existing native event/hash or actor binding checks.
        from portable_engine import validate_portable_root
        need(validate_portable_root(root) is not False,'外部世界迁移根校验失败')
        from domain_ledger import seed_at,initialize as initialize_domain
        seed=seed_at(root)
        if seed is not None:initialize_domain(seed)
    # The original model-genesis metadata included provider token accounting;
    # those values do not participate in M9 state. Strip them only after
    # checking the original database hash chain, then reseal the backup chain.
    if 'model_initialization' in m:
        model = m['model_initialization']
        need(isinstance(model, dict) and _MODEL_KEYS <= model.keys() <=
             (_MODEL_KEYS | {'requests','usage'} if exporting else _MODEL_KEYS), '模型创世元数据不支持')
        need(model['schema'] == 'textworld.structure/1' and model['status'] == 'confirmed_by_user'
             and all(isinstance(model[k], str) and _HASH.fullmatch(model[k]) for k in ('response_sha256','proposal_sha256')),
             '模型创世来源无效')
        if exporting:
            model.pop('usage', None)
            model.pop('requests', None)
    return m


def _root_spec(root):
    need(isinstance(root, dict) and set(root) ==
         {'kind','actors','resources','secret','world','civilization','textworld_genesis'}
         and root['kind'] == 'root', '缺少有效的 M9 根事件')
    m = _metadata(root)
    actors, w, c = root['actors'], root['world'], root['civilization']
    need(isinstance(actors, dict) and 1 <= len(actors) <= 200 and
         all(isinstance(a,str) and _ASSET_ID.fullmatch(a) and isinstance(p,dict) for a,p in actors.items()),
         '根人物档案无效')
    need(isinstance(w,dict) and w.get('busy') == {}, '根空间状态无效')
    ws = {k:v for k,v in w.items() if k != 'busy'}
    need(isinstance(c,dict) and c.get('at') == 0, '根文明状态无效')
    spec = {k:c[k] for k in ('stocks','reserves','regeneration','inventories','cash','recipes','experiments')}
    if 'progression' in c:
        progression=c['progression']
        need(isinstance(progression,dict) and not progression.get('active') and isinstance(progression.get('records'),dict) and all(not v for v in progression['records'].values()),
             '根修习记录必须处于初始状态')
        spec['progression']={'version':progression['version'],'courses':progression['courses']}
    spec['relations'] = {a:p['relations'] for a,p in c['people'].items()}
    spec['knowledge'] = {a:{topic:k['confidence'] for topic,k in topics.items()}
                         for a,topics in c['knowledge'].items()}
    # Order matters to the initial organization history, even though SQLite
    # canonicalization sorted dictionary keys. Recover the original order.
    gids = [g['group'] for g in c['organization_history']]
    need(len(gids) == len(set(gids)) and set(gids) == set(c['groups']), '根组织历史不一致')
    spec['groups'] = {gid:{k:c['groups'][gid][k] for k in ('type','place','founder','members','vault','goal','rule')}
                      for gid in gids}
    spec['jobs'] = {job:{k:r[k] for k in ('place','employer','wage','capacity','topic','label')}
                    for job,r in c['jobs'].items()}
    # The protected initial merit reserve is the funded cost of the optional system.
    sy = m['textworld']['system']; station = sy['station']
    for p, reserve in c['reserves'].items():
        expected = 12 if sy['enabled'] and p == station else 0
        need(reserve.get('tw_merit',0) == expected, '根系统储备不一致')
    scenario = dict(actors=actors, resources=root['resources'], secret=root['secret'],
                    world_state=ws, civilization=spec)
    manifest = {**m, 'schema':genesis.VERSION, 'opening_mode':'auto',
                'scenario':scenario, 'narrative':{}, 'relations':spec['relations'], 'initial_events':[]}
    need(genesis.validate(manifest)['ok'], '根创世事实或资源不一致')
    return scenario


class _Replay(Kernel):
    """Real deterministic M9 replay; every generated event must match.

    The staged database stores the backup's exact byte-equivalent event,
    preserving the normalized event-chain hashes. No model receives input.
    """
    def __init__(self, path):
        super().__init__(path)
        self.expected = None
        self.written = 0

    def append(self, event):
        expected = self.expected
        need(expected is not None, '重复或意外的重放事件')
        if event.get('kind') == 'root':
            event = {**event, 'textworld_genesis':expected['textworld_genesis']}
        need(_equal(expected, event), '世界事件因果或资源校验失败')
        if 'civilization' in event:
            need(civilization.conservation(event['civilization'])['ok'], '世界资源账本不守恒')
        super().append(expected)
        self.expected = None
        self.written += 1


def _replay(path, backup):
    """Re-execute the kernel using recorded intents, not recorded outcomes.

    A backup is never passed to sqlite3.connect as a database. Use a new temp
    SQLite database and the existing world kernel to settle every event.
    """
    class Holder:
        pass
    k = _Replay(path)
    w = Holder()
    w.kernel = k
    try:
        for rec in backup['events']:
            event = rec['event']; kind = event.get('kind')
            k.expected = event
            if rec['seq'] == 1:
                k.init(**_root_spec(event))
            elif kind == 'schedule':
                need(type(event.get('time')) is int and 0 <= event['time'] <= MAX_TIME, '观察事件时间无效')
                need(isinstance(event.get('text'),str) and len(event['text']) <= 12000, '观察事件文本过长')
                k.schedule(event['time'],event['actor'],event['text'])
            elif kind == 'batch':
                need(type(event.get('time')) is int and 0 <= event['time'] <= MAX_TIME, '回合时间无效')
                rows = event['results']
                need(isinstance(rows,list) and len(rows) <= 200 and
                     len({r['actor'] for r in rows}) == len(rows), '回合人物重复或超限')
                replies = {r['actor']:{'action':r['action'],'beliefs':r['beliefs']} for r in rows}

                def decide(packets):
                    ids = [p['actor'] for p in packets]
                    need(ids == [r['actor'] for r in rows], '回合人物或自然时间不一致')
                    return [validate_reply(p, replies[p['actor']]) for p in packets]

                # Both autonomous mobile worlds and interactive player turns
                # use the natural next batch. Player-bound turns always have a.
                force = 'a' if 'a' in replies else None
                speech=event.get('interactive_speech');native=event.get('native_scene')
                interactive=None
                if speech is not None:
                    need(isinstance(speech,dict) and set(speech)=={'schema','speaker','targets'} and speech.get('schema')=='tw.addressed-speech/1' and speech.get('speaker')==force and force in replies and replies[force]['action']['kind']=='say','交谈事件标识无效')
                    interactive=replies[force]['action']
                if native is not None:
                    need(isinstance(native,dict) and native.get('player')==force,'原生叙事玩家不符')
                pause=event.get('native_pause')
                if pause is not None:
                    need(native is not None and speech is None and force in replies,'短时停留缺少对应回合')
                    interactive=replies[force]['action']
                initiative=event.get('native_initiative')
                if initiative is not None:
                    need(native is not None and speech is None and force in replies and
                         isinstance(initiative,str) and initiative in replies,'自主行动缺少对应回合')
                    interactive=replies[force]['action']
                k.step(None, autonomous=True, force_actor=force, batch_decide=decide,interactive_action=interactive,
                       native_initiative=initiative,native_pause=pause,
                       native_scene=(lambda actual: native) if native is not None else None)
            elif kind == 'civ_upgrade':
                receipt = event['textworld_receipt']; cmd = receipt['command']
                system_command(w,receipt['actor'],receipt['request_id'],rec['seq']-1,
                               cmd['operation'],cmd['item'],cmd['quantity'])
            elif kind=='civ_org_migration':
                from organization_migration import replay_command
                replay_command(k,event['command'],rec['seq']-1,event.get('version'))
            elif kind=='domain_rule_config':
                from rule_config.commit import replay_command
                replay_command(k,event['command'],rec['seq']-1)
            elif kind=='domain_disciple':
                from domain_disciples import replay_command
                replay_command(k,event['command'],rec['seq']-1)
            elif kind=='domain_gift':
                from domain_gifts import replay_command
                replay_command(k,event['command'],rec['seq']-1)
            elif kind in ('domain_tx','actor_spawn'):
                from domain_ledger import replay_command
                replay_command(k,event['command'],rec['seq']-1)
            elif kind == 'civ_shock':
                k.shock(event['place'],event['resource'],event['amount'])
            else:
                raise BackupError('备份含未知事件类型或重复根事件')
            need(k.expected is None and k.written == rec['seq'], '重放事件缺失或重复')
        state = k.verify()
        need(civilization.conservation(state['civilization'])['ok'], '世界资源账本不守恒')
        seq, tip = k.db.execute('SELECT seq,hash FROM log ORDER BY seq DESC LIMIT 1').fetchone()
        need(seq == backup['revision'] and tip == backup['chain_sha256'], '重放哈希结果不同')
        with k.db:
            k.db.execute('CREATE TABLE lite_settings (key TEXT PRIMARY KEY,value TEXT NOT NULL)')
            k.db.execute("INSERT INTO lite_settings VALUES('mode',?)",(backup['mode'],))
        sealed=seal_sqlite(k.db)
        need(sealed==(seq,tip),'封存的事件链结果不同')
        return sealed
    except BackupError:
        raise
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError,
            AssertionError, RecursionError, sqlite3.Error):
        raise BackupError('世界事件重放失败，备份损坏或存在不合法状态') from None
    finally:
        k.db.close()


def _seal(events, mode):
    rows = []
    prev = ''
    for seq,event in enumerate(events,1):
        prev = _digest(prev + dump(event))
        rows.append({'seq':seq,'event':event,'hash':prev})
    obj = dict(format=FORMAT,version=VERSION,engine=ENGINE,genesis_schema=GENESIS_VERSION,
               mode=mode,revision=len(rows),events=rows,chain_sha256=prev)
    obj['sha256'] = _digest(dump(obj))
    return obj


def _verify_envelope(obj):
    need(isinstance(obj,dict) and obj.keys() == _ENVELOPE, '未知或不完整的世界备份格式')
    need(obj['format'] == FORMAT and type(obj['version']) is int and obj['version'] == VERSION
         and obj['engine'] == ENGINE and obj['genesis_schema'] == GENESIS_VERSION,
         '备份版本不支持')
    need(obj['mode'] in MODES, '世界运行模式无效')
    n = obj['revision']; rows = obj['events']
    need(type(n) is int and 1 <= n <= MAX_EVENTS and isinstance(rows,list) and len(rows) == n,
         '世界事件数量无效或超过512条限制')
    need(_hash_ok(obj['sha256'], _digest(dump({k:v for k,v in obj.items() if k != 'sha256'}))),
         '备份完整哈希校验失败')
    prev = ''
    for seq,rec in enumerate(rows,1):
        need(isinstance(rec,dict) and set(rec) == {'seq','event','hash'} and type(rec['seq']) is int
             and rec['seq'] == seq and isinstance(rec['event'],dict), '世界事件顺序无效')
        expected = _digest(prev+dump(rec['event']))
        need(_hash_ok(rec['hash'],expected), '世界事件哈希链损坏')
        prev = rec['hash']
    need(_hash_ok(obj['chain_sha256'],prev), '世界末端哈希无效')
    _root_spec(rows[0]['event'])
    return obj


def _read_world(root, world_id):
    need(isinstance(world_id,str) and _ID.fullmatch(world_id), '存档编号无效')
    from world_delete import guard_world,DeleteError
    try:guard_world(root,world_id)
    except DeleteError as exc:raise BackupError(str(exc)) from None
    src = root / (world_id+'.sqlite')
    need(src.is_file() and not src.is_symlink(), '找不到这个世界存档')
    # No connection to a billing/advisor/reader database, and no writes to the
    # original world. This transaction snapshots mode and event chain together.
    db = sqlite3.connect(src.resolve().as_uri()+'?mode=ro', uri=True)
    try:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        db.execute('BEGIN')
        count, size = db.execute("SELECT count(*),coalesce(sum(length(CAST(body AS BLOB))),0) FROM log").fetchone()
        need(1 <= count <= MAX_EVENTS and size <= MAX_BYTES, '世界超过当前备份容量（16 MiB/512事件）')
        row = db.execute("SELECT value FROM lite_settings WHERE key='mode'").fetchone()
        mode = row[0] if row else 'ultra'
        need(mode in MODES, '世界运行模式无效')
        prev = ''; events = []
        for seq,body,dig in db.execute('SELECT seq,body,hash FROM log ORDER BY seq'):
            need(seq == len(events)+1 and isinstance(body,str) and _hash_ok(dig,_digest(prev+body)),
                 '本地世界事件哈希或顺序损坏')
            event = _load(body)
            need(isinstance(event,dict) and dump(event) == body, '本地世界事件格式损坏')
            events.append(event); prev = dig
        need(len(events) == count, '本地世界事件读取不完整')
        # Do not redact/normalize before checking every original event hash.
        _metadata(events[0], exporting=True)
        return _seal(events, mode)
    except BackupError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, sqlite3.Error, UnicodeError, OverflowError):
        raise BackupError('无法读取有效的本地 M9 存档') from None
    finally:
        db.close()


def export_world(root, world_id):
    """Return a UTF-8 text payload for Android's user-selected SAF target."""
    root = Path(root)
    obj = _read_world(root,world_id)
    content = dump(obj)
    size = len(content.encode('utf-8'))
    need(size <= MAX_BYTES, '备份超过16 MiB限制')
    try:
        _verify_envelope(obj)
        with tempfile.TemporaryDirectory(prefix='.twbackup-check-',dir=root) as tmp:
            _replay(Path(tmp)/'world.sqlite',obj)
    except BackupError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        raise BackupError('本地世界未通过备份因果校验') from None
    return {'content':content, 'filename':'textworld-'+world_id+'.twbackup.json', 'bytes':size,
            'title':obj['events'][0]['event']['textworld_genesis']['title'], 'revision':obj['revision']}


def import_world(root, content, *, cancel=None):
    """Validate from scratch and atomically publish a NEW unique SQLite save."""
    root = Path(root)
    def check_cancel():
        if callable(cancel) and cancel():raise BackupError('已取消原生存档导入；已有存档未修改')
    check_cancel()
    obj = _load(content)
    try:
        _verify_envelope(obj)
        check_cancel()
        td=tempfile.TemporaryDirectory(prefix='.twbackup-import-',dir=root)
        pub=None
        try:
            stage=Path(td.name)/'world.sqlite'
            tip=_replay(stage,obj)
            check_cancel()
            from world_delete import is_blocked
            pub=publish_new(stage,root,blocked=lambda identifier:is_blocked(root,identifier),
                            cancel=cancel,preferred='rename_noreplace',allow_reservation=True,expected_tip=tip)
            identifier=pub['id']
        finally:
            try:td.cleanup()
            except OSError:
                if pub is None:raise
                pub['warnings'].append('已保存完整新世界，隐藏暂存文件暂未清理。')
    except BackupError:
        raise
    except PublishError as exc:
        raise BackupError(str(exc)) from None
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError, sqlite3.Error):
        raise BackupError('备份结构或因果校验失败；已有存档未修改') from None
    return {'id':identifier, 'title':obj['events'][0]['event']['textworld_genesis']['title'],
            'mode':obj['mode'], 'revision':obj['revision'], 'publication_warnings':pub['warnings']}
