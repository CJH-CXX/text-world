package com.lumen.textworld;
import android.content.Context;import android.os.Build;import android.util.Base64;
import java.io.*;import java.nio.charset.StandardCharsets;import java.security.KeyStore;import java.security.cert.X509Certificate;import java.util.zip.*;import javax.net.ssl.*;import org.json.*;
final class PythonBridge{
 static native void start(String home,String ca);static native byte[] call(byte[] in);private static boolean ready=false;
 private static void drain(InputStream in,File out)throws IOException{try(FileOutputStream o=new FileOutputStream(out)){byte[] b=new byte[32768];int n;while((n=in.read(b))!=-1)o.write(b,0,n);}}
 private static void asset(Context c,String name,File dest)throws IOException{try(InputStream i=c.getAssets().open(name)){drain(i,dest);}}
 static synchronized void init(Context c)throws Exception{
  if(ready)return;String abi=Build.SUPPORTED_ABIS[0];if(!("arm64-v8a".equals(abi)||"x86_64".equals(abi)))throw new IOException("需要 64 位 Android 设备");
  File parent=c.getNoBackupFilesDir(),home=new File(parent,"runtime-3-"+abi),marker=new File(home,"ready-public1");if(!home.isDirectory()&&!home.mkdirs())throw new IOException("runtime directory");
  if(!marker.isFile()){
   asset(c,"stdlib.zip",new File(home,"stdlib.zip"));File g=new File(home,"game");if(!g.isDirectory()&&!g.mkdirs())throw new IOException("engine directory");
   try(ZipInputStream z=new ZipInputStream(c.getAssets().open("game.zip"))){ZipEntry e;while((e=z.getNextEntry())!=null){File f=new File(g,e.getName());if(!f.getCanonicalPath().startsWith(g.getCanonicalPath()+File.separator))throw new IOException("invalid asset");File parentDir=f.getParentFile();if(!parentDir.isDirectory()&&!parentDir.mkdirs())throw new IOException("asset directory");drain(z,f);}} File dyn=new File(home,"dynload");if(!dyn.isDirectory()&&!dyn.mkdir())throw new IOException("extension directory");
   try(ZipInputStream z=new ZipInputStream(c.getAssets().open(abi+".zip"))){ZipEntry entry;while((entry=z.getNextEntry())!=null){String n=entry.getName();if(!n.matches("[a-zA-Z0-9_.-]+\\.so"))throw new IOException("invalid runtime entry");File f=new File(dyn,n);if(f.exists()&&!f.delete())throw new IOException("runtime extraction");drain(z,f);if(!f.setReadOnly())throw new IOException("runtime permissions");}}
   if(!marker.createNewFile())throw new IOException("runtime initialization");
  }
  File ca=new File(home,"system-roots.pem");TrustManagerFactory tm=TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());tm.init((KeyStore)null);try(FileOutputStream stream=new FileOutputStream(ca)){for(TrustManager v:tm.getTrustManagers())if(v instanceof X509TrustManager)for(X509Certificate cert:((X509TrustManager)v).getAcceptedIssuers()){String pem="-----BEGIN CERTIFICATE-----\n"+Base64.encodeToString(cert.getEncoded(),Base64.NO_WRAP)+"\n-----END CERTIFICATE-----\n";stream.write(pem.getBytes(StandardCharsets.US_ASCII));}}
  System.loadLibrary("python3.14");System.loadLibrary("twbridge");start(home.getAbsolutePath(),ca.getAbsolutePath());ready=true;
 }
 static JSONObject invoke(Context c,JSONObject args)throws Exception{init(c);args.put("root",new File(c.getFilesDir(),"m9-worlds").getAbsolutePath());JSONObject r=new JSONObject(new String(call(args.toString().getBytes(StandardCharsets.UTF_8)),StandardCharsets.UTF_8));if(!r.optBoolean("ok"))throw new IOException(r.optString("message","结算失败"));return r.getJSONObject("data");}
}
