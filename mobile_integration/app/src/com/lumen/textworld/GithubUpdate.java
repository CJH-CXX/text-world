package com.lumen.textworld;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import org.json.JSONArray;
import org.json.JSONObject;

import javax.net.ssl.HttpsURLConnection;
import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

/** Anonymous public release transport. Never reads world data or provider credentials. */
public final class GithubUpdate {
    public static final String REPO="CJH-CXX/text-world", PACKAGE="com.lumen.textworld.next",
            PREFIX="releases-next/", WEB="https://github.com/"+REPO;
    public static final int CURRENT=18;
    static final long CAP=100L*1024*1024;
    static final int MANIFEST_CAP=65536;
    private static final AtomicBoolean DOWNLOADING=new AtomicBoolean();

    interface Sink { void put(InputStream in,long length) throws Exception; }

    interface Progress {
        /** downloaded = bytes actually written in this attempt + previously reverified bytes. */
        void report(String phase,long downloaded,long total,long verified,String message);
    }

    static final class Cancelled extends InterruptedIOException {
        private static final long serialVersionUID=1L;
        Cancelled() { super("下载已取消"); }
    }

    static final class CancelToken {
        private volatile boolean cancelled;
        private volatile HttpsURLConnection connection;

        void check() throws Cancelled {
            if (cancelled || Thread.currentThread().isInterrupted()) throw new Cancelled();
        }

        boolean isCancelled() { return cancelled; }

        void bind(HttpsURLConnection c) throws Cancelled {
            connection=c;
            check();
        }

        void unbind(HttpsURLConnection c) {
            if(connection==c) connection=null;
        }

        void cancel() {
            cancelled=true;
            HttpsURLConnection c=connection;
            // Do not block Android's service/UI main thread on a network close.
            if(c!=null) {
                Thread close=new Thread(c::disconnect,"tw-update-cancel");
                close.setDaemon(true);
                close.start();
            }
        }
    }

    private static void read(String path,CancelToken token,Sink sink) throws Exception {
        if(!path.matches(PREFIX+"[A-Za-z0-9_.-]+")||path.contains(".."))
            throw new IllegalArgumentException("不合法的发布路径");
        token.check();
        HttpsURLConnection c=(HttpsURLConnection)new URL("https://raw.githubusercontent.com/"+REPO+"/main/"+path).openConnection();
        c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(15000);
        c.setReadTimeout(60000);
        c.setRequestProperty("User-Agent","TextWorld-Android");
        c.setRequestProperty("Accept-Encoding","identity");
        try {
            token.bind(c);
            int code=c.getResponseCode();
            token.check();
            if(code==404) throw new IOException("公开更新渠道 404：main/"+path+" 尚未发布。无需 GitHub 令牌。");
            if(code==403) throw new IOException("公开渠道暂时拒绝读取或限流。请稍后重试。");
            if(code!=200) throw new IOException("GitHub HTTP "+code+"；请核对网络与仓库发布状态。");
            try(InputStream in=c.getInputStream()) {
                sink.put(in,c.getContentLengthLong());
            }
            token.check();
        } finally {
            token.unbind(c);
            c.disconnect();
        }
    }

    private static void copy(InputStream in,OutputStream out,long cap,CancelToken token) throws IOException {
        byte[] b=new byte[16384];long total=0;int n;
        while((n=in.read(b))!=-1) {
            token.check();
            total+=n;
            if(total>cap) throw new IOException("文件超过限制");
            out.write(b,0,n);
        }
        token.check();
    }

    public static JSONObject check() throws Exception {
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        CancelToken token=new CancelToken();
        read(PREFIX+"latest.json",token,(in,len)->copy(in,out,MANIFEST_CAP,token));
        JSONObject j=new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8));
        validate(j);
        return j;
    }

    private static long integer(JSONObject j,String name) throws Exception {
        Object v=j.get(name);
        if(!(v instanceof Integer) && !(v instanceof Long)) throw new IOException("发布清单数值类型无效");
        return ((Number)v).longValue();
    }

    public static void validate(JSONObject j) throws Exception {
        if(j==null || j.toString().getBytes(StandardCharsets.UTF_8).length>MANIFEST_CAP)
            throw new IOException("发布清单过大");
        String path=j.getString("apk");
        long total=integer(j,"size"), version=integer(j,"versionCode");
        if(!"TW-release-1".equals(j.getString("schema")) || !PACKAGE.equals(j.getString("package"))
                || version<1 || version>Integer.MAX_VALUE
                || !path.matches(PREFIX+"[A-Za-z0-9_-]+(?:[.][A-Za-z0-9_-]+)*[.]apk")
                || !j.getString("sha256").matches("[a-f0-9]{64}") || total<=0 || total>CAP)
            throw new IOException("发布清单无效");
        if(j.has("chunks")) {
            JSONArray a=j.getJSONArray("chunks");
            if(a.length()<1||a.length()>128) throw new IOException("分块数量错误");
            long sum=0;
            for(int i=0;i<a.length();i++) {
                JSONObject t=a.getJSONObject(i);
                long n=integer(t,"size");
                String want=path+".part"+String.format(Locale.ROOT,"%03d",i+1);
                if(!want.equals(t.getString("path")) || !t.getString("sha256").matches("[a-f0-9]{64}")
                        || n<1 || n>2*1024*1024)
                    throw new IOException("分块清单无效");
                sum+=n;
            }
            if(sum!=total) throw new IOException("分块总大小不符");
        }
    }

    private static String hex(byte[] raw) {
        char[] a=new char[raw.length*2];
        String alphabet="0123456789abcdef";
        for(int i=0;i<raw.length;i++) {
            int v=raw[i]&255;
            a[2*i]=alphabet.charAt(v>>>4);
            a[2*i+1]=alphabet.charAt(v&15);
        }
        return new String(a);
    }

    static String hash(File file) throws Exception { return hash(file,new CancelToken()); }

    private static String hash(File file,CancelToken token) throws Exception {
        MessageDigest d=MessageDigest.getInstance("SHA-256");
        try(InputStream in=new FileInputStream(file)) {
            byte[] b=new byte[32768];int n;
            while((n=in.read(b))!=-1) {
                token.check();
                d.update(b,0,n);
            }
        }
        token.check();
        return hex(d.digest());
    }

    private static JSONArray chunks(JSONObject j) throws Exception {
        if(j.has("chunks")) return j.getJSONArray("chunks");
        return new JSONArray().put(new JSONObject().put("path",j.getString("apk"))
                .put("size",j.getLong("size")).put("sha256",j.getString("sha256")));
    }

    static String fingerprint(JSONObject j) throws Exception {
        validate(j);
        StringBuilder data=new StringBuilder(j.getString("package")).append('|').append(j.getInt("versionCode"))
                .append('|').append(j.getString("apk")).append('|').append(j.getLong("size"))
                .append('|').append(j.getString("sha256"));
        JSONArray parts=chunks(j);
        for(int i=0;i<parts.length();i++) {
            JSONObject p=parts.getJSONObject(i);
            data.append('|').append(p.getString("path")).append('|').append(p.getLong("size"))
                    .append('|').append(p.getString("sha256"));
        }
        return hex(MessageDigest.getInstance("SHA-256").digest(data.toString().getBytes(StandardCharsets.UTF_8)));
    }

    private static void directory(File f) throws IOException {
        if(!f.isDirectory() && !f.mkdirs()) throw new IOException("更新私有缓存目录无法创建");
        if(Files.isSymbolicLink(f.toPath())) throw new IOException("不合法的缓存目录");
    }

    private static void remove(File f) throws IOException {
        if(f.exists() || Files.isSymbolicLink(f.toPath())) {
            if(!f.delete()) throw new IOException("旧临时更新文件无法清理");
        }
    }

    private static void clearParts(File f) throws IOException {
        if(f.isDirectory() && !Files.isSymbolicLink(f.toPath())) {
            File[] list=f.listFiles();
            if(list==null) throw new IOException("无法读取旧更新缓存");
            for(File child:list) {
                // The downloader itself creates only flat temporary and verified files.
                if(child.isDirectory() && !Files.isSymbolicLink(child.toPath()))
                    throw new IOException("不合法的更新缓存结构");
                remove(child);
            }
        }
        remove(f);
    }

    private static void publish(Progress p,String phase,long received,long total,long verified,String text) {
        if(p!=null) p.report(phase,received,total,verified,text);
    }

    /**
     * Actual byte-stream downloader, independently testable without an Android Activity.
     * Verified slices survive retries. Incomplete/bad slices never receive durable credit.
     * Returns ONLY a fully size/hash verified staging file, never an install URI.
     */
    static File transfer(JSONObject j,File cache,CancelToken token,Progress progress) throws Exception {
        validate(j);
        directory(cache);
        final long total=j.getLong("size");
        final JSONArray parts=chunks(j);
        final String key="parts-"+fingerprint(j);
        final File work=new File(cache,key);
        File[] old=cache.listFiles();
        if(old==null) throw new IOException("无法读取更新缓存");
        for(File f:old) {
            token.check();
            if(f.getName().matches("parts-[a-f0-9]{64}")&&!f.getName().equals(key)) clearParts(f);
        }
        directory(work);
        File staged=new File(cache,"staged.apk");
        remove(staged);
        boolean[] done=new boolean[parts.length()];
        long verified=0;
        publish(progress,"verifying",0,total,0,"正在核对已缓存的分块");
        try {
            for(int i=0;i<parts.length();i++) {
                token.check();
                JSONObject t=parts.getJSONObject(i);
                File block=new File(work,"part-"+i+".ok");
                File tmp=new File(work,"part-"+i+".tmp");
                remove(tmp);
                if(block.isFile()&&!Files.isSymbolicLink(block.toPath())&&block.length()==t.getLong("size")
                        &&hash(block,token).equals(t.getString("sha256"))) {
                    done[i]=true;
                    verified+=block.length();
                    publish(progress,"verifying",verified,total,verified,"已核对缓存分块 "+(i+1)+"/"+parts.length());
                } else {
                    remove(block);
                }
            }
            for(int i=0;i<parts.length();i++) {
                token.check();
                if(done[i]) continue;
                JSONObject t=parts.getJSONObject(i);
                final int index=i;
                final long expected=t.getLong("size"), resume=verified;
                final File tmp=new File(work,"part-"+i+".tmp"),block=new File(work,"part-"+i+".ok");
                publish(progress,"downloading",resume,total,resume,"正在下载 "+(i+1)+"/"+parts.length());
                MessageDigest digest=MessageDigest.getInstance("SHA-256");
                final long[] actual={0};
                try {
                    try(FileOutputStream out=new FileOutputStream(tmp)) {
                        read(t.getString("path"),token,(in,len)->{
                            if(len>=0&&len!=expected) throw new IOException("更新分块大小不符");
                            byte[] buf=new byte[16384];int n;
                            while((n=in.read(buf))!=-1) {
                                token.check();
                                if(n==0) continue;
                                if(actual[0]+n>expected) throw new IOException("更新分块超过清单大小");
                                out.write(buf,0,n);
                                digest.update(buf,0,n);
                                actual[0]+=n;
                                publish(progress,"downloading",resume+actual[0],total,resume,
                                        "正在下载 "+(index+1)+"/"+parts.length());
                            }
                            token.check();
                        });
                        out.getFD().sync();
                    }
                    token.check();
                    publish(progress,"verifying",resume+actual[0],total,resume,"正在校验分块 "+(i+1)+"/"+parts.length());
                    if(actual[0]!=expected||!hex(digest.digest()).equals(t.getString("sha256")))
                        throw new IOException("更新分块 SHA-256 或长度校验失败");
                    if(!tmp.renameTo(block)) throw new IOException("无法保存已验证分块");
                    verified+=expected;
                    publish(progress,"verifying",verified,total,verified,"分块校验通过 "+(i+1)+"/"+parts.length());
                } finally {
                    // An invalid/partial current fragment must not look resumable.
                    if(tmp.exists()) remove(tmp);
                }
            }
            token.check();
            publish(progress,"verifying",verified,total,verified,"正在合并并校验完整 APK");
            MessageDigest full=MessageDigest.getInstance("SHA-256");
            long actual=0;
            try(FileOutputStream out=new FileOutputStream(staged)) {
                byte[] buf=new byte[32768];
                for(int i=0;i<parts.length();i++) {
                    token.check();
                    JSONObject t=parts.getJSONObject(i);
                    File block=new File(work,"part-"+i+".ok");
                    MessageDigest piece=MessageDigest.getInstance("SHA-256");
                    long length=0;
                    try(InputStream in=new FileInputStream(block)) {
                        int n;
                        while((n=in.read(buf))!=-1) {
                            token.check();
                            length+=n;actual+=n;
                            if(length>t.getLong("size")||actual>total) throw new IOException("缓存分块大小异常");
                            out.write(buf,0,n);piece.update(buf,0,n);full.update(buf,0,n);
                        }
                    }
                    if(length!=t.getLong("size")||!hex(piece.digest()).equals(t.getString("sha256"))) {
                        remove(block);
                        verified=Math.max(0,verified-t.getLong("size"));
                        throw new IOException("已缓存分块校验失败，请重试");
                    }
                }
                out.getFD().sync();
            }
            if(actual!=total||!hex(full.digest()).equals(j.getString("sha256")))
                throw new IOException("完整 APK 的 SHA-256 或大小不匹配");
            token.check();
            return staged;
        } catch(Exception error) {
            if(staged.exists()) remove(staged);
            // Last verified count is conservative; retry starts by re-hashing every slice.
            publish(progress,"verifying",verified,total,verified,"已保留可重试的已校验分块");
            if(token.isCancelled()) throw new Cancelled();
            throw error;
        }
    }

    // Original helper retained for the existing synthetic transport contract.
    static void readParts(JSONObject j,OutputStream out) throws Exception {
        validate(j);
        CancelToken token=new CancelToken();
        JSONArray parts=chunks(j);
        for(int i=0;i<parts.length();i++) {
            JSONObject t=parts.getJSONObject(i);
            long size=t.getLong("size");
            ByteArrayOutputStream b=new ByteArrayOutputStream((int)Math.min(size,2*1024*1024));
            read(t.getString("path"),token,(in,len)->copy(in,b,size,token));
            byte[] bytes=b.toByteArray();
            if(bytes.length!=size||!hex(MessageDigest.getInstance("SHA-256").digest(bytes)).equals(t.getString("sha256")))
                throw new IOException("更新分块校验失败");
            out.write(bytes);
        }
    }

    public static int installedVersion(Context context) {
        try {
            long version=context.getPackageManager().getPackageInfo(context.getPackageName(),0).getLongVersionCode();
            return version>Integer.MAX_VALUE?Integer.MAX_VALUE:(int)version;
        } catch(Exception e) { return CURRENT; }
    }

    private static File cache(Context c) {
        return new File(c.getCacheDir(),"textworld-update");
    }

    static File finalApk(Context c) { return new File(cache(c),"update.apk"); }

    static void verifyPackage(Context context,JSONObject j,File apk,CancelToken token) throws Exception {
        token.check();
        if(!apk.isFile()||Files.isSymbolicLink(apk.toPath())||apk.length()!=j.getLong("size")
                ||!hash(apk,token).equals(j.getString("sha256")))
            throw new IOException("完整 APK 的 SHA-256 或大小不匹配");
        PackageManager pm=context.getPackageManager();
        PackageInfo incoming=pm.getPackageArchiveInfo(apk.getAbsolutePath(),PackageManager.GET_SIGNING_CERTIFICATES);
        PackageInfo current=pm.getPackageInfo(context.getPackageName(),PackageManager.GET_SIGNING_CERTIFICATES);
        if(!PACKAGE.equals(context.getPackageName())||incoming==null||!PACKAGE.equals(incoming.packageName)
                ||incoming.getLongVersionCode()!=j.getInt("versionCode")
                ||incoming.getLongVersionCode()<=current.getLongVersionCode()
                ||incoming.signingInfo==null||current.signingInfo==null
                ||incoming.signingInfo.getApkContentsSigners()==null
                ||incoming.signingInfo.getApkContentsSigners().length==0
                ||current.signingInfo.getApkContentsSigners()==null
                ||current.signingInfo.getApkContentsSigners().length==0
                ||!Arrays.equals(incoming.signingInfo.getApkContentsSigners(),current.signingInfo.getApkContentsSigners()))
            throw new IOException("APK 包名、版本或签名不符合当前应用，拒绝更新");
        token.check();
    }

    static File download(Context context,JSONObject j,CancelToken token,Progress progress) throws Exception {
        validate(j);
        if(j.getInt("versionCode")<=installedVersion(context)) throw new IOException("当前已是最新版本");
        if(!DOWNLOADING.compareAndSet(false,true)) throw new IOException("已在下载更新，请等待");
        File staged=null;
        try {
            File dest=finalApk(context);
            staged=transfer(j,cache(context),token,progress);
            long total=j.getLong("size");
            publish(progress,"verifying",total,total,total,"正在核对 APK 包名、版本和签名");
            verifyPackage(context,j,staged,token);
            token.check();
            // Only atomically promote a verified APK. Do not expose partial bytes to the provider.
            remove(dest);
            if(!staged.renameTo(dest)) throw new IOException("无法保存已验证的安装包");
            if(token.isCancelled()) { remove(dest); throw new Cancelled(); }
            return dest;
        } finally {
            DOWNLOADING.set(false);
            if(staged!=null&&staged.exists()) remove(staged);
        }
    }

    /** Compatibility entry, still guarded against concurrent transfers. UI uses the foreground service. */
    public static File download(Context context,JSONObject j) throws Exception {
        return download(context,j,new CancelToken(),null);
    }

    /** Called only after an explicit user action; never opens the system installer automatically. */
    public static Intent installer(Context c) throws Exception {
        JSONObject release=UpdateDownloadService.completedRelease(c);
        validate(release);
        verifyPackage(c,release,finalApk(c),new CancelToken());
        return new Intent(Intent.ACTION_VIEW).setDataAndType(new Uri.Builder().scheme("content")
                .authority(c.getPackageName()+".update").path("/update.apk").build(),
                "application/vnd.android.package-archive")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_ACTIVITY_NEW_TASK);
    }
}
