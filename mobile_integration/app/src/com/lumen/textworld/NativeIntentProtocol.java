package com.lumen.textworld;

import org.json.JSONObject;
import org.json.JSONException;

/** Strict UI boundary for the native free-input bridge. A proposal is not a turn. */
final class NativeIntentProtocol {
    private NativeIntentProtocol(){}
    static boolean enabled(JSONObject view){return view!=null&&"native".equals(view.optString("narrative_mode"));}
    private static IllegalArgumentException bad(){return new IllegalArgumentException("未核对到有效行动结果，请刷新世界后重新输入。");}
    private static int rev(JSONObject o){
        Object x=o.opt("revision");
        if(!(x instanceof Integer)&&!(x instanceof Long))throw bad();
        long n=((Number)x).longValue();if(n<1||n>Integer.MAX_VALUE)throw bad();return (int)n;
    }
    private static String required(JSONObject o,String k,int max){
        Object x=o.opt(k);if(!(x instanceof String))throw bad();
        String s=(String)x;if(s.trim().isEmpty()||s.length()>max)throw bad();return s;
    }
    static final class Result {
        final String world,status,message,display,risk,token; final int revision;
        final boolean committed,confirmation; private boolean used;
        Result(JSONObject response,String id,int before){
            if(response==null||id==null||!id.matches("[a-f0-9]{32}")||!id.equals(response.optString("id"))||!enabled(response))throw bad();
            world=id;revision=rev(response);JSONObject proposal=response.optJSONObject("native_intent");
            if(revision>before){
                if(revision!=before+1L||response.has("native_intent"))throw bad();
                committed=true;confirmation=false;status="committed";message=display=risk=token="";return;
            }
            if(revision!=before||proposal==null)throw bad();
            committed=false;status=required(proposal,"status",32);confirmation="confirmation_required".equals(status);
            if(confirmation){
                if(rev(proposal)!=before||!Boolean.TRUE.equals(proposal.opt("requires_confirmation")))throw bad();
                token=required(proposal,"token",32);if(!token.matches("[a-f0-9]{32}"))throw bad();
                display=required(proposal,"display",2000);risk=required(proposal,"risk",32);
                if(!("financial".equals(risk)||"irreversible".equals(risk)||"ordinary".equals(risk)))throw bad();
                JSONObject action=proposal.optJSONObject("action");
                if(action==null||action.length()<1||action.length()>20||!required(action,"kind",60).matches("[A-Za-z_][A-Za-z_0-9]*"))throw bad();
                message="";
            }else{
                if(!("clarify".equals(status)||"unsupported".equals(status))||proposal.has("token")||proposal.has("action"))throw bad();
                message=required(proposal,"clarification",600);display=risk=token="";
            }
        }
        String notice(){
            return "clarify".equals(status)?message+" 请修改输入后再试。":
                "unsupported".equals(status)?message+" 可调整行动或查看当前可选行动。":message;
        }
        String riskNotice(){
            return "financial".equals(risk)?"此行动涉及真实世界内资源或财务结算。":
                "irreversible".equals(risk)?"此行动涉及材料消耗、规则或其他不可轻易撤销的变化。":
                "此行动涉及承诺或修习过程，请核对后执行。";
        }
        boolean matches(JSONObject current,String currentWorld){
            if(!confirmation||used||!world.equals(currentWorld)||!enabled(current)||!world.equals(current.optString("id")))return false;
            try{return rev(current)==revision;}catch(RuntimeException invalid){return false;}
        }
        JSONObject confirmRequest(JSONObject current,String currentWorld,String words){
            if(!matches(current,currentWorld))throw bad();
            used=true;
            // Only the exact retained host token is submitted. This is an
            // offline commit, not a second model request or altered action.
            try{return new JSONObject().put("op","act").put("id",world).put("revision",revision)
                .put("native_intent_token",token).put("confirmed",true).put("online",false).put("display_words",words);}
            catch(JSONException invalid){throw bad();}
        }
    }
}
