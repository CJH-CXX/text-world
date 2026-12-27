package com.lumen.textworld;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.drawable.StateListDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.List;

/**
 * One fixed, native, web-like inline information card. The caller supplies only
 * a validated CardDTO and (optionally) an independently authorized UI callback.
 * No HTML renderer, WebView, eval, model-provided styles, or inferred actions.
 */
public final class CardRenderer {
    private final Context context;
    private final ThemePalette theme;

    public CardRenderer(Context context,ThemePalette palette){
        if(context==null||palette==null)throw new IllegalArgumentException("卡片需要当前界面主题");
        this.context=context;this.theme=palette;
    }

    /** Pure color policy, independently testable across all palettes. */
    public static int rarityColor(ThemePalette palette,WorldDetailCard.Tier tier){
        if(tier==null||tier==WorldDetailCard.Tier.UNKNOWN)return palette.muted;
        final boolean light=palette.lightTheme;
        int preferred;
        switch(tier){
            case COMMON:preferred=light?0xff505d65:0xffc8d2d8;break;
            case UNCOMMON:preferred=light?0xff226c44:0xff80dba0;break;
            case RARE:preferred=light?0xff2557a8:0xff8abaff;break;
            case EPIC:preferred=light?0xff7545a6:0xffc5a6fa;break;
            case LEGENDARY:preferred=light?0xff815717:0xffefd083;break;
            default:return palette.muted;
        }
        int neutral=light?Color.BLACK:Color.WHITE;
        int[] surfaces=palette.surfaces();
        // Keep each hue as recognizable as the current (possibly custom)
        // palette permits. Text labels always carry the tier independently.
        for(int i=0;i<=100;i++){
            int c=ThemePalette.mix(preferred,neutral,i/100.0);
            if(ThemePalette.minimum(c,surfaces)>=ThemePalette.MIN_TEXT)return c;
        }
        for(int i=0;i<=100;i++){
            int c=ThemePalette.mix(preferred,palette.text,i/100.0);
            if(ThemePalette.minimum(c,surfaces)>=ThemePalette.MIN_TEXT)return c;
        }
        return palette.text;
    }

    /** A restrained tinted rarity chip, with contrast tested against its actual surface. */
    public static int rarityChip(ThemePalette p,WorldDetailCard.Tier tier){
        int fg=rarityColor(p,tier);
        for(int i=12;i>=0;i--){
            int surface=ThemePalette.mix(p.card,fg,i/100.0);
            if(ThemePalette.contrast(fg,surface)>=ThemePalette.MIN_TEXT
                    &&ThemePalette.contrast(p.text,surface)>=ThemePalette.MIN_TEXT
                    &&ThemePalette.contrast(p.muted,surface)>=ThemePalette.MIN_TEXT)return surface;
        }
        return p.card;
    }

    /** Only the host can supply an actual click callback; JSON cannot instantiate one. */
    public static final class ActionBinding {
        public final String label;
        public final boolean enabled;
        final Runnable onClick;
        public ActionBinding(String label,boolean enabled,Runnable onClick){
            if(label==null||label.trim().isEmpty()||label.codePointCount(0,label.length())>48
                    ||(enabled&&onClick==null))throw new IllegalArgumentException("无效的本机卡片操作");
            this.label=label;this.enabled=enabled;this.onClick=onClick;
        }
    }

    /** Typed progress is visualized only when both exact integer fields are present. */
    public static final class Progress {
        public final WorldDetailCard.Row current,target;
        public final long currentValue,targetValue;
        Progress(WorldDetailCard.Row c,WorldDetailCard.Row t){
            current=c;target=t;currentValue=c.integer();targetValue=t.integer();
        }
        public int permille(){
            if(currentValue>=targetValue)return 1000;
            return (int)Math.floor(1000.0*currentValue/targetValue);
        }
    }

    public static Progress progress(WorldDetailCard card){
        if(card.kind!=WorldDetailCard.Kind.TASK)return null;
        WorldDetailCard.Row c=card.row("current"),t=card.row("target");
        if(c==null||t==null||c.integer()==null||t.integer()==null||c.integer()<0||t.integer()<=0)
            return null;
        return new Progress(c,t);
    }

    // Group only stable, known fact keys. Unknown keys render as ordinary
    // attribute rows rather than being interpreted from prose.
    enum Group { DESCRIPTION,TAG,DETAIL,PROGRESS,COMMERCE,STOCK,VAULT,MATERIAL,REWARD,DELTA }
    static Group group(WorldDetailCard.Row row,WorldDetailCard.Kind kind){
        String key=row.key;
        if(row.type==WorldDetailCard.ValueType.TEXT&&("description".equals(key)||"summary".equals(key)
                ||"objective".equals(key)||"background".equals(key)||"detail".equals(key)
                ||"requirement".equals(key)||"setting".equals(key)||"public_goal".equals(key)))return Group.DESCRIPTION;
        if(row.type==WorldDetailCard.ValueType.TEXT&&("tags".equals(key)||key.startsWith("tag:")||key.startsWith("tag.")))
            return Group.TAG;
        if(kind==WorldDetailCard.Kind.TASK&&(key.equals("current")||key.equals("target")
                ||key.startsWith("progress_")||key.startsWith("progress.")))return Group.PROGRESS;
        if(key.startsWith("delta:"))return Group.DELTA;
        if(key.startsWith("reward:"))return Group.REWARD;
        if(key.startsWith("stock:"))return Group.STOCK;
        if(key.startsWith("vault:"))return Group.VAULT;
        if(key.startsWith("input:")||key.startsWith("output:"))return Group.MATERIAL;
        if(key.equals("unit_price")||key.equals("price")||key.equals("currency")||key.equals("stock")
                ||key.equals("quantity")||key.equals("amount")||key.equals("remaining")||key.equals("wage")
                ||key.equals("cash")||key.equals("balance")||key.equals("repayment")||key.equals("principal")
                ||key.equals("outstanding")||key.startsWith("inventory:"))
            return Group.COMMERCE;
        return Group.DETAIL;
    }

    private int dp(float x){return Math.round(x*context.getResources().getDisplayMetrics().density);}

    private LinearLayout vertical(){
        LinearLayout l=new LinearLayout(context);l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private LinearLayout horizontal(){
        LinearLayout l=new LinearLayout(context);l.setOrientation(LinearLayout.HORIZONTAL);
        l.setGravity(Gravity.CENTER_VERTICAL);return l;
    }

    private void pad(View v,int x,int y){v.setPadding(dp(x),dp(y),dp(x),dp(y));}

    private GradientDrawable shape(int color,int radius,int outline){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));
        if(outline!=Color.TRANSPARENT)d.setStroke(Math.max(1,dp(1)),outline);
        return d;
    }

    private TextView label(String value,int sp,int color,boolean bold){
        TextView text=new TextView(context);
        text.setAutoLinkMask(0);text.setLinksClickable(false);
        text.setText(value); // Plain text only; never Html.fromHtml/linkify.
        text.setTextSize(sp);text.setTextColor(color);
        text.setIncludeFontPadding(false);text.setLineSpacing(dp(3),1f);
        if(bold)text.setTypeface(Typeface.DEFAULT_BOLD);
        return text;
    }

    private void add(LinearLayout parent,View view,int top,int bottom){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);
        p.setMargins(0,dp(top),0,dp(bottom));parent.addView(view,p);
    }

    private View gap(int size){
        View v=new View(context);v.setLayoutParams(new LinearLayout.LayoutParams(dp(size),dp(size)));
        return v;
    }

    private TextView chip(String value,int foreground,int surface,int outline){
        TextView t=label(value,12,foreground,true);pad(t,8,5);
        t.setBackground(shape(surface,8,outline));return t;
    }

    private void divider(LinearLayout parent){
        View line=new View(context);line.setBackgroundColor(theme.edge);
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,Math.max(1,dp(.6f)));
        p.setMargins(0,dp(10),0,dp(10));parent.addView(line,p);
    }

    private void section(LinearLayout parent,String title){
        add(parent,label(title,12,theme.muted,true),8,4);
    }

    private void row(LinearLayout target,WorldDetailCard.Row row){
        String value=row.display();
        // An empty field is shown with a neutral dash, not an assertion that a
        // resource, number, or capability exists.
        if(value.isEmpty())value="—";
        TextView key=label(row.label,13,theme.muted,false);
        TextView val=label(value,15,theme.text,row.type==WorldDetailCard.ValueType.INT);
        if(value.codePointCount(0,value.length())>21||value.contains("\n")
                ||row.label.codePointCount(0,row.label.length())>10){
            add(target,key,3,2);add(target,val,0,5);
        }else{
            LinearLayout line=horizontal();
            line.addView(key,new LinearLayout.LayoutParams(0,-2,1));
            val.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);
            line.addView(gap(10));
            line.addView(val,new LinearLayout.LayoutParams(0,-2,1.15f));
            add(target,line,4,4);
        }
    }

    private void renderRows(LinearLayout parent,List<WorldDetailCard.Row> rows,String heading){
        if(rows.isEmpty())return;
        divider(parent);section(parent,heading);
        for(WorldDetailCard.Row row:rows)row(parent,row);
    }

    private void renderProgress(LinearLayout parent,WorldDetailCard card,
                                List<WorldDetailCard.Row> rows,int rarity){
        if(rows.isEmpty())return;
        divider(parent);section(parent,"任务进度");
        Progress progress=progress(card);
        if(progress!=null){
            // Show the actual pair, even when current exceeds target. The bar
            // is capped visually, not used to assert completion or availability.
            LinearLayout numbers=horizontal();
            TextView l=label(progress.current.label+" "+progress.currentValue,14,theme.text,true);
            TextView r=label(progress.target.label+" "+progress.targetValue,14,theme.muted,false);
            r.setGravity(Gravity.END);
            numbers.addView(l,new LinearLayout.LayoutParams(0,-2,1));
            numbers.addView(r,new LinearLayout.LayoutParams(0,-2,1));
            add(parent,numbers,2,3);
            ProgressBar bar=new ProgressBar(context,null,android.R.attr.progressBarStyleHorizontal);
            bar.setMax(1000);bar.setProgress(progress.permille());
            bar.setProgressTintList(ColorStateList.valueOf(rarity));
            bar.setProgressBackgroundTintList(ColorStateList.valueOf(theme.tint));
            bar.setContentDescription(progress.current.label+" "+progress.currentValue+"，"+
                    progress.target.label+" "+progress.targetValue);
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,dp(8));
            lp.setMargins(0,dp(2),0,dp(7));parent.addView(bar,lp);
        }
        for(WorldDetailCard.Row row:rows)
            if(progress==null||(!row.key.equals(progress.current.key)&&!row.key.equals(progress.target.key)))row(parent,row);
    }

    private void modelExplanation(LinearLayout card,WorldDetailCard data){
        if(!data.hasModelText)return;
        divider(card);
        LinearLayout inset=vertical();pad(inset,11,9);
        inset.setBackground(shape(theme.bar,10,theme.edge));
        add(inset,label("模型解说 · 未核验",12,theme.warning,true),0,4);
        if(!data.modelStyle.trim().isEmpty())add(inset,label(data.modelStyle,14,theme.text,false),0,3);
        if(!data.modelExplanation.trim().isEmpty())add(inset,label(data.modelExplanation,14,theme.text,false),0,3);
        StringBuilder basis=new StringBuilder();
        for(int i=0;i<Math.min(4,data.modelBasis.size());i++){
            WorldDetailCard.Row row=data.row(data.modelBasis.get(i));
            if(i>0)basis.append("、");
            basis.append(row.label);
        }
        if(data.modelBasis.size()>4)basis.append("等 ").append(data.modelBasis.size()).append(" 项");
        add(inset,label("模型声明参考："+basis,12,theme.muted,false),4,3);
        add(inset,label("以以上世界记录字段为准；解说不证明等级、能力、资产或任务结果。",12,theme.muted,false),0,0);
        add(card,inset,0,0);
    }

    private void addAction(LinearLayout card,ActionBinding action){
        if(action==null)return;
        // Binding is host-owned; never created from any CardDTO text/status.
        Button b=new Button(context);b.setAllCaps(false);b.setText(action.label);
        b.setTextSize(14);b.setTypeface(Typeface.DEFAULT_BOLD);b.setMinimumHeight(dp(44));b.setMinHeight(dp(44));
        b.setStateListAnimator(null);b.setElevation(0);pad(b,12,8);
        b.setTextColor(new ColorStateList(new int[][]{new int[]{-android.R.attr.state_enabled},new int[]{}},
                new int[]{theme.muted,theme.onAccent}));
        StateListDrawable colors=new StateListDrawable();
        colors.addState(new int[]{-android.R.attr.state_enabled},shape(theme.bar,10,theme.edge));
        colors.addState(new int[]{},shape(theme.accent,10,Color.TRANSPARENT));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(theme.primaryRipple),colors,
                shape(Color.WHITE,10,Color.TRANSPARENT)));
        b.setEnabled(action.enabled);
        if(action.enabled)b.setOnClickListener(v->action.onClick.run());
        add(card,b,12,0);
    }

    public LinearLayout render(JSONObject data){return render(WorldDetailCard.fromJson(data),null);}
    public LinearLayout render(WorldDetailCard data){return render(data,null);}

    /** A card is always inline; the caller decides where to place it in its page. */
    public LinearLayout render(WorldDetailCard data,ActionBinding action){
        if(data==null)throw new IllegalArgumentException("缺少卡片数据");
        final int rarity=rarityColor(theme,data.tier),chipSurface=rarityChip(theme,data.tier);
        LinearLayout outer=vertical();pad(outer,14,13);
        outer.setBackground(shape(theme.card,14,theme.edge));
        LinearLayout header=horizontal();
        TextView kind=label(data.kind.label,12,theme.muted,true);
        header.addView(kind,new LinearLayout.LayoutParams(0,-2,1));
        int stateColor=data.status==WorldDetailCard.Status.SETTING_ONLY?theme.warning:theme.text;
        TextView status=chip(data.statusLabel,stateColor,theme.tint,Color.TRANSPARENT);
        status.setGravity(Gravity.END);
        header.addView(status,new LinearLayout.LayoutParams(-2,-2));
        add(outer,header,0,7);

        // Name color comes exclusively from the enum, never from a model style.
        LinearLayout nameRow=horizontal();
        View mark=new View(context);mark.setBackground(shape(rarity,2,Color.TRANSPARENT));
        nameRow.addView(mark,dp(3),dp(23));nameRow.addView(gap(9));
        TextView name=label(data.title,20,rarity,true);
        nameRow.addView(name,new LinearLayout.LayoutParams(0,-2,1));add(outer,nameRow,0,7);
        LinearLayout grade=horizontal();
        grade.addView(chip(data.tier.label,rarity,chipSurface,rarity),new LinearLayout.LayoutParams(-2,-2));
        if(data.gradeLabel!=null&&!data.gradeLabel.equals(data.tier.label)){
            grade.addView(gap(7));
            TextView detail=label(data.gradeLabel,14,theme.text,true);
            grade.addView(detail,new LinearLayout.LayoutParams(0,-2,1));
        }
        add(outer,grade,1,2);
        if(data.gradeSource!=null)
            add(outer,label("等级依据："+data.gradeSource.label(),12,theme.muted,false),2,3);
        if(data.status==WorldDetailCard.Status.SETTING_ONLY)
            add(outer,label("仅设定记录，不代表已实现或可执行的能力。",13,theme.warning,false),4,3);

        List<WorldDetailCard.Row> desc=new ArrayList<>(),tags=new ArrayList<>(),details=new ArrayList<>(),
                progressRows=new ArrayList<>(),commerce=new ArrayList<>(),stock=new ArrayList<>(),vault=new ArrayList<>(),
                materials=new ArrayList<>(),rewards=new ArrayList<>(),delta=new ArrayList<>();
        for(WorldDetailCard.Row row:data.rows){
            switch(group(row,data.kind)){
                case DESCRIPTION:desc.add(row);break;
                case TAG:tags.add(row);break;
                case PROGRESS:progressRows.add(row);break;
                case COMMERCE:commerce.add(row);break;
                case STOCK:stock.add(row);break;
                case VAULT:vault.add(row);break;
                case MATERIAL:materials.add(row);break;
                case REWARD:rewards.add(row);break;
                case DELTA:delta.add(row);break;
                default:details.add(row);
            }
        }
        // Preserve row order within each fixed section; never derive numerical
        // rows from title, descriptions, names, tags, or model explanation.
        if(!desc.isEmpty()){
            divider(outer);
            for(WorldDetailCard.Row row:desc){
                add(outer,label(row.label,12,theme.muted,true),0,3);
                add(outer,label(row.display().isEmpty()?"—":row.display(),15,theme.text,false),0,5);
            }
        }
        if(!tags.isEmpty()){
            divider(outer);section(outer,"标签");
            for(WorldDetailCard.Row row:tags){
                TextView tag=chip(row.label+"："+row.display(),theme.text,theme.bar,theme.edge);
                add(outer,tag,2,3);
            }
        }
        renderRows(outer,details,data.status==WorldDetailCard.Status.SETTING_ONLY?"已记录设定":"已记录属性");
        renderProgress(outer,data,progressRows,rarity);
        renderRows(outer,commerce,"登记数量与价格");
        renderRows(outer,stock,"可见库存");
        renderRows(outer,vault,"本人所属组织的可见库房");
        renderRows(outer,materials,"配方/实验材料 · 不代表已生产");
        renderRows(outer,rewards,"规则奖励 · 以结算回执为准");
        renderRows(outer,delta,"已结算资产变动");
        if(data.rows.isEmpty())add(outer,label("当前没有可公开的属性记录。",13,theme.muted,false),8,4);
        modelExplanation(outer,data);
        addAction(outer,action);
        return outer;
    }
}
