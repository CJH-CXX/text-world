package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;

import static com.lumen.textworld.MainActivity.obj;

/**
 * The editor owns its revision and immutable ledger. This client has no action operation.
 * It only accepts a receipt for the world, proposal and text the reader actually selected.
 */
final class RewriteTarget {
    static final int LIMIT = 600;
    static final String DEFAULT = "按当前文风重写本段。语言自然，保留人物原话和已经发生的事，不替玩家决定行动或感受。";
    static final String CHANGED = "这段剧情已有变化，请重新打开。";
    static final String UNCERTAIN = "未能核对重写回执。请重开存档核对正文，避免重复计费。";

    final String world, prose, passage, chapterSource;
    final int revision;
    final int portableAnchor;
    final boolean portable;
    private final int through, after;
    final long time;

    RewriteTarget(JSONObject view) {
        world = view.optString("id");
        revision = integer(view,"revision");
        through = view.has("chapter_through") ? integer(view,"chapter_through") : 0;
        after = view.has("chapter_after") ? integer(view,"chapter_after") : -1;
        prose = view.optString("text");
        passage = view.optString("passage");
        chapterSource = view.optString("chapter_source");
        time = view.optLong("worldtime",-1);
        portable=Boolean.TRUE.equals(view.opt("portable_world"));
        portableAnchor=portable?integer(view,"portable_anchor"):0;
    }

    boolean matches(String id, JSONObject view) {
        return canRewrite(view) && revision > 0 && time>=0 && world.matches("[a-f0-9]{32}") && !prose.trim().isEmpty()
            && world.equals(id) && sameLedger(view) && prose.equals(view.optString("text"))
            && passage.equals(view.optString("passage"));
    }

    /** Imported source material is not a generated chapter. A user can
     * revise only a genuinely settled post-import interval. Fail closed on
     * a missing/corrupt imported anchor, even if older UI has a rewrite link. */
    static boolean canRewrite(JSONObject view) {
        if(view==null)return false;
        if(view.has("portable_world")&&!(view.opt("portable_world") instanceof Boolean))return false;
        if(!Boolean.TRUE.equals(view.opt("portable_world")))return true;
        JSONObject checkpoint=view.optJSONObject("portable_continuation");
        if(checkpoint!=null&&Boolean.TRUE.equals(checkpoint.opt("can_continue_import")))return false;
        int anchor=integer(view,"portable_anchor");
        int from=integer(view,"chapter_after"),till=integer(view,"chapter_through");
        return anchor>=1&&till>anchor&&from>=anchor&&from<till&&till<=integer(view,"revision");
    }

    private boolean sameLedger(JSONObject view) {
        if (view==null||!canRewrite(view)||Boolean.TRUE.equals(view.opt("portable_world"))!=portable
                ||(portable&&integer(view,"portable_anchor")!=portableAnchor) || !world.equals(view.opt("id")) || integer(view,"revision")!=revision
                || !(view.opt("worldtime") instanceof Number) || view.optDouble("worldtime",-1)!=time
                || !(view.opt("text") instanceof String)) return false;
        // Modern views bind a chapter to an exact interval, even if a later system
        // exchange advanced the world revision. Earlier views have neither field.
        if (through==0) return !view.has("chapter_through") && !view.has("chapter_after") && after==-1;
        return through>=1 && through<=revision && after>=0 && after<through
                && validHash(chapterSource) && chapterSource.equals(view.opt("chapter_source"))
                && integer(view,"chapter_through")==through && integer(view,"chapter_after")==after;
    }

    private static int integer(JSONObject row,String field) {
        Object n=row.opt(field);
        if (!(n instanceof Integer) && !(n instanceof Long)) return -1;
        long value=((Number)n).longValue();
        return value<0 || value>Integer.MAX_VALUE ? -1 : (int)value;
    }

    private boolean currentChapter(int target) {
        return target>0 && target<=revision && (through==0 || target==through);
    }

    private boolean matchingSource(JSONObject row) {
        return through==0||validHash(chapterSource)&&chapterSource.equals(row.opt("target_source"));
    }

    JSONObject statusRequest() { return obj("op","advisor_status","id",world); }

    /** A system exchange can advance the ledger while the current episode stays the same. */
    JSONObject lastUndoable(JSONObject status) {
        JSONArray rows = status.optJSONArray("edits");
        if (rows == null) return null;
        for (int i=rows.length()-1;i>=0;i--) {
            JSONObject row = rows.optJSONObject(i);
            if (row==null || !"rewrite".equals(row.optString("kind"))
                    || !"confirmed".equals(row.optString("status")) || !Boolean.TRUE.equals(row.opt("undoable"))
                    || !validToken(row.optString("id"))) continue;
            JSONObject result = row.optJSONObject("result");
            JSONObject saved = result==null ? null : result.optJSONObject("rewrite");
            int target = integer(row,"target_revision");
            if (!currentChapter(target) || !matchingSource(row) || !approved(saved) || !prose.equals(saved.optString("text"))) continue;
            String savedId = saved.optString("passage_id");
            if (!passage.isEmpty() && !savedId.isEmpty() && !passage.equals(savedId)) continue;
            if (through==target || target==revision || (!passage.isEmpty() && passage.equals(savedId))) return row;
        }
        return null;
    }

    JSONObject preview(String instruction) {
        if (!validInstruction(instruction)) throw new IllegalArgumentException("请输入 1–600 字本次重写要求。");
        return obj("op","advisor_preview","id",world,"proposal",obj("kind","rewrite","text",instruction));
    }

    JSONObject resume(JSONObject card, JSONArray pending) {
        if (card==null || pending==null) return null;
        String text=card.optString("text","");
        if (!validInstruction(text)) return null;
        try {
            confirmation(card,text);
            for (int i=0;i<pending.length();i++) {
                JSONObject entry=pending.optJSONObject(i);
                if (entry==null || !card.optString("id").equals(entry.opt("id"))) continue;
                confirmation(entry,text);
                if (integer(card,"target_revision")==integer(entry,"target_revision")) return entry;
            }
        } catch (IOException stale) { return null; }
        return null;
    }

    JSONObject confirmation(JSONObject preview, String instruction) throws IOException {
        String token = preview.optString("token");
        int target = integer(preview,"target_revision");
        if (!validInstruction(instruction)||!validToken(token) || !token.equals(preview.optString("id"))
                || !"rewrite".equals(preview.optString("kind"))
                || !"pending".equals(preview.opt("status")) || !currentChapter(target) || !matchingSource(preview)
                || !instruction.equals(preview.optString("text"))
                || revision!=integer(preview,"revision")) throw new IOException(CHANGED);
        return obj("op","advisor_confirm","id",world,"revision",revision,"token",token);
    }

    JSONObject undo(JSONObject edit) {
        if(edit==null||!"rewrite".equals(edit.optString("kind"))||!"confirmed".equals(edit.optString("status"))||
                !Boolean.TRUE.equals(edit.opt("undoable"))||!validToken(edit.optString("id"))||
                !currentChapter(integer(edit,"target_revision"))||!matchingSource(edit))throw new IllegalArgumentException("不属于当前章节的可撤销改写。");
        return obj("op","advisor_undo","id",world,"revision",revision,"edit_id",edit.optString("id"));
    }

    JSONObject checked(JSONObject receipt, JSONObject edit, boolean undo) throws IOException, JSONException {
        String problem = undo ? "无法核对撤销结果，请重新打开存档。" : UNCERTAIN;
        String token = edit.optString("id");
        int target = integer(edit,"target_revision");
        JSONObject view = receipt.optJSONObject("view");
        if (!"rewrite".equals(edit.optString("kind"))||!validToken(token) || !token.equals(receipt.optString("id")) || !currentChapter(target)
                || !matchingSource(edit) || !matchingSource(receipt) || (through>0&&target!=integer(receipt,"target_revision"))
                || !sameLedger(view) || !(view.opt("text") instanceof String) || view.optString("text").trim().isEmpty()
                || ((!undo || receipt.has("action_executed")) && !Boolean.FALSE.equals(receipt.opt("action_executed")))
                || revision!=integer(receipt,"revision")
                || !(undo ? "undone" : "confirmed").equals(receipt.optString("status"))
                || !"rewrite".equals(receipt.optString("kind",undo?"rewrite":""))) throw new IOException(problem);
        if (!undo) {
            JSONObject result = receipt.optJSONObject("result");
            JSONObject saved = result==null ? null : result.optJSONObject("rewrite");
            if (target!=integer(receipt,"target_revision") || !approved(saved)
                    || !token.equals(receipt.opt("token")) || !edit.optString("text").equals(receipt.opt("text"))
                    || !view.optString("text").equals(saved.opt("text"))
                    || !view.optString("passage").equals(saved.optString("passage_id")))
                throw new IOException(problem);
        }
        // Independently require the mobile lead's canonical prefix-bound
        // receipt gate. Pass the actual receipt and view separately, unchanged.
        if(through>0&&!RewriteReceipt.canApply(world,receipt,view))throw new IOException(problem);
        return receipt;
    }

    private static boolean approved(JSONObject result) {
        if (result==null) return false;
        String status = result.optString("literary_status");
        return ("verified".equals(status) || "reviewed".equals(status))
                && result.opt("text") instanceof String && !result.optString("text").trim().isEmpty();
    }
    private static boolean validInstruction(String value) {
        return value!=null&&value.codePoints().anyMatch(c->!Character.isWhitespace(c)&&!Character.isSpaceChar(c))
                &&value.indexOf('\0')<0&&value.codePointCount(0,value.length())<=LIMIT;
    }
    private static boolean validHash(String value) { return value!=null&&value.matches("[a-f0-9]{64}"); }
    private static boolean validToken(String value) { return value.matches("[a-f0-9]{32}"); }
}
