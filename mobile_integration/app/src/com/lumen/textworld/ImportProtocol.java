package com.lumen.textworld;

import org.json.JSONArray;
import org.json.JSONObject;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;

/** Testable import boundary: measured UTF-8 reading, actual preview/confirmation data and archive labels. */
final class ImportProtocol {
    static final int MAX_BYTES=16*1024*1024,MAX_ARCHIVE_PAGE=20;

    enum SourceMode {
        NATIVE("native_backup","原生存档备份","TextWorld 导出的 .twbackup.json"),
        JSON("external_json","外部 JSON 档案","可移植存档或受支持的外部结构化世界文件"),
        NATURAL("natural","自然语言文档","UTF-8 .txt / .md；未确认事实不会自动补造");
        final String wire,title,description;
        SourceMode(String wire,String title,String description){this.wire=wire;this.title=title;this.description=description;}
        boolean accepts(String detected){
            return this==NATIVE?"native".equals(detected):this==JSON?("portable".equals(detected)||"external".equals(detected)):"natural".equals(detected);
        }
    }

    interface Cancellation { boolean cancelled(); }
    interface ReadProgress { void received(long bytes,long knownTotal,boolean finished); }
    static final class ReadData {
        final String content,digest;final int bytes;
        ReadData(String content,String digest,int bytes){this.content=content;this.digest=digest;this.bytes=bytes;}
    }
    static final class Cancelled extends InterruptedIOException {
        private static final long serialVersionUID=1L;
        Cancelled(){super("已取消读取，没有导入任何世界。");}
    }

    static ReadData read(InputStream stream,long reportedSize,int cap,Cancellation token,ReadProgress progress)throws IOException{
        if(stream==null)throw new IOException("无法打开所选文档。");
        if(cap<=0||cap>MAX_BYTES)throw new IOException("读取上限设置无效。");
        if(reportedSize>cap)throw new IOException("文件超过 "+(cap/(1024*1024))+" MiB 上限。");
        long total=reportedSize>0?reportedSize:-1;
        ByteArrayOutputStream bytes=new ByteArrayOutputStream((int)Math.min(total>0?total:32768,65536));
        byte[] buffer=new byte[16384];
        try{
            MessageDigest hash=MessageDigest.getInstance("SHA-256");
            if(progress!=null)progress.received(0,total,false);
            while(true){
                if(token!=null&&token.cancelled())throw new Cancelled();
                int n=stream.read(buffer);
                if(n<0)break;
                if(n==0)throw new IOException("文档读取中断或没有返回有效字节。");
                if(n>cap-bytes.size())throw new IOException("文件超过 "+(cap/(1024*1024))+" MiB 上限。");
                bytes.write(buffer,0,n);hash.update(buffer,0,n);
                if(total>0&&bytes.size()>total)total=-1; // provider size was inaccurate; never invent a percentage
                if(progress!=null)progress.received(bytes.size(),total,false);
            }
            if(token!=null&&token.cancelled())throw new Cancelled();
            if(bytes.size()==0)throw new IOException("文件为空，无法导入。");
            final String text;
            try{
                text=StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes.toByteArray())).toString();
            }catch(CharacterCodingException bad){
                throw new IOException("文件不是有效 UTF-8 文本。请将 JSON、TXT 或 Markdown 另存为 UTF-8 后重试。");
            }
            if(text.trim().isEmpty())throw new IOException("文件仅含空白，无法导入。");
            if(progress!=null)progress.received(bytes.size(),bytes.size(),true);
            return new ReadData(text,hex(hash.digest()),bytes.size());
        }catch(java.security.NoSuchAlgorithmException impossible){throw new IOException("本机缺少完整性校验支持。");}
        catch(IOException ex){if(token!=null&&token.cancelled())throw new Cancelled();throw ex;}
    }

    private static String hex(byte[] raw){
        char[] chars=new char[raw.length*2];String alphabet="0123456789abcdef";
        for(int i=0;i<raw.length;i++){int b=raw[i]&255;chars[2*i]=alphabet.charAt(b>>>4);chars[2*i+1]=alphabet.charAt(b&15);}
        return new String(chars);
    }

    private static IllegalArgumentException invalid(String text){return new IllegalArgumentException(text);}
    private static String str(Object value,int cap,String label,boolean nullable){
        if(value==null||value==JSONObject.NULL){if(nullable)return null;throw invalid(label+"未提供。");}
        if(!(value instanceof String))throw invalid(label+"字段格式不正确。");
        String s=(String)value;
        if(s.codePointCount(0,s.length())>cap)throw invalid(label+"超过可显示限制。");
        if(s.trim().isEmpty())return nullable?null:failString(label+"未提供。");
        return s;
    }
    private static String failString(String msg){throw invalid(msg);}
    private static String text(JSONObject o,String key,int cap){return str(o.opt(key),cap,key,true);}
    private static Long count(JSONObject o,String key){
        Object v=o.opt(key);if(v==null||v==JSONObject.NULL)return null;
        if(!(v instanceof Integer)&&!(v instanceof Long))throw invalid(key+"计数格式不正确。");
        long n=((Number)v).longValue();
        if(n<0||n>1_000_000_000L)throw invalid(key+"计数超出合理范围。");
        return n;
    }
    private static boolean bool(JSONObject o,String key,boolean required,boolean fallback){
        Object v=o.opt(key);
        if(v==null||v==JSONObject.NULL){if(required)throw invalid("缺少明确的迁移状态："+key);return fallback;}
        if(!(v instanceof Boolean))throw invalid("迁移状态格式不正确："+key);
        return Boolean.TRUE.equals(v);
    }
    static String valueOrUnknown(String text){return text==null||text.trim().isEmpty()?"档案未提供":text;}
    static String countOrUnknown(Long n){return n==null?"未确认":String.valueOf(n);}

    enum Stage {
        READ("read","读取文件"),PARSE("parse","解析档案"),MIGRATE("migrate","迁移结构"),VALIDATE("validate","校验世界");
        final String id,label;
        Stage(String id,String label){this.id=id;this.label=label;}
        static Stage find(String id){for(Stage s:values())if(s.id.equals(id))return s;return null;}
    }
    enum StageStatus { WAITING,ACTIVE,DONE,BLOCKED,SKIPPED }
    static StageStatus stageStatus(String value){
        switch(value){
            case "done":return StageStatus.DONE;
            case "blocked":return StageStatus.BLOCKED;
            case "not_applicable":case "skipped":return StageStatus.SKIPPED;
            case "active":case "running":return StageStatus.ACTIVE;
            case "waiting":case "pending":return StageStatus.WAITING;
            default:throw invalid("未知的迁移阶段状态。");
        }
    }

    static final class Stages {
        final EnumMap<Stage,StageStatus> states=new EnumMap<>(Stage.class);
        Stages(){for(Stage s:Stage.values())states.put(s,StageStatus.WAITING);}
        void measuredRead(boolean finished){states.put(Stage.READ,finished?StageStatus.DONE:StageStatus.ACTIVE);}
        // The server can send begin and done for actual stages. Starting a later
        // stage does not invent a percentage or mark intermediate stages done.
        void event(String stage,String status){
            Stage s=Stage.find(stage);
            if(s==null||s==Stage.READ)return; // local file reading owns the measured read state
            StageStatus next=stageStatus(status==null||status.isEmpty()?"active":status);
            StageStatus before=states.get(s);
            if(before==StageStatus.DONE||before==StageStatus.SKIPPED)return;
            states.put(s,next);
        }
        // The runtime emits a new stage only after the previous work has
        // returned. Never infer completion from time or from the segment index.
        void phase(String name,String status,SourceMode mode){
            if(name==null)return;
            if(name.startsWith("import_"))name=name.substring(7);
            if("reading".equals(name))return;
            if("parsing".equals(name)){event("parse",status);return;}
            if("mapping".equals(name)){event("parse","done");event("migrate",status);return;}
            if("validating".equals(name)){
                event("parse","done");
                event("migrate",mode==SourceMode.NATIVE?"skipped":"done");
                event("validate",status);return;
            }
            // "ready" is a real stage signal, but cannot authorize confirmation;
            // only the final DTO with the verified digest and token can do so.
            if("ready".equals(name)){event("validate","done");return;}
            event(name,status);
        }
        void finalStates(Map<Stage,StageStatus> actual){
            for(Stage s:Stage.values())if(actual.containsKey(s))states.put(s,actual.get(s));
        }
    }

    static Map<Stage,StageStatus> parseStages(JSONObject p){
        JSONArray rows=p.optJSONArray("stages");
        if(rows==null||rows.length()!=4)throw invalid("预览缺少实际读取、解析、迁移和校验阶段。");
        EnumMap<Stage,StageStatus> stages=new EnumMap<>(Stage.class);
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.optJSONObject(i);
            if(row==null)throw invalid("迁移阶段格式不正确。");
            Stage s=Stage.find(row.optString("id"));
            if(s==null||stages.containsKey(s))throw invalid("重复或未知的迁移阶段。");
            stages.put(s,stageStatus(row.optString("status")));
        }
        return Collections.unmodifiableMap(stages);
    }

    static final class Person {
        final String name,role;
        Person(String name,String role){this.name=name;this.role=role;}
    }

    static final class Preview {
        final String token,sourceType,sourceFormat,sourceDigest,title,playerName,chapterTitle,date,location,mode,historyKind;
        final Long chapter,chapterCount,historyCount,original,summaryOnly,missing,unknown,actorCount,namedNpcCount,declaredMemberCount;
        final boolean canConfirm,requiresInput,usesModel;
        final List<Person> people;
        final List<String> warnings,missingFields;
        final Map<Stage,StageStatus> stages;

        Preview(String token,JSONObject p,Map<Stage,StageStatus> stages,boolean confirm,boolean input)throws Exception{
            this.token=token;sourceType=text(p,"source_type",32);sourceFormat=text(p,"source_format",80);
            sourceDigest=text(p,"source_digest",64);title=text(p,"title",160);playerName=text(p,"player_name",160);
            JSONObject current=p.optJSONObject("current");if(current==null)current=new JSONObject();
            chapter=count(current,"chapter");chapterCount=count(p,"chapter_count");chapterTitle=text(current,"chapter_title",256);date=text(current,"date",512);
            location=text(current,"location",512);String currentMode=text(current,"mode",160);mode=currentMode==null?text(p,"mode",160):currentMode;historyKind=text(p,"history_kind",80);
            historyCount=count(p,"history_count");actorCount=count(p,"actor_count");namedNpcCount=count(p,"named_npc_count");
            declaredMemberCount=count(p,"declared_member_count");
            JSONObject breakdown=p.optJSONObject("history_counts");
            if(breakdown==null)breakdown=new JSONObject();
            original=count(breakdown,"original");summaryOnly=count(breakdown,"summary_only");
            missing=count(breakdown,"missing");unknown=count(breakdown,"unknown");
            if(historyCount!=null&&original!=null&&summaryOnly!=null&&unknown!=null){
                long seen=original+summaryOnly+unknown+(missing==null?0:missing);
                if(seen>historyCount)throw invalid("档案条目统计不一致。");
            }
            people=people(p.optJSONArray("major_people"));warnings=list(p.optJSONArray("warnings"),256,2000);
            missingFields=list(p.optJSONArray("missing_fields"),256,2000);
            this.stages=stages;this.canConfirm=confirm;requiresInput=input;usesModel=bool(p,"uses_model",true,false);
        }
        String chapterLabel(){
            String n=chapter==null?"":"第 "+chapter+" 章";
            if(chapterTitle!=null)return n.isEmpty()?chapterTitle:n+" · "+chapterTitle;
            return n.isEmpty()?"当前章节未提供":n+"（未提供标题）";
        }
    }

    private static List<Person> people(JSONArray rows){
        if(rows==null)return Collections.emptyList();
        if(rows.length()>8)throw invalid("主要人物预览超出约定数量。");
        ArrayList<Person> list=new ArrayList<>();
        for(int i=0;i<rows.length();i++){
            JSONObject p=rows.optJSONObject(i);if(p==null)throw invalid("主要人物预览格式不正确。");
            list.add(new Person(str(p.opt("name"),160,"主要人物姓名",false),text(p,"role",512)));
        }
        return Collections.unmodifiableList(list);
    }
    private static List<String> list(JSONArray rows,int max,int len){
        if(rows==null)return Collections.emptyList();
        if(rows.length()>max)throw invalid("迁移提示过多，未生成可确认预览。");
        ArrayList<String> result=new ArrayList<>();
        for(int i=0;i<rows.length();i++)result.add(str(rows.opt(i),len,"迁移提示",false));
        return Collections.unmodifiableList(result);
    }

    /** An opaque confirmed-ready token and matching raw SHA are required before showing a commit button. */
    static Preview preview(JSONObject response,SourceMode selected,String expectedDigest)throws Exception{
        return preview(response,selected,expectedDigest,false);
    }
    static Preview preview(JSONObject response,SourceMode selected,String expectedDigest,boolean modelAuthorized)throws Exception{
        if(response==null||selected==null||expectedDigest==null||!expectedDigest.matches("[a-f0-9]{64}"))
            throw invalid("没有有效的文件校验指纹。");
        JSONObject p=response.optJSONObject("preview");if(p==null)p=response;
        String detected=text(p,"source_type",32),digest=text(p,"source_digest",64);
        if(detected==null||!selected.accepts(detected)){
            if("native".equals(detected))throw invalid("这是 TextWorld 原生备份，请使用原生存档入口。");
            if("portable".equals(detected)||"external".equals(detected))throw invalid("这是结构化 JSON，请使用外部 JSON 入口。");
            if("natural".equals(detected))throw invalid("这是自然语言文档，请使用自然语言导入入口。");
            throw invalid("所选文件与导入类型不一致，无法迁移。");
        }
        if(!expectedDigest.equals(digest))throw invalid("文件校验指纹不一致。请重新选择文档，未写入任何世界。");
        if(bool(p,"uses_model",true,false)&&(!modelAuthorized||selected!=SourceMode.NATURAL))throw invalid("本次仅授权本机迁移，不能继续未明确批准的模型处理。");
        boolean ready=bool(p,"can_confirm",true,false),input=bool(p,"requires_input",false,false);
        Map<Stage,StageStatus> stages=parseStages(p);
        String token=text(response,"token",200);
        if(token==null&&p!=response)token=text(p,"token",200);
        if(ready){
            if(input||!bool(p,"requires_confirmation",true,false)||token==null||!token.matches("[A-Za-z0-9_.:-]{16,200}"))
                throw invalid("预览尚不具备明确的保存确认条件。");
            for(Stage s:Stage.values()){
                StageStatus state=stages.get(s);
                if(state!=StageStatus.DONE&&!(s==Stage.MIGRATE&&selected==SourceMode.NATIVE&&state==StageStatus.SKIPPED))
                    throw invalid("实际迁移或校验阶段尚未完成，不能导入。");
            }
        }
        Preview preview=new Preview(token,p,stages,ready,input);
        if(ready&&(preview.title==null||preview.playerName==null))
            throw invalid("缺少已确认的世界名称或主角，不能创建存档。");
        if(input&&preview.missingFields.isEmpty())
            throw invalid("后端尚未说明必须补充的事实，不能创建存档。");
        return preview;
    }

    static String confirmedId(JSONObject result)throws Exception{
        String id=text(result,"id",40);
        if(id==null||!id.matches("[a-f0-9]{32}")||!"imported".equals(result.optString("status")))
            throw invalid("未得到新世界的明确完成回执。请返回书架核对，勿自动重试。");
        return id;
    }

    enum HistoryKind {
        ORIGINAL("original","原文"),SUMMARY("summary_only","摘要（非原文）"),
        MISSING("missing","缺失 · 未补写"),UNKNOWN("unknown","性质未确认");
        final String wire,label;HistoryKind(String wire,String label){this.wire=wire;this.label=label;}
        static HistoryKind parse(String s){
            for(HistoryKind k:values())if(k.wire.equals(s))return k;
            throw invalid("历史档案类型无效。");
        }
    }
    static final class ArchiveItem {
        final Long chapter;final String title,date,text;final HistoryKind kind;
        ArchiveItem(JSONObject row){
            chapter=count(row,"chapter");title=ImportProtocol.text(row,"title",256);date=ImportProtocol.text(row,"date",512);
            text=ImportProtocol.text(row,"text",2_000_000);kind=HistoryKind.parse(row.optString("kind"));
            if(kind==HistoryKind.MISSING&&text!=null)throw invalid("缺失档案不能同时声明有章节原文。");
            if((kind==HistoryKind.ORIGINAL||kind==HistoryKind.SUMMARY)&&text==null)
                throw invalid("档案内容缺失，未伪造章节。");
        }
        String heading(){
            if(chapter==null)return title==null?"未标注章节的档案":title+"（章节号未提供）";
            return "第 "+chapter+" 章"+(title==null?"（未提供标题）":" · "+title);
        }
    }
    static final class ArchivePage {
        final int offset,total;final Integer next;final List<ArchiveItem> items;
        ArchivePage(JSONObject response,int requested,int limit){
            if(response==null||limit<1||limit>MAX_ARCHIVE_PAGE)throw invalid("档案分页参数不正确。");
            JSONObject p=response.optJSONObject("history_page");if(p==null)p=response;
            Long off=count(p,"offset"),count=count(p,"total"),nextOffset=count(p,"next_offset");
            JSONArray rows=p.optJSONArray("items");
            if(off==null||count==null||off!=requested||off>count||rows==null||rows.length()>limit
                    ||rows.length()+off>count||(rows.length()==0&&off<count))
                throw invalid("档案页与请求位置不一致。");
            if(nextOffset!=null&&(nextOffset!=off+rows.length()||nextOffset>=count))
                throw invalid("档案下一页游标无效。");
            if(nextOffset==null&&off+rows.length()<count)throw invalid("档案分页缺少后续游标。");
            offset=off.intValue();total=count.intValue();next=nextOffset==null?null:nextOffset.intValue();
            List<ArchiveItem> result=new ArrayList<>();
            for(int i=0;i<rows.length();i++){JSONObject r=rows.optJSONObject(i);if(r==null)throw invalid("历史档案条目格式无效。");result.add(new ArchiveItem(r));}
            items=Collections.unmodifiableList(result);
        }
    }

    /** Only original pending suggestions from the still-pristine imported checkpoint.
     * Their text is an input draft, never an executable action or plan token. */
    static List<String> pendingChoices(JSONObject view){
        if(view==null||!view.optBoolean("portable_world",false))return Collections.emptyList();
        JSONObject dto=view.optJSONObject("portable_continuation");
        if(dto==null||!Boolean.TRUE.equals(dto.opt("can_continue_import")))return Collections.emptyList();
        JSONArray rows=dto.optJSONArray("pending_choices");
        if(rows==null||rows.length()>32)return Collections.emptyList();
        ArrayList<String> result=new ArrayList<>();
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.optJSONObject(i);
            if(row==null||!"pending_not_executed".equals(row.optString("status")))continue;
            try{
                String value=str(row.opt("text"),4000,"原档待选",false);
                if(!result.contains(value))result.add(value);
            }catch(IllegalArgumentException ignored){}
        }
        return Collections.unmodifiableList(result);
    }

    static String safeError(String raw){
        if(raw==null||raw.trim().isEmpty())return "解析或校验未完成，原有世界不受影响。";
        String message=raw.trim();
        String low=message.toLowerCase(Locale.ROOT);
        if(low.contains("traceback")||low.contains("bearer ")||low.contains("api_key")||low.contains("/workspace/")||low.contains("/home/"))
            return "本机解析或存储异常。未能确认迁移，不会自动重试。";
        return message.substring(0,Math.min(500,message.length()));
    }
    private ImportProtocol(){}
}
