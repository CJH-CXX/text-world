package com.lumen.textworld;
import android.os.Looper;
import android.view.*;
import android.widget.*;
import java.time.Duration;
import java.util.*;
import org.json.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=35,qualifiers="zh-rCN-w390dp-h844dp-port-xxhdpi")
public class ArchiveUiTest {
    MainActivity a;
    void settle()throws Exception {
        for(int i=0;i<500;i++){
            Shadows.shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(150));
            if(!a.busy){
                Shadows.shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(150));
                if(!a.busy)return;
            }
            Thread.sleep(20);
        }
        fail("Activity did not settle");
    }
    View find(View v,String text){
        if((v instanceof TextView&&text.equals(((TextView)v).getText().toString()))||text.equals(String.valueOf(v.getContentDescription())))return v;
        if(v instanceof ViewGroup){ViewGroup g=(ViewGroup)v;
            for(int i=0;i<g.getChildCount();i++){View found=find(g.getChildAt(i),text);if(found!=null)return found;}
        }
        return null;
    }
    void click(View v,String text)throws Exception{
        View hit=find(v,text);assertNotNull(text,hit);assertTrue("click "+text,hit.performClick());settle();
    }
    String selected(){
        for(ArchiveSections.Category c:ArchiveSections.Category.values()){
            View node=find(a.sections,c.title);
            if(node!=null&&node.isSelected())return c.title;
        }
        return "";
    }
    void tab(ArchiveSections.Category c)throws Exception{
        if(!selected().equals(c.title))click(a.sections,c.title);
        assertEquals("panel",a.page);assertEquals(c.title,selected());
    }
    void systemShortcuts()throws Exception{
        click(a.root,"系统");
        assertNotNull(find(a.body,"任务"));assertNotNull(find(a.body,"商城"));
        click(a.body,"商城");
        Shadows.shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(700));
        int pos=a.scroll.getScrollY();assertTrue("商城 shortcut should scroll to the real section",pos>0);
        click(a.root,"剧情互动");click(a.root,"系统");
        assertEquals("system scroll restored in same world",pos,a.scroll.getScrollY());
        click(a.root,"剧情互动");
        System.out.println("PASS real system shortcuts and position retention");
    }
    void readerAnchor()throws Exception{
        click(a.root,"返回剧情");
        a.body.removeAllViews();
        for(int i=0;i<16;i++){
            TextView old=a.text("已读章节 "+i+" 这里是之前阅读过的小说正文。",18,a.TEXT);
            old.setMinHeight(a.dp(105));a.body.addView(old);
        }
        LinearLayout next=a.col();a.body.addView(next);
        next.addView(a.text("新的回复从这里开始",18,a.TEXT));
        TextView longReply=a.text("新的长篇正文",18,a.TEXT);longReply.setMinHeight(a.dp(1300));next.addView(longReply);
        a.root.requestLayout();settle();a.scroll.scrollTo(0,0);
        java.lang.reflect.Method reveal=StoryFlow.class.getDeclaredMethod("revealSubmittedTurn",View.class,String.class);
        reveal.setAccessible(true);reveal.invoke(a.story,next,"reader");settle();
        int[] xy=new int[2],top=new int[2];next.getLocationInWindow(xy);a.scroll.getLocationInWindow(top);
        assertTrue("new turn must align to the top",Math.abs(xy[1]-top[1]-a.dp(8))<=a.dp(6));
        int y=a.scroll.getScrollY();assertTrue(y>0);
        longReply.setMinHeight(a.dp(2200));a.root.requestLayout();settle();
        assertEquals("stream growth must not move viewport",y,a.scroll.getScrollY());
        a.screen("reader");settle();
        System.out.println("PASS actual Activity start-of-turn anchor and preserved viewport during text growth");
    }
    void readerNoSnapshots(String before)throws Exception{
        assertEquals("reader",a.page);
        List<WorldDetailCard> catalogue=WorldDetailCard.parseCatalogue(a.view.getJSONObject("display_cards"),"a",a.view.getInt("revision"));
        assertTrue("screenshot-like state catalogue needs at least eight real cards",catalogue.size()>=8);
        for(String forbidden:new String[]{"本回合详情","当前已知详情","小说化表达","已记录属性","模型解说 · 未核验","稀有度未评定"})
            assertNull(forbidden,find(a.body,forbidden));
        // Exercise the exact old '详情' position. It now enters the separate archive.
        click(a.body,"世界档案");
        assertEquals("panel",a.page);
        assertNotNull(find(a.body,"顾南"));
        click(a.root,"返回剧情");
        assertEquals("reader",a.page);
        assertNull(find(a.body,"本回合详情"));
        assertNull(find(a.body,"当前已知详情"));
        assertEquals(before,a.view.toString());
        Map<String,String> names=new HashMap<>();names.put("coded_item","Moonstone");
        String delta=ReaderLine.delta(new JSONObject().put("下品灵石",4).put("白银（两）",-2)
                .put("herbs",1).put("tw_merit",-1).put("unknown_sku",3).put("private_灵石",5).put("coded_item",6),"",names);
        assertTrue(delta.contains("下品灵石 +4"));assertTrue(delta.contains("白银（两） -2"));
        assertTrue(delta.contains("药草 +1"));assertTrue(delta.contains("贡献点 -1"));
        assertTrue(delta.contains("Moonstone +6"));assertTrue(delta.contains("物品 +3"));assertTrue(delta.contains("物品 +5"));
        assertFalse(delta.contains("unknown_sku"));assertFalse(delta.contains("private_灵石"));
        assertTrue(ReaderLine.shopNames(a.view,"not-current-world").isEmpty());
        JSONObject studied=new JSONObject().put("title","已使用物品")
            .put("delta",new JSONObject().put("coded_item",-1))
            .put("effect",new JSONObject().put("kind","knowledge").put("topic","herbal_knowledge"));
        assertEquals("Moonstone -1　研读 · 药草知识",ReaderLine.receipt(studied,names));
        System.out.println("PASS actual reader keeps eight-card catalogue out of prose, separate archive shortcut, masked internal receipt labels");
    }
    @Test public void realArchive()throws Exception{
        PanelTransport.start();
        ActivityController<MainActivity> host=null;
        try{
            host=Robolectric.buildActivity(MainActivity.class);a=host.get();
            a.getPreferences(0).edit().putBoolean("remember_key",false).putBoolean("restore_online",false).commit();
            host.setup();settle();
            assertEquals("松风门",a.view.optString("title"));String first=a.current;
            String before=a.view.toString();int rev=a.view.getInt("revision");
            readerNoSnapshots(before);
            systemShortcuts();
            click(a.root,"人物与世界档案");
            assertEquals("人物",selected());
            assertNotNull(find(a.body,"顾南"));
            assertNull(find(a.body,"回顾已知事件"));
            java.util.List<WorldDetailCard> cards=WorldDetailCard.parseCatalogue(a.view.getJSONObject("display_cards"),"a",rev);
            List<ArchiveSections.Category> expected=ArchiveSections.available(a.view,a.view.getJSONObject("panel").getJSONArray("panels"),cards,false);
            for(ArchiveSections.Category c:ArchiveSections.Category.values())
                assertEquals("Dynamic category "+c,expected.contains(c),find(a.sections,c.title)!=null);
            for(ArchiveSections.Category c:expected){
                tab(c);
                if(c!=ArchiveSections.Category.WORLD){
                    assertNull("world manager must not spill",find(a.body,"导出本世界备份"));
                }
                for(WorldDetailCard card:cards){
                    String label=CardRenderer.displayName(card.title)+"，"+card.statusLabel+"，展开详情";
                    View hit=find(a.body,label);
                    if(ArchiveSections.cardCategory(card.kind)!=c)assertNull("cross-category card: "+label,hit);
                }
            }
            tab(ArchiveSections.Category.PEOPLE);
            WorldDetailCard pick=cards.stream().filter(c->c.kind==WorldDetailCard.Kind.CHARACTER).findFirst().get();
            String label=CardRenderer.displayName(pick.title)+"，"+pick.statusLabel;
            click(a.body,label+"，展开详情");
            assertNotNull(find(a.body,label+"，收起详情"));
            click(a.body,label+"，收起详情");
            assertNotNull(find(a.body,label+"，展开详情"));
            tab(ArchiveSections.Category.WORLD);
            assertNotNull(find(a.body,"导出本世界备份"));assertNotNull(find(a.body,"回顾已知事件"));
            assertEquals(rev,a.view.getInt("revision"));
            assertEquals(before,a.view.toString());
            click(a.root,"返回剧情");click(a.root,"人物与世界档案");
            assertEquals("世界",selected()); // same world retains selected category
            // Read another real world through the existing world switching entry point.
            JSONObject shelf=PanelTransport.snapshot("shelf");
            JSONArray list=shelf.getJSONArray("worlds");
            String second=list.getJSONObject(1).getString("id");
            a.open(second);settle();assertEquals(second,a.current);
            click(a.root,"人物与世界档案");
            assertEquals("人物",selected());assertNull(find(a.body,"顾南"));assertNotNull(find(a.body,"苏言"));
            a.open(first);settle();click(a.root,"人物与世界档案");assertEquals("人物",selected());
            assertNotNull(find(a.body,"顾南"));assertNull(find(a.body,"苏言"));
            readerAnchor();
            assertEquals(0,PanelTransport.wire);
            System.out.println("PASS actual archive navigation, category isolation, expand/collapse, management, same-world selection, two-world reset, no ledger change");
        }finally{
            if(host!=null)host.pause().stop().destroy();PanelTransport.finish();
        }
    }
}
