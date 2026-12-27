package com.lumen.textworld;
import java.io.*;import java.net.*;import java.nio.charset.StandardCharsets;import java.security.MessageDigest;import javax.net.ssl.HttpsURLConnection;import org.json.*;import android.content.*;import android.content.pm.*;import android.net.Uri;import android.util.Base64;import java.util.Arrays;
public final class GithubUpdate {
 public static final String REPO="CJH-CXX/text-world",PACKAGE="com.lumen.textworld.next",PREFIX="releases-next/",WEB="https://github.com/"+REPO;
 public static final int CURRENT=5; static final long CAP=100L*1024*1024;
 interface Sink{void put(InputStream in,long length)throws Exception;}
 private static void read(String path,Sink sink)throws Exception{
  if(!path.matches(PREFIX+"[A-Za-z0-9_.-]+")||path.contains(".."))throw new IllegalArgumentException("不合法的发布路径");
  HttpsURLConnection c=(HttpsURLConnection)new URL("https://raw.githubusercontent.com/"+REPO+"/main/"+path).openConnection();
  c.setInstanceFollowRedirects(false);c.setConnectTimeout(15000);c.setReadTimeout(60000);
  c.setRequestProperty("User-Agent","TextWorld-Android");
  try{int code=c.getResponseCode();if(code==404)throw new IOException("公开更新渠道 404：main/"+path+" 尚未发布。无需 GitHub 令牌。");if(code==403)throw new IOException("公开渠道暂时拒绝读取或限流。请稍后重试。");if(code!=200)throw new IOException("GitHub HTTP "+code+"；请核对网络与仓库发布状态。");try(InputStream in=c.getInputStream()){sink.put(in,c.getContentLengthLong());}}finally{c.disconnect();}
 }
 private static void copy(InputStream in,OutputStream out,long cap)throws IOException{byte[] b=new byte[16384];int n;long total=0;while((n=in.read(b))!=-1){total+=n;if(total>cap)throw new IOException("文件超过限制");out.write(b,0,n);}}
 public static JSONObject check()throws Exception{ByteArrayOutputStream out=new ByteArrayOutputStream();read(PREFIX+"latest.json",(in,len)->copy(in,out,65536));JSONObject j=new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));validate(j);return j;}
 public static void validate(JSONObject j)throws Exception{
  String path=j.getString("apk");long total=j.getLong("size");
  if(!"TW-release-1".equals(j.getString("schema"))||!PACKAGE.equals(j.getString("package"))||j.getInt("versionCode")<1||!path.matches(PREFIX+"[A-Za-z0-9_-]+(?:[.][A-Za-z0-9_-]+)*[.]apk")||!j.getString("sha256").matches("[a-f0-9]{64}")||total<=0||total>CAP)throw new IOException("发布清单无效");
  if(j.has("chunks")){JSONArray a=j.getJSONArray("chunks");if(a.length()<1||a.length()>128)throw new IOException("分块数量错误");long sum=0;for(int i=0;i<a.length();i++){JSONObject t=a.getJSONObject(i);int n=t.getInt("size");String want=path+".part"+String.format(java.util.Locale.ROOT,"%03d",i+1);
   if(!want.equals(t.getString("path"))||!t.getString("sha256").matches("[a-f0-9]{64}")||n<1||n>2*1024*1024)throw new IOException("分块清单无效");sum+=n;}if(sum!=total)throw new IOException("分块总大小不符");}
 }
 static void readParts(JSONObject j,OutputStream out)throws Exception{validate(j);if(!j.has("chunks")){read(j.getString("apk"),(in,len)->copy(in,out,j.getLong("size")));return;}
  JSONArray a=j.getJSONArray("chunks");for(int i=0;i<a.length();i++){JSONObject t=a.getJSONObject(i);int n=t.getInt("size");ByteArrayOutputStream block=new ByteArrayOutputStream(n);read(t.getString("path"),(in,len)->copy(in,block,n));byte[] payload=block.toByteArray();StringBuilder hex=new StringBuilder();for(byte b:MessageDigest.getInstance("SHA-256").digest(payload))hex.append(String.format(java.util.Locale.ROOT,"%02x",b&255));if(payload.length!=n||!hex.toString().equals(t.getString("sha256")))throw new IOException("更新分块校验失败");out.write(payload);}}
 static String hash(File file)throws Exception{MessageDigest d=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(file)){byte[] b=new byte[16384];int n;while((n=in.read(b))!=-1)d.update(b,0,n);}StringBuilder s=new StringBuilder();for(byte x:d.digest())s.append(String.format(java.util.Locale.ROOT,"%02x",x&255));return s.toString();}
 public static File download(Context context,JSONObject j)throws Exception{
  validate(j);if(j.getInt("versionCode")<=CURRENT)throw new IOException("当前已是最新版本");
  File cache=new File(context.getCacheDir(),"textworld-update");if(!cache.exists()&&!cache.mkdir())throw new IOException("缓存目录无法创建");File part=new File(cache,"staged.apk"),apk=new File(cache,"update.apk");
  try{try(FileOutputStream out=new FileOutputStream(part)){readParts(j,out);}
   if(part.length()!=j.getLong("size")||!hash(part).equals(j.getString("sha256")))throw new IOException("SHA-256 或文件大小不匹配");
   PackageManager pm=context.getPackageManager();PackageInfo incoming=pm.getPackageArchiveInfo(part.getAbsolutePath(),PackageManager.GET_SIGNING_CERTIFICATES);PackageInfo current=pm.getPackageInfo(context.getPackageName(),PackageManager.GET_SIGNING_CERTIFICATES);
   if(incoming==null||!context.getPackageName().equals(incoming.packageName)||incoming.getLongVersionCode()!=j.getInt("versionCode")||incoming.signingInfo==null||current.signingInfo==null||!Arrays.equals(incoming.signingInfo.getApkContentsSigners(),current.signingInfo.getApkContentsSigners()))throw new IOException("APK 包名、版本或签名不符合当前应用，拒绝更新");
   if(apk.exists()&&!apk.delete())throw new IOException("旧更新包无法清理");if(!part.renameTo(apk))throw new IOException("无法保存已验证的安装包");return apk;
  }finally{if(part.exists())part.delete();}
 }
 public static Intent installer(Context c){return new Intent(Intent.ACTION_VIEW).setDataAndType(new Uri.Builder().scheme("content").authority(c.getPackageName()+".update").path("/update.apk").build(),"application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_ACTIVITY_NEW_TASK);}
}
