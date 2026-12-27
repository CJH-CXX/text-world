package com.lumen.textworld;

import android.content.Context;
import android.content.pm.PackageManager;
import android.system.Os;
import android.system.OsConstants;
import android.system.ErrnoException;
import org.json.JSONObject;
import org.json.JSONException;
import java.io.*;
import java.nio.channels.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.*;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** APK-content-addressed local CPython runtime cache. A newer APK must never
 * boot an older engine because a generic extraction marker already exists.
 * User saves, Android Keystore, preferences and old runtime directories are
 * independent. Only current, invalid derived caches or abandoned staging
 * directories are regenerated. */
final class RuntimeBundle {
    static final String READY="ready-runtime-v2.json";
    static final String PREFIX="runtime-pack2-";
    private static final long MAX_FILE=160L*1024L*1024L,MAX_TOTAL=320L*1024L*1024L;
    private static final int MAX_ENTRIES=4096;
    private RuntimeBundle(){}

    private static MessageDigest sha()throws IOException{
        try{return MessageDigest.getInstance("SHA-256");}
        catch(NoSuchAlgorithmException e){throw new IOException("SHA-256 unavailable",e);}
    }
    private static String hex(byte[] bytes){
        StringBuilder b=new StringBuilder(2*bytes.length);
        for(byte x:bytes)b.append(String.format(Locale.ROOT,"%02x",x&255));return b.toString();
    }
    private static String digest(InputStream in,long max)throws IOException{
        MessageDigest m=sha();byte[] b=new byte[32768];long total=0;int n;
        while((n=in.read(b))!=-1){if(n<=0||n>max-total)throw new IOException("Runtime asset too large");m.update(b,0,n);total+=n;}
        return hex(m.digest());
    }
    private static String assetHash(Context c,String name)throws IOException{
        try(InputStream in=c.getAssets().open(name)){return digest(in,MAX_TOTAL);}
    }
    static String fingerprint(String abi,long version,String game,String std,String nativeExtensions)throws IOException{
        if(!("arm64-v8a".equals(abi)||"x86_64".equals(abi))||version<1)throw new IOException("Invalid runtime ABI/version");
        for(String h:new String[]{game,std,nativeExtensions})if(h==null||!h.matches("[a-f0-9]{64}"))throw new IOException("Invalid runtime asset fingerprint");
        return hex(sha().digest(("TextWorld-runtime-v2\n"+abi+"\n"+version+"\n"+game+"\n"+std+"\n"+nativeExtensions).getBytes(StandardCharsets.US_ASCII)));
    }
    private static File contained(File dir,String relative)throws IOException{
        if(relative==null||relative.isEmpty()||relative.startsWith("/")||relative.contains("\\")||relative.indexOf(0)>=0)throw new IOException("Invalid runtime entry");
        File result=new File(dir,relative);
        if(!result.getCanonicalPath().startsWith(dir.getCanonicalPath()+File.separator))throw new IOException("Runtime path escaped");
        return result;
    }
    private static JSONObject copy(InputStream in,File file,long allowance)throws IOException,JSONException{
        if(allowance<=0||file.exists())throw new IOException("Duplicate or excess runtime entry");
        File folder=file.getParentFile();
        if(!folder.isDirectory()&&!folder.mkdirs())throw new IOException("Cannot create runtime folder");
        MessageDigest m=sha();byte[] b=new byte[32768];long size=0;int n;
        try(FileOutputStream out=new FileOutputStream(file)){
            while((n=in.read(b))!=-1){if(n<=0||n>Math.min(MAX_FILE,allowance)-size)throw new IOException("Runtime entry size invalid");
                out.write(b,0,n);m.update(b,0,n);size+=n;}
            out.flush();out.getFD().sync();
        }
        return new JSONObject().put("size",size).put("sha256",hex(m.digest()));
    }
    private static void unzip(Context c,String asset,File home,String sub,boolean extensions,JSONObject files)throws IOException,JSONException{
        File base=contained(home,sub);if(!base.mkdir())throw new IOException("Runtime directory");
        Set<String> seen=new HashSet<>();long total=0;
        try(ZipInputStream z=new ZipInputStream(c.getAssets().open(asset))){
            ZipEntry e;while((e=z.getNextEntry())!=null){
                String n=e.getName();
                if(n==null||n.length()>240||!seen.add(n)||seen.size()>MAX_ENTRIES)throw new IOException("Duplicate runtime archive entry");
                if(extensions&&(e.isDirectory()||!n.matches("[A-Za-z0-9_.-]+\\.so")))throw new IOException("Invalid native extension");
                File out=contained(base,n);
                if(e.isDirectory()){
                    if(!out.isDirectory()&&!out.mkdirs())throw new IOException("Cannot create archive directory");
                    z.closeEntry();continue;
                }
                JSONObject meta=copy(z,out,MAX_TOTAL-total);total+=meta.getLong("size");
                if(extensions&&(meta.getLong("size")<=0||!out.setReadOnly()))throw new IOException("Runtime executable permission");
                files.put(sub+"/"+n,meta);
                z.closeEntry(); // ZipInputStream verifies real entry CRC/size.
            }
        }
        if(seen.isEmpty())throw new IOException("Empty runtime archive");
        syncDirectories(base);
    }
    private static void syncDirectory(File dir)throws IOException{
        FileDescriptor fd=null;
        if(!dir.isDirectory())throw new IOException("Runtime directory unavailable");
        try{
            fd=Os.open(dir.getAbsolutePath(),OsConstants.O_RDONLY|OsConstants.O_CLOEXEC,0);
            Os.fsync(fd);
        }catch(ErrnoException e){throw new IOException("Runtime directory sync failed",e);}
        finally{if(fd!=null)try{Os.close(fd);}catch(ErrnoException ignored){}}
    }
    private static void syncDirectories(File dir)throws IOException{
        File[] entries=dir.listFiles();if(entries==null)throw new IOException("Cannot inspect runtime directory");
        for(File f:entries)if(f.isDirectory()&&!Files.isSymbolicLink(f.toPath()))syncDirectories(f);
        syncDirectory(dir);
    }
    private static void removeDerived(File file,File parent)throws IOException{
        if(!file.getAbsolutePath().startsWith(parent.getAbsolutePath()+File.separator))throw new IOException("Refuse non-runtime deletion");
        if(file.isDirectory()&&!Files.isSymbolicLink(file.toPath())){
            File[] children=file.listFiles();if(children==null)throw new IOException("Cannot inspect derived cache");
            for(File child:children)removeDerived(child,parent);
        }
        if(!file.delete()&&file.exists())throw new IOException("Cannot remove incomplete derived runtime");
    }
    private static byte[] readSmall(File file,int max)throws IOException{
        if(!file.isFile()||file.length()<=0||file.length()>max)throw new IOException("Runtime marker size");
        try(InputStream in=new FileInputStream(file);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[4096];int n;
            while((n=in.read(b))!=-1){if(n<=0||n>max-out.size())throw new IOException("Runtime marker overflow");out.write(b,0,n);}
            return out.toByteArray();
        }
    }
    private static boolean verified(File home,String id,String game,String std,String dyn){
        try{
            if(!home.isDirectory()||Files.isSymbolicLink(home.toPath()))return false;
            JSONObject mark=new JSONObject(new String(readSmall(new File(home,READY),1024*1024),StandardCharsets.UTF_8));
            if(!id.equals(mark.optString("fingerprint"))||!game.equals(mark.optString("game_sha256"))||
               !std.equals(mark.optString("stdlib_sha256"))||!dyn.equals(mark.optString("extensions_sha256")))return false;
            JSONObject files=mark.getJSONObject("files");
            if(files.length()<4||files.length()>MAX_ENTRIES*2+1||
               !files.has("stdlib.zip")||!files.has("game/mobile.py")||!files.has("game/engine/acwk.py"))return false;
            boolean sqlite=false,ssl=false;
            Iterator<String> names=files.keys();
            while(names.hasNext()){
                String path=names.next();if(!(path.equals("stdlib.zip")||path.startsWith("game/")||path.startsWith("dynload/")))return false;
                File file=contained(home,path);JSONObject meta=files.getJSONObject(path);
                if(!file.isFile()||Files.isSymbolicLink(file.toPath())||file.length()!=meta.getLong("size"))return false;
                try(InputStream in=new FileInputStream(file)){
                    if(!meta.getString("sha256").equals(digest(in,MAX_FILE)))return false;
                }
                if(path.startsWith("dynload/_sqlite3.")&&path.endsWith(".so"))sqlite=true;
                if(path.startsWith("dynload/_ssl.")&&path.endsWith(".so"))ssl=true;
            }
            return sqlite&&ssl;
        }catch(Exception failure){return false;}
    }
    static File prepare(Context c,String abi)throws IOException{
        // Fingerprint immutable resources from the actually installed APK, not
        // a static constant or the previous APK's generic marker.
        try{
            long version=c.getPackageManager().getPackageInfo(c.getPackageName(),0).getLongVersionCode();
            String game=assetHash(c,"game.zip"),std=assetHash(c,"stdlib.zip"),dyn=assetHash(c,abi+".zip");
            String id=fingerprint(abi,version,game,std,dyn);
            File parent=c.getNoBackupFilesDir();if(!parent.isDirectory()&&!parent.mkdirs())throw new IOException("Runtime parent unavailable");
            File home=new File(parent,PREFIX+abi+"-"+id);
            try(RandomAccessFile lock=new RandomAccessFile(new File(parent,".runtime-cache-v2.lock"),"rw");
                FileChannel channel=lock.getChannel();FileLock held=channel.lock()){
                if(verified(home,id,game,std,dyn))return home;
                // Never delete a differently versioned runtime or any save/prefs.
                if(home.exists()||Files.isSymbolicLink(home.toPath()))removeDerived(home,parent);
                File[] abandoned=parent.listFiles();
                if(abandoned!=null)for(File orphan:abandoned)
                    if(orphan.getName().matches("\\.runtime-stage2-[a-f0-9]{32}"))removeDerived(orphan,parent);
                File stage=new File(parent,".runtime-stage2-"+UUID.randomUUID().toString().replace("-",""));
                if(!stage.mkdir())throw new IOException("Staging runtime unavailable");
                boolean moved=false;
                try{
                    JSONObject files=new JSONObject();
                    try(InputStream in=c.getAssets().open("stdlib.zip")){
                        JSONObject meta=copy(in,contained(stage,"stdlib.zip"),MAX_TOTAL);
                        if(meta.getLong("size")<=0||!std.equals(meta.getString("sha256")))throw new IOException("Stdlib asset fingerprint changed");
                        files.put("stdlib.zip",meta);
                    }
                    unzip(c,"game.zip",stage,"game",false,files);
                    unzip(c,abi+".zip",stage,"dynload",true,files);
                    // Recheck source bytes to bind exactly what was extracted.
                    if(!game.equals(assetHash(c,"game.zip"))||!dyn.equals(assetHash(c,abi+".zip")))throw new IOException("APK resources changed while extracting");
                    JSONObject marker=new JSONObject().put("schema","TW-runtime-v2").put("fingerprint",id)
                        .put("game_sha256",game).put("stdlib_sha256",std).put("extensions_sha256",dyn).put("version",version).put("abi",abi).put("files",files);
                    try(FileOutputStream out=new FileOutputStream(new File(stage,READY))){out.write(marker.toString().getBytes(StandardCharsets.UTF_8));out.flush();out.getFD().sync();}
                    if(!verified(stage,id,game,std,dyn))throw new IOException("Incomplete runtime extraction");
                    syncDirectories(stage);
                    // Same private parent, atomic POSIX directory rename, with
                    // per-app file lock. Final target must not already exist.
                    if(home.exists()||!stage.renameTo(home))throw new IOException("Cannot atomically publish runtime");
                    moved=true;syncDirectory(parent);
                    if(!verified(home,id,game,std,dyn))throw new IOException("Published runtime failed verification");
                    return home;
                }finally{if(!moved&&stage.exists())removeDerived(stage,parent);}
            }
        }catch(PackageManager.NameNotFoundException|JSONException|IOException|RuntimeException e){
            throw new IOException("新版运行资源无法完整校验或安装。旧存档、密钥与偏好未被修改；请重新启动或重新安装当前版本。",e);
        }
    }
}
