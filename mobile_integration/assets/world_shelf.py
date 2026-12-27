"""World shelf metadata. Soft deletion never touches a world ledger or its private transcript."""
from contextlib import closing
from pathlib import Path
import re,sqlite3,time
ID=re.compile(r'[0-9a-f]{32}')
def path(root,world):
 if not isinstance(world,str) or not ID.fullmatch(world):raise ValueError('存档编号无效')
 from world_delete import guard_world
 guard_world(root,world)
 p=Path(root)/(world+'.sqlite')
 if not p.is_file():raise ValueError('找不到这个世界存档')
 return p
def _open(root):
 db=sqlite3.connect(Path(root)/'world-shelf.db',timeout=10)
 db.execute('CREATE TABLE IF NOT EXISTS shelf(world TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT "", archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)), changed INTEGER NOT NULL)')
 db.commit()
 return db
def _view(row):
 return {'title_override':row[0] if row else '', 'archived':bool(row and row[1]),'changed_at':row[2] if row else 0}
def status(root,world):
 path(root,world)
 with closing(_open(root)) as db:return _view(db.execute('SELECT title,archived,changed FROM shelf WHERE world=?',(world,)).fetchone())
def statuses(root):
 with closing(_open(root)) as db:return {r[0]:_view(r[1:]) for r in db.execute('SELECT world,title,archived,changed FROM shelf')}
def active_path(root,world):
 p=path(root,world)
 if status(root,world)['archived']:raise ValueError('世界已移入回收站，请先恢复后再继续。原存档仍保留。')
 return p
def _title(t):
 if not isinstance(t,str):raise ValueError('请输入世界名称')
 t=t.strip()
 if not 1<=len(t)<=80 or any(ord(c)<32 or 127<=ord(c)<160 for c in t):raise ValueError('世界名称须为1–80字，不含换行或控制字符')
 return t
def change(root,world,operation,*,title=None,confirmed=False):
 path(root,world)
 if operation not in ('rename','archive','restore'):raise ValueError('无效的书架操作')
 if operation=='archive' and confirmed is not True:raise ValueError('移入回收站须明确确认')
 if operation=='rename':title=_title(title)
 with closing(_open(root)) as db,db:
  db.execute('BEGIN IMMEDIATE')
  old=_view(db.execute('SELECT title,archived,changed FROM shelf WHERE world=?',(world,)).fetchone())
  if operation=='rename' and old['archived']:raise ValueError('请先恢复该世界')
  new_title=title if operation=='rename' else old['title_override']
  archived=operation=='archive' if operation!='rename' else old['archived']
  stamp=int(time.time())
  db.execute('INSERT INTO shelf VALUES(?,?,?,?) ON CONFLICT(world) DO UPDATE SET title=excluded.title,archived=excluded.archived,changed=excluded.changed',(world,new_title,int(archived),stamp))
 return {'id':world,'title_override':new_title,'archived':archived,'changed_at':stamp}

