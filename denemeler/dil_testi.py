# -*- coding: utf-8 -*-
"""Ressamın 19 Kasım 2026 istekleri: ana dil İngilizce, "Works" -> "Selected Works",
kaydedip yayınlamadığı iki yeni eser sitede.

    python denemeler/dil_testi.py

Gerçek tarayıcı (Edge) + sahte GitHub. Tarayıcı dili bilerek Fransızca:
site yine de ana dilde (İngilizce) açılmalı.
"""
import functools, http.server, io, json, os, re, socketserver, subprocess, sys, tempfile, threading, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, BURASI)
sys.path.insert(0, KOK)
import site_veri as V  # noqa: E402
from sahte_github import Depo  # noqa: E402
from playwright.sync_api import sync_playwright, expect  # noqa: E402

SITE = os.path.join(KOK, 'site')
JETON = 'github_pat_TEST_DIL'
N = len([f for f in os.listdir(os.path.join(KOK, 'icerik', 'eserler')) if f.endswith('.json')])
expect.set_options(timeout=20000)
sonuc = []


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:200]) if ayrinti != '' else ''), flush=True)


# ── içerik ───────────────────────────────────────────────────────────────
S = V.oku()
kontrol('site.json ana dili İngilizce', S['ana_dil'] == 'en', S['ana_dil'])
gecici = os.path.join(tempfile.gettempdir(), 'site-bozuk-dil.json')
ham = json.load(io.open(V.DOSYA, encoding='utf-8'))
ham['ana_dil'] = 'xx'
io.open(gecici, 'w', encoding='utf-8').write(json.dumps(ham, ensure_ascii=False))
kontrol('bozuk ana dil derlemeyi durdurmuyor, Türkçeye düşüyor', V.oku(gecici)['ana_dil'] == 'tr')
del ham['ana_dil']
io.open(gecici, 'w', encoding='utf-8').write(json.dumps(ham, ensure_ascii=False))
kontrol('ana dil yoksa Türkçe (eski site.json)', V.oku(gecici)['ana_dil'] == 'tr')
os.remove(gecici)

r = subprocess.run([sys.executable, 'yayinla.py'], cwd=KOK, capture_output=True, text=True, encoding='utf-8',
                   errors='replace', env=dict(os.environ, YAYIN_HEDEF='yerel', PYTHONIOENCODING='utf-8'))
kontrol('yerel derleme', r.returncode == 0, r.stderr[-300:])
for s in ('eser-9', 'eser-10'):
    kontrol(s + ' görseli üretildi', os.path.exists(os.path.join(SITE, 'assets', s + '.webp')))

oniz = io.open(os.path.join(SITE, 'onizleme', 'index.html'), encoding='utf-8').read()
kontrol('sayfa kaynağı <html lang="en">', '<html lang="en">' in oniz, oniz[:60])
m = re.search(r'<meta name="description" content="([^"]*)"', oniz)
kontrol('arama motorunun gördüğü açıklama İngilizce', m and m.group(1).startswith('Paintings by'), m and m.group(1))
yk = io.open(os.path.join(SITE, 'index.html'), encoding='utf-8').read()
kontrol('yapım sayfası kaynağı <html lang="en">', '<html lang="en">' in yk)
m = re.search(r'<title>([^<]*)</title>', yk)
kontrol('yapım sayfası kaynağının başlığı İngilizce', m and 'under construction' in m.group(1), m and m.group(1))
m = re.search(r'<meta name="description" content="([^"]*)"', yk)
kontrol('yapım sayfası açıklaması İngilizce', m and 'oil painting' in m.group(1), m and m.group(1))
m = re.search(r'<meta property="og:description" content="([^"]*)"', yk)
kontrol('yapım sayfası paylaşım kartı İngilizce', m and m.group(1).startswith('Oil painting'), m and m.group(1))
kontrol('yapım sayfasında Fransızca/Türkçe sabit kalmadı',
        not re.search(r'en construction|peinture|Minik işçiler|aria-label="Langue"', yk.split('<script>')[0]))
for ad, yol in (('önizleme', ('onizleme', 'index.html')), ('galeri', ('onizleme', 'galeri', 'index.html'))):
    s_ = io.open(os.path.join(SITE, *yol), encoding='utf-8').read()
    # Sayfa verisindeki (const SITE) Türkçe çeviri tablosu hariç: o, dil değişince kullanılıyor.
    s_ = re.sub(r'const SITE = .*', '', s_)
    # Öteki diller paylaşım kartında 'alternatif' olarak duruyor (Kasım 2026): sabit sayılmaz.
    s_ = re.sub(r'<meta property="og:locale:alternate"[^>]*>', '', s_)
    kontrol(ad + ' og:locale en_GB', 'og:locale" content="en_GB"' in s_)
    kontrol(ad + ' kaynağında Türkçe sabit yok',
            not re.search(r'Her eser diğerlerine|JavaScript gerekiyor|tr_TR', s_), ad)
y404 = io.open(os.path.join(SITE, '404.html'), encoding='utf-8').read()
kontrol('404 sayfası İngilizce', '<html lang="en">' in y404 and 'Page not found' in y404)
kontrol('yapım sayfasında doldurulmamış belirteç yok', not re.findall(r'__[A-Z][A-Za-z_]*__', yk))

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
k_ = os.path.join(SITE, 'panel', 'kilit.json')
if os.path.exists(k_):
    os.remove(k_)


class Sessiz(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Sessiz, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
A = 'http://127.0.0.1:%d/' % srv.server_address[1]

with sync_playwright() as pw:
    tr = pw.chromium.launch(channel='msedge')
    # ── site: Fransızca tarayıcı, ilk ziyaret ─────────────────────────────
    ctx = tr.new_context(viewport={'width': 1440, 'height': 900}, locale='fr-FR')
    pg = ctx.new_page()
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))

    pg.goto(A)
    pg.wait_for_timeout(800)
    kontrol('yapım sayfası Fransız tarayıcıda da İngilizce açılıyor',
            pg.evaluate('document.documentElement.lang') == 'en' and 'under construction' in pg.title(), pg.title())

    pg.goto(A + 'onizleme/')
    pg.wait_for_timeout(1500)
    kontrol('site Fransız tarayıcıda İngilizce açılıyor', pg.evaluate('document.documentElement.lang') == 'en')
    menu = pg.evaluate("document.getElementById('menu') ? document.getElementById('menu').textContent : document.body.textContent")
    kontrol('menüde "Selected Works"', 'Selected Works' in menu, re.sub(r'\s+', ' ', menu)[:200])
    kontrol('menüde tek başına eski "Works" yok', not re.search(r'(?<!Selected )\bWorks\b', menu))
    kontrol('menü İngilizce (Legal notice)', 'Legal notice' in menu)
    onizleme_metni = pg.evaluate("document.body.innerText")
    oniz = pg.evaluate("['', '/son', '/seri/eserler'].map((r) => { const o = onizlemeIcin(r);"
                       " return [o.ust, o.ad, o.alt].join(' | '); })")
    kontrol('menü önizlemesi İngilizce ("%d works · 1 series")' % N,
            not any(re.search(r'\d+ (eser|seri)', x) for x in oniz) and '%d works · 1 series' % N in ' '.join(oniz), oniz)
    kontrol('ana sayfa kartında "All works" kalmadı', 'All works' not in onizleme_metni)

    pg.goto(A + 'onizleme/galeri/')
    pg.wait_for_timeout(2500)
    h1 = pg.locator('#lede h1').inner_text()
    kontrol('galeri başlığı "Selected Works"', h1.strip().lower() == 'selected works', h1)
    pg.evaluate("setLang('fr')")   # galeride menü açılınca kurulur; kabuğun dil değiştiricisi
    pg.wait_for_timeout(400)
    kontrol('galeride dil değişince sekme başlığı da değişiyor', pg.title().startswith('Œuvres choisies'), pg.title())
    pg.evaluate("localStorage.removeItem('cs-lang')")
    hrefler = pg.locator('a[href*="eser-"]').evaluate_all('l => l.map(a => a.getAttribute("href"))')
    for s in ('eser-9', 'eser-10'):
        kontrol('galeride ' + s + ' var', any(h.endswith(s) or (s + '"') in h or h.split('/')[-1] == s for h in hrefler),
                [h for h in hrefler if s in h][:2])
    kontrol('galeride %d eser' % N, len({h.split('/')[-1] for h in hrefler if 'eser-' in h}) == N,
            sorted({h.split('/')[-1] for h in hrefler}))
    pg.screenshot(path=os.path.join(BURASI, 'dil-galeri.png'))

    pg.goto(A + 'onizleme/#/eser/eser-9')
    pg.wait_for_timeout(1800)
    metin = pg.inner_text('#panel')
    kontrol('eser-9 sayfası açılıyor, İngilizce karşılık "Untitled"', 'Untitled' in metin, re.sub(r'\s+', ' ', metin)[:160])
    yuklendi = pg.evaluate("(() => { const i = document.querySelector('#panel figure.work img');"
                           " return !!i && i.complete && i.naturalWidth > 0; })()")
    kontrol('eser-9 görseli yüklendi', yuklendi)
    pg.screenshot(path=os.path.join(BURASI, 'dil-eser-9.png'))

    # Ziyaretçi Türkçe seçince seçimi hatırlanır, ana dil onu ezmez.
    pg.evaluate("document.querySelector('#lang button[lang=tr]').click()")
    pg.wait_for_timeout(300)
    pg.reload()
    pg.wait_for_timeout(1200)
    kontrol('ziyaretçinin seçtiği dil (TR) hatırlanıyor', pg.evaluate('document.documentElement.lang') == 'tr')
    menu = pg.evaluate("document.getElementById('menu') ? document.getElementById('menu').textContent : ''")
    kontrol('Türkçede "Seçilmiş Eserler"', 'Seçilmiş Eserler' in menu, re.sub(r'\s+', ' ', menu)[:200])
    pg.goto(A)
    pg.wait_for_timeout(600)
    kontrol('yapım sayfası da ziyaretçinin seçtiği dili kullanıyor', pg.evaluate('document.documentElement.lang') == 'tr')
    pg.evaluate("document.querySelector('.diller button[data-l=fr]').click()")
    pg.reload()
    pg.wait_for_timeout(600)
    kontrol('yapım sayfasında seçilen dil (FR) hatırlanıyor', pg.evaluate('document.documentElement.lang') == 'fr')
    kontrol('site sayfalarında hata yok', not hs, hs[:2])
    ctx.close()

    # ── panel ─────────────────────────────────────────────────────────────
    ctx = tr.new_context(viewport={'width': 1360, 'height': 900}, locale='tr-TR')
    ctx.route('https://api.github.com/**', depo.playwright_yolu)
    ctx.add_init_script("localStorage.setItem('saglam-panel-anahtar', '%s')" % JETON)
    pg = ctx.new_page()
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))
    pg.goto(A + 'panel/')
    expect(pg.locator('.eser-kart')).to_have_count(N)
    kontrol('panelde %d eser (iki yeni eser dahil)' % N, True)
    pg.evaluate("bolumAc('yazilar')")
    kart = pg.locator('[role=radiogroup][aria-label="Sitenin ana dili"]')
    expect(kart).to_be_visible()
    kontrol('panelde "Sitenin ana dili" seçimi var, İngilizce seçili',
            kart.locator('[aria-checked=true]').inner_text().strip() == 'İngilizce')
    kontrol('açılışta yayınlanmamış değişiklik yok', pg.evaluate('degisiklikler().length') == 0,
            pg.evaluate('degisiklikler()'))
    pg.screenshot(path=os.path.join(BURASI, 'dil-panel.png'))
    kart.get_by_role('radio', name='Fransızca').click()
    d = pg.evaluate('degisiklikler()')
    kontrol('dil değişince "Sitenin ana dili" değişikliği görünüyor',
            len(d) == 1 and d[0]['ad'] == 'Sitenin ana dili', d)
    n = depo.patch_sayisi
    pg.get_by_role('button', name='Yayınla', exact=True).click()
    t0 = time.time()
    while depo.patch_sayisi == n and time.time() - t0 < 30:
        pg.wait_for_timeout(200)
    yeni = json.loads(depo.dosyalar()['icerik/site.json'])
    kontrol('yayınlayınca site.json ana_dil = fr', yeni.get('ana_dil') == 'fr', yeni.get('ana_dil'))
    def _sade(x):
        # Panel eksik alanları boş olarak tamamlıyor (ör. sanatçının doğum yılı, Kasım 2026)
        # ve boş listeleri de yazıyor (ör. "videolar": []): değişiklik sayılmaz.
        x = {k: v for k, v in x.items() if k != 'ana_dil' and v != []}
        x['sanatci'] = {k: v for k, v in (x.get('sanatci') or {}).items() if v != ''}
        return x
    kontrol('başka hiçbir şey değişmedi', _sade(yeni) == _sade(json.loads(ilk['icerik/site.json'])))

    # Kaydet bildirimi Yayınla'yı hatırlatıyor (ressam Kaydet'i yayın sandı).
    kart.get_by_role('radio', name='İngilizce').click()
    pg.locator('.cubuk').get_by_role('button', name='Kaydet').click()
    pg.locator('#kayit-tamam').click()
    b = pg.locator('text=kaydedildi (yedek)')
    expect(b).to_be_visible()
    kontrol('Kaydet bildirimi: sitede görünmesi için Yayınla', 'Yayınla' in b.inner_text(), b.inner_text())
    kontrol('panelde hata yok', not hs, hs[:2])
    tr.close()
srv.shutdown()
print('\n%d/%d gecti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
