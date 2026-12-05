package com.uehara.b1;

import java.util.*;
import java.io.*;

/** Platform-independent port of v1.2.0 row packing and fine-stroke rendering. */
public final class Core {
    public static final int HEAD=384, STRIDE=48, DPI=203, PAPER=402;
    public static int dots(double mm){return (int)Math.round(mm*DPI/25.4);}
    public static byte[] bytes(int... n){byte[] b=new byte[n.length];for(int i=0;i<n.length;i++)b[i]=(byte)n[i];return b;}
    public static byte[] concat(byte[]... arrays){ByteArrayOutputStream out=new ByteArrayOutputStream();for(byte[] a:arrays)out.write(a,0,a.length);return out.toByteArray();}
    public static int u(byte b){return b&255;}
    public static int u16(byte[] b,int off){return (u(b[off])<<8)|u(b[off+1]);}
    public static byte[] packet(int cmd,byte[] data){if(data.length>255)throw new IllegalArgumentException("Packet too large");int c=cmd^data.length;for(byte b:data)c^=u(b);return concat(bytes(85,85,cmd,data.length),data,bytes(c,170,170));}
    public record Frame(int cmd,byte[] data){}
    public static final class Parser {
        byte[] buf=new byte[0];
        public synchronized void add(byte[] data){buf=concat(buf,data);}
        public synchronized Frame pop(){while(true){int i=0;while(i+1<buf.length && !(buf[i]==85&&buf[i+1]==85))i++;if(i+1>=buf.length){buf=buf.length>0&&buf[buf.length-1]==85?bytes(85):new byte[0];return null;}if(i>0)buf=Arrays.copyOfRange(buf,i,buf.length);if(buf.length<4)return null;int n=u(buf[3]),end=n+7;if(buf.length<end)return null;int cmd=u(buf[2]),crc=cmd^n;for(i=4;i<4+n;i++)crc^=u(buf[i]);if(u(buf[4+n])==crc&&u(buf[5+n])==170&&u(buf[6+n])==170){Frame f=new Frame(cmd,Arrays.copyOfRange(buf,4,4+n));buf=Arrays.copyOfRange(buf,end,buf.length);return f;}buf=Arrays.copyOfRange(buf,1,buf.length);}}
    }
    public record Page(byte[] data,int nominal,int scaled,int height) { public Page{if(height<1||height>65535||scaled<1||scaled>height||data.length!=height*STRIDE)throw new IllegalArgumentException("Invalid page");} }
    public record Group(Page page,int copies) { public Group{if(copies<1||copies>65535)throw new IllegalArgumentException("Copies out of range");} }
    public static int threshold(String profile){return switch(profile){case "Precise"->128;case "Standard"->160;case "Strong"->200;default->185;};}
    public static byte[] enhance(byte[] src,int w,int h,int t,String mode){if(mode.equals("Off"))return src;boolean strong=mode.equals("Strong");int extra=strong?50:30,contrast=strong?14:22,support=strong?25:15;byte[] dst=src.clone();for(int y=0;y<h;y++)for(int x=0;x<w;x++){int i=y*w+x,v=u(src[i]);if(v<t||v>Math.min(244,t+extra))continue;int l=x>0?u(src[i-1]):255,r=x+1<w?u(src[i+1]):255,up=y>0?u(src[i-w]):255,d=y+1<h?u(src[i+w]):255,lim=Math.min(244,v+support);boolean vs=(up<=lim&&d<=lim)||(up<=lim&&y>=2&&u(src[i-2*w])<=lim)||(d<=lim&&y+2<h&&u(src[i+2*w])<=lim);boolean hs=(l<=lim&&r<=lim)||(l<=lim&&x>=2&&u(src[i-2])<=lim)||(r<=lim&&x+2<w&&u(src[i+2])<=lim);if((l>=v&&r>v&&Math.max(l,r)-v>=contrast&&vs)||(up>=v&&d>v&&Math.max(up,d)-v>=contrast&&hs))dst[i]=(byte)(t-1);}return dst;}
    // Exact area-weighted box averaging: separable, no nearest-neighbour sampling.
    public static byte[] box(byte[] src,int sw,int sh,int dw,int dh){if(sw==dw&&sh==dh)return src.clone();float[] temp=new float[dw*sh];for(int y=0;y<sh;y++)for(int x=0;x<dw;x++){double a=(double)x*sw/dw,b=(double)(x+1)*sw/dw,sum=0;for(int k=(int)a;k<Math.ceil(b)&&k<sw;k++)sum+=u(src[y*sw+k])*Math.max(0,Math.min(k+1,b)-Math.max(k,a));temp[y*dw+x]=(float)(sum/(b-a));}byte[] out=new byte[dw*dh];for(int y=0;y<dh;y++){double a=(double)y*sh/dh,b=(double)(y+1)*sh/dh;for(int x=0;x<dw;x++){double sum=0;for(int k=(int)a;k<Math.ceil(b)&&k<sh;k++)sum+=temp[k*dw+x]*Math.max(0,Math.min(k+1,b)-Math.max(k,a));out[y*dw+x]=(byte)Math.round(sum/(b-a));}}return out;}
    public static Page prepare(byte[] gray,int sw,int sh,int nominalW,int nominalH,double scale,boolean keep,boolean trim,int t,String stroke){if(nominalW<1||nominalH<1||sw<1||sh<1||gray.length!=sw*sh)throw new IllegalArgumentException("Bad image");int w=nominalW,h=nominalH;int guard=Math.min(245,t+(stroke.equals("Strong")?50:stroke.equals("Subtle")?30:0));
        if(w>PAPER&&h<=PAPER){byte[] rot=new byte[gray.length];for(int y=0;y<sh;y++)for(int x=0;x<sw;x++)rot[(sw-1-x)*sh+y]=gray[y*sw+x];gray=rot;int z=sw;sw=sh;sh=z;z=w;w=h;h=z;}
        if(w>HEAD){int cropW=Math.min(sw,(int)Math.round((double)HEAD*sw/w)),side=(sw-cropW)/2;boolean safe=w<=PAPER;for(int y=0;y<sh&&safe;y++)for(int x=0;x<sw;x++)if((x<side||x>=side+cropW)&&u(gray[y*sw+x])<guard){safe=false;break;}if(safe){byte[] crop=new byte[cropW*sh];for(int y=0;y<sh;y++)System.arraycopy(gray,y*sw+side,crop,y*cropW,cropW);gray=crop;sw=cropW;w=HEAD;}else{h=Math.max(1,(int)Math.round((double)h*HEAD/w));w=HEAD;}}
        if(trim){int min=sh,max=-1;for(int y=0;y<sh;y++)for(int x=0;x<sw;x++)if(u(gray[y*sw+x])<guard){min=Math.min(min,y);max=Math.max(max,y);break;}int margin=dots(1);if(max<0){gray=new byte[sw];Arrays.fill(gray,(byte)255);sh=1;h=margin;}else{int a=Math.max(0,(int)((double)min*h/sh)-margin),b=Math.min(h,(int)Math.ceil((double)(max+1)*h/sh)+margin);int sa=(int)Math.round((double)a*sh/h),sb=Math.min(sh,Math.max(sa+1,(int)Math.round((double)b*sh/h)));gray=Arrays.copyOfRange(gray,sa*sw,sb*sw);sh=sb-sa;h=Math.max(1,b-a);}}
        int scaled=Math.max(1,(int)Math.round(h*scale/100)),height=keep?Math.max(h,scaled):scaled;if(height>65535)throw new IllegalArgumentException("Page too long");byte[] small=enhance(box(gray,sw,sh,w,scaled),w,scaled,t,stroke),out=new byte[height*STRIDE];int left=(HEAD-w)/2;for(int y=0;y<scaled;y++)for(int x=0;x<w;x++)if(u(small[y*w+x])<t){int p=x+left;out[y*STRIDE+p/8]|=(byte)(128>>(p%8));}return new Page(out,h,scaled,height);
    }
    public static Page addFeed(Page p,double mm,double scale,boolean keep){int start=Math.min(dots(mm),65535-p.height);if(start<=0)return p;int n=Math.max(1,(int)Math.round((p.nominal+start)*scale/100)),prefix=n-p.scaled,fin=keep?Math.max(p.nominal+start,n):n;if(fin>65535)throw new IllegalArgumentException("Feed exceeds page limit");byte[] data=new byte[fin*STRIDE];System.arraycopy(p.data,0,data,prefix*STRIDE,p.scaled*STRIDE);return new Page(data,p.nominal+start,n,fin);}
    public static List<Group> groups(List<Page> pages,int copies,boolean collate){if(pages.isEmpty()||copies<1||(long)pages.size()*copies>65535)throw new IllegalArgumentException("Job exceeds label limit");List<Group> list=new ArrayList<>();if(pages.size()==1||!collate){for(Page p:pages)list.add(new Group(p,copies));}else for(int i=0;i<copies;i++)for(Page p:pages)list.add(new Group(p,1));return list;}
    public static List<Group> firstFeed(List<Group> groups,double mm,double scale,boolean keep){if(mm<=0)return groups;List<Group> result=new ArrayList<>();Group g=groups.get(0);result.add(new Group(addFeed(g.page,mm,scale,keep),1));if(g.copies>1)result.add(new Group(g.page,g.copies-1));result.addAll(groups.subList(1,groups.size()));return result;}
    public static List<byte[]> rows(Page p,boolean compress){List<byte[]> out=new ArrayList<>();for(int y=0;y<p.height;){int run=1,base=y*STRIDE;while(compress&&run<200&&y+run<p.height&&Arrays.equals(p.data,base,base+STRIDE,p.data,(y+run)*STRIDE,(y+run+1)*STRIDE))run++;byte[] row=Arrays.copyOfRange(p.data,base,base+STRIDE);int[] c=new int[3];for(int i=0;i<STRIDE;i++)c[i/16]+=Integer.bitCount(u(row[i]));if(c[0]+c[1]+c[2]==0)out.add(packet(0x84,bytes(y>>8,y,run)));else out.add(packet(0x85,concat(bytes(y>>8,y,c[0],c[1],c[2],run),row)));y+=run;}return out;}
    private Core(){}
}
