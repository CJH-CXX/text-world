package com.lumen.textworld;

import java.util.Locale;

/** Pure Java theme colors, WCAG sRGB contrast checks, and a versioned local preference codec. */
public final class ThemePalette {
    public static final double MIN_TEXT=4.5;
    public static final double MIN_CONTROL=3.0;
    public static final int ART_TEXT=0xfff5f7f4,ART_MUTED=0xffd9e2dc,ART_SCRIM=0xb410181e,ART_RIPPLE=0x20000000;
    private static final int BLACK=0xff000000,WHITE=0xffffffff;
    public final String id,label;
    public final int bg,card,text,muted,accent,edge,tint,bar,onAccent,warning,controlEdge,nativeSurface;
    public final int ripple,primaryRipple;
    public final boolean lightTheme;

    private ThemePalette(String id,String label,int bg,int card,int text,int muted,int accent,int edge,
                         int tint,int bar,int onAccent,int warning,int nativeSurface) {
        this.id=id;this.label=label;this.bg=bg;this.card=card;this.text=text;this.muted=muted;
        this.accent=accent;this.edge=edge;this.tint=tint;this.bar=bar;this.onAccent=onAccent;
        this.warning=warning;this.nativeSurface=nativeSurface;
        lightTheme=luminance(text)<luminance(bg);
        // A softer interactive outline is distinct from decorative separators,
        // but still reaches 3:1 against every surface it may border.
        int outline=muted;
        for(int i=25;i>=0;i--){
            int candidate=mix(muted,bg,i/100.0);
            if(minimum(candidate,surfaces())>=MIN_CONTROL){outline=candidate;break;}
        }
        controlEdge=outline;
        if(!readable()) throw new IllegalArgumentException("配色对比度不足，正文、提示、按钮与卡片必须清晰可读。");
        ripple=overlayTint(accent,false);
        primaryRipple=overlayTint(onAccent,true);
    }

    // 原青's core surfaces are intentionally identical to the previous app version.
    public static final ThemePalette JADE=new ThemePalette("jade","原青",
        0xff121617,0xff202627,0xffedf0eb,0xffa4afad,0xff99dfc8,0xff313a3a,
        0xff233f39,0xff171c1d,0xff102c25,0xffebc489,0xff202627);
    public static final ThemePalette INK=new ThemePalette("ink","墨黑",
        0xff101112,0xff1b1d20,0xfff3f4f3,0xffb9bdc2,0xffc9d1d9,0xff34383c,
        0xff2d333b,0xff151719,0xff182129,0xfff1cf94,0xff1b1d20);
    public static final ThemePalette INDIGO=new ThemePalette("indigo","靛蓝",
        0xff111527,0xff1f2640,0xfff1f3ff,0xffb0b9cf,0xffb2bfff,0xff343d5d,
        0xff2b3559,0xff171c31,0xff141b35,0xfff0c888,0xff1f2640);
    public static final ThemePalette WARM=new ThemePalette("warm","暖棕",
        0xff211a17,0xff302622,0xfff7efe4,0xffd0bfb2,0xffe8be90,0xff463730,
        0xff473225,0xff291f1c,0xff302015,0xfff7ce89,0xff302622);
    public static final ThemePalette LIGHT=new ThemePalette("light","浅色",
        0xfff6f5f1,0xfffffffd,0xff29312f,0xff4e5e58,0xff246453,0xffcfd6ce,
        0xffe2ede7,0xffedefe9,0xffffffff,0xff8a4a18,0xfffffffd);
    private static final ThemePalette[] PRESETS={INK,JADE,INDIGO,WARM,LIGHT};

    public static ThemePalette[] presets(){return PRESETS.clone();}
    public static ThemePalette defaultPalette(){return JADE;}
    public int[] surfaces(){return new int[]{bg,card,tint,bar,nativeSurface};}

    private static double linear(int c){
        double x=c/255.0;
        return x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4);
    }

    public static double luminance(int c){
        return .2126*linear((c>>>16)&255)+.7152*linear((c>>>8)&255)+.0722*linear(c&255);
    }

    public static double contrast(int a,int b){
        double x=luminance(a),y=luminance(b);
        return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);
    }

    public static double minimum(int color,int[] surfaces){
        double min=Double.POSITIVE_INFINITY;
        for(int b:surfaces)min=Math.min(min,contrast(color,b));
        return min;
    }

    public static int mix(int a,int b,double amount){
        double t=Math.max(0,Math.min(1,amount));
        int r=(int)Math.round(((a>>>16)&255)*(1-t)+((b>>>16)&255)*t);
        int g=(int)Math.round(((a>>>8)&255)*(1-t)+((b>>>8)&255)*t);
        int bl=(int)Math.round((a&255)*(1-t)+(b&255)*t);
        return 0xff000000|(r<<16)|(g<<8)|bl;
    }

    public static int composite(int background,int foregroundWithAlpha){
        return mix(background,foregroundWithAlpha,((foregroundWithAlpha>>>24)&255)/255.0);
    }

    public boolean readable(){
        int[] surfaces=surfaces();
        return minimum(text,surfaces)>=MIN_TEXT&&minimum(muted,surfaces)>=MIN_TEXT
            &&minimum(accent,surfaces)>=MIN_TEXT&&minimum(warning,surfaces)>=MIN_TEXT
            &&minimum(controlEdge,surfaces)>=MIN_CONTROL&&contrast(onAccent,accent)>=MIN_TEXT;
    }

    /** A visible pressed-state overlay is capped before it can compromise text contrast. */
    private int overlayTint(int overlay,boolean primary){
        for(int a=30;a>=0;a--){
            int tint=(a<<24)|(overlay&0xffffff);
            if(primary) {
                int pressed=composite(accent,tint);
                if(pairAfterOverlay(onAccent,pressed,tint,MIN_TEXT))return tint;
            } else {
                // A background ripple covers just the surface; a foreground
                // ripple on a choice card covers both surface and its labels.
                // Enforce both cases, including primary-color choice badges.
                boolean good=pairAfterOverlay(onAccent,composite(accent,tint),tint,MIN_TEXT);
                for(int surface:surfaces()){
                    int pressed=composite(surface,tint);
                    if(!pairAfterOverlay(text,pressed,tint,MIN_TEXT)
                            ||!pairAfterOverlay(muted,pressed,tint,MIN_TEXT)
                            ||!pairAfterOverlay(accent,pressed,tint,MIN_TEXT)
                            ||!pairAfterOverlay(warning,pressed,tint,MIN_TEXT)
                            ||!pairAfterOverlay(controlEdge,pressed,tint,MIN_CONTROL)){good=false;break;}
                }
                if(good)return tint;
            }
        }
        return overlay&0xffffff;
    }

    private static boolean pairAfterOverlay(int foreground,int pressed,int overlay,double minimum){
        return contrast(foreground,pressed)>=minimum
                &&contrast(composite(foreground,overlay),pressed)>=minimum;
    }

    public boolean darkStatusIcons(){return contrast(BLACK,bg)>=contrast(WHITE,bg);}
    public boolean darkNavIcons(){return contrast(BLACK,bar)>=contrast(WHITE,bar);}
    public int statusIconColor(){return darkStatusIcons()?BLACK:WHITE;}
    public int navIconColor(){return darkNavIcons()?BLACK:WHITE;}

    public static String hex(int c){return String.format(Locale.ROOT,"#%06X",c&0xffffff);}

    public static int parse(String value){
        if(value==null)throw new IllegalArgumentException("请输入 #RRGGBB 色值。");
        String s=value.trim();
        if(s.startsWith("#"))s=s.substring(1);
        if(!s.matches("[0-9a-fA-F]{6}"))throw new IllegalArgumentException("颜色须为 #RRGGBB（六位十六进制），不支持透明色。");
        return 0xff000000|Integer.parseInt(s,16);
    }

    /** Make a surface distinct only as far as both text and emphasis remain readable. */
    private static int surface(int bg,int toward,double strength,int text,int accent){
        for(int i=0;i<=40;i++){
            double f=strength*(40-i)/40.0;
            int candidate=mix(bg,toward,f);
            if(contrast(text,candidate)>=MIN_TEXT&&contrast(accent,candidate)>=MIN_TEXT)return candidate;
        }
        return bg;
    }

    private static int readableToward(int desired,int fallback,int[] surfaces){
        for(int i=0;i<=100;i++){
            int candidate=mix(desired,fallback,i/100.0);
            if(minimum(candidate,surfaces)>=MIN_TEXT)return candidate;
        }
        return fallback;
    }

    public static ThemePalette custom(String background,String foreground,String emphasis){
        return custom(parse(background),parse(foreground),parse(emphasis));
    }

    public static ThemePalette custom(int bg,int text,int accent){
        if((bg>>>24)!=255||(text>>>24)!=255||(accent>>>24)!=255)
            throw new IllegalArgumentException("自定义颜色必须不透明。");
        if(contrast(text,bg)<MIN_TEXT)
            throw new IllegalArgumentException("背景与文字的对比度须至少 4.5:1；请让文字更亮或更暗。");
        if(contrast(accent,bg)<MIN_TEXT)
            throw new IllegalArgumentException("强调色与背景的对比度须至少 4.5:1；请调整强调色。");
        boolean light=luminance(text)<luminance(bg);
        int dialog=light?LIGHT.nativeSurface:JADE.nativeSurface;
        // Android-native dialog chrome uses a matching light/dark neutral style.
        // Its user-drawn labels must also be legible under custom colors.
        if(contrast(text,dialog)<MIN_TEXT||contrast(accent,dialog)<MIN_TEXT)
            throw new IllegalArgumentException("此文字或强调色在同明暗的系统对话框中不够清晰，请稍微提高反差。");
        int card=surface(bg,text,light?.035:.065,text,accent);
        int bar=surface(bg,text,light?.060:.035,text,accent);
        int tint=surface(bg,accent,light?.105:.14,text,accent);
        int[] surfaces={bg,card,tint,bar,dialog};
        int muted=readableToward(mix(text,bg,.23),text,surfaces);
        int warning=readableToward(light?LIGHT.warning:JADE.warning,text,surfaces);
        int onAccent=contrast(BLACK,accent)>=contrast(WHITE,accent)?BLACK:WHITE;
        int edge=mix(bg,text,.18);
        return new ThemePalette("custom","自定义",bg,card,text,muted,accent,edge,tint,bar,onAccent,warning,dialog);
    }

    public String report(){
        int[] s=surfaces();
        return String.format(Locale.ROOT,"正文 %.1f:1 · 次文字 %.1f:1 · 强调 %.1f:1 · 按钮 %.1f:1",
                minimum(text,s),minimum(muted,s),minimum(accent,s),contrast(onAccent,accent));
    }

    /** Pure versioned codec; only the three chosen colors or the stable preset ID are retained. */
    public String encode(){
        if("custom".equals(id))return "v1:custom:"+hex(bg)+":"+hex(text)+":"+hex(accent);
        return "v1:"+id;
    }

    public static ThemePalette decode(String encoded){
        if(encoded==null||encoded.length()>96)return JADE;
        for(ThemePalette p:PRESETS)if(p.encode().equals(encoded))return p;
        if(encoded.startsWith("v1:custom:")){
            String[] parts=encoded.split(":",-1);
            if(parts.length==5)try{return custom(parts[2],parts[3],parts[4]);}catch(IllegalArgumentException ignored){}
        }
        return JADE;
    }

    public interface Store {
        String read();
        boolean write(String encoded);
    }

    public static ThemePalette read(Store store){
        try{return decode(store.read());}catch(RuntimeException ignored){return JADE;}
    }
    public static boolean persist(Store store,ThemePalette value){
        if(store==null||value==null||!value.readable())return false;
        try{return store.write(value.encode());}catch(RuntimeException ignored){return false;}
    }
}
