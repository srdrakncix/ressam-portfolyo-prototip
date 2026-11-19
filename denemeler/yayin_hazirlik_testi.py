# -*- coding: utf-8 -*-
"""Yayına açılmadan önceki taramanın (19 Kasım 2026) düzeltmeleri.

    python denemeler/yayin_hazirlik_testi.py

Site AÇIK derlenir (yayinla.YAKINDA = False; depodaki site.json'a dokunulmaz),
gerçek tarayıcıda (Edge) bakılır:
  - yazı tipi sitenin içinden; Google'a ya da başka bir adrese istek yok
  - yasal bilgiler sayfası (üç dil), her sayfanın dibinde telif satırı
  - eser sayfası: künye tek kez; /eser/<ad>/ adresi doğrudan eseri açıyor
  - paylaşım kartı 1200x630 JPEG; eser kartları; Google bilgisi (JSON-LD)
  - alt metinde Türkçe teknik kalmadı; "1 série"; menüde yasal bağlantı
  - katman açıkken sağda şerit yok
Sonunda site yeniden normal (site.json'a göre) derlenir.
"""
import functools, http.server, io, json, os, re, socketserver, subprocess, sys, threading
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
SITE = os.path.join(KOK, 'site')
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

sonuc = []


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:220]) if ayrinti != '' else ''), flush=True)


def derle(acik):
    kod = 'import yayinla; yayinla.YAKINDA = %s; yayinla.main()' % ('False' if acik else 'None')
    r = subprocess.run([sys.executable, '-c', kod], cwd=KOK, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=dict(os.environ, YAYIN_HEDEF='yerel', PYTHONIOENCODING='utf-8'))
    return r


r = derle(True)
kontrol('site açık derleniyor', r.returncode == 0, r.stderr[-300:])
oku = lambda *p: io.open(os.path.join(SITE, *p), encoding='utf-8').read()
ana = oku('index.html')
gal = oku('galeri', 'index.html')
kontrol('sayfalarda Google yazı tipi isteği yok', 'fonts.g' not in ana + gal)
for f in ('cormorant-latin.woff2', 'cormorant-latin-ext.woff2', 'cormorant-italik-latin.woff2',
          'cormorant-italik-latin-ext.woff2', 'OFL.txt'):
    kontrol('assets/yazi/' + f, os.path.exists(os.path.join(SITE, 'assets', 'yazi', f)))
m = re.search(r'<meta property="og:image" content="https://saglam.fr/(assets/paylas/ana\.jpg)">', ana)
kontrol('ana sayfa paylaşım görseli JPEG kart', m, re.findall(r'og:image" content="[^"]*', ana))
im = Image.open(os.path.join(SITE, 'assets', 'paylas', 'ana.jpg'))
kontrol('kart 1200x630 JPEG', im.size == (1200, 630) and im.format == 'JPEG', (im.size, im.format))
kontrol('og:image ölçüsü ve site adı', 'og:image:width" content="1200"' in ana and 'og:site_name' in ana)
kontrol('galeri sayfası da kartı kullanıyor', 'assets/paylas/ana.jpg' in gal)
d1 = re.search(r'<meta name="description" content="([^"]*)"', ana).group(1)
d2 = re.search(r'<meta name="description" content="([^"]*)"', gal).group(1)
kontrol('galerinin açıklaması ana sayfadan farklı', d1 != d2, (d1, d2))
ld = re.findall(r'<script type="application/ld\+json">(.*?)</script>', ana, re.S)
kontrol('ana sayfada Google kişi bilgisi', ld and json.loads(ld[0])['@type'] == 'Person', ld[:1])

eserler = sorted(os.listdir(os.path.join(SITE, 'eser')))
N = len([f for f in os.listdir(os.path.join(KOK, 'icerik', 'eserler')) if f.endswith('.json')])
kontrol('her eserin kendi sayfası', len(eserler) == N, eserler)
e3 = oku('eser', 'eser-3', 'index.html')
kontrol('eser sayfası canonical kendi adresi', '<link rel="canonical" href="https://saglam.fr/eser/eser-3/">' in e3)
kontrol('eser sayfası kartı kendi eseri', 'og:image" content="https://saglam.fr/assets/paylas/eser-3.jpg"' in e3)
kontrol('eser sayfasında og:image tek', e3.count('og:image:width') == 1)
ld3 = json.loads(re.findall(r'<script type="application/ld\+json">(.*?)</script>', e3, re.S)[0])
kontrol('eser sayfasında VisualArtwork', ld3['@type'] == 'VisualArtwork' and ld3['artMedium'], ld3)
sm = oku('sitemap.xml')
kontrol('site haritasında eser sayfaları', sm.count('/eser/') == N)

# ── tarayıcı ─────────────────────────────────────────────────────────────
class Sessiz(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


H = functools.partial(Sessiz, directory=SITE)
srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = 'http://127.0.0.1:%d/' % srv.server_address[1]
EKRAN = os.path.join(BURASI, 'hazirlik')
os.makedirs(EKRAN, exist_ok=True)

with sync_playwright() as p:
    tr = p.chromium.launch(channel='msedge')
    bag = tr.new_context(viewport={'width': 1440, 'height': 900})
    sayfa = bag.new_page()
    disari, yok, hatalar = [], [], []
    sayfa.on('request', lambda q: disari.append(q.url) if not q.url.startswith(URL) and not q.url.startswith('data:') else None)
    sayfa.on('response', lambda s: yok.append(s.url) if s.status >= 400 else None)
    sayfa.on('pageerror', lambda e: hatalar.append(str(e)))

    sayfa.goto(URL)
    sayfa.wait_for_timeout(2600)
    kontrol('yazı tipi yüklendi (sitenin içinden)',
            sayfa.evaluate("document.fonts.check('20px \"Cormorant Garamond\"') && [...document.fonts].some(f => f.status === 'loaded')"))
    kontrol('ana sayfada ana başlık (h1)', sayfa.evaluate("!!document.querySelector('#panel h1')"))
    alt = sayfa.evaluate("document.querySelector('#panel > footer.alt-bilgi') && document.querySelector('#panel > footer.alt-bilgi').textContent")
    kontrol('alt bilgi: © ve yasal bağlantı', alt and '©' in alt and 'Legal notice' in alt, alt)
    kontrol('alt bilgi sayfanın en sonunda',
            sayfa.evaluate("document.querySelector('#panel').lastElementChild.matches('footer.alt-bilgi')"))
    kontrol('alt bilgi tek', sayfa.evaluate("document.querySelectorAll('footer.alt-bilgi').length") == 1)
    sayfa.screenshot(path=os.path.join(EKRAN, 'ana-alt.png'), full_page=True)

    # menü: yasal bağlantı ve sağ kenar
    sayfa.click('#hamburger') if sayfa.query_selector('#hamburger') else sayfa.evaluate("document.getElementById('menu').showPopover()")
    sayfa.wait_for_timeout(900)
    kontrol('menüde yasal bilgiler', sayfa.evaluate("[...document.querySelectorAll('#menu a')].some(a => a.dataset.route === '/yasal')"))
    kenar = sayfa.evaluate("(() => { const e = document.elementFromPoint(innerWidth - 4, innerHeight / 2); return e ? e.tagName : null; })()")
    kontrol('menü açıkken sağ kenar boş değil (şerit yok)', kenar not in (None, 'HTML'), kenar)
    sayfa.screenshot(path=os.path.join(EKRAN, 'menu-acik.png'))
    sayfa.keyboard.press('Escape')
    sayfa.wait_for_timeout(500)

    for dil, beklenen in (('en', 'Legal notice'), ('fr', 'Mentions légales'), ('tr', 'Yasal bilgiler')):
        sayfa.evaluate("l => localStorage.setItem('cs-lang', l)", dil)
        sayfa.goto(URL + '#/yasal')
        sayfa.reload()
        sayfa.wait_for_timeout(900)
        h1 = sayfa.evaluate("document.querySelector('#panel h1:not(.gorunmez)').textContent")
        metin = sayfa.evaluate("document.querySelector('#panel').innerText")
        kontrol('yasal sayfa ' + dil, h1 == beklenen and 'GitHub, Inc.' in metin and 'SAGLAM' in metin, h1)
        sayfa.screenshot(path=os.path.join(EKRAN, 'yasal-%s.png' % dil), full_page=True)
        if dil == 'fr':
            kontrol('yasal sayfa: çerez yok, izleme yok (fr)', 'aucun cookie' in metin, metin[-200:])

    sayfa.evaluate("localStorage.setItem('cs-lang', 'fr')")
    sayfa.goto(URL + '#/son')
    sayfa.reload()
    sayfa.wait_for_timeout(900)
    lede = sayfa.evaluate("document.querySelector('.lede p').textContent")
    kontrol('"1 série" tekil (fr)', '1 série.' in lede and 'séries' not in lede.split(',')[1], lede)
    kontrol('yıl yokken "en yeniden" demiyor', 'récente' not in lede, lede)
    sayfa.wait_for_timeout(1500)
    alts = sayfa.evaluate("[...document.querySelectorAll('#panel img')].map(i => i.alt).filter(Boolean)")
    kontrol('alt metinlerde Türkçe teknik yok (fr)', alts and not any('Tuval' in a for a in alts), alts[:2])
    kontrol('alt metin Fransızca teknik', any('Huile sur toile' in a for a in alts), alts[:2])

    sayfa.evaluate("localStorage.setItem('cs-lang', 'en')")
    sayfa.goto(URL + '#/eser/eser-3')
    sayfa.reload()
    sayfa.wait_for_timeout(1200)
    metin = sayfa.evaluate("document.querySelector('#panel').innerText")
    kontrol('eser sayfasında teknik tek kez', metin.count('Oil on canvas') == 1, metin.count('Oil on canvas'))
    kontrol('eser sayfasında ölçü tek kez', metin.count('80') == 1 or metin.count('120 cm') <= 1, metin[:300])
    bos_dt = sayfa.evaluate("[...document.querySelectorAll('#panel dt')].filter(d => !d.textContent.trim()).length")
    kontrol('eser künyesinde boş sol sütun yok', bos_dt == 0, bos_dt)
    sayfa.screenshot(path=os.path.join(EKRAN, 'eser-3.png'), full_page=True)

    # /eser/<ad>/ adresi doğrudan eseri açıyor, görseller yükleniyor
    yok.clear()
    sayfa.goto(URL + 'eser/eser-9/')
    sayfa.wait_for_timeout(2000)
    kontrol('/eser/eser-9/ eseri açıyor', sayfa.evaluate("location.hash") == '#/eser/eser-9' and
            sayfa.evaluate("document.title").startswith(sayfa.evaluate("SITE.works.find(w => w.slug === 'eser-9').title")),
            sayfa.evaluate("location.hash + ' | ' + document.title"))
    kontrol('/eser/eser-9/ görselleri yüklendi',
            sayfa.evaluate("[...document.querySelectorAll('#panel img')].every(i => !i.src || i.complete && i.naturalWidth > 0)"))
    kontrol('/eser/eser-9/ yazı tipi yüklendi', sayfa.evaluate("[...document.fonts].some(f => f.status === 'loaded')"))
    sayfa.screenshot(path=os.path.join(EKRAN, 'eser-9-adres.png'))
    sayfa.evaluate("location.hash = '#/galeri'")
    sayfa.wait_for_url(re.compile(r'.*/galeri/.*'), timeout=8000)
    kontrol('eser sayfasından galeriye geçiş', sayfa.url.startswith(URL + 'galeri/'), sayfa.url)
    sayfa.wait_for_timeout(2500)

    # galeri: büyük görünüm açıkken sağ kenar
    sayfa.goto(URL + 'galeri/#/eser/eser-3')
    sayfa.wait_for_timeout(2500)
    kenar = sayfa.evaluate("(() => { const e = document.elementFromPoint(innerWidth - 4, innerHeight / 2); return e ? e.tagName + '#' + e.id : null; })()")
    kontrol('galeri büyük görünümde sağ kenar boş değil', kenar and not kenar.startswith('HTML'), kenar)
    sayfa.screenshot(path=os.path.join(EKRAN, 'galeri-detay.png'))

    kontrol('dış adrese istek yok', not disari, disari[:5])
    kontrol('404 yok', not yok, yok[:5])
    kontrol('sayfa hatası yok', not hatalar, hatalar[:3])
    tr.close()
srv.shutdown()

r = derle(False)
kontrol('normal derleme geri alındı (site.json\'a göre)', r.returncode == 0, r.stderr[-200:])

# ── panel: kısa künye, yasal bilgiler, eserin tekniği ─────────────────────
sys.path.insert(0, BURASI)
sys.path.insert(0, KOK)
from sahte_github import Depo  # noqa: E402
import site_veri as V  # noqa: E402
import tempfile  # noqa: E402
JETON = 'github_pat_TEST_HAZIRLIK'
ilk = {}
for kok, _, fs in os.walk(os.path.join(KOK, 'icerik')):
    for f in fs:
        yol = os.path.join(kok, f)
        b = open(yol, 'rb').read()
        if f.endswith('.json'):
            b = b.replace(b'\r\n', b'\n')
        ilk[os.path.relpath(yol, KOK).replace(os.sep, '/')] = b
depo = Depo(ilk, JETON)
y = json.load(io.open(os.path.join(SITE, 'yayin.json'), encoding='utf-8'))
y['izler'] = depo.izler()
io.open(os.path.join(SITE, 'yayin.json'), 'w', encoding='utf-8').write(json.dumps(y))
k_ = os.path.join(SITE, 'panel', 'kilit.json')
if os.path.exists(k_):
    os.remove(k_)
srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = 'http://127.0.0.1:%d/' % srv.server_address[1]
with sync_playwright() as p:
    tr = p.chromium.launch(channel='msedge')
    ctx = tr.new_context(viewport={'width': 1360, 'height': 900}, locale='tr-TR')
    ctx.route('https://api.github.com/**', depo.playwright_yolu)
    ctx.add_init_script("localStorage.setItem('saglam-panel-anahtar', '%s')" % JETON)
    pg = ctx.new_page()
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))
    pg.goto(URL + 'panel/')
    pg.wait_for_selector('.eser-kart', timeout=20000)
    kontrol('panel açılışta değişiklik yok', pg.evaluate('degisiklikler().length') == 0, pg.evaluate('degisiklikler()'))
    pg.evaluate("cekmeceAc('eser-3')")
    pg.wait_for_timeout(500)
    kontrol('eser çekmecesinde "Teknik farklıysa"', pg.get_by_text('Teknik farklıysa').count() == 1)
    kontrol('çekmeceyi açmak değişiklik sayılmıyor', pg.evaluate('degisiklikler().length') == 0, pg.evaluate('degisiklikler()'))
    pg.get_by_text('Teknik farklıysa').click()
    pg.locator('details[open] textarea, details[open] input').first.fill('Tuval üzerine akrilik')
    pg.keyboard.press('Escape')
    pg.evaluate("bolumAc('sanatci')")
    pg.get_by_label('Doğum yılı').fill('1970')
    pg.get_by_label('Yaşadığı ve çalıştığı şehir').fill('Paris')
    pg.evaluate("bolumAc('iletisim')")
    pg.get_by_label('Ad soyad').fill('Deneme Ad')
    pg.get_by_label('SIRET ya da Maison des Artistes no').fill('SIRET 123')
    pg.screenshot(path=os.path.join(EKRAN, 'panel-yasal.png'), full_page=True)
    n = depo.patch_sayisi
    pg.get_by_role('button', name='Yayınla', exact=True).click()
    import time
    t0 = time.time()
    while depo.patch_sayisi == n and time.time() - t0 < 30:
        pg.wait_for_timeout(200)
    son = depo.dosyalar()
    sj = json.loads(son['icerik/site.json'])
    sn = sj['sanatci']
    kontrol('yayınlanan site.json: doğum yılı, şehir, yasal ad, SIRET',
            (sn.get('dogum_yili'), sn.get('sehir'), sn.get('yasal_ad'), sn.get('siret')) == ('1970', 'Paris', 'Deneme Ad', 'SIRET 123'), sn)
    e3 = json.loads(son['icerik/eserler/eser-3.json'])
    kontrol('yayınlanan eser-3: teknik', (e3.get('teknik') or {}).get('tr') == 'Tuval üzerine akrilik', e3.get('teknik'))
    e4 = json.loads(son['icerik/eserler/eser-4.json'])
    kontrol('öteki eserlere teknik eklenmedi', 'teknik' not in e4)
    kontrol('panelde hata yok', not hs, hs[:2])
    tr.close()
srv.shutdown()
gecici = os.path.join(tempfile.gettempdir(), 'site-hazirlik.json')
io.open(gecici, 'w', encoding='utf-8').write(json.dumps(sj, ensure_ascii=False))
S2 = V.oku(gecici)
kontrol('derleme yeni alanları okuyor', S2['sanatci']['sehir'] == 'Paris' and S2['sanatci']['siret'] == 'SIRET 123')
os.remove(gecici)
print('\n%d/%d geçti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
