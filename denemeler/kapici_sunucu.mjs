/* Kapıcıyı (functions/api/[[yol]].js) yerelde gerçek bir HTTP sunucusu olarak
   çalıştırır — yalnız deneme için (denemeler/kapici_ucatan_testi.py).
       node denemeler/kapici_sunucu.mjs '<ortam JSON>'
   Dinlediği kapıyı ilk satıra yazar. Cloudflare'in verdiği bağlamın aynısı:
   onRequest({ request, env, params: { yol: [...] } }). */
import http from 'node:http';
import { onRequest } from '../functions/api/[[yol]].js';

const ORTAM = JSON.parse(process.argv[2] || '{}');

const sunucu = http.createServer(async (gelen, giden) => {
  const parcalar = [];
  for await (const p of gelen) parcalar.push(p);
  const govde = Buffer.concat(parcalar);
  const u = new URL(gelen.url, 'http://localhost');
  const basliklar = new Headers();
  for (const [ad, deger] of Object.entries(gelen.headers)) if (typeof deger === 'string') basliklar.set(ad, deger);
  const istek = new Request(u.href, {
    method: gelen.method, headers: basliklar,
    body: gelen.method === 'GET' || gelen.method === 'HEAD' ? undefined : govde,
  });
  const yol = u.pathname.replace(/^\/api\/?/, '').split('/').filter(Boolean);
  try {
    const y = await onRequest({ request: istek, env: ORTAM, params: { yol: yol } });
    const cikis = {};
    y.headers.forEach((v, k) => { cikis[k] = v; });
    giden.writeHead(y.status, cikis);
    giden.end(Buffer.from(await y.arrayBuffer()));
  } catch (e) {
    giden.writeHead(500, { 'content-type': 'text/plain' });
    giden.end(String(e && e.stack || e));
  }
});
sunucu.listen(0, '127.0.0.1', () => console.log(sunucu.address().port));
