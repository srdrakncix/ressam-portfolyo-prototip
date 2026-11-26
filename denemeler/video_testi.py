# -*- coding: utf-8 -*-
"""Videolar: panelden ekle → yayınla → sitede animasyonla gelsin, oynasın.

    python denemeler/video_testi.py

Gerçek tarayıcı (Edge) + sahte GitHub + ffmpeg (deneme videoları ve
sonucu ölçmek için). Üç video eklenir:
  - YouTube bağlantısı,
  - küçük bir MP4 (olduğu gibi gider),
  - büyük bir telefon videosu gibi 1080p, yüksek bit hızlı, sesli MP4 —
    panel bunu tarayıcıda küçültmeli (1280 px, sınırın altında, ses duruyor).
Sonra sahte depodaki içerikle sitenin bir kopyası derlenir ve Videolar
sayfası sınanır: menüde satır, kareler perdeyle açılıyor, tıklayınca büyüyüp
oynuyor, Esc ile kapanıyor; gizlenen video sitede yok; video yokken sayfa da
menü satırı da yok.
"""
import functools, http.server, io, json, os, re, shutil, socketserver, subprocess, sys, tempfile, threading, time
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, BURASI)
from sahte_github import Depo  # noqa: E402
from playwright.sync_api import sync_playwright, expect  # noqa: E402

SITE = os.path.join(KOK, 'site')
JETON = 'github_pat_TEST_VIDEO'
SINIR = 18 * 1024 * 1024
expect.set_options(timeout=30000)
sonuc = []
GECICI = tempfile.mkdtemp(prefix='video-testi-')


def kontrol(ad, kosul, ayrinti=''):
    sonuc.append(bool(kosul))
    print(('GECTI ' if kosul else 'KALDI ') + ad + (('  -> ' + str(ayrinti)[:220]) if ayrinti != '' else ''), flush=True)


FFMPEG = shutil.which('ffmpeg')
if not FFMPEG:
    sys.exit('ffmpeg bulunamadı (deneme videoları için gerekli).')


def ff(*a):
    subprocess.run([FFMPEG, '-y', '-loglevel', 'error', *a], check=True)


def incele(yol):
    o = subprocess.run([FFMPEG, '-hide_banner', '-i', yol, '-af', 'volumedetect', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    vid = re.search(r'Video: (\w+).*?, (\d{2,5})x(\d{2,5})', o)
    ses = re.search(r'mean_volume: (-?[\d.]+) dB', o)
    sure = re.search(r'Duration: (\d+):(\d+):([\d.]+)', o)
    return {'kodek': vid and vid.group(1), 'en': vid and int(vid.group(2)), 'boy': vid and int(vid.group(3)),
            'ses_db': ses and float(ses.group(1)),
            'sure': sure and int(sure.group(1)) * 3600 + int(sure.group(2)) * 60 + float(sure.group(3))}


# Deneme videoları
BUYUK = os.path.join(GECICI, 'telefon-videosu.mp4')
KUCUK = os.path.join(GECICI, 'kisa.mp4')
ff('-f', 'lavfi', '-i', 'testsrc2=size=1920x1080:rate=30:duration=24', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=24',
   '-c:v', 'libx264', '-b:v', '10M', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', BUYUK)
ff('-f', 'lavfi', '-i', 'testsrc2=size=640x360:rate=25:duration=3', '-f', 'lavfi', '-i', 'sine=frequency=660:duration=3',
   '-c:v', 'libx264', '-b:v', '600k', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart', KUCUK)
kontrol('deneme videosu büyük (sınırın üstünde)', os.path.getsize(BUYUK) > SINIR, '%.1f MB' % (os.path.getsize(BUYUK) / 1e6))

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


def yayin_bekle(pg, n):
    t0 = time.time()
    while depo.patch_sayisi == n and time.time() - t0 < 60:
        pg.wait_for_timeout(200)
    return depo.patch_sayisi > n


with sync_playwright() as pw:
    tr = pw.chromium.launch(channel='msedge', args=['--autoplay-policy=no-user-gesture-required'])

    # ── 0) video yokken: menüde satır yok, adres ana sayfaya düşüyor ──────
    pg = tr.new_page(viewport={'width': 1440, 'height': 900})
    pg.goto(ADRES + 'onizleme/#/video')
    pg.wait_for_timeout(1200)
    menu = pg.evaluate("document.getElementById('menu').textContent")
    kontrol('video yokken de menüde "Videos" var (ressamın menüsü)', 'Videos' in menu, menu[:120])
    kontrol('video yokken /video "hazırlanıyor" diyor',
            pg.evaluate('location.hash') == '#/video' and
            'This section is being prepared.' in pg.evaluate("document.body.innerText"), pg.evaluate('location.hash'))
    pg.close()

    # ── 1) panel: üç video ekle ───────────────────────────────────────────
    ctx = tr.new_context(viewport={'width': 1360, 'height': 900}, locale='tr-TR')
    ctx.route('https://api.github.com/**', depo.playwright_yolu)
    ctx.route('https://i.ytimg.com/**', lambda r: r.fulfill(status=404, body=''))
    ctx.add_init_script("localStorage.setItem('saglam-panel-anahtar', '%s')" % JETON)
    pg = ctx.new_page()
    hs = []
    pg.on('pageerror', lambda e: hs.append(str(e)))
    pg.goto(ADRES + 'panel/')
    expect(pg.locator('.eser-kart').first).to_be_visible()
    pg.locator('#sekmeler').get_by_text('Videolar').click()
    expect(pg.get_by_role('heading', name='Videolar')).to_be_visible()
    kontrol('panelde Videolar bölümü', True)
    pg.screenshot(path=os.path.join(BURASI, 'video-panel-bos.png'))

    pg.fill('#video-baglanti', 'https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s')
    pg.get_by_role('button', name='Ekle', exact=True).click()
    expect(pg.locator('.video-kart')).to_have_count(1)
    v = pg.evaluate('T.site.videolar[0]')
    kontrol('YouTube bağlantısı anlaşıldı', v['tur'] == 'youtube' and v['kaynak'] == 'dQw4w9WgXcQ', v)
    for adres, beklenen in (('https://youtu.be/dQw4w9WgXcQ', ('youtube', 'dQw4w9WgXcQ')),
                            ('https://youtube.com/shorts/abcdefghijk', ('youtube', 'abcdefghijk')),
                            ('https://vimeo.com/76979871', ('vimeo', '76979871')),
                            ('https://example.com/video', None)):
        b = pg.evaluate('(u) => videoBaglanti(u)', adres)
        kontrol('bağlantı: ' + adres, (b and (b['tur'], b['kaynak'])) == beklenen, b)
    pg.fill('#video-baglanti', 'bu bir bağlantı değil')
    pg.get_by_role('button', name='Ekle', exact=True).click()
    expect(pg.locator('#bildirim')).to_contain_text('anlaşılamadı')
    kontrol('anlamsız bağlantı eklenmiyor', pg.evaluate('T.site.videolar.length') == 1)

    # küçük dosya: olduğu gibi
    pg.set_input_files('#video-dosya', KUCUK)
    expect(pg.locator('.video-kart')).to_have_count(2)
    expect(pg.locator('.video-kart .ilerleme-kat')).to_have_count(0, timeout=60000)
    v2 = pg.evaluate('T.site.videolar[0]')
    kontrol('küçük video eklendi (dosya + kapak)', v2['tur'] == 'dosya' and v2['kaynak'].endswith('.mp4') and v2['kapak'], v2)
    sha2 = pg.evaluate("T.gorsel['icerik/videolar/' + T.site.videolar[0].kaynak]")
    kontrol('küçük video olduğu gibi gitti (yeniden kodlanmadı)', depo.blob.get(sha2) == open(KUCUK, 'rb').read())

    # büyük dosya: tarayıcıda küçültülmeli
    t0 = time.time()
    pg.set_input_files('#video-dosya', BUYUK)
    expect(pg.locator('.video-kart')).to_have_count(3)
    expect(pg.locator('.video-kart .ilerleme-kat')).to_have_count(1)
    pg.wait_for_timeout(6000)
    yuzde = pg.locator('.ilerleme-yazi').inner_text()
    kontrol('küçültülürken ilerleme gösteriliyor', '%' in yuzde, yuzde)
    yayinla_yazi = pg.locator('.cubuk').inner_text()
    kontrol('hazırlanırken Yayınla bekliyor', 'Video hazırlanıyor' in yayinla_yazi, yayinla_yazi[:80])
    pg.screenshot(path=os.path.join(BURASI, 'video-panel-kucultuluyor.png'))
    expect(pg.locator('.video-kart .ilerleme-kat')).to_have_count(0, timeout=120000)
    v3 = pg.evaluate('T.site.videolar[0]')
    sha3 = pg.evaluate("T.gorsel['icerik/videolar/' + T.site.videolar[0].kaynak]")
    cikti = os.path.join(GECICI, 'kucultulmus.' + v3['kaynak'].rsplit('.', 1)[1])
    open(cikti, 'wb').write(depo.blob[sha3])
    bilgi = incele(cikti)
    kontrol('büyük video küçültüldü (%.1f MB → %.1f MB, %.0f sn)' % (os.path.getsize(BUYUK) / 1e6, len(depo.blob[sha3]) / 1e6,
            time.time() - t0), len(depo.blob[sha3]) <= SINIR)
    kontrol('küçültülen video 1280 px, H.264', bilgi['en'] == 1280 and bilgi['kodek'] == 'h264', bilgi)
    kontrol('küçültülen videoda ses var', bilgi['ses_db'] is not None and bilgi['ses_db'] > -40, bilgi)
    kontrol('süre korunmuş', bilgi['sure'] and abs(bilgi['sure'] - 24) < 1.5, bilgi)
    kontrol('oran kaydedildi', abs(v3['oran'] - 1920 / 1080) < 0.01, v3['oran'])

    # başlıklar, gizleme
    kartlar = pg.locator('.video-kart')
    kartlar.nth(0).locator('input[type=text]').first.fill('Eskiz defteri')
    kartlar.nth(1).locator('input[type=text]').first.fill('Kısa deneme')
    kartlar.nth(2).locator('input[type=text]').first.fill('YouTube videosu')
    kartlar.nth(1).get_by_role('switch').click()
    kontrol('başlık kartta güncelleniyor', 'Eskiz defteri' in kartlar.nth(0).locator('h2').inner_text())
    kontrol('gizlenen video işaretli', pg.evaluate('T.site.videolar[1].gizli') is True)
    pg.screenshot(path=os.path.join(BURASI, 'video-panel-uc-video.png'), full_page=True)

    n = depo.patch_sayisi
    pg.get_by_role('button', name='Yayınla', exact=True).click()
    kontrol('yayınlandı', yayin_bekle(pg, n))
    dosyalar = depo.dosyalar()
    sj = json.loads(dosyalar['icerik/site.json'])
    kontrol('site.json’da 3 video', len(sj.get('videolar', [])) == 3, [x['tur'] for x in sj.get('videolar', [])])
    kontrol('taslak alanı (_yukleniyor) yazılmadı', not any('_yukleniyor' in x for x in sj['videolar']))
    vdos = sorted(p for p in dosyalar if p.startswith('icerik/videolar/'))
    kontrol('iki video dosyası depoda', len(vdos) == 2, vdos)
    kontrol('kapaklar depoda', all(('icerik/gorseller/' + x['kapak']) in dosyalar for x in sj['videolar'] if x['tur'] == 'dosya'))
    kontrol('panelde hata yok', not hs, hs[:2])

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
    kontrol('videolu site derlendi', r.returncode == 0, (r.stdout + r.stderr)[-300:])
    r2 = subprocess.run([sys.executable, 'denetim.py'], cwd=kopya, capture_output=True, text=True, encoding='utf-8',
                        errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    kontrol('videolu site denetimden geçti', r2.returncode == 0, r2.stdout[-300:])
    ksite = os.path.join(kopya, 'site')
    vas = sorted(os.listdir(os.path.join(ksite, 'assets', 'video')))
    kendi = [x for x in vas if not x.startswith('yt-')]
    kontrol('sitede yalnız görünen videonun dosyası + kapağı', len(kendi) == 2 and any(x.endswith('.mp4') for x in kendi), vas)
    # YouTube kapağı derlemede sitenin içine iniyor: sayfada i.ytimg.com adresi yok.
    kontrol('YouTube kapağı sitenin içinden (i.ytimg.com yok)',
            'i.ytimg.com' not in io.open(os.path.join(ksite, 'onizleme', 'index.html'), encoding='utf-8').read())
    srv2 = sunucu(ksite)
    A2 = 'http://127.0.0.1:%d/onizleme/' % srv2.server_address[1]

    sayfa = tr.new_page(viewport={'width': 1440, 'height': 900})
    sayfa.route('https://i.ytimg.com/**', lambda r: r.fulfill(status=404, body=''))
    sayfa.route('https://www.youtube-nocookie.com/**', lambda r: r.fulfill(status=200, body='<html>youtube</html>',
                                                                          headers={'content-type': 'text/html'}))
    sh = []
    sayfa.on('pageerror', lambda e: sh.append(str(e)))
    sayfa.goto(A2)
    sayfa.wait_for_timeout(1000)
    menu = sayfa.evaluate("document.getElementById('menu').textContent")
    kontrol('menüde "Videos" satırı', 'Videos' in menu, re.sub(r'\s+', ' ', menu)[:160])
    # Sayfa çizildiği anda kareler kapalı (perde), sonra açılıyor.
    bekleyen = sayfa.evaluate("KABUK.git('/video'), document.querySelectorAll('.vid.bekliyor').length")
    sayfa.wait_for_timeout(120)
    sayfa.screenshot(path=os.path.join(BURASI, 'video-site-giris-1.png'))
    sayfa.wait_for_timeout(700)
    sayfa.screenshot(path=os.path.join(BURASI, 'video-site-giris-2.png'))
    sayfa.wait_for_timeout(2200)
    kontrol('iki video (gizli olan yok)', sayfa.locator('.vid').count() == 2, sayfa.locator('.vid').count())
    kontrol('kareler perdeyle açıldı (başta kapalı, sonra açık)', bekleyen == 2 and sayfa.locator('.vid.bekliyor').count() == 0,
            bekleyen)
    kontrol('sayfa başlığı "Videos"', sayfa.locator('#panel h1').inner_text().strip() == 'Videos')
    adlar = sayfa.locator('.vid-yazi .t').all_inner_texts()
    kontrol('başlıklar sırayla', adlar == ['Eskiz defteri', 'YouTube videosu'], adlar)
    sayfa.screenshot(path=os.path.join(BURASI, 'video-site-sayfa.png'), full_page=True)

    # kendi dosyası: büyüyerek açılıp oynuyor
    sayfa.locator('.vid-kare').nth(0).click()
    sayfa.wait_for_timeout(250)
    ara = sayfa.evaluate("getComputedStyle(document.querySelector('.vkutu-kare')).transform")
    sayfa.screenshot(path=os.path.join(BURASI, 'video-site-aciliyor.png'))
    sayfa.wait_for_timeout(1800)
    kontrol('kare tıklanan yerden büyüyerek geliyor (açılırken dönüşüm var)', ara not in ('none', ''), ara)
    oyn = sayfa.evaluate("""(() => { const v = document.querySelector('.vkutu video.oynatici');
      return v && { t: v.currentTime, err: v.error && v.error.code, w: v.videoWidth, paused: v.paused }; })()""")
    kontrol('video oynuyor', oyn and oyn['t'] > 0.3 and not oyn['err'] and not oyn['paused'], oyn)
    kontrol('oynatıcı ekranın ortasında, büyük', sayfa.evaluate(
        "(() => { const r = document.querySelector('.vkutu-kare').getBoundingClientRect();"
        " return r.width > innerWidth * 0.6 && Math.abs(r.left + r.width / 2 - innerWidth / 2) < 4; })()"))
    sayfa.screenshot(path=os.path.join(BURASI, 'video-site-oynuyor.png'))
    sayfa.keyboard.press('Escape')
    sayfa.wait_for_timeout(800)
    kontrol('Esc ile kapandı, sayfa kaydırılabilir', sayfa.locator('.vkutu').count() == 0 and
            sayfa.evaluate('document.documentElement.style.overflow') == '')
    kontrol('kapanınca odak kareye döndü', sayfa.evaluate("document.activeElement.classList.contains('vid-kare')"))

    # YouTube: tıklanınca gizlilik modlu oynatıcı, öncesinde yüklenmiyor
    kontrol('YouTube oynatıcısı tıklanmadan yüklenmiyor', sayfa.locator('iframe').count() == 0)
    sayfa.locator('.vid-kare').nth(1).click()
    sayfa.wait_for_timeout(1500)
    src = sayfa.evaluate("(document.querySelector('.vkutu iframe') || {}).src || ''")
    kontrol('YouTube: youtube-nocookie, doğru video', src.startswith('https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'), src)
    sayfa.locator('.vkutu-kapat').click()
    sayfa.wait_for_timeout(800)
    kontrol('× ile kapandı', sayfa.locator('.vkutu').count() == 0)
    kontrol('menü önizlemesi', sayfa.evaluate("onizlemeIcin('/video').ust").startswith('Videos'),
            sayfa.evaluate("onizlemeIcin('/video')"))
    kontrol('kapak inmeyince kırık resim yok', sayfa.evaluate(
        "[...document.querySelectorAll('.vid-kare img')].every((i) => i.complete && i.naturalWidth > 0)"))
    kontrol('sitede hata yok', not sh, sh[:2])
    sayfa.close()

    # telefon
    tel = tr.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    tel.route('https://i.ytimg.com/**', lambda r: r.fulfill(status=404, body=''))
    tel.goto(A2 + '#/video')
    tel.wait_for_timeout(3000)
    kontrol('telefonda yatay taşma yok', tel.evaluate('document.documentElement.scrollWidth') <= 390,
            tel.evaluate('document.documentElement.scrollWidth'))
    tel.screenshot(path=os.path.join(BURASI, 'video-site-telefon.png'), full_page=True)
    tel.locator('.vid-kare').nth(0).tap()
    tel.wait_for_timeout(1800)
    kontrol('telefonda oynatıcı ekrana sığıyor', tel.evaluate(
        "(() => { const r = document.querySelector('.vkutu-kare').getBoundingClientRect();"
        " return r.left >= 0 && r.right <= innerWidth && r.width > 300; })()"))
    tel.screenshot(path=os.path.join(BURASI, 'video-site-telefon-oynuyor.png'))
    tel.close()

    # ── 3) panelden silince dosya da gidiyor ──────────────────────────────
    pg.locator('#sekmeler').get_by_text('Videolar').click()
    pg.locator('.video-kart').nth(0).get_by_role('button', name='Sil').click()
    pg.locator('#onay').get_by_role('button', name='Sil').click()
    n = depo.patch_sayisi
    pg.get_by_role('button', name='Yayınla', exact=True).click()
    kontrol('silme yayınlandı', yayin_bekle(pg, n))
    d2 = depo.dosyalar()
    kontrol('silinen videonun dosyası ve kapağı depodan gitti',
            ('icerik/videolar/' + v3['kaynak']) not in d2 and ('icerik/gorseller/' + v3['kapak']) not in d2)
    kontrol('öteki video duruyor', ('icerik/videolar/' + v2['kaynak']) in d2)
    tr.close()
srv.shutdown()
shutil.rmtree(GECICI, ignore_errors=True)
print('\n%d/%d gecti' % (sum(sonuc), len(sonuc)))
sys.exit(0 if all(sonuc) else 1)
