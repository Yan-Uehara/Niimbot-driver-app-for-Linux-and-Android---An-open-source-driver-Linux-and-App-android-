"""Desktop Chromium checks for the bundled WebView UI with a mocked Android bridge.
Install playwright and Chromium to run. Inlining local assets avoids starting a server.
This does not exercise Android APIs or the production CSP/navigation path.
"""
from pathlib import Path
import re, os
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parents[1] / 'app/src/main/assets'
HTML = (ROOT/'index.html').read_text()
HTML = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>', '', HTML)
HTML = re.sub(r'<link rel="stylesheet" href="([^"]+)">', lambda m:'<style>'+ (ROOT/m[1]).read_text()+'</style>', HTML)
HTML = re.sub(r'<script src="([^"]+)" defer></script>', '', HTML)
SCRIPTS = ['locales/en.js','locales/pt-BR.js','i18n.js','layout.js','app.js']
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM','/usr/bin/chromium'),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
    errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content(HTML)
    page.evaluate('window.B1={storeLibrary:s=>{window.savedJSON=s;return true},appearance:()=>{},run:(...args)=>{window.jobArgs=args},save:()=>{}};window.confirm=()=>true;window.prompt=()=>"Reusable layout"')
    for file in SCRIPTS: page.add_script_tag(content=(ROOT/file).read_text())
    count=0
    def check(expr):
        global count
        assert page.evaluate(expr),expr
        count+=1
    check('document.documentElement.dataset.theme==="dark"')
    check('draft.paper.scale===100 && library.papers.length===2 && library.papers[1].paper.scale===50')
    page.locator('[data-tab="printer"]').click();page.locator('#continuous').click()
    check('draft.paper.type===3 && draft.paper.length===150 && draft.paper.scale===50')
    page.locator('#standard').click();check('draft.paper.type===1 && draft.paper.length===30 && draft.paper.scale===100')
    page.locator('#type').select_option('3');check('draft.paper.scale===50')
    page.locator('#type').select_option('1');check('draft.paper.scale===100')
    page.locator('[data-tab="designer"]').click()
    check('!document.getElementById("stroke") && !document.getElementById("compress") && !document.getElementById("dpi")')
    check('draft.fields.length===12 && !draft.fields.find(f=>f.key==="roaster").enabled')
    check('Object.keys(B1Locales.en.strings).every(k=>k in B1Locales["pt-BR"].strings)')
    check('document.querySelectorAll(".slot-row").length===8')
    page.locator('.element-row').nth(0).locator('button').nth(1).click()
    check('draft.fields[0].key==="origin" && draft.fields[1].key==="name"')
    check('document.querySelector(".slot-row").textContent.includes("1Origin")')
    page.locator('.element-row').nth(0).locator('input').uncheck()
    check('document.querySelectorAll(".slot-row").length===7 && draft.fields[0].enabled===false')
    page.locator('.element-row').nth(0).locator('input').check()
    page.locator('#addField').click()
    check('draft.fields.length===13 && draft.fields[12].key==="custom"')
    page.locator('.field-title-input').last.fill('São ~ café & ação\nTítulo muito comprido')
    check('draft.fields[12].title.includes("São ~ café & ação") && draft.fields[12].title.includes("\\n")')
    check('cellLayout(draft.fields[12],90,Infinity,5).lines.map(l=>l.text).join(" ").includes("São ~ café & ação")')
    check('getComputedStyle(document.querySelector(".field-card:last-child h3")).overflowWrap==="anywhere"')
    page.get_by_role('button',name='Remove',exact=True).click()
    check('draft.fields.length===12')
    page.evaluate('''()=>{draft.fields=defaultFields();const values={name:'Sítio Boa Vista',origin:'Campo das Vertentes - MG',variety:'Catuaí Amarelo',process:'Natural',sensory:'Chocolate e laranja',roastDate:'2026-12-03',expiryDate:'2027-12-03'};for(const f of draft.fields)if(f.key in values)f.value=values[f.key];renderFields();refreshPreview()}''')
    check('!blocked && currentPlan.bad.length===0')
    check('currentPlan.lines.some(l=>l.text==="03/12/26")')
    page.locator('#designerPreview').click()
    check('jobArgs[1]==="designer" && jobArgs[6]===false && JSON.parse(jobArgs[2]).lines.some(l=>l.text==="Natural")')
    check('JSON.parse(jobArgs[2]).lines.every(l=>l.x>=0 && l.y>=0 && l.x+l.w<=JSON.parse(jobArgs[2]).w+.2)')
    page.locator('#labelName').fill('Coffee A'); page.locator('#saveLabel').click(); page.locator('#saveTemplate').click()
    check('library.labels.length===2 && library.labels.some(l=>l.template&&l.fields.every(f=>!f.value))')
    page.locator('[data-tab="printer"]').click();page.locator('#length').fill('45.5');page.locator('#length').dispatch_event('change');page.locator('#presetName').fill('Custom 45.5');page.locator('#savePaper').click()
    check('library.papers.length===3 && library.papers[0].paper.length===45.5')
    page.locator('#length').fill('48');page.locator('#length').dispatch_event('change');page.locator('#updatePaper').click()
    check('library.papers.length===3 && library.papers[0].paper.length===48')
    page.locator('[data-tab="gallery"]').click()
    check('document.querySelectorAll("#labelGallery .gallery-card").length===2 && document.querySelectorAll("#paperGallery .gallery-card").length===3')
    page.locator('#gallerySearch').fill('Coffee A');check('document.querySelectorAll("#labelGallery .gallery-card").length===1')
    page.locator('#labelGallery button').first.click();check('draft.paper.length===30 && draft.name==="Coffee A"')
    page.locator('#designerPaper').select_option(label='Custom 45.5 · 50 × 48 mm');check('draft.paper.length===48 && document.getElementById("length").value==="48"')
    page.locator('[data-tab="settings"]').click();page.locator('#language').select_option('pt-BR');check('document.documentElement.lang==="pt-BR" && document.querySelector("[data-tab=designer]").textContent==="Editor"')
    page.locator('#theme').select_option('light');check('document.documentElement.dataset.theme==="light"')
    page.evaluate('window.restoreLibrary(savedJSON)');check('locale==="pt-BR" && library.prefs.theme==="light" && library.labels.length===2 && library.papers.length===3')
    page.evaluate('window.importLibrary(JSON.stringify({version:1,coffees:[{name:"Legacy",origin:"MG",quantity:"250",roastDate:"2026-12-01"}]}))');check('library.labels.length===3 && library.labels[0].fields.find(f=>f.key==="quantity").value==="250 g"')
    page.locator('[data-tab="designer"]').click();page.evaluate('draft.paper.length=5;refreshPreview()');check('blocked && document.getElementById("designerPrint").disabled')
    page.evaluate('window.restoreLibrary(savedJSON)');page.evaluate('window.busy(true)');check('document.getElementById("cancel").hidden===false && document.getElementById("saveLabel").disabled')
    page.evaluate('window.busy(false)');check('document.getElementById("cancel").hidden && !document.getElementById("saveLabel").disabled')
    assert not errors,errors
    print(f'{count} WebView UI checks passed (mock native bridge)')
    browser.close()
