package com.lumen.textworld;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Bundle;
import org.json.JSONObject;
import org.json.JSONArray;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.file.Files;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;
import static com.lumen.textworld.MainActivity.obj;

/** Actual same temporary QA-signature V027 / V034 -> V2 upgrade, not a
 * same-version reinstall. Only disposable emulator, synthetic local key/data. */
public final class RuntimeUpgradeInstrumentation extends Instrumentation{
    private Bundle args;
    private static final String SYNTHETIC="SYNTHETIC-V027-UPGRADE-KEY-NOT-A-CREDENTIAL-8fd1";
    private static final String MODEL="deepseek-flash";
    private static final String STATE="qa-real-upgrade-fixture.json";
    @Override public void onCreate(Bundle b){super.onCreate(b);args=b;start();}
    static void need(boolean ok,String msg){if(!ok)throw new IllegalStateException(msg);}
    private JSONObject q(JSONObject data)throws Exception{return PythonBridge.invoke(getTargetContext(),data);}
    private static String hash(byte[] raw)throws Exception{
        StringBuilder b=new StringBuilder();for(byte x:MessageDigest.getInstance("SHA-256").digest(raw))b.append(String.format(Locale.ROOT,"%02x",x&255));return b.toString();
    }
    private static JSONArray eventHashes(JSONObject exported)throws Exception{
        JSONObject env=new JSONObject(exported.getString("content"));
        JSONArray ev=env.getJSONArray("events"),out=new JSONArray();
        for(int i=0;i<ev.length();i++){
            JSONObject row=ev.getJSONObject(i);out.put(obj("seq",row.getInt("seq"),"hash",row.getString("hash")));
        }
        return out;
    }
    private static boolean same(JSONArray a,JSONArray b)throws Exception{
        if(a.length()!=b.length())return false;
        for(int i=0;i<a.length();i++){
            JSONObject x=a.getJSONObject(i),y=b.getJSONObject(i);
            if(x.getInt("seq")!=y.getInt("seq")||!x.getString("hash").equals(y.getString("hash")))return false;
        }
        return true;
    }
    private boolean stable(){
        return "17".equals(args.getString("origin"));
    }
    private static File runtime(Context c,String abi,long version)throws Exception{
        // V027 lacks RuntimeBundle. Resolve the implementation in the target APK.
        Class<?> bundle=Class.forName("com.lumen.textworld.RuntimeBundle");
        java.lang.reflect.Method prepare=bundle.getDeclaredMethod("prepare",Context.class,String.class);
        prepare.setAccessible(true);
        File home=(File)prepare.invoke(null,c,abi);
        File ready=new File(home,"ready-runtime-v2.json");
        need(home.getName().startsWith("runtime-pack2-"+abi+"-")&&ready.isFile()&&ready.length()<=8388608,"Invalid resource-bound runtime");
        JSONObject manifest=new JSONObject(new String(Files.readAllBytes(ready.toPath()),StandardCharsets.UTF_8));
        need(manifest.getLong("version")==version&&abi.equals(manifest.getString("abi"))&&
             home.getName().equals("runtime-pack2-"+abi+"-"+manifest.getString("fingerprint")),"Runtime version or fingerprint mismatch");
        return home;
    }
    private static void save(File mark,JSONObject data)throws Exception{
        try(FileOutputStream out=new FileOutputStream(mark)){
            out.write(data.toString().getBytes(StandardCharsets.UTF_8));out.flush();out.getFD().sync();
        }
    }
    private JSONObject claim(String id,int revision)throws Exception{
        return q(obj("op","system","id",id,"revision",revision,"request","rc-upgrade-starter","operation","claim","item","starter"));
    }
    private static void verifyReceipt(JSONObject read)throws Exception{
        need(read.getJSONObject("panel").getBoolean("system_enabled"),"Old system missing");
        JSONObject system=read.getJSONObject("system_cards");
        JSONArray cards=system.getJSONArray("cards"),events=system.getJSONArray("events");
        int receipts=0;
        boolean taken=false;
        for(int i=0;i<cards.length();i++){
            JSONObject item=cards.getJSONObject(i);
            if("starter".equals(item.optString("id")))taken=!item.getBoolean("available");
        }
        for(int i=0;i<events.length();i++){
            JSONObject e=events.getJSONObject(i);
            if(!"receipt".equals(e.optString("kind")))continue;
            JSONObject d=e.getJSONObject("delta");
            need(d.length()==4&&d.getInt("tw_merit")==2&&d.getInt("food")==2&&
                 d.getInt("water")==2&&d.getInt("herbs")==2,"Unexpected old system ledger");
            receipts++;
        }
        need(taken&&receipts==1,"Starter claim lost or duplicated");
    }
    private void before(Bundle result)throws Exception{
        Context c=getTargetContext();
        long version=c.getPackageManager().getPackageInfo(c.getPackageName(),0).getLongVersionCode();
        need(stable()?version==17:version==10,"Expected actual historical package");
        need("com.lumen.textworld.next".equals(c.getPackageName()),"Wrong update package");
        File mark=new File(c.getNoBackupFilesDir(),STATE);
        need(!mark.exists()&&DeviceKeyStore.load(c)==null,"Fresh disposable QA old app required");
        need(q(obj("op","shelf")).getJSONArray("worlds").length()==0,"Refuse nonempty old QA app");
        JSONObject config=obj("family","东方仙侠","subgenre","宗门收徒","title","QA升级旧世界","system",true);
        if(stable())config.put("seed",42).put("character",obj("name","顾南"));
        JSONObject p=q(obj("op","preview","source",stable()?"合成旧版真实升级存档":"合成旧V027真实升级存档","config",config));
        String old=q(obj("op","create","token",p.getString("token"),"mode","ultra")).getString("id");
        JSONObject read=q(obj("op","read","id",old));
        int initial=read.getInt("revision");
        if(stable()){
            read=claim(old,initial);
            verifyReceipt(read);
        }
        // Actual old-engine action, not just an empty database.
        q(obj("op","act","id",old,"revision",read.getInt("revision"),"intent","等待"));
        read=q(obj("op","read","id",old));
        JSONObject savedPrefs=q(obj("op","set_episode_settings","settings",obj("length","长","pace","慢节奏")));
        need("长".equals(savedPrefs.optString("length"))&&"慢节奏".equals(savedPrefs.optString("pace")),"Old real narrative prefs not stored");
        need(DeviceKeyStore.save(c,SYNTHETIC,MODEL),"Old genuine local encrypted vault save failed");
        SharedPreferences prefs=c.getSharedPreferences("com.lumen.textworld.MainActivity",Context.MODE_PRIVATE);
        need(prefs.edit().putBoolean("remember_key",true).putBoolean("restore_online",false).putInt("font",23).putString("last_world",old).commit(),"Old actual activity prefs failed");
        String abi=Build.SUPPORTED_ABIS[0];
        File oldRuntime=stable()?runtime(c,abi,17):new File(c.getNoBackupFilesDir(),"runtime-10-"+abi);
        if(!stable())need(new File(oldRuntime,"ready-public1").isFile(),"Old fixed runtime marker not created");
        JSONObject data=obj("id",old,"title",read.getString("title"),"revision",read.getInt("revision"),
                "events",eventHashes(q(obj("op","backup_export","id",old))),"length","长","pace","慢节奏");
        data.put("origin",version).put("home",oldRuntime.getName());
        if(stable()){
            verifyReceipt(read);
            data.put("clock",read.get("worldtime").toString()).put("initial",initial);
            JSONArray lines=q(obj("op","history","id",old)).getJSONArray("lines");
            need(lines.length()>0,"Missing real old narrative");
            data.put("history",hash(lines.toString().getBytes(StandardCharsets.UTF_8)));
        }
        save(mark,data);
        need(q(obj("op","usage")).getInt("calls")==0,"No paid model in old QA");
        result.putString("actual_before_upgrade","PASS: code"+version+" advanced real world, runtime, synthetic encrypted vault, preferences"+(stable()?", system claim and narrative history":""));
    }
    private void after(Bundle result)throws Exception{
        Context c=getTargetContext();long version=c.getPackageManager().getPackageInfo(c.getPackageName(),0).getLongVersionCode();
        need(version==18,"Expected exact V2 APK code18");
        File mark=new File(c.getNoBackupFilesDir(),STATE);
        need(mark.isFile()&&mark.length()>0&&mark.length()<=65536,"Old QA fixture lost");
        JSONObject old=new JSONObject(new String(Files.readAllBytes(mark.toPath()),StandardCharsets.UTF_8));
        String abi=Build.SUPPORTED_ABIS[0],id=old.getString("id");
        need(old.getInt("origin")==Integer.parseInt(args.getString("origin")),"Wrong historical fixture");
        String home=old.getString("home");
        need(stable()?home.matches("runtime-pack2-"+abi+"-[a-f0-9]{64}"):home.equals("runtime-10-"+abi),"Unexpected old runtime");
        File oldRuntime=new File(c.getNoBackupFilesDir(),home);
        need(new File(oldRuntime,stable()?"ready-runtime-v2.json":"ready-public1").isFile(),"Update removed old runtime");
        Bundle stored=DeviceKeyStore.load(c);
        need(stored!=null&&SYNTHETIC.equals(stored.getString("key"))&&MODEL.equals(stored.getString("model")),"Old encrypted Key did not survive real upgrade");
        SharedPreferences prefs=c.getSharedPreferences("com.lumen.textworld.MainActivity",Context.MODE_PRIVATE);
        need(id.equals(prefs.getString("last_world",""))&&prefs.getInt("font",0)==23&&!prefs.getBoolean("restore_online",true),"Old activity settings changed");
        // PythonBridge must initialize from new APK assets rather than old
        // marker. These actual new APIs did not exist in V027.
        JSONObject prior=q(obj("op","read","id",id));
        need(old.getInt("revision")==prior.getInt("revision")&&old.getString("title").equals(prior.getString("title")),"Old actual save state altered");
        need(same(old.getJSONArray("events"),eventHashes(q(obj("op","backup_export","id",id)))),"Old exact event hashes changed");
        JSONObject ep=q(obj("op","episode_settings"));
        need(old.getString("length").equals(ep.optString("length"))&&old.getString("pace").equals(ep.optString("pace")),"Old real narrative preferences altered");
        File currentRuntime=runtime(c,abi,version);
        need(!currentRuntime.equals(oldRuntime),"New actual asset-addressed runtime not prepared");
        if(stable()){
            verifyReceipt(prior);
            need(old.getString("clock").equals(prior.get("worldtime").toString()),"World clock changed during upgrade");
            JSONArray history=q(obj("op","history","id",id)).getJSONArray("lines");
            need(old.getString("history").equals(hash(history.toString().getBytes(StandardCharsets.UTF_8))),"Archived narrative changed");
            need(old.getString("title").equals(q(obj("op","shelf")).getJSONArray("worlds").getJSONObject(0).getString("title")),"Old shelf entry lost");
            verifyReceipt(claim(id,old.getInt("initial")));
            need(same(old.getJSONArray("events"),eventHashes(q(obj("op","backup_export","id",id)))),"Replayed old request wrote another event");
        }
        JSONObject raw=obj("schema_version","1.0","title","QA升级新档案","player",obj("name","新来合成人物","identity","旅人"),
             "save",obj("chapter",1,"chapter_title","渡口","date","七月初二","location","南门"),"world",new JSONObject(),
             "characters",new JSONArray().put(obj("name","合成友人","role","旅伴","location","南门")),"history",new JSONArray(),"pending_actions",new JSONArray());
        String content=raw.toString();
        JSONObject preview=q(obj("op","portable_preview","kind","external_json","format","json","content",content,"source_digest",hash(content.getBytes(StandardCharsets.UTF_8)),"online",false));
        need(preview.optBoolean("can_confirm"),"New actual portable preview unavailable after real update");
        JSONObject restored=q(obj("op","portable_confirm","token",preview.getString("token"),"source_digest",preview.getString("source_digest"),"confirmed",true,"mode","ultra"));
        need("imported".equals(restored.optString("status"))&&!id.equals(restored.optString("id")),"New actual independent import did not complete");
        need(q(obj("op","read","id",restored.getString("id"))).optBoolean("portable_world"),"New runtime portable state invalid");
        need(same(old.getJSONArray("events"),eventHashes(q(obj("op","backup_export","id",id)))),"New import corrupted old event hashes");
        need(q(obj("op","shelf")).getJSONArray("worlds").length()==2,"Upgrade/import overwrote existing world");
        need(q(obj("op","usage")).optInt("calls")==0,"Unexpected real API call in QA");
        // Remove only the synthetic test credential after actual survival is
        // established, so independent Keystore tests remain clean.
        need(DeviceKeyStore.clear(c),"Synthetic QA vault cleanup refused");
        if(stable()){
            JSONObject next=q(obj("op","act","id",id,"revision",old.getInt("revision"),"intent","等待"));
            need(next.getInt("revision")>old.getInt("revision"),"Old character could not continue");
            JSONArray continued=eventHashes(q(obj("op","backup_export","id",id))),first=old.getJSONArray("events");
            JSONArray prefix=new JSONArray();
            for(int i=0;i<first.length();i++)prefix.put(continued.getJSONObject(i));
            need(same(first,prefix),"Continuing rewrote historical ledger");
            save(mark,obj("id",id,"events",continued,"revision",next.getInt("revision")));
        }else need(mark.delete(),"Synthetic upgrade marker cleanup refused");
        result.putString("actual_after_upgrade","PASS: code"+old.getInt("origin")+" to code18, same QA signer, preserved old runtime, new asset runtime, exact event ledger, synthetic Key, prefs, separate portable import, zero API"+(stable()?", retained narrative, clock, system claim idempotency, new action":""));
    }
    private void reopen(Bundle result)throws Exception{
        Context c=getTargetContext();
        need(stable()&&c.getPackageManager().getPackageInfo(c.getPackageName(),0).getLongVersionCode()==18,"Expected upgraded V034 fixture");
        File mark=new File(c.getNoBackupFilesDir(),STATE);
        need(mark.isFile()&&mark.length()>0&&mark.length()<=65536,"Missing continuation fixture");
        JSONObject saved=new JSONObject(new String(Files.readAllBytes(mark.toPath()),StandardCharsets.UTF_8));
        String id=saved.getString("id");
        JSONObject read=q(obj("op","read","id",id));
        need(read.getInt("revision")==saved.getInt("revision")&&same(saved.getJSONArray("events"),
             eventHashes(q(obj("op","backup_export","id",id)))),"Continuation ledger lost after restart");
        verifyReceipt(read);
        need(q(obj("op","usage")).getInt("calls")==0&&q(obj("op","shelf")).getJSONArray("worlds").length()==2,"Unexpected usage or missing shelf entry");
        need(mark.delete(),"Synthetic upgrade marker cleanup refused");
        result.putString("actual_reopen","PASS: V034 to V2 post-install process restart, continued ledger and claim persisted, two worlds, zero API");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();int status=Activity.RESULT_CANCELED;
        try{
            need(args!=null&&"true".equals(args.getString("disposable_emulator"))&&("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE)),"Disposable emulator only");
            need(stable()||"10".equals(args.getString("origin")),"Unexpected upgrade origin");
            String phase=args.getString("phase");
            if("before".equals(phase))before(result);else if("after".equals(phase))after(result);else if("reopen".equals(phase))reopen(result);else throw new IllegalStateException("Unknown QA phase");
            status=Activity.RESULT_OK;
        }catch(Exception|LinkageError e){result.putString("runtime_upgrade","FAIL: "+e.getMessage());}
        finally{finish(status,result);}
    }
}
