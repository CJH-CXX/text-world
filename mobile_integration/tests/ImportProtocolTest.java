package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.MessageDigest;
import java.util.*;

public final class ImportProtocolTest {
    private static int checks;
    interface Attempt { void run()throws Exception; }
    static void ok(boolean value,String what){checks++;if(!value)throw new AssertionError(what);}
    static void bad(Attempt f,String what)throws Exception{
        checks++;try{f.run();}catch(IllegalArgumentException|IOException expected){return;}
        throw new AssertionError("accepted "+what);
    }
    static JSONObject copy(JSONObject o){return new JSONObject(o.toString());}
    static JSONObject obj(Object... pairs){
        JSONObject o=new JSONObject();for(int i=0;i<pairs.length;i+=2)o.put((String)pairs[i],pairs[i+1]);return o;
    }
    static String sha(byte[] b)throws Exception{
        StringBuilder s=new StringBuilder();for(byte x:MessageDigest.getInstance("SHA-256").digest(b))s.append(String.format("%02x",x&255));return s.toString();
    }

    public static void main(String[] argv)throws Exception{
        byte[] text="原文\n\n河灯🕯".getBytes(StandardCharsets.UTF_8);
        List<long[]> progress=new ArrayList<>();
        ImportProtocol.ReadData d=ImportProtocol.read(new ByteArrayInputStream(text),-1,100,()->false,
            (n,total,done)->progress.add(new long[]{n,total,done?1:0}));
        ok(d.content.equals(new String(text,StandardCharsets.UTF_8)),"exact content");
        ok(d.bytes==text.length,"real UTF8 byte count");ok(d.digest.equals(sha(text)),"exact raw SHA");
        ok(progress.get(0)[0]==0&&progress.get(0)[1]==-1&&progress.get(0)[2]==0,"unknown total is not invented");
        long[] last=progress.get(progress.size()-1);ok(last[0]==text.length&&last[1]==text.length&&last[2]==1,"verified EOF progress");
        progress.clear();
        ImportProtocol.read(new ByteArrayInputStream(text),1,100,()->false,(n,total,done)->progress.add(new long[]{n,total,done?1:0}));
        ok(progress.stream().anyMatch(row->row[0]>1&&row[1]==-1&&row[2]==0),"incorrect provider size becomes unknown");
        bad(()->ImportProtocol.read(new ByteArrayInputStream(text),200,100,null,null),"declared overflow");
        bad(()->ImportProtocol.read(new ByteArrayInputStream(text),-1,5,null,null),"measured overflow");
        bad(()->ImportProtocol.read(new ByteArrayInputStream(new byte[]{(byte)0xc3,0x28}),-1,100,null,null),"invalid UTF8");
        bad(()->ImportProtocol.read(new ByteArrayInputStream(new byte[0]),-1,100,null,null),"empty");
        bad(()->ImportProtocol.read(new ByteArrayInputStream(new byte[]{0x20,0x0a}),-1,100,null,null),"blank");
        bad(()->ImportProtocol.read(new ByteArrayInputStream(text),-1,100,()->true,null),"user cancellation");
        byte[] bom="\ufeff正文".getBytes(StandardCharsets.UTF_8);
        ImportProtocol.ReadData b=ImportProtocol.read(new ByteArrayInputStream(bom),-1,100,null,null);
        ok(b.digest.equals(sha(bom))&&b.content.charAt(0)=='\ufeff',"raw BOM preserved for hash");

        ImportProtocol.Stages st=new ImportProtocol.Stages();
        ok(st.states.get(ImportProtocol.Stage.VALIDATE)==ImportProtocol.StageStatus.WAITING,"no fake validation");
        st.measuredRead(false);ok(st.states.get(ImportProtocol.Stage.READ)==ImportProtocol.StageStatus.ACTIVE,"local read active");
        st.measuredRead(true);st.phase("parsing","active",ImportProtocol.SourceMode.JSON);
        ok(st.states.get(ImportProtocol.Stage.PARSE)==ImportProtocol.StageStatus.ACTIVE,"parse arrived");
        ok(st.states.get(ImportProtocol.Stage.MIGRATE)==ImportProtocol.StageStatus.WAITING,"no fake stage");
        st.phase("mapping","active",ImportProtocol.SourceMode.JSON);
        ok(st.states.get(ImportProtocol.Stage.PARSE)==ImportProtocol.StageStatus.DONE,"parse boundary");
        st.phase("validating","active",ImportProtocol.SourceMode.JSON);
        ok(st.states.get(ImportProtocol.Stage.VALIDATE)==ImportProtocol.StageStatus.ACTIVE,"actual validating");
        st.phase("ready","active",ImportProtocol.SourceMode.JSON);
        ok(st.states.get(ImportProtocol.Stage.VALIDATE)==ImportProtocol.StageStatus.DONE,"real ready signal");
        ImportProtocol.Stages nt=new ImportProtocol.Stages();
        nt.phase("validating","active",ImportProtocol.SourceMode.NATIVE);
        ok(nt.states.get(ImportProtocol.Stage.MIGRATE)==ImportProtocol.StageStatus.SKIPPED,"native no fake migration");

        JSONObject runtime=new JSONObject(new String(Files.readAllBytes(Paths.get(argv[0])),StandardCharsets.UTF_8));
        JSONObject e=runtime.getJSONObject("external"),ext=e.getJSONObject("preview");String ed=e.getString("digest");
        ImportProtocol.Preview ep=ImportProtocol.preview(ext,ImportProtocol.SourceMode.JSON,ed);
        ok(ep.canConfirm&&!ep.usesModel,"actual offline external ready");
        ok(ep.title.equals("石桥行旅·测试档")&&ep.playerName.equals("林舟"),"actual title/player");
        ok(ep.chapter==4&&ep.original==1&&ep.summaryOnly==1&&ep.missing==1&&ep.unknown==1,"actual separate counts");
        ok(ep.chapterLabel().contains("渡河前"),"actual current chapter");
        ok(ep.people.size()==1&&ep.people.get(0).name.equals("顾竹"),"actual major person");
        bad(()->ImportProtocol.preview(ext,ImportProtocol.SourceMode.NATIVE,ed),"wrong source mode");
        bad(()->ImportProtocol.preview(ext,ImportProtocol.SourceMode.JSON,"0".repeat(64)),"wrong source SHA");
        JSONObject x=copy(ext);x.remove("token");bad(()->ImportProtocol.preview(x,ImportProtocol.SourceMode.JSON,ed),"missing token");
        JSONObject y=copy(ext);y.remove("can_confirm");bad(()->ImportProtocol.preview(y,ImportProtocol.SourceMode.JSON,ed),"missing ready status");
        JSONObject z=copy(ext);z.put("uses_model",true);bad(()->ImportProtocol.preview(z,ImportProtocol.SourceMode.JSON,ed,true),"model forbidden in JSON");
        JSONObject stage=copy(ext);stage.getJSONArray("stages").getJSONObject(3).put("status","blocked");
        bad(()->ImportProtocol.preview(stage,ImportProtocol.SourceMode.JSON,ed),"blocked validation cannot confirm");
        JSONObject missing=copy(ext);missing.put("player_name",JSONObject.NULL);
        bad(()->ImportProtocol.preview(missing,ImportProtocol.SourceMode.JSON,ed),"missing player");
        JSONObject noConfirm=copy(ext);noConfirm.put("requires_confirmation",false);
        bad(()->ImportProtocol.preview(noConfirm,ImportProtocol.SourceMode.JSON,ed),"no confirmation contract");
        JSONObject nat=runtime.getJSONObject("native");
        ImportProtocol.Preview np=ImportProtocol.preview(nat.getJSONObject("preview"),ImportProtocol.SourceMode.NATIVE,nat.getString("digest"));
        ok(np.canConfirm&&np.stages.get(ImportProtocol.Stage.MIGRATE)==ImportProtocol.StageStatus.SKIPPED,"native real replay");
        JSONObject blocked=runtime.getJSONObject("naturalBlocked");
        ImportProtocol.Preview nb=ImportProtocol.preview(blocked.getJSONObject("preview"),ImportProtocol.SourceMode.NATURAL,blocked.getString("digest"));
        ok(!nb.canConfirm&&nb.requiresInput&&!nb.usesModel&&!nb.missingFields.isEmpty(),"actual natural local block");
        JSONObject authorized=runtime.getJSONObject("naturalAuthorized");
        bad(()->ImportProtocol.preview(authorized.getJSONObject("preview"),ImportProtocol.SourceMode.NATURAL,authorized.getString("digest")),"no explicit model authorization");
        ImportProtocol.Preview na=ImportProtocol.preview(authorized.getJSONObject("preview"),ImportProtocol.SourceMode.NATURAL,authorized.getString("digest"),true);
        ok(na.usesModel&&na.canConfirm&&na.original==2,"explicit authorized deterministic test provider, real source");
        String externalId=ImportProtocol.confirmedId(runtime.getJSONObject("confirmed")),nativeId=ImportProtocol.confirmedId(runtime.getJSONObject("nativeConfirmed"));
        ok(!externalId.equals(nativeId),"actual two independent commit IDs");bad(()->ImportProtocol.confirmedId(obj("id",nativeId)),"no imported receipt");
        bad(()->ImportProtocol.confirmedId(obj("status","imported","id","wrong")),"bad ID");

        JSONObject history=runtime.getJSONObject("history");
        ImportProtocol.ArchivePage page=new ImportProtocol.ArchivePage(history,0,4);
        ok(page.total==4&&page.offset==0&&page.next==null,"actual history page");
        ok(page.items.get(0).kind==ImportProtocol.HistoryKind.ORIGINAL&&page.items.get(0).text.equals("林舟走到桥边。\n\n石桥镇正在下雨。"),"exact original paragraph");
        ok(page.items.get(1).kind==ImportProtocol.HistoryKind.SUMMARY&&page.items.get(1).kind.label.contains("非原文"),"summary distinction");
        ok(page.items.get(2).kind==ImportProtocol.HistoryKind.MISSING&&page.items.get(2).text==null,"gap no invented prose");
        ok(page.items.get(3).kind==ImportProtocol.HistoryKind.UNKNOWN&&page.items.get(3).chapter==null&&page.items.get(3).heading().contains("章节号未提供"),"unlabeled chapter not inferred");
        bad(()->new ImportProtocol.ArchivePage(history,1,4),"stale page offset");
        JSONObject fabricated=copy(history);fabricated.getJSONArray("items").getJSONObject(2).put("text","虚构");
        bad(()->new ImportProtocol.ArchivePage(fabricated,0,4),"missing with fabricated text");
        JSONObject truncated=copy(history);truncated.put("total",5);
        bad(()->new ImportProtocol.ArchivePage(truncated,0,4),"missing next cursor");
        JSONObject p1=obj("offset",0,"total",4,"next_offset",2,"items",new JSONArray(Arrays.asList(history.getJSONArray("items").getJSONObject(0),history.getJSONArray("items").getJSONObject(1))));
        ok(new ImportProtocol.ArchivePage(p1,0,2).next==2,"cursor page");
        p1.put("next_offset",3);bad(()->new ImportProtocol.ArchivePage(p1,0,2),"bad next cursor");
        ok(ImportProtocol.pendingChoices(obj("portable_world",false)).isEmpty(),"normal world no imported suggestions");
        JSONObject cont=obj("can_continue_import",true,"pending_choices",new JSONArray(Arrays.asList(
            obj("id","one","status","pending_not_executed","text","守候门前"),obj("id","two","status","committed","text","不能重放"))));
        JSONObject view=obj("portable_world",true,"portable_continuation",cont);
        ok(ImportProtocol.pendingChoices(view).equals(Collections.singletonList("守候门前")),"only pending exact draft");
        cont.put("can_continue_import",false);ok(ImportProtocol.pendingChoices(view).isEmpty(),"after commit no stale imported suggestion");
        ok(!ImportProtocol.safeError("Traceback /workspace/a Bearer secret").contains("secret"),"default technical error sanitized");
        System.out.println("ImportProtocol: "+checks+" assertions pass (actual runtime response fixtures; no paid provider)");
    }
}
