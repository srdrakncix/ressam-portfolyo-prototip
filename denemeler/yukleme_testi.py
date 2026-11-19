# -*- coding: utf-8 -*-
"""Panelde fotoğraf yükleme: kenar şeridi yüklerken temizleniyor, "Sergide" bölümü yok.

    python denemeler/yukleme_testi.py

Sahte GitHub + gerçek tarayıcı. Üstünde 5 px siyah, altında 4 px beyaz
şerit olan bir fotoğraf yükler; depoya giden dosyada şerit kalmadığını,
boyaya (ortadaki desen) dokunulmadığını ölçer.
"""
import base64, functools, http.server, io, json, os, re, socketserver, subprocess, sys, tempfile, threading, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, BURASI)
sys.path.insert(0, KOK)
import kenar  # noqa: E402
from sahte_github import Depo  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from playwright.sync_api import sync_playwright, expect  # noqa: E402

SITE = os.path.join(KOK, 'site')
# Depodaki eser sayısı (ressam ekledikçe değişiyor).
N = len([f for f in os.listdir(os.path.join(KOK, 'icerik', 'eserler')) if f.endswith('.json')])
JETON = 'github_pat_TEST_YUKLEME'
expect.set_options(timeout=20000)
sonuc = []


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:200]) if ayrinti != '' else ''), flush=True)


r = subprocess.run([sys.executable, 'yayinla.py'], cwd=KOK, capture_output=True, text=True, encoding='utf-8',
                   errors='replace', env=dict(os.environ, YAYIN_HEDEF='yerel', PYTHONIOENCODING='utf-8'))
kontrol('yerel derleme', r.returncode == 0, r.stderr[-300:])
ilk = {}
for kok, _, fs in os.walk(os.path.join(KOK, 'icerik')):
    for f in fs:
        p = os.path.join(kok, f)
        b = open(p, 'rb').read()
        if f.endswith('.json'):
            b = b.replace(b'\r\n', b'\n')
        ilk[os.path.relpath(p, KOK).replace(os.sep, '/')] = b
depo = Depo(ilk, JETON)

# 1200x900 "tablo": renkli desen, üstte 5 px siyah, altta 4 px beyaz şerit
foto = os.path.join(tempfile.gettempdir(), 'seritli-tablo.png')
im = Image.new('RGB', (1200, 900), (30, 90, 140))
d = ImageDraw.Draw(im)
for i in range(0, 1200, 40):
    d.rectangle([i, 0, i + 19, 899], fill=(200, 120 + i % 80, 60))
d.rectangle([0, 0, 1199, 4], fill=(0, 0, 0))
d.rectangle([0, 896, 1199, 899], fill=(255, 255, 255))
im.save(foto)


class Sessiz(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Sessiz, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()

with sync_playwright() as pw:
    tr = pw.chromium.launch(channel='msedge')
    ctx = tr.new_context(viewport={'width': 1360, 'height': 900}, locale='tr-TR')
    ctx.route('https://api.github.com/**', depo.playwright_yolu)
    ctx.add_init_script("localStorage.setItem('saglam-panel-anahtar', '%s')" % JETON)
    pg = ctx.new_page()
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))
    pg.goto('http://127.0.0.1:%d/panel/' % srv.server_address[1])
    expect(pg.locator('.eser-kart')).to_have_count(N)

    pg.locator('.eser-kart').nth(0).click()
    expect(pg.locator('#cekmece')).to_be_visible()
    metin = pg.inner_text('#cekmece')
    kontrol('eser çekmecesinde "Sergide" bölümü yok', 'Sergide' not in metin and 'ikinci görsel' not in metin)
    pg.locator('#cekmece').get_by_role('button', name='Bitti').click()

    pg.set_input_files('input[type=file][multiple]', foto)
    expect(pg.locator('.eser-kart')).to_have_count(N + 1)
    expect(pg.locator('.eser-kart.yukleniyor')).to_have_count(0, timeout=30000)
    yol, sha = pg.evaluate("Object.entries(T.gorsel)[0]")
    b = Image.open(io.BytesIO(depo.blob[sha])).convert('RGB')
    k = kenar.kutu(b)[1]
    kontrol('depoya giden fotoğrafta kenar şeridi yok', not any(k.values()), (b.size, k))
    # Panel (yükleme) ile derleme (kenar.py) aynı fotoğrafta aynı sonucu vermeli.
    pk = kenar.kutu(Image.open(foto).convert('RGB'))
    beklenen = (pk[0][2] - pk[0][0], pk[0][3] - pk[0][1])
    kontrol('panel ile derleme aynı kırpıyor', b.size == beklenen, (b.size, beklenen, pk[1]))
    kontrol('yalnız ince şeritler gitti (en fazla 6+5 satır)', b.size[0] == 1200 and 889 <= b.size[1] <= 891, b.size)
    p = b.getpixel((10, b.height // 2))
    kontrol('boyaya dokunulmadı (desen yerinde)', abs(p[0] - 200) < 25 and abs(p[2] - 60) < 25, p)
    kontrol('sayfa hatası yok', not hs, hs[:2])
    tr.close()
srv.shutdown()
os.remove(foto)
print('\n%d/%d gecti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
