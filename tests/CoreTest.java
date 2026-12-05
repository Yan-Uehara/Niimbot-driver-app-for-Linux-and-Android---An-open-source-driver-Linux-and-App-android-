package com.uehara.b1;
import java.util.*;
public class CoreTest {
 static int tests=0; static void check(boolean condition,String msg){if(!condition)throw new AssertionError(msg);tests++;}
 public static void main(String[] args){
   byte[] hello=Core.packet(0xc1,Core.bytes(1));check(Arrays.equals(hello,Core.bytes(0x55,0x55,0xc1,1,1,0xc1,0xaa,0xaa)),"Handshake bytes");
   for(int cut=1;cut<hello.length;cut++){Core.Parser p=new Core.Parser();p.add(Arrays.copyOfRange(hello,0,cut));check(p.pop()==null,"Fragment incomplete");p.add(Arrays.copyOfRange(hello,cut,hello.length));check(p.pop().cmd()==0xc1,"Fragment parsed");}
   Core.Parser parser=new Core.Parser();byte[] bad=hello.clone();bad[5]=0;parser.add(Core.concat(Core.bytes(1,2,3),bad,hello,hello));check(parser.pop().cmd()==0xc1,"CRC recovery");check(parser.pop().cmd()==0xc1,"Multiple frames");check(parser.pop()==null,"Empty");
   byte[] solid=new byte[384*240];for(double scale:new double[]{25,50,67,100,150}){Core.Page p=Core.prepare(solid,384,240,384,240,scale,true,false,185,"Subtle");check(p.scaled()==Math.round(240*scale/100),"Scale");check(p.height()==Math.max(240,p.scaled()),"Keep height");for(int i=0;i<p.scaled()*48;i++)if(p.data()[i]!=(byte)255)throw new AssertionError("Solid has holes");tests++;check(Core.rows(p,true).size()<=4,"Compression");check(Core.rows(p,false).size()==p.height(),"No compression");}
   byte[] gray=new byte[49];Arrays.fill(gray,(byte)255);for(int y=1;y<=5;y++)gray[y*7+3]=(byte)200;byte[] stroke=Core.enhance(gray,7,7,185,"Subtle");for(int y=1;y<=5;y++)check(Core.u(stroke[y*7+3])<185,"Thin stroke recovered");check(Core.u(stroke[3])==255,"No widened endpoint");check(Arrays.equals(Core.enhance(gray,7,7,185,"Off"),gray),"Off unchanged");
   Core.Page p=Core.prepare(solid,384,240,384,240,50,false,false,185,"Off");check(p.height()==120,"Shorten");Core.Page f=Core.addFeed(p,5,50,false);check(f.height()==140,"Calibrated feed");check(f.data()[0]==0&&f.data()[20*48]==(byte)255,"Feed before ink");List<Core.Group> groups=Core.groups(List.of(p),3,true);check(groups.size()==1&&groups.get(0).copies()==3,"No squared copies");List<Core.Group> prep=Core.firstFeed(groups,5,50,false);check(prep.size()==2&&prep.get(0).copies()==1&&prep.get(1).copies()==2,"First feed once");check(Core.groups(List.of(p,p),3,true).size()==6,"Collation");
   byte[] row=new byte[48];row[0]=(byte)255;row[16]=(byte)128;row[32]=(byte)3;Core.Page one=new Core.Page(row,1,1,1);Core.Parser pp=new Core.Parser();pp.add(Core.rows(one,true).get(0));Core.Frame rf=pp.pop();check(rf.cmd()==0x85,"Row opcode");check(Arrays.equals(Arrays.copyOf(rf.data(),6),Core.bytes(0,0,8,1,2,1)),"Three head counts");
   byte[] avg=Core.box(Core.bytes(0,255,0,255),2,2,1,1);check(Core.u(avg[0])==128,"Box averaging");byte[] white=new byte[402*240];Arrays.fill(white,(byte)255);Core.Page blank=Core.prepare(white,402,240,402,240,50,true,true,185,"Subtle");check(blank.nominal()==8&&blank.height()==8,"Trim empty to 1 mm");check(blank.data()[0]==0,"White stays white");
   System.out.println(tests+" core checks passed");
 }
}
