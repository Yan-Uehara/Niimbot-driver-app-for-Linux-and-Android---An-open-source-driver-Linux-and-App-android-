package com.uehara.b1;
import android.content.Context;
import android.util.AtomicFile;
import java.io.*;
import java.nio.charset.StandardCharsets;
import org.json.*;

/** Private, atomic, device-local JSON file; no WebView quota or network. */
final class LocalLibrary {
    private static AtomicFile file(Context c){return new AtomicFile(new File(c.getFilesDir(),"label-library.json"));}
    static synchronized String read(Context c){try{return new String(file(c).readFully(),StandardCharsets.UTF_8);}catch(FileNotFoundException e){return "";}catch(IOException e){return "";}}
    static synchronized void write(Context c,String raw)throws Exception{JSONObject j=new JSONObject(raw);if(j.optInt("version")!=1||j.optJSONArray("labels")==null||j.optJSONArray("papers")==null)throw new IOException("Invalid backup file.");AtomicFile f=file(c);FileOutputStream out=null;try{out=f.startWrite();out.write(raw.getBytes(StandardCharsets.UTF_8));f.finishWrite(out);}catch(Exception e){if(out!=null)f.failWrite(out);throw e;}}
    static JSONArray papers(Context c){try{return new JSONObject(read(c)).getJSONArray("papers");}catch(Exception e){return new JSONArray();}}
    private LocalLibrary(){}
}
