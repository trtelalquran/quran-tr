# -*- coding: utf-8 -*-
"""ترجمات معانٍ من Quran.com لا تقدمها QuranEnc (مثل الأوزبكية بالحروف اللاتينية)، بنفس شكل ملفات المستودع.

قرار المالك 2026-12-08: الأوزبكية الافتراضية لاتينية (ترجمة الشيخ محمد صادق محمد يوسف)، لأن ترجمات QuranEnc الأوزبكية كلها بالسيريلية.
التشغيل: python fetch_qurancom.py   (يُشغَّل شهريًا بعد fetch_quranenc.py في quranenc.yml)
- النص كما هو من Quran.com، إلا علامة ` التي يستعملها المصدر بدل الحرف ‘ (oʻ/gʻ) فتُكتب ‘.
- الحواشي: <sup foot_note="id">n</sup> تصير [n] كما في QuranEnc، ونص الحاشية «[n] …» من /foot_notes/<id> (تُحفظ في <key>/_fn.json فلا تُجلب ثانية).
- الإصدار تاريخ آخر تغيّر في النص (YYYY.MM.DD)، والتغيّر يُعرف ببصمة المحتوى (hash)؛ لا يُكتب شيء إلا إن اكتملت كل السور، وإن فشل الجلب يبقى المحفوظ.
"""
import hashlib, json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

API = 'https://api.quran.com/api/v4/'
HERE = os.path.dirname(os.path.abspath(__file__))
AYAT = [s[2] for s in json.load(open(os.path.join(HERE, 'meta.json'), encoding='utf-8'))['surahs']]
EXTRA = {
    'uzbek_sodik_latin': {
        'id': 55, 'language_iso_code': 'uz', 'direction': 'ltr',
        'title': 'Oʻzbekcha tarjima - Muhammad Sodiq Muhammad Yusuf (lotin)',
        'title_ar': 'الترجمة الأوزبكية (بالحروف اللاتينية) - محمد صادق محمد يوسف',
        'issuer': 'Translated by Shaykh Muhammad Sodiq Muhammad Yusuf. Source: Quran.com',
        'issuer_ar': 'ترجمها الشيخ محمد صادق محمد يوسف. المصدر: Quran.com',
        'src': 'https://quran.com', 'src_name': 'Quran.com',
    },
}


def get(path, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(API + path, headers={'User-Agent': 'Mozilla/5.0 (static-site sync)', 'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception:
            if i == tries - 1: raise
            time.sleep(3 * (i + 1))


SUP = re.compile(r'<sup foot_note="?(\d+)"?>\s*(\d+)\s*</sup>')
fix = lambda t: re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', t.replace('`', '‘'))).strip()


def fetch(key, cfg):
    fn_path = os.path.join(HERE, key, '_fn.json')
    fncache = json.load(open(fn_path, encoding='utf-8')) if os.path.exists(fn_path) else {}
    raw = []
    for s in range(1, 115):
        rows = get(f'quran/translations/{cfg["id"]}?chapter_number={s}')['translations']
        if len(rows) != AYAT[s - 1]:
            raise ValueError(f'{key} sura {s}: got {len(rows)} ayat, expected {AYAT[s - 1]}')
        raw.append([r['text'] for r in rows])
    need = sorted({i for su in raw for t in su for i, _ in SUP.findall(t)} - set(fncache))
    def one(i):
        return i, get(f'foot_notes/{i}')['foot_note']['text']
    with ThreadPoolExecutor(8) as ex:
        for i, tx in ex.map(one, need): fncache[i] = tx
    res = []
    for su in raw:
        out = []
        for t in su:
            notes = SUP.findall(t)
            tx = fix(SUP.sub(lambda m: '[' + m.group(2) + ']', t))
            fn = ' '.join('[' + n + '] ' + fix(fncache[i]) for i, n in notes)
            out.append([tx, fn] if fn else tx)
        res.append(out)
    return res, fncache


def dump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


def main():
    idx_path = os.path.join(HERE, 'index.json')
    idx = json.load(open(idx_path, encoding='utf-8'))
    log = []
    for key, cfg in EXTRA.items():
        try:
            data, fncache = fetch(key, cfg)
        except Exception as e:
            print('FAILED', key, e); log.append(f'{key}: failed ({e})'); continue
        h = hashlib.sha1(json.dumps(data, ensure_ascii=False).encode()).hexdigest()[:12]
        if idx.get(key, {}).get('hash') == h:
            print('unchanged', key); continue
        ver = time.strftime('%Y.%m.%d')
        for s, lst in enumerate(data, 1): dump(os.path.join(HERE, key, f'{s}.json'), lst)
        dump(os.path.join(HERE, key, '_fn.json'), fncache)
        idx[key] = {k: v for k, v in cfg.items() if k != 'id'} | {'version': ver, 'hash': h, 'last_update': int(time.time())}
        print('updated', key, ver, h); log.append(f'{key}: {ver} ({h})')
    dump(idx_path, idx)
    open(os.path.join(HERE, 'last_qurancom.txt'), 'w').write('\n'.join(log) + '\n')


if __name__ == '__main__':
    main()
