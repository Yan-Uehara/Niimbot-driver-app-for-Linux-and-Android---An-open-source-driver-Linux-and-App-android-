# NIIMBOT B1 — Linux Bluetooth LE driver (1.3.0)

Independent native CUPS driver for the NIIMBOT B1 over Bluetooth LE. This branch is standalone and does not require the other Linux driver or Android application.

[Project overview](../../tree/main) · [Android app source](../../tree/Android-app) · [Android APK downloads](../../tree/apk)

## Current release

| Setting | Standard (default) | Continuous |
| --- | --- | --- |
| Media size (width × length) | 50 × 30 mm | 50 × 150 mm |
| Paper type | Gap | Continuous |
| Length correction | 100% | 50% |
| First feed | Not applied | 5 mm |

PDF-first grayscale rendering uses internal resolution up to 1624 DPI, area reduction and final binarization at the fixed physical 203 DPI. Threshold profiles: Precise (128), Standard (160), Fine (185, default), Strong (200). Experimental stroke enhancement and adjustable row-compression diagnostics are removed; normal row compression remains. Legacy raster fallback, custom media, calibration, copy handling and the existing protocol remain available. The threshold profiles apply to the PDF path, not the legacy raster fallback.

## Install and use

See the [full driver README](bluetooth-ble/README.md) and [installation guide](shared-documentation/installation.md) for dependencies, discovery, installation and removal. From this branch root, install with the printer available:

```bash
bash bluetooth-ble/scripts/install.sh
```

To update without adding a new printer, use:

```bash
bash bluetooth-ble/scripts/install.sh --no-add-printer
```

Apply a complete media profile rather than changing only the paper type:

```bash
niimbot-b1-ble-profile standard
niimbot-b1-ble-profile continuous
```

Print a PDF using the current profile:

```bash
lp -d Niimbot_B1 etiqueta.pdf
```

On upgrade, the previous factory Gap correction of 50% migrates to 100%; custom profiles are preserved. If you deliberately calibrated Gap media to 50%, restore that value manually after migration. Check user-level CUPS options as well. See the [media profile guide](shared-documentation/media-profiles.md) and [PDF pipeline documentation](shared-documentation/pipeline-pdf.md).

## Tests

```bash
python3 -m pytest -q tests/test_pdf_pipeline.py
(cd bluetooth-ble && python3 -m pytest -q tests/test_copies.py tests/test_packet_parser.py)
```

Requires pytest, Pillow and Ghostscript. See the detailed driver README for additional simulator and raster filter tests. Physical printing and live CUPS installation of this release remain unverified. Test a single label before production use.

## Repository navigation

The Android APK is compiled by GitHub Actions from `Android-app` and published to `apk`; it is not a Linux driver installer. The Linux source and scripts remain here. To report issues, include OS/CUPS version, printer model and firmware, media dimensions, correction, threshold profile and a reproducible input.
