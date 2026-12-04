# -*- coding: utf-8 -*-
"""يجلب «من فوائد الآيات» من ترجمات «المختصر في تفسير القرآن الكريم» في QuranEnc.com كما هي بلا أي تعديل.
واجهة QuranEnc البرمجية لا تقدم الفوائد، فتُقرأ من صفحات الموقع نفسها (/ar/browse/<key>/<سورة>[-<جزء>]).

الناتج: <key>/f/<صفحة المصحف>.json = قائمة نصوص الفوائد المترجمة لتلك الصفحة بترتيبها.
fawaid.json = {key: الإصدار الذي جُلبت منه الفوائد}؛ لا يُعاد الجلب إلا إن تغيّر إصدار الترجمة في index.json أو نقصت الملفات.
التحقق: كل صفحة تُطابَق أسطرها العربية (المعروضة مع الترجمة) بقاعدة مركز تفسير الرسمية (CC BY 4.0) إن توفرت في /tmp/quran.db؛
وإن اختلف أكثر من 2% من الصفحات لا يُكتب شيء لتلك الترجمة.
شروط QuranEnc: لا تعديل، ذكر المصدر ورقم الإصدار، والتحديث لآخر إصدار.
"""
import html as H, json, os, re, sqlite3, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
META = json.load(open(os.path.join(HERE, 'meta.json'), encoding='utf-8'))
PAGES = [tuple(x) for x in META['pages']]          # بداية كل صفحة [سورة، آية]


def page_of(s, a):
    lo, hi = 0, len(PAGES) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if PAGES[mid] <= (s, a): lo = mid
        else: hi = mid - 1
    return lo + 1


def get(path, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request('https://quranenc.com/ar/browse/' + path, headers={'User-Agent': 'Mozilla/5.0 (static-site sync)', 'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=120) as r:
                b = r.read()
                if r.headers.get('Content-Encoding') == 'gzip':
                    import gzip; b = gzip.decompress(b)
                return b.decode('utf-8')
        except Exception:
            if i == tries - 1: raise
            time.sleep(3 * (i + 1))


def txt(x):
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', '', x))).strip()


def parse(page_html, s):
    """يرجع [(صفحة المصحف، [(عربي، مترجم)...])] لكل قسم فوائد في الصفحة."""
    out = []
    for m in re.finditer(r'<div class="alert border[^"]*">(.*?)</div>\s*</div>\s*(?=<div class="(?:px_|card)|<footer|<script|$)', page_html, re.S):
        body = m.group(1)
        if 'fawaed' not in body: continue
        ids = re.findall(r'id="ayah_(\d+)"', page_html[:m.start()])
        if not ids: raise ValueError(f'sura {s}: fawaed block without a preceding ayah')
        items = []
        for it in body.split('<hr>'):
            if 'aligner' not in it: continue
            ar = re.search(r'<div class="rtl text-info">(.*?)</div>', it, re.S)
            tr = re.search(r'<div class="aligner">\s*<span>(.*?)</span>', it, re.S)
            if tr: items.append((txt(ar.group(1)) if ar else '', txt(tr.group(1))))
        if items: out.append((page_of(s, int(ids[-1])), items))
    return out


def fetch_key(key, ayat, where):
    """where: نص الفائدة العربي (مطبّعًا) ← صفحتها في قاعدة مركز تفسير. تقسيم QuranEnc للصفحات يختلف أحيانًا عن مصحف الموقع،
    فتُنسب كل مجموعة فوائد لصفحتها بمطابقة أسطرها العربية، وإلا فبصفحة آخر آية قبلها."""
    res = {}
    for s in range(1, 115):
        first = get(f'{key}/{s}')
        parts = sorted({int(x) for x in re.findall(rf'/browse/{key}/{s}-(\d+)"', first)})
        docs = [first] + [get(f'{key}/{s}-{n}') for n in parts if n > 1]
        seen = set()
        for d in docs:
            seen.update(int(x) for x in re.findall(r'id="ayah_(\d+)"', d))
            for pg, items in parse(d, s):
                hits = [where[norm(a)][0] for a, _ in items if norm(a) in where]
                if hits: pg = max(set(hits), key=hits.count)
                for it in items:          # QuranEnc يجمع أحيانًا فوائد صفحتين في قسم واحد: كل فائدة لصفحتها
                    q = where[norm(it[0])][0] if norm(it[0]) in where else pg
                    if it not in res.setdefault(q, []): res[q].append(it)
        if seen != set(range(1, ayat[s - 1] + 1)): raise ValueError(f'{key} sura {s}: got {len(seen)} ayat, expected {ayat[s - 1]}')
    for q, l in res.items():              # ترتيب القاعدة الرسمية إن عُرفت كل أسطر الصفحة
        if all(norm(a) in where for a, _ in l): l.sort(key=lambda x: where[norm(x[0])][1])
    return res


def norm(t): return re.sub(r'[\s•ـ]+', '', t)


def main():
    idx = json.load(open(os.path.join(HERE, 'index.json'), encoding='utf-8'))
    have_p = os.path.join(HERE, 'fawaid.json')
    have = json.load(open(have_p, encoding='utf-8')) if os.path.exists(have_p) else {}
    keys = sorted(k for k in idx if k.endswith('_mokhtasar') and not k.startswith('arabic_'))
    if len(sys.argv) > 1: keys = [k for k in keys if k in sys.argv[1:]]
    todo = [k for k in keys if have.get(k) != idx[k].get('version') or not os.path.isdir(os.path.join(HERE, k, 'f'))]
    ref, where = {}, {}
    if os.path.exists('/tmp/quran.db'):
        for p, t in sqlite3.connect('/tmp/quran.db').execute('SELECT page, content FROM mokhtasar_fawaed ORDER BY rowid'):
            ref.setdefault(int(p), []).append(norm(t or '')); where.setdefault(norm(t or ''), (int(p), len(where)))
    ayat = [x[2] for x in META['surahs']]
    log = []
    def one(k):
        try: return k, fetch_key(k, ayat, where), None
        except Exception as e: return k, None, e
    with ThreadPoolExecutor(6) as ex:
        for k, res, err in ex.map(one, todo):
            if err: print('FAILED', k, err, flush=True); log.append(f'{k}: FAILED {err}'); continue
            if os.environ.get('FAWAID_DUMP'):
                os.makedirs(os.path.join(HERE, '_dbg'), exist_ok=True)
                json.dump({str(p): v for p, v in sorted(res.items())}, open(os.path.join(HERE, '_dbg', k + '.json'), 'w', encoding='utf-8'), ensure_ascii=False)
            bad = [p for p in sorted(set(res) | set(ref)) if len({norm(a) for a, _ in res.get(p, []) if a} ^ set(ref.get(p, []))) > 2] if ref else []
            if ref and len(bad) > 12:   # أكثر من 2% من 604
                print('MISMATCH', k, len(bad), bad[:20], flush=True); log.append(f'{k}: MISMATCH {len(bad)} pages {bad[:20]}'); continue
            d = os.path.join(HERE, k, 'f'); os.makedirs(d, exist_ok=True)
            for f in os.listdir(d): os.remove(os.path.join(d, f))
            for p, items in res.items():
                json.dump([t for _, t in items], open(os.path.join(d, f'{p}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            have[k] = idx[k].get('version')
            msg = f'{k} v{have[k]}: {len(res)} pages, {sum(len(v) for v in res.values())} items, ar-mismatch pages {bad[:12]}'
            print(msg, flush=True); log.append(msg)
    json.dump(have, open(have_p, 'w', encoding='utf-8'), ensure_ascii=False, indent=0, sort_keys=True)
    open(os.path.join(HERE, 'last_fawaid.txt'), 'w').write('\n'.join(log) + '\n')


if __name__ == '__main__':
    main()
