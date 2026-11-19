# -*- coding: utf-8 -*-
"""Panel + GERÇEK kapıcı + sahte GitHub, uçtan uca.

    python denemeler/kapici_ucatan_testi.py

Öteki denemeler paneli anahtar kipinde (doğrudan GitHub) sınıyor. Canlıda
ise panel her şeyi kapıcıdan (functions/api/[[yol]].js) geçiriyor ve kapıcı
dal oynatmadan önce commit'i GitHub'dan okuyup denetliyor. Bu deneme o yolu
sınar: giriş, yayınla, kaydet, kayıt aç, geçmişe dön — ve oturum çalınmış
gibi sayfanın içinden kodu eski bir sürüme döndürmeye çalışır.

Kapıcı Node'da gerçek bir HTTP sunucusu (denemeler/kapici_sunucu.mjs);
GitHub = sahte_github.Depo, gerçek bir HTTP sunucusu arkasında.
"""
import functools, http.client, http.server, io, json, os, shutil, socketserver, subprocess, sys, threading, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, BURASI)
from sahte_github import Depo  # noqa: E402
from playwright.sync_api import sync_playwright, expect  # noqa: E402

SITE = os.path.join(KOK, 'site')
JETON = 'gizli-anahtar-UCTAN-UCA'
KULLANICI, SIFRE = 'saglam', 'deneme-sifresi-UCTAN-uca-7Kq'
expect.set_options(timeout=20000)
sonuc = []


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:200]) if ayrinti != '' else ''), flush=True)


r = subprocess.run([sys.executable, 'yayinla.py'], cwd=KOK, capture_output=True, text=True, encoding='utf-8',
                   errors='replace', env=dict(os.environ, YAYIN_HEDEF='yerel', PYTHONIOENCODING='utf-8'))
kontrol('yerel derleme', r.returncode == 0, r.stderr[-300:])
k_ = os.path.join(SITE, 'panel', 'kilit.json')
if os.path.exists(k_):
    os.remove(k_)

# Depo: icerik/ + iki kod dosyası. İlk commit'te kod ESKİ; main'de yeni.
ilk = {}
for kok, _, fs in os.walk(os.path.join(KOK, 'icerik')):
    for f in fs:
        p = os.path.join(kok, f)
        b = open(p, 'rb').read()
        if f.endswith('.json'):
            b = b.replace(b'\r\n', b'\n')
        ilk[os.path.relpath(p, KOK).replace(os.sep, '/')] = b
eski = dict(ilk, **{'build.py': b'# eski surum\n', 'functions/api/x.js': b'// eski kapici\n'})
depo = Depo(eski, JETON)
eski_bas = depo.bas
eski_agac = depo.commit[eski_bas]['tree']
yeni = dict(ilk, **{'build.py': b'# yeni surum\n', 'functions/api/x.js': b'// yeni kapici\n'})
depo.bas = depo.commit_yaz(depo.agac_yaz({p: depo.blob_yaz(b) for p, b in yeni.items()}), [eski_bas], 'Kod güncellendi')
y = json.load(io.open(os.path.join(SITE, 'yayin.json'), encoding='utf-8'))
y['izler'] = depo.izler()
io.open(os.path.join(SITE, 'yayin.json'), 'w', encoding='utf-8').write(json.dumps(y))


def kod_ayni():
    d = depo.dosyalar()
    return d['build.py'] == b'# yeni surum\n' and d['functions/api/x.js'] == b'// yeni kapici\n'


class GitHub(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _isle(self):
        n = int(self.headers.get('Content-Length') or 0)
        govde = self.rfile.read(n).decode('utf-8') if n else None
        kod, veri = depo.isle(self.command, 'https://api.github.com' + self.path, govde,
                              self.headers.get('Authorization', ''))
        b = json.dumps(veri, ensure_ascii=False).encode('utf-8')
        self.send_response(kod)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    do_GET = do_POST = do_PATCH = do_DELETE = _isle


gh = socketserver.ThreadingTCPServer(('127.0.0.1', 0), GitHub)
threading.Thread(target=gh.serve_forever, daemon=True).start()
ORTAM = {'GITHUB_ANAHTAR': JETON, 'KULLANICI': KULLANICI, 'SIFRE': SIFRE,
         'IMZA_GIZLI': 'uctan-uca-imza-gizli-0123456789abcdef',
         'GITHUB_API': 'http://127.0.0.1:%d' % gh.server_address[1]}
node = subprocess.Popen([shutil.which('node'), os.path.join(BURASI, 'kapici_sunucu.mjs'), json.dumps(ORTAM)],
                        cwd=KOK, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
KAPI = int(node.stdout.readline().strip())


class Site(http.server.SimpleHTTPRequestHandler):
    """Panel dosyaları + /api/* → kapıcı (Cloudflare'deki gibi aynı köken)."""
    def log_message(self, *a):
        pass

    def _api(self):
        n = int(self.headers.get('Content-Length') or 0)
        govde = self.rfile.read(n) if n else None
        b = {k: v for k, v in self.headers.items() if k.lower() in ('cookie', 'content-type', 'x-panel')}
        b['CF-Connecting-IP'] = '192.0.2.10'
        c = http.client.HTTPConnection('127.0.0.1', KAPI, timeout=30)
        c.request(self.command, self.path, body=govde, headers=b)
        y = c.getresponse()
        veri = y.read()
        self.send_response(y.status)
        for k, v in y.getheaders():
            if k.lower() in ('content-type', 'set-cookie', 'cache-control'):
                self.send_header(k, v)
        self.send_header('Content-Length', str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def do_GET(self):
        return self._api() if self.path.startswith('/api/') else super().do_GET()

    def do_POST(self):
        return self._api()
    do_PATCH = do_DELETE = do_POST


srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Site, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
ADRES = 'http://localhost:%d/panel/' % srv.server_address[1]

try:
    with sync_playwright() as pw:
        tr = pw.chromium.launch(channel='msedge')
        ctx = tr.new_context(viewport={'width': 1360, 'height': 900}, locale='tr-TR')
        pg = ctx.new_page()
        hs = []
        pg.on('pageerror', lambda e: hs.append(str(e)))
        pg.goto(ADRES)
        expect(pg.locator('#sifre')).to_be_visible()
        kontrol('kapıcı kipinde giriş ekranı', True)
        pg.fill('#kullanici', KULLANICI)
        pg.fill('#sifre', SIFRE)
        pg.get_by_role('button', name='Giriş yap').click()
        expect(pg.locator('.eser-kart').first).to_be_visible()
        n_eser = pg.locator('.eser-kart').count()
        kontrol('giriş: eserler kapıcıdan okundu', n_eser == len([p for p in ilk if p.startswith('icerik/eserler/')]),
                n_eser)

        # Yayınla (kapıcı commit'i denetleyip main'i ilerletmeli)
        pg.locator('.eser-kart').nth(0).click()
        pg.locator('#cekmece .cekmece-ic input[type=text]').first.fill('Uçtan Uca')
        pg.locator('#cekmece').get_by_role('button', name='Bitti').click()
        n = depo.patch_sayisi
        pg.get_by_role('button', name='Yayınla', exact=True).click()
        t0 = time.time()
        while depo.patch_sayisi == n and time.time() - t0 < 30:
            pg.wait_for_timeout(200)
        kontrol('yayınla kapıcıdan geçti', depo.patch_sayisi == n + 1)
        kontrol('yayında eser adı', json.loads(depo.dosyalar()['icerik/eserler/eser-1.json'])['baslik'] == 'Uçtan Uca')
        kontrol('yayın kodu değiştirmedi', kod_ayni())

        # Kaydet + kayıt aç
        pg.locator('.eser-kart').nth(1).click()
        pg.locator('#cekmece .cekmece-ic input[type=text]').first.fill('Kayıttaki Ad')
        pg.locator('#cekmece').get_by_role('button', name='Bitti').click()
        pg.locator('.cubuk').get_by_role('button', name='Kaydet').click()
        pg.click('#kayit-tamam')
        expect(pg.locator('#bildirim')).to_contain_text('kaydedildi')
        kontrol('kaydet kapıcıdan geçti (kayıt dalı açıldı)', len(depo.dallar) == 1, list(depo.dallar))
        pg.get_by_role('button', name='Yayınla', exact=True).click()
        t0 = time.time()
        while depo.patch_sayisi == n + 1 and time.time() - t0 < 30:
            pg.wait_for_timeout(200)
        kontrol('ikinci yayın da geçti', depo.patch_sayisi == n + 2)
        pg.evaluate("bolumAc('kayitlar')")
        pg.locator('.kayitlar li').first.get_by_role('button', name='Aç').click()
        expect(pg.locator('#bildirim')).to_contain_text('açıldı')
        kontrol('kayıt kapıcıdan açıldı', pg.evaluate("T.eser['eser-2'].baslik") == 'Kayıttaki Ad')

        # Geçmişe dön (Ayarlar → Geçmiş): ilk hâle
        pg.evaluate("bolumAc('ayarlar')")
        pg.get_by_role('button', name='Geçmişi göster').click()
        dugmeler = pg.get_by_role('button', name='Bu hâline dön')
        expect(dugmeler.first).to_be_visible()
        n2 = depo.patch_sayisi
        dugmeler.last.click()
        onay = pg.locator('#onay')
        if onay.is_visible():
            onay.get_by_role('button').last.click()
        t0 = time.time()
        while depo.patch_sayisi == n2 and time.time() - t0 < 30:
            pg.wait_for_timeout(200)
        kontrol('geçmişe dönüş kapıcıdan geçti', depo.patch_sayisi == n2 + 1)
        kontrol('geçmişe dönüş kodu değiştirmedi', kod_ayni())

        # Saldırı: çalınmış oturumla sayfanın içinden.
        sald = pg.evaluate("""async (eskiAgac) => {
          const H = { 'Content-Type': 'application/json', 'X-Panel': '1' };
          const j = async (u, m, b) => { const r = await fetch('/api/gh/' + u, { method: m, headers: H,
                                          credentials: 'same-origin', body: b && JSON.stringify(b) });
                                          return [r.status, await r.json().catch(() => ({}))]; };
          const [, ref] = await j('git/ref/heads/main', 'GET');
          const ana = ref.object.sha;
          const [k1, c1] = await j('git/commits', 'POST', { message: 'eski kod', tree: eskiAgac, parents: [ana] });
          const [p1] = await j('git/refs/heads/main', 'PATCH', { sha: c1.sha });
          const [k2, c2] = await j('git/commits', 'POST', { message: 'iki adım', tree: eskiAgac, parents: [ana] });
          const [k3, c3] = await j('git/commits', 'POST', { message: 'üstüne', tree: eskiAgac, parents: [c2.sha] });
          const [p2] = await j('git/refs/heads/main', 'PATCH', { sha: c3.sha });
          const [p3] = await j('git/refs', 'POST', { ref: 'refs/heads/kayit-saldiri', sha: c1.sha });
          return { k1, p1, p2, p3 };
        }""", eski_agac)
        kontrol('saldırı: eski kodlu commit main’e yazılamadı (403)', sald['p1'] == 403, sald)
        kontrol('saldırı: araya commit sıkıştırarak da yazılamadı', sald['p2'] in (403, 422), sald)
        kontrol('saldırı: eski kodlu commit kayıt dalı da olamadı', sald['p3'] == 403, sald)
        kontrol('saldırıdan sonra kod yerinde', kod_ayni())
        kontrol('saldırıdan sonra kayıt dalı yok', 'kayit-saldiri' not in depo.dallar)
        kontrol('panelde hata yok', not hs, hs[:2])
        tr.close()
finally:
    srv.shutdown()
    gh.shutdown()
    node.kill()
print('\n%d/%d gecti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
