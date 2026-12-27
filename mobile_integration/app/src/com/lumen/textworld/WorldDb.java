package com.lumen.textworld;
import android.database.sqlite.*;import android.database.Cursor;import android.content.*;import org.json.*;
public final class WorldDb extends SQLiteOpenHelper implements Contracts.Repository,Contracts.Feedback{
 public WorldDb(Context c){super(c,"textworld.db",null,1);}
 @Override public void onCreate(SQLiteDatabase d){
 d.execSQL("CREATE TABLE worlds(id TEXT PRIMARY KEY, rev INTEGER NOT NULL, body TEXT NOT NULL, updated INTEGER NOT NULL)");
 d.execSQL("CREATE TABLE events(world TEXT NOT NULL, turn INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(world,turn), FOREIGN KEY(world) REFERENCES worlds(id))");
 d.execSQL("CREATE TABLE feedback(world TEXT,turn INTEGER,label TEXT,revision TEXT,created INTEGER)");
 }
 @Override public void onConfigure(SQLiteDatabase d){d.setForeignKeyConstraintsEnabled(true);}
 @Override public void onUpgrade(SQLiteDatabase d,int a,int b){throw new IllegalStateException("No migration for "+a+" -> "+b);}
 public JSONObject get(String id)throws Exception{try(Cursor c=getReadableDatabase().rawQuery("SELECT body FROM worlds WHERE id=?",new String[]{id})){if(!c.moveToFirst())throw new IllegalArgumentException("存档不存在");return new JSONObject(c.getString(0));}}
 public JSONArray list()throws Exception{JSONArray a=new JSONArray();try(Cursor c=getReadableDatabase().rawQuery("SELECT body FROM worlds ORDER BY updated DESC",null)){while(c.moveToNext())a.put(new JSONObject(c.getString(0)));}return a;}
 public JSONArray events(String id)throws Exception{JSONArray a=new JSONArray();try(Cursor c=getReadableDatabase().rawQuery("SELECT body FROM events WHERE world=? ORDER BY turn",new String[]{id})){while(c.moveToNext())a.put(new JSONObject(c.getString(0)));}return a;}
 public void insert(JSONObject w)throws Exception{ContentValues v=values(w);v.put("id",w.getString("id"));getWritableDatabase().insertOrThrow("worlds",null,v);}
 private ContentValues values(JSONObject w)throws Exception{ContentValues v=new ContentValues();v.put("body",w.toString());v.put("rev",w.getInt("revision"));v.put("updated",System.currentTimeMillis());return v;}
 public void commit(String id,int expected,JSONObject w,JSONObject e)throws Exception{if(w.getInt("revision")!=expected+1||e.getInt("revision")!=expected+1)throw new IllegalArgumentException("版本冲突");SQLiteDatabase d=getWritableDatabase();d.beginTransaction();try{if(d.update("worlds",values(w),"id=? AND rev=?",new String[]{id,""+expected})!=1)throw new IllegalStateException("旧回合或重复提交");ContentValues v=new ContentValues();v.put("world",id);v.put("turn",expected+1);v.put("body",e.toString());d.insertOrThrow("events",null,v);d.setTransactionSuccessful();}finally{d.endTransaction();}}
 public void record(String world,int turn,String label,String revision){ContentValues v=new ContentValues();v.put("world",world);v.put("turn",turn);v.put("label",label);v.put("revision",revision);v.put("created",System.currentTimeMillis());getWritableDatabase().insertOrThrow("feedback",null,v);}
}
