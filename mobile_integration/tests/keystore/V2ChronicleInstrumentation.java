package com.lumen.textworld;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.Base64;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ImageButton;
import android.widget.TextView;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;
import org.json.JSONObject;

import static com.lumen.textworld.MainActivity.obj;

/** Test APK only. Install four 24-turn and one 31-turn synthetic histories via
 * the real mobile dispatcher, inspect actual views and leave the log intact. */
public final class V2ChronicleInstrumentation extends Instrumentation {
    private boolean allowed;
    private String phase="boot";
    private MainActivity activity;
    private interface Check { boolean ok() throws Exception; }

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        allowed=args!=null && "true".equals(args.getString("disposable_emulator"))
                && ("ranchu".equals(Build.HARDWARE)||"goldfish".equals(Build.HARDWARE));
        start();
    }

    private static void need(boolean ok,String why) {
        if(!ok)throw new IllegalStateException(why);
    }

    private boolean ui(Check check)throws Exception {
        boolean[] result={false};Exception[] failure={null};
        runOnMainSync(()->{try{result[0]=check.ok();}catch(Exception e){failure[0]=e;}});
        if(failure[0]!=null)throw failure[0];
        return result[0];
    }

    private void await(Check check,String why)throws Exception {
        for(int attempt=0;attempt<300;attempt++){
            if(ui(check))return;
            SystemClock.sleep(100);
        }
        throw new IllegalStateException(why);
    }

    private JSONObject invoke(JSONObject request)throws Exception {
        return PythonBridge.invoke(getTargetContext(),request);
    }

    private String asset(String name)throws Exception {
        try(InputStream input=getContext().getAssets().open("qa-v2-"+name+".json");
            ByteArrayOutputStream data=new ByteArrayOutputStream()){
            byte[] buffer=new byte[16384];int count;
            while((count=input.read(buffer))!=-1)data.write(buffer,0,count);
            return new String(data.toByteArray(),StandardCharsets.UTF_8);
        }
    }

    private static View find(View root,String label){
        if(root==null||!root.isShown())return null;
        if(root instanceof TextView&&((TextView)root).getText().toString().contains(label))return root;
        if(root instanceof ViewGroup){
            ViewGroup group=(ViewGroup)root;
            for(int i=0;i<group.getChildCount();i++){
                View child=find(group.getChildAt(i),label);
                if(child!=null)return child;
            }
        }
        return null;
    }

    private static View actionRow(View root,String label){
        if(root==null||!root.isShown())return null;
        CharSequence description=root.getContentDescription();
        if(root.isClickable()&&description!=null&&description.toString().contains("，"+label+"，"))return root;
        if(root instanceof ViewGroup){
            ViewGroup group=(ViewGroup)root;
            for(int i=0;i<group.getChildCount();i++){
                View child=actionRow(group.getChildAt(i),label);
                if(child!=null)return child;
            }
        }
        return null;
    }

    private boolean show(String label){return show(find(activity.root,label));}
    private boolean show(View item){
        if(item==null||item.getWidth()==0)return false;
        item.requestRectangleOnScreen(new Rect(0,0,item.getWidth(),item.getHeight()),true);
        Rect visible=new Rect();
        return item.getGlobalVisibleRect(visible)&&visible.height()>0&&visible.width()>0;
    }

    private void click(String label)throws Exception {
        await(()->show(label),"not visible: "+label);
        need(ui(()->{
            View item=find(activity.root,label);
            while(item!=null&&!item.isClickable())
                item=item.getParent() instanceof View?(View)item.getParent():null;
            return item!=null&&item.isEnabled()&&item.performClick();
        }),"not clickable: "+label);
    }

    private void tab(int index,String page)throws Exception {
        need(ui(()->activity.nav.getChildAt(index).performClick()),"navigation click failed");
        await(()->!activity.busy&&page.equals(activity.page)&&activity.nav.getChildAt(index).isSelected(),
              "navigation did not activate "+page);
    }

    private void capture(String name,Bundle report) {
        // Disposable worlds only. API 30 can capture in-app yet hide the app's
        // external directory from adb. Use the instrumentation result channel.
        waitForIdleSync();
        Bitmap image=getUiAutomation().takeScreenshot();
        need(image!=null,"missing screenshot "+name);
        try{
            ByteArrayOutputStream png=new ByteArrayOutputStream();
            need(image.compress(Bitmap.CompressFormat.PNG,100,png),"invalid screenshot "+name);
            byte[] data=png.toByteArray();
            final int size=12*1024;
            for(int offset=0;offset<data.length;offset+=size){
                Bundle part=new Bundle();
                String payload=Base64.encodeToString(data,offset,Math.min(size,data.length-offset),Base64.NO_WRAP);
                part.putString("tw_chronicle_png",name+":"+offset+":"+payload);
                sendStatus(2,part);
            }
            report.putString(name+"_screenshot","captured");
        }finally{image.recycle();}
    }

    private String[] openReader(String id,boolean system)throws Exception {
        runOnMainSync(()->activity.open(id));
        await(()->!activity.busy&&"reader".equals(activity.page)&&id.equals(activity.current)
                &&activity.nav.isShown()&&activity.nav.getHeight()>0,"reader not ready");
        String[] labels=system?new String[]{"剧情互动","系统","世界意识"}:new String[]{"剧情互动","世界意识"};
        need(ui(()->{
            if(activity.nav.getChildCount()!=labels.length)return false;
            for(int i=0;i<labels.length;i++){
                View item=activity.nav.getChildAt(i);
                if(!(item instanceof ImageButton)||!labels[i].contentEquals(item.getContentDescription())
                    ||item.getHeight()<activity.dp(48)||item.getWidth()<activity.dp(48)
                    ||((ImageButton)item).getDrawable()==null||!item.isClickable())return false;
            }
            return true;
        }),"icon count, label or tap area");
        return labels;
    }

    private void inspectInitiative(Bundle report)throws Exception {
        phase="pause_restore";
        String pause=asset("pause");
        String waiting=invoke(obj("op","backup_import","content",pause)).getString("id");
        JSONObject stopped=invoke(obj("op","read","id",waiting));
        need(stopped.getInt("revision")==5&&stopped.getString("text").contains("街角就传来了脚步声")
                &&pause.equals(invoke(obj("op","backup_export","id",waiting)).getString("content")),
             "early wake, resident or interrupted wait changed on replay");

        phase="initiative_restore";
        String archive=asset("initiative");
        String id=invoke(obj("op","backup_import","content",archive)).getString("id");
        JSONObject old=invoke(obj("op","read","id",id));
        int rev=old.getInt("revision");
        String last="这回可算安静了";
        need("legacy".equals(old.getString("narrative_mode"))&&rev==25&&old.getString("text").contains(last)
                &&!old.getJSONObject("panel").getBoolean("system_enabled"),"initiative restore mismatch");
        JSONArray earlier=invoke(obj("op","history","id",id,"end",15)).getJSONArray("lines");
        need(earlier.length()==10&&earlier.getString(9).contains("你刚才读到哪儿了"),"lost unsolicited remark");
        JSONObject read=invoke(obj("op","narrative_mode","id",id,"revision",rev,"mode","native"));
        need(read.getInt("revision")==rev&&read.getBoolean("scene_focus")
                &&read.getInt("suggested_count")==0&&read.getJSONArray("actions").length()>0,
             "ordinary activity lost the catalogue or forced a decision");
        phase="initiative_reader";
        openReader(id,false);
        await(()->show(last)&&show("全部行动"),"ordinary activity not rendered");
        need(ui(()->find(activity.root,"多选")==null),"spurious choices during ordinary activity");
        capture("initiative",report);
        phase="initiative_navigation";
        tab(1,"advisor");
        tab(0,"reader");
        await(()->show(last),"lost unsolicited remark after navigation");
        need(archive.equals(invoke(obj("op","backup_export","id",id)).getString("content")),
             "initiative replay changed after navigation");
        report.putString("initiative_replay_and_icons","true");
    }

    private void inspectDialogue(Bundle report)throws Exception {
        phase="dialogue_restore";
        String archive=asset("dialogue");
        String id=invoke(obj("op","backup_import","content",archive)).getString("id");
        JSONObject old=invoke(obj("op","read","id",id));
        int rev=old.getInt("revision");
        String last="要是没看见，就在门边等我";
        String body="「折角的纸鹤别在哪边？」\n\n许宁说：「左边袖口。」她把半截铅笔夹进本子里。「"+last+"。」";
        need("legacy".equals(old.getString("narrative_mode"))&&rev==25&&body.equals(old.getString("text")),
             "dialogue restore or text mismatch");
        need(!old.getJSONObject("panel").getBoolean("system_enabled"),"unexpected system");
        JSONArray early=invoke(obj("op","history","id",id,"end",3)).getJSONArray("lines");
        JSONArray latest=invoke(obj("op","history","id",id,"end",rev)).getJSONArray("lines");
        need(early.length()==2&&early.getString(0).contains("看那只折角的纸鹤")
                &&early.getString(0).contains("有人把它别在左边袖口")&&early.getString(1).contains("明天几点？")
                &&latest.length()==10&&body.equals(latest.getString(9)),"lost separated quotes or follow-up");
        JSONObject read=invoke(obj("op","narrative_mode","id",id,"revision",rev,"mode","native"));
        need(read.getInt("revision")==rev&&read.getBoolean("scene_focus")
                &&read.getInt("suggested_count")==0&&read.getJSONArray("actions").length()>0,
             "dialogue should leave the choice catalogue available but closed");
        phase="dialogue_reader";
        openReader(id,false);
        await(()->show("左边袖口")&&show("半截铅笔")&&show(last),"missing either reply or intervening gesture");
        await(()->show("全部行动"),"dialogue action catalogue missing");
        need(ui(()->find(activity.root,"多选")==null),"ordinary follow-up opened a decision list");
        capture("dialogue",report);
        phase="dialogue_navigation";
        tab(1,"advisor");
        tab(0,"reader");
        await(()->show(last),"lost reply after switching tabs");
        need(archive.equals(invoke(obj("op","backup_export","id",id)).getString("content")),
             "dialogue history changed on navigation");
        report.putString("dialogue_replay_and_icons","true");
    }

    private void inspect(String name,boolean system,Bundle report)throws Exception {
        phase=name+"_restore";
        String archive=asset(name);
        String id=invoke(obj("op","backup_import","content",archive)).getString("id");
        JSONObject old=invoke(obj("op","read","id",id));
        need("legacy".equals(old.getString("narrative_mode")),"restore enabled network mode");
        int rev=old.getInt("revision");
        boolean reunion="reunion".equals(name);
        boolean fork="decisions".equals(name);
        String last=fork?"前排有人站了起来":reunion?"换过接头，没再漏了":"痕迹到门口就断了";
        String choice=fork?"查看银幕闪烁":reunion?"去天台":"查看地面划痕";
        need(rev==(reunion?32:25)&&old.getString("text").contains(last),"incorrect restored text");
        JSONArray history=invoke(obj("op","history","id",id,"end",rev)).getJSONArray("lines");
        need(history.length()==10&&old.getString("text").equals(history.getString(9)),"history mismatch");
        if(reunion){
            JSONArray early=invoke(obj("op","history","id",id,"end",3)).getJSONArray("lines");
            need(early.length()==2&&early.getString(1).contains("两短一长，打在铃上"),"lost original answer");
            need(history.getString(4).contains("两短一长。你来敲吧"),"missing reunion after restore");
        }
        need(old.getJSONObject("panel").getBoolean("system_enabled")==system,"system mismatch");
        JSONObject nativeRead=invoke(obj("op","narrative_mode","id",id,"revision",rev,"mode","native"));
        need(nativeRead.getInt("revision")==rev,"mode switch added an event");
        boolean real=false;
        JSONArray options=nativeRead.getJSONArray("actions");
        for(int index=0;index<options.length();index++){
            JSONObject item=options.getJSONObject(index);
            if(reunion)need(!"查看漏水声".equals(item.optString("label")),"closed incident still selectable");
            if(!choice.equals(item.optString("label")))continue;
            JSONArray step=item.getJSONArray("local_step");
            real=step.length()==2&&(reunion?"visit":"inspect").equals(step.getString(0))
                 &&(fork?"银幕闪烁":reunion?"天台":"地面划痕").equals(step.getString(1))
                 &&item.getString("id").length()==20;
        }
        need(real,"missing bound local action");
        phase=name+"_reader";
        String[] labels=openReader(id,system);
        await(()->show(last),"prose did not render");
        need(nativeRead.getBoolean("scene_focus")&&nativeRead.getInt("suggested_count")== (fork?3:0),
             "unexpected default decision count");
        if(fork){
            String[] directions={choice,"去放映台","去天台"};
            for(int i=0;i<directions.length;i++){
                JSONObject option=options.getJSONObject(i);
                String label=directions[i];
                need(label.equals(option.getString("label"))&&option.getString("id").length()==20
                        &&option.has("guard")&&option.getJSONArray("local_step").length()==2,"unbound choice");
                await(()->show(actionRow(activity.root,label)),"missing distinct route "+label);
            }
            need(ui(()->find(activity.root,"更多行动")!=null&&find(activity.root,"社区临时帮工")==null
                    &&find(activity.root,"收集材料")==null),"generic work displaced a decision");
        }else{
            await(()->show("全部行动"),"full action catalogue missing");
            need(ui(()->actionRow(activity.root,choice)==null&&find(activity.root,"多选")==null),
                 "ordinary reply opened a choice list");
            if(reunion)capture("quiet",report);
            click("全部行动");
            String first=options.getJSONObject(0).getString("label");
            // No helper scroll here. A tap must make the first action visible.
            await(()->{
                View row=actionRow(activity.root,first);Rect visible=new Rect();
                return row!=null&&row.getGlobalVisibleRect(visible)&&visible.height()>=activity.dp(32);
            },"expanded options below viewport");
        }
        await(()->show(actionRow(activity.root,choice)),"real scene option did not render");
        capture(name,report);
        phase=name+"_select";
        click("多选");
        await(()->show(actionRow(activity.root,choice)),"option disappeared after entering multi-select");
        need(ui(()->actionRow(activity.root,choice).performClick()),"action tap failed");
        await(()->show("已选 1 项"),"local selection was lost");
        click("清空");
        await(()->find(activity.root,"已选 1 项")==null,"selection was not cleared");
        phase=name+"_navigation";
        if(system){tab(1,"system");tab(0,"reader");}
        tab(labels.length-1,"advisor");
        tab(0,"reader");
        await(()->show(last),"lost prose after switching tabs");
        JSONObject read=invoke(obj("op","read","id",id));
        need(read.getInt("revision")==rev&&old.getString("text").equals(read.getString("text")),
             "selection or navigation advanced world");
        need(archive.equals(invoke(obj("op","backup_export","id",id)).getString("content")),
             "archive changed on replay or navigation");
        report.putString(name+"_replay_and_icons","true");
    }

    @Override public void onStart() {
        Bundle report=new Bundle();int code=Activity.RESULT_CANCELED;
        try{
            need(allowed,"disposable emulator required");
            Intent launch=new Intent(Intent.ACTION_MAIN)
                .setClassName(getTargetContext().getPackageName(),MainActivity.class.getName())
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
            activity=(MainActivity)startActivitySync(launch);
            await(()->!activity.busy&&!"boot".equals(activity.page),"application boot");
            need(ui(()->!activity.useApi),"offline QA required");
            long calls=invoke(obj("op","usage")).getLong("calls");
            inspect("cultivation",true,report);
            inspect("campus",false,report);
            inspect("reunion",false,report);
            inspect("decisions",false,report);
            inspectDialogue(report);
            inspectInitiative(report);
            need(invoke(obj("op","usage")).getLong("calls")==calls,"unexpected provider request");
            report.putString("no_online_or_state_change","true");
            code=Activity.RESULT_OK;
        }catch(Throwable failure){
            report.putString("phase",phase);
            report.putString("failure",failure.getClass().getSimpleName()+" "+failure.getMessage());
        }
        finish(code,report);
    }
}
