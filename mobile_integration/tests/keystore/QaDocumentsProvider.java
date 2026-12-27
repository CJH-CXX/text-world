package com.lumen.textworld;

import android.database.Cursor;
import android.database.MatrixCursor;
import android.os.CancellationSignal;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Root;
import android.provider.DocumentsContract.Document;
import android.provider.DocumentsProvider;
import android.util.Log;
import android.net.Uri;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.FileNotFoundException;
import java.io.IOException;

/** Read-only synthetic test documents. Never compiled into the game APK. */
public final class QaDocumentsProvider extends DocumentsProvider {
    private static final String AUTHORITY="com.lumen.textworld.qafixture.documents";
    private static final String ROOT_ID="qa-fixtures";
    private static final String ROOT_DOC="qa-root";
    private static final String NATIVE="native-qa", EXTERNAL="external-qa";
    private static final String[] ROOT_COLUMNS={Root.COLUMN_ROOT_ID,Root.COLUMN_DOCUMENT_ID,
        Root.COLUMN_TITLE,Root.COLUMN_SUMMARY,Root.COLUMN_FLAGS,Root.COLUMN_MIME_TYPES,
        Root.COLUMN_AVAILABLE_BYTES};
    private static final String[] DOC_COLUMNS={Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME,
        Document.COLUMN_SIZE,Document.COLUMN_MIME_TYPE,Document.COLUMN_FLAGS,
        Document.COLUMN_LAST_MODIFIED,Document.COLUMN_SUMMARY};
    @Override public boolean onCreate(){Log.i("TWQADoc","independent companion provider created");return true;}
    private String asset(String id)throws FileNotFoundException{
        if(NATIVE.equals(id))return "qa-native.json";
        if((EXTERNAL.equals(id)||"share-send-qa".equals(id)||"share-view-qa".equals(id))&&hasExternal())return "qa-external.json";
        throw new FileNotFoundException("Unknown QA document");
    }
    private boolean hasExternal(){
        try(InputStream in=getContext().getAssets().open("qa-external.json")){return true;}
        catch(IOException e){return false;}
    }
    private long length(String name)throws FileNotFoundException{
        try(InputStream in=getContext().getAssets().open(name)){
            long n=0;byte[] b=new byte[8192];int count;
            while((count=in.read(b))!=-1)n+=count;
            return n;
        }catch(IOException e){throw new FileNotFoundException("QA fixture not found");}
    }
    @Override public Cursor queryRoots(String[] projection){
        MatrixCursor c=new MatrixCursor(projection==null?ROOT_COLUMNS:projection);
        MatrixCursor.RowBuilder r=c.newRow();
        r.add(Root.COLUMN_ROOT_ID,ROOT_ID).add(Root.COLUMN_DOCUMENT_ID,ROOT_DOC)
         .add(Root.COLUMN_TITLE,"TextWorld QA documents").add(Root.COLUMN_SUMMARY,"Synthetic, read-only")
         .add(Root.COLUMN_FLAGS,Root.FLAG_LOCAL_ONLY|Root.FLAG_SUPPORTS_IS_CHILD)
         .add(Root.COLUMN_MIME_TYPES,"application/json")
         .add(Root.COLUMN_AVAILABLE_BYTES,0L);
        Log.i("TWQADoc","queryRoots: synthetic read-only");
        return c;
    }
    private void row(MatrixCursor c,String id)throws FileNotFoundException{
        MatrixCursor.RowBuilder r=c.newRow();
        r.add(Document.COLUMN_DOCUMENT_ID,id);
        if(ROOT_DOC.equals(id)){
            r.add(Document.COLUMN_DISPLAY_NAME,"TextWorld QA documents")
             .add(Document.COLUMN_MIME_TYPE,Document.MIME_TYPE_DIR)
             .add(Document.COLUMN_FLAGS,0).add(Document.COLUMN_SIZE,0L);
        }else{
            String name=asset(id);
            r.add(Document.COLUMN_DISPLAY_NAME,NATIVE.equals(id)?"textworld-qa-native.twbackup.json":"textworld-qa-external.json")
             .add(Document.COLUMN_MIME_TYPE,"application/json").add(Document.COLUMN_FLAGS,0)
             .add(Document.COLUMN_SIZE,length(name));
        }
        r.add(Document.COLUMN_LAST_MODIFIED,1600000000000L)
         .add(Document.COLUMN_SUMMARY,"Synthetic QA only");
    }
    @Override public Cursor queryDocument(String documentId,String[] projection)throws FileNotFoundException{
        MatrixCursor c=new MatrixCursor(projection==null?DOC_COLUMNS:projection);row(c,documentId);return c;
    }
    @Override public Cursor queryChildDocuments(String parent,String[] projection,String sort)throws FileNotFoundException{
        if(!ROOT_DOC.equals(parent))throw new FileNotFoundException("No QA folder");
        MatrixCursor c=new MatrixCursor(projection==null?DOC_COLUMNS:projection);
        row(c,NATIVE);if(hasExternal())row(c,EXTERNAL);Log.i("TWQADoc","queryChildDocuments: synthetic fixture");
        return c;
    }
    @Override public String getDocumentType(String documentId)throws FileNotFoundException{
        return ROOT_DOC.equals(documentId)?Document.MIME_TYPE_DIR:(asset(documentId)!=null?"application/json":"application/octet-stream");
    }
    @Override public boolean isChildDocument(String parent,String documentId){
        return ROOT_DOC.equals(parent)&&(NATIVE.equals(documentId)||(EXTERNAL.equals(documentId)&&hasExternal()));
    }
    @Override public ParcelFileDescriptor openDocument(String documentId,String mode,CancellationSignal signal)throws FileNotFoundException{
        if(!"r".equals(mode))throw new FileNotFoundException("QA fixtures are read-only");
        if(signal!=null)signal.throwIfCanceled();
        final String name=asset(documentId);
        Log.i("TWQADoc","openDocument: "+documentId+" length="+length(name));
        // Android framework content:// stream and actual URI grant. No filesystem
        // path is returned, no direct app invocation, no fabricated ActivityResult.
        Uri uri=DocumentsContract.buildDocumentUri(AUTHORITY,documentId);
        return openPipeHelper(uri,"application/json",null,name,(out,u,type,opts,file)->{
            try(InputStream in=getContext().getAssets().open(file);
                OutputStream stream=new ParcelFileDescriptor.AutoCloseOutputStream(out)){
                byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)stream.write(b,0,n);
                stream.flush();
            }catch(IOException e){Log.e("TWQADoc","Synthetic fixture stream failed",e);}
        });
    }
}
