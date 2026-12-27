"""SQLite sidecar. Never accepts prompts as SQL/FTS. All writes are transactional."""
import json
import hashlib
from .style_presets import normalize_style,normalize_saved
import re
import sqlite3
from pathlib import Path

BASE=Path(__file__).resolve().parent
DIM=('genre','scene','relation','emotion','perspective','style')
EX=('category',*DIM,'body','quality','strengths','weaknesses','source','rights')
SKILLS=('character_behavior','natural_dialogue','narrative_style','emotion_evolution','perspective_control','world_causality','anti_mechanical')
LABELS={'喜欢这段文风','人机感严重','人物表现不合理','剧情推进过慢','剧情推进过快','自定义评价','手动改写'}
def js(v): return json.dumps(v,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def checked(s,maxlen=300,allow_empty=False):
    if not isinstance(s,str) or (not allow_empty and not s.strip()) or len(s)>maxlen or '\x00' in s: raise ValueError('字段为空、过长或格式错误')
    return s.strip()
def words(s):
    chars=re.findall(r'[\u3400-\u9fff]+|[A-Za-z0-9_]+',s)
    return sorted(set(t.lower() for seg in chars for t in ([seg] if seg.isascii() or len(seg)<2 else [seg[i:i+2] for i in range(len(seg)-1)])))

class Repository:
    def __init__(self, db):
        self.db=sqlite3.connect(db,timeout=8)
        self.db.row_factory=sqlite3.Row
        self.db.executescript((BASE/'schema.sql').read_text(encoding='utf8'))
        self.fts=True
        try:self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS ane_fts USING fts5(tokens)")
        except sqlite3.OperationalError:self.fts=False
        with self.db:
            for name in SKILLS:
                if not self.db.execute('SELECT 1 FROM ane_skill WHERE name=? AND version=1',(name,)).fetchone():
                    body=(BASE/'skills'/(name+'.md')).read_text(encoding='utf8')
                    self.db.execute("INSERT INTO ane_skill VALUES (?,1,?,'TextWorld','初始审核规则','verified')",(name,body))
                    self.db.execute('INSERT INTO ane_active VALUES (?,1)',(name,))
                    self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,1,'bootstrap','TextWorld','baseline')",(name,))
            for i,row in enumerate(json.loads((BASE/'seeds.json').read_text(encoding='utf8'))):
                key='ANE-original-'+str(i+1)
                if self.db.execute('SELECT 1 FROM ane_example WHERE external_key=?',(key,)).fetchone():continue
                self._insert(dict(zip(('category',*DIM,'body','strengths','weaknesses'),row))|{'source':key,'quality':4,'rights':'项目原创'},'', 'approved','本版编写时逐条校阅（非玩家评级）','',key)
            self._install_bundled_style()
            self._install_bundled_style_v3()
            self._install_bundled_style_v4()
    def _install_bundled_style(self):
        # Immutable packaged release; preserve every old skill, active custom
        # choice, explicit rollback, personal feedback and user example.
        if self.db.execute('SELECT 1 FROM ane_migration WHERE version=2').fetchone():return
        folder=BASE/'skills'/'v2';manifest=folder/'release.json'
        if not manifest.is_file():return  # older package still uses baseline
        meta=json.loads(manifest.read_text(encoding='utf8'))
        expected={n+'.md' for n in SKILLS}|{'positive_examples.json'}
        if meta.get('schema')!='tw.ane.skill_release/1' or meta.get('release')!='humanity-v2' or meta.get('migration')!=2 or set(meta.get('files',{}))!=expected:raise ValueError('invalid bundled writing skill release')
        files={n:(folder/n).read_bytes() for n in expected}
        if any(hashlib.sha256(v).hexdigest()!=meta['files'][n] for n,v in files.items()):raise ValueError('bundled writing skill integrity failure')
        for name in SKILLS:
            body=checked(files[name+'.md'].decode('utf8'),3200)
            version=self.db.execute('SELECT max(version)+1 FROM ane_skill WHERE name=?',(name,)).fetchone()[0]
            active=self.db.execute('SELECT version FROM ane_active WHERE name=?',(name,)).fetchone()[0]
            explicit=self.db.execute("SELECT 1 FROM ane_skill_log WHERE name=? AND action IN ('activate','rollback') LIMIT 1",(name,)).fetchone()
            proof=js({'release':meta['release'],'sha256':meta['files'][name+'.md'],'verification':meta['check']})
            self.db.execute("INSERT INTO ane_skill VALUES (?, ?, ?, 'TextWorld', 'humanity-v2 bundled editorial release', 'verified')",(name,version,body))
            self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_install','TextWorld',?)",(name,version,proof))
            if active==1 and not explicit:
                self.db.execute('UPDATE ane_active SET version=? WHERE name=?',(version,name))
                self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_activate','TextWorld',?)",(name,version,proof))
            else:
                self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_preserve_choice','TextWorld',?)",(name,version,js({'active_unchanged':active,'release':meta['release']})))
        # Only independently authored, reviewed positive entries are imported.
        # Contrasting negatives live in evaluation fixtures, not retrieval.
        for item in json.loads(files['positive_examples.json']):
            key='ANE-humanity-v2-'+checked(item['key'],60)
            if self.db.execute('SELECT 1 FROM ane_example WHERE external_key=?',(key,)).fetchone():continue
            e={k:item[k] for k in ('category',*DIM,'body','strengths','weaknesses')}|{'source':key,'quality':4,'rights':'项目原创'}
            if e['genre'] not in {'东方仙侠','都市日常','现代言情'}:raise ValueError('not an authorized style reference category')
            self._insert(e,'','approved','原创合成示例；发布前项目编辑逐条校阅及固定结构测试，不是玩家评分','',key)
        self.db.execute('INSERT INTO ane_migration(version,description) VALUES (2,?)',('humanity-v2 七项原创规范及审核种子；不修改已有玩家偏好、人物记忆或世界账本',))
    def _install_bundled_style_v3(self):
        if self.db.execute('SELECT 1 FROM ane_migration WHERE version=3').fetchone():return
        folder=BASE/'skills'/'v3';manifest=folder/'release.json'
        if not manifest.is_file():return
        meta=json.loads(manifest.read_text(encoding='utf8'));expected={n+'.md' for n in SKILLS}|{'positive_examples.json'}
        if meta.get('schema')!='tw.ane.skill_release/1' or meta.get('release')!='humanity-v3' or meta.get('migration')!=3 or set(meta.get('files',{}))!=expected:raise ValueError('invalid v3 writing skill release')
        files={n:(folder/n).read_bytes() for n in expected}
        if any(hashlib.sha256(v).hexdigest()!=meta['files'][n] for n,v in files.items()):raise ValueError('v3 writing skill integrity failure')
        for name in SKILLS:
            body=checked(files[name+'.md'].decode('utf8'),3200)
            version=self.db.execute('SELECT max(version)+1 FROM ane_skill WHERE name=?',(name,)).fetchone()[0]
            active=self.db.execute('SELECT a.version,s.author,s.reason FROM ane_active a JOIN ane_skill s USING(name,version) WHERE a.name=?',(name,)).fetchone()
            explicit=self.db.execute("SELECT 1 FROM ane_skill_log WHERE name=? AND action IN ('activate','rollback') LIMIT 1",(name,)).fetchone()
            proof=js({'release':meta['release'],'sha256':meta['files'][name+'.md'],'verification':meta['check'],'active_before':active[0]})
            self.db.execute("INSERT INTO ane_skill VALUES (?, ?, ?, 'TextWorld', 'humanity-v3 bundled editorial release', 'verified')",(name,version,body))
            self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_install','TextWorld',?)",(name,version,proof))
            default=(active[0]==1 or (active[1]=='TextWorld' and active[2]=='humanity-v2 bundled editorial release'))
            if default and not explicit:
                self.db.execute('UPDATE ane_active SET version=? WHERE name=?',(version,name))
                self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_activate','TextWorld',?)",(name,version,proof))
            else:self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_preserve_choice','TextWorld',?)",(name,version,js({'active_unchanged':active[0],'release':meta['release']})))
        for item in json.loads(files['positive_examples.json']):
            key='ANE-humanity-v3-'+checked(item['key'],60)
            if self.db.execute('SELECT 1 FROM ane_example WHERE external_key=?',(key,)).fetchone():continue
            e={k:item[k] for k in ('category',*DIM,'body','strengths','weaknesses')}|{'source':key,'quality':4,'rights':'项目原创'}
            if e['genre'] not in {'东方仙侠','都市日常','现代言情'}:raise ValueError('not an authorized style reference category')
            self._insert(e,'','approved','原创合成示例；项目编辑逐条校阅及固定结构测试，不是玩家评分','',key)
        # Persist the normalized reader settings, preserving all other values.
        # Corrupt/unrecognized individual rows are not silently overwritten.
        for row in list(self.db.execute('SELECT player,settings FROM ane_profile')):
            try:
                old=json.loads(row['settings']);new=normalize_saved(old)
                if not isinstance(old,dict):continue
            except (ValueError,TypeError):continue
            if new!=old:self.db.execute('UPDATE ane_profile SET settings=? WHERE player=?',(js(new),row['player']))
        # Existing personal taste weights follow the mapped style label; clamp
        # merged votes just as the original feedback system does.
        for row in list(self.db.execute("SELECT owner,value,weight FROM ane_weight WHERE dimension='style'")):
            new=normalize_style(row['value'],strict=False)
            if new==row['value']:continue
            self.db.execute("INSERT INTO ane_weight VALUES (?,'style',?,?) ON CONFLICT(owner,dimension,value) DO UPDATE SET weight=max(-4,min(4,ane_weight.weight+excluded.weight))",(row['owner'],new,row['weight']))
            self.db.execute("DELETE FROM ane_weight WHERE owner=? AND dimension='style' AND value=?",(row['owner'],row['value']))
        self.db.execute('INSERT INTO ane_migration(version,description) VALUES (3,?)',('humanity-v3 七项写作规范与独立阅读设置；保留世界及用户原偏好含义',))
    def _install_bundled_style_v4(self):
        if self.db.execute('SELECT 1 FROM ane_migration WHERE version=4').fetchone():return
        folder=BASE/'skills'/'v4';manifest=folder/'release.json'
        if not manifest.is_file():return
        meta=json.loads(manifest.read_text(encoding='utf8'));expected={n+'.md' for n in SKILLS}|{'positive_examples.json'}
        if meta.get('schema')!='tw.ane.skill_release/1' or meta.get('release')!='humanity-v4' or meta.get('migration')!=4 or set(meta.get('files',{}))!=expected:raise ValueError('invalid v4 writing skill release')
        files={n:(folder/n).read_bytes() for n in expected}
        if any(hashlib.sha256(v).hexdigest()!=meta['files'][n] for n,v in files.items()):raise ValueError('v4 writing skill integrity failure')
        for name in SKILLS:
            body=checked(files[name+'.md'].decode('utf8'),3200)
            version=self.db.execute('SELECT max(version)+1 FROM ane_skill WHERE name=?',(name,)).fetchone()[0]
            active=self.db.execute('SELECT a.version,s.author,s.reason FROM ane_active a JOIN ane_skill s USING(name,version) WHERE a.name=?',(name,)).fetchone()
            explicit=self.db.execute("SELECT 1 FROM ane_skill_log WHERE name=? AND action IN ('activate','rollback') LIMIT 1",(name,)).fetchone()
            proof=js({'release':meta['release'],'sha256':meta['files'][name+'.md'],'verification':meta['check'],'active_before':active[0]})
            self.db.execute("INSERT INTO ane_skill VALUES (?, ?, ?, 'TextWorld', 'humanity-v4 bundled editorial release', 'verified')",(name,version,body))
            self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_install','TextWorld',?)",(name,version,proof))
            default=(active[0]==1 or (active[1]=='TextWorld' and active[2] in ('humanity-v2 bundled editorial release','humanity-v3 bundled editorial release')))
            if default and not explicit:
                self.db.execute('UPDATE ane_active SET version=? WHERE name=?',(version,name))
                self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_activate','TextWorld',?)",(name,version,proof))
            else:self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'bundled_preserve_choice','TextWorld',?)",(name,version,js({'active_unchanged':active[0],'release':meta['release']})))
        # Positive examples are new original editorial illustrations, not
        # upstream text, scraped novels or unapproved user/model history.
        for item in json.loads(files['positive_examples.json']):
            key='ANE-humanity-v4-'+checked(item['key'],60)
            if self.db.execute('SELECT 1 FROM ane_example WHERE external_key=?',(key,)).fetchone():continue
            e={k:item[k] for k in ('category',*DIM,'body','strengths','weaknesses')}|{'source':key,'quality':4,'rights':'项目原创'}
            if e['genre'] not in {'东方仙侠','都市日常','现代言情'}:raise ValueError('not an authorized style reference category')
            self._insert(e,'','approved','原创合成示例；项目编辑逐条校阅、固定实际结算测试；不是玩家评分','',key)
        self.db.execute('INSERT INTO ane_migration(version,description) VALUES (4,?)',('humanity-v4 原创现场写作规范与有界编辑结构；保留玩家设定及世界账本',))
    def is_bundled_active(self,name,release):
        if name not in SKILLS:return False
        row=self.db.execute('SELECT s.reason,s.author FROM ane_active a JOIN ane_skill s USING(name,version) WHERE a.name=?',(name,)).fetchone()
        return bool(row and row['author']=='TextWorld' and row['reason']==release+' bundled editorial release')
    def rollback_bundled_style_v4(self,*,reviewer,reason):
        reviewer=checked(reviewer);reason=checked(reason)
        with self.db:
            for name,version in list(self.db.execute("SELECT name,version FROM ane_skill WHERE reason='humanity-v4 bundled editorial release' AND author='TextWorld'")):
                active=self.db.execute('SELECT version FROM ane_active WHERE name=?',(name,)).fetchone()[0]
                if active!=version:continue
                row=self.db.execute("SELECT evidence FROM ane_skill_log WHERE name=? AND version=? AND action IN ('bundled_activate','bundled_preserve_choice') ORDER BY id DESC LIMIT 1",(name,version)).fetchone()
                evidence=json.loads(row[0]) if row else {};fallback=evidence.get('active_before',evidence.get('active_unchanged',1))
                if not self.db.execute("SELECT 1 FROM ane_skill WHERE name=? AND version=? AND status='verified'",(name,fallback)).fetchone():fallback=1
                self.db.execute('UPDATE ane_active SET version=? WHERE name=?',(fallback,name))
                self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'rollback',?,?)",(name,fallback,reviewer,js({'disabled_release':'humanity-v4','reason':reason,'previous_version':version})))
            self.db.execute("UPDATE ane_example SET state='rejected',reviewer=?,revision=revision+1 WHERE owner='' AND external_key LIKE 'ANE-humanity-v4-%' AND state='approved'",(reviewer+' | '+reason,))
    def rollback_bundled_style_v3(self,*,reviewer,reason):
        reviewer=checked(reviewer);reason=checked(reason)
        with self.db:
            for name,version in list(self.db.execute("SELECT name,version FROM ane_skill WHERE reason='humanity-v3 bundled editorial release' AND author='TextWorld'")):
                active=self.db.execute('SELECT version FROM ane_active WHERE name=?',(name,)).fetchone()[0]
                if active!=version:continue
                row=self.db.execute("SELECT evidence FROM ane_skill_log WHERE name=? AND version=? AND action IN ('bundled_activate','bundled_preserve_choice') ORDER BY id DESC LIMIT 1",(name,version)).fetchone()
                evidence=json.loads(row[0]) if row else {};fallback=evidence.get('active_before',evidence.get('active_unchanged',1))
                if not self.db.execute("SELECT 1 FROM ane_skill WHERE name=? AND version=? AND status='verified'",(name,fallback)).fetchone():fallback=1
                self.db.execute('UPDATE ane_active SET version=? WHERE name=?',(fallback,name))
                self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'rollback',?,?)",(name,fallback,reviewer,js({'disabled_release':'humanity-v3','reason':reason,'previous_version':version})))
            self.db.execute("UPDATE ane_example SET state='rejected',reviewer=?,revision=revision+1 WHERE owner='' AND external_key LIKE 'ANE-humanity-v3-%' AND state='approved'",(reviewer+' | '+reason,))
    def rollback_bundled_style(self,*,reviewer,reason):
        """Disable this packaged release only, retaining user-approved records and all versions."""
        reviewer=checked(reviewer);reason=checked(reason)
        with self.db:
            released=list(self.db.execute("SELECT name,version FROM ane_skill WHERE reason='humanity-v2 bundled editorial release' AND author='TextWorld'"))
            for name,version in released:
                active=self.db.execute('SELECT version FROM ane_active WHERE name=?',(name,)).fetchone()[0]
                if active!=version:continue
                previous=self.db.execute("SELECT evidence FROM ane_skill_log WHERE name=? AND version=? AND action='bundled_preserve_choice' ORDER BY id DESC LIMIT 1",(name,version)).fetchone()
                fallback=json.loads(previous[0]).get('active_unchanged',1) if previous else 1
                if not self.db.execute("SELECT 1 FROM ane_skill WHERE name=? AND version=? AND status='verified'",(name,fallback)).fetchone():fallback=1
                self.db.execute('UPDATE ane_active SET version=? WHERE name=?',(fallback,name))
                self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'rollback',?,?)",(name,fallback,reviewer,js({'reason':reason,'disabled_release':'humanity-v2','previous_version':version})))
            self.db.execute("UPDATE ane_example SET state='rejected', reviewer=?, revision=revision+1 WHERE owner='' AND external_key LIKE 'ANE-humanity-v2-%' AND state='approved'",(reviewer+' | '+reason,))
            # Keep migration 2 as applied: no reopening silently reinstalls it.
    def close(self):self.db.close()
    def _insert(self,e,owner,state,reviewer='',scope='',key=None):
        vals=[]
        for x in EX:
            if x=='quality':
                v=e.get(x)
                if type(v)!=int or not 0<=v<=5:raise ValueError('quality must be 0–5')
            else:v=checked(e.get(x,''),3000 if x in {'body','strengths','weaknesses'} else 250, x in {'weaknesses'})
            vals.append(v)
        if e['rights'] not in {'项目原创','用户原创','用户授权','公版'}:raise ValueError('需要原创、公版或已授权来源')
        c=self.db.execute('INSERT INTO ane_example ('+','.join(EX)+',owner,state,reviewer,scope,external_key) VALUES ('+','.join('?' for _ in range(len(vals)+5))+')',(*vals,owner,state,reviewer,scope,key))
        if self.fts:self.db.execute('INSERT INTO ane_fts(rowid,tokens) VALUES (?,?)',(c.lastrowid,' '.join(words(' '.join(e[k] for k in (*DIM,'category','body','strengths'))))))
        return c.lastrowid
    def import_example(self,e,*,owner=''):
        """Trusted editorial API. Site must authenticate actor and own rights attestation."""
        if not isinstance(e,dict) or set(e)!=set(EX):raise ValueError('需提供所有规定的素材与授权字段，不能导入审核状态')
        if owner:owner=checked(owner)
        with self.db:return self._insert(e,owner,'pending')
    def review(self,example_id,approved,*,reviewer):
        reviewer=checked(reviewer)
        if type(approved)!=bool:raise ValueError('approved must be bool')
        with self.db:
            c=self.db.execute("UPDATE ane_example SET state=?, reviewer=?, revision=revision+1 WHERE id=?",('approved' if approved else 'rejected',reviewer,example_id))
            if c.rowcount!=1:raise KeyError(example_id)
    def examples(self,player,scene,scope='',limit=4,budget=1000,*,exclude_genres=()):
        if type(limit)!=int or not 1<=limit<=5 or type(budget)!=int or budget<0:raise ValueError('invalid retrieval budget')
        query=' '.join(str(scene.get(d,'')) for d in (*DIM,'category'))
        terms=words(query)[:36]
        fts={}
        if terms and self.fts:
            q=' OR '.join('"'+s+'"' for s in terms)
            fts={r[0]:-min(0,r[1]) for r in self.db.execute("""SELECT ane_fts.rowid,bm25(ane_fts) FROM ane_fts JOIN ane_example e ON e.id=ane_fts.rowid WHERE ane_fts MATCH ? AND state='approved' AND (owner='' OR (owner=? AND (scope='' OR scope=?))) ORDER BY bm25(ane_fts) LIMIT 100""",(q,player,scope))}
        weights={(r['dimension'],r['value']):r['weight'] for r in self.db.execute('SELECT * FROM ane_weight WHERE owner=?',(player,))}
        if not isinstance(exclude_genres,(tuple,list,set)) or any(not isinstance(x,str) for x in exclude_genres):raise ValueError('invalid reference exclusions')
        excluded=set(exclude_genres)
        candidates=[]
        for r in self.db.execute("SELECT * FROM ane_example WHERE state='approved' AND (owner='' OR (owner=? AND (scope='' OR scope=?)))",(player,scope)):
            if r['genre'] in excluded:continue
            rank=([(normalize_style(r[d],strict=False)==normalize_style(scene.get(d),strict=False) if d=='style' else r[d]==scene.get(d),d) for d in (*DIM,'category')])
            score=sum((4 if d in ('scene','category') else 2) for match,d in rank if match)+min(6,fts.get(r['id'],0))+r['quality']*.1
            score+=sum(weights.get((d,normalize_style(r[d],strict=False) if d=='style' else r[d]),0)*.5 for d in ('style','category'))
            candidates.append((-score,r['id'],r))
        out=[]
        for _,_,r in sorted(candidates):
            # No secrets/identifiers about the player or their save in external prompt.
            item={k:r[k] for k in ('id','category','style','body','strengths','weaknesses')}
            item['private']=bool(r['owner'])
            cost=len(js(item))
            if cost<=budget:out.append(item);budget-=cost
            if len(out)>=limit:break
        return out
    def active_skills(self,names):
        if not set(names)<=set(SKILLS):raise ValueError('unknown skill')
        return [dict(self.db.execute('SELECT s.name,s.version,s.body FROM ane_active a JOIN ane_skill s USING(name,version) WHERE s.name=?',(n,)).fetchone()) for n in dict.fromkeys(names)]
    def propose_skill(self,name,body,*,author,reason):
        if name not in SKILLS:raise ValueError('unknown skill')
        body=checked(body,3200);author=checked(author);reason=checked(reason)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            version=self.db.execute('SELECT max(version)+1 FROM ane_skill WHERE name=?',(name,)).fetchone()[0]
            self.db.execute("INSERT INTO ane_skill VALUES (?,?,?,?,?,'proposal')",(name,version,body,author,reason))
            self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'propose',?,?)",(name,version,author,reason))
        return version
    def activate_skill(self,name,version,*,reviewer,verify=None):
        """Trusted editorial action: run caller's benchmark; failed runs logged, never activated."""
        reviewer=checked(reviewer)
        row=self.db.execute('SELECT * FROM ane_skill WHERE name=? AND version=?',(name,version)).fetchone()
        if not row:raise KeyError((name,version))
        if verify is None:from .benchmark import fixed_benchmark as verify
        if not callable(verify):raise ValueError('需要固定场景验证器')
        results=verify(dict(row))
        if not isinstance(results,dict) or not {'都市对话','修行中断','收徒拒绝'}<=set(results) or not all(type(v)==bool for v in results.values()):raise ValueError('缺少基准场景结果')
        passed=all(results.values())
        with self.db:
            if passed:
                self.db.execute("UPDATE ane_skill SET status='verified' WHERE name=? AND version=?",(name,version))
                self.db.execute('UPDATE ane_active SET version=? WHERE name=?',(version,name))
            self.db.execute('INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,?,?,?)',(name,version,'activate' if passed else 'validation_failed',reviewer,js(results)))
        return passed
    def rollback_skill(self,name,version,*,reviewer,reason):
        reviewer=checked(reviewer);reason=checked(reason)
        r=self.db.execute("SELECT 1 FROM ane_skill WHERE name=? AND version=? AND status='verified'",(name,version)).fetchone()
        if not r:raise ValueError('不能回滚到未验证版本')
        with self.db:
            self.db.execute('UPDATE ane_active SET version=? WHERE name=?',(version,name))
            self.db.execute("INSERT INTO ane_skill_log(name,version,action,actor,evidence) VALUES (?,?,'rollback',?,?)",(name,version,reviewer,reason))
