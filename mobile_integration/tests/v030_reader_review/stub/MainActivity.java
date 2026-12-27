package com.lumen.textworld;
import org.json.JSONObject;
/** Test-only adapter supplying the production pure JSON builder; no Android or network. */
final class MainActivity {
    static JSONObject obj(Object... pairs){
        JSONObject result=new JSONObject();
        for(int i=0;i<pairs.length;i+=2)result.put((String)pairs[i],pairs[i+1]);
        return result;
    }
}
