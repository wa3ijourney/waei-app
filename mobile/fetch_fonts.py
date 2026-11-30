#!/usr/bin/env python3
"""ينزّل خطي اللعبة (Alexandria و IBM Plex Sans Arabic، رخصة OFL) ويضمّنهما في mobile/fonts/fonts.css.
محتاج إنترنت. بعده شغّل: node mobile/sync-www.mjs
مع --patch يعدّل ملفي index.html مباشرة (للخادم الذي ليس عليه Node)."""
import base64, pathlib, re, sys, urllib.request
root = pathlib.Path(__file__).resolve().parent
URL = 'https://fonts.googleapis.com/css2?family=Alexandria:wght@500;600;700;800;900&family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&display=swap'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'}
get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30).read()
css = get(URL).decode()
cache = {}
def inline(m):
    u = m.group(1)
    cache.setdefault(u, 'data:font/woff2;base64,' + base64.b64encode(get(u)).decode())
    return f'url({cache[u]})'
css = re.sub(r'url\((https://fonts\.gstatic\.com/[^)]+)\)', inline, css)
(root / 'fonts').mkdir(exist_ok=True)
(root / 'fonts/fonts.css').write_text(css, encoding='utf-8')
print('fonts embedded:', len(cache), 'files,', len(css) // 1024, 'KB')
if '--patch' in sys.argv:
    for p in [root / 'android/app/src/main/assets/www/index.html', root / 'ios/Waei/www/index.html']:
        html = p.read_text(encoding='utf-8')
        html, n = re.subn(r'<link rel="stylesheet" href="https://fonts\.googleapis\.com[^>]*>', lambda _: '<style>' + css + '</style>', html)
        p.write_text(html, encoding='utf-8'); print('patched' if n else 'already local', p.relative_to(root))
