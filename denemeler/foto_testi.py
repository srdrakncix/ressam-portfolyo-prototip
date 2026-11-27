# -*- coding: utf-8 -*-
"""Fotoğraflar + ressamın menüsü (26 Kasım 2026).

    python denemeler/foto_testi.py

Gerçek tarayıcı (Edge) + sahte GitHub. Panelden üç fotoğraf eklenir (dikey,
yatay, kare; biri büyük telefon fotoğrafı gibi), birine açıklama yazılır,
biri gizlenir, yayınlanır. Sonra sahte depodaki içerikle sitenin bir kopyası
derlenir ve sınanır:
  - menü ressamın sırasıyla: Biography, Selected works, Notes, Photos,
    Videos, Contact (boş olanlar yok), sonda yasal bilgiler
  - Photos sayfası: fotoğraflar kırpılmadan, perdeyle açılıyor; tıklayınca
    büyüyor, okla sonrakine geçiyor, Esc kapatıyor; telefonda taşma yok
  - gizlenen fotoğraf sitede yok; dışarıya istek yok
"""
import functools, http.server, io, json, os, re, shutil, socketserver, subprocess, sys, tempfile, threading, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, BURASI)
from sahte_github import Depo  # noqa: E402
from playwright.sync_api import sync_playwright, expect  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

SITE = os.path.join(KOK, 'site')
JETON = 'github_pat_TEST_FOTO'
expect.set_options(timeout=30000)
sonuc = []
GECICI = tempfile.mkdtemp(prefix='foto-testi-')


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:220]) if ayrinti != '' else ''), flush=True)


def resim(ad, en, boy, renk):
    im = Image.new('RGB', (en, boy), renk)
    d = ImageDraw.Draw(im)
    for i in range(0, max(en, boy), max(en, boy) // 12):
        d.line([(i, 0), (0, i)], fill=(255, 255, 255), width=max(2, en // 300))
    # kenarlarda düz siyah şerit: fotoğrafta KIRPILMAMALI (eser değil)
    d.rectangle([0, 0, en - 1, 6], fill=(0, 0, 0))
    yol = os.path.join(GECICI, ad)
    im.save(yol, 'JPEG', quality=90)
    return yol


DIKEY = resim('atolye.jpg', 3000, 4000, (150, 90, 60))
YATAY = resim('sergi.jpg', 2400, 1350, (60, 110, 150))
KARE = resim('defter.jpg', 1200, 1200, (90, 140, 80))

r = subprocess.run([sys.executable, 'yayinla.py'], cwd=KOK, capture_output=True, text=True, encoding='utf-8',
                   errors='replace', env=dict(os.environ, YAYIN_HEDEF='yerel', PYTHONIOENCODING='utf-8'))
kontrol('yerel derleme', r.returncode == 0, r.stderr[-300:])
k_ = os.path.join(SITE, 'panel', 'kilit.json')
if os.path.exists(k_):
    os.remove(k_)
ilk = {}
for kok, _, fs in os.walk(os.path.join(KOK, 'icerik')):
    for f in fs:
        p = os.path.join(kok, f)
        b = open(p, 'rb').read()
        if f.endswith('.json'):
            b = b.replace(b'\r\n', b'\n')
        ilk[os.path.relpath(p, KOK).replace(os.sep, '/')] = b
depo = Depo(ilk, JETON)
y = json.load(io.open(os.path.join(SITE, 'yayin.json'), encoding='utf-8'))
y['izler'] = depo.izler()
io.open(os.path.join(SITE, 'yayin.json'), 'w', encoding='utf-8').write(json.dumps(y))


class Sessiz(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def sunucu(dizin):
    s = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Sessiz, directory=dizin))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


srv = sunucu(SITE)
ADRES = 'http://127.0.0.1:%d/' % srv.server_address[1]
BEKLENEN_SIRA = ['/biyografi', '/galeri', '/atolye', '/fotograflar', '/video', '/iletisim']

with sync_playwright() as pw:
    tr = pw.chromium.launch(channel='msedge')

    # ── 0) fotoğraf yokken ────────────────────────────────────────────────
    pg = tr.new_page(viewport={'width': 1440, 'height': 900})
    pg.goto(ADRES + 'onizleme/#/fotograflar')
    pg.wait_for_timeout(1200)
    rotalar = pg.evaluate("[...document.querySelectorAll('#menu a.nav-item')].map(a => a.dataset.route)")
    kontrol('menü ressamınki: altı satır, sırası aynı, boşlar da var',
            [x for x in rotalar if x in BEKLENEN_SIRA] == list(BEKLENEN_SIRA), rotalar)
    kontrol('fotoğraf yokken /fotograflar "hazırlanıyor" diyor',
            pg.evaluate('location.hash') == '#/fotograflar' and
            'This section is being prepared.' in pg.evaluate("document.body.innerText"))
    kontrol('menüde eski satırlar yok (Recent / seri / sergiler)',
            not any(x in rotalar for x in ('/son', '/sergiler', '/koleksiyon', '/yayinlar', '/basin'))
            and not any(x.startswith('/seri/') for x in rotalar), rotalar)
    menu = pg.evaluate("document.getElementById('menu').textContent")
    kontrol('menüde "Selected Works" (Gallery değil)', 'Selected Works' in menu and 'Gallery' not in menu,
            re.sub(r'\s+', ' ', menu)[:160])
    kontrol('menünün sonunda yasal bilgiler', rotalar[-1] == '/yasal', rotalar)
    pg.close()

    # ── 1) panel: üç fotoğraf ─────────────────────────────────────────────
    ctx = tr.new_context(viewport={'width': 1360, 'height': 900}, locale='tr-TR')
    ctx.route('https://api.github.com/**', depo.playwright_yolu)
    ctx.add_init_script("localStorage.setItem('saglam-panel-anahtar', '%s')" % JETON)
    pg = ctx.new_page()
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))
    pg.goto(ADRES + 'panel/')
    expect(pg.locator('.eser-kart').first).to_be_visible()
    pg.locator('#sekmeler').get_by_text('Fotoğraflar').click()
    expect(pg.get_by_role('heading', name='Fotoğraflar', exact=True)).to_be_visible()
    kontrol('panelde Fotoğraflar bölümü', True)
    pg.set_input_files('#foto-dosya', [DIKEY, YATAY, KARE])
    t0 = time.time()
    while pg.evaluate("T.site.fotograflar.filter(f => f.dosya && !f._yukleniyor).length") < 3 and time.time() - t0 < 60:
        pg.wait_for_timeout(300)
    l = pg.evaluate("T.site.fotograflar.map(f => [f.dosya, f.oran])")
    kontrol('üç fotoğraf yüklendi', len(l) == 3 and all(x[0] for x in l), l)
    kontrol('dikey fotoğrafın oranı korunmuş (kenar kırpılmadı)', abs(l[0][1] - 0.75) < 0.002, l[0])
    kontrol('panelde üç küçük resim görünüyor',
            pg.evaluate("[...document.querySelectorAll('.foto-on img')].filter(i => i.complete && i.naturalWidth > 0).length") == 3)
    pg.locator('[data-foto] textarea').first.fill('Atölyede, Kasım 2026')
    pg.locator('[data-foto]').nth(2).get_by_text('Sitede görünsün').click()
    pg.screenshot(path=os.path.join(BURASI, 'foto-panel.png'), full_page=True)
    n = depo.patch_sayisi
    pg.get_by_role('button', name='Yayınla', exact=True).click()
    t0 = time.time()
    while depo.patch_sayisi == n and time.time() - t0 < 60:
        pg.wait_for_timeout(200)
    dosyalar = depo.dosyalar()
    sj = json.loads(dosyalar['icerik/site.json'])
    fl = sj.get('fotograflar', [])
    kontrol('site.json’da 3 fotoğraf, üçüncüsü gizli', len(fl) == 3 and fl[2].get('gizli') and not fl[0].get('gizli'),
            [(x['dosya'], x.get('gizli')) for x in fl])
    kontrol('açıklama yazıldı', fl and fl[0]['aciklama']['tr'] == 'Atölyede, Kasım 2026')
    kontrol('taslak alanı (_yukleniyor) yazılmadı', not any('_yukleniyor' in x for x in fl))
    kontrol('fotoğraf dosyaları depoda', all(('icerik/gorseller/' + x['dosya']) in dosyalar for x in fl))
    buyuk = Image.open(io.BytesIO(dosyalar['icerik/gorseller/' + fl[0]['dosya']]))
    kontrol('büyük fotoğraf 2400 px\'e küçültüldü', max(buyuk.size) == 2400, buyuk.size)
    kontrol('panelde hata yok', not hs, hs[:2])
    ctx.close()

    # ── 2) bu içerikle sitenin bir kopyası ─────────────────────────────────
    kopya = os.path.join(GECICI, 'depo')
    shutil.copytree(KOK, kopya, ignore=shutil.ignore_patterns('.git', 'site', 'output', 'kaynak', 'cache', 'arsiv',
                                                              '*.png', '__pycache__', '.wrangler', 'node_modules'))
    shutil.rmtree(os.path.join(kopya, 'icerik'))
    for p, b in dosyalar.items():
        if p.startswith('icerik/'):
            os.makedirs(os.path.dirname(os.path.join(kopya, p)), exist_ok=True)
            open(os.path.join(kopya, p), 'wb').write(b)
    r = subprocess.run([sys.executable, 'yayinla.py'], cwd=kopya, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=dict(os.environ, YAYIN_HEDEF='site', PYTHONIOENCODING='utf-8'))
    kontrol('fotoğraflı site derlendi', r.returncode == 0, (r.stdout + r.stderr)[-300:])
    r2 = subprocess.run([sys.executable, 'denetim.py'], cwd=kopya, capture_output=True, text=True, encoding='utf-8',
                        errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    kontrol('fotoğraflı site denetimden geçti', r2.returncode == 0, r2.stdout[-300:])
    ksite = os.path.join(kopya, 'site')
    fas = sorted(os.listdir(os.path.join(ksite, 'assets', 'foto')))
    fas = [x for x in fas if x.startswith('foto-')]   # not-*: Notlar sayfasının görseli
    kontrol('sitede yalnız görünen iki fotoğraf (büyük + küçük)', len(fas) == 4, fas)
    srv2 = sunucu(ksite)
    A2 = 'http://127.0.0.1:%d/onizleme/' % srv2.server_address[1]

    sayfa = tr.new_page(viewport={'width': 1440, 'height': 900})
    disari, sh = [], []
    sayfa.on('request', lambda q: disari.append(q.url) if not q.url.startswith('http://127.0.0.1') and not q.url.startswith('data:') else None)
    sayfa.on('pageerror', lambda e: sh.append(str(e)))
    sayfa.goto(A2)
    sayfa.wait_for_timeout(1000)
    rotalar = sayfa.evaluate("[...document.querySelectorAll('#menu a.nav-item')].map(a => a.dataset.route)")
    kontrol('menüde Photos satırı, ressamın sırasında', '/fotograflar' in rotalar and
            [x for x in rotalar if x in BEKLENEN_SIRA] == [x for x in BEKLENEN_SIRA if x in rotalar], rotalar)
    bekleyen = sayfa.evaluate("KABUK.git('/fotograflar'), document.querySelectorAll('.foto.bekliyor').length")
    kontrol('kareler ilk anda kapalı (perde)', bekleyen == 2, bekleyen)
    sayfa.wait_for_timeout(2800)
    kontrol('sonra hepsi açıldı', sayfa.evaluate("document.querySelectorAll('.foto.bekliyor').length") == 0)
    kontrol('sitede iki fotoğraf (gizli yok)', sayfa.evaluate("document.querySelectorAll('.foto').length") == 2)
    kirpma = sayfa.evaluate("""[...document.querySelectorAll('.foto-kare img')].map(i => {
        const r = i.getBoundingClientRect(); return Math.abs(r.width / r.height - i.naturalWidth / i.naturalHeight); })""")
    kontrol('fotoğraflar kırpılmadan (kutu oranı = fotoğraf oranı)', kirpma and max(kirpma) < 0.01, kirpma)
    kontrol('açıklama sayfada', 'Atölyede, Kasım 2026' in sayfa.evaluate("document.querySelector('.fotolar').innerText"))
    sayfa.screenshot(path=os.path.join(BURASI, 'foto-site-masa.png'), full_page=True)

    sayfa.locator('.foto-kare').first.click()
    sayfa.wait_for_timeout(1200)
    kontrol('tıklayınca büyük görünüm açıldı', sayfa.evaluate("!!document.querySelector('.vkutu.acik .foto-buyuk')"))
    oran = sayfa.evaluate("""(() => { const k = document.querySelector('.foto-buyuk').getBoundingClientRect();
        return k.width / k.height; })()""")
    kontrol('büyük görünüm dikey fotoğrafın oranında', abs(oran - 0.75) < 0.01, oran)
    kontrol('büyük görünümde açıklama', 'Atölyede' in sayfa.evaluate("document.querySelector('.vkutu-ad').textContent"))
    sayfa.screenshot(path=os.path.join(BURASI, 'foto-site-buyuk.png'))
    sayfa.keyboard.press('ArrowRight')
    sayfa.wait_for_timeout(500)
    oran2 = sayfa.evaluate("""(() => { const k = document.querySelector('.foto-buyuk').getBoundingClientRect();
        return k.width / k.height; })()""")
    kontrol('sağ ok sonraki fotoğrafa geçti (yatay)', abs(oran2 - 2400 / 1350) < 0.02, oran2)
    sayfa.keyboard.press('Escape')
    sayfa.wait_for_timeout(800)
    kontrol('Esc kapattı', not sayfa.evaluate("!!document.querySelector('.vkutu')"))
    kontrol('kapanınca sayfa kaydırılabiliyor', sayfa.evaluate("document.documentElement.style.overflow") == '')

    tel = tr.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    tel.goto(A2 + '#/fotograflar')
    tel.wait_for_timeout(3000)
    kontrol('telefonda yana taşma yok', tel.evaluate("document.documentElement.scrollWidth <= innerWidth"))
    sutun = tel.evaluate("new Set([...document.querySelectorAll('.foto')].map(e => Math.round(e.getBoundingClientRect().left))).size")
    kontrol('telefonda tek sütun', sutun == 1, sutun)
    tel.screenshot(path=os.path.join(BURASI, 'foto-site-tel.png'), full_page=True)

    for dil, ad in (('fr', 'Photos'), ('tr', 'Fotoğraflar')):
        sayfa.evaluate("l => localStorage.setItem('cs-lang', l)", dil)
        sayfa.goto(A2 + '#/fotograflar')
        sayfa.reload()
        sayfa.wait_for_timeout(900)
        kontrol('başlık ' + dil, sayfa.evaluate("document.querySelector('#panel h1:not(.gorunmez)').textContent") == ad)
    kontrol('dışarıya istek yok', not disari, disari[:4])
    kontrol('sitede hata yok', not sh, sh[:2])
    tr.close()

srv.shutdown()
shutil.rmtree(GECICI, ignore_errors=True)
print('\n%d/%d gecti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
