"""Generate ppd/Niimbot-B1-BLE.ppd (NIIMBOT B1 Bluetooth LE driver 1.3.0).

usage: python3 tools/gen_ppd.py ppd/Niimbot-B1-BLE.ppd
"""
import sys

MM = 72 / 25.4
HEAD_MM = 48.0                       # 384 dots at 203 dpi

# (stock width mm, length mm). 50 mm stock prints the 48 mm head width.
SIZES = [(50, l) for l in (15, 20, 25, 30, 40, 50, 60, 70, 80, 100, 150)] + \
        [(40, l) for l in (20, 30, 40, 60)] + \
        [(30, l) for l in (15, 20, 30)] + \
        [(25, l) for l in (15, 25)] + \
        [(20, l) for l in (10, 20)]
DEFAULT = "50x30"


def pt(v):
    return f"{v:.2f}"


def size_entries():
    for w, l in SIZES:
        name = f"{w}x{l}"
        pw = min(w, HEAD_MM) * MM
        ph = l * MM
        label = (f"{w} x {l} mm (48 mm printable)" if w > HEAD_MM else f"{w} x {l} mm")
        yield name, label, pw, ph


def main(out):
    L = []
    a = L.append
    a('*PPD-Adobe: "4.3"')
    a('*FormatVersion: "4.3"')
    a('*FileVersion: "1.3.0"')
    a('*LanguageVersion: English')
    a('*LanguageEncoding: ISOLatin1')
    a('*PCFileName: "NIMB1BLE.PPD"')
    a('*Manufacturer: "NIIMBOT"')
    a('*Product: "(NIIMBOT B1 BLE)"')
    a('*ModelName: "NIIMBOT B1 Bluetooth LE"')
    a('*NickName: "NIIMBOT B1 Bluetooth LE (niimbotble) 1.3.0"')
    a('*ShortNickName: "NIIMBOT B1 BLE"')
    a('*PSVersion: "(3010.000) 0"')
    a('*LanguageLevel: "3"')
    a('*ColorDevice: False')
    a('*DefaultColorSpace: Gray')
    a('*FileSystem: False')
    a('*Throughput: "1"')
    a('*LandscapeOrientation: Plus90')
    a('*TTRasterizer: Type42')
    a('*cupsVersion: 2.2')
    a('*cupsLanguages: "en"')
    a('*cupsManualCopies: True')
    a('*cupsFilter2: "application/vnd.cups-pdf image/x-portable-bitmap 0 niimbotb1-pdf"')
    a('*cupsFilter2: "application/vnd.cups-raster image/x-portable-bitmap 100 niimbotb1-raster"')
    a('*% Resolution is fixed: 203 dpi, 384-dot head. No Resolution option.')
    a('*DefaultResolution: 203dpi')
    for kw in ("PageSize", "PageRegion"):
        a('')
        a(f'*OpenUI *{kw}/Media Size: PickOne')
        a(f'*OrderDependency: 10 AnySetup *{kw}')
        a(f'*Default{kw}: {DEFAULT}')
        for name, label, pw, ph in size_entries():
            a(f'*{kw} {name}/{label}: "<</PageSize[{pt(pw)} {pt(ph)}]/ImagingBBox null'
              f'/HWResolution[203 203]>>setpagedevice"')
        a(f'*CloseUI: *{kw}')
    a('')
    a(f'*DefaultImageableArea: {DEFAULT}')
    for name, label, pw, ph in size_entries():
        a(f'*ImageableArea {name}/{label}: "0 0 {pt(pw)} {pt(ph)}"')
    a(f'*DefaultPaperDimension: {DEFAULT}')
    for name, label, pw, ph in size_entries():
        a(f'*PaperDimension {name}/{label}: "{pt(pw)} {pt(ph)}"')
    a('')
    a('*% Custom size: width 10-50 mm across the paper (the head prints 48 mm; blank side margins')
    a('*% are dropped, otherwise the page is reduced, never cut), length 5-1000 mm along the paper.')
    a('*% A custom size wider than the paper whose length fits across it (e.g. 80 x 48 mm) is a label')
    a('*% lying on its side: the filter turns it 90 degrees. The range allows it so that CUPS renders')
    a('*% the page as asked (with a 50 mm maximum it silently substitutes another size).')
    a('*VariablePaperSize: True')
    a(f'*MaxMediaWidth: "{pt(1000 * MM)}"')
    a(f'*MaxMediaHeight: "{pt(1000 * MM)}"')
    a('*HWMargins: 0 0 0 0')
    a('*NonUIOrderDependency: 10 AnySetup *CustomPageSize')
    a('*CustomPageSize True: "pop pop pop <</PageSize[5 -2 roll]/ImagingBBox null'
      '/HWResolution[203 203]>>setpagedevice"')
    a(f'*ParamCustomPageSize Width: 1 points {pt(10 * MM)} {pt(1000 * MM)}')
    a(f'*ParamCustomPageSize Height: 2 points {pt(5 * MM)} {pt(1000 * MM)}')
    a('*ParamCustomPageSize WidthOffset: 3 points 0 0')
    a('*ParamCustomPageSize HeightOffset: 4 points 0 0')
    a('*ParamCustomPageSize Orientation: 5 int 0 0')
    a('')
    a('*% The options below have no PostScript code: the niimbotble backend reads them')
    a('*% from the job options or from this PPD\'s defaults.')
    a('*OpenUI *Density/Print Density: PickOne')
    a('*OrderDependency: 20 AnySetup *Density')
    a('*DefaultDensity: 3')
    for d, label in ((1, "1 (lightest)"), (2, "2"), (3, "3 (normal)"), (4, "4"), (5, "5 (darkest)")):
        a(f'*Density {d}/{label}: ""')
    a('*CloseUI: *Density')
    a('')
    a('*OpenUI *LabelType/Paper Type: PickOne')
    a('*OrderDependency: 20 AnySetup *LabelType')
    a('*DefaultLabelType: Gap')
    for kw, label in (("Gap", "Labels with gaps"), ("BlackMark", "Labels with black marks"),
                      ("Continuous", "Continuous thermal paper (no gaps)"),
                      ("Perforated", "Perforated labels"), ("Transparent", "Transparent labels")):
        a(f'*LabelType {kw}/{label}: ""')
    a('*CloseUI: *LabelType')
    a('')
    a('*OpenUI *StartFeed/Continuous Paper - Before First Label: PickOne')
    a('*OrderDependency: 20 AnySetup *StartFeed')
    a('*DefaultStartFeed: 5')
    for mm in range(0, 21):
        label = f"{mm} mm" + (" (default)" if mm == 5 else "")
        a(f'*StartFeed {mm}/{label}: ""')
    a('*CloseUI: *StartFeed')
    a('')
    a('*OpenUI *ContinuousLength/Continuous paper - label length: PickOne')
    a('*OrderDependency: 20 AnySetup *ContinuousLength')
    a('*DefaultContinuousLength: Page')
    a('*ContinuousLength Page/Media size length: ""')
    a('*ContinuousLength Content/Fit content (trim blank space): ""')
    a('*CloseUI: *ContinuousLength')
    a('')
    a('*OpenUI *LengthScale/Length Correction: PickOne')
    a('*OrderDependency: 20 AnySetup *LengthScale')
    a('*DefaultLengthScale: 100')
    for p in range(25, 151):
        label = f"{p}%" + (" (continuous preset)" if p == 50 else " (default; no correction)" if p == 100 else "")
        a(f'*LengthScale {p}/{label}: ""')
    a('*CloseUI: *LengthScale')
    a('')
    a('*OpenUI *PrintSpeed/Print Speed: PickOne')
    a('*OrderDependency: 20 AnySetup *PrintSpeed')
    a('*DefaultPrintSpeed: Default')
    a('*PrintSpeed Default/Printer default: ""')
    a('*PrintSpeed 1/1 (slowest): ""')
    a('*PrintSpeed 2/2: ""')
    a('*PrintSpeed 3/3 (fastest): ""')
    a('*CloseUI: *PrintSpeed')
    a('')
    a('*OpenUI *LengthMode/Length Correction - Mode: PickOne')
    a('*OrderDependency: 20 AnySetup *LengthMode')
    a('*DefaultLengthMode: Keep')
    a('*LengthMode Keep/Keep the label length (printer stops at it): ""')
    a('*LengthMode Shorten/Shorten the label (printer prints every row): ""')
    a('*CloseUI: *LengthMode')
    a('')
    a('*OpenUI *BleTransfer/Bluetooth transfer: PickOne')
    a('*OrderDependency: 20 AnySetup *BleTransfer')
    a('*DefaultBleTransfer: Fast')
    a('*BleTransfer Fast/Fast (several image rows per packet): ""')
    a('*BleTransfer Compatible/Compatible (one image row per packet): ""')
    a('*CloseUI: *BleTransfer')
    a('')
    a('*% PDF rendering only; the thermal head remains at 203 dpi.')
    for opt, title, default, choices in (
        ('RenderProfile', 'Rendering Profile', 'Fine', [('Precise','Precise graphics (128)'), ('Standard','Standard - v1.1 (160)'), ('Fine','Fine text (185)'), ('Strong','Strong text (200)')]),
    ):
        a(f'*OpenUI *{opt}/{title}: PickOne')
        a(f'*OrderDependency: 20 AnySetup *{opt}')
        a(f'*Default{opt}: {default}')
        for kw, label in choices:
            a(f'*{opt} {kw}/{label}: ""')
        a(f'*CloseUI: *{opt}')
        a('')
    a('')
    a('*DefaultFont: Courier')
    a('*Font Courier: Standard "(002.004S)" Standard ROM')
    with open(out, "w", encoding="latin-1", newline="\n") as f:
        f.write("\n".join(L) + "\n")


if __name__ == "__main__":
    main(sys.argv[1])
