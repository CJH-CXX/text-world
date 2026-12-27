package com.lumen.textworld;
import org.json.*;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

public final class OrganizationMigrationProtocolTest{
    static int checks;
    interface Run{void run()throws Exception;}
    static void ok(boolean b,String why){checks++;if(!b)throw new AssertionError(why);}
    static void bad(Run r,String why)throws Exception{checks++;try{r.run();}catch(IllegalArgumentException expected){return;}throw new AssertionError("accepted "+why);}
    static JSONObject change(JSONObject r,String k,Object x)throws Exception{return copy(r).put(k,x);}
    static OrganizationMigrationProtocol.Catalogue catalogue(JSONObject fixture)throws Exception{
        JSONObject before=fixture.getJSONObject("before");return new OrganizationMigrationProtocol.Catalogue(fixture.getJSONObject("inspect"),before,before.getString("id"));
    }
    static OrganizationMigrationProtocol.Selection selection(JSONObject row)throws Exception{
        OrganizationMigrationProtocol.Catalogue c=catalogue(row);
        return c.selection(c.organizations.get(row.getString("org")));
    }
    static OrganizationMigrationProtocol.Preview setup(JSONObject row)throws Exception{
        OrganizationMigrationProtocol.Selection s=selection(row);JSONArray selected=row.getJSONArray("selected");
        for(int i=0;i<selected.length();i++)if(!"a".equals(selected.getString(i)))s.choose(selected.getString(i),true);
        return new OrganizationMigrationProtocol.Preview(row.getJSONObject("preview"),s);
    }
    public static void main(String[] args)throws Exception{
        JSONObject f=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        for(String tag:Arrays.asList("ordinary","historical","ownerOnly")){
            JSONObject row=f.getJSONObject(tag);OrganizationMigrationProtocol.Catalogue cat=catalogue(row);
            OrganizationMigrationProtocol.Organization o=cat.organizations.get(row.getString("org"));
            ok(o.available&&o.declared==500&&o.declaredText().contains("不是当前具名名单"),"historical total distinct from actual named roster "+tag);
            OrganizationMigrationProtocol.Selection s=cat.selection(o);
            ok(s.size()==1&&s.contains("a")&&!s.contains(row.getString("target"))&&!s.contains(row.getString("other")),"no automatic member checkboxes");
            bad(()->s.choose("a",false),"mandatory confirmed owner");
            bad(()->s.choose("imagined_actor",true),"invented member");
            if(!o.historical.isEmpty()){
                ok(o.historical.containsKey(row.getString("other"))&&!o.members.containsKey(row.getString("other")),"historical predecessor never selectable");
                bad(()->s.choose(row.getString("other"),true),"historical predecessor must never be selected");
                OrganizationMigrationProtocol.Member h=o.historical.get(row.getString("other"));
                ok(h.historical&&h.statusEvidence.equals("六月初三坐化")&&h.currentSourceDate.equals("创历三年六月初五"),"actual original historical state and date");
            }
            JSONArray picked=row.getJSONArray("selected");
            for(int i=0;i<picked.length();i++)if(!picked.getString(i).equals("a"))s.choose(picked.getString(i),true);
            JSONObject preview=s.previewRequest();ok(preview.length()==5&&"organization_import_preview".equals(preview.getString("op"))&&!preview.has("online")&&!preview.has("key")&&!preview.has("confirmed"),"preview always local and actual explicit set");
            OrganizationMigrationProtocol.Preview p=new OrganizationMigrationProtocol.Preview(row.getJSONObject("preview"),s);
            ok(p.candidate.count==picked.length()&&p.candidate.declared==500&&p.candidate.selected.get("a").mappedRole().contains("现任"),"confirmed runtime count separate and current manager label");
            ok(p.candidate.status.equals(picked.length()==1?"proposed":"active"),"actual status only from exact selected set");
            bad(()->OrganizationMigrationProtocol.confirmed(row.getJSONObject("after"),p,row.getString("request")),"candidate not yet authorized");
            ok(p.matches(row.getJSONObject("before"),cat.world),"actual preview matches");
            ok(!p.matches(change(row.getJSONObject("before"),"revision",cat.revision+1),cat.world),"stale world revision");
            ok(!p.matches(row.getJSONObject("before"),"e".repeat(32)),"wrong world");
            JSONObject req=p.authorize(row.getJSONObject("before"),cat.world,row.getString("request"));
            ok(req.length()==8&&req.getBoolean("confirmed")&&req.getString("source_digest").equals(p.candidate.sourceDigest)&&
                req.getString("candidate_sha256").equals(p.candidate.digest)&&!req.has("members"),"exact opaque token and double source/candidate digest only");
            bad(()->p.authorize(row.getJSONObject("before"),cat.world,row.getString("request")),"one-shot token client reuse");
            OrganizationMigrationProtocol.Receipt receipt=OrganizationMigrationProtocol.confirmed(row.getJSONObject("after"),p,row.getString("request"));
            ok(receipt.candidate.count==picked.length()&&receipt.timeLabel().contains("并非历史新成立"),"actual no new join/reward receipt");
            JSONObject after=row.getJSONObject("after");JSONArray notices=after.getJSONArray("settlement_notices");int matching=0;
            for(int i=0;i<notices.length();i++){JSONObject n=notices.getJSONObject(i);if("organization_migration".equals(n.optString("kind"))){matching++;
                ok("registered".equals(n.getString("status"))&&!n.getBoolean("reward")&&n.getLong("revision")==after.getLong("revision")&&n.getInt("operational_member_count")==picked.length()&&n.getLong("declared_member_count")==500&&OrganizationMigrationProtocol.TREASURY.equals(n.getString("treasury_status")),"actual nonreward migration notice");}}
            ok(matching==1,"one actual notice for this mapping");
            JSONArray cards=after.getJSONObject("display_cards").getJSONArray("cards");boolean truthful=false;
            for(int i=0;i<cards.length();i++){JSONObject card=cards.getJSONObject(i);if(!"organization".equals(card.optString("kind"))||!o.name.equals(card.optString("title")))continue;
                String role="",funds="";JSONArray rr=card.getJSONArray("rows");for(int j=0;j<rr.length();j++){JSONObject cell=rr.getJSONObject(j);if("role".equals(cell.optString("key")))role=cell.optString("value");if("archive_treasury".equals(cell.optString("key")))funds=cell.optString("value");}
                truthful="已确认现任管理者".equals(role)&&funds.contains("未知");}
            ok(truthful,"actual card current manager, original treasury unknown");
            bad(()->OrganizationMigrationProtocol.confirmed(row.getJSONObject("duplicate"),p,row.getString("request")),"idempotent replay not new registration");
            ok(OrganizationMigrationProtocol.readReceipts(row.getJSONObject("restored")).get(o.id).candidate.count==picked.length(),"native replay preserves original mapping");
            ok(!new OrganizationMigrationProtocol.Catalogue(row.getJSONObject("afterInspect"),row.getJSONObject("after"),cat.world).organizations.get(o.id).available,"cannot repeat migrated source");
            JSONObject badReceipt=copy(row.getJSONObject("after"));badReceipt.getJSONObject("organization_migration_receipt").put("reward_issued",true);
            bad(()->OrganizationMigrationProtocol.confirmed(badReceipt,p,row.getString("request")),"mapping fake reward");
            JSONObject newJoin=copy(row.getJSONObject("after"));newJoin.getJSONObject("organization_migration_receipt").put("new_join_count",1);
            bad(()->OrganizationMigrationProtocol.confirmed(newJoin,p,row.getString("request")),"mapping pretending new join");
            JSONObject fakeCount=copy(row.getJSONObject("after"));JSONArray groups=fakeCount.getJSONObject("panel").getJSONArray("panels");
            for(int i=0;i<groups.length();i++)if("organizations".equals(groups.getJSONObject(i).getString("id")))groups.getJSONObject(i).getJSONArray("rows").getJSONObject(0).put("known_members",500);
            bad(()->OrganizationMigrationProtocol.confirmed(fakeCount,p,row.getString("request")),"fabricated runtime count from history");
            JSONObject noRecord=copy(row.getJSONObject("after"));noRecord.put("organization_migrations",new JSONArray());
            bad(()->OrganizationMigrationProtocol.confirmed(noRecord,p,row.getString("request")),"missing actual persisted mapping");
        }
        for(String tag:Arrays.asList("unknownLocation","unknownLeader","uncertain","presentConflict","legacy")){
            JSONObject row=f.getJSONObject(tag);OrganizationMigrationProtocol.Catalogue c=catalogue(row);OrganizationMigrationProtocol.Organization o=c.organizations.get(row.getString("org"));
            ok(!o.available&&!o.reason.isEmpty(),"actual source blocked "+tag);
            bad(()->c.selection(o),"blocked source cannot select/commit "+tag);
        }
        JSONObject legacy=f.getJSONObject("legacy");OrganizationMigrationProtocol.Catalogue old=catalogue(legacy);
        ok(old.previous.get(legacy.getString("org")).candidate.schema.equals(OrganizationMigrationProtocol.LEGACY),"actual V1 receipt unchanged");
        JSONObject sample=f.getJSONObject("ordinary");OrganizationMigrationProtocol.Selection s=selection(sample);s.choose(sample.getString("target"),true);
        JSONObject raw=sample.getJSONObject("preview");
        bad(()->new OrganizationMigrationProtocol.Preview(change(raw,"token",""),s),"missing actual token");
        bad(()->new OrganizationMigrationProtocol.Preview(change(raw,"revision",s.catalogue.revision+1),s),"wrong preview revision");
        bad(()->new OrganizationMigrationProtocol.Preview(change(raw,"requires_confirmation",false),s),"missing authoritative explicit confirmation flag");
        JSONObject badSource=copy(raw);badSource.getJSONObject("candidate").put("source_digest","0".repeat(64));
        bad(()->new OrganizationMigrationProtocol.Preview(badSource,s),"changed source hash");
        JSONObject badPortable=copy(raw);badPortable.getJSONObject("candidate").put("portable_sha256","0".repeat(64));
        bad(()->new OrganizationMigrationProtocol.Preview(badPortable,s),"changed verified portable digest");
        JSONObject fakeFunds=copy(raw);fakeFunds.getJSONObject("candidate").put("treasury_status","translated_to_zero");
        bad(()->new OrganizationMigrationProtocol.Preview(fakeFunds,s),"unknown treasury not converted to asset/zero");
        JSONObject fakeRole=copy(raw);fakeRole.getJSONObject("candidate").getJSONArray("selected_members").getJSONObject(1).put("operational_role","direct_disciple");
        bad(()->new OrganizationMigrationProtocol.Preview(fakeRole,s),"source title must not create disciple binding");
        JSONObject excluded=copy(raw);excluded.getJSONObject("candidate").put("excluded_members",new JSONArray());
        bad(()->new OrganizationMigrationProtocol.Preview(excluded,s),"hidden unselected member");
        JSONObject count=copy(raw);count.getJSONObject("candidate").put("declared_member_count",2);
        bad(()->new OrganizationMigrationProtocol.Preview(count,s),"history count cannot replace with actual roster");
        OrganizationMigrationProtocol.Preview original=new OrganizationMigrationProtocol.Preview(raw,s);
        s.choose(sample.getString("other"),true);ok(!original.matches(sample.getJSONObject("before"),s.catalogue.world),"changing explicit selection invalidates token");
        bad(()->original.authorize(sample.getJSONObject("before"),s.catalogue.world,sample.getString("request")),"edited set must require new exact preview");
        System.out.println("V034 organization mapping UI "+checks+" actual mobile assertions PASS");
    }
}
