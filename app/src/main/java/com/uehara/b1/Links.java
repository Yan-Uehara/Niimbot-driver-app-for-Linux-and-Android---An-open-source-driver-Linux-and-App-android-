package com.uehara.b1;

import android.annotation.SuppressLint;
import android.bluetooth.*;
import android.content.*;
import android.hardware.usb.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

interface Link extends AutoCloseable {
    void open() throws Exception;
    void write(byte[] data) throws Exception;
    byte[] read(int timeout) throws Exception;
    void close();
    default int chunk(){return 488;}
}
@SuppressLint("MissingPermission")
final class BleLink implements Link {
    static final UUID SERVICE=UUID.fromString("e7810a71-73ae-499d-8c15-faa9aef0c3f2"),CHAR=UUID.fromString("bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"),CCCD=UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    private final Context ctx;private final String address;private BluetoothGatt gatt;private BluetoothGattCharacteristic ch;
    private final BlockingQueue<Integer> connected=new LinkedBlockingQueue<>(),services=new LinkedBlockingQueue<>(),mtus=new LinkedBlockingQueue<>(),descriptors=new LinkedBlockingQueue<>(),writes=new LinkedBlockingQueue<>();
    private final BlockingQueue<byte[]> notifications=new LinkedBlockingQueue<>();private volatile boolean lost=false;private int max=20;
    BleLink(Context ctx,String address){this.ctx=ctx;this.address=address;}
    private final BluetoothGattCallback cb=new BluetoothGattCallback(){
        @Override public void onConnectionStateChange(BluetoothGatt g,int status,int state){if(status==BluetoothGatt.GATT_SUCCESS&&state==BluetoothProfile.STATE_CONNECTED)connected.offer(0);else{lost=true;connected.offer(-1);notifications.offer(new byte[0]);}}
        @Override public void onServicesDiscovered(BluetoothGatt g,int status){services.offer(status);}
        @Override public void onMtuChanged(BluetoothGatt g,int mtu,int status){mtus.offer(status==0?mtu:23);}
        @Override public void onDescriptorWrite(BluetoothGatt g,BluetoothGattDescriptor d,int status){descriptors.offer(status);}
        @Override public void onCharacteristicWrite(BluetoothGatt g,BluetoothGattCharacteristic c,int status){writes.offer(status);}
        @Override public void onCharacteristicChanged(BluetoothGatt g,BluetoothGattCharacteristic c){byte[] b=c.getValue();if(b!=null)notifications.offer(b.clone());}
        @Override public void onCharacteristicChanged(BluetoothGatt g,BluetoothGattCharacteristic c,byte[] value){notifications.offer(value.clone());}
    };
    private int await(BlockingQueue<Integer> q,int seconds,String stage)throws Exception{Integer v=q.poll(seconds,TimeUnit.SECONDS);if(lost||v==null||v!=0)throw new IOException("BLE "+stage+" failed");return v;}
    @Override public void open() throws Exception{BluetoothManager bm=ctx.getSystemService(BluetoothManager.class);BluetoothAdapter a=bm==null?null:bm.getAdapter();if(a==null||!a.isEnabled())throw new IOException("Enable Bluetooth");if(!BluetoothAdapter.checkBluetoothAddress(address))throw new IllegalArgumentException("Select a B1 first");gatt=a.getRemoteDevice(address).connectGatt(ctx,false,cb,BluetoothDevice.TRANSPORT_LE);if(gatt==null)throw new IOException("No GATT connection");await(connected,20,"connect");if(!gatt.discoverServices())throw new IOException("Cannot discover services");await(services,10,"service discovery");BluetoothGattService s=gatt.getService(SERVICE);ch=s==null?null:s.getCharacteristic(CHAR);if(ch==null)throw new IOException("NIIMBOT characteristic missing");if(gatt.requestMtu(247)){Integer m=mtus.poll(4,TimeUnit.SECONDS);if(m!=null)max=Math.max(20,Math.min(512,m-3));else throw new IOException("BLE MTU negotiation timed out");}if(!gatt.setCharacteristicNotification(ch,true))throw new IOException("Cannot enable notifications");BluetoothGattDescriptor d=ch.getDescriptor(CCCD);if(d==null)throw new IOException("Missing CCCD");d.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);if(!gatt.writeDescriptor(d))throw new IOException("Cannot subscribe");await(descriptors,8,"subscribe");}
    @Override public void write(byte[] data)throws Exception{for(int i=0;i<data.length;i+=max){if(lost||gatt==null)throw new IOException("BLE disconnected");writes.clear();ch.setWriteType(BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE);ch.setValue(Arrays.copyOfRange(data,i,Math.min(i+max,data.length)));if(!gatt.writeCharacteristic(ch))throw new IOException("BLE write rejected");await(writes,5,"write");Thread.sleep(10);}}
    @Override public byte[] read(int timeout)throws Exception{if(lost)throw new IOException("BLE disconnected");byte[] b=notifications.poll(timeout,TimeUnit.MILLISECONDS);if(lost)throw new IOException("BLE disconnected");return b;}
    @Override public int chunk(){return max;}
    @Override public void close(){lost=true;if(gatt!=null){gatt.disconnect();gatt.close();gatt=null;}}
}
final class UsbLink implements Link {
    private final Context ctx;private UsbDeviceConnection connection;private UsbInterface control,data;private UsbEndpoint in,out;private final String selected;
    UsbLink(Context ctx,String selected){this.ctx=ctx;this.selected=selected;}
    static List<UsbDevice> devices(Context ctx){List<UsbDevice> result=new ArrayList<>();UsbManager m=ctx.getSystemService(UsbManager.class);if(m!=null)for(UsbDevice d:m.getDeviceList().values())if(d.getVendorId()==0x3513&&d.getProductId()==2)result.add(d);return result;}
    @Override public void open()throws Exception{UsbManager m=ctx.getSystemService(UsbManager.class);List<UsbDevice> ds=devices(ctx);UsbDevice d=null;for(UsbDevice candidate:ds)if(candidate.getDeviceName().equals(selected))d=candidate;if(d==null&&ds.size()==1)d=ds.get(0);if(d==null)throw new IOException("Connect one B1 over USB OTG");if(!m.hasPermission(d))throw new IOException("Authorize USB in B1 Studio");for(int i=0;i<d.getInterfaceCount();i++){UsbInterface x=d.getInterface(i);if(x.getInterfaceClass()==UsbConstants.USB_CLASS_COMM)control=x;if(x.getInterfaceClass()==UsbConstants.USB_CLASS_CDC_DATA){UsbEndpoint a=null,b=null;for(int k=0;k<x.getEndpointCount();k++){UsbEndpoint e=x.getEndpoint(k);if(e.getType()==UsbConstants.USB_ENDPOINT_XFER_BULK){if(e.getDirection()==UsbConstants.USB_DIR_IN)a=e;else b=e;}}if(a!=null&&b!=null){data=x;in=a;out=b;}}}if(control==null||data==null)throw new IOException("CDC-ACM interfaces not found (not the USB printer-class interface)");connection=m.openDevice(d);if(connection==null||!connection.claimInterface(control,true)||!connection.claimInterface(data,true))throw new IOException("Cannot claim USB interfaces");byte[] baud=Core.bytes(0,194,1,0,0,0,8);if(connection.controlTransfer(0x21,0x20,0,control.getId(),baud,baud.length,2000)!=7)throw new IOException("CDC line coding rejected");if(connection.controlTransfer(0x21,0x22,3,control.getId(),null,0,2000)<0)throw new IOException("CDC control lines rejected");}
    @Override public void write(byte[] bytes)throws Exception{for(int p=0;p<bytes.length;){int n=connection.bulkTransfer(out,bytes,p,bytes.length-p,10000);if(n<=0)throw new IOException("USB write failed");p+=n;}Thread.sleep(10);}
    @Override public byte[] read(int timeout){byte[] b=new byte[4096];int n=connection.bulkTransfer(in,b,b.length,timeout);return n>0?Arrays.copyOf(b,n):null;}
    @Override public void close(){if(connection!=null){if(data!=null)connection.releaseInterface(data);if(control!=null)connection.releaseInterface(control);connection.close();connection=null;}}
}
