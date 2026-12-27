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

/** Actual same temporary QA-signature V027 -> new app upgrade, not a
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
    private void before(Bundle result)throws Exception{
        Context c=getTargetContext();
        long version=c.getPackageManager().getPackageInfo(c.getPackageName(),0).getLongVersionCode();
        need(version==10,"Expected actual old V027 APK, not a same-version reinstall");
        File mark=new File(c.getNoBackupFilesDir(),STATE);
        need(!mark.exists()&&DeviceKeyStore.load(c)==null,"Fresh disposable QA old app required");
        need(q(obj("op","shelf")).getJSONArray("worlds").length()==0,"Refuse nonempty old QA app");
        JSONObject p=q(obj("op","preview","source","合成旧V027真实升级存档","config",obj("family","东方仙侠","subgenre","宗门收徒","title","QA升级旧世界","system",true)));
        String old=q(obj("op","create","token",p.getString("token"),"mode","ultra")).getString("id");
        JSONObject read=q(obj("op","read","id",old));
        // Actual old-engine action, not just an empty database.
        q(obj("op","act","id",old,"revision",read.getInt("revision"),"intent","等待"));
        read=q(obj("op","read","id",old));
        JSONObject savedPrefs=q(obj("op","set_episode_settings","settings",obj("length","长","pace","慢节奏")));
        need("长".equals(savedPrefs.optString("length"))&&"慢节奏".equals(savedPrefs.optString("pace")),"Old real narrative prefs not stored");
        need(DeviceKeyStore.save(c,SYNTHETIC,MODEL),"Old genuine local encrypted vault save failed");
        SharedPreferences prefs=c.getSharedPreferences("com.lumen.textworld.MainActivity",Context.MODE_PRIVATE);
        need(prefs.edit().putBoolean("remember_key",true).putBoolean("restore_online",false).putInt("font",23).putString("last_world",old).commit(),"Old actual activity prefs failed");
        String abi=Build.SUPPORTED_ABIS[0];
        File oldRuntime=new File(c.getNoBackupFilesDir(),"runtime-10-"+abi);
        need(new File(oldRuntime,"ready-public1").isFile(),"Old fixed runtime marker not created");
        JSONObject data=obj("id",old,"title",read.getString("title"),"revision",read.getInt("revision"),
                "events",eventHashes(q(obj("op","backup_export","id",old))),"length","长","pace","慢节奏");
        try(FileOutputStream out=new FileOutputStream(mark)){
            out.write(data.toString().getBytes(StandardCharsets.UTF_8));out.flush();out.getFD().sync();
        }
        need(q(obj("op","usage")).optInt("calls")==0,"No paid model in old QA");
        result.putString("actual_before_upgrade","PASS: real V027 (code10) created/advanced a world, old runtime marker, actual encrypted synthetic Key and reader preferences");
    }
    private void after(Bundle result)throws Exception{
        Context c=getTargetContext();long version=c.getPackageManager().getPackageInfo(c.getPackageName(),0).getLongVersionCode();
        need(version==15,"Expected exact newer APK code15");
        File mark=new File(c.getNoBackupFilesDir(),STATE);
        need(mark.isFile()&&mark.length()>0&&mark.length()<=65536,"Old QA fixture lost");
        JSONObject old=new JSONObject(new String(Files.readAllBytes(mark.toPath()),StandardCharsets.UTF_8));
        String abi=Build.SUPPORTED_ABIS[0],id=old.getString("id");
        File oldRuntime=new File(c.getNoBackupFilesDir(),"runtime-10-"+abi);
        need(new File(oldRuntime,"ready-public1").isFile(),"Update removed old runtime");
        Bundle stored=DeviceKeyStore.load(c);
        need(stored!=null&&SYNTHETIC.equals(stored.getString("key"))&&MODEL.equals(stored.getString("model")),"Old encrypted Key did not survive real upgrade");
        SharedPreferences prefs=c.getSharedPreferences("com.lumen.textworld.MainActivity",Context.MODE_PRIVATE);
        need(prefs.getInt("font",0)==23&&!prefs.getBoolean("restore_online",true),"Old activity settings changed");
        // PythonBridge must initialize from new APK assets rather than old
        // marker. These actual new APIs did not exist in V027.
        JSONObject prior=q(obj("op","read","id",id));
        need(old.getInt("revision")==prior.getInt("revision")&&old.getString("title").equals(prior.getString("title")),"Old actual save state altered");
        need(same(old.getJSONArray("events"),eventHashes(q(obj("op","backup_export","id",id)))),"Old exact event hashes changed");
        JSONObject ep=q(obj("op","episode_settings"));
        need(old.getString("length").equals(ep.optString("length"))&&old.getString("pace").equals(ep.optString("pace")),"Old real narrative preferences altered");
        Class<?> bundle=Class.forName("com.lumen.textworld.RuntimeBundle");java.lang.reflect.Method prepare=bundle.getDeclaredMethod("prepare",Context.class,String.class);prepare.setAccessible(true);
        File currentRuntime=(File)prepare.invoke(null,c,abi);
        need(currentRuntime.getName().startsWith("runtime-pack2-"+abi+"-")&&!currentRuntime.equals(oldRuntime)&&new File(currentRuntime,"ready-runtime-v2.json").isFile(),"New actual asset-addressed runtime not prepared");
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
        need(mark.delete(),"Synthetic upgrade marker cleanup refused");
        result.putString("actual_after_upgrade","PASS: actual old V027 same-QA-signature upgrade, old runtime preserved, new resource-hash runtime, old exact ledger/Key/preferences, actual new portable import independent ID, zero API.");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();int status=Activity.RESULT_CANCELED;
        try{
            need(args!=null&&"true".equals(args.getString("disposable_emulator"))&&("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE)),"Disposable emulator only");
            String phase=args.getString("phase");
            if("before".equals(phase))before(result);else if("after".equals(phase))after(result);else throw new IllegalStateException("Unknown QA phase");
            status=Activity.RESULT_OK;
        }catch(Exception|LinkageError e){result.putString("runtime_upgrade","FAIL: "+e.getMessage());}
        finally{finish(status,result);}
    }
}
