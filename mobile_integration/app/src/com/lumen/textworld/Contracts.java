package com.lumen.textworld;
import org.json.*;
/** Interfaces intended for replacement by the M9 bridge; keep UI independent. */
public final class Contracts{
 public static final String SCHEMA="TW-1";
 public interface Genesis { JSONObject create(JSONObject settings) throws Exception; }
 public interface WorldEngine { JSONObject propose(JSONObject state,String intent) throws Exception; }
 public interface Narrative { JSONObject render(JSONObject scopedEvent,String key) throws Exception; }
 public interface Repository { JSONObject get(String id) throws Exception; void insert(JSONObject state) throws Exception; void commit(String id,int expected,JSONObject state,JSONObject event) throws Exception; }
 public interface ModeRegistry { boolean supported(String id); }
 public interface PrivatePacket { JSONObject forActor(JSONObject world,String actor) throws Exception; }
 public interface DynamicPanel { JSONArray describe(JSONObject state) throws Exception; }
 public interface Feedback { void record(String world,int turn,String label,String revision) throws Exception; }
 public interface Budget { boolean mayRequest(int reserved); void account(JSONObject usage); }
 private Contracts(){}
}
