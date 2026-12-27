package com.lumen.textworld;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;
import org.json.JSONObject;

/** Derived player-visible snapshot, never a replacement for M9 ledger.
 * Bounded, compressed local transcript column protects Android CursorWindow
 * from a single huge row. A malformed snapshot is never rendered as facts. */
final class CardHistory {
    private static final int RAW_LIMIT=4*1024*1024, ENCODED_LIMIT=1100000;
    static String encode(JSONObject catalogue,String world,long revision){
        if(catalogue==null)return "";
        try{
            if(world==null||!world.matches("[0-9a-f]{32}"))return "!invalid";
            WorldDetailCard.parseCatalogue(catalogue,"a",revision);
            JSONObject wrapper=new JSONObject().put("schema","TW-card-history-1").put("world",world).put("revision",revision).put("catalogue",catalogue);
            byte[] raw=wrapper.toString().getBytes(StandardCharsets.UTF_8);
            if(raw.length>RAW_LIMIT)return "!limit";
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            try(GZIPOutputStream zip=new GZIPOutputStream(out)){zip.write(raw);}
            String value="gz:"+Base64.getEncoder().encodeToString(out.toByteArray());
            return value.length()<=ENCODED_LIMIT?value:"!limit";
        }catch(Exception e){return "!invalid";}
    }
    static JSONObject decode(String value,String world,long revision){
        if(value==null||world==null||!world.matches("[0-9a-f]{32}")||!value.startsWith("gz:")||value.length()>ENCODED_LIMIT)return null;
        try{
            byte[] compressed=Base64.getDecoder().decode(value.substring(3));
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            try(GZIPInputStream in=new GZIPInputStream(new ByteArrayInputStream(compressed))){
                byte[] buf=new byte[8192];int n;while((n=in.read(buf))!=-1){if(out.size()+n>RAW_LIMIT)return null;out.write(buf,0,n);}
            }
            JSONObject wrapper=new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
            if(wrapper.length()!=4||!"TW-card-history-1".equals(wrapper.optString("schema"))||!world.equals(wrapper.optString("world"))||wrapper.optLong("revision",-1)!=revision)return null;
            JSONObject data=wrapper.getJSONObject("catalogue");
            WorldDetailCard.parseCatalogue(data,"a",revision);return data;
        }catch(Exception e){return null;}
    }
}
