package com.lumen.textworld;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import org.json.*;
/** Pure Java encoding/decoding of the same verified historical M9 DTO. */
public final class CardHistoryTest {
    static void need(boolean v){if(!v)throw new AssertionError("historical card validation");}
    public static void main(String[] args)throws Exception{
        JSONObject fixture=new JSONObject(new String(Files.readAllBytes(Paths.get(args[0])),StandardCharsets.UTF_8));
        JSONObject cat=fixture.getJSONObject("base");long rev=cat.getLong("revision");String world="11111111111111111111111111111111",other="22222222222222222222222222222222";
        String encoded=CardHistory.encode(cat,world,rev);need(encoded.startsWith("gz:"));
        JSONObject restored=CardHistory.decode(encoded,world,rev);need(restored!=null&&cat.similar(restored));
        need(CardHistory.decode(encoded,world,rev+1)==null);need(CardHistory.decode(encoded,other,rev)==null);need(CardHistory.decode("",world,rev)==null);
        need(CardHistory.decode("gz:not-base64",world,rev)==null);
        JSONObject wrong=new JSONObject(cat.toString()).put("actor","b");need("!invalid".equals(CardHistory.encode(wrong,world,rev)));
        need(CardHistory.decode(encoded.substring(0,encoded.length()/2),world,rev)==null);
        JSONObject extra=new JSONObject(cat.toString());extra.getJSONArray("cards").getJSONObject(0).put("arbitrary_code","should reject");
        need("!invalid".equals(CardHistory.encode(extra,world,rev)));
        System.out.println("PASS: exact real M9 card snapshot roundtrip; stale actor/world/revision, corruption, malformed data refused; no new facts.");
    }
}
