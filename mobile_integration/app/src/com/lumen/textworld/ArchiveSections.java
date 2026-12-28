package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.EnumSet;
import java.util.List;

/** A presentation-only projection of the already player-scoped world view. */
final class ArchiveSections {
    enum Category {
        PEOPLE("人物"), RELATIONS("关系"), BAG("背包"), SKILLS("技能"),
        WORLD("世界"), MANAGEMENT("组织");
        final String title;
        Category(String title){this.title=title;}
    }

    static Category panelCategory(String id) {
        switch(id){
            case "needs":return null; // do not reintroduce numeric bodily diagnostics
            case "profile":return Category.PEOPLE;
            case "relations":return Category.RELATIONS;
            case "inventory":return Category.BAG;
            case "learning":return Category.SKILLS;
            case "organizations":return Category.MANAGEMENT;
            default:return Category.WORLD; // retain any later world-scoped component
        }
    }

    static Category cardCategory(WorldDetailCard.Kind kind) {
        switch(kind){
            case CHARACTER:return Category.PEOPLE;
            case SKILL:return Category.SKILLS;
            case ITEM:case EQUIPMENT:return Category.BAG;
            case ORGANIZATION:return Category.MANAGEMENT;
            default:return Category.WORLD; // facilities, recorded task, trade, reward
        }
    }

    static boolean populated(JSONObject group) {
        if(group==null||!"world".equals(group.optString("scope")))return false;
        JSONArray rows=group.optJSONArray("rows");
        return rows!=null&&rows.length()>0&&panelCategory(group.optString("id"))!=null;
    }

    static boolean validDomain(JSONObject view) {
        JSONObject d=view.optJSONObject("domain");
        return view.optBoolean("portable_world")&&d!=null&&"a".equals(d.optString("owner"))
                &&d.optLong("revision",-1)==view.optLong("revision",-2)
                &&d.optString("schema").matches("TW-domain-[12345]");
    }

    static boolean hasRows(JSONObject rows,boolean attributes){
        if(rows==null)return false;
        java.util.Iterator<String> keys=rows.keys();
        while(keys.hasNext()){
            String k=keys.next();
            if((!attributes||!k.startsWith("system_"))&&rows.optJSONObject(k)!=null)return true;
        }
        return false;
    }

    static List<Category> available(JSONObject view,JSONArray groups,List<WorldDetailCard> cards,boolean organizationMigration) {
        EnumSet<Category> found=EnumSet.of(Category.WORLD); // history, export and settings remain reachable
        for(int i=0;i<groups.length();i++){
            JSONObject group=groups.optJSONObject(i);
            if(populated(group))found.add(panelCategory(group.optString("id")));
        }
        for(WorldDetailCard card:cards)found.add(cardCategory(card.kind));
        if(validDomain(view)){
            JSONObject d=view.optJSONObject("domain");
            if(hasRows(d.optJSONObject("attributes"),true))found.add(Category.PEOPLE);
            if(hasRows(d.optJSONObject("balances"),false)||hasRows(d.optJSONObject("inventory"),false))
                found.add(Category.BAG);
            // No-system imported worlds must still reach their own portable rules.
        }
        if(organizationMigration)found.add(Category.MANAGEMENT);
        List<Category> result=new ArrayList<>(found);
        return result;
    }
    private ArchiveSections(){}
}
