package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import javax.net.ssl.HttpsURLConnection;
import java.io.*;
import java.net.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.security.cert.Certificate;
import java.util.*;

/** Synthetic HTTPS transport and real private-filesystem streaming; no network/paid API. */
public final class UpdateDownloadProgressTest {
    private static final Map<String,byte[]> wire=new HashMap<>();
    private static final Map<String,Integer> calls=new HashMap<>();
    private static final String ROOT="releases-next/synthetic.apk";
    private static int code=200;
    private static boolean badLength;
    private static int eventCount;
    private static final class H extends HttpsURLConnection {
        H(URL url) { super(url); }
        public void connect() {}
        public void disconnect() {}
        public boolean usingProxy() { return false; }
        public String getCipherSuite() { return null; }
        public Certificate[] getLocalCertificates() { return null; }
        public Certificate[] getServerCertificates() { return null; }
        public int getResponseCode() { return code; }
        private String key() { return getURL().getPath().substring(getURL().getPath().indexOf("releases-next/")); }
        public long getContentLengthLong() {
            return wire.get(key()).length+(badLength?1:0);
        }
        public InputStream getInputStream() {
            String path=key();
            calls.put(path,calls.getOrDefault(path,0)+1);
            byte[] value=wire.get(path);
            need(value!=null,"unexpected URL "+path);
            need(getRequestProperty("Authorization")==null,"credential leaked");
            need(!getInstanceFollowRedirects(),"redirects enabled");
            return new ByteArrayInputStream(value) {
                @Override public synchronized int read(byte[] b,int off,int len) {
                    return super.read(b,off,Math.min(len,1021));
                }
            };
        }
    }

    static void need(boolean ok,String msg) { if(!ok) throw new AssertionError(msg); }

    static String sha(byte[] raw)throws Exception {
        StringBuilder b=new StringBuilder();
        for(byte x:MessageDigest.getInstance("SHA-256").digest(raw)) b.append(String.format(Locale.ROOT,"%02x",x&255));
        return b.toString();
    }

    static byte[] bytes(int length,int seed) {
        byte[] raw=new byte[length]; new Random(seed).nextBytes(raw);return raw;
    }

    static byte[] join(byte[]... pieces)throws IOException {
        ByteArrayOutputStream b=new ByteArrayOutputStream();
        for(byte[] piece:pieces) b.write(piece);
        return b.toByteArray();
    }

    static JSONObject manifest(byte[]... pieces)throws Exception {
        byte[] all=join(pieces);
        JSONObject j=new JSONObject().put("schema","TW-release-1").put("package","com.lumen.textworld.next")
                .put("versionCode",GithubUpdate.CURRENT+1).put("apk",ROOT).put("size",all.length).put("sha256",sha(all));
        JSONArray list=new JSONArray();
        for(int i=0;i<pieces.length;i++) {
            String path=ROOT+".part"+String.format(Locale.ROOT,"%03d",i+1);
            list.put(new JSONObject().put("path",path).put("size",pieces[i].length).put("sha256",sha(pieces[i])));
            wire.put(path,pieces[i]);
        }
        j.put("chunks",list);
        return j;
    }

    static class Samples implements GithubUpdate.Progress {
        long last,verified,total;
        boolean partial,verifying;
        public void report(String phase,long done,long size,long checked,String msg) {
            eventCount++;
            need(done>=0&&done<=size&&checked>=0&&checked<=done,"impossible progress values");
            if("downloading".equals(phase)&&done>checked&&done<size) partial=true;
            if("verifying".equals(phase)) verifying=true;
            last=done;verified=checked;total=size;
            UpdateDownloadService.Status state=new UpdateDownloadService.Status(phase,done,size,checked,9,msg);
            need(state.active(),"non-active transfer phase");
            need(state.percent()==(int)(100L*done/size),"fake progress percent");
        }
    }

    static void removeTree(Path root)throws Exception {
        if(!Files.exists(root)) return;
        try(java.util.stream.Stream<Path> walk=Files.walk(root)) {
            List<Path> paths=new ArrayList<>();
            walk.sorted(Comparator.reverseOrder()).forEach(paths::add);
            for(Path f:paths) Files.delete(f);
        }
    }

    static void expectFailure(JSONObject j,File dir,Samples status,GithubUpdate.CancelToken token)throws Exception {
        try {
            GithubUpdate.transfer(j,dir,token,status);
            throw new AssertionError("download unexpectedly succeeded");
        } catch(IOException expected) {
            need(!new File(dir,"staged.apk").exists(),"invalid APK staged");
        }
    }

    public static void main(String[] args)throws Exception {
        URL.setURLStreamHandlerFactory(p->p.equals("https")?new URLStreamHandler() {
            protected URLConnection openConnection(URL u) { return new H(u); }
        }:null);
        Path temp=Files.createTempDirectory("tw-update-progress-");
        try {
            byte[] a=bytes(8003,1),b=bytes(19011,2),c=bytes(3901,3);
            JSONObject j=manifest(a,b,c);
            byte[] all=join(a,b,c);
            String part1=ROOT+".part001",part2=ROOT+".part002",part3=ROOT+".part003";
            File cache=temp.resolve("resume").toFile();
            wire.put(part2,bytes(b.length,42)); // matching length, corrupt SHA
            Samples bad=new Samples();
            expectFailure(j,cache,bad,new GithubUpdate.CancelToken());
            need(bad.partial&&bad.verifying&&bad.verified==a.length&&bad.last==a.length,
                    "bad block incorrectly retained or partial bytes not measured");
            need(calls.get(part1)==1&&calls.get(part2)==1&&!calls.containsKey(part3),"unexpected requests");

            wire.put(part2,b);
            Samples retry=new Samples();
            File result=GithubUpdate.transfer(j,cache,new GithubUpdate.CancelToken(),retry);
            need(Arrays.equals(Files.readAllBytes(result.toPath()),all),"reassembled bytes differ");
            need(calls.get(part1)==1&&calls.get(part2)==2&&calls.get(part3)==1,"verified chunk re-requested");
            need(retry.last==all.length&&retry.verified==all.length&&retry.partial&&retry.verifying,
                    "resume progress/verification data missing");

            // Poison a previously verified private cache file: retry must rehash and refetch it.
            Path cachedBlock=cache.toPath().resolve("parts-"+GithubUpdate.fingerprint(j)).resolve("part-0.ok");
            Files.write(cachedBlock,bytes(a.length,99));
            Samples cacheCorruption=new Samples();
            result=GithubUpdate.transfer(j,cache,new GithubUpdate.CancelToken(),cacheCorruption);
            need(calls.get(part1)==2&&calls.get(part2)==2&&calls.get(part3)==1,"bad cache accepted");
            need(Arrays.equals(Files.readAllBytes(result.toPath()),all),"poisoned cache reached stage");

            File cancelDir=temp.resolve("cancel").toFile();
            GithubUpdate.CancelToken token=new GithubUpdate.CancelToken();
            Samples interrupted=new Samples() {
                @Override public void report(String phase,long done,long size,long checked,String msg) {
                    super.report(phase,done,size,checked,msg);
                    if("downloading".equals(phase)&&checked==a.length&&done>checked) token.cancel();
                }
            };
            expectFailure(j,cancelDir,interrupted,token);
            need(interrupted.verified==a.length && interrupted.last==a.length,"cancel credited partial block");
            int pre=calls.get(part1);
            Samples restored=new Samples();
            result=GithubUpdate.transfer(j,cancelDir,new GithubUpdate.CancelToken(),restored);
            need(calls.get(part1)==pre,"cancelled run lost verified first chunk");
            need(Arrays.equals(Files.readAllBytes(result.toPath()),all),"restart result differs");

            JSONObject inconsistent=new JSONObject(j.toString()).put("sha256",sha(bytes(all.length,7)));
            Samples totalHash=new Samples();
            expectFailure(inconsistent,temp.resolve("whole-hash").toFile(),totalHash,new GithubUpdate.CancelToken());
            need(totalHash.verified==all.length,"whole digest test never verified all pieces");

            JSONObject whole=new JSONObject(j.toString());
            whole.remove("chunks");
            wire.put(ROOT,all);
            Samples wholeProgress=new Samples();
            result=GithubUpdate.transfer(whole,temp.resolve("whole").toFile(),new GithubUpdate.CancelToken(),wholeProgress);
            need(wholeProgress.partial&&wholeProgress.verifying&&wholeProgress.last==all.length,"whole progress missing");
            need(Arrays.equals(Files.readAllBytes(result.toPath()),all),"whole APK differs");

            badLength=true;
            expectFailure(j,temp.resolve("length").toFile(),new Samples(),new GithubUpdate.CancelToken());
            badLength=false;
            code=302;
            expectFailure(j,temp.resolve("redirect").toFile(),new Samples(),new GithubUpdate.CancelToken());
            code=200;

            JSONObject invalid=new JSONObject(j.toString()).put("size",2.5);
            try { GithubUpdate.validate(invalid);throw new AssertionError("fractional size accepted"); }
            catch(IOException expected) {}
            UpdateDownloadService.Status stopped=new UpdateDownloadService.Status("cancelled",a.length,all.length,a.length,9,"cancel");
            need(!stopped.active()&&stopped.percent()<100,"terminal state treated as running");
            System.out.println("PASS: "+eventCount+" truthful byte/verification samples; per-fragment+whole SHA, "
                +"verified resume, cancellation, corrupt cache and stream, length and redirect rejection; offline synthetic HTTPS.");
        } finally {
            removeTree(temp);
        }
    }
}
