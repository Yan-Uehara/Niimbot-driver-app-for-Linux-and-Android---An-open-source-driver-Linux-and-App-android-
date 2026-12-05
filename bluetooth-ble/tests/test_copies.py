import importlib.machinery
import importlib.util
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend" / "niimbotble"
loader = importlib.machinery.SourceFileLoader("niimbotble_backend_copies", str(BACKEND))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)

A = [bytes([1]) * 48] * 10
B = [bytes([2]) * 48] * 10


def plan(pages, copies, from_file=False):
    return [(rows, qty) for rows, qty in module.plan_labels(pages, copies, from_file)]


def test_cups_copies_are_not_multiplied_again():
    # CUPS turned 3 copies into 3 identical pages: print 3, not 9,
    # as one page with a hardware copy count of 3.
    assert plan([A, A, A], 3) == [(A, 3)]


def test_single_page_for_several_copies_is_copied_by_backend():
    assert plan([A], 4) == [(A, 4)]


def test_raw_file_job_applies_copies():
    assert plan([A], 3, from_file=True) == [(A, 3)]
    assert plan([A, B], 2, from_file=True) == [(A, 1), (B, 1), (A, 1), (B, 1)]


def test_collated_copies_keep_page_order():
    assert plan([A, B, A, B], 2) == [(A, 1), (B, 1), (A, 1), (B, 1)]


def test_uncollated_copies_are_grouped():
    assert plan([A, A, B, B], 2) == [(A, 2), (B, 2)]


def test_single_copy_untouched():
    assert plan([A, B], 1) == [(A, 1), (B, 1)]


def test_total_labels_always_match_request_for_cups_copies():
    for copies in range(1, 8):
        groups = plan([A] * copies, copies)
        assert sum(q for _, q in groups) == copies


def test_options_job_values_win_over_queue_defaults():
    defaults = {"Density": "4", "LabelType": "Transparent"}
    assert module.parse_options("", defaults) == (4, 5)
    assert module.parse_options("Density=2 LabelType=BlackMark", defaults) == (2, 2)
    assert module.parse_options("", {}) == (3, 1)
    assert module.parse_options("Density=9 LabelType=bogus", {}) == (3, 1)


def test_ppd_defaults_are_read(tmp_path):
    ppd = tmp_path / "q.ppd"
    ppd.write_text('*DefaultPageSize: 50x40\n*DefaultDensity: 5\n*DefaultLabelType: BlackMark\n')
    assert module.ppd_defaults(str(ppd)) == {"Density": "5", "LabelType": "BlackMark"}
    assert module.ppd_defaults(str(tmp_path / "missing.ppd")) == {}


def test_skip_labels_drops_already_printed():
    assert module.skip_labels([(A, 3), (B, 2)], 0) == [(A, 3), (B, 2)]
    assert module.skip_labels([(A, 3), (B, 2)], 2) == [(A, 1), (B, 2)]
    assert module.skip_labels([(A, 3), (B, 2)], 4) == [(B, 1)]
    assert module.skip_labels([(A, 3), (B, 2)], 5) == []


# ---- 0.2.8: paper types, continuous paper, length correction ----------------

BLANK = bytes(48)
INK = bytes([0xFF]) * 48


def test_settings_defaults_and_job_override():
    s = module.parse_settings("", {})
    # Gap defaults: LengthScale 100 %, StartFeed 5 mm for continuous
    assert (s.density, s.label_type, s.trim, s.length_scale, s.start_feed_mm) == (3, 1, False, 100.0, 5.0)
    queue = {"LabelType": "Continuous", "StartFeed": "6", "ContinuousLength": "Content", "LengthScale": "91"}
    s = module.parse_settings("", queue)
    assert (s.label_type, s.start_feed_mm, s.trim, s.length_scale) == (3, 6.0, True, 91.0)
    s = module.parse_settings("StartFeed=0 LengthScale=100 ContinuousLength=Page", queue)
    assert (s.start_feed_mm, s.trim, s.length_scale) == (0.0, False, 100.0)
    assert not hasattr(s, "end_feed_mm")                     # Feed After Last Label removed


def test_settings_reject_out_of_range_values():
    s = module.parse_settings("StartFeed=99 LengthScale=10 Density=0 LabelType=Foil", {})
    assert (s.start_feed_mm, s.length_scale, s.density, s.label_type) == (5.0, 100.0, 3, 1)
    assert module.parse_settings("StartFeed=-3", {}).start_feed_mm == 5.0   # no negative feeds
    assert module.parse_settings("LabelType=perforated", {}).label_type == 4
    assert "EndFeed" not in module.OPTION_NAMES


def test_ppd_defaults_include_new_options(tmp_path):
    ppd = tmp_path / "q.ppd"
    ppd.write_text("*DefaultStartFeed: 12\n*DefaultContinuousLength: Content\n*DefaultLengthScale: 95\n"
                   "*DefaultLabelType: Continuous\n*DefaultEndFeed: 8\n")
    # an old queue's EndFeed default is ignored: the option no longer exists
    assert module.ppd_defaults(str(ppd)) == {"StartFeed": "12", "ContinuousLength": "Content",
                                             "LengthScale": "95", "LabelType": "Continuous"}


def test_start_feed_only_before_the_first_copy():
    page = [INK] * 10
    groups = module.add_start_feed([(page, 3)], 40)
    assert [(len(r), q) for r, q in groups] == [(50, 1), (10, 2)]
    assert groups[0][0][40:] == page and set(groups[0][0][:40]) == {BLANK}
    assert [(len(r), q) for r, q in module.add_start_feed([(page, 1)], 40)] == [(50, 1)]
    other = [INK] * 5
    assert [(len(r), q) for r, q in module.add_start_feed([(other, 2), (page, 1)], 8)] == [(13, 1), (5, 1), (10, 1)]
    assert module.add_start_feed([(page, 3)], 0) == [(page, 3)]


def test_feed_rows_are_designed_millimetres():
    assert module.feed_rows(5) == 40
    assert module.feed_rows(0) == 0
    assert module.feed_rows(-5) == 0 and module.feed_rows(50) == 160      # 0..20 mm


def test_trim_blank_keeps_margin_and_content():
    rows = [BLANK] * 30 + [INK] * 5 + [BLANK] * 40
    out = module.trim_blank(rows, 8)
    assert len(out) == 8 + 5 + 8 and out[8:13] == [INK] * 5
    assert module.trim_blank([INK] * 5, 8) == [INK] * 5          # full-bleed content untouched
    assert module.trim_blank([BLANK] * 50, 8) == [BLANK] * 8     # blank page -> 1 mm


def test_trim_only_applies_to_continuous_paper():
    page = [BLANK] * 30 + [INK] * 5 + [BLANK] * 40
    gap = module.Settings(label_type=1, trim=True, length_scale=100)
    cont = module.Settings(label_type=3, trim=True, length_scale=100)
    assert len(module.prepare_pages([page], gap)[0]) == 75
    assert len(module.prepare_pages([page], cont)[0]) == 21


def test_length_scale_sizes_and_width():
    page = [bytes([i]) * 48 for i in range(100)]
    assert module.scale_length(page, 100) is page
    half = module.scale_length(page, 50)
    assert len(half) == 50 and all(len(r) == 48 for r in half)
    longer = module.scale_length(page, 150)
    assert len(longer) == 150 and longer[0] == page[0] and longer[-1] == page[-1]


def test_length_scale_shortening_keeps_thin_lines():
    for line_at in range(0, 30):
        page = [BLANK] * 30
        page[line_at] = INK
        for percent in (50, 67, 80, 91):
            out = module.scale_length(page, percent)
            assert INK in out, (line_at, percent)


# ---- 0.2.9: B1 bitmap row format --------------------------------------------

def test_bitmap_row_counts_black_dots_per_third_of_the_head():
    row = bytes([0xFF] * 2 + [0] * 14 + [0x0F] + [0] * 15 + [0] * 15 + [0x80])
    payload = module.bitmap_row_packet(7, 3, row)
    assert payload[:2] == bytes([0, 7])          # row index, big endian
    assert list(payload[2:5]) == [16, 4, 1]      # dots in each third of the head
    assert payload[5] == 3 and payload[6:] == row


def test_bitmap_row_matches_reference_encoders():
    import random
    rnd = random.Random(1)
    for _ in range(200):
        row = bytes(rnd.getrandbits(8) for _ in range(48))
        # NIIMBOT reference (niimbluelib "split" mode) / unlocked-firmware tool:
        expected = [sum(bin(b).count("1") for b in row[k * 16:(k + 1) * 16]) for k in range(3)]
        assert list(module.bitmap_row_packet(0, 1, row)[2:5]) == expected


def test_print_speed_option():
    assert module.parse_settings("", {}).speed == 0
    assert module.parse_settings("PrintSpeed=1", {}).speed == 1
    assert module.parse_settings("", {"PrintSpeed": "Default"}).speed == 0
    assert module.parse_settings("PrintSpeed=9", {}).speed == 0


# ---- 0.2.10 -------------------------------------------------------------------

def test_discovery_lists_only_b1_printers():
    assert module.is_b1_advert("B1-H123456789")
    assert module.is_b1_advert("b1-h123")
    assert module.is_b1_advert("B1")
    for other in ("B18-1234", "B21-C2B1", "B203-11", "D110-AA", "D11-H1", "Phone", "B1X"):
        assert not module.is_b1_advert(other), other
    assert module.is_b1_advert("", [module.SERVICE_UUID.upper()])
    assert not module.is_b1_advert("", ["0000180f-0000-1000-8000-00805f9b34fb"])


def test_copies_up_to_cups_limit():
    assert module.parse_copies("1500") == 1500
    assert module.parse_copies("99999") == 9999
    assert module.parse_copies("0") == 1
    assert module.parse_copies("x") == 1


def test_old_progress_and_temp_files_are_cleaned(tmp_path, monkeypatch):
    import os, time
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    old = time.time() - 8 * 86400
    names = ["niimbotble-job1-aa.json", "niimbotble-job2-bb.json.123.tmp", "other.json"]
    for name in names:
        (tmp_path / name).write_text("{}")
        os.utime(tmp_path / name, (old, old))
    (tmp_path / "niimbotble-job3-cc.json").write_text("{}")      # recent: kept
    module.JobProgress("9", "AA:BB:CC:DD:EE:FF", [(A, 1)]).cleanup_old()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["niimbotble-job3-cc.json", "other.json"]


# ---- 0.2.11: stretched-and-cut prints, completion, transfer ---------------------

def test_length_keep_compresses_image_and_keeps_page_length():
    page = [BLANK] * 40 + [INK] * 160 + [BLANK] * 40
    keep = module.prepare_pages([page], module.Settings(length_scale=50))[0]
    assert len(keep) == 240                                   # page length kept
    ink = [i for i, r in enumerate(keep) if r == INK]
    assert (ink[0], ink[-1]) == (20, 99)                      # image at half height
    assert all(r == BLANK for r in keep[120:])                # padding the printer never reaches
    shorten = module.prepare_pages([page], module.Settings(length_scale=50, length_keep=False))[0]
    assert len(shorten) == 120
    longer = module.prepare_pages([page], module.Settings(length_scale=110))[0]
    assert len(longer) == 264                                 # above 100: always a longer page


def test_length_options():
    s = module.parse_settings("", {})
    assert (s.length_keep, s.fast_transfer, s.length_scale) == (True, True, 100.0)
    s = module.parse_settings("LengthMode=Shorten BleTransfer=Compatible LengthScale=25", {})
    assert (s.length_keep, s.fast_transfer, s.length_scale) == (False, False, 25.0)
    s = module.parse_settings("", {"LengthMode": "Keep", "BleTransfer": "Fast", "LengthScale": "48"})
    assert (s.length_keep, s.fast_transfer, s.length_scale) == (True, True, 48.0)
    assert module.parse_settings("LengthScale=24", {}).length_scale == 100.0


def test_pack_frames_fills_writes_and_keeps_bytes():
    frames = [module.packet(0x85, bytes(54))] * 7 + [module.packet(0x84, b"\x00\x01\x05")]
    stream = b"".join(frames)
    for limit in (20, 61, 241, 500):
        writes = module.pack_frames(frames, limit)
        assert b"".join(writes) == stream
        assert all(len(w) <= limit for w in writes)
        assert all(len(w) == limit for w in writes[:-1])     # every write but the last is full
    assert len(module.pack_frames(frames, 241)) == 2


# ---- 0.2.12: StartFeed and negative feeds ---------------------------------------

def test_start_feed_is_real_millimetres_and_scale_applied_once():
    page = [BLANK] * 40 + [INK] * 160 + [BLANK] * 40
    cont = dict(label_type=3, start_feed_mm=5)
    plain = module.build_groups([page], 1, True, module.Settings(length_scale=100, **cont))
    assert [len(r) for r, _ in plain] == [240 + 40]
    shorten = module.build_groups([page], 1, True, module.Settings(length_scale=50, length_keep=False, **cont))
    assert [len(r) for r, _ in shorten] == [140]          # (40 + 240) x 0.5: the factor once, not 0.25
    keep = module.build_groups([page], 1, True, module.Settings(length_scale=50, **cont))
    assert [len(r) for r, _ in keep] == [280]
    ink = [i for i, r in enumerate(keep[0][0]) if any(r)]
    assert (ink[0], ink[-1]) == (40, 119)                 # (40+40)/2 .. (40+200)/2 - 1
    gap = module.build_groups([page], 2, True, module.Settings(label_type=1, start_feed_mm=5, length_scale=100))
    assert [(len(r), q) for r, q in gap] == [(240, 2)]    # StartFeed: continuous paper only
    copies = module.build_groups([page], 3, True, module.Settings(length_scale=100, **cont))
    assert [(len(r), q) for r, q in copies] == [(280, 1), (240, 2)]   # first label only, no end feed
