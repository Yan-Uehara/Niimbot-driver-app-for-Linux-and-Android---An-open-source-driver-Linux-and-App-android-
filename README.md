# NIIMBOT Open Printing

Independent drivers and local applications for NIIMBOT thermal printers, initially focused on the B1. The project aims to improve printing quality and interoperability without requiring the official app or a cloud service. It is not affiliated with NIIMBOT.

## Projects

| Branch | Purpose | Version |
| --- | --- | --- |
| [Android-app](../../tree/Android-app) | Standalone Android label designer, offline gallery, browser, PDF/image/text printing, BLE and USB OTG, Android print service | 1.2.0 alpha |
| [USB-driver-linux](../../tree/USB-driver-linux) | Native Linux CUPS driver for USB | 1.3.0 |
| [Bluetooth-driver-linux](../../tree/Bluetooth-driver-linux) | Native Linux CUPS driver for Bluetooth LE | 1.3.0 |

Select a branch from the branch dropdown to access its independent source tree, setup instructions and tests. The `main` branch is the project overview, not an application build.

## Media defaults

| Preset | Size | Media | Length correction | Initial feed |
| --- | --- | --- | --- | --- |
| Standard (default) | 50 × 30 mm | Gap | 100% | Not applied |
| Continuous | 50 × 150 mm | Continuous | 50% | 5 mm |

Custom dimensions and calibration remain available. The B1's physical resolution is 203 DPI, with a 384-dot head (approximately 48 mm printable width). Internal supersampling uses up to 1624 DPI before final grayscale area reduction and single threshold conversion. Select Precise (128), Standard (160), Fine (185, default), or Strong (200). No dithering is added by the PDF-first path. Experimental stroke reinforcement and row-compression controls are disabled; the normal compression protocol remains in place.

## Android label designer

Create custom labels and reusable templates, enable/disable elements, reorder the fixed two-column slots, edit text, wrap titles, set fonts and spacing, save paper presets, and manage the offline gallery. English and Brazilian Portuguese are supported; dark is the default theme. Local JSON backups can be exported or restored. The Android app is an alpha source project, and device tests are needed.

## Contributing

Use the branch for the platform you want to improve. Include model/firmware, OS version, connection mode, media dimensions, rendering profile and a reproducible example when reporting a problem. For translations, copy the English locale file and register a reviewed translation. Please avoid unreviewed machine-translated locale files.

## Status and attribution

This repository template consolidates the previously developed independent driver and app source trees. No manufacturer firmware is included or modified. The Android APK build and physical printing on the new release have not been verified here. CUPS live installation also requires hardware validation. Review upstream attributions and choose a compatible project license before publishing or accepting contributions; this template does not invent a license grant.
