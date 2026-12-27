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

/** QA-only, explicit external picker control. The app receives a real framework
 * result plus actual provider grant, not an injected onActivityResult callback.
 * This is not the Android Downloads picker and contains only synthetic fixtures. */
public final class QaFixturePickerActivity extends Activity {
    public static final String ACT="com.lumen.textworld.next.keystoretest.QA_PICK";
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        String calling=getCallingPackage();
        String variant=getIntent().getStringExtra("variant");
        boolean emulator="ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE);
        if(!emulator||!"com.lumen.textworld.next".equals(calling)||
           !ACT.equals(getIntent().getAction())||!("native-qa".equals(variant)||"external-qa".equals(variant))){
            setResult(RESULT_CANCELED);finish();return;
        }
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);root.setPadding(22,22,22,22);
        TextView h=new TextView(this);h.setText("QA-only external document picker");root.addView(h);
        Button b=new Button(this);b.setText("Select synthetic "+variant+" document");root.addView(b);
        b.setOnClickListener(v->{
            Uri uri=DocumentsContract.buildDocumentUri("com.lumen.textworld.next.keystoretest.qa.documents",variant);
            Intent result=new Intent().setDataAndType(uri,"application/json").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            result.setClipData(ClipData.newUri(getContentResolver(),"Synthetic QA document",uri));
            // ActivityManager actually grants this content URI to the calling
            // application as it delivers the result across the package boundary.
            setResult(RESULT_OK,result);finish();
        });
        setContentView(root);
    }
}
