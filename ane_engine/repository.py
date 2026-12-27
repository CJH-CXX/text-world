"""SQLite sidecar. Never accepts prompts as SQL/FTS. All writes are transactional."""
import json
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
    def examples(self,player,scene,scope='',limit=4,budget=1000):
        if type(limit)!=int or not 1<=limit<=5 or type(budget)!=int or budget<0:raise ValueError('invalid retrieval budget')
        query=' '.join(str(scene.get(d,'')) for d in (*DIM,'category'))
        terms=words(query)[:36]
        fts={}
        if terms and self.fts:
            q=' OR '.join('"'+s+'"' for s in terms)
            fts={r[0]:-min(0,r[1]) for r in self.db.execute("""SELECT ane_fts.rowid,bm25(ane_fts) FROM ane_fts JOIN ane_example e ON e.id=ane_fts.rowid WHERE ane_fts MATCH ? AND state='approved' AND (owner='' OR (owner=? AND (scope='' OR scope=?))) ORDER BY bm25(ane_fts) LIMIT 100""",(q,player,scope))}
        weights={(r['dimension'],r['value']):r['weight'] for r in self.db.execute('SELECT * FROM ane_weight WHERE owner=?',(player,))}
        candidates=[]
        for r in self.db.execute("SELECT * FROM ane_example WHERE state='approved' AND (owner='' OR (owner=? AND (scope='' OR scope=?)))",(player,scope)):
            rank=([(r[d]==scene.get(d),d) for d in (*DIM,'category')])
            score=sum((4 if d in ('scene','category') else 2) for match,d in rank if match)+min(6,fts.get(r['id'],0))+r['quality']*.1
            score+=sum(weights.get((d,r[d]),0)*.5 for d in ('style','category'))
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
