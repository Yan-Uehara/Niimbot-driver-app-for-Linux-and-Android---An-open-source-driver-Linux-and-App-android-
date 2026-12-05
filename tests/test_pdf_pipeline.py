"""PDF-first regression tests for both standalone driver folders.
Run: python3 -m pytest -q tests/test_pdf_pipeline.py (Pillow, Ghostscript, pytest).
"""
import asyncio
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DRIVERS = [('bluetooth-ble', 'niimbotble', 'niimbotb1-pdf'),
           ('usb', 'niimbotusb', 'niimbotb1usb-pdf')]


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    loader.exec_module(module)
    return module


@pytest.fixture(params=[d for d in DRIVERS if (ROOT/d[0]).exists()], ids=lambda d: d[0])
def driver(request):
    folder, backend, filt = request.param
    root = ROOT / folder
    return (load(root / 'backend' / backend, backend + '_pdf_test'),
            load(root / 'filter' / filt, backend + '_filter_test'), root / 'filter' / filt)


def make_pdf(path, copies=1, collate=True, streams=None):
    # A small genuine vector PDF; first page black, second white.
    if streams is None:
        streams = [b'0 g 0 0 136.063 85.039 re f\n', b'1 g 0 0 136.063 85.039 re f\n']
    objs = [b'<< /Type /Catalog /Pages 2 0 R >>',
            b'<< /Type /Pages /Count 2 /Kids [3 0 R 4 0 R] >>']
    for n in (5, 6):
        objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 136.063 85.039] /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /Contents {n} 0 R >>'.encode())
    for stream in streams:
        objs.append(f'<< /Length {len(stream)} >>\nstream\n'.encode() + stream + b'endstream')
    pdf = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    if copies is not None:
        pdf += f'%%PDFTOPDFNumCopies : {copies}\n%%PDFTOPDFCollate : {str(collate).lower()}\n'.encode()
    offsets = [0]
    for i, obj in enumerate(objs, 1):
        offsets.append(len(pdf)); pdf += f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n'
    xref = len(pdf)
    pdf += f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode()
    for offset in offsets[1:]:
        pdf += f'{offset:010d} 00000 n \n'.encode()
    pdf += f'trailer\n<< /Root 1 0 R /Size {len(offsets)} >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    path.write_bytes(pdf)


@pytest.mark.parametrize('scale', [25, 50, 67, 100, 150])
def test_black_and_white_uniform_at_any_scale(driver, scale):
    backend, filt, _ = driver
    for tone, byte in [(0, 255), (255, 0)]:
        raw, nominal, scaled, final = filt.prepare(Image.new('L', (1536, 960), tone), scale, True, False)
        assert (nominal, scaled, final) == (240, round(240 * scale / 100), max(240, round(240 * scale / 100)))
        assert raw[:scaled * 48] == bytes([byte]) * scaled * 48
        assert raw[scaled * 48:] == bytes((final - scaled) * 48)


def test_crop_rotation_fit_and_trim(driver):
    _, filt, _ = driver
    im = Image.new('L', (1600, 960), 255)
    im.paste(0, (32, 100, 1568, 860))
    raw, n, s, h = filt.prepare(im, 50, False, True)
    assert n < 240 and h == s == round(n * .5)
    assert any(raw)
    rotated = filt.prepare(Image.new('L', (2560, 1200), 0), 100, True, False)
    assert rotated[1] == 640 and rotated[3] == 640
    fit = filt.prepare(Image.new('L', (1600, 960), 0), 100, True, False)
    assert fit[1] == round(240 * 384 / 400)


@pytest.mark.skipif(not shutil.which('gs'), reason='Ghostscript not installed')
@pytest.mark.parametrize('collate', [True, False])
def test_real_pdf_end_to_end(driver, tmp_path, collate):
    b, filt, path = driver
    pdf = tmp_path / 'fixture.pdf'; make_pdf(pdf, 2, collate)
    env = os.environ.copy(); env.pop('PPD', None)
    run = subprocess.run([sys.executable, str(path), '1', 'test', 'test', '2', 'LengthScale=50', str(pdf)],
                         check=True, capture_output=True, env=env)
    pages = b.read_pbms(io.BytesIO(run.stdout))
    assert len(pages) == 4 and all(isinstance(p, b.PreparedRows) and p.copies_done for p in pages)
    assert [any(p[0]) for p in pages] == ([True, False, True, False] if collate else [True, True, False, False])
    assert pages[0][:120] == [bytes([255])*48] * 120
    assert pages[0][120:] == [bytes(48)] * 120
    settings = b.parse_settings('LengthScale=50 LabelType=Gap')
    groups = b.plan_job(pages, 2, False, settings)
    assert sum(q for _, q in groups) == 4
    assert b.prepare_task(groups, settings) == groups
    assert len(groups[0][0]) == 240
    continuous = b.parse_settings('LengthScale=50 LabelType=Continuous StartFeed=5 ContinuousLength=Content')
    groups = b.plan_job(pages, 2, False, continuous)
    task = b.prepare_task(groups, continuous)
    assert len(task[0][0]) == 280
    assert task[0][0][:20] == [bytes(48)] * 20
    assert task[0][0][20:140] == [bytes([255])*48] * 120
    assert sum(q for _, q in task) == 4


def test_legacy_and_diagnostics(driver):
    b, _, _ = driver
    rows = b.read_pbms(io.BytesIO(b'P4\n384 4\n'+bytes([255])*192))
    assert not isinstance(rows[0], b.PreparedRows)
    settings = b.parse_settings('LengthScale=50 LengthMode=Shorten RowCompression=Off')
    assert settings.row_compression is True
    assert len(b.prepare_task(b.plan_job(rows, 1, False, settings), settings)[0][0]) == 2
    assert b.parse_settings('', {'RowCompression':'Off'}).row_compression is True
    assert b.parse_settings('').row_compression is True


def test_bad_metadata_rejected(driver):
    b, _, _ = driver
    with pytest.raises(ValueError):
        b.read_pbms(io.BytesIO(b'P4\n# NIIMBOT-PDF-1 4 3 50 1 1\n384 4\n'+bytes(192)))


def test_render_settings_and_ppd_defaults(driver, tmp_path):
    _, f, path = driver
    ppd = next((path.parent.parent / 'ppd').glob('*.ppd'))
    assert f.settings('', str(ppd)) == (100, True, False, 'fine', 'off', 1624)
    assert f.settings('RenderProfile=Standard StrokeEnhance=Off RenderDPI=812', str(ppd))[3:] == ('standard', 'off', 1624)
    assert f.settings('RenderProfile=invalid StrokeEnhance=invalid RenderDPI=2000')[3:] == ('fine', 'off', 1624)
    assert f.settings('RenderProfile=Precise StrokeEnhance=Strong RenderDPI=1218')[3:] == ('precise', 'off', 1624)
    assert '*DefaultResolution: 203dpi' in ppd.read_text(encoding='latin-1')
    assert '*DefaultLengthScale: 100' in ppd.read_text(encoding='latin-1')


@pytest.mark.parametrize('mode', ['subtle', 'strong'])
def test_weak_ridges_recovered_without_global_dilation(driver, mode):
    _, f, _ = driver
    im = Image.new('L', (16, 16), 255)
    # Two equally weak adjacent columns: restore a single stroke, not both.
    for y in range(2, 10):
        im.putpixel((3,y), 200); im.putpixel((4,y), 200)
    # Existing dark stroke with a light edge must not get wider.
    for y in range(2, 10):
        im.putpixel((8,y), 0); im.putpixel((9,y), 200)
    # Isolated noise is not a connected stroke.
    im.putpixel((13,13), 200)
    out = f.enhance_strokes(im, 185, mode)
    for y in range(2,10):
        assert out.getpixel((3,y)) == 200
        assert out.getpixel((4,y)) < 185
        assert out.getpixel((8,y)) == 0
        assert out.getpixel((9,y)) == 200
    assert out.getpixel((13,13)) == 200
    assert out.getpixel((0,0)) == 255
    assert f.enhance_strokes(im, 185, 'off').tobytes() == im.tobytes()


@pytest.mark.parametrize('dpi', [812,1218,1624])
@pytest.mark.parametrize('profile', ['precise','standard','fine','strong'])
def test_uniform_tones_all_profiles(driver, dpi, profile):
    _, f, _ = driver
    factor = dpi // 203
    for tone, byte in [(0,255),(255,0)]:
        raw, n, s, h = f.prepare(Image.new('L',(384*factor,40*factor),tone),50,True,False,factor,f.PROFILES[profile],'strong')
        assert (n,s,h)==(40,20,40)
        assert raw == bytes([byte])*48*20 + bytes(48*20)


@pytest.mark.skipif(not shutil.which('gs'), reason='Ghostscript not installed')
def test_real_small_vector_letters(driver, tmp_path):
    dpi=1624
    b, f, path = driver
    pdf = tmp_path/'letters.pdf'
    make_pdf(pdf, 1, True, [b'0 g BT /F1 5 Tf 4 45 Td (I l i 1 | Illicit) Tj ET\n', b'1 g 0 0 136.063 85.039 re f\n'])
    env = dict(os.environ); env.pop('PPD',None)
    results = []
    for profile, stroke in [('Standard','Off'), ('Fine','Subtle'), ('Strong','Strong')]:
        run = subprocess.run([sys.executable,str(path),'1','test','test','1',f'LengthScale=50 RenderDPI={dpi} RenderProfile={profile} StrokeEnhance={stroke}',str(pdf)],check=True,capture_output=True,env=env)
        assert b'1624 dpi grayscale' in run.stderr
        pages = b.read_pbms(io.BytesIO(run.stdout))
        assert len(pages)==2 and len(pages[0])==240 and len(pages[1])==240
        assert not any(any(row) for row in pages[1])
        results.append(sum(bin(byte).count('1') for row in pages[0] for byte in row))
    assert 0 < results[0] < results[1] <= results[2]


def test_media_defaults_and_presets(driver):
    import configparser
    b,f,path=driver
    assert b.parse_settings('').length_scale==100
    assert b.parse_settings('LabelType=Continuous').length_scale==50
    assert f.settings('')[0]==100
    assert f.settings('LabelType=Continuous')[0]==50
    ppd=next((path.parent.parent/'ppd').glob('*.ppd'))
    text=ppd.read_text(encoding='latin-1')
    for option in ('StrokeEnhance','RenderDPI','RowCompression'):
        assert '*OpenUI *'+option not in text
    profiles=configparser.ConfigParser();profiles.read(path.parent.parent/'config/profiles.conf')
    assert profiles['standard']['LengthScale']=='100' and profiles['standard']['PageSize']=='50x30'
    assert profiles['continuous']['LengthScale']=='50' and profiles['continuous']['PageSize']=='50x150'
    for key in ('standard','continuous'):
        opts=' '.join(k+'='+v for k,v in profiles[key].items() if k!='description')
        assert b.parse_settings(opts).length_scale==f.settings(opts)[0]==int(profiles[key]['LengthScale'])
