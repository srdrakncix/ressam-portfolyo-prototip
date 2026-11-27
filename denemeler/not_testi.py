# -*- coding: utf-8 -*-
"""Notlar sayfası: ressamın metni + metnin arasındaki görsel (27 Kasım 2026).

    python denemeler/not_testi.py

Gerçek tarayıcı (Edge) + sahte GitHub.
  1) Sitede: Notes sayfasında görsel seçilen paragraftan sonra, altında
     künyesi; son satır (Paris, November 2026) imza gibi; telefonda taşma yok.
  2) Panelde: Sanatçı > Notlar kartında görsel görünüyor; yenisi seçilip
     yeri ve yazısı değiştirilip yayınlanıyor → site.json güncel, yeni dosya
     depoda, eskisi silinmiş. Sonra görsel kaldırılıyor → dosyası da gidiyor.
  3) Panelin yazdığı içerikle derlenen kopya site: görsel yeni yerinde.
"""
import functools, http.server, io, json, os, shutil, socketserver, subprocess, sys, tempfile, threading, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, BURASI)
from sahte_github import Depo  # noqa: E402
from playwright.sync_api import sync_playwright, expect  # noqa: E402
from PIL import Image  # noqa: E402

SITE = os.path.join(KOK, 'site')
JETON = 'github_pat_TEST_NOT'
expect.set_options(timeout=30000)
sonuc = []
GECICI = tempfile.mkdtemp(prefix='not-testi-')


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:220]) if ayrinti != '' else ''), flush=True)


YENI = os.path.join(GECICI, 'yeni.jpg')
Image.new('RGB', (1600, 2000), (120, 60, 90)).save(YENI, 'JPEG', quality=90)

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
ESKI = json.loads(ilk['icerik/site.json'])['atolye_gorsel']['dosya']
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


def not_sayfasi(tr, adres, en=1440, dil='en'):
    pg = tr.new_page(viewport={'width': en, 'height': 900})
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))
    pg.add_init_script("localStorage.setItem('cs-lang', '%s')" % dil)
    pg.goto(adres + '#/atolye')
    pg.wait_for_timeout(1800)
    d = pg.evaluate("""() => { const pg = document.querySelector('.page'); const f = pg.querySelector('figure.not-gorsel');
      const ps = [...pg.querySelectorAll('p')];
      return { h1: pg.querySelector('h1').innerText, n: ps.length,
               sonra: f ? ps.filter(p => p.compareDocumentPosition(f) & Node.DOCUMENT_POSITION_FOLLOWING).length : -1,
               yazi: f && f.querySelector('figcaption') ? f.querySelector('figcaption').innerText : '',
               img: f ? f.querySelector('img').naturalWidth : 0,
               imza: (pg.querySelector('p.imza') || {}).innerText || '',
               tasma: document.documentElement.scrollWidth - innerWidth }; }""")
    d['hata'] = hs
    return pg, d


srv = sunucu(SITE)
ADRES = 'http://127.0.0.1:%d/' % srv.server_address[1]

with sync_playwright() as pw:
    tr = pw.chromium.launch(channel='msedge')

    # ── 1) sitede ─────────────────────────────────────────────────────────
    pg, d = not_sayfasi(tr, ADRES + 'onizleme/')
    kontrol('Notes sayfası açıldı', d['h1'] == 'Notes', d)
    kontrol('görsel 3. paragraftan sonra', d['sonra'] == 3, d)
    kontrol('görsel yüklendi', d['img'] > 0, d)
    kontrol('görselin altında künye', d['yazi'] == '45 × 32 cm, oil on linen canvas, 2026', d['yazi'])
    kontrol('son satır imza gibi', d['imza'] == 'Paris, November 2026', d['imza'])
    kontrol('sayfada hata yok', not d['hata'], d['hata'])
    pg.close()
    pg, d = not_sayfasi(tr, ADRES + 'onizleme/', en=390, dil='tr')
    kontrol('telefonda Türkçe künye', d['yazi'].startswith('45 × 32 cm, keten tuval'), d['yazi'])
    kontrol('telefonda yana taşma yok', d['tasma'] <= 0, d['tasma'])
    pg.close()

    # ── 2) panelde ────────────────────────────────────────────────────────
    ctx = tr.new_context(viewport={'width': 1360, 'height': 900}, locale='tr-TR')
    ctx.route('https://api.github.com/**', depo.playwright_yolu)
    ctx.add_init_script("localStorage.setItem('saglam-panel-anahtar', '%s')" % JETON)
    pg = ctx.new_page()
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))
    pg.goto(ADRES + 'panel/')
    expect(pg.locator('.eser-kart').first).to_be_visible()
    pg.click('#sekmeler >> text=Sanatçı')
    kart = pg.locator('section.kart', has_text='Not metni')
    expect(kart).to_be_visible()
    kontrol('panelde Notlar kartı', True)
    pg.wait_for_timeout(800)
    kontrol('kartta mevcut görsel görünüyor',
            kart.evaluate("k => { const i = k.querySelector('.foto-on img'); return !!i && i.complete && i.naturalWidth > 0; }"))
    kontrol('açınca değişiklik yok', pg.evaluate("degisiklikler().length") == 0, pg.evaluate("degisiklikler().map(x => x.ad)"))

    pg.set_input_files('#not-gorsel-dosya', YENI)
    t0 = time.time()
    while pg.evaluate("(T.site.atolye_gorsel || {}).dosya") == ESKI and time.time() - t0 < 60:
        pg.wait_for_timeout(300)
    g = pg.evaluate("T.site.atolye_gorsel")
    kontrol('yeni görsel yüklendi, oranı korundu', g['dosya'] != ESKI and abs(g['oran'] - 0.8) < 0.002, g)
    kontrol('yeri ve yazısı korundu', g['paragraf'] == 3 and g['aciklama']['en'].startswith('45 × 32'), g)
    kart = pg.locator('section.kart', has_text='Not metni')
    kart.locator('select').select_option('2')
    kart.locator('.not-gorsel-alani input[type=text]').fill('Yeni künye')
    n = depo.patch_sayisi
    pg.get_by_role('button', name='Yayınla', exact=True).click()
    t0 = time.time()
    while depo.patch_sayisi == n and time.time() - t0 < 60:
        pg.wait_for_timeout(200)
    dosyalar = depo.dosyalar()
    sj = json.loads(dosyalar['icerik/site.json'])
    ag = sj.get('atolye_gorsel') or {}
    kontrol('site.json: yeni dosya, 2. paragraf, yeni yazı',
            ag.get('dosya') == g['dosya'] and ag.get('paragraf') == 2 and ag['aciklama']['tr'] == 'Yeni künye', ag)
    kontrol('yeni dosya depoda', ('icerik/gorseller/' + g['dosya']) in dosyalar)
    kontrol('eski dosya silindi', ('icerik/gorseller/' + ESKI) not in dosyalar)
    kontrol('not metni yerinde', 'Paris, November 2026' in sj['atolye_notu']['en'])
    kontrol('panelde hata yok', not hs, hs[:2])
    pg.screenshot(path=os.path.join(BURASI, 'not-panel.png'), full_page=True)
    dosyalar_sonra = dict(dosyalar)

    # kaldır
    pg.locator('section.kart', has_text='Not metni').get_by_role('button', name='Kaldır').click()
    pg.locator('dialog[open]').get_by_role('button', name='Kaldır').click()
    n = depo.patch_sayisi
    pg.get_by_role('button', name='Yayınla', exact=True).click()
    t0 = time.time()
    while depo.patch_sayisi == n and time.time() - t0 < 60:
        pg.wait_for_timeout(200)
    d2 = depo.dosyalar()
    kontrol('kaldırınca site.json’da görsel yok', not json.loads(d2['icerik/site.json']).get('atolye_gorsel'))
    kontrol('kaldırınca dosyası da silindi', ('icerik/gorseller/' + g['dosya']) not in d2)
    kontrol('panelde hata yok (kaldırma)', not hs, hs[:2])
    ctx.close()

    # ── 3) panelin yazdığıyla (kaldırmadan önceki hâl) kopya site ─────────
    kopya = os.path.join(GECICI, 'depo')
    shutil.copytree(KOK, kopya, ignore=shutil.ignore_patterns('.git', 'site', 'output', 'kaynak', 'cache', 'arsiv',
                                                              '*.png', '__pycache__', '.wrangler', 'node_modules'))
    shutil.rmtree(os.path.join(kopya, 'icerik'))
    for p, b in dosyalar_sonra.items():
        if p.startswith('icerik/'):
            os.makedirs(os.path.dirname(os.path.join(kopya, p)), exist_ok=True)
            open(os.path.join(kopya, p), 'wb').write(b)
    r = subprocess.run([sys.executable, 'yayinla.py'], cwd=kopya, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', env=dict(os.environ, YAYIN_HEDEF='site', PYTHONIOENCODING='utf-8'))
    kontrol('kopya site derlendi', r.returncode == 0, (r.stdout + r.stderr)[-300:])
    r2 = subprocess.run([sys.executable, 'denetim.py'], cwd=kopya, capture_output=True, text=True, encoding='utf-8',
                        errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    kontrol('kopya site denetimden geçti', r2.returncode == 0, r2.stdout[-300:])
    srv2 = sunucu(os.path.join(kopya, 'site'))
    pg, d = not_sayfasi(tr, 'http://127.0.0.1:%d/onizleme/' % srv2.server_address[1], dil='tr')
    kontrol('kopya sitede görsel 2. paragraftan sonra', d['sonra'] == 2, d)
    kontrol('kopya sitede yeni künye', d['yazi'] == 'Yeni künye', d['yazi'])
    kontrol('kopya sitede hata yok', not d['hata'], d['hata'])
    pg.close()
    tr.close()

shutil.rmtree(GECICI, ignore_errors=True)
print('%d/%d gecti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
