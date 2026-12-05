#!/usr/bin/env python3
"""Fake NIIMBOT B1 on a pseudo-terminal, standing in for the B1's USB CDC-ACM port.

usage: fake_b1_usb.py ROOT
Creates ROOT/sys (a minimal sysfs: class/tty/ttyACM0 -> a USB device
3513:0002 with serial B1TEST0001) and ROOT/dev/ttyACM0 (a link to the pty the
fake printer answers on). Point the backend at them with
NIIMBOT_USB_SYSFS=ROOT/sys NIIMBOT_USB_DEVDIR=ROOT/dev. Writes ROOT/ready when
the device is plugged in, and a JSON report to MOCK_REPORT on exit (SIGTERM).

Settings (environment):
  MOCK_ALIGN / MOCK_PRINT / MOCK_FEED   seconds: alignment after PrintStart (0.5),
                                        printing (0.4) and feeding (0.1) one label
  MOCK_MODEL            model id (4096 = B1)
  MOCK_SERIAL           USB serial number (B1TEST0001)
  MOCK_PLUG_AFTER       seconds before the device appears (0)
  MOCK_SILENT_CONNECTS  ignore this many Connect requests (printer off/asleep)
  MOCK_UNPLUG_AT_LABEL  unplug the cable halfway through label N+1
  MOCK_UNPLUG_AT_PACKET unplug after N image-row packets
  MOCK_REPLUG_AFTER     seconds until it is plugged in again (1.0)
  MOCK_UNPLUG_MODE      "abort" (printer cancels the task, default) or "continue"
                        (it finishes the labels it received, on battery)
  MOCK_ERROR_AT_LABEL / MOCK_ERROR_CODE / MOCK_ERROR_SECONDS   printer error
  MOCK_DUMP_DIR         write every received page as a PBM file
  MOCK_FEED_STRETCH / MOCK_STOP_AT_LENGTH   firmware feed model (see the BLE fake)
"""
import asyncio, json, os, signal, sys, time

E = os.environ
ROOT = sys.argv[1]
MODEL = int(E.get("MOCK_MODEL", "4096"))
SERIAL = E.get("MOCK_SERIAL", "B1TEST0001")
ALIGN = float(E.get("MOCK_ALIGN", "0.5"))
PRINT_T = float(E.get("MOCK_PRINT", "0.4"))
FEED_T = float(E.get("MOCK_FEED", "0.1"))
PLUG_AFTER = float(E.get("MOCK_PLUG_AFTER", "0"))
SILENT_CONNECTS = int(E.get("MOCK_SILENT_CONNECTS", "0"))
UNPLUG_AT_LABEL = int(E.get("MOCK_UNPLUG_AT_LABEL", "-1"))
UNPLUG_AT_PACKET = int(E.get("MOCK_UNPLUG_AT_PACKET", "-1"))
REPLUG_AFTER = float(E.get("MOCK_REPLUG_AFTER", "1.0"))
UNPLUG_MODE = E.get("MOCK_UNPLUG_MODE", "abort")
ERROR_AT_LABEL = int(E.get("MOCK_ERROR_AT_LABEL", "-1"))
ERROR_CODE = int(E.get("MOCK_ERROR_CODE", "1"))
ERROR_SECONDS = float(E.get("MOCK_ERROR_SECONDS", "1.5"))
DUMP_DIR = E.get("MOCK_DUMP_DIR", "")
FEED_STRETCH = float(E.get("MOCK_FEED_STRETCH", "1"))
STOP_AT_LENGTH = bool(E.get("MOCK_STOP_AT_LENGTH"))

SYS = os.path.join(ROOT, "sys")
DEV = os.path.join(ROOT, "dev")
USBDEV = os.path.join(SYS, "devices", "usb1", "1-2")
TTYCLASS = os.path.join(SYS, "class", "tty", "ttyACM0")
DEVNODE = os.path.join(DEV, "ttyACM0")


def frame(cmd, data=b""):
    data = bytes(data)
    c = cmd ^ len(data)
    for b in data:
        c ^= b
    return b"\x55\x55" + bytes((cmd, len(data))) + data + bytes((c,)) + b"\xaa\xaa"


class Printer:
    def __init__(self):
        self.r = dict(print_starts=0, print_start_totals=[], print_ends=0, page_ends=0, set_page_size=[],
                      bitmap_packets=0, labels_out=0, queued_at_unplug=0, connects=0, connect_requests=0,
                      unplugs=0, errors_sent=0, label_types=[], densities=[], count_errors=0, speeds=[],
                      phys=[], cut_by_end=0, max_concurrent_opens=0, garbage_bytes=0)
        self.master = self.slave = None
        self.buf = bytearray()
        self.queue = []
        self.pages = self.progress = self.feed = 0
        self.printing = False
        self.aligning_until = 0.0
        self.error_until = 0.0
        self.error_done = False
        self.unplugged_label = self.unplugged_packet = False
        self.silent_left = SILENT_CONNECTS
        self.bitmap = []
        self.cur_qty = 1
        self.dumped = 0

    # ---- USB plug / unplug ---------------------------------------------------
    def plug(self):
        master, slave = os.openpty()
        name = os.ttyname(slave)
        os.chmod(name, 0o666)
        # Keep a slave fd open: with no slave open the master reads EIO in a
        # loop between backend runs. The backend opens the slave by name.
        os.set_blocking(master, False)
        self.master, self.slave = master, slave
        self.buf.clear()
        os.makedirs(os.path.join(USBDEV, "1-2:1.0"), exist_ok=True)
        for attr, value in (("idVendor", "3513"), ("idProduct", "0002"), ("serial", SERIAL),
                            ("product", "B1"), ("manufacturer", "NIIMBOT")):
            with open(os.path.join(USBDEV, attr), "w") as f:
                f.write(value + "\n")
        os.makedirs(TTYCLASS, exist_ok=True)
        link = os.path.join(TTYCLASS, "device")
        if not os.path.islink(link):
            os.symlink(os.path.join(USBDEV, "1-2:1.0"), link)
        os.makedirs(DEV, exist_ok=True)
        if os.path.lexists(DEVNODE):
            os.unlink(DEVNODE)
        os.symlink(name, DEVNODE)
        asyncio.get_running_loop().add_reader(master, self.on_data)
        with open(os.path.join(ROOT, "ready"), "w") as f:
            f.write(name)

    def unplug(self, replug=True):
        self.r["unplugs"] += 1
        self.r["queued_at_unplug"] += sum(c for _, c in self.queue)
        if UNPLUG_MODE == "abort":
            self.queue.clear()
            self.progress = self.feed = 0
        for path in (DEVNODE, os.path.join(TTYCLASS, "device")):
            if os.path.lexists(path):
                os.unlink(path)
        if self.master is not None:
            asyncio.get_running_loop().remove_reader(self.master)
            os.close(self.master)        # the backend's reads/writes now fail with EIO
            os.close(self.slave)
            self.master = self.slave = None
        if replug:
            asyncio.get_running_loop().call_later(REPLUG_AFTER, self.plug)

    def send(self, data):
        if self.master is not None and data:
            try:
                os.write(self.master, data)
            except OSError:
                pass

    def on_data(self):
        try:
            chunk = os.read(self.master, 65536)
        except OSError:
            return
        self.buf.extend(chunk)
        while True:
            pos = self.buf.find(b"\x55\x55")
            if pos < 0:
                self.r["garbage_bytes"] += max(0, len(self.buf) - 1)
                del self.buf[:max(0, len(self.buf) - 1)]
                return
            if pos:
                self.r["garbage_bytes"] += pos
                del self.buf[:pos]
            if len(self.buf) < 4:
                return
            size = self.buf[3]
            if len(self.buf) < size + 7:
                return
            raw = bytes(self.buf[:size + 7])
            del self.buf[:size + 7]
            cmd, data = raw[2], raw[4:4 + size]
            reply = self.handle(cmd, data)
            if self.master is None:
                return
            self.send(reply)

    # ---- printing engine ------------------------------------------------------
    async def run(self):
        loop = asyncio.get_running_loop()
        while True:
            if not self.queue or loop.time() < self.aligning_until:
                await asyncio.sleep(0.01)
                continue
            if ERROR_AT_LABEL >= 0 and not self.error_done and self.r["labels_out"] == ERROR_AT_LABEL:
                self.error_done = True
                self.r["errors_sent"] += 1
                self.queue.clear()
                self.progress = self.feed = 0
                self.error_until = loop.time() + ERROR_SECONDS
                self.send(frame(0xDB, bytes((ERROR_CODE,))))
                continue
            item = self.queue[0]
            self.progress = self.feed = 0
            self.printing = True
            aborted = False
            for i in range(1, 11):
                await asyncio.sleep(PRINT_T / 10)
                if not self.queue:
                    aborted = True
                    break
                self.progress = i * 10
                if (i == 5 and UNPLUG_AT_LABEL >= 0 and not self.unplugged_label
                        and self.r["labels_out"] == UNPLUG_AT_LABEL):
                    self.unplugged_label = True
                    self.unplug()
                    if not self.queue:
                        aborted = True
                        break
            self.printing = False
            if aborted:
                continue
            for i in range(1, 11):
                await asyncio.sleep(FEED_T / 10)
                self.feed = i * 10
            self.r["labels_out"] += 1
            item[1] -= 1
            if item[1] == 0:
                self.queue.pop(0)
            self.pages += 1

    def handle(self, cmd, data):
        loop = asyncio.get_running_loop()
        if cmd == 0xC1:
            self.r["connect_requests"] += 1
            if self.silent_left > 0:
                self.silent_left -= 1
                return None
            self.r["connects"] += 1
            return frame(0xC2, b"\x01")
        if cmd == 0xA5: return frame(0xB5, b"\x01")
        if cmd == 0x40:
            sub = data[0]
            return frame(0x40 + sub, MODEL.to_bytes(2, "big") if sub == 0x08 else b"\x01")
        if cmd == 0x21:
            self.r["densities"].append(data[0])
            return frame(0x31, b"\x01")
        if cmd == 0x22:
            self.r["speeds"].append(data[0])
            return frame(0x32, b"\x01")
        if cmd == 0x23:
            self.r["label_types"].append(data[0])
            return frame(0x33, b"\x01")
        if cmd == 0x01:
            if loop.time() < self.error_until:
                self.r["errors_sent"] += 1
                return frame(0xDB, bytes((ERROR_CODE,)))
            self.r["print_starts"] += 1
            self.r["print_start_totals"].append(int.from_bytes(data[:2], "big"))
            self.queue.clear()
            self.pages = self.progress = self.feed = 0
            self.aligning_until = loop.time() + ALIGN
            return frame(0x02, b"\x01")
        if cmd == 0x03: return frame(0x04, b"\x01")
        if cmd == 0x13:
            rows, cols, qty = (int.from_bytes(data[i:i + 2], "big") for i in (0, 2, 4))
            self.cur_qty = qty
            self.bitmap = [bytes(48)] * rows
            self.r["set_page_size"].append([rows, cols, qty])
            return frame(0x14, b"\x01")
        if cmd in (0x84, 0x85):
            self.r["bitmap_packets"] += 1
            y = int.from_bytes(data[:2], "big")
            run = data[2] if cmd == 0x84 else data[5]
            row = bytes(48) if cmd == 0x84 else bytes(data[6:54])
            if cmd == 0x85:
                expected = [sum(bin(b).count("1") for b in row[k * 16:(k + 1) * 16]) for k in range(3)]
                if list(data[2:5]) != expected:
                    self.r["count_errors"] += 1
            for i in range(y, min(y + run, len(self.bitmap))):
                self.bitmap[i] = row
            if UNPLUG_AT_PACKET >= 0 and not self.unplugged_packet and self.r["bitmap_packets"] >= UNPLUG_AT_PACKET:
                self.unplugged_packet = True
                self.unplug()
            return None
        if cmd == 0xE3:
            self.r["page_ends"] += 1
            self.r["phys"].append(self.physical_extent())
            if DUMP_DIR:
                self.dumped += 1
                with open(os.path.join(DUMP_DIR, f"page-{time.time_ns()}-{self.dumped}.pbm"), "wb") as f:
                    f.write(f"P4\n384 {len(self.bitmap)}\n".encode() + b"".join(self.bitmap))
            self.queue.append([self.r["page_ends"], self.cur_qty])
            return frame(0xE4, b"\x01")
        if cmd == 0xA3:
            return frame(0xB3, self.pages.to_bytes(2, "big") + bytes((self.progress, self.feed)) + b"\x00" * 4)
        if cmd == 0xF3:
            self.r["print_ends"] += 1
            if self.printing or self.queue:
                self.r["cut_by_end"] += 1
                self.queue.clear()
            return frame(0xF4, b"\x01")
        return None

    def physical_extent(self):
        first = last = None
        length = len(self.bitmap)
        for i, row in enumerate(self.bitmap):
            start = i * FEED_STRETCH
            if STOP_AT_LENGTH and start >= length:
                break
            if any(row):
                end = min((i + 1) * FEED_STRETCH, length if STOP_AT_LENGTH else float("inf"))
                first = start if first is None else first
                last = end
        paper = length if STOP_AT_LENGTH else length * FEED_STRETCH
        return [None if first is None else round(first), None if last is None else round(last), round(paper)]

    def write_report(self):
        path = E.get("MOCK_REPORT")
        if path:
            self.r["queued_at_exit"] = sum(c for _, c in self.queue)
            with open(path + ".tmp", "w") as f:
                json.dump(self.r, f)
            os.replace(path + ".tmp", path)


async def main():
    printer = Printer()
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    loop.add_signal_handler(signal.SIGTERM, stop.set)
    loop.add_signal_handler(signal.SIGINT, stop.set)
    engine = loop.create_task(printer.run())
    if PLUG_AFTER:
        loop.call_later(PLUG_AFTER, printer.plug)
    else:
        printer.plug()
    while not stop.is_set():
        printer.write_report()
        try:
            await asyncio.wait_for(stop.wait(), 0.2)
        except asyncio.TimeoutError:
            pass
    engine.cancel()
    printer.write_report()


if __name__ == "__main__":
    asyncio.run(main())
