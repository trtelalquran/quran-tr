# -*- coding: utf-8 -*-
"""يجلب ترجمات معاني القرآن من QuranEnc.com (موسوعة القرآن الكريم) كما هي بلا أي تعديل، ويحفظ نسخة ثابتة في mushaf/tr/.

التشغيل (من GitHub Actions لأن الموقع محجوب عن بعض الشبكات):
  python mushaf/fetch_quranenc.py list   → mushaf/tr/catalog.json (كل الترجمات المتاحة وإصداراتها)
  python fetch_quranenc.py fill          → إكمال السور الناقصة (FILL) بلا جلب
  python mushaf/fetch_quranenc.py sync   → يجلب ما في mushaf/tr/select.json إن تغيّر إصداره، ويكتب mushaf/tr/index.json

الملفات: mushaf/tr/<key>/<1..114>.json = قائمة بعدد الآيات؛ كل عنصر نص الترجمة، أو [النص، الحواشي] إن وُجدت حواشٍ.
شروط QuranEnc: لا تعديل، ذكر المصدر ورقم الإصدار، والتحديث لآخر إصدار. لذلك لا يُحرَّر أي ملف هنا يدويًا.
"""
import json, os, sys, time, urllib.request
from fetch_qurancom import EXTRA      # ترجمات Quran.com (لا تُجلب من QuranEnc)

API = 'https://quranenc.com/api/v1/'
HERE = os.path.dirname(os.path.abspath(__file__))      # المستودع نفسه: يُنشر على https://trtel.vip/quran-tr/
AYAT = [s[2] for s in json.load(open(os.path.join(HERE, 'meta.json'), encoding='utf-8'))['surahs']]


def get(path, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(API + path, headers={'User-Agent': 'Mozilla/5.0 (static-site sync)', 'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:
            if i == tries - 1: raise
            time.sleep(3 * (i + 1))


def dump(path, obj, **kw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), **kw)


def catalog():
    out = []
    for t in get('translations/list/?localization=en')['translations']:
        out.append({k: t.get(k) for k in ('key', 'language_iso_code', 'direction', 'version', 'last_update', 'title', 'description')})
    try:
        nat = {t['key']: t.get('title') for t in get('translations/list/')['translations']}
    except Exception:
        nat = {}
    for t in out: t['title_ar'] = None
    try:
        ar = {t['key']: (t.get('title'), t.get('description')) for t in get('translations/list/?localization=ar')['translations']}
        for t in out: t['title_ar'], t['description_ar'] = ar.get(t['key'], (None, None))
    except Exception as e:
        print('ar titles failed', e)
    return out


PREFIX = {'russian': 'ru', 'italian': 'it', 'malay': 'ms', 'korean': 'ko', 'kazakh': 'kk', 'ukrainian': 'uk', 'bulgarian': 'bg', 'greek': 'el',
          'hebrew': 'he', 'nepali': 'ne', 'marathi': 'mr', 'georgian': 'ka', 'catalan': 'ca', 'belarusian': 'be', 'chichewa': 'ny', 'circassian': 'kbd',
          'dagbani': 'dag', 'dari': 'prs', 'iranun': 'ilp', 'kurmanji': 'kmr', 'luganda': 'lg', 'luhya': 'luy', 'malagasy': 'mg', 'shona': 'sn',
          'yaw': 'yao', 'zulu': 'zu', 'arabic': 'ar'}
RTL = {'ar', 'fa', 'ur', 'ps', 'ku', 'ug', 'prs', 'he', 'nqo'}


def site_cards(cat):
    """ترجمات تظهر في الصفحة الرئيسية لـQuranEnc ولا تسردها قائمة الـAPI (مثل ترجمات «المختصر» لمركز تفسير): تؤخذ بياناتها (العنوان، الجهة، الإصدار) من بطاقاتها."""
    import re, html as H
    def page(loc):
        req = urllib.request.Request('https://quranenc.com/' + loc, headers={'User-Agent': 'Mozilla/5.0'})
        return urllib.request.urlopen(req, timeout=90).read().decode('utf-8', 'replace')
    def cards(h):
        # منذ 2026-12 تأتي البطاقات في كتلة JSON داخل الصفحة (qe-data) بدل HTML
        m = re.search(r'<script[^>]*id="qe-data"[^>]*>(.*?)</script>', h, re.S)
        if not m: raise ValueError('qe-data not found: تغيّر تصميم الصفحة الرئيسية في QuranEnc')
        out = {}
        for g in json.loads(m.group(1))['homeIndex']['translations']:
            for c in g['items']:
                d = re.fullmatch(r'(\d\d)/(\d\d)/(\d{4})', c.get('date') or ''); v = (c.get('version') or '').lstrip('Vv')
                if d and v and c.get('title'):
                    out.setdefault(c['key'], {'version': v, 'date': f'{d.group(3)}-{d.group(2)}-{d.group(1)}', 'title': H.unescape(c['title']).strip(),
                                              'issuer': H.unescape(c.get('desc') or '').strip()})
        return out
    en, ar = cards(page('en')), {}
    try: ar = cards(page('ar'))
    except Exception as e: print('ar cards failed', e)
    pre = dict(PREFIX)
    for t in cat: pre.setdefault(t['key'].split('_')[0], t['language_iso_code'])
    by = {t['key']: t for t in cat}
    for k, c in en.items():
        a = ar.get(k, {})
        if k in by:
            by[k]['issuer'] = c['issuer']; by[k]['issuer_ar'] = a.get('issuer'); by[k]['site_version'] = c['version']; continue
        lang = pre.get(k.split('_')[0])
        if not lang: print('unknown language for', k); continue
        cat.append({'key': k, 'language_iso_code': lang, 'direction': 'rtl' if lang in RTL else 'ltr', 'version': c['version'], 'last_update': c['date'],
                    'title': c['title'], 'description': c['issuer'], 'issuer': c['issuer'], 'title_ar': a.get('title'), 'description_ar': a.get('issuer'),
                    'issuer_ar': a.get('issuer'), 'from_site': True})
    for t in cat:     # بطاقات السعدي المترجم عنوانها الإنجليزي مكتوب بالعربية في الموقع: يُكتب بصيغة «Persian Translation - As-Saadi's Tafsir» نفسها
        if t['key'].endswith('_saadi') and t['key'] != 'arabic_saadi' and re.search('[\u0600-\u06ff]', t.get('title') or ''):
            t['title'] = t['key'].split('_')[0].capitalize() + " Translation - As-Saadi's Tafsir"
    return cat


def saadi_parse(page, n, ar):
    """يحوّل صفحة سورة من تفسير السعدي في الموقع إلى قائمة بعدد آياتها n.
    العنصر نص تفسير الآية، أو رقم آية سابقة يشملها نفس التفسير (السعدي يفسر مجموعة آيات معًا أحيانًا). لا يُعدَّل النص."""
    import re, html as H
    def text(body):
        m = re.findall(r'<div class="saadi-text(-ar)?"[^>]*>(.*?)</div>', body, re.S)
        own = [x for c, x in m if (not c) or ar]      # في الترجمات: النص المترجم فقط (saadi-text)، وفي العربي لا يوجد غيره
        if not ar: own = [x for c, x in m if not c]
        t = '\n'.join(H.unescape(re.sub(r'<[^>]+>', '', x)) for x in own)
        return re.sub(r'[ \t\xa0]+', ' ', t).strip()
    out, last, intro = [None] * n, None, []
    for m in re.finditer(r'<article\s*(?:id="[^"]*")?\s*class="([^"]*)">(.*?)</article>', page, re.S):
        cls, body = m.group(1), m.group(2)
        if 'saadi-passage' in cls: continue           # نص الآيات المفسَّرة نفسه
        t = text(body)
        if not t or t.replace(' ', '') == '***' or re.sub(r'[ً-ٰٟ]', '', t).startswith('بسم الله الرحمن الرحيم') and len(t) < 60: continue
        lab = re.search(r'class="saadi-aya-label">\s*(.*?)\s*</span>', body, re.S)
        if not lab:                                    # مقدمة السورة أو تتمة للفقرة السابقة
            if last is None: intro.append(t)
            else: out[last - 1] += '\n' + t
            continue
        nums = [int(x) for x in re.findall(r'\d+', lab.group(1))]
        if not nums or not (1 <= nums[0] <= nums[-1] <= n): raise ValueError(f'bad label {lab.group(1)!r}')
        a, b = nums[0], nums[-1]
        if out[a - 1] is None: out[a - 1] = '\n'.join(intro + [t]) if intro and last is None else t
        else: out[a - 1] += '\n' + t
        for k in range(a + 1, b + 1):
            if out[k - 1] is None: out[k - 1] = a
        last = a
    if last is None: raise ValueError('no tafsir blocks')
    for k in range(1, n + 1):                          # آية بلا فقرة خاصة: يشملها تفسير أقرب آية قبلها (أو أول آية مفسَّرة بعدها)
        if out[k - 1] is None:
            p = next((j for j in range(k - 1, 0, -1) if isinstance(out[j - 1], str)), None) or next(j for j in range(k + 1, n + 1) if isinstance(out[j - 1], str))
            out[k - 1] = p
    return out


def fetch_saadi(key):
    """تفسير السعدي (العربي وترجماته) لا تقدمه واجهة QuranEnc البرمجية، فيُقرأ من صفحات الموقع نفسها."""
    res, ptr = [], 0
    for s in range(1, 115):
        for i in range(5):
            try:
                req = urllib.request.Request(f'https://quranenc.com/ar/browse/{key}/{s}', headers={'User-Agent': 'Mozilla/5.0 (static-site sync)'})
                page = urllib.request.urlopen(req, timeout=120).read().decode('utf-8'); break
            except Exception as e:
                if i == 4: raise
                time.sleep(3 * (i + 1))
        try: one = saadi_parse(page, AYAT[s - 1], key.startswith('arabic_'))
        except Exception as e: raise ValueError(f'{key} sura {s}: {e}')
        ptr += sum(isinstance(x, int) for x in one); res.append(one)
    print(key, 'ayat sharing an earlier block:', ptr, flush=True)
    return res


def fetch(key):
    """يرجع 114 قائمة بعد التحقق من اكتمال عدد الآيات؛ وإلا يرفع خطأ فلا يُكتب شيء ناقص."""
    if key.endswith('_saadi') and key != 'persian_saadi': return fetch_saadi(key)
    res = []
    for s in range(1, 115):
        rows = get(f'translation/sura/{key}/{s}')['result']
        by = {int(r['aya']): r for r in rows}
        if sorted(by) != list(range(1, AYAT[s - 1] + 1)):
            raise ValueError(f'{key} sura {s}: got {len(by)} ayat, expected {AYAT[s - 1]}')
        one = []
        for a in range(1, AYAT[s - 1] + 1):
            r = by[a]; tx, fn = r.get('translation') or '', r.get('footnotes') or ''
            one.append([tx, fn] if fn else tx)
        res.append(one)
    return res


# ترجمة معتمدة لم تكتمل في المصدر: السور الناقصة فيها تُؤخذ كاملة من ترجمة أخرى للغة نفسها باسم مترجمها (قرار المالك 2027-01-01).
# السورة التي فيها آية فارغة تُؤخذ كلها من البديلة فلا يختلط مترجمان في سورة، وحين تكتمل في المصدر تحل محل البديلة وحدها.
FILL = {'korean_rwwad': 'korean_hamid'}
FILL_NAME = {'korean_hamid': ('Hamid Choi', 'حامد تشوي')}


def fill(idx, fetched):
    """fetched: ما جُلب الآن بنصه الأصلي. يكتب السور الناقصة ويسجلها في الفهرس: fill = {from, surahs, title, title_ar} (العنوان الأصلي)،
    ويذكر المترجم الثاني في title نفسه، فيظهر الاسمان في كل موقع وتطبيق لا يقرأ fill."""
    read = lambda k, s: json.load(open(os.path.join(HERE, k, f'{s}.json'), encoding='utf-8'))
    empty = lambda l: any(not (x[0] if isinstance(x, list) else x).strip() for x in l if not isinstance(x, int))
    for key, other in FILL.items():
        if key not in idx or other not in idx: continue
        m = idx[key]; old = m.pop('fill', None)
        if old: m['title'], m['title_ar'] = old['title'], old['title_ar']
        was = set(old['surahs']) if old and key not in fetched else set()      # لم يُجلب الأصل: ما أُكمل سابقًا يُحدَّث من البديلة
        todo = [s for s in range(1, 115) if s in was or empty(read(key, s))]
        done = []
        for s in todo:
            lst = read(other, s)
            if len(lst) != AYAT[s - 1] or empty(lst): print('fill skipped', key, s); continue
            dump(os.path.join(HERE, key, f'{s}.json'), lst); done.append(s)
        print('fill', key, 'from', other, done)
        if not done: continue
        m['fill'] = {'from': other, 'surahs': done, 'title': m['title'], 'title_ar': m.get('title_ar')}
        runs = []
        for s in done:
            if runs and runs[-1][1] == s - 1: runs[-1][1] = s
            else: runs.append([s, s])
        rng = ', '.join(f'{a}-{b}' if a != b else str(a) for a, b in runs); en, ar = FILL_NAME[other]
        m['title'] += f' ({rng}: {en})'
        if m.get('title_ar'): m['title_ar'] += f' (السور {rng}: {ar})'


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'sync'
    if mode == 'fill':      # الإكمال وحده بلا جلب
        p = os.path.join(HERE, 'index.json'); idx = json.load(open(p, encoding='utf-8')); fill(idx, set()); dump(p, idx); return
    cat = catalog()
    try: cat = site_cards(cat)
    except Exception as e: print('site cards failed', e)
    dump(os.path.join(HERE, 'catalog.json'), cat, indent=None)
    print(len(cat), 'translations in catalog;', len({t['language_iso_code'] for t in cat}), 'languages')
    try:   # أسماء السور الرسمية بكل لغة متاحة
        names = {}
        for loc in get('translations/sowar_locales')['locales']:
            try:
                d = get('translations/sowar_names?iso_code=' + loc)
                names[loc] = [d[str(i)] for i in range(1, 115)]
            except Exception as e:
                print('sowar', loc, e)
        if names: dump(os.path.join(HERE, 'sowar.json'), names)
        print(len(names), 'sowar locales')
    except Exception as e:
        print('sowar names failed', e)
    if mode == 'list': return
    sel = json.load(open(os.path.join(HERE, 'select.json'), encoding='utf-8'))      # {lang: {"tr": key, "tf": key}}
    idx_path = os.path.join(HERE, 'index.json')
    old = json.load(open(idx_path, encoding='utf-8')) if os.path.exists(idx_path) else {}
    by_key = {t['key']: t for t in cat}
    new, changed, failed = {}, [], []
    from concurrent.futures import ThreadPoolExecutor
    todo = []
    for key in sorted({k for v in sel.values() for x in v.values() for k in (x if isinstance(x, list) else [x]) if k}):
        if key in EXTRA:      # من مصدر آخر (fetch_qurancom.py): يبقى مدخله كما هو
            if key in old: new[key] = old[key]
            continue
        t = by_key.get(key)
        if not t:
            print('MISSING in catalog:', key); failed.append(key)
            if key in old: new[key] = old[key]
            continue
        have = old.get(key)
        if have and have.get('version') == t['version'] and os.path.exists(os.path.join(HERE, key, '114.json')):
            new[key] = have; continue
        todo.append(key)
    def one(key):
        try: return key, fetch(key), None
        except Exception as e: return key, None, e
    with ThreadPoolExecutor(6) as ex:
        for key, data, err in ex.map(one, todo):
            t = by_key[key]
            if err:
                print('FAILED', key, err); failed.append(key)
                if key in old: new[key] = old[key]
                continue
            for s, lst in enumerate(data, 1): dump(os.path.join(HERE, key, f'{s}.json'), lst)
            new[key] = {k: t.get(k) for k in ('language_iso_code', 'direction', 'version', 'last_update', 'title', 'title_ar', 'issuer', 'issuer_ar') if t.get(k) is not None}
            changed.append(key); print('updated', key, t['version'], flush=True)
    fill(new, set(changed))
    dump(idx_path, new, indent=None)
    print('changed:', len(changed), 'failed:', len(failed))
    open(os.path.join(HERE, 'last_sync.txt'), 'w').write('changed: ' + ', '.join(changed) + '\nfailed: ' + ', '.join(failed) + '\n')


if __name__ == '__main__':
    main()
