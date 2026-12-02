"""Genera las paginas reales (para Google) a partir de index.html.
Uso: python3 tools/build.py   (desde la raiz del repo). Requiere playwright + chrome."""
import os, re, sys, json, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SITE = 'https://www.arseg.com.ar'
src = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
# limpia lo inyectado por una corrida anterior, asi el script se puede repetir
src = re.sub(r'^(?:<link rel="canonical"|<meta property="og:|<script type="application/ld\+json" id="ld">)[^\n]*\n', '', src, flags=re.M)
open(os.path.join(ROOT, 'index.html'), 'w', encoding='utf-8').write(src)

class H(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        fs = os.path.join(ROOT, self.path.split('?')[0].lstrip('/'))
        # toda ruta de pagina se sirve desde el index.html base (no desde copias generadas antes)
        if not os.path.splitext(fs)[1]:
            self.path = '/index.html'
        return super().do_GET()
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(H, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = 'http://127.0.0.1:%d' % srv.server_address[1]

with sync_playwright() as p:
    br = p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    pg = br.new_page()
    # el index.html de la raiz se usa para cargar los datos
    pg.goto(base + '/')
    ids = pg.evaluate('P.map(function(x){return x.id})')
    rubros = pg.evaluate('Object.keys(RUBROS).map(function(k){return RUBROS[k].slug})')
    paths = ['/', '/productos/', '/cotizacion/', '/contacto/', '/certificaciones/'] + ['/%s/' % r for r in rubros] + ['/productos/%s/' % i for i in ids]
    out = {}
    for path in paths:
        pg.goto(base + path)
        out[path] = pg.evaluate('''()=>({
          title: document.title,
          desc: document.querySelector('meta[name=description]').content,
          extra: [...document.head.querySelectorAll('link[rel=canonical],meta[property^="og:"],script#ld')].map(e=>e.outerHTML).join('\\n')
        })''')
    br.close()

def esc(s): return s.replace('&', '&amp;').replace('"', '&quot;').replace('<', '&lt;')
def page_html(d):
    h = re.sub(r'<title>.*?</title>', '<title>%s</title>' % esc(d['title']).replace('&quot;', '"'), src, count=1)
    h = re.sub(r'<meta name="description" content=".*?">', '<meta name="description" content="%s">' % esc(d['desc']), h, count=1)
    return h.replace('<base href="/">', '<base href="/">\n' + d['extra'], 1)

for path, d in out.items():
    html = page_html(d)
    if path == '/':
        open(os.path.join(ROOT, 'index.html'), 'w', encoding='utf-8').write(html)
        continue
    dest = os.path.join(ROOT, path.strip('/'), 'index.html')
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    open(dest, 'w', encoding='utf-8').write(html)
open(os.path.join(ROOT, '404.html'), 'w', encoding='utf-8').write(page_html(out['/']))

urls = ''.join('  <url><loc>%s%s</loc></url>\n' % (SITE, p) for p in paths)
open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8').write(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + urls + '</urlset>\n')
open(os.path.join(ROOT, 'robots.txt'), 'w').write('User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n' % SITE)
print('ok', len(paths), 'paginas')
