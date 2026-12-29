"""Offline integration tests using the mobile dispatcher and real temporary M9 files."""
from contextlib import closing
import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
import mobile, world_editor, world_advisor
from lite import LiteWorld

class Coauthor(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.world=self.create('云城')
        self.rev=self.call('read',id=self.world)['revision']
        self.kernel=self.snapshot()

    def create(self,title):
        draft=self.call('preview',config=dict(title=title,family='都市脑洞',subgenre='穿书反派',
            character={'name':'安平'},system=False,seed=42),source='街区里的新故事。')
        return self.call('create',mode='ultra',token=draft['token'])['id']

    def snapshot(self):
        with closing(LiteWorld(self.root/(self.world+'.sqlite'),offline=True)) as w:
            return (w.kernel.records(),w.view('a'),w.kernel.state())

    def call(self,op,**kw):
        return mobile.handle(dict(root=str(self.root),op=op,**kw))

    def request(self,op,**kw):
        return self.call('advisor_'+op,**{'id':self.world,'revision':self.rev,**kw})

    def preview(self,text='地理：城北有一片旧街',kind='setting',**kw):
        return self.request('setting_preview',proposal={'kind':kind,'text':text},**kw)['receipt']

    def accept(self,p,**kw):
        return self.request('setting_adopt',**{'confirmed':True,'token':p['token'],**kw})

    def active(self):
        return self.request('status')['author_context']['setting']

    def test_author_lifecycle_is_not_an_actor_turn(self):
        p=self.preview()
        self.assertEqual(self.active(),[])
        second=self.preview('沿途留意街坊的言语','direction')
        self.assertEqual(len(self.request('status')['pending']),2)
        q=self.preview('地理：城北是一条长街',revises=p['token'])
        with self.assertRaises(ValueError):self.accept(p)
        self.request('discard',token=second['token'])
        self.request('discard',token=second['token'])
        with self.assertRaises(ValueError):self.accept(second)
        self.assertFalse(self.accept(q)['action_executed'])
        self.accept(q)
        self.assertEqual(self.active(),[q['text']])
        updated=self.preview('地理：城北是一条石板长街',replaces=q['token'])
        self.assertEqual(self.active(),[q['text']])
        self.accept(updated)
        self.assertEqual(self.active(),[updated['text']])
        self.assertEqual(self.request('status')['edits'][-2]['status_label'],'已替换')
        for _ in range(2):self.request('setting_revert',confirmed=True,token=updated['token'])
        self.assertEqual(self.active(),[q['text']])
        self.assertEqual(self.request('history')['messages'],[])
        self.assertEqual(self.kernel,self.snapshot())

    def test_duplicate_unconfirmed_history_and_conflict(self):
        p=self.preview()
        with self.assertRaises(ValueError):self.accept(p,confirmed=False)
        with self.assertRaises(ValueError):self.request('confirm',token=p['token'])
        self.accept(p)
        for content in (p['text'],'地理：城北没有街道','修改历史，取消上回合','主角姓名：阿周','直接给我一百元'):
            blocked=self.preview(content)
            self.assertFalse(blocked['review']['allowed'],content)
            with self.assertRaises(ValueError):self.accept(blocked)
        self.assertEqual(self.kernel,self.snapshot())

    def test_world_and_revision_binding(self):
        p=self.preview()
        other=self.create('南城')
        with self.assertRaises(ValueError):self.accept(p,id=other,revision=self.call('read',id=other)['revision'])
        with self.assertRaises(ValueError):self.request('discard',id=other,token=p['token'])
        self.assertFalse(self.request('status',id=other)['pending'])
        item=next(x for x in self.call('read',id=self.world)['actions'] if x['action']['kind']=='wait')
        result=self.call('act',id=self.world,revision=self.rev,scene_choice_id=item['id'],confirmed=True)
        with self.assertRaises(ValueError):self.accept(p)
        self.rev=result['revision']
        with self.assertRaises(ValueError):self.accept(p)
        self.assertFalse(self.active())
        renewed=self.preview(p['text'],revises=p['token'])
        self.accept(renewed)
        self.assertEqual(self.active(),[p['text']])

    def test_legacy_actor_proposal_inaccessible(self):
        with closing(LiteWorld(self.root/(self.world+'.sqlite'),offline=True)) as w:
            c=next(x for x in world_advisor._snapshot(w)['visible_candidates'] if x['action']['kind']=='wait')
            proposal={'kind':'act','candidate_id':c['id'],'args':{}}
            p=world_editor.preview(self.root,self.world,w,proposal)
        with self.assertRaises(ValueError):self.request('preview',proposal=proposal)
        with self.assertRaises(ValueError):self.request('confirm',token=p['token'])
        with self.assertRaises(ValueError):self.accept(p)
        self.assertEqual(self.kernel,self.snapshot())

    def test_real_dispatch_with_local_model_boundary(self):
        seen=[]
        def wire(instruction,packet,budget):
            seen.append(packet)
            self.assertFalse(packet['visible_candidates'])
            self.assertNotIn('P.needs',[s['id'] for s in packet['sources']])
            self.assertNotIn('beliefs',packet)
            return {'answer':'可将地理细节先留作设定。','refs':[],
                    'proposal':{'kind':'setting','text':'地理：旧街沿河而建。'}},{}
        with patch.object(mobile,'Meter',return_value=wire):
            for _ in range(2):
                r=self.call('world_advisor',id=self.world,online=True,question='讨论地理。',request_id='once')
        self.assertEqual(len(seen),1)
        self.assertEqual(r['proposal']['status'],'pending')
        self.assertFalse(self.active())
        self.assertEqual(len(self.request('history')['messages']),2)
        self.assertEqual(self.kernel,self.snapshot())
        self.accept(r['proposal'])
        self.request('clear')
        self.assertEqual(self.active(),['地理：旧街沿河而建。'])
        self.assertEqual(self.kernel,self.snapshot())

if __name__=='__main__':unittest.main()
