package com.lumen.textworld;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.Arrays;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * One device profile, unrelated to the world's genre or the player's choices.
 * Only include an explicitly changed, supported preference in the write request.
 */
final class WritingProfile {
    static final int CUSTOM_LIMIT=240;
    static final String[] STYLES={"现代白话","轻松日常","细腻情感","热血爽文","写实沉浸","悬疑压抑","古典仙侠","自定义"};
    static final String[] LENGTHS={"自动","短","中","长","超长"};
    static final String[] DETAIL={"极简","简洁","适中","丰富"};
    static final String[] DIALOGUE={"少量","均衡","丰富"};
    static final String[] PACE={"慢节奏","均衡","快节奏"};
    static final String[] DEPTH={"少量","适中","丰富"};
    static final String[] PERSON={"第一人称","第二人称","第三人称限知"};
    static final String[] SUGGESTIONS={"按需","展开"};
    static final String[] REVIEW={"按需","严格","关闭"};

    private final Map<String,Object> initial=new LinkedHashMap<>();
    private final Map<String,Object> changed=new LinkedHashMap<>();
    final boolean styles;
    private String innerWhenEnabled="适中";
    private String protectedPerspective;

    WritingProfile(JSONObject saved) {
        if (saved==null || !(saved.opt("enabled") instanceof Boolean)) throw invalid();
        initial.put("enabled",saved.opt("enabled"));
        read(saved,"length",LENGTHS);
        read(saved,"pace",PACE);
        read(saved,"review_mode",REVIEW);
        read(saved,"suggestions",SUGGESTIONS);
        // v0.2.7 rejects extra keys. Omit all extended controls on that protocol.
        int extensions=0;
        for (String k:new String[]{"style","custom_style","dialogue","detail","psychology"}) if(saved.has(k))extensions++;
        if (extensions!=0&&extensions!=5)throw invalid();
        styles=extensions==5;
        if (styles) {
            read(saved,"style",STYLES);
            read(saved,"dialogue",DIALOGUE);
            read(saved,"detail",DETAIL);
            read(saved,"psychology",new String[]{"关闭","少量","适中","丰富"});
            // Do not grant a different observation scope or disturb pre-existing observer roles.
            if (Arrays.asList(PERSON).contains(saved.opt("perspective")))
                initial.put("perspective",saved.opt("perspective"));
            else if (Arrays.asList("上帝视角","多人物视角").contains(saved.opt("perspective"))){
                protectedPerspective=saved.optString("perspective");
                initial.put("perspective",protectedPerspective);
            }
            else throw invalid();
            if (!(saved.opt("custom_style") instanceof String)) throw invalid();
            String custom=saved.optString("custom_style");
            if(custom.indexOf('\0')>=0||custom.codePointCount(0,custom.length())>CUSTOM_LIMIT||
                    ("自定义".equals(saved.opt("style"))&&!notBlank(custom)))throw invalid();
            initial.put("custom_style",custom);
            if (inner()) innerWhenEnabled=get("psychology");
        }
    }

    private static boolean notBlank(String value) {
        return value!=null&&value.codePoints().anyMatch(c->!Character.isWhitespace(c)&&!Character.isSpaceChar(c));
    }
    private static IllegalArgumentException invalid() {
        return new IllegalArgumentException("读到的写作设置不完整，请重新读取。");
    }
    private void read(JSONObject saved, String key, String[] allowed) {
        Object value=saved.opt(key);
        if (!Arrays.asList(allowed).contains(value)) throw invalid();
        initial.put(key,value);
    }
    private Object value(String key) {
        return changed.containsKey(key) ? changed.get(key) : initial.get(key);
    }
    String get(String key) { return (String)value(key); }
    boolean enabled() { return Boolean.TRUE.equals(value("enabled")); }
    boolean inner() { return styles && !"关闭".equals(get("psychology")); }
    String depth() { return innerWhenEnabled; }
    boolean custom() { return styles && "自定义".equals(get("style")); }
    String[] perspectives() {
        if(protectedPerspective==null)return PERSON.clone();
        String[] allowed=Arrays.copyOf(PERSON,PERSON.length+1);
        allowed[allowed.length-1]=protectedPerspective;
        return allowed;
    }
    void inner(boolean on) { put("psychology",on?innerWhenEnabled:"关闭"); }
    void enabled(boolean on) { put("enabled",on); }
    void select(String key,String text) {
        if(key==null||text==null)throw invalid();
        String[] allowed;
        switch(key){
            case "style":allowed=STYLES;break;
            case "length":allowed=LENGTHS;break;
            case "detail":allowed=DETAIL;break;
            case "dialogue":allowed=DIALOGUE;break;
            case "pace":allowed=PACE;break;
            case "psychology":allowed=new String[]{"关闭","少量","适中","丰富"};break;
            case "perspective":allowed=perspectives();break;
            case "suggestions":allowed=SUGGESTIONS;break;
            case "review_mode":allowed=REVIEW;break;
            default:throw invalid();
        }
        if(!Arrays.asList(allowed).contains(text))throw invalid();
        if ("psychology".equals(key) && Arrays.asList(DEPTH).contains(text)) innerWhenEnabled=text;
        put(key,text);
    }
    private void put(String key,Object next) {
        if (!initial.containsKey(key) || next==null) throw invalid();
        if (next.equals(initial.get(key))) changed.remove(key);
        else changed.put(key,next);
    }
    boolean edited(String draft) {
        return !changed.isEmpty() || (custom() && !java.util.Objects.equals(draft,get("custom_style")));
    }

    /** A custom instruction remains in memory unless the user saves with Custom selected. */
    JSONObject changes(String draft) throws JSONException {
        JSONObject patch=new JSONObject();
        for (Map.Entry<String,Object> e:changed.entrySet()) patch.put(e.getKey(),e.getValue());
        if (custom()) {
            if (!notBlank(draft) || draft.indexOf('\0')>=0
                    || draft.codePointCount(0,draft.length())>CUSTOM_LIMIT) throw invalid();
            if (!draft.equals(get("custom_style"))) patch.put("custom_style",draft);
        }
        return patch;
    }

    boolean accepted(JSONObject reply, JSONObject requested) {
        try {
            WritingProfile result=new WritingProfile(reply);
            if (styles!=result.styles) return false;
            if(protectedPerspective!=null&&!requested.has("perspective")&&!protectedPerspective.equals(reply.opt("perspective")))return false;
            for (Map.Entry<String,Object> field:initial.entrySet()) {
                String key=field.getKey();
                Object expected=requested.has(key)?requested.opt(key):field.getValue();
                if(!expected.equals(reply.opt(key)))return false;
            }
            Iterator<String> it=requested.keys();
            while (it.hasNext()) {
                String key=it.next();
                if (!initial.containsKey(key) || !requested.opt(key).equals(reply.opt(key))) return false;
            }
            return true;
        } catch (IllegalArgumentException ex) {
            return false;
        }
    }
}
