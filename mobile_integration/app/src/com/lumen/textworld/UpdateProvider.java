package com.lumen.textworld;
import android.content.*;import android.database.*;import android.net.Uri;import android.os.ParcelFileDescriptor;import android.provider.OpenableColumns;import java.io.*;
/** Grants only the checked current APK cache bytes, never tokens/world saves. */
public final class UpdateProvider extends ContentProvider{
 public boolean onCreate(){return true;}
 private File file(Uri uri)throws FileNotFoundException{if(!"content".equals(uri.getScheme())||!(getContext().getPackageName()+".update").equals(uri.getAuthority())||!"/update.apk".equals(uri.getPath()))throw new FileNotFoundException("invalid URI");File f=new File(getContext().getCacheDir(),"textworld-update/update.apk");if(!f.isFile())throw new FileNotFoundException("no verified update");return f;}
 @Override public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{if(!"r".equals(mode))throw new FileNotFoundException("read only");return ParcelFileDescriptor.open(file(uri),ParcelFileDescriptor.MODE_READ_ONLY);}
 public String getType(Uri uri){return "application/vnd.android.package-archive";}
 public Cursor query(Uri uri,String[] p,String s,String[] args,String order){try{File f=file(uri);String[] cols=p==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:p;MatrixCursor c=new MatrixCursor(cols);Object[] v=new Object[cols.length];for(int i=0;i<cols.length;i++)v[i]=OpenableColumns.DISPLAY_NAME.equals(cols[i])?"TextWorld_update.apk":OpenableColumns.SIZE.equals(cols[i])?f.length():null;c.addRow(v);return c;}catch(Exception e){return null;}}
 public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
 public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
 public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
}
