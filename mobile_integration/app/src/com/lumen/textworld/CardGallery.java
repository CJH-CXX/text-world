package com.lumen.textworld;
import android.view.Gravity;
import android.widget.*;
import java.util.*;
import org.json.JSONObject;

/** Paginated read-only gallery. A historical card belongs to the revision
 * shown beside it; no historical action button ever executes. */
final class CardGallery {
    private static final int PAGE=6;
    private CardGallery(){}
    static List<WorldDetailCard> parsed(JSONObject dto,long revision){
        if(dto==null)return Collections.emptyList();
        return WorldDetailCard.parseCatalogue(dto,"a",revision);
    }
    /** Validated, category-scoped facts. Keep details lazy, with no revision IDs
     * or generated action bindings visible in the reader's archive. */
    static void addArchive(MainActivity a,LinearLayout parent,List<WorldDetailCard> cards){
        if(cards.isEmpty())return;
        a.section("详细记录");
        LinearLayout list=a.col();parent.addView(list);
        CardRenderer renderer=new CardRenderer(a,a.palette);
        String world=a.current;long revision=a.view.optLong("revision");
        int[] page={0};Runnable[] draw={null};
        draw[0]=()->{
            list.removeAllViews();
            int first=page[0]*PAGE,end=Math.min(cards.size(),first+PAGE);
            for(int i=first;i<end;i++){
                WorldDetailCard c=cards.get(i);
                LinearLayout row=a.row();row.setMinimumHeight(a.dp(48));
                TextView name=a.text(CardRenderer.displayName(c.title),16,
                        CardRenderer.showGrade(c)?CardRenderer.rarityColor(a.palette,c.tier):a.TEXT);
                a.flex(row,name);
                TextView sub=a.text(c.statusLabel,12,a.MUTED);sub.setGravity(Gravity.END);
                sub.setMaxWidth(a.dp(120));row.addView(sub,-2,-2);
                row.addView(a.space(12));TextView arrow=a.text("›",19,a.MUTED);row.addView(arrow,-2,-2);
                a.pad(row,2,5);row.setBackground(a.ripple(android.graphics.Color.TRANSPARENT,5));
                row.setFocusable(true);row.setContentDescription(CardRenderer.displayName(c.title)+"，"+c.statusLabel+"，展开详情");
                LinearLayout detail=a.col();list.addView(row);list.addView(detail);a.line(list);
                a.click(row,()->{
                    if(!"panel".equals(a.page)||!world.equals(a.current)||a.view==null||revision!=a.view.optLong("revision"))return;
                    boolean open=detail.getChildCount()!=0;detail.removeAllViews();
                    if(!open)a.margin(detail,renderer.renderArchive(c),4,8);
                    arrow.setText(open?"›":"⌄");
                    row.setContentDescription(CardRenderer.displayName(c.title)+"，"+c.statusLabel+(open?"，展开详情":"，收起详情"));
                });
            }
            if(cards.size()>PAGE){
                LinearLayout nav=a.row();
                Button prev=a.btn("上一页",()->{page[0]--;draw[0].run();});prev.setEnabled(page[0]>0);
                Button next=a.btn("下一页",()->{page[0]++;draw[0].run();});next.setEnabled(end<cards.size());
                nav.addView(prev,-2,-2);TextView n=a.text((first+1)+"–"+end+" / "+cards.size(),12,a.MUTED);
                n.setGravity(Gravity.CENTER);a.flex(nav,n);nav.addView(next,-2,-2);a.margin(list,nav,6,2);
            }
        };
        draw[0].run();
    }
    static void add(MainActivity a,LinearLayout parent,JSONObject dto,long revision,boolean featured,Set<String> exclude,String heading){
        if(dto==null)return;
        final List<WorldDetailCard> cards;
        try{
            cards=new ArrayList<>(parsed(dto,revision));
            if(exclude!=null&&!exclude.isEmpty())cards.removeIf(c->exclude.contains(c.ref));
        }catch(RuntimeException e){a.margin(parent,a.text("详情卡数据未通过本机校验，未显示。",12,a.WARNING),4,5);return;}
        if(cards.isEmpty())return;
        LinearLayout box=a.col();box.setBackground(a.bg(a.TINT,13));a.pad(box,11,9);
        LinearLayout head=a.row();a.flex(head,a.label(heading+" · "+cards.size()+" 张",14,a.ACCENT));
        TextView revisionLabel=a.text("记录 "+revision,11,a.MUTED);revisionLabel.setGravity(Gravity.END);head.addView(revisionLabel);
        box.addView(head);
        LinearLayout content=a.col();box.addView(content);
        CardRenderer renderer=new CardRenderer(a,a.palette);
        Button toggle=a.btn("展开全部详情",()->{});
        int[] page={0};boolean[] open={false};
        Runnable[] show={null};show[0]=()->{
            content.removeAllViews();
            if(!open[0]){
                if(featured){
                    WorldDetailCard pick=null;
                    for(WorldDetailCard c:cards)if(c.hasModelText){pick=c;break;}
                    if(pick==null)for(WorldDetailCard c:cards)if(c.status==WorldDetailCard.Status.OBSERVED){pick=c;break;}
                    if(pick==null)pick=cards.get(0);
                    a.margin(content,renderer.render(pick,null),5,4);
                }
                toggle.setText("展开全部 "+cards.size()+" 张");return;
            }
            int first=page[0]*PAGE,end=Math.min(cards.size(),first+PAGE);
            for(int i=first;i<end;i++)a.margin(content,renderer.render(cards.get(i),null),5,5);
            if(cards.size()>PAGE){
                LinearLayout nav=a.row();Button prev=a.btn("上一页",()->{page[0]--;show[0].run();});prev.setEnabled(page[0]>0);
                Button next=a.btn("下一页",()->{page[0]++;show[0].run();});next.setEnabled(end<cards.size());
                nav.addView(prev,-2,-2);TextView count=a.text((first+1)+"–"+end+" / "+cards.size(),12,a.MUTED);count.setGravity(Gravity.CENTER);a.flex(nav,count);nav.addView(next,-2,-2);a.margin(content,nav,4,0);
            }
            toggle.setText("收起详情");
        };
        toggle.setOnClickListener(v->{if(a.busy)return;open[0]=!open[0];page[0]=0;show[0].run();});
        a.margin(box,toggle,5,0);show[0].run();a.margin(parent,box,8,9);
    }
}
