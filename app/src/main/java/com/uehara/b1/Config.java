package com.uehara.b1;
import android.content.*;
import org.json.*;

final class Config {
    double width=50,length=30,scale=100,feed=5;
    int dpi=1624,density=3,type=1,speed=0,copies=1;
    boolean keep=true,trim=false,compress=true,fast=true,collate=true;
    String profile="Fine",stroke="Off",transport="BLE",address="";
    static Config load(Context ctx){return parse(ctx.getSharedPreferences("b1",0).getString("config","{}"));}
    void save(Context ctx){ctx.getSharedPreferences("b1",0).edit().putString("config",json().toString()).apply();}
    static double range(double v,double lo,double hi,double def){return Double.isFinite(v)&&v>=lo&&v<=hi?v:def;}
    static String choice(String v,String def,String... options){for(String s:options)if(s.equals(v))return s;return def;}
    static Config parse(String text){Config c=new Config();try{JSONObject j=new JSONObject(text);c.width=range(j.optDouble("width",50),10,1000,50);c.length=range(j.optDouble("length",30),5,1000,30);c.feed=range(j.optDouble("feed",5),0,20,5);c.density=(int)range(j.optInt("density",3),1,5,3);c.type=(int)range(j.optInt("type",1),1,5,1);double defaultScale=c.type==3?50:100;c.scale=range(j.optDouble("scale",defaultScale),25,150,defaultScale);if(j.optInt("mediaRevision",0)<2&&c.type==1&&c.scale==50)c.scale=100;c.speed=(int)range(j.optInt("speed",0),0,3,0);c.copies=(int)range(j.optInt("copies",1),1,9999,1);int dpi=j.optInt("dpi",1624);c.dpi=1624;c.keep=j.optBoolean("keep",true);c.trim=j.optBoolean("trim",false);c.compress=true;c.fast=j.optBoolean("fast",true);c.collate=j.optBoolean("collate",true);c.profile=choice(j.optString("profile"),"Fine","Precise","Standard","Fine","Strong");c.stroke="Off";c.transport=choice(j.optString("transport"),"BLE","BLE","USB");c.address=j.optString("address","");}catch(JSONException e){throw new IllegalArgumentException("Invalid settings",e);}return c;}
    JSONObject json(){JSONObject j=new JSONObject();try{j.put("mediaRevision",2).put("width",width).put("length",length).put("scale",scale).put("feed",feed).put("dpi",dpi).put("density",density).put("type",type).put("speed",speed).put("copies",copies).put("keep",keep).put("trim",trim).put("compress",compress).put("fast",fast).put("collate",collate).put("profile",profile).put("stroke",stroke).put("transport",transport).put("address",address);}catch(JSONException e){throw new IllegalStateException(e);}return j;}
}
