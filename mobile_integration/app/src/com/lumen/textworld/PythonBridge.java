package com.lumen.textworld;
import android.content.Context;import android.os.Build;import android.os.Handler;import android.os.Looper;import android.util.Base64;
import java.io.*;import java.util.ArrayDeque;import java.util.function.Consumer;import java.util.concurrent.atomic.AtomicBoolean;import java.nio.charset.StandardCharsets;import java.security.KeyStore;import java.security.cert.X509Certificate;import java.util.zip.*;import javax.net.ssl.*;import org.json.*;
final class PythonBridge{
 static native void start(String home,String ca);static native byte[] call(byte[] in);static native byte[] callStreaming(byte[] in,StreamSession sink);private static boolean ready=false;
 private static void drain(InputStream in,File out)throws IOException{try(FileOutputStream o=new FileOutputStream(out)){byte[] b=new byte[32768];int n;while((n=in.read(b))!=-1)o.write(b,0,n);}}
 private static void asset(Context c,String name,File dest)throws IOException{try(InputStream i=c.getAssets().open(name)){drain(i,dest);}}
 static synchronized void init(Context c)throws Exception{
  if(ready)return;String abi=Build.SUPPORTED_ABIS[0];if(!("arm64-v8a".equals(abi)||"x86_64".equals(abi)))throw new IOException("需要 64 位 Android 设备");
  File parent=c.getNoBackupFilesDir(),home=new File(parent,"runtime-10-"+abi),marker=new File(home,"ready-public1");if(!home.isDirectory()&&!home.mkdirs())throw new IOException("runtime directory");
  if(!marker.isFile()){
   asset(c,"stdlib.zip",new File(home,"stdlib.zip"));File g=new File(home,"game");if(!g.isDirectory()&&!g.mkdirs())throw new IOException("engine directory");
   try(ZipInputStream z=new ZipInputStream(c.getAssets().open("game.zip"))){ZipEntry e;while((e=z.getNextEntry())!=null){File f=new File(g,e.getName());if(!f.getCanonicalPath().startsWith(g.getCanonicalPath()+File.separator))throw new IOException("invalid asset");File parentDir=f.getParentFile();if(!parentDir.isDirectory()&&!parentDir.mkdirs())throw new IOException("asset directory");drain(z,f);}} File dyn=new File(home,"dynload");if(!dyn.isDirectory()&&!dyn.mkdir())throw new IOException("extension directory");
   try(ZipInputStream z=new ZipInputStream(c.getAssets().open(abi+".zip"))){ZipEntry entry;while((entry=z.getNextEntry())!=null){String n=entry.getName();if(!n.matches("[a-zA-Z0-9_.-]+\\.so"))throw new IOException("invalid runtime entry");File f=new File(dyn,n);if(f.exists()&&!f.delete())throw new IOException("runtime extraction");drain(z,f);if(!f.setReadOnly())throw new IOException("runtime permissions");}}
   if(!marker.createNewFile())throw new IOException("runtime initialization");
  }
  File ca=new File(home,"system-roots.pem");TrustManagerFactory tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());tm.init((KeyStore)null);try(FileOutputStream stream=new FileOutputStream(ca)){for(TrustManager v:tm.getTrustManagers())if(v instanceof X509TrustManager)for(X509Certificate cert:((X509TrustManager)v).getAcceptedIssuers()){String pem="-----BEGIN CERTIFICATE-----\n"+Base64.encodeToString(cert.getEncoded(),Base64.NO_WRAP)+"\n-----END CERTIFICATE-----\n";stream.write(pem.getBytes(StandardCharsets.US_ASCII));}}
  System.loadLibrary("python3.14");System.loadLibrary("twbridge");start(home.getAbsolutePath(),ca.getAbsolutePath());ready=true;
 }
 // Call-level event scope: coalesce live content on the Android main thread.
 // No raw API packet/reasoning/key passes this interface. The settled reply
 // always replaces the draft, including if the Activity was recreated.
 static final class StreamSession {
  private final AtomicBoolean stop=new AtomicBoolean(false);
  private final Handler main=new Handler(Looper.getMainLooper());
  private final ArrayDeque<JSONObject> queue=new ArrayDeque<>();
  private Consumer<JSONObject> listener;private boolean posted,closed;
  StreamSession(Consumer<JSONObject> listener){this.listener=listener;}
  public boolean cancelled(){return stop.get();}
  void cancel(){stop.set(true);}
  // Called synchronously from JNI on the serialized engine worker. Do not
  // touch views here; emit actual provider events to a bounded main queue.
  public void emit(byte[] raw){
   if(raw==null||raw.length>262144)return;
   try{
    JSONObject event=new JSONObject(new String(raw,StandardCharsets.UTF_8));
    String schema=event.optString("schema"),kind=event.optString("type");
    if(!("tw.ane.stream/1".equals(schema)||"tw.mobile.stream/1".equals(schema)))return;
    synchronized(this){
     if(closed)return;
     JSONObject last=queue.peekLast();
     if("advisor_delta".equals(kind)&&last!=null&&"advisor_delta".equals(last.optString("type"))
            &&last.optString("text").length()+event.optString("text").length()<=65536){
      last.put("text",last.optString("text")+event.optString("text"));
     }else{
      // Bound asynchronous UI work. A pathological burst may omit a draft
      // delta, never the final authoritative response (separate JNI result).
      if(queue.size()>=256)queue.removeFirst();
      queue.addLast(event);
     }
     if(!posted){posted=true;main.postDelayed(this::drain,40);}
    }
   }catch(JSONException ignored){}
  }
  private void drain(){
   ArrayDeque<JSONObject> batch;Consumer<JSONObject> target;
   synchronized(this){posted=false;if(closed){queue.clear();return;}batch=new ArrayDeque<>(queue);queue.clear();target=listener;}
   if(target!=null)for(JSONObject event:batch){try{target.accept(event);}catch(RuntimeException ignored){}}
  }
  synchronized void close(){closed=true;queue.clear();listener=null;main.removeCallbacksAndMessages(null);}
 }
 static synchronized JSONObject invoke(Context c,JSONObject args)throws Exception{return invoke(c,args,null);}
 static synchronized JSONObject invoke(Context c,JSONObject args,StreamSession session)throws Exception{
  init(c);args.put("root",new File(c.getFilesDir(),"m9-worlds").getAbsolutePath());
  byte[] input=args.toString().getBytes(StandardCharsets.UTF_8),output=session==null?call(input):callStreaming(input,session);
  JSONObject r=new JSONObject(new String(output,StandardCharsets.UTF_8));
  if(!r.optBoolean("ok"))throw new IOException(r.optString("message","结算失败"));return r.getJSONObject("data");
 }
}
