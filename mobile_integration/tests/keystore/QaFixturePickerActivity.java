package com.lumen.textworld;
import android.app.Activity;
import android.os.Build;
import android.os.Bundle;
import android.content.Intent;
import android.content.ClipData;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.util.Log;

/** QA-only, explicit external picker control. The app receives a real framework
 * result plus actual provider grant, not an injected onActivityResult callback.
 * This is not the Android Downloads picker and contains only synthetic fixtures. */
public final class QaFixturePickerActivity extends Activity {
    public static final String ACT="com.lumen.textworld.qafixture.QA_PICK";
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        String calling=getCallingPackage();
        String variant=getIntent().getStringExtra("variant");
        boolean emulator="ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE);
        Log.i("TWQAPick","created actual caller="+calling+" action="+getIntent().getAction()+" kind="+variant+" emulator="+emulator);
        if(emulator&&"com.lumen.textworld.qafixture.INIT".equals(getIntent().getAction())&&calling==null){
            TextView ready=new TextView(this);ready.setText("QA fixture ready");setContentView(ready);
            Log.i("TWQAPick","companion explicitly activated");return;
        }

        final boolean sharing="com.lumen.textworld.qafixture.QA_SHARE".equals(getIntent().getAction())&&"external-qa".equals(variant);
        if(!emulator||!"com.lumen.textworld.next".equals(calling)||
           (!ACT.equals(getIntent().getAction())&&!sharing)||!("native-qa".equals(variant)||"external-qa".equals(variant))){
            Log.w("TWQAPick","rejected unexpected caller/source");setResult(RESULT_CANCELED);finish();return;
        }
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);root.setPadding(22,22,22,22);
        TextView h=new TextView(this);h.setText("QA-only external document picker");root.addView(h);
        Button b=new Button(this);b.setText(sharing?"Share synthetic external JSON document":"Select synthetic "+variant+" document");root.addView(b);
        b.setOnClickListener(v->{
            Uri uri=DocumentsContract.buildDocumentUri("com.lumen.textworld.qafixture.documents",variant);
            if(sharing){
                Intent share=new Intent(Intent.ACTION_SEND).setClassName("com.lumen.textworld.next","com.lumen.textworld.SharedDocumentActivity")
                    .setType("application/json").putExtra(Intent.EXTRA_STREAM,uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                share.setClipData(ClipData.newRawUri("Synthetic QA share",uri));
                Log.i("TWQAPick","actual user clicked share with single granted JSON URI");startActivity(share);finish();return;
            }
            Intent result=new Intent().setDataAndType(uri,"application/json").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            result.setClipData(ClipData.newUri(getContentResolver(),"Synthetic QA document",uri));
            // ActivityManager actually grants this content URI to the calling
            // application as it delivers the result across the package boundary.
            Log.i("TWQAPick","actual fixture selection returns content URI with read grant");setResult(RESULT_OK,result);finish();
        });
        setContentView(root);
    }
}
