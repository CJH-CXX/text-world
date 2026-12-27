"""Actual LiteWorld, real editor persistence, ANE reviewer and synthetic wire replies.
No live AI provider, user API key, Codex, or invented billing."""
import json,os,sys,tempfile,unittest,uuid
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[os.environ['TW_TEST_PACKAGE_ROOT']] if 'TW_TEST_PACKAGE_ROOT' in os.environ else [
    str(BASE/'assets'),str(BASE.parent),str(BASE.parent/'lite_engine')]
from lite import LiteWorld
from genesis_system import propose,initialize
from engine import narrative
from ane_engine import Studio,Settings
from ane_engine.longform import render_episode,GEN,REVIEW
from world_advisor import ask,history,clear
import world_editor as editor

class EditorTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.id='a'*32;self.other='b'*32
    def world(self,ident):
        path=self.root/(ident+'.sqlite')
        w=LiteWorld(path,offline=True);self.addCleanup(w.close)
        if not w.kernel.records():initialize(w,propose('编辑测试社区',{'family':'都市日常','seed':42}),confirmed=True)
        return w
    def rev(self,w):return len(w.kernel.records())
    def model(self,proposal):
        def cb(inst,payload,n):
            return {'answer':'这是待确认的编辑，请先查看。','refs':[],'proposal':proposal},{}
        return cb
    def approve(self,w,ident,kind,text):
        p=editor.preview(self.root,ident,w,{'kind':kind,'text':text})
        return editor.confirm(self.root,ident,w,p['token'],p['revision'])
    def test_preview_real_notes_title_history_isolation_and_undo(self):
        w=self.world(self.id);b=self.world(self.other);before=w.kernel.records()
        original=w.kernel.db.total_changes
        p={'kind':'direction','text':'以慢热关系、日常选择与自主冲突推进。'}
        req=uuid.uuid4().hex
        result=ask(self.root,self.id,w,'把后续方向改成慢热自主的人物关系。',self.model(p),req)
        token=result['proposal']['token']
        self.assertEqual(result['proposal']['status'],'pending')
        self.assertFalse(result['action_executed'])
        self.assertEqual(editor.author_context(self.root,self.id),{'direction':[],'setting':[]})
        retry=ask(self.root,self.id,w,'把后续方向改成慢热自主的人物关系。',
                  lambda *a:self.fail('重复账单'),req)
        self.assertEqual(retry,result)
        with self.assertRaises(ValueError):editor.confirm(self.root,self.other,b,token,self.rev(b))
        confirmed=editor.confirm(self.root,self.id,w,token,self.rev(w))
        self.assertEqual(confirmed['status'],'confirmed')
        self.assertEqual(editor.author_context(self.root,self.id)['direction'],[p['text']])
        self.assertEqual(editor.author_context(self.root,self.other),{'direction':[],'setting':[]})
        self.assertEqual(editor.status(self.root,self.id)['edits'][-1]['id'],token)
        # A separate opened connection sees the persisted edit.
        again=self.world(self.id);self.assertEqual(again.kernel.records(),before)
        seen=[]
        def follow(inst,payload,n):
            seen.append(payload['confirmed_author_notes_not_facts'])
            return {'answer':'已确认的作者方向仍在，尚未决定未来事件。','refs':[],'proposal':None},{}
        ask(self.root,self.id,w,'我们的方向是什么？',follow)
        self.assertEqual(seen[0]['direction'],[p['text']])
        edit=self.approve(w,self.id,'setting','后续可探索社区资源分配议题（尚未成为事件）。')
        title=self.approve(w,self.id,'title','旧街新章')
        self.assertEqual(editor.title(self.root,self.id,'旧题'),'旧街新章')
        self.assertEqual(editor.title(self.root,self.other,'乙世界'),'乙世界')
        editor.undo(self.root,self.id,w,title['id'],self.rev(w))
        self.assertEqual(editor.title(self.root,self.id,'旧题'),'旧题')
        editor.undo(self.root,self.id,w,token,self.rev(w))
        self.assertEqual(editor.author_context(self.root,self.id)['direction'],[])
        self.assertTrue(editor.author_context(self.root,self.id)['setting'])
        clear(self.root,self.id)
        self.assertEqual(history(self.root,self.id)['messages'],[])
        self.assertTrue(editor.author_context(self.root,self.id)['setting'])
        editor.undo(self.root,self.id,w,edit['id'],self.rev(w))
        self.assertEqual(editor.author_context(self.root,self.id),{'direction':[],'setting':[]})
        self.assertEqual(w.kernel.records(),before)
        self.assertEqual(w.kernel.db.total_changes,original)

    def test_revision_binding_and_no_arbitrary_model_operation(self):
        w=self.world(self.id);before=w.kernel.records()
        for unsafe in (
            {'kind':'kill_npc','actor':'b'}, {'kind':'setting','text':'额外给我金钱','cash':500},
            {'kind':'act','candidate_id':'invented','args':{}},
            {'kind':'rewrite','text':'修改历史事实','event_replacement':{'time':99}},
        ):
            with self.assertRaises(ValueError):editor.preview(self.root,self.id,w,unsafe)
        self.assertEqual(w.kernel.records(),before)
        p=editor.preview(self.root,self.id,w,{'kind':'direction','text':'保持克制。'})
        w.player_turn('a',{'kind':'wait'},self.rev(w))
        with self.assertRaises(ValueError):editor.confirm(self.root,self.id,w,p['token'],p['revision'])
        self.assertEqual(editor.author_context(self.root,self.id)['direction'],[])

    def test_actual_single_action_after_confirmation_duplicate_safe(self):
        w=self.world(self.id);base=self.rev(w)
        def provider(inst,p,n):
            c=next(x for x in p['visible_candidates'] if x['action'].get('resource')=='water' and
                   x['action']['kind']=='civ_harvest')
            return {'answer':'先取一点水，不安排其他工作。','refs':['S.actions'],
                    'proposal':{'kind':'act','candidate_id':c['id'],'args':{'amount':1}}},{}
        r=ask(self.root,self.id,w,'先取一点水自用，暂时不工作。',provider)
        self.assertEqual(self.rev(w),base)
        self.assertFalse(r['action_executed'])
        self.assertEqual(r['proposal']['action'],{'kind':'civ_harvest','resource':'water','amount':1})
        c=editor.confirm(self.root,self.id,w,r['proposal']['token'],base)
        self.assertEqual(c['status'],'confirmed')
        self.assertTrue(c['action_executed'])
        self.assertEqual(c['result']['statuses'],['accepted'])
        self.assertEqual(self.rev(w),base+1)
        self.assertEqual(editor.confirm(self.root,self.id,w,r['proposal']['token'],base),c)
        self.assertEqual(self.rev(w),base+1)
        with self.assertRaises(ValueError):editor.undo(self.root,self.id,w,c['id'],self.rev(w))
        self.assertEqual(self.rev(w),base+1)

    def test_request_id_failed_not_automatically_rebilled(self):
        w=self.world(self.id);calls=[]
        def bad(*a):calls.append(1);raise TimeoutError()
        with self.assertRaises(TimeoutError):ask(self.root,self.id,w,'世界怎么样？',bad,'request123')
        with self.assertRaises(ValueError):ask(self.root,self.id,w,'世界怎么样？',bad,'request123')
        self.assertEqual(calls,[1])
        self.assertEqual(history(self.root,self.id)['messages'],[])

    def test_real_ane_rewrite_uses_confirmed_notes_and_preserves_original(self):
        w=self.world(self.id)
        self.approve(w,self.id,'direction','表达简洁，描述已知的日常处境。')
        self.approve(w,self.id,'setting','未来可探索互助，但不保证人物接受。')
        # Actual deterministic world settlement: only a harvests, all other
        # independent synthetic NPC replies wait. No model API.
        w.kernel.step(None,autonomous=True,force_actor='a',batch_decide=lambda packets:[
          {'action':{'kind':'civ_harvest','resource':'water','amount':1} if p['actor']=='a' else {'kind':'wait'},'beliefs':[]}
          for p in packets])
        rev=self.rev(w);source=narrative.digest(w.kernel.records()[:rev]);before=w.kernel.records()
        st=Studio(self.root/'reader.db');self.addCleanup(st.close)
        prefs=Settings(perspective='第二人称',psychology='关闭')
        observed=[]
        def writer(inst,payload,limit):
            if inst==GEN:
                # Actual persisted directives are supplied to future generation;
                # they are not included as source facts or independent review.
                ac=payload.get('author_context',{})
                observed.append(ac)
                self.assertEqual(ac['direction'],['表达简洁，描述已知的日常处境。'])
                self.assertEqual(ac['setting'],['未来可探索互助，但不保证人物接受。'])
                self.assertNotIn('未来可探索互助',json.dumps(payload['facts'],ensure_ascii=False))
                h=next(f for f in payload['facts'] if f['phase']=='current' and f['kind']=='civ_harvest')
                loc=next(f for f in payload['facts'] if f['kind']=='location')
                refs=[h['id'],loc['id']]
                text='你取了一份水。你此时还在这里。' if ac.get('rewrite_instruction') else '你在这里取了一份水。'
                # Preserve any actual delivered observation verbatim.
                for obs in (f for f in payload['facts'] if f['phase']=='current' and f['kind']=='observation'):
                    refs.append(obs['id']);text+='有消息尚未证实：{{Q:'+obs['id']+'}}。'
                return {'paragraphs':[{'refs':refs,'text':text}]},{}
            self.assertEqual(inst,REVIEW)
            self.assertNotIn('author_context',payload)
            return {'checks':[{'index':j,'refs':x['refs'],'pass':True,'issues':[]} for j,x in enumerate(payload['paragraphs'])]},{}
        kwargs=dict(settings=prefs,provider=writer,config={'review_mode':'严格','max_calls':2},force=True)
        original=render_episode(st,w.kernel,self.id,'reader','a',after=rev-1,through=rev,
                                author_context=editor.author_context(self.root,self.id),**kwargs)
        self.assertIn(original['literary_status'],('reviewed','verified'),original)
        p=editor.preview(self.root,self.id,w,{'kind':'rewrite','text':'把取水动作单独成句，保持事实。'})
        self.assertIsNone(editor.rewrite_override(self.root,self.id,rev,source))
        def rewrite(world,seq,instruction,context):
            self.assertEqual(seq,rev)
            return render_episode(st,world.kernel,self.id,'reader','a',after=seq-1,through=seq,
                                  author_context=context,rewrite_instruction=instruction,**kwargs)
        c=editor.confirm(self.root,self.id,w,p['token'],rev,rewriter=rewrite)
        self.assertEqual(c['status'],'confirmed')
        self.assertIn('rewrite_instruction',observed[-1])
        redo=editor.rewrite_override(self.root,self.id,rev,source)
        self.assertNotEqual(redo['text'],original['text'])
        original_row=st.db.execute('SELECT result FROM ane_passage WHERE id=?',(original['passage_id'],)).fetchone()
        self.assertEqual(json.loads(original_row[0])['text'],original['text'])
        self.assertEqual(w.kernel.records(),before)
        editor.undo(self.root,self.id,w,c['id'],rev)
        self.assertIsNone(editor.rewrite_override(self.root,self.id,rev,source))
        self.assertEqual(w.kernel.records(),before)
        invalid=editor.preview(self.root,self.id,w,{'kind':'rewrite','text':'改写。'})
        with self.assertRaises(ValueError):
            editor.confirm(self.root,self.id,w,invalid['token'],rev,
              rewriter=lambda *a:{'literary_status':'reviewed','text':'伪造','source_hash':'wrong','through':rev})
        self.assertIsNone(editor.rewrite_override(self.root,self.id,rev,source))

    def test_actual_old_chapter_undo_blocked_and_current_receipt_prefix_exact(self):
        from genesis_system import system_command
        w=LiteWorld(self.root/('c'*32+'.sqlite'),offline=True);self.addCleanup(w.close);wid='c'*32
        initialize(w,propose('合成宗门。',{'family':'东方仙侠','subgenre':'宗门收徒','system':True,'character':{'name':'林舟','identity':'宗门创立者'}}),confirmed=True)
        w.player_turn('a',{'kind':'wait'},self.rev(w));target=self.rev(w);fingerprint=editor._fingerprint(w,target)
        def writer(world,seq,instruction,context):
            # Local test protocol response for the actual immutable chapter.
            return {'literary_status':'verified','through':seq,'source_hash':editor._fingerprint(world,seq),'text':'已结算的等待结束。'}
        p=editor.preview(self.root,wid,w,{'kind':'rewrite','text':'整理已结算的这一章。'})
        c=editor.confirm(self.root,wid,w,p['token'],p['revision'],rewriter=writer)
        self.assertEqual((c['target_revision'],c['target_source']),(target,fingerprint))
        # Actual system receipt moves the world revision, but not the chapter.
        system_command(w,'a','synthetic-editor-receipt',self.rev(w),'claim','starter')
        self.assertGreater(self.rev(w),target);ledger=w.kernel.records()
        u=editor.undo(self.root,wid,w,c['id'],self.rev(w))
        self.assertEqual((u['target_revision'],u['target_source']),(target,fingerprint))
        self.assertIsNone(editor.rewrite_override(self.root,wid,target,fingerprint))
        self.assertEqual(w.kernel.records(),ledger)
        p2=editor.preview(self.root,wid,w,{'kind':'rewrite','text':'保留事实，重新整理。'})
        c2=editor.confirm(self.root,wid,w,p2['token'],p2['revision'],rewriter=writer)
        original=editor.rewrite_override(self.root,wid,target,fingerprint)
        w.player_turn('a',{'kind':'wait'},self.rev(w))
        afterwards=w.kernel.records()
        with self.assertRaisesRegex(ValueError,'旧章节'):
            editor.undo(self.root,wid,w,c2['id'],self.rev(w))
        self.assertEqual(editor.rewrite_override(self.root,wid,target,fingerprint),original)
        self.assertEqual(w.kernel.records(),afterwards)
        found=next(x for x in editor.status(self.root,wid)['edits'] if x['id']==c2['id'])
        self.assertEqual(found['status'],'confirmed')
if __name__=='__main__':unittest.main(verbosity=2)
