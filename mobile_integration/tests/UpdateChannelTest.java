package com.lumen.textworld;
import java.io.*;import java.net.*;import java.security.cert.Certificate;import javax.net.ssl.HttpsURLConnection;import org.json.*;
/** Fully local synthetic HTTPS transport; never accesses GitHub. */
public final class UpdateChannelTest{
 static int code=200;static String reply="";static H last;static boolean poison=false;
 static class H extends HttpsURLConnection{
  H(URL u){super(u);last=this;} public void connect(){}public void disconnect(){}public boolean usingProxy(){return false;}
  public String getCipherSuite(){return null;}public Certificate[] getLocalCertificates(){return null;}public Certificate[] getServerCertificates(){return null;}
  public int getResponseCode(){return code;}public InputStream getInputStream(){String p=getURL().getPath();String v=p.endsWith(".part001")?"a":p.endsWith(".part002")?(poison?"c":"b"):p.endsWith(".apk")?"ab":reply;return new ByteArrayInputStream(v.getBytes(java.nio.charset.StandardCharsets.UTF_8));}
 }
 static void need(boolean ok){if(!ok)throw new AssertionError();}
 public static void main(String[] args)throws Exception{
  URL.setURLStreamHandlerFactory(p->p.equals("https")?new URLStreamHandler(){protected URLConnection openConnection(URL u){return new H(u);}}:null);
  String root="releases-next/demo.apk"; JSONObject j=new JSONObject().put("schema","TW-release-1").put("package","com.lumen.textworld.next").put("versionCode",4).put("apk",root).put("sha256","fb8e20fc2e4c3f248c60c39bd652f3c1347298bb977b8b4d5903b85055620603").put("size",2);
  JSONObject other=new JSONObject(j.toString()).put("package","com.lumen.textworld");try{GithubUpdate.validate(other);throw new AssertionError("accepted legacy package");}catch(IOException expected){}
  JSONObject oldpath=new JSONObject(j.toString()).put("apk","releases/demo.apk");try{GithubUpdate.validate(oldpath);throw new AssertionError("cross-channel manifest");}catch(IOException expected){}
  reply=j.toString();GithubUpdate.check();need(last.getRequestProperty("Authorization")==null);need(last.getURL().toString().equals("https://raw.githubusercontent.com/CJH-CXX/text-world/main/releases-next/latest.json"));
  ByteArrayOutputStream o=new ByteArrayOutputStream();GithubUpdate.readParts(j,o);need("ab".equals(o.toString("UTF-8")));
  JSONArray chunks=new JSONArray();String[] hashes={"ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb","3e23e8160039594a33894f6564e1b1348bbd7a0088d42c4acb73eeaed59c009d"};for(int i=0;i<2;i++)chunks.put(new JSONObject().put("size",1).put("sha256",hashes[i]).put("path",root+".part00"+(i+1)));
  j.put("chunks",chunks);o.reset();GithubUpdate.readParts(j,o);need("ab".equals(o.toString("UTF-8")));poison=true;
  try{GithubUpdate.readParts(j,o);throw new AssertionError();}catch(IOException expected){}
  chunks.getJSONObject(0).put("path","../secret");try{GithubUpdate.validate(j);throw new AssertionError();}catch(IOException expected){}
  code=404;try{GithubUpdate.check();throw new AssertionError();}catch(IOException expected){need(expected.getMessage().contains("404"));}
  System.out.println("PASS: anonymous official public path; whole/chunked payload; order, size and per-chunk hashes; corruption and traversal refused; clear 404.");
 }
}
