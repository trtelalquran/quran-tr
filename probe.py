import urllib.request, re, json
def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60)
        return r.status, r.read().decode('utf-8', 'replace')
    except Exception as e:
        return getattr(e, 'code', 0), str(e)
for u in ['https://quranenc.com/api/v1/translation/sura/arabic_saadi/112',
          'https://quranenc.com/api/v1/translation/aya/arabic_saadi/112/1',
          'https://quranenc.com/api/v1/translations/list/ar',
          'https://quranenc.com/ar/browse/arabic_saadi/112',
          'https://quranenc.com/ar/browse/persian_saadi/112',
          'https://quranenc.com/ar/browse/arabic_saadi/2/255',
          'https://quranenc.com/ar/browse/arabic_saadi/2']:
    c, t = get(u)
    print('=====', u, c, len(t))
    if 'list' in u:
        try: print([x['key'] for x in json.loads(t)['translations'] if 'saadi' in x['key']])
        except Exception as e: print(t[:300])
        continue
    if u.endswith('/2'):
        print(len(re.findall(r'id="aya-?\d+', t)), re.findall(r'(?:id|name|data-[a-z-]+)="[^"]*(?:aya|ayah)[^"]*"', t)[:12]); print(re.findall(r'<a[^>]+href="[^"]*(?:page|/2/)[^"]*"', t)[:10]); continue
    i = t.find('<body'); b = re.sub(r'<script.*?</script>|<style.*?</style>', '', t[i:], flags=re.S)
    j = b.find('ttc'); 
    k = max(b.find('الله أحد'), b.find('ٱللَّهُ أَحَدٌ'), b.find('الْكُرْسِيِّ'), 0)
    print(b[max(0, k - 2500):k + 3500] if k else b[:3000])
