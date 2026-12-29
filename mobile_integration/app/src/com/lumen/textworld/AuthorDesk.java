package com.lumen.textworld;

import android.graphics.Color;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.*;
import static com.lumen.textworld.MainActivity.obj;

/** Author workspace. The only writable routes here are preview/adopt/revert/discard.
 * No player actions, character choices or changes to the immutable event log. */
final class AuthorDesk {
    private final MainActivity a;
    private final StoryFlow owner;
    private final Map<String,String> drafts=new LinkedHashMap<>();
    private int pageSize=12;
    AuthorDesk(MainActivity a,StoryFlow owner){this.a=a;this.owner=owner;}
    private TextView link(String title,int ink,Runnable run){
        TextView item=a.text(title,14,ink);item.setMinHeight(a.dp(46));
        item.setGravity(Gravity.CENTER_VERTICAL);a.pad(item,2,5);
        item.setBackground(a.ripple(Color.TRANSPARENT,5));a.click(item,run);return item;
    }
    private boolean valid(JSONObject c){
        return c!=null&&Arrays.asList("setting","direction","title").contains(c.optString("kind"))
                &&c.optString("token").matches("[0-9a-f]{32}");
    }
    private String label(String kind){
        switch(kind){
            case "title":return "世界名称";
            case "direction":return "叙事方向";
            case "rewrite":return "正文重写";
            default:return "世界设定";
        }
    }
    private void pair(LinearLayout host,TextView first,TextView second){
        LinearLayout row=a.row();a.flex(row,first);row.addView(second,-2,-2);host.addView(row);
    }
    void render(JSONObject data,boolean history){
        if(data==null){a.caption("正在等待本世界的设定记录。");return;}
        if(history){records(data.optJSONArray("edits"));return;}
        a.margin(a.body,a.text("已采纳的设定用于后续叙事，既有经历不会被改写。",13,a.MUTED),9,2);
        LinearLayout top=a.row();
        a.flex(top,link("新增设定",a.ACCENT,()->edit("setting",null,null,"")));
        top.addView(link("叙事方向",a.MUTED,()->edit("direction",null,null,"")),-2,-2);
        top.addView(a.space(16));
        top.addView(link("改名",a.MUTED,()->edit("title",null,null,a.view.optString("title"))),-2,-2);
        a.body.addView(top);a.line(a.body);
        pending(data,false);
        JSONArray active=data.optJSONArray("active");
        a.section("正式设定");
        if(active==null||active.length()==0)a.caption("尚未补充设定。随时可以从讨论中采纳新想法。");
        if(active!=null)for(int i=active.length()-1;i>=0;i--){
            JSONObject c=active.optJSONObject(i);if(!valid(c))continue;
            String text=c.optString("text");
            TextView summary=a.text(label(c.optString("kind"))+"  ·  版本 "+c.optInt("version"),12,a.MUTED);
            pair(a.body,summary,link("修改",a.ACCENT,()->edit(c.optString("kind"),c.optString("token"),null,text)));
            a.margin(a.body,a.text(text,16,a.TEXT),0,12);a.line(a.body);
        }
        JSONObject panel=a.view.optJSONObject("panel");
        JSONArray pending=panel==null?null:panel.optJSONArray("pending_rules");
        if(pending!=null&&pending.length()>0){
            a.section("尚未确定");
            for(int i=0;i<pending.length();i++){
                String text=pending.optString(i).trim();if(text.isEmpty())continue;
                a.body.addView(link(text,a.TEXT,()->owner.discuss(text)));
            }
        }
        if(!a.busy){
            a.section("已发生的事实");
            a.body.addView(link("回顾角色已知的事件",a.ACCENT,()->a.screen("history")));
        }
    }
    void pending(JSONObject data,boolean compact){
        JSONArray drafts=data==null?null:data.optJSONArray("pending");if(drafts==null)return;
        int shown=0;
        for(int i=drafts.length()-1;i>=0;i--){
            JSONObject c=drafts.optJSONObject(i);
            if(!valid(c)){
                if(!compact&&c!=null&&"act".equals(c.optString("kind"))){
                    a.caption("旧版的角色行动不能在这里执行。请从剧情页重新选择。");
                    a.body.addView(link("放弃旧行动提案",a.MUTED,()->send("discard",c,null,null)));
                }
                continue;
            }
            if(shown++==0)a.section("讨论中的提案");
            String kind=c.optString("kind"),text=c.optString("text");
            a.margin(a.body,a.label(label(kind),13,a.ACCENT),8,6);
            a.margin(a.body,a.text(text,16,a.TEXT),0,6);
            JSONObject review=c.optJSONObject("review");
            boolean stale=c.optInt("revision")!=a.view.optInt("revision");
            boolean allowed=review!=null&&Boolean.TRUE.equals(review.opt("allowed"))&&!stale;
            String note=stale?"剧情有新进展，请重新预览后再采纳。":
                review==null?"旧版提案需要重新预览。":review.optString("impact");
            if(!allowed&&!stale&&review!=null&&review.optJSONArray("issues")!=null)
                note=android.text.TextUtils.join(" ",MainActivity.strs(review.optJSONArray("issues")));
            a.margin(a.body,a.text(note,13,allowed?a.MUTED:a.WARNING),0,4);
            Runnable revise=()->edit(kind,c.optString("replaces",""),c.optString("token"),text);
            if(allowed)
                pair(a.body,link("采纳设定",a.ACCENT,()->send("setting_adopt",c,null,null)),
                        link("继续讨论",a.TEXT,()->owner.discuss(text)));
            else a.body.addView(link("继续讨论",a.ACCENT,()->owner.discuss(text)));
            pair(a.body,link(stale||review==null?"重新预览":"修改提案",a.TEXT,revise),
                    link("放弃提案",a.MUTED,()->send("discard",c,null,null)));
            a.line(a.body);
            if(compact)break;
        }
    }
    private void records(JSONArray list){
        if(list==null||list.length()==0){a.caption("你采纳、修改、放弃或撤销的设定会留在这里。");return;}
        for(int i=list.length()-1;i>=Math.max(0,list.length()-pageSize);i--){
            JSONObject c=list.optJSONObject(i);if(c==null)continue;
            if(!valid(c)&&!"rewrite".equals(c.optString("kind")))continue;
            boolean active=c.optBoolean("undoable");
            String what=label(c.optString("kind"));
            a.margin(a.body,a.text(what+"  ·  版本 "+c.optInt("version")+"  ·  "+c.optString("status_label"),13,active?a.ACCENT:a.MUTED),15,6);
            a.margin(a.body,a.text(c.optString("text"),15,a.TEXT),1,6);
            if(active&&valid(c)){
                String verb=c.has("replaces")?"恢复上一版":"撤销此项";
                a.body.addView(link(verb,a.ACCENT,()->ReadingActionSheet.confirm(a,verb+"？",
                    Collections.singletonList(c.optString("text")),"只改变之后使用的设定，保留原有剧情与资源。",verb,
                    ()->send("setting_revert",c,null,null))));
            }
            if(active&&"rewrite".equals(c.optString("kind")))a.caption("可在剧情页的重写面板核对当前章节。");
            a.line(a.body);
        }
        if(pageSize<list.length())a.body.addView(link("查看更早的变更",a.ACCENT,()->{pageSize+=12;owner.showDesk(2);}));
    }
    private void edit(String kind,String replaces,String revises,String initial){
        String world=a.current;
        String key=world+"|"+kind+"|"+replaces+"|"+revises;
        class Draft extends ReaderSheet {
            final Editor field;
            Draft(){
                super(AuthorDesk.this.a,AuthorDesk.this.label(kind));
                field=new Editor("设定内容","写下希望从今后采用的约定……","title".equals(kind)?80:600,
                        drafts.getOrDefault(key,initial),this::changed);
                body.addView(field.area);
                feedback("title".equals(kind)?"书架与阅读页将使用这个名称。":"建议一条提案只写一个主题。采纳前可以修改。",false);
                changed();
            }
            void changed(){
                String value=field.value();drafts.put(key,value);
                while(drafts.size()>40)drafts.remove(drafts.keySet().iterator().next());
                action("预览设定",field.valid()?()->{
                    if(!world.equals(a.current)||a.busy)return;
                    JSONObject q=obj("kind",kind,"text",value);
                    send("setting_preview",q,replaces,revises);
                    close();
                }:null);
            }
        }
        new Draft().open();
    }
    private void send(String operation,JSONObject card,String replaces,String revises){
        if(a.busy||a.view==null||!"advisor".equals(a.page))return;
        String world=a.current;int revision=a.view.optInt("revision");
        boolean preview="setting_preview".equals(operation);
        JSONObject q;
        if(preview){
            q=obj("op","advisor_setting_preview","id",world,"revision",revision,"proposal",card,
                    "replaces",replaces==null||replaces.isEmpty()?null:replaces,
                    "revises",revises==null||revises.isEmpty()?null:revises);
        }else q=obj("op","advisor_"+operation,"id",world,"revision",revision,"token",card.optString("token"),"confirmed",true);
        a.req(q,r->{
            if(!world.equals(r.optString("id"))||!world.equals(a.current)||revision!=r.optInt("revision")||
                !Boolean.FALSE.equals(r.opt("action_executed"))||r.optJSONObject("editor")==null)
                throw new IllegalStateException("设定回执与当前世界不一致");
            if(preview)drafts.remove(world+"|"+card.optString("kind")+"|"+replaces+"|"+revises);
            owner.authorResult(r,"setting_revert".equals(operation)?2:1);
            a.toast(preview?"提案待确认":"discard".equals(operation)?"已放弃提案":
                    "setting_revert".equals(operation)?"已回退设定":"已采纳设定");
        });
    }
}
