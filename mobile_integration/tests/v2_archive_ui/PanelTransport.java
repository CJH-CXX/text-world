package com.lumen.textworld;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;
import org.json.*;
/** Test-only subprocess for offline M9 state in a temporary directory. */
final class PanelTransport {
    static Process process;
    static BufferedReader input;
    static PrintWriter output;
    static int wire;
    static void start()throws Exception {
        process=new ProcessBuilder("python","-B","backend.py").redirectError(ProcessBuilder.Redirect.INHERIT).start();
        input=new BufferedReader(new InputStreamReader(process.getInputStream(),StandardCharsets.UTF_8));
        output=new PrintWriter(new OutputStreamWriter(process.getOutputStream(),StandardCharsets.UTF_8),true);
    }
    static synchronized byte[] call(JSONObject args,PythonBridge.StreamSession stream)throws Exception {
        output.println(new JSONObject().put("args",args).toString());
        String line=input.readLine();if(line==null)throw new EOFException();
        JSONObject response=new JSONObject(line);
        wire=response.getInt("wire");
        JSONObject packet=response.getJSONObject("result");
        System.out.println("DISPATCH "+args.getString("op")+" ok="+packet.optBoolean("ok"));
        return packet.toString().getBytes(StandardCharsets.UTF_8);
    }
    static JSONObject snapshot(String op)throws Exception{
        return new JSONObject(new String(call(new JSONObject().put("op",op),null),StandardCharsets.UTF_8)).getJSONObject("data");
    }
    static synchronized void finish()throws Exception {
        try {
            output.println("{\"close\":true}");
            String raw=input.readLine();
            if(raw==null)throw new EOFException("offline transport stopped");
            JSONObject report=new JSONObject(raw);
            System.out.println("OFFLINE "+report);
            if(!report.getBoolean("ledger_equal")||!process.waitFor(8,TimeUnit.SECONDS)||process.exitValue()!=0)throw new AssertionError();
        } finally {process.destroy();}
    }
}
