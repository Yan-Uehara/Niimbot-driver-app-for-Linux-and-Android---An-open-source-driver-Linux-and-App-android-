# B1 Studio for Android — 1.2.0 alpha

Standalone Android port of the NIIMBOT B1 printing engine, with a local CSS-based label designer, native high-resolution rendering, BLE and USB OTG, embedded browser and Android system printing. No Linux server, CUPS, Python, Ghostscript, official NIIMBOT application or cloud account is required at runtime. Android 12 (API 31) or later; target/compile SDK 35. English and Brazilian Portuguese; dark theme by default. No proprietary firmware changes are made.

[![Download APK](https://img.shields.io/badge/Android-Download_APK-3DDC84?logo=android&logoColor=white)](../../raw/apk/B1-Studio.apk)

[Download APK](../../raw/apk/B1-Studio.apk) · [APK branch and checksum](../../tree/apk) · [Actions](../../actions) · [Project overview](../../tree/main)

## Install on Android (no PC needed)

1. Open the `apk` branch and download `B1-Studio.apk` after a successful publish. If the branch or file is missing, check Actions first. For private repositories, sign in with an account that has access.
2. Open the downloaded APK and, if prompted, allow installations from that browser or file manager. Only install builds from a repository you trust.
3. Open B1 Studio, grant the required Bluetooth or USB permission and select your printer. For printing from other Android apps, enable the B1 Studio service in Android's Printing settings.
4. Test with one label using the correct media preset and scaling.

The APK is a debug-signed alpha build. If an update fails because the new APK has a different signing certificate, export a local JSON library backup before removing the old app. Uninstalling clears private app data. A persistent signing key is not yet configured; signing compatibility and in-place updates are not guaranteed. Do not disable Android security protections to bypass signature errors.

## Build from source

This branch contains the extracted Android Studio project, not a nested source ZIP. Open the branch root (the directory containing `settings.gradle`).

### Android Studio / local Gradle

Use JDK 17, Gradle 8.9, Android Gradle Plugin 8.7.3, Android SDK Platform 35 and Build Tools 35.0.0. Allow Gradle to fetch dependencies from Google/Maven Central. With Gradle and the SDK installed, run:

```sh
gradle --no-daemon assembleDebug
```

Output: `app/build/outputs/apk/debug/app-debug.apk`. Install with Android Studio, `adb install -r app/build/outputs/apk/debug/app-debug.apk`, or transfer the APK to your phone. The source tree does not bundle an Android SDK or Gradle distribution.

### GitHub Actions: build and publish automatically

With the latest publishing workflow at `.github/workflows/build.yml` on `Android-app`:

1. Push or commit changes to `Android-app` (including the publishing workflow itself).
2. Open [Actions](../../actions) and select **Build and Publish NIIMBOT APK**. The workflow configures the Android SDK, runs the core tests and JavaScript syntax checks, and compiles `assembleDebug`.
3. Download the `NIIMBOT-B1-APK` artifact from the successful run, or download `B1-Studio.apk` directly from the `apk` branch. The artifact contains the APK and SHA-256 checksum, and is configured for 90-day retention (subject to repository settings).
4. The workflow publishes the APK, `SHA256SUMS.txt` and a generated README containing the source commit, build date, run number and build link to `apk`. It requests `contents: write`; repository or organization rules must allow this. No personal access token is normally needed. A failed compilation leaves the previously published APK intact. The manual `workflow_dispatch` button requires the workflow on the default branch; commits to `Android-app` trigger it automatically.

The earlier Java `MainActivity.Bridge.scan()` compilation fix is already in the source. No `sed` patch is required. If using the older ZIP-only upload method instead of extracted source, `build-from-zip.yml.example` remains a legacy build-only example; it does not implement the new publication step. Use the branch-root project for the current publishing workflow.

## 1.2.0 update

Default media is 50 × 30 mm Gap at 100% correction. The built-in 50 × 150 mm Continuous preset uses 50% correction and 5 mm initial feed. Switching paper type resets the suggested correction; you can still calibrate manually. Old Gap presets/config/drafts at 50% migrate to 100% once; all other explicit calibrations are preserved. Export a backup first. Titles wrap in the editor and printed headings; custom titles preserve case and Unicode NFC (including ~ and accents), and IME composition is respected. Native rendering remains dependent on font coverage. Experimental stroke enhancement is disabled, internal DPI is automatic up to 1624, and row compression is fixed on. Threshold profiles remain selectable. Existing BLE transfer compatibility mode stays available.


## What's new in 1.2.0

The former Uehara Label Studio CSS editor has been reimplemented as a flexible offline Android designer. The original coffee fields and text-first design are retained, but the previous fixed 50×30 / 50×15 layout is replaced by a configurable two-column layout. The Designer tab contains a live white label preview, a reorderable list with checkboxes and up/down controls, and a fixed numbered slot map (1 upper left, 2 upper right, 3 next left, etc.). Disabled fields do not take a slot. Change headings, values, font size, boldness, heading visibility, margins, column and row gaps, and minimum value font size. Add arbitrary custom text fields or start from a blank design. Roaster, producer, altitude and lot are optional, disabled by default. Roast and expiry fields use date inputs and print DD/MM/YY; headings are R:/BB: in English and T:/V: in pt-BR. Title inputs accept multiple lines, headings wrap, custom capitalization is preserved, and Unicode NFC/IME composition handling supports accented text and literal `~`. Rows adapt to content. If text cannot fit at the chosen minimum, printing is blocked rather than silently truncating it. This is a two-column text layout, not a freeform drawing editor.

- **Printer > Paper & calibration:** set any width/length allowed by the driver (10–1000 mm width, 5–1000 mm length; physical head only 384 dots). Name and save new presets, or load one, edit its values and update it. Presets store media type, width, length, scale, first feed, trim and Keep/Shorten mode. System PrintService advertises distinct saved dimensions, subject to the Android print dialog; matching saved paper preset calibration is selected when a different size is chosen; current settings win for the same size. Use Designer's paper dropdown to load a preset directly.
- **Designer > Save label:** saves the full independent design, content and a snapshot of paper settings. Updating a paper preset does not silently modify saved labels. Save as template stores the layout without its values; opening a template creates a new editable draft, preserving the original. Gallery offers thumbnails, search, load, duplicate and delete for labels; separate paper cards allow load, edit, delete. The draft is automatically saved. Named saves are separate snapshots.
- **Gallery > Backup:** exports all labels, paper presets, draft and theme/language to JSON via the Android document picker. Importing a native backup replaces the library only after confirmation. Imports previous Uehara Label Studio JSON coffee backups (array or `coffees` property), merging them as editable 50×30 designs; the old fixed layout is not imported pixel-for-pixel. Select your device's Downloads folder for fully local backups; the system picker may also list cloud providers. No server quota or account; storage is a private atomic JSON file. Disk space and phone memory still apply. Driver jobs retain memory and protocol limits. Printer address and driver settings are separate from the library backup.
- **Settings:** independent dark (default) and high-contrast light themes. English or Brazilian Portuguese. The printed label is always black on white. System dialogs and technical hardware errors may follow Android's language or remain in English.
- **Native printing:** the CSS preview and native drawing share the same explicit text-line plan in physical CSS units. Native Android Canvas draws glyphs directly at up to 1624 DPI, then the original grayscale/area/threshold pipeline produces the packed rows. No screenshot of the preview, no generated intermediary PNG. Browser fonts and native glyph shapes can differ, so use Render dot preview to inspect the actual bitstream. Physical scaling, feed, cropping and firmware behavior are unchanged.

### Contributing translations

All WebView UI strings are in `app/src/main/assets/locales/en.js` and `pt-BR.js`. Copy `en.js`, choose a BCP-47 locale ID, set its human-readable `name`, and translate the `strings` values without changing keys or placeholders such as `{fields}`. Register the new script in `assets/index.html` before `i18n.js`; the language dropdown automatically uses the registry. `nativeChrome` maps native toolbar/alert English keys to translated values; `nativeMessages` maps routine status strings. Missing strings fall back to English. Some dynamic low-level errors remain English. Do not translate stored printer option values (e.g. `Fine`, `BLE`, `Gap`) or protocol identifiers. No unreviewed extra languages are included.

## First use

- BLE: enable Bluetooth, wake B1, disconnect official app, tap Find B1, grant Nearby devices permission, select B1. Device model is validated by the protocol handshake before printing.
- USB: connect with USB OTG, select USB, Find B1, select and authorize. Uses VID 3513 PID 0002 CDC-ACM 115200 8N1, **not** the USB printer-class interface. USB permission may be lost on unplug; authorize again.
- Standard preset: 50 × 30 mm Gap, 100% length correction (default). Continuous: 50 × 150 mm, 50% correction and 5 mm first-label feed. Switching media type resets the suggested scale; manual calibration remains available. Do not assume unlocked-roll behavior on unmodified firmware.
- Open a PDF or image using Android's document picker or Share/Open with B1 Studio, or type a text label. Render preview works offline without a printer. For imported PDFs choose either original dimensions or aspect-fit to selected paper. Preview shows the first page's actual bitstream after correction and initial feed; the physical paper may stretch rows or stop at gaps. It is not a physical simulation. Printing renders all pages. No raster screenshot of a webpage is required for browser printing.
- For web pages (including a local Uehara Label Studio): save printer settings, tap Enable Android print service and enable NIIMBOT B1 Studio in Android Printing settings. Open browser, type the full URL (include `http://` for local LAN servers), load page, tap Print page, choose NIIMBOT B1 in Android print dialog and check paper size, orientation, page range and copies. For 50 × 30 mm select landscape if the Android dialog flips the dimensions. Browser printing uses the Android WebView PDF print adapter, then the same native driver. Websites can use Android's supported print layout; some sites' CSS or login restrictions may limit output. PDF downloads are not handled by the embedded browser; download in your usual browser and share the file to Studio. External websites have no native driver JavaScript bridge. HTTP is allowed only to accommodate local servers; use HTTPS for sensitive sites.
- The Android print service also appears in other apps that support Android printing. Rendering settings are global saved settings in Studio, not per-job Android advanced-option menus. Android print dialog controls copies/media; direct Studio jobs use its own controls. The browser is a basic WebView, not a replacement for a complete browser.
- For fine text, start with Fine (185) and Density 3. Choose Precise (128), Standard (160), Fine (185) or Strong (200). Strong may fill narrow spaces between glyphs. Internal resolution is automatic up to 1624 DPI; experimental stroke reinforcement is disabled and normal row compression is fixed on. Use Compatible BLE for smaller writes. Large pages automatically lower effective supersampling (10 million ARGB pixel budget); 203 DPI is always the physical grid.
- Calibration: use continuous paper and 60 mm or longer. Print ruler at 100%, measure distance 0–50 mm, calculate `50 / measured × 100`, then print again. Select Keep/Shorten and tune first feed manually. No reverse feed or negative post-feed. The built-in ruler is a simpler manual calibration helper than the Linux interactive three-stage script.

## Architecture and parity

| Linux feature | Android implementation |
|---|---|
| PPD/CUPS and Ghostscript | native print service, WebView PDF adapter, PdfRenderer, native Canvas/ImageDecoder |
| 384-dot row format | same packed MSB-first 48 bytes; per-third black counts and repeated rows |
| PDF-first oversampling | up to 1624 DPI; grayscale, area averaging, threshold once |
| Media and length scale | all five types; arbitrary dimensions, trim, Keep/Shorten, 25–150% correction, continuous first-feed 0–20 mm |
| Print settings | density, speed, four threshold profiles, BLE transfer; fixed normal row compression |
| Copy management | one task, physical count once, grouped same-page copies; optional multi-page collation |
| Discovery | BLE advertisement scan and B1 model validation; USB OTG device list and model validation |
| Job recovery | retries unavailable connections for up to 10 min, reconnects and checks interrupted task; if complete closes it; otherwise stops on ambiguous count instead of risking duplicate copies |
| Progress and cancel | app status / Android print job status; cancellation best-effort; already queued rows can still print |

Android PDF rendering differs from Ghostscript and fonts installed on the PC. Exact pixel parity is not guaranteed; print output will also depend on firmware and media. Direct jobs keep activity open; the Android print service is managed by the OS. The Linux driver's durable CUPS checkpoint/resume and interactive profile scripts are not fully replicated. If disconnected during a print and the count is ambiguous, check paper and submit only remaining labels; do not blindly restart the whole job. No per-job custom advanced options in Android print dialog, no full browser download handling, no release signing or instrumented tests yet.

## Verification and limitations

`python tests/ui_test.py` runs desktop Chromium UI checks with a mocked native bridge (requires Playwright and Chromium; assets inlined in the test harness, production Android CSP/navigation and APIs not exercised). `bash tests/run.sh` compiles Core.java with the JDK and runs 61 checks for framing, stream fragmentation, checksum recovery, grayscale box averaging, solid black at multiple scales, fine strokes, first feed and copy grouping. All bundled JavaScript files were checked using `node --check`. The Android SDK and emulator were not available in the source creation environment; Android compilation of this release, install, USB/BLE hardware, native designer rendering, system PrintService and actual Android WebView behavior were not verified there. Check the latest GitHub Actions run for CI compilation status. Desktop UI tests do not establish native rendering parity. Treat this as an alpha source port, not a production-validated application. Use a single test label first. Android BLE no-response write callbacks, MTU and firmware status behavior need physical validation.

Key classes: `Core.java` (portable algorithms); `Links.java` (native BLE/CDC transports); `Printer.java` (B1 task protocol); `Render.java` (PDF/images/text/calibration/preview); `B1PrintService.java` (Android print service); `MainActivity.java` (WebView bridge and separate browser); `assets/` (offline UI). Source based on the user-provided v1.2.0 driver; original archive is not needed at runtime.

Android API references: https://developer.android.com/training/printing/html-docs ; https://developer.android.com/reference/android/printservice/PrintService ; https://developer.android.com/develop/connectivity/bluetooth/bt-permissions .
