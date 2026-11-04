# -*- coding: utf-8 -*-
"""Fotoğraf kenarındaki düz siyah/beyaz şeridi kırpar.

Ressamın fotoğraflarının çoğunda bir kenarda 1-5 px'lik düz siyah bant var
(fotoğraf aktarılırken/kırpılırken kalmış). Büyük açınca "bir kenardan
boşluk, yanlış kesilmiş gibi" görünüyordu (ressamın şikâyeti, Kasım 2026).
Ölçüm: eser-1/2/3/4/5'te 4-5 px, eser-7/8'de 1 px.

BOYAYA DOKUNMAMAK İÇİN üç kural:
  - yalnız DÜZ şerit: satırın/sütunun renk sapması SAPMA'dan küçük,
  - yalnız SİYAH ya da BEYAZ: en parlak kanal KOYU'dan koyu ya da en koyu
    kanal ACIK'tan açık,
  - yalnız İNCE: şerit kenarın EN_FAZLA oranından önce bitmeli. Bitmiyorsa
    (ör. tablonun kendisi koyu, düz bir zeminse) o kenara hiç dokunulmuyor.

Aynı sayılar panelde (panel/index.html KENAR, yükleme anında aynı kırpma)
de duruyor; denetim.py ikisinin aynı olduğunu her derlemede doğruluyor.
"""
from PIL import ImageStat

SAPMA = 14        # satır/sütunun en büyük kanal sapması
KOYU = 70         # düz ve en parlak kanalı bundan koyu -> siyah şerit
ACIK = 235        # düz ve en koyu kanalı bundan açık  -> beyaz şerit
EN_FAZLA = 0.015  # şerit kenarın bu oranından önce bitmeli


def _duz_mu(parca):
    st = ImageStat.Stat(parca)
    if max(st.stddev) > SAPMA:
        return False
    return max(st.mean) <= KOYU or min(st.mean) >= ACIK


def serit(im, kenar):
    """Kenardan içeri kaç satır/sütun kırpılacak (0 = dokunma)."""
    en, boy = im.size
    uzun = boy if kenar in ('ust', 'alt') else en
    sinir = max(1, int(uzun * EN_FAZLA))
    for i in range(sinir + 1):
        if kenar == 'ust':
            p = im.crop((0, i, en, i + 1))
        elif kenar == 'alt':
            p = im.crop((0, boy - 1 - i, en, boy - i))
        elif kenar == 'sol':
            p = im.crop((i, 0, i + 1, boy))
        else:
            p = im.crop((en - 1 - i, 0, en - i, boy))
        if not _duz_mu(p):
            # Şerit bitti. Sıkıştırma geçiş satırını yumuşatıyor: şerit
            # varsa onu da al (tek satır, gözle görülmez).
            return 0 if i == 0 else min(i + 1, sinir)
    return 0          # sınıra kadar düz: şerit değil, tablonun kendisi


def kutu(im):
    """(sol, ust, sag, alt) kırpma kutusu ve kenar başına piksel."""
    im = im.convert('RGB')
    k = {kn: serit(im, kn) for kn in ('ust', 'alt', 'sol', 'sag')}
    return (k['sol'], k['ust'], im.width - k['sag'], im.height - k['alt']), k


def kirp(im):
    """Kenar şeritleri kırpılmış görsel (yoksa aynısı)."""
    b, k = kutu(im)
    if not any(k.values()):
        return im
    return im.crop(b)
