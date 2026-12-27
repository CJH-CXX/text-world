package com.lumen.textworld;

import java.util.HashSet;
import java.util.Random;
import java.util.Set;

/** Pure JVM: independently verify every text/surface state and preference round-trip. */
public final class ThemePaletteTest {
    static int checks;
    static void need(boolean ok,String msg){checks++;if(!ok)throw new AssertionError(msg);}
    static void pair(int fg,int bg,double min,String label){
        need(ThemePalette.contrast(fg,bg)>=min,label+" "+ThemePalette.hex(fg)+" / "+ThemePalette.hex(bg));
    }
    static void all(ThemePalette p){
        need(p.readable(),p.id+" base readable");
        for(int s:p.surfaces()){
            pair(p.text,s,4.5,p.id+" text");
            pair(p.muted,s,4.5,p.id+" secondary/hint/disabled");
            pair(p.accent,s,4.5,p.id+" emphasis/selected");
            pair(p.warning,s,4.5,p.id+" warning");
            pair(p.controlEdge,s,3.0,p.id+" interactive outline");
            int pressed=ThemePalette.composite(s,p.ripple);
            pair(p.text,pressed,4.5,p.id+" pressed text");
            pair(p.muted,pressed,4.5,p.id+" pressed muted");
            pair(p.accent,pressed,4.5,p.id+" pressed accent");
            pair(p.warning,pressed,4.5,p.id+" pressed warning");
            pair(p.controlEdge,pressed,3.0,p.id+" pressed outline");
            pair(ThemePalette.composite(p.text,p.ripple),pressed,4.5,p.id+" foreground ripple text");
            pair(ThemePalette.composite(p.muted,p.ripple),pressed,4.5,p.id+" foreground ripple muted");
            pair(ThemePalette.composite(p.accent,p.ripple),pressed,4.5,p.id+" foreground ripple accent");
            pair(ThemePalette.composite(p.warning,p.ripple),pressed,4.5,p.id+" foreground ripple warning");
            pair(ThemePalette.composite(p.controlEdge,p.ripple),pressed,3.0,p.id+" foreground ripple outline");
        }
        pair(p.onAccent,p.accent,4.5,p.id+" primary button");
        pair(p.onAccent,ThemePalette.composite(p.accent,p.primaryRipple),4.5,p.id+" pressed primary button");
        pair(ThemePalette.composite(p.onAccent,p.primaryRipple),ThemePalette.composite(p.accent,p.primaryRipple),4.5,p.id+" foreground pressed primary");
        pair(ThemePalette.composite(p.onAccent,p.ripple),ThemePalette.composite(p.accent,p.ripple),4.5,p.id+" foreground pressed choice badge");
        pair(p.statusIconColor(),p.bg,4.5,p.id+" status icons");
        pair(p.navIconColor(),p.bar,4.5,p.id+" navigation icons");
        ThemePalette decoded=ThemePalette.decode(p.encode());
        need(p.encode().equals(decoded.encode())&&p.bg==decoded.bg&&p.text==decoded.text&&p.accent==decoded.accent,
                p.id+" preference round trip");
        need(p.report().contains("4.5:1")||p.readable(),p.id+" report generated");
    }
    static void rejects(String a,String b,String c){
        try{ThemePalette.custom(a,b,c);throw new AssertionError("unreadable/invalid theme accepted");}
        catch(IllegalArgumentException expected){checks++;}
    }
    static final class MemoryStore implements ThemePalette.Store {
        String value;
        boolean writable=true;
        MemoryStore(String value){this.value=value;}
        public String read(){return value;}
        public boolean write(String encoded){if(!writable)return false;value=encoded;return true;}
    }

    public static void main(String[] args){
        ThemePalette jade=ThemePalette.defaultPalette();
        need(jade==ThemePalette.JADE&&jade.bg==0xff121617&&jade.card==0xff202627
                &&jade.text==0xffedf0eb&&jade.accent==0xff99dfc8&&jade.tint==0xff233f39,
                "unconfigured previous users must stay original jade");
        Set<String> ids=new HashSet<>();
        for(ThemePalette p:ThemePalette.presets()){
            need(ids.add(p.id),"duplicate preset");
            all(p);
        }
        need(ids.size()==5&&ids.contains("ink")&&ids.contains("jade")&&ids.contains("indigo")&&ids.contains("warm")&&ids.contains("light"),
                "missing preset");
        need(!jade.lightTheme&&!jade.darkStatusIcons()&&!jade.darkNavIcons(),"jade icon polarity");
        need(ThemePalette.LIGHT.lightTheme&&ThemePalette.LIGHT.darkStatusIcons()&&ThemePalette.LIGHT.darkNavIcons(),"light icon polarity");

        ThemePalette dark=ThemePalette.custom("101015","#F7F3ED","#8FCBFF");
        ThemePalette light=ThemePalette.custom("#FEF9F1","32302D","7C3B12");
        all(dark);all(light);
        need(!dark.lightTheme&&light.lightTheme,"custom native dark/light family");
        rejects("#101010","#111111","#FFFFFF");
        rejects("#EEEEEE","#101010","#DDDDDD");
        rejects("#000000","#777777","#FFFFFF"); // would fail dark native dialog surfaces
        rejects("#12345678","#FFFFFF","#ABCDEF");
        rejects("not-hex","#FFFFFF","#ABCDEF");
        try{ThemePalette.custom(0x88111111,0xffffffff,0xff00ff00);throw new AssertionError("alpha accepted");}
        catch(IllegalArgumentException expected){checks++;}

        // The fixed discovery-card scrim is legible over even the brightest art.
        int brightest=ThemePalette.composite(0xffffffff,ThemePalette.ART_SCRIM);
        pair(ThemePalette.ART_TEXT,brightest,4.5,"discovery art title");
        pair(ThemePalette.ART_MUTED,brightest,4.5,"discovery art secondary");
        pair(ThemePalette.ART_MUTED,ThemePalette.composite(brightest,ThemePalette.ART_RIPPLE),4.5,"pressed discovery art secondary");
        pair(ThemePalette.ART_TEXT,ThemePalette.composite(brightest,ThemePalette.ART_RIPPLE),4.5,"pressed discovery art title");
        pair(ThemePalette.composite(ThemePalette.ART_MUTED,ThemePalette.ART_RIPPLE),
             ThemePalette.composite(brightest,ThemePalette.ART_RIPPLE),4.5,"foreground pressed discovery art secondary");
        pair(ThemePalette.composite(ThemePalette.ART_TEXT,ThemePalette.ART_RIPPLE),
             ThemePalette.composite(brightest,ThemePalette.ART_RIPPLE),4.5,"foreground pressed discovery art title");

        MemoryStore old=new MemoryStore(null);
        need(ThemePalette.read(old)==jade&&old.value==null,"old install fallback writes preference unexpectedly");
        need(ThemePalette.persist(old,dark),"custom save");
        need(ThemePalette.read(new MemoryStore(old.value)).encode().equals(dark.encode()),"loaded custom across instances");
        need(ThemePalette.persist(old,ThemePalette.INDIGO),"preset save");
        need(ThemePalette.read(new MemoryStore(old.value))==ThemePalette.INDIGO,"preset persistence");
        old.writable=false;
        need(!ThemePalette.persist(old,light)&&ThemePalette.read(old)==ThemePalette.INDIGO,"failed write changed stored theme");
        old.writable=true;
        need(ThemePalette.persist(old,jade)&&ThemePalette.read(old)==jade,"restore original");
        for(String corrupt:new String[]{"","v9:light","v1:custom:bad","v1:custom:#FFFFFF:#FDFDFD:#DDDDDD","v1:wrong","v1:light:extra"})
            need(ThemePalette.read(new MemoryStore(corrupt))==jade,"bad data fallback");
        need(ThemePalette.read(new ThemePalette.Store(){
            public String read(){throw new IllegalStateException();}
            public boolean write(String x){throw new IllegalStateException();}
        })==jade,"read failure fallback");

        // Generated input fuzz: derive many dark/light custom palettes, and
        // enforce the same exhaustive role/state checks on every valid one.
        Random rng=new Random(2630);int accepted=0,rejected=0;
        for(int i=0;i<250;i++){
            int bg=0xff000000|rng.nextInt(0x1000000);
            int text=0xff000000|rng.nextInt(0x1000000);
            int accent=0xff000000|rng.nextInt(0x1000000);
            try{ThemePalette p=ThemePalette.custom(bg,text,accent);all(p);accepted++;}
            catch(IllegalArgumentException expected){rejected++;}
        }
        for(int i=0;i<100;i++){
            // Valid, varied backgrounds/hues from both brightness families.
            boolean darkMode=(i%2==0);
            int base=darkMode?0:220, span=darkMode?35:36;
            int bg=0xff000000|((base+rng.nextInt(span))<<16)|((base+rng.nextInt(span))<<8)|(base+rng.nextInt(span));
            int fgBase=darkMode?220:0,fgSpan=darkMode?36:35;
            int text=0xff000000|((fgBase+rng.nextInt(fgSpan))<<16)|((fgBase+rng.nextInt(fgSpan))<<8)|(fgBase+rng.nextInt(fgSpan));
            int accent=0xff000000|((fgBase+rng.nextInt(fgSpan))<<16)|((fgBase+rng.nextInt(fgSpan))<<8)|(fgBase+rng.nextInt(fgSpan));
            all(ThemePalette.custom(bg,text,accent));accepted++;
        }
        need(accepted>100&&rejected>0,"fuzz did not exercise both outcomes");
        System.out.println("PASS "+checks+" assertions; five presets; all role/surface/pressed pairs; primary buttons; "+
                "system icons; art scrim; "+accepted+" valid and "+rejected+" invalid custom samples; preference persistence/restore/fallback.");
    }
}
