package com.lumen.textworld;
import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import android.os.Looper;
import android.database.sqlite.SQLiteDatabase;
import java.io.File;
import java.util.ArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONObject;
import static com.lumen.textworld.MainActivity.obj;

/** Real CPython/JNI request-local callback + cancellation on a disposable emulator.
 * Rule world only, never sends a network request and never accesses a credential. */
public final class StreamBridgeInstrumentation extends Instrumentation {
    private boolean allowed;
    @Override public void onCreate(Bundle args){
        super.onCreate(args);allowed=args!=null&&"true".equals(args.getString("disposable_emulator"));start();
    }
    private static void need(boolean ok){if(!ok)throw new IllegalStateException("stream bridge assertion");}
    @Override public void onStart(){
        Bundle result=new Bundle();int status=Activity.RESULT_CANCELED;
        try{
            need(allowed);Context c=getTargetContext().getApplicationContext();
            JSONObject p=PythonBridge.invoke(c,obj("op","preview","source","Synthetic JNI event acceptance","config",obj("family","都市日常","subgenre","职场人生","seed",7,"character",obj("name","林一","identity","学徒"))));
            CountDownLatch created=new CountDownLatch(1);AtomicBoolean mainThread=new AtomicBoolean(true);
            PythonBridge.StreamSession opening=new PythonBridge.StreamSession(e->{
                if(Looper.myLooper()!=Looper.getMainLooper())mainThread.set(false);
                if("world_created".equals(e.optString("stage")))created.countDown();
            });
            JSONObject w=PythonBridge.invoke(c,obj("op","create","token",p.getString("token"),"mode","ultra"),opening);
            need(created.await(5,TimeUnit.SECONDS));opening.close();need(mainThread.get());
            String id=w.getString("id");
            JSONObject before=PythonBridge.invoke(c,obj("op","read","id",id));int rev=before.getInt("revision");
            PythonBridge.StreamSession stop=new PythonBridge.StreamSession(e->{});
            stop.cancel();boolean failed=false;
            try{PythonBridge.invoke(c,obj("op","act","id",id,"revision",rev,"intent","等待"),stop);}catch(java.io.IOException expected){failed=true;}
            stop.close();need(failed);
            need(PythonBridge.invoke(c,obj("op","read","id",id)).getInt("revision")==rev);
            // Real mobile settings stay outside the ledger and survive reread.
            JSONObject pref=PythonBridge.invoke(c,obj("op","set_episode_settings","settings",obj("style","轻松日常","dialogue","丰富","detail","简洁","pace","慢节奏","psychology","关闭","length","中")));
            need("轻松日常".equals(pref.getString("style")));
            need("丰富".equals(PythonBridge.invoke(c,obj("op","episode_settings")).getString("dialogue")));
            need(PythonBridge.invoke(c,obj("op","read","id",id)).getInt("revision")==rev);
            CountDownLatch settled=new CountDownLatch(1);AtomicInteger eventRev=new AtomicInteger(-1);
            PythonBridge.StreamSession live=new PythonBridge.StreamSession(e->{
                if(Looper.myLooper()!=Looper.getMainLooper())mainThread.set(false);
                if("committed".equals(e.optString("stage"))){eventRev.set(e.optInt("revision"));settled.countDown();}
            });
            String choice="";org.json.JSONArray actions=before.getJSONArray("actions");
            for(int i=0;i<actions.length();i++){
                JSONObject row=actions.getJSONObject(i);JSONObject action=row.getJSONObject("action");
                if("move".equals(action.optString("kind"))&&"campus".equals(action.optString("destination"))){choice=row.getString("id");break;}
            }
            need(!choice.isEmpty());
            JSONObject after=PythonBridge.invoke(c,obj("op","act","id",id,"revision",rev,"scene_choice_id",choice,"display_words","Synthetic confirmed bubble"),live);
            need(settled.await(5,TimeUnit.SECONDS));
            for(int i=0;i<50&&eventRev.get()!=after.getInt("revision");i++)Thread.sleep(100);
            live.close();
            need(mainThread.get()&&eventRev.get()==after.getInt("revision")&&eventRev.get()>rev);
            need(after.getJSONObject("advance").getInt("batches")>=2&&"arrived".equals(after.getJSONObject("advance").getString("stop_reason")));
            need(after.getInt("chapter_after")==rev&&after.getInt("chapter_through")==after.getInt("revision"));
            need(after.getString("chapter_source").matches("[a-f0-9]{64}"));
            need(after.getInt("worldtime")>before.getInt("worldtime"));
            JSONObject reload=PythonBridge.invoke(c,obj("op","read","id",id));need("Synthetic confirmed bubble".equals(reload.optString("submission")));
            need(reload.getJSONObject("usage").getInt("calls")==0);
            need(reload.getInt("chapter_through")==after.getInt("chapter_through")&&reload.getInt("chapter_after")==rev);
            // Actual Android SQLite v2 → v4 migration; this is the isolated
            // emulator's synthetic world. Prior prose is intact, and only
            // the new settled revision receives its genuine card snapshot.
            File transcript=c.getDatabasePath("story-transcript.db");need(!transcript.exists());need(transcript.getParentFile().isDirectory()||transcript.getParentFile().mkdirs());
            SQLiteDatabase old=SQLiteDatabase.openOrCreateDatabase(transcript,null);
            old.execSQL("CREATE TABLE turns(world TEXT NOT NULL,rev INTEGER NOT NULL,player TEXT,prose TEXT,clock INTEGER,outcome TEXT,editorial TEXT DEFAULT '',PRIMARY KEY(world,rev))");
            old.execSQL("INSERT INTO turns(world,rev,player,prose,clock,outcome,editorial) VALUES(?,?,?,?,?,?,?)",new Object[]{id,rev,"Synthetic old turn","Synthetic old prose",before.getInt("worldtime"),"",""});
            old.setVersion(2);old.close();
            JSONObject card=reload.getJSONObject("display_cards");need(card.getInt("revision")==reload.getInt("revision"));
            StoryFlow.LogBook book=new StoryFlow.LogBook(c);
            book.record(id,obj("revision",reload.getInt("revision"),"worldtime",reload.getInt("worldtime"),"player","Synthetic confirmed bubble","text",reload.optString("text"),"display_cards",card,"chapter_through",reload.getInt("chapter_through"),"chapter_card_refs",reload.getJSONArray("chapter_card_refs")));
            book.close();book=new StoryFlow.LogBook(c);
            ArrayList<JSONObject> history=book.read(id,reload.getInt("revision"));
            need(history.size()==2&&!history.get(0).has("display_cards")&&"Synthetic old prose".equals(history.get(0).getString("text")));
            JSONObject restored=history.get(1).getJSONObject("display_cards");
            need(WorldDetailCard.parseCatalogue(restored,"a",reload.getInt("revision")).size()==WorldDetailCard.parseCatalogue(card,"a",reload.getInt("revision")).size());
            need(book.getReadableDatabase().getVersion()==4);
            need(history.get(1).getInt("chapter_through")==reload.getInt("chapter_through"));
            need(history.get(1).getJSONArray("chapter_card_refs").toString().equals(reload.getJSONArray("chapter_card_refs").toString()));
            book.close();
            // Independently create the actual v3 native schema using this
            // test world's genuine typed cards. Opening it through LogBook
            // migrates to v4 without modifying the older prose or snapshots.
            need(c.deleteDatabase("story-transcript.db"));
            SQLiteDatabase old3=SQLiteDatabase.openOrCreateDatabase(transcript,null);
            old3.execSQL("CREATE TABLE turns(world TEXT NOT NULL,rev INTEGER NOT NULL,player TEXT,prose TEXT,clock INTEGER,outcome TEXT,editorial TEXT DEFAULT '',cards TEXT DEFAULT '',PRIMARY KEY(world,rev))");
            old3.execSQL("INSERT INTO turns(world,rev,player,prose,clock,outcome,editorial,cards) VALUES(?,?,?,?,?,?,?,?)",
                new Object[]{id,reload.getInt("revision"),"Synthetic v3 turn","Synthetic v3 actual cards",reload.getInt("worldtime"),"","",CardHistory.encode(card,id,reload.getInt("revision"))});
            old3.setVersion(3);old3.close();book=new StoryFlow.LogBook(c);
            ArrayList<JSONObject> old3rows=book.read(id,reload.getInt("revision"));
            need(book.getReadableDatabase().getVersion()==4&&old3rows.size()==1&&"Synthetic v3 actual cards".equals(old3rows.get(0).getString("text")));
            need(WorldDetailCard.parseCatalogue(old3rows.get(0).getJSONObject("display_cards"),"a",reload.getInt("revision")).size()==WorldDetailCard.parseCatalogue(card,"a",reload.getInt("revision")).size());
            need(!old3rows.get(0).has("chapter_card_refs"));book.close();
            PythonBridge.invoke(c,obj("op","world_archive","id",id,"confirmed",true));
            result.putString("stream","PASS: actual JNI callbacks on main thread, pre-cancel unchanged world, real committed revision, persistent bubble, actual multi-batch chapter, reading preferences, Android v2/v3→v4 history migration and actual cards. Offline synthetic only.");
            status=Activity.RESULT_OK;
        }catch(Exception|LinkageError e){result.putString("stream","Stream bridge device assertions failed; no provider involved.");}
        finish(status,result);
    }
}
