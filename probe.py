import urllib.request
for k in ['arabic_saadi', 'persian_saadi', 'arabic_moyassar']:
    r = urllib.request.urlopen(urllib.request.Request(f'https://quranenc.com/ar/browse/{k}/112', headers={'User-Agent': 'Mozilla/5.0'}), timeout=60)
    open(f'probe_{k}.html', 'wb').write(r.read())
