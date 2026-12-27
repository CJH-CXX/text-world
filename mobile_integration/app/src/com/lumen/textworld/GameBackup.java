package com.lumen.textworld;
import android.content.*;import android.net.Uri;import java.io.*;import java.nio.*;import java.nio.charset.*;import org.json.*;
/** SAF boundary. Only accepts an individual user-selected document; never persists a URI grant or asks for storage permission. */
final class GameBackup {
 static final int SAVE=1401,OPEN=1402,MAX=16*1024*1024;
 static Intent destination(String id){return new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/json").putExtra(Intent.EXTRA_TITLE,"textworld-"+id.substring(0,8)+".twbackup.json");}
 static Intent source(){return new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");}
 private static void uri(Uri u)throws IOException{if(u==null||!"content".equals(u.getScheme()))throw new IOException("请选择文件选择器中的文档");}
 static String decode(InputStream in)throws IOException{
  if(in==null)throw new IOException("无法打开文档");ByteArrayOutputStream out=new ByteArrayOutputStream(32768);byte[] b=new byte[16384];int n;
  while((n=in.read(b))!=-1){if(n==0||n>MAX-out.size())throw new IOException("备份为空、过大或无法读取");out.write(b,0,n);}
  if(out.size()==0)throw new IOException("备份为空");
  return StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(out.toByteArray())).toString();
 }
 static void write(Context c,Uri dest,String id)throws Exception{
  uri(dest);JSONObject reply=PythonBridge.invoke(c,new JSONObject().put("op","backup_export").put("id",id));
  byte[] data=reply.getString("content").getBytes(StandardCharsets.UTF_8);if(data.length==0||data.length>MAX||data.length!=reply.getInt("bytes"))throw new IOException("导出数据校验失败");
  try(OutputStream out=c.getContentResolver().openOutputStream(dest,"wt")){if(out==null)throw new IOException("无法写入");out.write(data);out.flush();}
 }
 static String read(Context c,Uri src)throws Exception{
  uri(src);String data;try(InputStream in=c.getContentResolver().openInputStream(src)){data=decode(in);}
  return PythonBridge.invoke(c,new JSONObject().put("op","backup_import").put("content",data)).getString("id");
 }
}