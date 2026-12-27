package com.lumen.textworld;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;
import org.json.JSONObject;
import java.io.File;
import java.io.IOException;

/**
 * User-started, same-process foreground dataSync service. Android can still kill
 * or force-stop the process; verified private chunks are then rechecked on the
 * next explicit retry. No background boot scheduling or auto-installation.
 */
public final class UpdateDownloadService extends Service {
    public static final String IDLE="idle", QUEUED="queued", DOWNLOADING="downloading",
            VERIFYING="verifying", COMPLETE="complete", CANCELLED="cancelled",
            FAILED="failed", INTERRUPTED="interrupted";
    private static final String PREFS="tw_public_update_v1";
    private static final String ACTION_START="com.lumen.textworld.UPDATE_START";
    private static final String ACTION_CANCEL="com.lumen.textworld.UPDATE_CANCEL";
    private static final String PROGRESS_CHANNEL="tw-update-progress";
    private static final String DONE_CHANNEL="tw-update-result";
    private static final int FOREGROUND_ID=7412,DONE_ID=7413;
    private static final Object LOCK=new Object();

    private static Status current;
    private static Job job;
    private static long lastPersist;
    private final Handler main=new Handler(Looper.getMainLooper());
    private Job owned;
    private boolean destroyed;

    public static final class Status {
        public final String phase,message;
        public final long downloaded,total,verified;
        public final int versionCode;

        Status(String p,long d,long t,long v,int version,String msg) {
            phase=p; total=Math.max(0,t);
            downloaded=Math.max(0,Math.min(d,total));
            verified=Math.max(0,Math.min(v,downloaded));
            versionCode=version;message=msg==null?"":msg;
        }

        public boolean active() {
            return QUEUED.equals(phase)||DOWNLOADING.equals(phase)||VERIFYING.equals(phase);
        }

        public int percent() { return total>0?(int)(100L*downloaded/total):0; }
    }

    private static final class Job {
        final JSONObject release;
        final GithubUpdate.CancelToken token=new GithubUpdate.CancelToken();
        volatile boolean userCancelled,stopped;
        boolean workerStarted;
        Job(JSONObject r) { release=r; }
    }

    private static Status idle() { return new Status(IDLE,0,0,0,0,"尚未下载更新"); }

    private static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences(PREFS,Context.MODE_PRIVATE);
    }

    /** No network or model calls here. */
    public static Status status(Context c) {
        synchronized(LOCK) {
            if(current==null) {
                SharedPreferences p=prefs(c);
                String phase=p.getString("phase",IDLE);
                if(!QUEUED.equals(phase)&&!DOWNLOADING.equals(phase)&&!VERIFYING.equals(phase)&&
                        !COMPLETE.equals(phase)&&!CANCELLED.equals(phase)&&!FAILED.equals(phase)&&!INTERRUPTED.equals(phase))
                    current=idle();
                else current=new Status(phase,p.getLong("downloaded",0),p.getLong("total",0),
                        p.getLong("verified",0),p.getInt("versionCode",0),p.getString("message",""));
                if(current.active()&&job==null) {
                    // Android did not keep the previous service/process alive.
                    current=new Status(INTERRUPTED,current.verified,current.total,current.verified,current.versionCode,
                            "下载进程已中断。重试时会重新校验并复用仍在的完整分块。");
                    save(c,null,current);
                }
            }
            if(job==null&&current.versionCode>0&&current.versionCode<=GithubUpdate.installedVersion(c)) {
                current=idle();
                save(c,null,current);
            }
            if(job==null&&COMPLETE.equals(current.phase)) {
                File f=GithubUpdate.finalApk(c);
                if(!f.isFile()||f.length()!=current.total) {
                    current=new Status(INTERRUPTED,0,current.total,0,current.versionCode,
                            "已验证安装包缓存不再完整，请重试恢复。");
                    save(c,null,current);
                }
            }
            return current;
        }
    }

    private static boolean save(Context c,JSONObject release,Status state) {
        SharedPreferences.Editor editor=prefs(c).edit()
                .putString("phase",state.phase).putLong("downloaded",state.downloaded)
                .putLong("total",state.total).putLong("verified",state.verified)
                .putInt("versionCode",state.versionCode).putString("message",state.message);
        if(release!=null) editor.putString("release",release.toString());
        if(IDLE.equals(state.phase)) editor.remove("release");
        return editor.commit();
    }

    private static JSONObject storedRelease(Context c) throws Exception {
        String raw=prefs(c).getString("release","");
        if(raw==null||raw.isEmpty()||raw.length()>GithubUpdate.MANIFEST_CAP) throw new IOException("没有待重试的发布清单");
        JSONObject release=new JSONObject(raw);
        GithubUpdate.validate(release);
        return release;
    }

    /**
     * Must be invoked from a visible Activity after the user explicitly taps
     * download. Returns false if a job is already running or being cancelled.
     */
    public static boolean start(Context c,JSONObject manifest) throws Exception {
        GithubUpdate.validate(manifest);
        JSONObject release=new JSONObject(manifest.toString());
        Context app=c.getApplicationContext();
        synchronized(LOCK) {
            status(app);
            if(job!=null) return false;
            if(release.getInt("versionCode")<=GithubUpdate.installedVersion(app))
                throw new IOException("当前已是最新版本");
            Job next=new Job(release);
            Status queued=new Status(QUEUED,0,release.getLong("size"),0,release.getInt("versionCode"),"正在启动更新下载");
            if(!save(app,release,queued)) throw new IOException("无法保存下载状态，请检查本机存储");
            current=queued; job=next;lastPersist=SystemClock.elapsedRealtime();
            try {
                app.startForegroundService(new Intent(app,UpdateDownloadService.class).setAction(ACTION_START));
                return true;
            } catch(RuntimeException e) {
                job=null;
                current=new Status(FAILED,0,queued.total,0,queued.versionCode,
                        "无法启动前台下载服务，请返回应用设置页后重试。");
                save(app,release,current);
                throw new IOException(current.message);
            }
        }
    }

    /** Explicit retries retain only verified slices for the same release fingerprint. */
    public static boolean retry(Context c) throws Exception {
        synchronized(LOCK) {
            Status s=status(c);
            if(job!=null) return false;
            if(!FAILED.equals(s.phase)&&!CANCELLED.equals(s.phase)&&!INTERRUPTED.equals(s.phase))
                throw new IOException("当前没有中断或失败的更新");
            return start(c,storedRelease(c));
        }
    }

    /** The network stream is interrupted off the main thread. No parallel retry until it exits. */
    public static boolean cancel(Context c) {
        synchronized(LOCK) {
            if(job==null) return false;
            job.userCancelled=true;
            job.token.cancel();
            Status s=current;
            current=new Status(s.phase,s.downloaded,s.total,s.verified,s.versionCode,"正在取消，保留已验证分块");
            save(c,null,current);
            return true;
        }
    }

    /** Installer is user-confirmed, and only the persisted complete release is eligible. */
    static JSONObject completedRelease(Context c) throws Exception {
        synchronized(LOCK) {
            Status s=status(c);
            if(job!=null||!COMPLETE.equals(s.phase)) throw new IOException("请先完成并验证更新下载");
            JSONObject r=storedRelease(c);
            if(r.getInt("versionCode")!=s.versionCode||r.getLong("size")!=s.total)
                throw new IOException("已验证版本状态不一致，请重试");
            return r;
        }
    }

    public static boolean notificationsEnabled(Context c) {
        NotificationManager n=c.getSystemService(NotificationManager.class);
        return n!=null&&n.areNotificationsEnabled();
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public void onCreate() {
        super.onCreate();
        NotificationManager n=getSystemService(NotificationManager.class);
        if(n!=null) {
            NotificationChannel progress=new NotificationChannel(PROGRESS_CHANNEL,"应用更新进度",NotificationManager.IMPORTANCE_LOW);
            progress.setDescription("用户主动开始的 APK 下载和校验");
            NotificationChannel done=new NotificationChannel(DONE_CHANNEL,"应用更新结果",NotificationManager.IMPORTANCE_DEFAULT);
            done.setDescription("更新下载完成或失败");
            n.createNotificationChannel(progress);
            n.createNotificationChannel(done);
        }
    }

    @Override public int onStartCommand(Intent intent,int flags,int startId) {
        String action=intent==null?null:intent.getAction();
        if(ACTION_CANCEL.equals(action)) {
            if(!cancel(this)) stopSelf(startId);
            return START_NOT_STICKY;
        }
        final Job running;
        synchronized(LOCK) {
            running=job;
            if(running!=null&&running.workerStarted) return START_NOT_STICKY;
            // Respond to a delivered startForegroundService request within the
            // system deadline, even if the process was previously killed.
            try {
                Status s=status(this);
                startForeground(FOREGROUND_ID,notification(s,true),ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
                NotificationManager manager=getSystemService(NotificationManager.class);
                if(manager!=null) manager.cancel(DONE_ID);
            } catch(RuntimeException e) {
                if(running!=null) {
                    current=new Status(FAILED,0,current.total,0,current.versionCode,"系统无法启动更新前台服务");
                    save(this,null,current);
                    job=null;
                }
                stopSelf(startId);
                return START_NOT_STICKY;
            }
            if(running==null||!ACTION_START.equals(action)) {
                stopForeground(STOP_FOREGROUND_REMOVE);
                stopSelf(startId);
                return START_NOT_STICKY;
            }
            owned=running;
            running.workerStarted=true;
        }
        Thread worker=new Thread(()->work(running,startId),"tw-update-download");
        worker.start();
        return START_NOT_STICKY;
    }

    private void progress(Job running,String phase,long downloaded,long total,long verified,String message) {
        boolean notify=false;
        Status next;
        synchronized(LOCK) {
            if(job!=running||running.stopped) return;
            Status before=current;
            next=new Status(phase,downloaded,total,verified,before.versionCode,
                    running.userCancelled?"正在取消，保留已验证分块":message);
            current=next;
            long now=SystemClock.elapsedRealtime();
            notify=!before.phase.equals(next.phase)||next.verified!=before.verified||now-lastPersist>=600;
            if(notify) {
                if(!save(this,null,next)) throw new IllegalStateException("下载状态无法保存，请检查本机存储");
                lastPersist=now;
            }
        }
        if(notify) sendNotification(FOREGROUND_ID,notification(next,true));
    }

    private void work(Job running,int startId) {
        String phase=COMPLETE, detail="APK 哈希、包名、版本和签名已校验。返回应用，手动打开系统安装器。";
        try {
            running.token.check();
            GithubUpdate.download(this,running.release,running.token,
                    (p,d,t,v,m)->progress(running,p,d,t,v,m));
            running.token.check();
        } catch(Exception e) {
            if(running.userCancelled) {
                phase=CANCELLED;
                detail="下载已取消，已验证分块可在重试时复用";
            } else if(running.stopped||running.token.isCancelled()) {
                phase=INTERRUPTED;
                detail="前台服务已中断，返回应用后可以重试";
            } else {
                phase=FAILED;
                String m=e.getMessage();
                if(m==null||m.trim().isEmpty()) m="网络或本机存储异常";
                detail=m.substring(0,Math.min(m.length(),160))+"。可以重试。";
            }
        }
        final String result=phase, text=detail;
        main.post(()->finish(running,startId,result,text));
    }

    private void finish(Job running,int startId,String phase,String text) {
        Status done;
        synchronized(LOCK) {
            if(job!=running) return;
            Status before=current;
            if(running.userCancelled) {
                phase=CANCELLED;text="下载已取消，已验证分块可在重试时复用";
            } else if(running.stopped&&COMPLETE.equals(phase)) {
                phase=INTERRUPTED;text="前台服务已中断，请返回应用后重试";
            }
            long kept=COMPLETE.equals(phase)?before.total:before.verified;
            done=new Status(phase,kept,before.total,kept,before.versionCode,text);
            if(!save(this,null,done)) {
                done=new Status(FAILED,0,before.total,0,before.versionCode,"下载状态无法保存，请检查本机存储");
            }
            current=done;
            // Stop foreground before releasing the job lease, so a fast UI tap
            // cannot accidentally tear down the notification of the next job.
            if(!destroyed) {
                stopForeground(STOP_FOREGROUND_REMOVE);
                stopSelfResult(startId);
            }
            job=null;
            owned=null;
        }
        if(!CANCELLED.equals(done.phase)) sendNotification(DONE_ID,notification(done,false));
    }

    @Override public void onDestroy() {
        destroyed=true;
        synchronized(LOCK) {
            if(owned!=null&&job==owned) {
                owned.stopped=true;
                owned.token.cancel();
                Status s=current;
                current=new Status(INTERRUPTED,s.verified,s.total,s.verified,s.versionCode,
                        "更新服务已中断，请返回应用后重试");
                save(this,null,current);
            }
        }
        super.onDestroy();
    }

    private Notification notification(Status s,boolean ongoing) {
        Intent open=new Intent(this,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent launch=PendingIntent.getActivity(this,101,open,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
        String amount=s.total>0?bytes(s.downloaded)+" / "+bytes(s.total)+" · "+s.percent()+"%":"";
        Notification.Builder b=new Notification.Builder(this,ongoing?PROGRESS_CHANNEL:DONE_CHANNEL)
                .setSmallIcon(ongoing?android.R.drawable.stat_sys_download:android.R.drawable.stat_sys_download_done)
                .setContentTitle(ongoing?"文字世界 · 应用更新":COMPLETE.equals(s.phase)?"文字世界 · 新版本下载完成":"文字世界 · 更新未完成")
                .setContentText(ongoing?s.message+" "+amount:s.message)
                .setStyle(new Notification.BigTextStyle().bigText(s.message+(amount.isEmpty()?"":"\n"+amount)))
                .setContentIntent(launch).setOnlyAlertOnce(true).setOngoing(ongoing).setAutoCancel(!ongoing);
        if(ongoing) {
            if(Build.VERSION.SDK_INT>=31) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE);
            b.setProgress(100,s.percent(),s.total==0);
            PendingIntent cancel=PendingIntent.getService(this,102,
                    new Intent(this,UpdateDownloadService.class).setAction(ACTION_CANCEL),
                    PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
            b.addAction(new Notification.Action.Builder(android.graphics.drawable.Icon.createWithResource(this,android.R.drawable.ic_menu_close_clear_cancel),"取消",cancel).build());
        }
        return b.build();
    }

    private void sendNotification(int id,Notification n) {
        try {
            NotificationManager manager=getSystemService(NotificationManager.class);
            if(manager!=null) manager.notify(id,n);
        } catch(SecurityException ignored) {
            // POST_NOTIFICATIONS denial does not prevent an FGS from running;
            // Android may show it only in its running-apps/task-manager surface.
            // The in-app persisted status remains queryable.
        }
    }

    static String bytes(long n) {
        if(n<1024) return n+" B";
        return String.format(java.util.Locale.CHINA,"%.2f MiB",n/1048576.0);
    }
}
