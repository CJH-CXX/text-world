"""Compile-independent source/UI wiring assertions. A real KVM viewport still needs device smoke."""
from pathlib import Path
import unittest

BASE=Path(__file__).resolve().parents[1]/'app/src/com/lumen/textworld'
STORY=(BASE/'StoryFlow.java').read_text()
MAIN=(BASE/'MainActivity.java').read_text()
CARD=(BASE/'CardRenderer.java').read_text()

def section(source,start,end):
    a=source.index(start);b=source.index(end,a);return source[a:b]

class Contract(unittest.TestCase):
    def test_no_automatic_scroll_to_latest(self):
        # Only deliberate toolbar / active-tab gestures may jump to the end.
        self.assertEqual(STORY.count('fullScroll(View.FOCUS_DOWN)'),1)
        self.assertEqual(STORY.count('latest()'),1)  # declaration only
        self.assertIn('story::latest',MAIN)
        self.assertIn('restoreOffset(Math.max(0,offset))',STORY)
        self.assertNotIn('scrollTo(0,Integer.MAX_VALUE)',STORY)
        self.assertIn('reader_scroll',STORY)
    def test_user_submitted_turn_anchor_is_one_shot(self):
        helper=section(STORY,'private void revealSubmittedTurn(','private void drawTurns()')
        self.assertIn('scopedWorld.equals(world)',helper)
        self.assertIn('page.equals(a.page)',helper)
        self.assertIn('anchor.isAttachedToWindow()',helper)
        self.assertIn('anchor.getLocationInWindow',helper)
        self.assertIn('viewport.scrollTo(0,Math.max(0,y))',helper)
        submit=section(STORY,'private void submit(JSONObject args,String words,boolean typed,Plan plan,PracticeGoalProtocol.Preview goal)','private void checkAction(')
        self.assertIn('revealSubmittedTurn(focus,"reader")',submit)
        ask=section(STORY,'private void ask(','private void checkAdvice()')
        self.assertIn('revealSubmittedTurn(pendingLabel==null?null:(View)pendingLabel.getParent(),"advisor")',ask)
        stream=section(STORY,'private void onStream(','private void pendingBubble(')
        self.assertNotIn('revealSubmittedTurn',stream)
        self.assertNotIn('scrollTo(',stream)
        self.assertEqual(STORY.count('revealSubmittedTurn('),3)
    def test_continuous_novel(self):
        passage=section(STORY,'private void passage(','private void append(')
        self.assertNotIn('setBackground',passage)
        self.assertIn('ReadingPolicy.blocks',passage)
        self.assertIn('setLineSpacing(0,a.readingScale())',passage)
        pending=section(STORY,'private void pendingBubble(','private void redrawGame')
        self.assertNotIn('setBackground(a.bg(a.CARD',pending)
        append=section(STORY,'private void append(','void restyle')
        self.assertNotIn('detailsVisible',append)
        self.assertNotIn('a.text(editorial',append)
        self.assertNotIn('a.text(outcome',append)
        self.assertIn('ReadingPolicy.failureNotice',append)
    def test_no_full_gallery_even_after_details_or_legacy_history(self):
        draw=section(STORY,'private void drawTurns()','private ArrayList<JSONObject> systemItems()')
        self.assertIn('ReadingPolicy.referenced',draw)
        self.assertNotIn('renderer.render(pick',draw)
        self.assertNotIn('CardGallery.add',draw)
        self.assertNotIn('detailsVisible',STORY)
        self.assertNotIn('cards_warning',draw)
        self.assertIn('ReadingPolicy.readerEvent(card)',draw)
        self.assertIn('smallLink("世界档案",a.MUTED,()->a.screen("panel"))',STORY)
        self.assertIn('Math.max(0,2-(systemEnd-next))',draw)
        self.assertNotIn('renderCompact',draw)
        self.assertNotIn('renderCompact',section(STORY,'private void systemBubble(','private void claimSystem('))
        self.assertIn('if(showGrade(data))',CARD)
        self.assertIn('privateNpcAsset(data,row)',CARD)
        self.assertNotIn('模型声明参考',CARD)
    def test_ordinary_direct_and_prechecked_plan(self):
        single=section(STORY,'private void chooseSingle(','private void confirmPlan()')
        self.assertIn('if(ReadingPolicy.needsConfirmation(item))',single)
        self.assertIn('}else send.run();',single)
        self.assertIn('scene_plan_preview',STORY)
        self.assertIn('plan_token',STORY)
        self.assertIn('plan_index',STORY)
        self.assertIn('plan_continue',STORY)
        self.assertNotIn('new AlertDialog.Builder',section(STORY,'private void confirmPlan()','private void submit('))
    def test_history_upgrade(self):
        self.assertIn('story-transcript.db",null,4',STORY)
        self.assertIn('chapter_through INTEGER DEFAULT 0',STORY)
        self.assertIn("chapter_refs TEXT DEFAULT ''",STORY)
        self.assertIn('missed&&!sameChapter',STORY)

if __name__=='__main__':unittest.main()
