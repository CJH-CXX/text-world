package com.lumen.textworld;
import org.json.JSONObject;
/** Confirmed presentation update may target only the exact current chapter's verified prefix. */
final class RewriteReceipt {
    private RewriteReceipt(){}
    private static long revision(JSONObject row,String key){
        if(row==null)return -1;Object value=row.opt(key);
        if(!(value instanceof Integer)&&!(value instanceof Long))return -1;
        long n=((Number)value).longValue();return n>0?n:-1;
    }
    static boolean sameChapter(String world,JSONObject receipt,JSONObject view){
        if(world==null||!world.matches("[a-f0-9]{32}")||receipt==null||view==null
                ||!world.equals(view.optString("id"))||!"rewrite".equals(receipt.optString("kind")))return false;
        long target=revision(receipt,"target_revision"),through=revision(view,"chapter_through"),current=revision(view,"revision");
        String fingerprint=receipt.optString("target_source");
        return target>0&&target==through&&through<=current&&fingerprint.matches("[a-f0-9]{64}")
                &&fingerprint.equals(view.optString("chapter_source"));
    }
    static boolean canApply(String world,JSONObject receipt,JSONObject view){
        return sameChapter(world,receipt,view)&&("confirmed".equals(receipt.optString("status"))||"undone".equals(receipt.optString("status")));
    }
}
