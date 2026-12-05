"""Minimal fake `bleak` that emulates a NIIMBOT B1 over BLE for offline tests.

Timing / protocol:
  MOCK_REPORT    path of the JSON report (rewritten at every disconnect)
  MOCK_ALIGN     seconds of gap detection/alignment after each PrintStart (1.0)
  MOCK_PRINT     seconds to print one label (0.5)
  MOCK_FEED      seconds to feed one label (0.2)
  MOCK_GAP       pause at 100%/100% between copies (0.0)
  MOCK_COUNTER   "physical" (counts every copy) or "logical" (counts pages)
  MOCK_MTU       max_write_without_response_size (244)
  MOCK_CHUNK     split every notification into chunks of this many bytes (0 = off)
  MOCK_DEVICES   advertised printers for discovery, e.g.
                 "08:06:04:5A:C0:23=B1-G1234;11:22:33:44:55:66=B1-H9"
Failure injection:
  MOCK_ABSENT_SCANS     the first N scans do not find the printer
  MOCK_DROP_AT_LABEL    drop the BLE link halfway through label N+1
  MOCK_DROP_AT_PACKET   drop the BLE link after N bitmap packets were received
  MOCK_DROP_AFTER_LABEL drop the BLE link the instant label N comes out
  MOCK_DROP_MODE        "abort" (printer cancels the task on disconnect, default)
                        or "continue" (printer finishes the received labels)
  MOCK_ABSENT_AFTER_DROP  scans after a drop that do not find the printer
  MOCK_ERROR_AT_LABEL   report printer error MOCK_ERROR_CODE when label N+1 starts
  MOCK_ERROR_CODE       error code (default 1 = cover open)
  MOCK_ERROR_SECONDS    how long the error condition lasts (default 2)
  MOCK_MUTE_STATUS      ignore the first N print status requests
  MOCK_MODEL            model id reported by the printer (4096 = B1)
  MOCK_MTU_LATE         report a 20-byte write size for this many seconds after connecting
  MOCK_NO_SPEED         do not answer the print speed command (0x22)
  MOCK_DUMP_DIR         write every received page as page-N.pbm into this folder
  MOCK_BUFFER           answer PageStart (0x03) only once fewer than this many labels
                        are still queued (a printer with a small page buffer)
  MOCK_EARLY_COUNTER    the page counter counts a label when it starts printing, so it
                        reaches the total before the last label is out
  MOCK_FEED_STRETCH     paper moved per image row, in rows (1 = correct; 2 = the
                        firmware fault that prints everything twice as tall)
  MOCK_STOP_AT_LENGTH   with MOCK_FEED_STRETCH: the printer still stops after the
                        page length, so a stretched page loses its end
  MOCK_REFUSE_TYPES     paper types refused with error 0x11, e.g. "3,4" (a B1 that
                        enforces the RFID tag of a gap-label roll)
"""
import asyncio, atexit, json, os, time

from .exc import BleakError

# Settings come from the environment, or (for backends started by cupsd, which
# clears the environment) from MOCK_ENV_FILE, default /tmp/niimbot-mock.env.
E = {}
try:
    with open(os.environ.get("MOCK_ENV_FILE", "/tmp/niimbot-mock.env")) as _f:
        for _line in _f:            # later lines override earlier ones
            _k, _, _v = _line.strip().partition("=")
            if _k.startswith("MOCK_"):
                E[_k] = _v
except OSError:
    pass
E.update(os.environ)                # the real environment wins
MODEL = int(E.get("MOCK_MODEL", "4096"))
ALIGN = float(E.get("MOCK_ALIGN", "1.0"))
PRINT_T = float(E.get("MOCK_PRINT", "0.5"))
FEED_T = float(E.get("MOCK_FEED", "0.2"))
GAP = float(E.get("MOCK_GAP", "0.0"))
COUNTER = E.get("MOCK_COUNTER", "physical")
MTU = int(E.get("MOCK_MTU", "244"))
CHUNK = int(E.get("MOCK_CHUNK", "0"))
MTU_LATE = float(E.get("MOCK_MTU_LATE", "0"))
ABSENT_SCANS = int(E.get("MOCK_ABSENT_SCANS", "0"))
DROP_AT_LABEL = int(E.get("MOCK_DROP_AT_LABEL", "-1"))
DROP_AT_PACKET = int(E.get("MOCK_DROP_AT_PACKET", "-1"))
DROP_AFTER_LABEL = int(E.get("MOCK_DROP_AFTER_LABEL", "-1"))
DROP_MODE = E.get("MOCK_DROP_MODE", "abort")
ABSENT_AFTER_DROP = int(E.get("MOCK_ABSENT_AFTER_DROP", "0"))
ERROR_AT_LABEL = int(E.get("MOCK_ERROR_AT_LABEL", "-1"))
ERROR_CODE = int(E.get("MOCK_ERROR_CODE", "1"))
ERROR_SECONDS = float(E.get("MOCK_ERROR_SECONDS", "2"))
MUTE_STATUS = int(E.get("MOCK_MUTE_STATUS", "0"))
DUMP_DIR = E.get("MOCK_DUMP_DIR", "")
BUFFER = int(E.get("MOCK_BUFFER", "0"))
EARLY_COUNTER = bool(E.get("MOCK_EARLY_COUNTER"))
FEED_STRETCH = float(E.get("MOCK_FEED_STRETCH", "1"))
STOP_AT_LENGTH = bool(E.get("MOCK_STOP_AT_LENGTH"))
REFUSE_TYPES = {int(t) for t in E.get("MOCK_REFUSE_TYPES", "").split(",") if t.strip()}


def frame(cmd, data=b""):
    data = bytes(data)
    c = cmd ^ len(data)
    for b in data:
        c ^= b
    return b"\x55\x55" + bytes((cmd, len(data))) + data + bytes((c,)) + b"\xaa\xaa"


class Printer:
    def __init__(self):
        self.r = dict(print_starts=0, print_start_totals=[], print_ends=0, page_ends=0,
                      set_page_size=[], bitmap_packets=0, labels_out=0, queued_at_disconnect=0,
                      alignments=0, scans=0, connects=0, drops=0, errors_sent=0, label_types=[], densities=[],
                      count_errors=0, speeds=[], writes=0, row_packets=0, phys=[],
                      page_writes=0, cut_by_end=0)
        self.printing = False
        self.in_page = False
        self.queue = []          # list of [page_no, copies_left]
        self.pages = 0
        self.progress = 0
        self.feed = 0
        self.aligning_until = 0.0
        self.error_until = 0.0
        self.cur_qty = 1
        self.page_no = 0
        self.engine = None
        self.client = None
        self.absent_left = ABSENT_SCANS
        self.dropped_label = False
        self.dropped_packet = False
        self.dropped_after = False
        self.error_done = False
        self.mute_left = MUTE_STATUS
        self.bitmap = []
        self.dumped = 0

    def ensure_engine(self):
        if self.engine is None or self.engine.done():
            self.engine = asyncio.get_running_loop().create_task(self.run())

    def drop(self):
        self.r["drops"] += 1
        self.absent_left = ABSENT_AFTER_DROP
        if self.client:
            self.client._drop()
        if DROP_MODE == "abort":
            self.queue.clear()
            self.progress = self.feed = 0

    def send_error(self, code):
        self.r["errors_sent"] += 1
        self.queue.clear()
        self.progress = self.feed = 0
        self.error_until = asyncio.get_running_loop().time() + ERROR_SECONDS
        if self.client:
            self.client._notify(frame(0xDB, bytes((code,))))

    async def run(self):
        loop = asyncio.get_running_loop()
        while True:
            if not self.queue or loop.time() < self.aligning_until:
                await asyncio.sleep(0.01)
                continue
            if ERROR_AT_LABEL >= 0 and not self.error_done and self.r["labels_out"] == ERROR_AT_LABEL:
                self.error_done = True
                self.send_error(ERROR_CODE)
                continue
            item = self.queue[0]
            self.progress = self.feed = 0
            self.printing = True
            if EARLY_COUNTER:
                self.pages += 1
            steps = 10
            aborted = False
            for i in range(1, steps + 1):
                await asyncio.sleep(PRINT_T / steps)
                if not self.queue:            # task aborted (drop/error)
                    aborted = True
                    break
                self.progress = i * 10
                if (i == steps // 2 and DROP_AT_LABEL >= 0 and not self.dropped_label
                        and self.r["labels_out"] == DROP_AT_LABEL):
                    self.dropped_label = True
                    self.drop()
                    if not self.queue:
                        aborted = True
                        break
            if aborted:
                self.printing = False
                continue
            for i in range(1, steps + 1):
                await asyncio.sleep(FEED_T / steps)
                self.feed = i * 10
            self.r["labels_out"] += 1
            self.printing = False
            item[1] -= 1
            last_copy = item[1] == 0
            if last_copy:
                self.queue.pop(0)
            if (COUNTER == "physical" or last_copy) and not EARLY_COUNTER:
                self.pages += 1
            if DROP_AFTER_LABEL >= 0 and not self.dropped_after and self.r["labels_out"] == DROP_AFTER_LABEL:
                self.dropped_after = True   # drop before the backend could poll the new count
                self.drop()
            if self.queue and GAP:
                await asyncio.sleep(GAP)   # visible 100/100 between copies

    def handle(self, cmd, data):
        loop = asyncio.get_running_loop()
        if cmd == 0xC1: return frame(0xC2, b"\x01")
        if cmd == 0xA5: return frame(0xB5, b"\x01")
        if cmd == 0x40:
            sub = data[0]
            return frame(0x40 + sub, MODEL.to_bytes(2, "big") if sub == 0x08 else b"\x01")
        if cmd == 0xDC: return frame(0xD9, b"\x01")
        if cmd == 0x21:
            self.r["densities"].append(data[0])
            return frame(0x31, b"\x01")
        if cmd == 0x22:
            self.r["speeds"].append(data[0])
            return None if E.get("MOCK_NO_SPEED") else frame(0x32, b"\x01")
        if cmd == 0x23:
            self.r["label_types"].append(data[0])
            if data[0] in REFUSE_TYPES:
                self.r["errors_sent"] += 1
                return frame(0xDB, b"\x11")
            return frame(0x33, b"\x01")
        if cmd == 0x01:
            if loop.time() < self.error_until:
                self.r["errors_sent"] += 1
                return frame(0xDB, bytes((ERROR_CODE,)))
            total = int.from_bytes(data[:2], "big")
            self.r["print_starts"] += 1
            self.r["alignments"] += 1
            self.r["print_start_totals"].append(total)
            self.queue.clear()
            self.pages = self.progress = self.feed = 0
            self.aligning_until = loop.time() + ALIGN
            return frame(0x02, b"\x01")
        if cmd == 0x03:
            if BUFFER and self.queued() >= BUFFER:
                self.r["delayed_page_starts"] = self.r.get("delayed_page_starts", 0) + 1
                loop.create_task(self.answer_when_room(frame(0x04, b"\x01")))
                return None
            return frame(0x04, b"\x01")
        if cmd == 0x13:
            rows, cols, qty = (int.from_bytes(data[i:i+2], "big") for i in (0, 2, 4))
            self.cur_qty = qty
            self.bitmap = [bytes(48)] * rows
            self.r["set_page_size"].append([rows, cols, qty])
            self.in_page = True
            return frame(0x14, b"\x01")
        if cmd in (0x84, 0x85):
            self.r["bitmap_packets"] += 1
            self.r["row_packets"] += cmd == 0x85
            y = int.from_bytes(data[:2], "big")
            run = data[2] if cmd == 0x84 else data[5]
            row = bytes(48) if cmd == 0x84 else bytes(data[6:54])
            if cmd == 0x85:
                # The B1 expects the black-dot count of each third of the head.
                expected = [sum(bin(b).count("1") for b in row[k * 16:(k + 1) * 16]) for k in range(3)]
                if list(data[2:5]) != expected:
                    self.r["count_errors"] += 1
            for i in range(y, min(y + run, len(self.bitmap))):
                self.bitmap[i] = row
            if DROP_AT_PACKET >= 0 and not self.dropped_packet and self.r["bitmap_packets"] >= DROP_AT_PACKET:
                self.dropped_packet = True
                self.drop()
            return None
        if cmd == 0xE3:
            self.r["page_ends"] += 1
            self.r["phys"].append(self.physical_extent())
            self.in_page = False
            if DUMP_DIR:
                self.dumped += 1
                with open(os.path.join(DUMP_DIR, f"page-{time.time_ns()}-{self.dumped}.pbm"), "wb") as f:
                    f.write(f"P4\n384 {len(self.bitmap)}\n".encode() + b"".join(self.bitmap))
            self.page_no += 1
            self.queue.append([self.page_no, self.cur_qty])
            return frame(0xE4, b"\x01")
        if cmd == 0xA3:
            if self.mute_left > 0:
                self.mute_left -= 1
                return None
            return frame(0xB3, self.pages.to_bytes(2, "big") + bytes((self.progress, self.feed)) + b"\x00" * 4)
        if cmd == 0xF3:
            self.r["print_ends"] += 1
            if self.printing or self.queue:
                # PrintEnd wins over what is not printed yet: the label is cut.
                self.r["cut_by_end"] += 1
                self.queue.clear()
            return frame(0xF4, b"\x01")
        return None

    def physical_extent(self):
        """Where ink lands on the paper, in nominal rows: [first, last, length].

        Each image row moves the paper FEED_STRETCH rows; with STOP_AT_LENGTH
        the printer stops once the paper has moved the page length."""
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

    def queued(self):
        return sum(c for _, c in self.queue)

    async def answer_when_room(self, resp):
        client = self.client
        while self.queued() >= BUFFER:
            await asyncio.sleep(0.01)
        if client is not None and self.client is client:
            client._notify(resp)

    def write_report(self):
        self.r["queued_at_disconnect"] = sum(c for _, c in self.queue)
        path = E.get("MOCK_REPORT")
        if path:
            with open(path, "w") as f:
                json.dump(self.r, f)


PRINTER = Printer()
atexit.register(PRINTER.write_report)


class _Char:
    uuid = "bef8d6c9-9c21-4c9e-b632-bd58c1009f9f"

    @property
    def max_write_without_response_size(self):
        connected = getattr(PRINTER, "connected_at", None)
        if MTU_LATE and (connected is None or time.monotonic() - connected < MTU_LATE):
            return 20
        return MTU


class _Service:
    def get_characteristic(self, uuid):
        return _Char() if uuid == _Char.uuid else None


class _Services:
    def get_service(self, uuid):
        return _Service() if uuid == "e7810a71-73ae-499d-8c15-faa9aef0c3f2" else None


class _Device:
    def __init__(self, address):
        self.address = address
        self.name = "B1-MOCK"


class BleakScanner:
    @staticmethod
    async def find_device_by_address(address, timeout=10.0):
        PRINTER.r["scans"] += 1
        if PRINTER.absent_left > 0:
            PRINTER.absent_left -= 1
            await asyncio.sleep(min(timeout, 0.2))
            return None
        await asyncio.sleep(0.05)
        return _Device(address)

    @staticmethod
    async def discover(timeout=5.0, return_adv=False):
        class Adv:
            def __init__(self, name): self.local_name = name; self.service_uuids = []
        found = {}
        for item in filter(None, E.get("MOCK_DEVICES", "").split(";")):
            address, _, name = item.partition("=")
            dev = _Device(address); dev.name = name
            found[address] = (dev, Adv(name))
        return found


class BleakClient:
    def __init__(self, device, timeout=10.0, disconnected_callback=None):
        self.device = device
        self.is_connected = False
        self.services = _Services()
        self.cb = None
        self.rx = bytearray()
        self.disconnected_callback = disconnected_callback
        self.dropped = False

    async def connect(self):
        await asyncio.sleep(0.05)
        self.is_connected = True
        PRINTER.r["connects"] += 1
        PRINTER.connected_at = time.monotonic()
        PRINTER.client = self
        PRINTER.ensure_engine()

    def _drop(self):
        self.dropped = True
        self.is_connected = False
        if PRINTER.client is self:
            PRINTER.client = None
        if self.disconnected_callback:
            asyncio.get_running_loop().call_soon(self.disconnected_callback, self)

    def _notify(self, data):
        if self.dropped or not self.cb:
            return
        loop = asyncio.get_running_loop()
        step = CHUNK or len(data)
        for n, i in enumerate(range(0, len(data), step)):
            loop.call_later(0.004 + 0.002 * n, self._deliver, bytearray(data[i:i + step]))

    def _deliver(self, data):
        if not self.dropped and self.cb:
            self.cb(_Char(), data)

    async def start_notify(self, char, cb):
        self.cb = cb

    async def stop_notify(self, char):
        if self.dropped:
            raise BleakError("Not connected")
        self.cb = None

    async def write_gatt_char(self, char, data, response=False):
        if self.dropped or not self.is_connected:
            raise BleakError("Not connected")
        assert len(data) <= MTU, f"write of {len(data)} bytes exceeds MTU {MTU}"
        PRINTER.r["writes"] += 1
        PRINTER.r["page_writes"] += PRINTER.in_page   # writes carrying image rows (+ PageEnd)
        self.rx.extend(data)
        while True:
            pos = self.rx.find(b"\x55\x55")
            if pos < 0:
                self.rx[:] = self.rx[-1:] if self.rx.endswith(b"\x55") else b""
                return
            del self.rx[:pos]
            if len(self.rx) < 7: return
            size = self.rx[3]
            if len(self.rx) < size + 7: return
            raw = bytes(self.rx[:size + 7]); del self.rx[:size + 7]
            resp = PRINTER.handle(raw[2], raw[4:4 + size])
            if self.dropped:
                return
            if resp:
                self._notify(resp)

    async def disconnect(self):
        self.is_connected = False
        if PRINTER.client is self:
            PRINTER.client = None
        PRINTER.write_report()
