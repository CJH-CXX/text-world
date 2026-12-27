package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.nio.charset.StandardCharsets;
import static com.lumen.textworld.MainActivity.obj;

public final class ReaderContractsTest {
    private static int checks;
    interface Run {void run()throws Exception;}
    static void ok(boolean value,String msg){checks++;if(!value)throw new AssertionError(msg);}
    static void bad(Run r,String msg)throws Exception{
        checks++;try{r.run();}catch(IllegalArgumentException|IOException expected){return;}
        throw new AssertionError("accepted invalid "+msg);
    }
    static JSONObject copy(JSONObject o){return new JSONObject(o.toString());}
    static JSONObject mutate(JSONObject src,String key,Object value){JSONObject j=copy(src);j.put(key,value);return j;}
    static final String BAD="ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff";
    public static void main(String[] args)throws Exception {
        JSONObject fixture=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        JSONObject normal=fixture.getJSONObject("normal"),preview=fixture.getJSONObject("preview"),rewritten=fixture.getJSONObject("rewritten"),
                undone=fixture.getJSONObject("undone"),status=fixture.getJSONObject("status"),edits=fixture.getJSONObject("editStatus");
        String world=normal.getString("id"),source=normal.getString("chapter_source");
        RewriteTarget target=new RewriteTarget(normal);
        ok(target.matches(world,normal),"real current view check");
        ok(!target.matches("b".repeat(32),normal),"foreign world");
        ok(!target.matches(world,mutate(normal,"chapter_source",BAD)),"source hash");
        ok(!target.matches(world,mutate(normal,"chapter_after",0)),"wrong interval");
        ok(!target.matches(world,mutate(normal,"worldtime",999999)),"world time changed");
        ok(!target.matches(world,mutate(normal,"text","伪造正文")),"stale prose");
        JSONObject missing=copy(normal);missing.remove("chapter_source");
        ok(!new RewriteTarget(missing).matches(world,missing),"modern source required");
        ok("advisor_preview".equals(target.preview(RewriteTarget.DEFAULT).getString("op")),"explicit preview only");
        bad(()->target.preview(" \\n " .replace("\\n","\n")),"blank");
        bad(()->target.preview("字".repeat(601)),"instruction limit");
        bad(()->target.preview("\u3000\u00a0"),"Unicode whitespace");
        JSONObject confirmation=target.confirmation(preview,preview.getString("text"));
        ok("advisor_confirm".equals(confirmation.getString("op"))&&preview.getString("id").equals(confirmation.getString("token")),"actual matching token");
        ok(!confirmation.has("key")&&!confirmation.has("online"),"pure target does not send credentials");
        ok(target.resume(preview,status.getJSONArray("pending"))!=null,"actual stored pending token");
        bad(()->target.confirmation(mutate(preview,"target_source",BAD),preview.getString("text")),"preview source mismatch");
        bad(()->target.confirmation(mutate(preview,"target_revision",normal.getInt("chapter_after")),preview.getString("text")),"preview old chapter");
        bad(()->target.confirmation(mutate(preview,"kind","act"),preview.getString("text")),"wrong kind cannot act");
        bad(()->target.confirmation(mutate(preview,"status","confirmed"),preview.getString("text")),"already committed");
        bad(()->target.confirmation(mutate(preview,"token","0".repeat(32)),preview.getString("text")),"wrong token");
        ok(target.resume(preview,new JSONArray().put(mutate(preview,"target_source",BAD)))==null,"cannot reuse tampered pending");
        ok(target.resume(preview,new JSONArray().put(mutate(preview,"kind","act")))==null,"pending unrelated");
        JSONObject acceptedReceipt=target.checked(copy(rewritten),preview,false);
        JSONObject checked=acceptedReceipt.getJSONObject("view");
        ok(acceptedReceipt.getInt("target_revision")==normal.getInt("chapter_through"),"actual receipt target");
        ok(acceptedReceipt.getString("target_source").equals(source),"actual receipt source");
        ok(!checked.has("target_source")&&!checked.has("target_revision"),"do not inject source target into current read view");
        ok(checked.getString("text").equals(rewritten.getJSONObject("result").getJSONObject("rewrite").getString("text")),"only reviewed text");
        // Every changed dimension must be rejected before the UI updates its transcript.
        for(String key:new String[]{"id","token","target_source","kind","status","text"}){
            JSONObject wrong=mutate(rewritten,key,"wrong");
            bad(()->target.checked(wrong,preview,false),"receipt "+key);
        }
        for(String key:new String[]{"revision","target_revision"}){
            JSONObject wrong=mutate(rewritten,key,999999);
            bad(()->target.checked(wrong,preview,false),"receipt "+key);
        }
        bad(()->target.checked(mutate(rewritten,"action_executed",true),preview,false),"mutation of ledger");
        for(String field:new String[]{"id","text","passage","chapter_source"}){
            JSONObject wrong=copy(rewritten);wrong.getJSONObject("view").put(field,"bad");
            bad(()->target.checked(wrong,preview,false),"view "+field);
        }
        for(String field:new String[]{"revision","worldtime","chapter_after","chapter_through"}){
            JSONObject wrong=copy(rewritten);wrong.getJSONObject("view").put(field,99999);
            bad(()->target.checked(wrong,preview,false),"view "+field);
        }
        JSONObject notReviewed=copy(rewritten);notReviewed.getJSONObject("result").getJSONObject("rewrite").put("literary_status","unchecked");
        bad(()->target.checked(notReviewed,preview,false),"not reviewed");
        JSONObject notText=copy(rewritten);notText.getJSONObject("result").getJSONObject("rewrite").put("text","未核对的另一段");
        bad(()->target.checked(notText,preview,false),"display differs from audited text");

        JSONObject after=rewritten.getJSONObject("view");
        RewriteTarget afterTarget=new RewriteTarget(after);
        JSONObject last=afterTarget.lastUndoable(edits);
        ok(last!=null&&last.getString("id").equals(preview.getString("id")),"actual last current rewrite");
        ok("advisor_undo".equals(afterTarget.undo(last).getString("op")),"undo is read-only presentation");
        JSONObject wrongEdit=mutate(last,"target_source",BAD);
        bad(()->afterTarget.undo(wrongEdit),"historical source mismatch");
        JSONObject older=mutate(last,"target_revision",normal.getInt("chapter_after"));
        bad(()->afterTarget.undo(older),"older chapter is not current");
        ok(afterTarget.lastUndoable(obj("edits",new JSONArray().put(older)))==null,"historical undo not offered as current");
        JSONObject undoChecked=afterTarget.checked(copy(undone),last,true).getJSONObject("view");
        ok(undoChecked.getString("text").equals(normal.getString("text")),"actual offline restored exact original");
        bad(()->afterTarget.checked(mutate(undone,"target_source",BAD),last,true),"bad undo source");
        bad(()->afterTarget.checked(mutate(undone,"target_revision",999999),last,true),"bad undo target");
        // A system receipt may change only world revision, not the chapter interval.
        JSONObject later=mutate(after,"revision",after.getInt("revision")+1);
        RewriteTarget laterTarget=new RewriteTarget(later);
        ok(laterTarget.matches(world,later)&&laterTarget.lastUndoable(edits)!=null,"later same-chapter ledger receipt");

        JSONObject anchor=fixture.getJSONObject("importAnchor");
        ok(!RewriteTarget.canRewrite(anchor),"imported source checkpoint not writable");
        ok(!new RewriteTarget(anchor).matches(anchor.getString("id"),anchor),"no rewrite confirmation on source");
        JSONObject post=fixture.getJSONObject("importPost"),ip=fixture.getJSONObject("importPreview"),ic=fixture.getJSONObject("importRewrite");
        RewriteTarget newChapter=new RewriteTarget(post);
        ok(RewriteTarget.canRewrite(post)&&newChapter.matches(post.getString("id"),post),"actual settled post-import chapter allowed");
        ok(newChapter.checked(copy(ic),ip,false).has("view"),"actual post-import reviewed receipt");
        JSONObject crosses=mutate(post,"chapter_after",0);
        ok(!RewriteTarget.canRewrite(crosses),"crosses immutable import prefix");
        ok(!RewriteTarget.canRewrite(mutate(post,"portable_anchor",JSONObject.NULL)),"missing import anchor fails closed");
        JSONObject wrongAnchorReceipt=copy(ic);wrongAnchorReceipt.getJSONObject("view").put("portable_anchor",0);
        bad(()->newChapter.checked(wrongAnchorReceipt,ip,false),"import anchor changed");
        JSONObject noPortable=copy(ic);noPortable.getJSONObject("view").put("portable_world",false);
        bad(()->newChapter.checked(noPortable,ip,false),"import scope changed");

        JSONObject prefs=fixture.getJSONObject("prefs"),saved=fixture.getJSONObject("updatedPrefs");
        WritingProfile profile=new WritingProfile(prefs);
        ok(profile.styles&&!profile.edited(""),"real V029 profile unmodified");
        profile.select("style","古典仙侠");profile.select("dialogue","丰富");
        JSONObject change=profile.changes("");
        ok(change.length()==2&&!change.has("perspective"),"only changed fields");
        ok(profile.accepted(saved,change),"actual exact settings acknowledgement");
        ok(!profile.accepted(mutate(saved,"pace","快节奏"),change),"unexpected setting change rejected");
        JSONObject partial=copy(prefs);partial.remove("custom_style");
        bad(()->new WritingProfile(partial),"partial modern profile");
        bad(()->profile.select("style","不存在的文风"),"unknown enum");
        bad(()->profile.select("perspective","上帝视角"),"no unrequested scope expansion");
        profile.select("psychology","丰富");profile.inner(false);
        ok(!profile.inner(),"inner switch off");
        profile.inner(true);ok(profile.inner()&&profile.depth().equals("丰富"),"preserved inner depth");
        profile.select("style","自定义");
        String supplementary="🪷".repeat(240);
        ok(profile.changes(supplementary).getString("custom_style").equals(supplementary),"240 Unicode code points");
        bad(()->profile.changes(supplementary+"字"),"241 Unicode points");
        bad(()->profile.changes("  "),"blank custom");
        bad(()->profile.changes("\u3000\u00a0"),"Unicode whitespace custom");
        profile.select("style","现代白话");
        ok(!profile.changes(supplementary).has("custom_style"),"hidden draft not saved");
        JSONObject advanced=mutate(prefs,"perspective","多人物视角");
        WritingProfile protectedProfile=new WritingProfile(advanced);
        ok(protectedProfile.perspectives().length==4,"existing setting available without expansion");
        bad(()->protectedProfile.select("perspective","上帝视角"),"no increase from advanced");
        protectedProfile.select("length","短");
        ok(!protectedProfile.changes("").has("perspective"),"preserve existing advanced");
        JSONObject changedScope=copy(advanced);changedScope.put("length","短").put("perspective","上帝视角");
        ok(!protectedProfile.accepted(changedScope,protectedProfile.changes("")),"unexpected scope expansion rejected");
        protectedProfile.select("perspective","第一人称");
        ok("第一人称".equals(protectedProfile.changes("").getString("perspective")),"explicit reduce prior scope");
        System.out.println("V030 ReaderContracts: "+checks+" assertions passed with real current V029-compatible receipts; source binding and old/import history preserved.");
    }
}
