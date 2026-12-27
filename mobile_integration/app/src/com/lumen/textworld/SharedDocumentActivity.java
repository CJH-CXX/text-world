package com.lumen.textworld;

import android.app.Activity;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.os.Process;
import android.widget.Toast;

/** Optional file-manager "Open with"/Share route. Receives a real one-file
 * content URI read grant, never scans storage or reads a path from an intent.
 * Forwarding only opens the normal source-type confirmation sheet. */
public final class SharedDocumentActivity extends Activity {
    static final String FORWARDED="com.lumen.textworld.next.OPEN_GRANTED_DOCUMENT";
    static boolean content(Uri uri){
        return uri!=null&&"content".equals(uri.getScheme())&&uri.getAuthority()!=null&&!uri.getAuthority().isEmpty();
    }
    static boolean granted(Activity a,Uri uri){
        return content(uri)&&a.checkUriPermission(uri,Process.myPid(),Process.myUid(),
                Intent.FLAG_GRANT_READ_URI_PERMISSION)==PackageManager.PERMISSION_GRANTED;
    }
    static Uri single(Intent in){
        if(in==null)return null;
        String action=in.getAction();Uri chosen=null;
        if(Intent.ACTION_VIEW.equals(action))chosen=in.getData();
        else if(Intent.ACTION_SEND.equals(action)){
            android.os.Parcelable extra=in.getParcelableExtra(Intent.EXTRA_STREAM);
            if(extra!=null&&!(extra instanceof Uri))return null;
            if(extra instanceof Uri)chosen=(Uri)extra;
        }else return null;
        ClipData clip=in.getClipData();
        if(clip!=null){
            if(clip.getItemCount()!=1)return null;
            Uri raw=clip.getItemAt(0).getUri();
            if(!content(raw))return null;
            if(chosen!=null&&!chosen.equals(raw))return null;
            chosen=raw;
        }
        return content(chosen)?chosen:null;
    }
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        try{
            Intent in=getIntent();Uri uri=single(in);
            if(!granted(this,uri)){
                Toast.makeText(this,"没有收到单个文档的读取权限，请重新分享文件或使用应用内导入。",Toast.LENGTH_LONG).show();finish();return;
            }
            // The gateway task is ephemeral. Reuse the existing game Activity
            // if present so sharing cannot start a second world engine UI.
            Intent next=new Intent(this,MainActivity.class).setAction(FORWARDED)
                .setData(uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP
                    |Intent.FLAG_ACTIVITY_SINGLE_TOP|Intent.FLAG_GRANT_READ_URI_PERMISSION);
            next.setClipData(ClipData.newRawUri("已选择的本机文档",uri));
            startActivity(next);
        }catch(RuntimeException error){
            Toast.makeText(this,"没有收到可读取的文档，旧世界未被修改。",Toast.LENGTH_LONG).show();
        }finally{finish();}
    }
}
