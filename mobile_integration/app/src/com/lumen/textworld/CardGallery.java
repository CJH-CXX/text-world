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
