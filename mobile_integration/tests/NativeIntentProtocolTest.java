package com.lumen.textworld;
import org.json.JSONObject;

/** Host JVM verification of actual bridge DTO shapes; no network or Android device. */
public class NativeIntentProtocolTest {
    private static final String ID="11111111111111111111111111111111", TOKEN="22222222222222222222222222222222";
    private static JSONObject object(Object... pairs)throws Exception{
        JSONObject o=new JSONObject();for(int i=0;i<pairs.length;i+=2)o.put((String)pairs[i],pairs[i+1]);return o;
    }
    private static JSONObject read(int rev)throws Exception{return object("id",ID,"revision",rev,"narrative_mode","native");}
    private static void check(boolean ok){if(!ok)throw new AssertionError("native protocol contract");}
    private interface Block{void run()throws Exception;}
    private static void reject(Block b)throws Exception{
        boolean rejected=false;try{b.run();}catch(IllegalArgumentException expected){rejected=true;}check(rejected);
    }
    private static JSONObject preview()throws Exception{
        return read(4).put("native_intent",object("status","confirmation_required","revision",4,"token",TOKEN,
            "display","向许宁借出 1 灵石，约定归还 1 灵石","action",object("kind","civ_loan_offer","target","b","amount",1,"repayment",1),
            "risk","financial","requires_confirmation",true,"provider_calls",1));
    }
    public static void main(String[] args)throws Exception{
        NativeIntentProtocol.Result good=new NativeIntentProtocol.Result(read(5),ID,4);
        check(good.committed&&!good.confirmation);
        for(String status:new String[]{"clarify","unsupported"}){
            JSONObject r=read(4).put("native_intent",object("status",status,"clarification","请明确当前行动。","provider_calls",1));
            NativeIntentProtocol.Result no=new NativeIntentProtocol.Result(r,ID,4);
            check(!no.committed&&!no.confirmation&&no.notice().contains("请明确"));
            reject(()->no.confirmRequest(read(4),ID,"原话"));
        }
        NativeIntentProtocol.Result proposed=new NativeIntentProtocol.Result(preview(),ID,4);
        check(proposed.confirmation&&!proposed.committed&&proposed.display.contains("1 灵石")&&proposed.riskNotice().contains("财务"));
        check(!proposed.matches(read(5),ID)&&!proposed.matches(read(4),"33333333333333333333333333333333"));
        check(!proposed.matches(read(4).put("narrative_mode","legacy"),ID));
        // Cancelling does not call confirmRequest; the retained preview is an inert value.
        check(proposed.matches(read(4),ID));
        JSONObject q=proposed.confirmRequest(read(4),ID,"给许宁提供借款");
        check(q.length()==7&&q.getString("op").equals("act")&&q.getString("id").equals(ID)&&q.getInt("revision")==4
            &&q.getString("native_intent_token").equals(TOKEN)&&q.getBoolean("confirmed")&&!q.getBoolean("online"));
        check(!q.has("intent")&&!q.has("key")&&!q.has("model")&&!q.has("action"));
        reject(()->proposed.confirmRequest(read(4),ID,"再次发送"));
        reject(()->new NativeIntentProtocol.Result(read(4),ID,4));
        reject(()->new NativeIntentProtocol.Result(read(6),ID,4));
        reject(()->new NativeIntentProtocol.Result(preview().put("revision",5),ID,4));
        reject(()->new NativeIntentProtocol.Result(preview().put("id","33333333333333333333333333333333"),ID,4));
        JSONObject altered=preview();altered.getJSONObject("native_intent").put("risk","unknown");
        reject(()->new NativeIntentProtocol.Result(altered,ID,4));
        JSONObject altered2=preview();altered2.getJSONObject("native_intent").put("revision",3);
        reject(()->new NativeIntentProtocol.Result(altered2,ID,4));
        JSONObject altered3=preview();altered3.getJSONObject("native_intent").put("requires_confirmation",false);
        reject(()->new NativeIntentProtocol.Result(altered3,ID,4));
        System.out.println("PASS native free-input UI protocol: one committed turn, no-commit statuses, stale/malformed rejection, one-shot offline confirm");
    }
}
