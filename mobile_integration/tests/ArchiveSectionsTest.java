package com.lumen.textworld;

import org.json.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.lumen.textworld.ArchiveSections.Category.*;

/** Pure projection policy with a real, existing M9 card catalogue. */
public class ArchiveSectionsTest {
    static int checks;
    static void check(boolean b,String message){checks++;if(!b)throw new AssertionError(message);}
    static JSONObject panel(String id,String scope,int count)throws Exception{
        JSONArray rows=new JSONArray();
        for(int i=0;i<count;i++)rows.put(new JSONObject().put("label","记录").put("value",i));
        return new JSONObject().put("id",id).put("scope",scope).put("rows",rows);
    }
    public static void main(String[] args)throws Exception{
        JSONObject fixture=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        JSONObject real=fixture.getJSONObject("base");long revision=real.getLong("revision");
        List<WorldDetailCard> cards=WorldDetailCard.parseCatalogue(real,"a",revision);
        Set<ArchiveSections.Category> groups=EnumSet.noneOf(ArchiveSections.Category.class);
        Map<String,Integer> all=new HashMap<>();
        for(WorldDetailCard c:cards){
            groups.add(ArchiveSections.cardCategory(c.kind));
            all.put(c.ref,all.getOrDefault(c.ref,0)+1);
        }
        check(groups.containsAll(Arrays.asList(PEOPLE,BAG,SKILLS,WORLD,MANAGEMENT)),"all real card kinds reach exactly one category");
        check(all.size()==cards.size()&&all.values().stream().allMatch(i->i==1),"no discarded/duplicated real refs");
        check(ArchiveSections.cardCategory(WorldDetailCard.Kind.REWARD)==WORLD,"settled records kept");
        check(ArchiveSections.cardCategory(WorldDetailCard.Kind.FACILITY)==WORLD,"facilities alone do not imply organizations");
        boolean calibrated=false;
        for(WorldDetailCard c:cards)for(WorldDetailCard.Row r:c.rows)if("confidence".equals(r.key)){
            calibrated=true;check(CardRenderer.archiveMetadata(r),"engine calibration not ordinary detail");
        }
        check(calibrated,"actual card calibration fixture");
        JSONObject view=new JSONObject().put("revision",revision);
        JSONArray panels=new JSONArray().put(panel("profile","world",1)).put(panel("needs","world",2))
                .put(panel("relations","world",0)).put(panel("inventory","system",1)).put(panel("organizations","world",0));
        List<ArchiveSections.Category> narrow=ArchiveSections.available(view,panels,Collections.emptyList(),false);
        check(narrow.equals(Arrays.asList(PEOPLE,WORLD)),"no empty, biological or system categories");
        panels.put(panel("relations","world",1));
        check(ArchiveSections.available(view,panels,Collections.emptyList(),false).contains(RELATIONS),"relationship evidence creates tab");
        check(ArchiveSections.available(view,panels,Collections.emptyList(),true).contains(MANAGEMENT),"migration action remains reachable");
        JSONObject domain=new JSONObject().put("schema","TW-domain-5").put("owner","a").put("revision",revision)
                .put("attributes",new JSONObject().put("system_merit",new JSONObject().put("value",2)))
                .put("balances",new JSONObject().put("spirit_stone",new JSONObject().put("amount",JSONObject.NULL)));
        view.put("portable_world",true).put("domain",domain);
        check(ArchiveSections.validDomain(view),"valid owner/revision/schema");
        check(!ArchiveSections.hasRows(domain.getJSONObject("attributes"),true),"only system attributes excluded in ordinary archive");
        check(ArchiveSections.available(view,new JSONArray(),Collections.emptyList(),false).equals(Arrays.asList(BAG,WORLD)),
                "unknown balances stay visible, system attributes not exposed");
        domain.put("owner","npc");
        check(!ArchiveSections.validDomain(view),"wrong owner rejected");
        check(ArchiveSections.available(view,new JSONArray(),Collections.emptyList(),false).equals(Collections.singletonList(WORLD)),
                "invalid domain cannot create private bag tab");
        domain.put("owner","a").put("revision",revision-1);
        check(!ArchiveSections.validDomain(view),"stale domain rejected");
        domain.put("revision",revision).put("schema","future");
        check(!ArchiveSections.validDomain(view),"unknown domain schema rejected");
        try{WorldDetailCard.parseCatalogue(real,"npc",revision);throw new AssertionError("wrong card owner accepted");}
        catch(IllegalArgumentException ok){checks++;}
        try{WorldDetailCard.parseCatalogue(real,"a",revision+1);throw new AssertionError("stale card accepted");}
        catch(IllegalArgumentException ok){checks++;}
        System.out.println("PASS archive projection "+checks+" checks, real card count "+cards.size());
    }
}
