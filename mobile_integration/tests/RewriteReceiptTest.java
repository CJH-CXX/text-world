package com.lumen.textworld;
import org.json.JSONObject;
public final class RewriteReceiptTest {
    private static void need(boolean x){if(!x)throw new AssertionError("unsafe chapter update");}
    public static void main(String[] args)throws Exception{
        String a="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",b="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
        String f=new String(new char[64]).replace('\0','a'),g=new String(new char[64]).replace('\0','b');
        JSONObject view=new JSONObject().put("id",a).put("revision",9).put("chapter_through",7).put("chapter_source",f);
        JSONObject current=new JSONObject().put("kind","rewrite").put("target_revision",7).put("target_source",f).put("status","undone");
        need(RewriteReceipt.canApply(a,current,view)); // later system receipt still same chapter
        need(!RewriteReceipt.canApply(a,new JSONObject(current.toString()).put("target_revision",6),view));
        need(!RewriteReceipt.canApply(a,new JSONObject(current.toString()).put("target_source",g),view));
        need(!RewriteReceipt.canApply(b,current,view));
        need(!RewriteReceipt.canApply(a,current,new JSONObject(view.toString()).put("id",b)));
        need(!RewriteReceipt.canApply(a,new JSONObject(current.toString()).put("status","pending"),view));
        need(!RewriteReceipt.canApply(a,new JSONObject(current.toString()).put("target_revision","7"),view));
        JSONObject missing=new JSONObject(current.toString());missing.remove("target_source");need(!RewriteReceipt.canApply(a,missing,view));
        need(!RewriteReceipt.canApply(a,current,new JSONObject(view.toString()).put("chapter_through",9)));
        need(RewriteReceipt.canApply(a,new JSONObject(current.toString()).put("status","confirmed"),view));
        System.out.println("PASS: exact current source/world/chapter only, historical and forged receipts cannot update native prose.");
    }
}
