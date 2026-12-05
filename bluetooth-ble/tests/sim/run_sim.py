"""Run the backend against a simulated NIIMBOT B1 (no printer or Bluetooth needed).

    python3 tests/sim/run_sim.py

Each scenario feeds PBM pages to backend/niimbotble the way CUPS does and
checks the labels the simulated printer produced, the backend exit code and,
where it matters, how many print tasks (alignments) were needed. Scenarios
cover copies, lost connections, a printer that is asleep or disappears,
printer errors, a job restarted by CUPS and cancellation.
"""
import json, os, signal, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend" / "niimbotble"
FAKE_BLEAK = Path(__file__).resolve().parent / "fake_bleak"
W, H, STRIDE = 384, 240, 48
FAST = dict(NIIMBOT_SCAN_TIMEOUT=1, NIIMBOT_SCAN_PAUSE=0.2, NIIMBOT_SCAN_PAUSE_LONG=0.5,
            NIIMBOT_ERROR_PAUSE=0.5, MOCK_ALIGN=0.4, MOCK_PRINT=0.4, MOCK_FEED=0.1)


def page(seed):
    rows = []
    for y in range(H):
        if 40 <= y < 200:
            rows.append(bytes(((seed * 37 + (y // 10) * 11 + x) * 13) & 0xFF if 4 <= x < 44 else 0
                              for x in range(STRIDE)))
        else:
            rows.append(bytes(STRIDE))
    return rows


def pbm(pages):
    return b"".join(f"P4\n{W} {H}\n".encode() + b"".join(rows) for rows in pages)


def start(pages, copies, tmpdir, raw=False, job_id="1", opts="Density=3 LabelType=Gap", **env_over):
    data = pbm(pages)
    report = os.path.join(tmpdir, f"report-{time.monotonic_ns()}.json")
    env = dict(os.environ, DEVICE_URI="niimbotble://08-06-04-5A-C0-23", PYTHONPATH=str(FAKE_BLEAK),
               MOCK_REPORT=report, TMPDIR=tmpdir,
               MOCK_ENV_FILE=os.path.join(tmpdir, "no-mock-env-file"))   # only the settings below
    env.update({k: str(v) for k, v in {**FAST, **env_over}.items()})
    args = [sys.executable, str(BACKEND), job_id, "user", "label", str(copies), opts]
    if raw:
        job = os.path.join(tmpdir, "job.pbm")
        Path(job).write_bytes(data)
        args.append(job)
        data = b""
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    p.stdin.write(data)
    p.stdin.close()
    return p, report


def finish(p, report, t0):
    err = p.stderr.read().decode()
    rc = p.wait(timeout=300)
    r = json.loads(Path(report).read_text()) if os.path.exists(report) else {}
    return rc, time.monotonic() - t0, r, err


def run(pages, copies, raw=False, tmpdir=None, **env):
    own = tmpdir is None
    tmpdir = tmpdir or tempfile.mkdtemp()
    t0 = time.monotonic()
    opts = env.pop("OPTS", "Density=3 LabelType=Gap")
    # Scenarios from before 1.0.0 assume no length correction and no start
    # feed; options given first win, so these only fill in what is missing.
    # DEFAULTS=1 runs with the driver's real defaults (LengthScale 50 %, 5 mm).
    if not env.pop("DEFAULTS", None):
        opts += " LengthScale=100 StartFeed=0"
    p, report = start(pages, copies, tmpdir, raw, opts=opts, **env)
    res = finish(p, report, t0)
    if own:
        subprocess.run(["rm", "-rf", tmpdir])
    return res


A, B = page(1), page(2)
OK, CANCEL, RETRY_CURRENT = 0, 5, 7
# name, pages CUPS delivers, argv[4] copies, raw?, env, expected {labels, rc, starts}
SCENARIOS = [
    ("1 label, 1 copy", [A], 1, False, {}, dict(labels=1, rc=OK, starts=[1])),
    ("3 copies delivered by CUPS as 3 pages", [A] * 3, 3, False, {}, dict(labels=3, rc=OK, starts=[3])),
    ("5 copies delivered by CUPS as 5 pages", [A] * 5, 5, False, {}, dict(labels=5, rc=OK, starts=[5])),
    ("filters did not copy: 1 page, 4 copies", [A], 4, False, {}, dict(labels=4, rc=OK, starts=[4])),
    ("raw job (file in argv[6]), 3 copies", [A], 3, True, {}, dict(labels=3, rc=OK, starts=[3])),
    ("A B A B (collated), 2 copies", [A, B, A, B], 2, False, {}, dict(labels=4, rc=OK, starts=[4])),
    ("A A B B (uncollated), 2 copies", [A, A, B, B], 2, False, {}, dict(labels=4, rc=OK, starts=[4])),
    ("page counter counts pages, not copies", [A] * 3, 3, False, {"MOCK_COUNTER": "logical"},
     dict(labels=3, rc=OK, starts=[3])),
    ("printer pauses 0.4 s at 100% between copies", [A] * 4, 4, False, {"MOCK_GAP": 0.4},
     dict(labels=4, rc=OK, starts=[4])),
    ("BLE notifications split into 1-byte pieces", [A] * 2, 2, False, {"MOCK_CHUNK": 1},
     dict(labels=2, rc=OK, starts=[2])),
    # --- connection handling ---
    ("printer asleep at job start, found on the 4th scan", [A] * 2, 2, False, {"MOCK_ABSENT_SCANS": 3},
     dict(labels=2, rc=OK, starts=[2])),
    ("link drops on label 3 of 5, printer aborts the task", [A] * 5, 5, False,
     {"MOCK_DROP_AT_LABEL": 2, "MOCK_DROP_MODE": "abort"}, dict(labels=5, rc=OK, starts=[5, 3])),
    ("link drops on label 3 of 5, printer keeps printing", [A] * 5, 5, False,
     {"MOCK_DROP_AT_LABEL": 2, "MOCK_DROP_MODE": "continue"}, dict(labels=5, rc=OK, starts=[5])),
    ("link drops the instant label 2 of 4 comes out", [A] * 4, 4, False, {"MOCK_DROP_AFTER_LABEL": 2},
     dict(labels=4, rc=OK, starts=[4, 2])),
    ("link drops the instant the last label comes out", [A] * 3, 3, False, {"MOCK_DROP_AFTER_LABEL": 3},
     dict(labels=3, rc=OK, starts=[3])),
    ("link drops while sending the bitmap", [A, B], 1, False, {"MOCK_DROP_AT_PACKET": 25},
     dict(labels=2, rc=OK, starts=[2, 2])),
    ("printer vanishes after a drop, back after 4 scans", [A] * 4, 4, False,
     {"MOCK_DROP_AT_LABEL": 1, "MOCK_ABSENT_AFTER_DROP": 4}, dict(labels=4, rc=OK, starts=[4, 3])),
    ("two status requests unanswered", [A] * 2, 2, False, {"MOCK_MUTE_STATUS": 2},
     dict(labels=2, rc=OK, starts=[2])),
    ("printer never appears: job handed back to CUPS", [A], 1, False,
     {"MOCK_ABSENT_SCANS": 999, "NIIMBOT_WAIT_WINDOW": 3}, dict(labels=0, rc=RETRY_CURRENT, starts=[])),
    # --- printer errors ---
    ("cover opened on label 2 of 3, closed 1.5 s later", [A] * 3, 3, False,
     {"MOCK_ERROR_AT_LABEL": 1, "MOCK_ERROR_CODE": 1, "MOCK_ERROR_SECONDS": 1.5},
     dict(labels=3, rc=OK, starts=[3, 2])),
    ("labels ran out on label 3 of 4, reloaded", [A] * 4, 4, False,
     {"MOCK_ERROR_AT_LABEL": 2, "MOCK_ERROR_CODE": 2, "MOCK_ERROR_SECONDS": 1},
     dict(labels=4, rc=OK, starts=[4, 2])),
    # --- continuous paper (0.2.8) ---
    ("continuous paper, 3 copies: 5 mm before the first only, nothing after", [A] * 3, 3, False,
     {"OPTS": "LabelType=Continuous StartFeed=5"},
     dict(labels=3, rc=OK, starts=[3], types=[3], pages=[[280, 384, 1], [240, 384, 2]])),
    ("continuous paper, fit content (blank space trimmed)", [A] * 2, 2, False,
     {"OPTS": "LabelType=Continuous ContinuousLength=Content"},
     dict(labels=2, rc=OK, starts=[2], types=[3], pages=[[176, 384, 2]])),
    ("continuous paper, StartFeed 0: labels back to back", [A] * 2, 2, False,
     {"OPTS": "LabelType=Continuous StartFeed=0"}, dict(labels=2, rc=OK, starts=[2], pages=[[240, 384, 2]])),
    ("gap labels never get the start feed", [A] * 2, 2, False, {"OPTS": "LabelType=Gap StartFeed=5"},
     dict(labels=2, rc=OK, starts=[2], types=[1], pages=[[240, 384, 2]])),
    ("an old queue's EndFeed option is ignored", [A] * 2, 2, False,
     {"OPTS": "LabelType=Continuous EndFeed=8 StartFeed=0"},
     dict(labels=2, rc=OK, starts=[2], pages=[[240, 384, 2]])),
    ("length correction 90%, mode Keep: page length kept", [A], 1, False,
     {"OPTS": "LabelType=Gap LengthScale=90"}, dict(labels=1, rc=OK, pages=[[240, 384, 1]])),
    ("length correction 90%, mode Shorten: shorter page", [A], 1, False,
     {"OPTS": "LabelType=Gap LengthScale=90 LengthMode=Shorten"}, dict(labels=1, rc=OK, pages=[[216, 384, 1]])),
    ("continuous: link drops on copy 3 of 4, resumes with the start feed again", [A] * 4, 4, False,
     {"OPTS": "LabelType=Continuous StartFeed=5", "MOCK_DROP_AT_LABEL": 2},
     dict(labels=4, rc=OK, starts=[4, 2], pages=[[280, 384, 1], [240, 384, 3], [280, 384, 1], [240, 384, 1]])),
    ("B1 enforcing RFID refuses continuous paper", [A], 1, False,
     {"OPTS": "LabelType=Continuous", "MOCK_REFUSE_TYPES": "3"}, dict(labels=0, rc=CANCEL, starts=[])),
    # --- 0.2.9 ---
    ("print speed 1 requested", [A] * 2, 2, False, {"OPTS": "LabelType=Gap PrintSpeed=1"},
     dict(labels=2, rc=OK, starts=[2], speeds=[1])),
    ("printer ignores the speed command: still prints", [A], 1, False,
     {"OPTS": "LabelType=Gap PrintSpeed=1", "MOCK_NO_SPEED": 1}, dict(labels=1, rc=OK, starts=[1])),
    ("speed not requested: command not sent", [A], 1, False, {}, dict(labels=1, rc=OK, speeds=[])),
    ("BLE packet size negotiated 1 s late: rows not split", [A] * 2, 2, False, {"MOCK_MTU_LATE": 1},
     dict(labels=2, rc=OK, unsplit=True)),
    ("cancelled with the printer button", [A] * 3, 3, False,
     {"MOCK_ERROR_AT_LABEL": 1, "MOCK_ERROR_CODE": 5}, dict(labels=1, rc=CANCEL, starts=[3])),
    ("printer refuses the label type (fatal)", [A] * 2, 2, False,
     {"MOCK_ERROR_AT_LABEL": 0, "MOCK_ERROR_CODE": 0x11}, dict(labels=0, rc=CANCEL, starts=[2])),
    # --- 0.2.10 ---
    ("continuous, 8 copies, printer answers the second page only when its buffer frees",
     [A] * 8, 8, False, {"OPTS": "LabelType=Continuous StartFeed=5", "MOCK_BUFFER": 1, "MOCK_PRINT": 0.6},
     dict(labels=8, rc=OK, starts=[8], pages=[[280, 384, 1], [240, 384, 7]], drops=0)),
    ("link drops while sending page 2, printer keeps printing page 1", [A, B], 1, False,
     {"MOCK_DROP_AT_PACKET": 25, "MOCK_DROP_MODE": "continue", "MOCK_PRINT": 3},
     dict(labels=2, rc=OK, starts=[2, 1])),
    ("small page buffer, 6 different labels", [A, B] * 3, 1, False, {"MOCK_BUFFER": 1},
     dict(labels=6, rc=OK, starts=[6], drops=0)),
    # --- 0.2.11: printer firmware that feeds 2 rows of paper per image row ---
    ("2x feed, stops at label length, no correction: label cut", [A], 1, False,
     {"MOCK_FEED_STRETCH": 2, "MOCK_STOP_AT_LENGTH": 1},
     dict(labels=1, rc=OK, pages=[[240, 384, 1]], phys=[[80, 240, 240]])),
    ("2x feed, stops at label length, LengthScale 50 Keep: whole label", [A], 1, False,
     {"OPTS": "LengthScale=50 LengthMode=Keep", "MOCK_FEED_STRETCH": 2, "MOCK_STOP_AT_LENGTH": 1},
     dict(labels=1, rc=OK, pages=[[240, 384, 1]], phys=[[40, 200, 240]])),
    ("2x feed, prints every row, LengthScale 50 Shorten: whole label", [A], 1, False,
     {"OPTS": "LengthScale=50 LengthMode=Shorten", "MOCK_FEED_STRETCH": 2},
     dict(labels=1, rc=OK, pages=[[120, 384, 1]], phys=[[40, 200, 240]])),
    ("continuous, LengthScale 50 Keep: start feed page keeps its length", [A] * 2, 2, False,
     {"OPTS": "LabelType=Continuous LengthScale=50 LengthMode=Keep StartFeed=8"},
     dict(labels=2, rc=OK, pages=[[304, 384, 1], [240, 384, 1]])),
    ("continuous, LengthScale 50 Shorten: page and start feed halved", [A] * 2, 2, False,
     {"OPTS": "LabelType=Continuous LengthScale=50 LengthMode=Shorten StartFeed=8"},
     dict(labels=2, rc=OK, pages=[[152, 384, 1], [120, 384, 1]])),
    ("fast transfer: several rows per Bluetooth write", [A, B] * 2, 1, False, {},
     dict(labels=4, rc=OK, starts=[4], writes="fewer")),
    ("compatible transfer: one row per write", [A, B] * 2, 1, False, {"OPTS": "BleTransfer=Compatible"},
     dict(labels=4, rc=OK, starts=[4], writes="one-per-packet")),
    ("page counter runs ahead of the paper: task not closed early", [A] * 3, 3, False,
     {"MOCK_EARLY_COUNTER": 1}, dict(labels=3, rc=OK, starts=[3], cut=0)),
    ("2x feed, prints every row, mode Keep: blank padding doubles the paper", [A], 1, False,
     {"OPTS": "LengthScale=50 LengthMode=Keep", "MOCK_FEED_STRETCH": 2},
     dict(labels=1, rc=OK, pages=[[240, 384, 1]], phys=[[40, 200, 480]])),
    # --- 1.0.0: production defaults (LengthScale 50 % once, 5 mm before the first label) ---
    ("defaults, gap labels 50x30: 50 % applied once, 2x printer -> true size", [A] * 2, 2, False,
     {"DEFAULTS": 1, "MOCK_FEED_STRETCH": 2, "MOCK_STOP_AT_LENGTH": 1},
     dict(labels=2, rc=OK, starts=[2], types=[1], pages=[[240, 384, 2]], phys=[[40, 200, 240]])),
    ("defaults, continuous: 5 mm before the first label on paper, no feed after", [A], 1, False,
     {"DEFAULTS": 1, "OPTS": "LabelType=Continuous", "MOCK_FEED_STRETCH": 2, "MOCK_STOP_AT_LENGTH": 1},
     dict(labels=1, rc=OK, pages=[[280, 384, 1]], phys=[[80, 240, 280]])),
    ("defaults, Shorten on a printer that prints every row: true size", [A], 1, False,
     {"DEFAULTS": 1, "OPTS": "LabelType=Continuous LengthMode=Shorten", "MOCK_FEED_STRETCH": 2},
     dict(labels=1, rc=OK, pages=[[140, 384, 1]], phys=[[80, 240, 280]])),
    ("job over 65535 labels is cancelled before connecting", [A, B] * 3 + [A], 9999, True, {},
     dict(labels=0, rc=CANCEL, starts=[], connects=0)),
]


def check(name, rc, dt, r, err, exp):
    labels = r.get("labels_out", 0) + r.get("queued_at_disconnect", 0)
    ok = rc == exp["rc"] and labels == exp["labels"] and r.get("count_errors", 0) == 0
    if "starts" in exp:
        ok &= r.get("print_start_totals", []) == exp["starts"]
    if "types" in exp:
        ok &= sorted(set(r.get("label_types", []))) == exp["types"]
    if "pages" in exp:
        ok &= r.get("set_page_size", []) == exp["pages"]
    if "cut" in exp:
        ok &= r.get("cut_by_end", 0) == exp["cut"]
    if "phys" in exp:
        ok &= r.get("phys", []) == exp["phys"]
    if exp.get("writes") == "fewer":
        ok &= r.get("page_writes", 0) * 2 < r.get("bitmap_packets", 0)
    if exp.get("writes") == "one-per-packet":
        ok &= r.get("page_writes", 0) >= r.get("bitmap_packets", 0)
    if "connects" in exp:
        ok &= r.get("connects", 0) == exp["connects"]
    if "drops" in exp:
        # no reconnection: the backend never gave up on a slow but healthy printer
        ok &= r.get("connects", 0) == 1
    if "speeds" in exp:
        ok &= r.get("speeds", []) == exp["speeds"]
    if exp.get("unsplit"):
        # every row packet went out in one BLE write (61 bytes <= 244)
        ok &= r.get("writes", 0) < r.get("bitmap_packets", 0) + 40
    print(f"{'OK  ' if ok else 'FAIL'} {name}: labels={labels}/{exp['labels']} rc={rc} "
          f"tasks={r.get('print_start_totals')} pages={r.get('set_page_size') if 'pages' in exp else '-'} "
          f"scans={r.get('scans')} count_errors={r.get('count_errors', 0)}"
          + (f" ink={r.get('phys')}" if "phys" in exp else "")
          + (f" row writes={r.get('page_writes')}/packets={r.get('bitmap_packets')}" if "writes" in exp else "")
          + f" {dt:.1f}s")
    if not ok:
        print("     " + "\n     ".join(err.strip().splitlines()[-12:]))
    return ok


def scenario_restart():
    """Printer disappears mid-job; CUPS restarts the job later: no reprints."""
    tmp = tempfile.mkdtemp()
    try:
        rc1, dt1, r1, err1 = run([A] * 5, 5, tmpdir=tmp, MOCK_DROP_AT_LABEL=2, MOCK_ABSENT_AFTER_DROP=999,
                                 NIIMBOT_WAIT_WINDOW=3)
        ok1 = check("restart 1/2: printer gone after 2 of 5 labels", rc1, dt1, r1, err1,
                    dict(labels=2, rc=RETRY_CURRENT, starts=[5]))
        rc2, dt2, r2, err2 = run([A] * 5, 5, tmpdir=tmp)
        ok2 = check("restart 2/2: CUPS restarts the job, only 3 printed", rc2, dt2, r2, err2,
                    dict(labels=3, rc=OK, starts=[3]))
        leftovers = [n for n in os.listdir(tmp) if n.startswith("niimbotble-job")]
        if leftovers:
            print(f"FAIL progress file not removed after success: {leftovers}")
        return ok1 and ok2 and not leftovers
    finally:
        subprocess.run(["rm", "-rf", tmp])


def scenario_sigterm():
    """CUPS cancels the job (SIGTERM) mid-print: prompt, clean exit, task ended."""
    tmp = tempfile.mkdtemp()
    try:
        t0 = time.monotonic()
        p, report = start([A] * 5, 5, tmp, MOCK_PRINT=1.5)
        time.sleep(3.0)
        p.send_signal(signal.SIGTERM)
        t_sig = time.monotonic()
        rc, _, r, err = finish(p, report, t0)
        dt = time.monotonic() - t_sig
        ok = rc == 0 and dt < 5 and r.get("print_ends", 0) >= 1
        print(f"{'OK  ' if ok else 'FAIL'} cancelled by CUPS (SIGTERM) mid-print: rc={rc} "
              f"exit {dt:.1f}s after signal, PrintEnd sent={r.get('print_ends', 0) >= 1}")
        if not ok:
            print("     " + "\n     ".join(err.strip().splitlines()[-8:]))
        return ok
    finally:
        subprocess.run(["rm", "-rf", tmp])


def main():
    failures = 0
    for name, pages, copies, raw, env, exp in SCENARIOS:
        rc, dt, r, err = run(pages, copies, raw, **env)
        failures += not check(name, rc, dt, r, err, exp)
    failures += not scenario_restart()
    failures += not scenario_sigterm()
    print("all scenarios passed" if not failures else f"{failures} scenario(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
