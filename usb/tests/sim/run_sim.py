#!/usr/bin/env python3
"""USB backend scenarios against the fake B1 on a pseudo-terminal (fake_b1_usb.py).

Each scenario starts the fake printer (fake sysfs + /dev link to a pty), runs
the real backend as CUPS would (DEVICE_URI, argv, PBM pages on stdin) and
checks the printer's report: labels printed, print tasks, pages sent, etc.
usage: python3 tests/sim/run_sim.py [name-prefix]
"""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent.parent / "backend" / "niimbotusb"
FAKE = HERE / "fake_b1_usb.py"
OK, FAILED, STOP, CANCEL = 0, 1, 4, 5

FAST = dict(NIIMBOT_WAIT_WINDOW="60", NIIMBOT_SCAN_PAUSE="0.3", NIIMBOT_SCAN_PAUSE_LONG="0.5",
            NIIMBOT_ERROR_PAUSE="0.5", NIIMBOT_STALL_TIMEOUT="20", NIIMBOT_IDLE_DONE="1.0")


def page(seed, rows=240):
    """A label: 40 blank rows, 160 rows with a pattern depending on seed, 40 blank."""
    out = []
    for y in range(rows):
        if 40 <= y < rows - 40:
            out.append(bytes(((seed * 37 + y // 10 * 11 + x) % 256) for x in range(48)))
        else:
            out.append(bytes(48))
    return out


def pbm(pages):
    return b"".join(f"P4\n384 {len(p)}\n".encode() + b"".join(p) for p in pages)


A, B, C = page(1), page(2), page(3)
TALL = page(4, rows=320)       # a 48 x 40 mm custom size


def start_fake(root, env):
    fenv = dict(os.environ, **{k: str(v) for k, v in env.items() if k.startswith("MOCK_")})
    fenv["MOCK_REPORT"] = str(root / "report.json")
    proc = subprocess.Popen([sys.executable, str(FAKE), str(root / "fake")], env=fenv)
    if not env.get("MOCK_PLUG_AFTER"):
        for _ in range(100):
            if (root / "fake" / "ready").exists():
                break
            time.sleep(0.05)
    return proc


def backend_env(root, uri, extra=None):
    env = dict(os.environ, DEVICE_URI=uri, TMPDIR=str(root), **FAST,
               NIIMBOT_USB_SYSFS=str(root / "fake" / "sys"), NIIMBOT_USB_DEVDIR=str(root / "fake" / "dev"))
    env.pop("PPD", None)
    env.update(extra or {})
    return env


def run(pages, copies, raw=False, uri="niimbotusb://B1?serial=B1TEST0001", opts=None, defaults=False,
        concurrent=0, **env):
    root = Path(tempfile.mkdtemp())
    opts = opts if opts is not None else "Density=3 LabelType=Gap"
    if not defaults:
        opts += " LengthScale=100 StartFeed=0"
    fake = start_fake(root, env)
    data = pbm(pages)
    procs = []
    for job in range(1 + concurrent):
        args = [sys.executable, str(BACKEND), str(10 + job), "user", "title", str(copies), opts]
        if raw:
            f = root / f"job{job}.pbm"
            f.write_bytes(data)
            args.append(str(f))
        p = subprocess.Popen(args, env=backend_env(root, uri), stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        procs.append(p)
    t0 = time.monotonic()
    results = []
    for p in procs:
        out, err = p.communicate(None if raw else data, timeout=180)
        results.append((p.returncode, err.decode()))
    dt = time.monotonic() - t0
    time.sleep(0.3)
    fake.terminate()
    fake.wait(timeout=10)
    report = json.loads((root / "report.json").read_text())
    leftovers = list(root.glob("niimbotusb-job*"))
    subprocess.run(["rm", "-rf", str(root)])
    return results, dt, report, leftovers


SCENARIOS = [
    # name, pages, copies, raw, run kwargs, expectations
    ("one label", [A], 1, False, {}, dict(labels=1, rc=OK, starts=[1], pages=[[240, 384, 1]])),
    ("three different labels, one print task", [A, B, C], 1, False, {},
     dict(labels=3, rc=OK, starts=[3], pages=[[240, 384, 1]] * 3)),
    ("one label, 4 copies: sent once with a hardware count (no N x N)", [A], 4, False, {},
     dict(labels=4, rc=OK, starts=[4], pages=[[240, 384, 4]])),
    ("raw file, 2 pages x 3 copies, collated", [A, B], 3, True, {},
     dict(labels=6, rc=OK, starts=[6], pages=[[240, 384, 1]] * 6)),
    ("custom size 48 x 40 mm", [TALL], 1, False, {}, dict(labels=1, rc=OK, pages=[[320, 384, 1]])),
    ("defaults, gap labels: LengthScale 50 % applied once (Keep)", [A], 2, False,
     dict(defaults=True), dict(labels=2, rc=OK, starts=[2], types=[1], pages=[[240, 384, 2]],
                               phys=[[20, 100, 240]])),
    ("defaults, continuous: 5 mm before the first label only", [A], 3, False,
     dict(defaults=True, opts="LabelType=Continuous"),
     dict(labels=3, rc=OK, starts=[3], types=[3], pages=[[280, 384, 1], [240, 384, 2]])),
    ("density 5 and print speed 1 reach the printer", [A], 1, False,
     dict(opts="Density=5 PrintSpeed=1"), dict(labels=1, rc=OK, densities=[5], speeds=[1])),
    ("explicit device node URI", [A], 1, False, dict(uri="DEVICE"), dict(labels=1, rc=OK)),
    ("first B1 found (no serial in the URI)", [A], 1, False, dict(uri="niimbotusb://B1"), dict(labels=1, rc=OK)),
    ("invalid URI stops the queue", [A], 1, False, dict(uri="niimbotusb://foo"), dict(labels=0, rc=STOP)),
    ("wrong printer model: nothing printed", [A], 1, False, dict(MOCK_MODEL=4097),
     dict(labels=0, rc=FAILED, starts=[])),
    # --- waiting and disconnections ---
    ("printer plugged in 2 s after the job started", [A], 1, False, dict(MOCK_PLUG_AFTER=2),
     dict(labels=1, rc=OK, starts=[1])),
    ("printer switched off (no answer) for the first 2 attempts", [A], 1, False,
     dict(MOCK_SILENT_CONNECTS=2), dict(labels=1, rc=OK, starts=[1], connects=1)),
    ("cable unplugged during label 2 of 3, plugged back: resumes", [A], 3, False,
     dict(MOCK_UNPLUG_AT_LABEL=1), dict(labels=3, rc=OK, starts=[3, 2], unplugs=1)),
    ("cable unplugged while sending rows, plugged back: resumes", [A, B, C], 1, False,
     dict(MOCK_UNPLUG_AT_PACKET=20), dict(labels=3, rc=OK, unplugs=1)),
    ("unplugged, printer keeps printing on battery: no label twice", [A], 3, False,
     dict(MOCK_UNPLUG_AT_LABEL=1, MOCK_UNPLUG_MODE="continue", MOCK_REPLUG_AFTER=0.3),
     dict(labels=3, rc=OK, unplugs=1)),
    ("cover opened on label 2, closed 1.5 s later: resumes", [A], 3, False,
     dict(MOCK_ERROR_AT_LABEL=1, MOCK_ERROR_CODE=1), dict(labels=3, rc=OK, starts=[3, 2])),
    ("cancelled with the printer button", [A], 3, False,
     dict(MOCK_ERROR_AT_LABEL=1, MOCK_ERROR_CODE=5), dict(labels=1, rc=CANCEL)),
    # --- resources ---
    ("two jobs at once: one waits for the device, both print", [A], 2, False, dict(concurrent=1),
     dict(labels=4, rc=OK, starts=[2, 2])),
]


def check(name, results, dt, r, leftovers, exp):
    ok = all(rc == exp["rc"] for rc, _ in results)
    labels = r.get("labels_out", 0)
    ok &= labels == exp["labels"]
    if "starts" in exp:
        ok &= r.get("print_start_totals") == exp["starts"]
    if "pages" in exp:
        ok &= r.get("set_page_size") == exp["pages"]
    if "types" in exp:
        ok &= sorted(set(r.get("label_types", []))) == exp["types"]
    if "phys" in exp:
        ok &= r.get("phys") == exp["phys"]
    if "densities" in exp:
        ok &= r.get("densities") == exp["densities"]
    if "speeds" in exp:
        ok &= r.get("speeds") == exp["speeds"]
    if "unplugs" in exp:
        ok &= r.get("unplugs") == exp["unplugs"]
    if "connects" in exp:
        ok &= r.get("connects") == exp["connects"]
    ok &= r.get("count_errors", 0) == 0 and r.get("cut_by_end", 0) == 0
    if exp["rc"] == OK:
        ok &= not leftovers        # progress files removed after a finished job
    print(f"{'OK  ' if ok else 'FAIL'} {name}: labels={labels}/{exp['labels']} "
          f"rc={[rc for rc, _ in results]} tasks={r.get('print_start_totals')} pages={r.get('set_page_size')} "
          f"unplugs={r.get('unplugs')} {dt:.1f}s")
    if not ok:
        for rc, err in results:
            print("     " + "\n     ".join(err.strip().splitlines()[-25:]))
    return ok


def main():
    prefix = sys.argv[1] if len(sys.argv) > 1 else ""
    failed = 0
    for name, pages, copies, raw, kwargs, exp in SCENARIOS:
        if not name.startswith(prefix):
            continue
        kwargs = dict(kwargs)
        if kwargs.get("uri") == "DEVICE":
            kwargs["uri"] = "DEVICE_PLACEHOLDER"
        results, dt, r, leftovers = run_scenario(pages, copies, raw, kwargs)
        failed += not check(name, results, dt, r, leftovers, exp)
    print("all scenarios passed" if not failed else f"{failed} scenario(s) FAILED")
    return 1 if failed else 0


def run_scenario(pages, copies, raw, kwargs):
    if kwargs.get("uri") == "DEVICE_PLACEHOLDER":
        # The explicit device URI needs the fake's path, known only once it runs.
        kwargs.pop("uri")
        return run_with_device_uri(pages, copies, raw, **kwargs)
    return run(pages, copies, raw, **kwargs)


def run_with_device_uri(pages, copies, raw, **kwargs):
    root = Path(tempfile.mkdtemp())
    fake = start_fake(root, kwargs)
    dev = root / "fake" / "dev" / "ttyACM0"
    opts = "Density=3 LabelType=Gap LengthScale=100 StartFeed=0"
    env = backend_env(root, f"niimbotusb://B1?device={dev}",
                      {"NIIMBOT_USB_SYSFS": str(root / "empty-sys")})   # discovery cannot help
    p = subprocess.run([sys.executable, str(BACKEND), "20", "user", "title", str(copies), opts],
                       input=pbm(pages), env=env, capture_output=True, timeout=120)
    time.sleep(0.3)
    fake.terminate()
    fake.wait(timeout=10)
    report = json.loads((root / "report.json").read_text())
    subprocess.run(["rm", "-rf", str(root)])
    return [(p.returncode, p.stderr.decode())], 0.0, report, []


if __name__ == "__main__":
    sys.exit(main())
