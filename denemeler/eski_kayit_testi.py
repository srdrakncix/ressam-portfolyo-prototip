# -*- coding: utf-8 -*-
"""Eski kayıt / eski taslak açılınca sitedeki yeni işler geri gitmesin.

    python denemeler/eski_kayit_testi.py

Gerçek olay (19 Kasım 2026): ressamın 5 Kasım'da aldığı "Kayıt serdar"
kaydında iki yeni eser vardı; site sonradan değişti (ana dil İngilizce,
"Selected Works", eserlere Untitled). Panel o kaydı açınca eskiden her şeyi
kayıttakiyle değiştiriyordu: Yayınla'ya basmak bu işleri geri alıyordu.
Şimdi kayıt/taslak, alındığı günkü hâle göre birleştiriliyor.

Sahte GitHub'da gerçek tarih kuruluyor: taban = 4b8141f'deki icerik/,
kayıt = gerçek kayit dalı, main = bugünkü icerik/.
"""
import functools, http.server, io, json, os, socketserver, subprocess, sys, threading, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, BURASI)
from sahte_github import Depo  # noqa: E402
from playwright.sync_api import sync_playwright, expect  # noqa: E402

SITE = os.path.join(KOK, 'site')
JETON = 'github_pat_TEST_ESKI_KAYIT'
TABAN = '4b8141f'
expect.set_options(timeout=20000)
sonuc = []


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:200]) if ayrinti != '' else ''), flush=True)


def git(*a):
    return subprocess.run(['git', *a], cwd=KOK, capture_output=True, check=True).stdout


def agac_icerik(rev):
    """rev'deki icerik/ dosyaları: yol -> bayt (json'larda LF)."""
    out = {}
    for satir in git('ls-tree', '-r', '--name-only', rev, '--', 'icerik').decode('utf-8').splitlines():
        b = git('show', '%s:%s' % (rev, satir))
        if satir.endswith('.json'):
            b = b.replace(b'\r\n', b'\n')
        out[satir] = b
    return out


def bugun():
    out = {}
    for kok, _, fs in os.walk(os.path.join(KOK, 'icerik')):
        for f in fs:
            p = os.path.join(kok, f)
            b = open(p, 'rb').read()
            if f.endswith('.json'):
                b = b.replace(b'\r\n', b'\n')
            out[os.path.relpath(p, KOK).replace(os.sep, '/')] = b
    return out


r = subprocess.run([sys.executable, 'yayinla.py'], cwd=KOK, capture_output=True, text=True, encoding='utf-8',
                   errors='replace', env=dict(os.environ, YAYIN_HEDEF='yerel', PYTHONIOENCODING='utf-8'))
kontrol('yerel derleme', r.returncode == 0, r.stderr[-300:])
k_ = os.path.join(SITE, 'panel', 'kilit.json')
if os.path.exists(k_):
    os.remove(k_)

eski = agac_icerik(TABAN)
kayit_dosya = dict(eski)
for p in ('icerik/eserler/eser-9.json', 'icerik/eserler/eser-10.json',
          'icerik/gorseller/eser-9.webp', 'icerik/gorseller/eser-10.webp'):
    # Ressamın kaydındaki hâl: gloss boş (Untitled sonradan eklendi).
    b = bugun()[p]
    if p.endswith('.json'):
        d = json.loads(b)
        d['gloss'] = {'en': '', 'fr': ''}
        b = (json.dumps(d, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    kayit_dosya[p] = b
simdi = bugun()

depo = Depo(eski, JETON)
taban_bas = depo.bas
taban_agac = dict(depo.agac[depo.commit[taban_bas]['tree']])
kayit_sha = depo.commit_yaz(depo.agac_yaz({p: depo.blob_yaz(b) for p, b in kayit_dosya.items()}),
                            [taban_bas], 'Kayıt: Kayıt serdar')
depo.dallar['kayit-mw3ldqi6-o4bn'] = kayit_sha
# İkinci, gerçekten bir şey değiştiren eski kayıt: eser-1'in adı.
degisik = dict(eski)
d1 = json.loads(eski['icerik/eserler/eser-1.json'])
d1['baslik'] = 'Kıyı'
degisik['icerik/eserler/eser-1.json'] = (json.dumps(d1, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
s1 = json.loads(eski['icerik/site.json'])
s1['biyografi']['tr'] = 'Paris’te yaşıyor.'
degisik['icerik/site.json'] = (json.dumps(s1, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
depo.dallar['kayit-mw3lzzzz-abcd'] = depo.commit_yaz(
    depo.agac_yaz({p: depo.blob_yaz(b) for p, b in degisik.items()}), [taban_bas], 'Kayıt: Adlar')
depo.bas = depo.commit_yaz(depo.agac_yaz({p: depo.blob_yaz(b) for p, b in simdi.items()}),
                           [taban_bas], 'Ana dil İngilizce, Selected Works')
ana_bas = depo.bas
y = json.load(io.open(os.path.join(SITE, 'yayin.json'), encoding='utf-8'))
y['izler'] = depo.izler()
io.open(os.path.join(SITE, 'yayin.json'), 'w', encoding='utf-8').write(json.dumps(y))
SIMDI_SITE = json.loads(simdi['icerik/site.json'])


class Sessiz(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), functools.partial(Sessiz, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
ADRES = 'http://127.0.0.1:%d/panel/' % srv.server_address[1]


def sitedeki_yeni_isler_yerinde(T, ne):
    s = T['site']
    kontrol(ne + ': ana dil İngilizce kaldı', s.get('ana_dil') == 'en', s.get('ana_dil'))
    kontrol(ne + ': seri adı "Selected Works" kaldı', s['seriler'][0]['ad']['en'] == 'Selected Works')
    kontrol(ne + ': galeri başlığı "Selected Works" kaldı', s['yazilar']['en'].get('gal_works') == 'Selected Works')
    kontrol(ne + ': eser-9 "Untitled" kaldı', T['eser']['eser-9']['gloss']['en'] == 'Untitled')


with sync_playwright() as pw:
    tr = pw.chromium.launch(channel='msedge')

    def oturum(taslak=None):
        ctx = tr.new_context(viewport={'width': 1360, 'height': 900}, locale='tr-TR')
        ctx.route('https://api.github.com/**', depo.playwright_yolu)
        ctx.add_init_script("localStorage.setItem('saglam-panel-anahtar', '%s')" % JETON)
        if taslak is not None:
            ctx.add_init_script("if (!sessionStorage.getItem('t')) { sessionStorage.setItem('t', '1');"
                                " localStorage.setItem('saglam-panel-taslak', %s); }" % json.dumps(json.dumps(taslak)))
        pg = ctx.new_page()
        hs = []
        pg.on('pageerror', lambda e: hs.append(str(e)))
        pg.goto(ADRES)
        expect(pg.locator('.eser-kart')).to_have_count(
            len([f for f in os.listdir(os.path.join(KOK, 'icerik', 'eserler')) if f.endswith('.json')]))
        return ctx, pg, hs

    # 1) Ressamın gerçek kaydı: açınca hiçbir şey değişmemeli.
    ctx, pg, hs = oturum()
    pg.click('#sekmeler >> text=Kayıtlar')
    satir = pg.locator('.kayitlar li', has_text='Kayıt serdar')
    expect(satir).to_have_count(1)
    satir.get_by_role('button', name='Aç').click()
    expect(pg.locator('#bildirim')).to_contain_text('zaten sitede')
    T = pg.evaluate('T')
    sitedeki_yeni_isler_yerinde(T, '"Kayıt serdar" açıldı')
    kontrol('"Kayıt serdar" açıldı: yayınlanacak değişiklik yok', pg.evaluate('degisiklikler().length') == 0,
            pg.evaluate('degisiklikler()'))
    pg.screenshot(path=os.path.join(BURASI, 'eski-kayit-acildi.png'))

    # 2) Gerçekten bir şey değiştiren eski kayıt: yalnız o değişiklik gelir.
    pg.click('#sekmeler >> text=Kayıtlar')
    pg.locator('.kayitlar li', has_text='Adlar').get_by_role('button', name='Aç').click()
    expect(pg.locator('#bildirim')).to_contain_text('açıldı')
    T = pg.evaluate('T')
    sitedeki_yeni_isler_yerinde(T, '"Adlar" açıldı')
    kontrol('"Adlar": kayıttaki eser adı geldi', T['eser']['eser-1']['baslik'] == 'Kıyı', T['eser']['eser-1']['baslik'])
    kontrol('"Adlar": kayıttaki biyografi geldi', T['site']['biyografi']['tr'] == 'Paris’te yaşıyor.')
    kontrol('"Adlar": kayıtta olmayan yeni eserler silinmedi', 'eser-9' in T['eser'] and 'eser-10' in T['eser'])
    d = sorted(x['ad'] for x in pg.evaluate('degisiklikler()'))
    kontrol('"Adlar": yalnız iki değişiklik (eser adı + biyografi)', d == ['Biyografi', 'Eser: Kıyı'], d)
    n = depo.patch_sayisi
    pg.get_by_role('button', name='Yayınla', exact=True).click()
    t0 = time.time()
    while depo.patch_sayisi == n and time.time() - t0 < 30:
        pg.wait_for_timeout(200)
    yeni = json.loads(depo.dosyalar()['icerik/site.json'])
    kontrol('yayından sonra: ana dil en, Selected Works duruyor',
            yeni.get('ana_dil') == 'en' and yeni['yazilar']['en'].get('gal_works') == 'Selected Works')
    kontrol('yayından sonra: biyografi ve eser adı yayında',
            yeni['biyografi']['tr'] == 'Paris’te yaşıyor.' and
            json.loads(depo.dosyalar()['icerik/eserler/eser-1.json'])['baslik'] == 'Kıyı')
    _n = len([f for f in os.listdir(os.path.join(KOK, 'icerik', 'eserler')) if f.endswith('.json')])
    kontrol('yayından sonra: %d eser yerinde' % _n,
            len([p for p in depo.dosyalar() if p.startswith('icerik/eserler/')]) == _n)
    kontrol('panelde hata yok (kayıtlar)', not hs, hs[:2])
    ctx.close()
    # Depoyu bugünkü hâle geri al (sonraki senaryolar için).
    depo.bas = ana_bas

    # 3) Ressamın cihazındaki 5 Kasım taslağı: iki yeni eser, gloss boş, site yok.
    def eser_kaydi(p):
        d = json.loads(kayit_dosya[p])
        return d
    taslak = {'zaman': 1762350000000, 'site': None, 'siteTaban': taban_agac['icerik/site.json'],
              'eser': {'eser-9': eser_kaydi('icerik/eserler/eser-9.json'),
                       'eser-10': eser_kaydi('icerik/eserler/eser-10.json')},
              'eserTaban': {'eser-9': None, 'eser-10': None},
              'gorsel': {'icerik/gorseller/eser-9.webp': depo.blob_yaz(simdi['icerik/gorseller/eser-9.webp']),
                         'icerik/gorseller/eser-10.webp': depo.blob_yaz(simdi['icerik/gorseller/eser-10.webp'])}}
    ctx, pg, hs = oturum(taslak)
    T = pg.evaluate('T')
    kontrol('eski taslak (yalnız eserler): Untitled korunuyor', T['eser']['eser-9']['gloss']['en'] == 'Untitled')
    kontrol('eski taslak (yalnız eserler): yayınlanacak değişiklik kalmadı',
            pg.evaluate('degisiklikler().length') == 0, pg.evaluate('degisiklikler()'))
    kontrol('panelde hata yok (taslak 1)', not hs, hs[:2])
    ctx.close()

    # 4) Eski taslak site.json'ı da taşıyorsa: yalnız taslakta değişen alan gelir.
    eski_site = json.loads(eski['icerik/site.json'])
    eski_site['sanatci']['telefon'] = '+33 6 00 00 00 00'
    taslak2 = {'zaman': 1762350000000, 'site': eski_site, 'siteTaban': taban_agac['icerik/site.json'],
               'eser': {}, 'eserTaban': {}, 'gorsel': {}}
    ctx, pg, hs = oturum(taslak2)
    T = pg.evaluate('T')
    sitedeki_yeni_isler_yerinde(T, 'eski taslak (site)')
    kontrol('eski taslak (site): taslaktaki telefon geldi', T['site']['sanatci']['telefon'] == '+33 6 00 00 00 00')
    d = [x['ad'] for x in pg.evaluate('degisiklikler()')]
    kontrol('eski taslak (site): tek değişiklik "Sanatçı ve iletişim"', d == ['Sanatçı ve iletişim'], d)
    kontrol('eski taslak: birleştirildi notu görünüyor', 'birleştirildi' in pg.inner_text('body'))
    kontrol('panelde hata yok (taslak 2)', not hs, hs[:2])
    tr.close()
srv.shutdown()
print('\n%d/%d gecti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
