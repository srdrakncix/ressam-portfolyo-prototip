# -*- coding: utf-8 -*-
"""Eser sayfası ve galeri büyük görünümü: kenar şeridi yok, "Sergide" karesi yok.

    python yayinla.py && python denemeler/eser_gorunumu_testi.py

Derlenmiş site/ üzerinde (yerel hedef, site kapalıysa /onizleme/) çalışır.
Ekranda gösterilen görselin kenarında düz siyah/beyaz şerit kalmış mı,
tarayıcının çizdiği pikselden ölçer.
"""
import functools, http.server, io, os, socketserver, sys, threading
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, KOK)
import kenar  # noqa: E402
from PIL import Image  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

SITE = os.path.join(KOK, 'site')
TAB = 'onizleme/' if os.path.exists(os.path.join(SITE, 'onizleme', 'index.html')) else ''
sonuc = []


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:200]) if ayrinti != '' else ''), flush=True)


class Sessiz(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Sessiz, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
A = 'http://127.0.0.1:%d/%s' % (srv.server_address[1], TAB)


def serit_var(pg, sec, ad):
    """Ekrandaki görselin piksellerinde kenar şeridi kaldı mı."""
    yol = os.path.join(BURASI, ad + '.png')
    pg.locator(sec).first.screenshot(path=yol)
    im = Image.open(yol).convert('RGB')
    # Öğe ekran görüntüsü alt-piksel yuvarlamayla sayfanın 1 px beyazını da
    # alabiliyor; o beyaz şerit sayılmasın diye 1 px içeriden ölçülüyor.
    im = im.crop((1, 1, im.width - 1, im.height - 1))
    return {k: v for k, v in kenar.kutu(im)[1].items() if v}


with sync_playwright() as pw:
    tr = pw.chromium.launch(channel='msedge')
    pg = tr.new_page(viewport={'width': 1440, 'height': 900}, locale='tr-TR')
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))
    for slug in ('eser-2', 'eser-1', 'eser-3'):
        pg.goto(A + '#/eser/' + slug)
        pg.wait_for_timeout(1800)
        n = pg.locator('#panel figure.work').count()
        kontrol(slug + ' eser sayfasında tek kare ("Sergide" yok)', n == 1, n)
        kontrol(slug + ' "Sergide" yazısı yok', 'Sergide' not in pg.inner_text('#panel'))
        s = serit_var(pg, '#panel figure.work img', 'eser-sayfasi-' + slug)
        kontrol(slug + ' eser sayfasında kenar şeridi yok', not s, s)
    pg.goto(A + 'galeri/')
    pg.wait_for_timeout(2500)
    pg.locator('a[href*="eser-2"]').first.click()
    pg.wait_for_timeout(1500)
    buyuk = pg.locator('img:visible').evaluate_all(
        "l => l.map(i => [i.getBoundingClientRect().width * i.getBoundingClientRect().height, i.currentSrc])"
        ".sort((a, b) => b[0] - a[0])[0]")
    kontrol('galeri büyük görünüm açıldı', buyuk and 'eser-2' in buyuk[1], buyuk and buyuk[1][-40:])
    pg.screenshot(path=os.path.join(BURASI, 'galeri-buyuk-eser-2.png'))
    yol = os.path.join(BURASI, 'galeri-buyuk-eser-2.png')
    # büyük görselin kutusunu ekran görüntüsünden kes
    kutu = pg.locator('img:visible').evaluate_all(
        "l => { const i = l.sort((a, b) => b.getBoundingClientRect().width * b.getBoundingClientRect().height"
        " - a.getBoundingClientRect().width * a.getBoundingClientRect().height)[0].getBoundingClientRect();"
        " return [i.left, i.top, i.right, i.bottom]; }")
    im = Image.open(yol).convert('RGB').crop(tuple(round(v) for v in kutu))
    im = im.crop((1, 1, im.width - 1, im.height - 1))
    s = {k: v for k, v in kenar.kutu(im)[1].items() if v}
    kontrol('galeri büyük görünümde kenar şeridi yok', not s, s)
    kontrol('sayfa hatası yok', not hs, hs[:2])
    tr.close()
srv.shutdown()
print('\n%d/%d gecti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
