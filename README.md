# NIIMBOT B1 Linux — 1.3.0

## Current release

- Default: 50 × 30 mm Gap, 100% correction.
- Continuous preset: 50 × 150 mm, 50% correction, 5 mm first feed.
- PDF-first high-resolution grayscale rendering, adjustable threshold profiles, legacy raster fallback.
- Custom media, calibration, copies and existing protocol implementation retained.
- Experimental stroke enhancement and row compression controls removed; internal DPI is automatic up to 1624.

See the [driver documentation](bluetooth-ble/README.md) and [installation guide](shared-documentation/installation.md). This branch is independent of the other driver.

```bash
bash bluetooth-ble/scripts/install.sh --no-add-printer
```

Apply the matching media profile using the installed profile command (see driver README). On upgrade, factory Gap 50% defaults migrate to 100%; custom profiles are preserved. If you intentionally used 50% on Gap media, restore that custom calibration manually after migration. Check your user-level CUPS options too. Physical output remains unverified for this release.

## Tests

```bash
python3 -m pytest -q tests/test_pdf_pipeline.py
(cd bluetooth-ble && python3 -m pytest -q tests/test_copies.py tests/test_packet_parser.py)
```

Requires pytest, Pillow and Ghostscript.
