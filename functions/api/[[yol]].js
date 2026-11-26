/* ═══════════════════════════════════════════════════════════════════════════
   PANELİN KAPICISI — Cloudflare Pages Function (saglam.fr/api/*)

   Panel GitHub'a yazmak için bir erişim anahtarına ihtiyaç duyuyor. Bu
   fonksiyon anahtarı KENDİNDE tutuyor: ressam yalnızca kullanıcı adı ve
   şifre gönderiyor, karşılığında bir oturum çerezi alıyor. Anahtar hiçbir
   zaman tarayıcıya inmiyor, hiçbir dosyada durmuyor.

        panel ──(kullanıcı + şifre)──▶ /api/giris ──▶ oturum çerezi
        panel ──(çerez + istek)──────▶ /api/gh/…  ──(gizli anahtar)──▶ GitHub

   Sitenin KENDİ ADRESİNDE çalışıyor (Pages Functions): ayrı bir sunucu,
   ayrı bir alan adı, CORS yok.

   Gizli değerler koda GİRMEZ (Cloudflare → proje → Settings → Variables and
   Secrets, ya da `wrangler pages secret put`):
       GITHUB_ANAHTAR   yalnız bu depoya yetkili fine-grained PAT
       KULLANICI        panele giriş adı (ör. saglam)
       SIFRE            panele giriş şifresi
       IMZA_GIZLI       oturum çerezini imzalayan uzun rastgele dize
   GITHUB_API yalnız denemede (sahte GitHub'a yönlendirmek için).

   ÇALINMIŞ BİR OTURUM BİLE İÇERİKTEN ÖTESİNE DOKUNAMAZ: yalnız panelin
   kullandığı uçlar açık, yazılan ağaçta her yol icerik/ altında olmalı VE
   bir dal ileri alınmadan önce commit'i GitHub'dan okunup denetleniyor:
   tek ebeveyn, ebeveynin ağacından yalnız icerik/ farklı, main için
   ebeveyn = şu anki main (bkz. commitDenetle). Sitenin kodu, bu fonksiyonun
   kendisi, iş akışları panelden değiştirilemez — eski bir sürümün ağacına
   bağlanan commit de geçmez.
   ═══════════════════════════════════════════════════════════════════════════ */

const DEPO = 'srdrakncix/ressam-portfolyo-prototip';
const DAL = 'main';
const CEREZ = 'saglam_oturum';
const OMUR = 30 * 24 * 60 * 60;        /* oturum: 30 gün ("bu cihazda hatırla") */
const DENEME_SINIRI = 8;               /* aynı IP'den art arda hatalı giriş */
const DENEME_PENCERE = 10 * 60;        /* saniye */

/* ── küçük yardımcılar ──────────────────────────────────────────────────── */

function b64url(baytlar) {
  let s = '';
  for (const b of baytlar) s += String.fromCharCode(b);
  return btoa(s).split('+').join('-').split('/').join('_').split('=').join('');
}

/* Sabit süreli karşılaştırma: uzunluk ve ilk farklı harf bilgisi sızmasın. */
function esit(a, b) {
  const x = String(a), y = String(b);
  let fark = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++)
    fark |= (x.charCodeAt(i) || 0) ^ (y.charCodeAt(i) || 0);
  return fark === 0;
}

async function imzala(veri, gizli) {
  const kod = new TextEncoder();
  const anahtar = await crypto.subtle.importKey(
    'raw', kod.encode(gizli), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  return b64url(new Uint8Array(await crypto.subtle.sign('HMAC', anahtar, kod.encode(veri))));
}

async function jetonUret(kullanici, gizli) {
  const govde = b64url(new TextEncoder().encode(JSON.stringify({
    k: kullanici, b: Math.floor(Date.now() / 1000) + OMUR,
  })));
  return govde + '.' + (await imzala(govde, gizli));
}

/* Geçerliyse kullanıcı adını, değilse null döner. */
async function jetonCoz(jeton, gizli) {
  if (!jeton || jeton.indexOf('.') < 0) return null;
  const [govde, imza] = jeton.split('.');
  if (!esit(imza, await imzala(govde, gizli))) return null;
  try {
    const g = JSON.parse(new TextDecoder().decode(
      Uint8Array.from(atob(govde.split('-').join('+').split('_').join('/')), (c) => c.charCodeAt(0))));
    return g.b > Math.floor(Date.now() / 1000) ? g.k : null;
  } catch (e) { return null; }
}

function cerezOku(istek) {
  for (const parca of (istek.headers.get('Cookie') || '').split(';')) {
    const i = parca.indexOf('=');
    if (i > 0 && parca.slice(0, i).trim() === CEREZ) return parca.slice(i + 1).trim();
  }
  return '';
}

function cerez(deger, omur) {
  /* HttpOnly: sayfadaki hiçbir betik okuyamaz. Strict: başka bir siteden
     gelen istekte gönderilmez. Path=/api: yalnız kapıcıya gider. */
  return CEREZ + '=' + deger + '; Path=/api; HttpOnly; Secure; SameSite=Strict; Max-Age=' + omur;
}

function cevap(nesne, durum, ek) {
  return new Response(JSON.stringify(nesne), {
    status: durum || 200,
    headers: Object.assign({ 'Content-Type': 'application/json; charset=utf-8',
                             'Cache-Control': 'no-store' }, ek || {}),
  });
}

/* ── GitHub yol izni ────────────────────────────────────────────────────────
   Yalnız panelin gerçekten kullandığı uçlar. Düzenli ifadeler sha'ya kadar
   sabit: "git/trees/../.." gibi bir yol hiçbirine uymaz. */
const SHA = '[0-9a-f]{40}';
function izinli(yol, yontem) {
  if (yol === '') return yontem === 'GET';
  if (yol === 'git/ref/heads/' + DAL) return yontem === 'GET';
  if (yol === 'git/refs/heads/' + DAL) return yontem === 'PATCH';
  if (new RegExp('^git/(commits|trees|blobs)/' + SHA + '$').test(yol)) return yontem === 'GET';
  if (yol === 'git/commits' || yol === 'git/trees' || yol === 'git/blobs') return yontem === 'POST';
  if (yol === 'commits') return yontem === 'GET';
  /* KAYITLAR (panelde "Kaydet"): her kayıt kendi dalı, kayit-<ad>. Sitede
     görünmüyor (yayın yalnız main'den), silinebiliyor. Yalnız bu adla
     başlayan dallar açık; main'e bu yoldan dokunulamıyor. */
  if (yol === 'git/matching-refs/heads/kayit-') return yontem === 'GET';
  if (/^git\/refs?\/heads\/kayit-[a-z0-9-]{1,40}$/.test(yol))
    return yontem === 'GET' || yontem === 'DELETE' || (yontem === 'PATCH' && yol.indexOf('git/refs/') === 0);
  if (yol === 'git/refs') return yontem === 'POST';
  /* Yayın derlemesi düştü mü (panel "siteye çıkamadı" diyebilsin). Okuma. */
  if (yol === 'actions/runs') return yontem === 'GET';
  return false;
}

/* Yazma isteklerinin İÇERİĞİ de denetleniyor: ağaçta her yol icerik/
   altında, dal güncellemesi zorla (force) değil. */
function govdeIzinli(yol, govde) {
  /* Blob gövdesi (fotoğraf/video, onlarca MB) ayrıştırılmıyor: denetlenecek
     bir şey yok, bellek de iki katına çıkmasın. */
  if (yol === 'git/blobs') return '';
  let g;
  try { g = JSON.parse(govde || '{}'); } catch (e) { return 'Gövde okunamadı.'; }
  if (yol === 'git/trees') {
    const l = Array.isArray(g.tree) ? g.tree : [];
    const disari = l.filter((x) => typeof x.path !== 'string' || x.path.indexOf('icerik/') !== 0 ||
                                   x.path.indexOf('..') >= 0 || (x.type && x.type !== 'blob'));
    if (!l.length || disari.length) return 'Panel yalnızca içerik dosyalarını değiştirebilir.';
  }
  if (yol.indexOf('git/refs/heads/') === 0 && g.force) return 'Zorla güncelleme kapalı.';
  /* Yeni dal yalnız kayıt dalı olabilir. */
  if (yol === 'git/refs' && !/^refs\/heads\/kayit-[a-z0-9-]{1,40}$/.test(String(g.ref || '')))
    return 'Panel yalnız kayıt oluşturabilir.';
  return '';
}

/* ── dal ilerletmeden önce commit denetimi ────────────────────────────────
   govdeIzinli yalnız istek gövdesine bakabiliyor; "git/commits" gövdesindeki
   ağaç ise depodaki HERHANGİ bir ağaç olabilir (depo herkese açık, eski
   sürümlerin ağaçları biliniyor) ve base_tree'siz bir ağaç deponun geri
   kalanını siler. Bu yüzden dal oynatan her istekte hedef commit GitHub'dan
   okunuyor:
     - tek ebeveyn;
     - main için ebeveyn = şu anki main (araya başka commit sıkıştırılamaz);
     - kök ağaçta icerik dışındaki her girdi ebeveyninkiyle birebir aynı. */
async function ghOku(ortam, alt) {
  const taban = String(ortam.GITHUB_API || 'https://api.github.com').replace(/\/+$/, '');
  const r = await fetch(taban + '/repos/' + DEPO + '/' + alt, {
    headers: { Authorization: 'Bearer ' + ortam.GITHUB_ANAHTAR, Accept: 'application/vnd.github+json',
               'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'saglam-panel' },
  });
  if (!r.ok) { const e = new Error('GitHub ' + r.status); e.durum = r.status; throw e; }
  return r.json();
}
async function commitDenetle(ortam, sha, anaDal) {
  if (!new RegExp('^' + SHA + '$').test(String(sha || ''))) return [422, 'Geçersiz commit.'];
  const c = await ghOku(ortam, 'git/commits/' + sha);
  if (!Array.isArray(c.parents) || c.parents.length !== 1)
    return [403, 'Panel yalnızca içerik dosyalarını değiştirebilir.'];
  const ebeveyn = c.parents[0].sha;
  if (anaDal) {
    const ref = await ghOku(ortam, 'git/ref/heads/' + DAL);
    /* GitHub'ın "fast forward değil" yanıtıyla aynı kod: panel bunu "aynı
       anda başka bir değişiklik yayınlandı" diye okuyor. */
    if (!ref.object || ref.object.sha !== ebeveyn) return [422, 'Update is not a fast forward'];
  }
  const p = await ghOku(ortam, 'git/commits/' + ebeveyn);
  const [a, b] = await Promise.all([ghOku(ortam, 'git/trees/' + c.tree.sha), ghOku(ortam, 'git/trees/' + p.tree.sha)]);
  const disi = (t) => (t.tree || []).filter((x) => x.path !== 'icerik')
    .map((x) => [x.path, x.mode, x.type, x.sha].join(' ')).sort().join('|');
  const ic = (a.tree || []).find((x) => x.path === 'icerik');
  if (a.truncated || b.truncated || !ic || ic.type !== 'tree' || disi(a) !== disi(b))
    return [403, 'Panel yalnızca içerik dosyalarını değiştirebilir.'];
  return null;
}

/* Hatalı giriş sayacı. İzolatlar geçici olduğu için en iyi gayret bir
   yavaşlatma — asıl koruma şifrenin uzunluğu. */
const denemeler = new Map();
function denemeAsildi(ip) {
  const s = denemeler.get(ip);
  if (!s) return false;
  if (Date.now() - s.ilk > DENEME_PENCERE * 1000) { denemeler.delete(ip); return false; }
  return s.n >= DENEME_SINIRI;
}
function denemeYaz(ip) {
  const s = denemeler.get(ip);
  if (!s || Date.now() - s.ilk > DENEME_PENCERE * 1000) denemeler.set(ip, { n: 1, ilk: Date.now() });
  else s.n += 1;
}

/* ── vekil kipi ─────────────────────────────────────────────────────────────
   panelfrsaglam.pages.dev anahtarı KENDİSİ tutmuyor: GitHub anahtarı ilk
   kurulan projede (KAPICI_ADRESI) duruyor, bu adres /api isteklerini olduğu
   gibi oraya iletiyor. Böylece anahtar tek yerde kalıyor, yeni adres için
   yeniden anahtar üretmek gerekmiyor. Çerez ve gövde aynen geçiyor. */
async function vekil(istek, taban) {
  if (istek.headers.get('X-Vekil')) return cevap({ hata: 'Vekil döngüsü.' }, 508);
  const u = new URL(istek.url);
  const h = new Headers({ 'X-Vekil': '1' });
  /* Asıl kapıcı bütün panel girişlerini vekilin tek adresinden görürdü:
     biri 8 yanlış denemeyle ressamı 10 dakika dışarıda bırakabilirdi.
     Ziyaretçinin adresi iletiliyor; sayaç ona göre tutuluyor. */
  h.set('X-Vekil-IP', istek.headers.get('CF-Connecting-IP') || 'bilinmiyor');
  for (const ad of ['Cookie', 'Content-Type', 'X-Panel']) {
    const v = istek.headers.get(ad);
    if (v) h.set(ad, v);
  }
  let r;
  try {
    r = await fetch(String(taban).replace(/\/+$/, '') + u.pathname + u.search, {
      method: istek.method, headers: h, redirect: 'manual',
      body: (istek.method === 'GET' || istek.method === 'HEAD') ? undefined : await istek.arrayBuffer(),
    });
  } catch (e) {
    return cevap({ hata: 'Panelin kapıcısına ulaşılamadı. Biraz sonra tekrar deneyin.' }, 502);
  }
  const cikis = new Headers({ 'Cache-Control': 'no-store' });
  for (const ad of ['Content-Type', 'Set-Cookie']) {
    const v = r.headers.get(ad);
    if (v) cikis.set(ad, v);
  }
  return new Response(r.body, { status: r.status, headers: cikis });
}

/* ── istek ──────────────────────────────────────────────────────────────── */

export async function onRequest(baglam) {
  if ((baglam.env || {}).KAPICI_ADRESI) return vekil(baglam.request, baglam.env.KAPICI_ADRESI);
  const istek = baglam.request;
  /* Panelde elle girilen ad küçük harfle kaydedilebiliyor (github_anahtar):
     ikisi de kabul. */
  const ham = baglam.env || {};
  const ortam = {};
  for (const ad of ['GITHUB_ANAHTAR', 'KULLANICI', 'SIFRE', 'IMZA_GIZLI', 'GITHUB_API'])
    ortam[ad] = ham[ad] || ham[ad.toLowerCase()] || '';
  const parca = baglam.params && baglam.params.yol;
  const yol = Array.isArray(parca) ? parca.join('/') : (parca || '');
  const eksik = ['GITHUB_ANAHTAR', 'KULLANICI', 'SIFRE', 'IMZA_GIZLI'].filter((a) => !ortam[a]);

  /* 1) panel buradan "kapıcı var mı, kurulu mu" diye bakıyor */
  if (yol === 'durum') return cevap({ sunucu: true, kurulu: !eksik.length, eksik: eksik });
  if (eksik.length) return cevap({ hata: 'Kapıcı kurulmamış: ' + eksik.join(', ') }, 503);

  /* Yazan istekler panelin kendi başlığını taşımalı: başka bir sayfanın
     formu bu başlığı ekleyemez (ekleyebilmek için CORS izni gerekir, yok). */
  if (istek.method !== 'GET' && istek.headers.get('X-Panel') !== '1')
    return cevap({ hata: 'İstek panelden gelmiyor.' }, 403);

  /* 2) giriş / çıkış / oturum */
  if (yol === 'giris' && istek.method === 'POST') {
    /* Vekilden gelen istekte sayaç, vekilin ilettiği ziyaretçi adresiyle
       birlikte tutuluyor (yoksa herkes tek kovaya düşer, bkz. vekil). Asıl
       koruma şifrenin uzunluğu; bu yalnız yavaşlatma. */
    const ip = (istek.headers.get('CF-Connecting-IP') || 'bilinmiyor') +
               (istek.headers.get('X-Vekil') ? '|' + (istek.headers.get('X-Vekil-IP') || '') : '');
    if (denemeAsildi(ip)) return cevap({ hata: 'Çok fazla hatalı deneme. On dakika sonra tekrar deneyin.' }, 429);
    let g = {};
    try { g = await istek.json(); } catch (e) { /* boş */ }
    const kTamam = esit(String(g.kullanici || '').trim().toLowerCase(), String(ortam.KULLANICI).toLowerCase());
    const sTamam = esit(String(g.sifre || ''), ortam.SIFRE);
    if (!kTamam || !sTamam) {
      denemeYaz(ip);
      await new Promise((r) => setTimeout(r, 500));
      return cevap({ hata: 'Kullanıcı adı ya da şifre hatalı.' }, 401);
    }
    denemeler.delete(ip);
    return cevap({ kullanici: ortam.KULLANICI }, 200,
                 { 'Set-Cookie': cerez(await jetonUret(ortam.KULLANICI, ortam.IMZA_GIZLI), OMUR) });
  }
  if (yol === 'cikis' && istek.method === 'POST')
    return cevap({ tamam: true }, 200, { 'Set-Cookie': cerez('', 0) });

  const kullanici = await jetonCoz(cerezOku(istek), ortam.IMZA_GIZLI);
  if (yol === 'oturum')
    return kullanici ? cevap({ kullanici: kullanici }) : cevap({ hata: 'Oturum yok.' }, 401);

  /* 3) GitHub vekili */
  if (yol === 'gh' || yol.indexOf('gh/') === 0) {
    if (!kullanici) return cevap({ hata: 'Oturum geçersiz ya da süresi doldu.' }, 401);
    const alt = yol === 'gh' ? '' : yol.slice(3);
    if (!izinli(alt, istek.method))
      return cevap({ hata: 'Bu istek panelin yetki alanı dışında: ' + istek.method + ' ' + alt }, 403);
    const govde = (istek.method === 'GET' || istek.method === 'HEAD') ? undefined : await istek.text();
    const ret = govde === undefined ? '' : govdeIzinli(alt, govde);
    if (ret) return cevap({ hata: ret }, 403);
    /* Dal oynatan istek: hedef commit denetleniyor (bkz. commitDenetle). */
    if ((istek.method === 'PATCH' && alt.indexOf('git/refs/heads/') === 0) ||
        (istek.method === 'POST' && alt === 'git/refs')) {
      let sonuc;
      try {
        sonuc = await commitDenetle(ortam, JSON.parse(govde || '{}').sha, alt === 'git/refs/heads/' + DAL);
      } catch (e) {
        if (e.durum === 401)
          return cevap({ hata: 'Panelin GitHub anahtarı geçersiz ya da süresi dolmuş. Serdar’a haber verin.' }, 424);
        return cevap({ hata: 'Değişiklik denetlenemedi; biraz sonra tekrar deneyin.' }, e.durum === 404 ? 422 : 502);
      }
      if (sonuc) return cevap({ hata: sonuc[1], message: sonuc[1] }, sonuc[0]);
    }

    const taban = String(ortam.GITHUB_API || 'https://api.github.com').replace(/\/+$/, '');
    const hedef = taban + '/repos/' + DEPO + (alt ? '/' + alt : '') + new URL(istek.url).search;
    let ileri;
    try {
      ileri = await fetch(hedef, {
        method: istek.method,
        headers: {
          Authorization: 'Bearer ' + ortam.GITHUB_ANAHTAR,
          Accept: 'application/vnd.github+json',
          'X-GitHub-Api-Version': '2022-11-28',
          'Content-Type': 'application/json',
          'User-Agent': 'saglam-panel',
        },
        body: govde,
      });
    } catch (e) {
      return cevap({ hata: 'GitHub’a ulaşılamadı.' }, 502);
    }
    /* Anahtarın süresi dolduysa 401 OLARAK GEÇMİYOR: panel 401'i "oturum
       bitti" diye okuyup ressamı boşuna giriş ekranına döndürürdü. */
    if (ileri.status === 401)
      return cevap({ hata: 'Panelin GitHub anahtarı geçersiz ya da süresi dolmuş. Serdar’a haber verin.' }, 424);
    /* Gövde aynen geçiyor; başlıklar GEÇMİYOR — anahtarla ilgili hiçbir
       şey tarayıcıya ulaşmasın. */
    return new Response(await ileri.text(), {
      status: ileri.status,
      headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' },
    });
  }

  return cevap({ hata: 'Bilinmeyen adres.' }, 404);
}
