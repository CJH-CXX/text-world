package com.lumen.textworld;
import java.io.*;import java.nio.charset.StandardCharsets;
public class GameBackupInputTest{
 static void need(boolean b){if(!b)throw new AssertionError();}
 static void reject(byte[] b)throws Exception{try{GameBackup.decode(new ByteArrayInputStream(b));throw new AssertionError("accepted invalid input");}catch(IOException ok){}}
 public static void main(String[] a)throws Exception{
  String s="{\"故事\":\"雨港，海风。🌊\"}";need(s.equals(GameBackup.decode(new ByteArrayInputStream(s.getBytes(StandardCharsets.UTF_8)))));
  reject(new byte[0]);reject(new byte[]{(byte)0xff,(byte)0x80});reject(new byte[GameBackup.MAX+1]);
  String exact=GameBackup.decode(new ByteArrayInputStream(new byte[GameBackup.MAX]));need(exact.length()==GameBackup.MAX);
  System.out.println("PASS: valid UTF-8, emoji, empty, malformed, exact byte limit, byte limit+1. No device or real save used.");
 }
}