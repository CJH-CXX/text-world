package com.lumen.textworld;

import org.json.JSONObject;
import org.json.JSONArray;
import java.util.*;
import static com.lumen.textworld.RuleConfigProtocol.*;

/** Verified original archive organization mapping. This is not a new
 * formation, membership action, disciple acceptance, or reconstruction of
 * anonymous roster numbers. No unknown historical treasury becomes assets. */
final class OrganizationMigrationProtocol {
    private OrganizationMigrationProtocol(){}
    static final String VERSION="TW-org-migration-2",LEGACY="TW-org-migration-1";
    static final String TREASURY="unknown_archive_no_native_assets_transferred";
    private static JSONObject json(Object...pairs){JSONObject out=new JSONObject();for(int i=0;i<pairs.length;i+=2)set(out,(String)pairs[i],pairs[i+1]);return out;}
    private static JSONObject obj(Object x){if(!(x instanceof JSONObject))throw invalid("组织原档资料未完整核对。");return (JSONObject)x;}
    private static boolean absent(Object x){return x==null||x==JSONObject.NULL;}
    private static String digest(Object x){String s=required(x,64,"真实来源摘要");if(!hash(s))throw invalid("来源摘要未通过校验。");return s;}
    private static String ident(Object x,String title){String s=required(x,150,title);if(!id(s))throw invalid(title+"未确认。");return s;}
    private static String path(Object x){String s=required(x,2048,"原档出处");if(!s.startsWith("/")||s.contains("\n")||s.contains("\r"))throw invalid("原档出处未核对。");return s;}
    private static Long count(Object raw){return absent(raw)?null:integer(raw,0,LIMIT,"原档人数统计");}
    private static JSONObject counts(Object x){
        JSONObject out=obj(x);if(out.length()>128)throw invalid("原档统计过多。");
        Iterator<String> it=out.keys();while(it.hasNext()){String key=it.next();if(!nonBlank(key)||key.length()>120)throw invalid("原档统计名称未核对。");count(out.opt(key));}
        return copy(out);
    }
    private static boolean equivalentList(JSONArray a,JSONArray b){return same(a==null?new JSONArray():a,b==null?new JSONArray():b);}
    static final class Member {
        final String actor,name,sourceRole,sourcePath,association,operationalRole;
        final String statusEvidence,statusSourcePath,currentSourceDate;final boolean historical;
        final JSONObject raw;
        Member(JSONObject r,boolean historical,boolean selected){
            actor=ident(r.opt("actor"),"原档具名人物");name=required(r.opt("name"),240,"真实人物名称");
            sourceRole=required(r.opt("source_role"),240,"原档角色");sourcePath=path(r.opt("source_path"));
            association=r.optString("association");if(!Arrays.asList("explicit_same_organization","source_role_requires_user_confirmation").contains(association))
                throw invalid("原档角色关联未确认。");
            this.historical=historical;
            if(historical){
                if("a".equals(actor)||selected||!"explicit_deceased_status".equals(r.optString("archived_reason"))||
                   !"unknown".equals(r.optString("position_status"))||r.has("operational_role"))
                    throw invalid("历史人物不能列入运行名单。");
                statusEvidence=required(r.opt("status_evidence"),1200,"原档历史状态");
                statusSourcePath=path(r.opt("status_source_path"));currentSourceDate=optional(r.opt("current_source_date"),240);
            }else{
                if(r.has("archived_reason")||r.has("status_evidence"))throw invalid("历史人物不能作为可选成员。");
                statusEvidence=statusSourcePath=currentSourceDate=null;
            }
            operationalRole=selected?r.optString("operational_role"):null;
            if(selected&&!("a".equals(actor)?"founder":"member").equals(operationalRole)||
               (!selected&&r.has("operational_role")))throw invalid("原称谓不能自动转为运行管理权限。");
            raw=copy(r);
        }
        boolean explicit(){return "explicit_same_organization".equals(association);}
        String sourceText(){return "原档角色："+sourceRole;}
        String relationText(){return explicit()?"原档明确关联本组织":"原档泛称；须你本人明确确认属于本组织";}
        String mappedRole(){return "a".equals(actor)?"本人 · 现任运行管理权限":"普通运行成员（原档称谓保留）";}
    }
    private static Map<String,Member> members(JSONObject r,String key,boolean historical,boolean selected,boolean required){
        JSONArray rows=array(r,key,4096,required);
        LinkedHashMap<String,Member> result=new LinkedHashMap<>();
        for(int i=0;i<rows.length();i++){Member m=new Member(obj(rows.opt(i)),historical,selected);if(result.put(m.actor,m)!=null)throw invalid("原档具名人物重复。");}
        return Collections.unmodifiableMap(result);
    }
    static final class Organization {
        final String id,name,kind,sourcePath,location,locationLabel,sourceDigest,portableHash,reason;
        final Long declared;final JSONObject reported;
        final boolean available;
        final Map<String,Member> members,historical;
        Organization(JSONObject r){
            id=ident(r.opt("id"),"原档组织");name=required(r.opt("name"),240,"原档组织名称");kind=required(r.opt("kind"),80,"原档组织类别");
            sourcePath=path(r.opt("source_path"));location=optional(r.opt("location"),150);locationLabel=optional(r.opt("location_label"),240);
            sourceDigest=digest(r.opt("source_digest"));portableHash=digest(r.opt("portable_sha256"));
            available=bool(r,"available");reason=r.optString("reason","");
            if(available&&!reason.isEmpty()||!available&&!nonBlank(reason))throw invalid("原档组织可映射状态不一致。");
            declared=count(r.opt("declared_member_count"));reported=counts(r.opt("declared_counts"));
            members=OrganizationMigrationProtocol.members(r,"members",false,false,true);
            historical=OrganizationMigrationProtocol.members(r,"historical_members",true,false,false);
            for(String key:historical.keySet())if(members.containsKey(key))throw invalid("历史人物混入可选名单。");
            Member owner=members.get("a");
            if(available&&(!"sect".equals(kind)||owner==null||!owner.explicit()||location==null||!id(location)||locationLabel==null||
                !owner.sourceRole.contains(name)||!(owner.sourceRole.contains("宗主")||owner.sourceRole.contains("掌门")||owner.sourceRole.contains("领袖"))||
                owner.sourceRole.startsWith("原")||owner.sourceRole.startsWith("前")||owner.sourceRole.startsWith("代")||
                Arrays.asList("前任","曾任","候选","尚未","拟任","代任","已离任","前宗主","原宗主").stream().anyMatch(owner.sourceRole::contains)))
                throw invalid("真实当前管理权限或原档所在地尚未确认。");
        }
        String declaredText(){return declared==null?"原档人数：未知（不是0）":"原档申报人数："+declared+"（不是当前具名名单）";}
        String locationText(){return locationLabel==null?"原档所在地仍未知":"原档所在地："+locationLabel;}
        List<String> countLines(){
            ArrayList<String> rows=new ArrayList<>();Map<String,String> labels=new LinkedHashMap<>();
            labels.put("total","总人数");labels.put("direct","亲传统计");labels.put("inner","内门统计");labels.put("outer","外门统计");labels.put("elders","长老统计");
            for(Map.Entry<String,String> e:labels.entrySet())if(reported.has(e.getKey()))rows.add(e.getValue()+"："+(reported.isNull(e.getKey())?"未知":reported.optString(e.getKey())));
            Iterator<String> keys=reported.keys();while(keys.hasNext()){String k=keys.next();if(!labels.containsKey(k))rows.add(k+"（原档统计）："+(reported.isNull(k)?"未知":reported.optString(k)));}
            return rows;
        }
    }
    static final class Catalogue {
        final String world;final long revision;final Map<String,Organization> organizations;final Map<String,Receipt> previous;
        final JSONObject before;
        Catalogue(JSONObject actual,JSONObject view,String world){
            if(!world(world)||actual==null||view==null||!world.equals(actual.optString("id"))||!world.equals(view.optString("id"))||
               !bool(view,"portable_world")||!VERSION.equals(actual.optString("schema")))throw invalid("尚无已核对的结构化原档组织。");
            this.world=world;revision=integer(view.opt("revision"),1,Integer.MAX_VALUE,"当前实际世界进度");
            if(integer(actual.opt("revision"),1,Integer.MAX_VALUE,"原档核对进度")!=revision)throw invalid("当前世界已经变化，请重新读取。");
            before=copy(view);
            LinkedHashMap<String,Organization> os=new LinkedHashMap<>();JSONArray rows=array(actual,"organizations",1024,true);
            for(int i=0;i<rows.length();i++){Organization o=new Organization(obj(rows.opt(i)));if(os.put(o.id,o)!=null)throw invalid("原档组织重复。");}
            organizations=Collections.unmodifiableMap(os);
            previous=readReceipts(view);
            Map<String,Receipt> known=receipts(array(actual,"migrations",1024,true),revision);
            if(!sameReceiptMap(previous,known))throw invalid("实际原档登记记录不一致。");
            for(String k:previous.keySet())if(os.containsKey(k)&&os.get(k).available)throw invalid("已登记原组织不能重复迁移。");
        }
        Selection selection(Organization org){
            if(org==null||organizations.get(org.id)!=org||!org.available||previous.containsKey(org.id))throw invalid("此原档组织尚未满足真实映射条件。");
            return new Selection(this,org);
        }
    }
    /** Only own mandatory row initially selected. Every other named row,
     * including a same-org explicit historical role, must be individually
     * checked. Deceased/archival rows never admitted to this set. */
    static final class Selection {
        final Catalogue catalogue;final Organization organization;
        private final LinkedHashSet<String> selected=new LinkedHashSet<>();
        private long epoch;
        Selection(Catalogue c,Organization o){catalogue=c;organization=o;selected.add("a");}
        boolean contains(String id){return selected.contains(id);}
        int size(){return selected.size();}
        void choose(String id,boolean include){
            if("a".equals(id)){if(!include)throw invalid("本人的已确认管理权限必须列入。");return;}
            if(!organization.members.containsKey(id)||organization.historical.containsKey(id))throw invalid("该人物不在实际可选原档名单。");
            if(include){if(selected.size()>=200&&!selected.contains(id))throw invalid("单次最多明确确认200名具名人物。");if(selected.add(id))epoch++;}
            else if(selected.remove(id))epoch++;
        }
        List<String> ids(){ArrayList<String> out=new ArrayList<>(selected);Collections.sort(out);return Collections.unmodifiableList(out);}
        List<Member> chosen(){ArrayList<Member> out=new ArrayList<>();for(String id:ids())out.add(organization.members.get(id));return out;}
        JSONObject previewRequest(){
            if(!organization.available||selected.isEmpty()||!selected.contains("a"))throw invalid("请核对实际具名名单。");
            return json("op","organization_import_preview","id",catalogue.world,"revision",catalogue.revision,
                "org_id",organization.id,"members",new JSONArray(ids()));
        }
    }
    static final class Candidate {
        final String schema,orgId,name,place,placeLabel,sourcePath,sourceDigest,portableHash,digest,status;
        final long baseRevision;final int count;final Long declared;final JSONObject reported,raw;
        final Map<String,Member> selected,excluded,historical;
        Candidate(JSONObject r){
            schema=r.optString("schema");if(!VERSION.equals(schema)&&!LEGACY.equals(schema))throw invalid("未知原档映射协议。");
            if(!"a".equals(r.optString("owner"))||!"religious".equals(r.optString("kind")))throw invalid("不是已确认的本人宗门映射。");
            baseRevision=integer(r.opt("base_revision"),1,Integer.MAX_VALUE,"原档映射基准");
            orgId=ident(r.opt("org_id"),"真实组织");name=required(r.opt("name"),240,"真实组织名称");place=ident(r.opt("place"),"原档所在地");
            placeLabel=required(r.opt("place_label"),240,"原档所在地名称");sourcePath=path(r.opt("source_path"));
            sourceDigest=OrganizationMigrationProtocol.digest(r.opt("source_digest"));portableHash=OrganizationMigrationProtocol.digest(r.opt("portable_sha256"));
            digest=OrganizationMigrationProtocol.digest(r.opt("candidate_sha256"));OrganizationMigrationProtocol.digest(r.opt("previous_civilization_sha256"));
            declared=count(r.opt("declared_member_count"));reported=counts(r.opt("declared_counts"));
            selected=members(r,"selected_members",false,true,true);excluded=members(r,"excluded_members",false,false,true);
            historical=members(r,"historical_members",true,false,false);
            if(LEGACY.equals(schema)&&!historical.isEmpty())throw invalid("旧登记协议不能加入新历史分类。");
            count=(int)integer(r.opt("operational_member_count"),1,200,"实际运行成员数");status=r.optString("operational_status");
            if(count!=selected.size()||!selected.containsKey("a")||!(count>=2?"active":"proposed").equals(status)||
               !TREASURY.equals(r.optString("treasury_status"))||!"treasury_lock".equals(r.optString("governance")))
                throw invalid("历史统计、实际运行人数或未知金库边界不一致。");
            Set<String> all=new HashSet<>(selected.keySet());for(String k:excluded.keySet())if(!all.add(k))throw invalid("选中和未选中人物冲突。");
            for(String k:historical.keySet())if(!all.add(k))throw invalid("历史人物不能被选入运行名单。");
            raw=copy(r);
        }
        boolean sameOrganization(Organization o){
            return orgId.equals(o.id)&&name.equals(o.name)&&place.equals(o.location)&&placeLabel.equals(o.locationLabel)&&sourcePath.equals(o.sourcePath)&&
               sourceDigest.equals(o.sourceDigest)&&portableHash.equals(o.portableHash)&&Objects.equals(declared,o.declared)&&same(reported,o.reported);
        }
    }
    private static void exactMembers(Map<String,Member> actual,Map<String,Member> expected,boolean selected){
        if(!actual.keySet().equals(expected.keySet()))throw invalid("真实具名名单与已明确选择不符。");
        for(String id:actual.keySet()){
            JSONObject x=copy(actual.get(id).raw);if(selected)x.remove("operational_role");
            if(!same(x,expected.get(id).raw))throw invalid("人物原档角色、出处或状态已变化，不能确认。");
        }
    }
    static final class Preview {
        final Selection selection;final Candidate candidate;
        private final String token;private final long epoch;private boolean used;
        Preview(JSONObject response,Selection s){
            if(response==null||s==null||!s.catalogue.world.equals(response.optString("id"))||
               integer(response.opt("revision"),1,Integer.MAX_VALUE,"确认预览进度")!=s.catalogue.revision||
               !bool(response,"requires_confirmation"))throw invalid("组织映射预览不属于当前世界。");
            token=required(response.opt("token"),32,"真实确认凭证");if(!token.matches("[a-f0-9]{32}"))throw invalid("缺少真实确认凭证。");
            selection=s;epoch=s.epoch;candidate=new Candidate(obj(response.opt("candidate")));
            if(!VERSION.equals(candidate.schema)||candidate.baseRevision!=s.catalogue.revision||!candidate.sameOrganization(s.organization))throw invalid("候选与实际原档/当前版本不一致。");
            Map<String,Member> chosen=new HashMap<>(),excluded=new HashMap<>(s.organization.members);
            for(String k:s.ids()){chosen.put(k,s.organization.members.get(k));excluded.remove(k);}
            exactMembers(candidate.selected,chosen,true);exactMembers(candidate.excluded,excluded,false);exactMembers(candidate.historical,s.organization.historical,false);
        }
        boolean matches(JSONObject latest,String world){return !used&&latest!=null&&world.equals(selection.catalogue.world)&&world.equals(latest.optString("id"))&&
            latest.optLong("revision",-1)==candidate.baseRevision&&selection.epoch==epoch;}
        JSONObject authorize(JSONObject latest,String world,String request){
            if(!matches(latest,world)||!token(request))throw invalid("原档名单、来源或世界已变化，请重新核对。");
            used=true;return json("op","organization_import_confirm","id",world,"revision",candidate.baseRevision,"token",token,
                "request",request,"candidate_sha256",candidate.digest,"source_digest",candidate.sourceDigest,"confirmed",true);
        }
    }
    static final class Receipt {
        final Candidate candidate;final long revision,time;final String request;final JSONObject raw;
        Receipt(JSONObject r,long currentRev){
            if(!"historical_organization_registered".equals(r.optString("status"))||integer(r.opt("new_join_count"),0,0,"真实新增入宗人数")!=0||
               bool(r,"reward_issued"))throw invalid("组织映射登记不能视为新入宗、奖励或收徒。");
            JSONObject c=copy(r);for(String k:Arrays.asList("revision","time","request_id","status","new_join_count","reward_issued","command"))c.remove(k);
            candidate=new Candidate(c);revision=integer(r.opt("revision"),1,currentRev,"真实登记进度");time=integer(r.opt("time"),0,LIMIT,"运行登记时间");
            request=ident(r.opt("request_id"),"真实登记请求");JSONObject command=obj(r.opt("command"));
            if(revision!=candidate.baseRevision+1||command.length()!=7||!"a".equals(command.optString("actor"))||
               !request.equals(command.optString("request_id"))||!candidate.orgId.equals(command.optString("org_id"))||
               !candidate.digest.equals(command.optString("candidate_sha256"))||!candidate.sourceDigest.equals(command.optString("source_digest"))||
               integer(command.opt("base_revision"),1,currentRev,"登记基准")!=candidate.baseRevision)throw invalid("真实原档登记回执与名单不一致。");
            JSONArray selected=array(command,"selected",200,true);Set<String> ids=new HashSet<>();for(int i=0;i<selected.length();i++)if(!ids.add(ident(selected.opt(i),"登记成员")))throw invalid("登记名单重复。");
            if(!ids.equals(candidate.selected.keySet()))throw invalid("实际登记名单与作者确认不一致。");
            raw=copy(r);
        }
        String timeLabel(){return "运行登记时，"+candidate.count+"名具名人物；并非历史新成立或当前实时人数";}
    }
    private static Map<String,Receipt> receipts(JSONArray arr,long rev){
        LinkedHashMap<String,Receipt> result=new LinkedHashMap<>();
        for(int i=0;i<arr.length();i++){Receipt r=new Receipt(obj(arr.opt(i)),rev);if(result.put(r.candidate.orgId,r)!=null)throw invalid("原档组织实际登记重复。");}
        return Collections.unmodifiableMap(result);
    }
    static Map<String,Receipt> readReceipts(JSONObject view){
        if(view==null)return Collections.emptyMap();
        return receipts(array(view,"organization_migrations",1024,false),integer(view.opt("revision"),1,Integer.MAX_VALUE,"当前世界进度"));
    }
    private static boolean sameReceiptMap(Map<String,Receipt> a,Map<String,Receipt> b){
        if(!a.keySet().equals(b.keySet()))return false;for(String k:a.keySet())if(!same(a.get(k).raw,b.get(k).raw))return false;return true;
    }
    private static Map<String,JSONObject> panels(JSONObject r){
        Map<String,JSONObject> out=new HashMap<>();JSONArray rows=array(obj(r.opt("panel")),"panels",128,true);
        for(int i=0;i<rows.length();i++){JSONObject p=obj(rows.opt(i));out.put(p.optString("id"),p);}return out;
    }
    static Receipt confirmed(JSONObject response,Preview p,String request){
        if(response==null||p==null||!p.used||!p.selection.catalogue.world.equals(response.optString("id"))||
           response.optLong("revision")!=p.candidate.baseRevision+1||!Boolean.TRUE.equals(response.opt("organization_migration_committed")))
            throw invalid("尚未核对真实原组织登记；请重新读取，不自动重试。");
        Receipt r=new Receipt(obj(response.opt("organization_migration_receipt")),response.optLong("revision"));
        if(!request.equals(r.request)||!same(p.candidate.raw,r.candidate.raw))throw invalid("真实登记回执与明确名单、原档摘要不一致。");
        JSONObject before=p.selection.catalogue.before;
        for(String key:Arrays.asList("worldtime","chapter_after","chapter_through","chapter_source","people"))
            if(!same(before.opt(key),response.opt(key)))throw invalid("组织映射不能虚构人物、推进时间或重写章节。");
        if(response.optLong("worldtime",-1)!=r.time)throw invalid("运行登记时间和当前真实世界不一致。");
        JSONObject a=before.optJSONObject("domain"),b=response.optJSONObject("domain");
        if((a==null)!=(b==null))throw invalid("组织映射不能凭空开启或删除领域账本。");
        if(a!=null)for(String k:Arrays.asList("schema","owner","attributes","balances","inventory","entities","receipts","gift_policy","outgoing_gifts","gift_receipts",
            "pending_gift_count","gift_locked_inventory","discipleship_policy","disciple_offers","disciple_bindings","disciple_receipts"))
            if(!same(a.opt(k),b.opt(k)))throw invalid("真实组织映射不能动用旧资产、赠礼、收徒关系或奖励回执。");
        Map<String,JSONObject> prior=panels(before),next=panels(response);
        for(String key:Arrays.asList("status","profile","needs","inventory","relations","learning","system.account"))
            if(!same(prior.get(key),next.get(key)))throw invalid("旧本人状态或实际物资不应因组织映射发生变化。");
        JSONObject groups=next.get("organizations");JSONArray rows=array(groups==null?new JSONObject():groups,"rows",2048,true);boolean found=false;
        for(int i=0;i<rows.length();i++){
            JSONObject g=obj(rows.opt(i));
            if(r.candidate.orgId.equals(g.optString("id"))&&r.candidate.status.equals(g.optString("status"))&&
               "founder".equals(g.optString("own_role"))&&g.optLong("known_members",-1)==r.candidate.count){
                if(g.has("archive_existing")&&(!Boolean.TRUE.equals(g.opt("archive_existing"))||!r.candidate.name.equals(g.optString("label"))||
                    !"已确认现任管理者".equals(g.optString("own_role_text"))))throw invalid("运行组织的原名称或现任权限资料未核对。");
                found=true;break;}
        }
        if(!found)throw invalid("实际运行组织、具名人数或管理权限尚未核对。");
        Map<String,Receipt> all=new LinkedHashMap<>(readReceipts(response));Receipt own=all.remove(r.candidate.orgId);
        if(own==null||!same(own.raw,r.raw)||!sameReceiptMap(all,p.selection.catalogue.previous))throw invalid("原档登记记录没有实际保存，或其他组织被覆盖。");
        return r;
    }
    /** Actual persisted mapping for current panel labels; never infer an
     * historical founding or real-time headcount from an old receipt. */
    static Receipt receiptFor(JSONObject view,String orgId){
        if(view==null||orgId==null||!view.has("organization_migrations"))return null;
        try{return readReceipts(view).get(orgId);}catch(RuntimeException invalid){return null;}
    }
}
