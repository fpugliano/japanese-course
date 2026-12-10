"""Build the private "Paul Noble pack" from your own copies of the review booklets.

    private/.venv/bin/python tools/build-audiobook-pack.py           build pack + record missing clips
    private/.venv/bin/python tools/build-audiobook-pack.py --check   parse + report, no audio, no pack

Reads bk_hcuk_005374.pdf (Part 1) and bk_hcuk_005375.pdf (Next Steps) from the
Japanese folder and writes private/paul-noble-pack.json. Import that file in the app
(Course → Audiobook → Import). The booklets are © HarperCollins: the pack, the PDFs and
the private/ folder are gitignored and must never be committed or uploaded.

Setup (once):
    python3 -m venv private/.venv && private/.venv/bin/pip install pymupdf pykakasi certifi
"""
import base64, hashlib, json, os, re, sys, time, urllib.request, urllib.error
from datetime import date

import pymupdf, pykakasi, ssl, certifi
SSL = ssl.create_default_context(cafile=certifi.where())

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRIV = os.path.join(ROOT, 'private')
CACHE = os.path.join(PRIV, 'audio-cache')
OUT = os.path.join(PRIV, 'paul-noble-pack.json')
VOICE_YOU = os.environ.get('VOICE_YOU', 'ja-JP-Chirp3-HD-Iapetus')
VOICE_THEY = os.environ.get('VOICE_THEY', 'ja-JP-Chirp3-HD-Leda')
CHECK = '--check' in sys.argv

BOOKS = [
    dict(book=1, title='Part 1', pdf='bk_hcuk_005374.pdf', pages=(10, 44), tracks=(45, 50), numbers_from=42),
    dict(book=2, title='Next Steps', pdf='bk_hcuk_005375.pdf', pages=(7, 40), tracks=(41, 44), numbers_from=38),
]

# Track where each word or form first comes up in the audio. A sentence belongs to the
# latest track among its words, so it only appears once you've heard everything in it.
TRACK_OF = {
    1: dict(
        ikimashita=2, tōkyō=2, kyōto=2, ni=2, to=2, o=3, resutoran=2, resutroan=2, paul=2,
        tabemashita=3, sushi=3, rāmen=3, katsu=4, karē=4, de=5, depāto=6, depato=6, kazoku=7,
        ka=8, **{'go-kazoku': 8}, ikimasu=10, kyō=10, ashita=10, tabemasu=11,
        nomimasu=12, nomimashita=12, biiru=12, bā=12, gogo=13, shimasu=14, shimashita=14, basukettobōru=14,
        tabemasen=16, nomimasen=16, ikimasen=16, aisu=16, chokorēto=16, hoteru=17, tenisu=18, shimasen=18,
        onegai=21, ongegai=21, menyū=21, dezāto=21, shōyu=22, hitotsu=22, sumimasen=23, hai=23, dōzo=24,
        **{'o-kaikē': 25}, irasshaimase=26, tabetaidesu=33, shitaidesu=33, nomitaidesu=34, jūsu=35,
        ikitai=35, ikitaidesu=35, kara=36, raisu=36, kōen=38, yoyaku=39, no=39, intānetto=41,
        **{'chekku-in': 47, 'konʼnichiwa': 47, 'o-namae': 48}, pasupōto=48, noble=48, desu=49, arigatō=49, gozaimasu=49,
        kinō=54, kaimasu=62, kaimashita=62, kaitaidesu=62, hon=62, kaimasen=63, yomimasu=64, yomimashita=64,
        yomimasen=64, yomitaidesu=64, manga=64, genki=65, **{'o-genki': 65}, onaka=66, peko=66, pekopeko=66,
        deshita=68, shigoto=72, ban=72, asa=73, konbini=74, nani=81, asagohan=82, hirugohan=83, bangohan=82,
        wa=85, yasai=86, futatsu=87, kōhī=87, mo=91, watashi=91, san=94, suzuki=94, tanaka=94, uchi=97,
        tsukimasu=104, tsukimashita=104, tsukimasen=104, nihon=104, arimasu=105, ga=105, imasu=106,
        tomodachi=106, **{'nihon-jin': 107}, tabete=109, shite=109, yonde=110, nonde=110, mēru=110,
        eki=111, **{'tōkyō-eki': 111, 'kyōto-eki': 111}, kesa=112, mimasu=118, mimashita=118, mimasen=118,
        mitaidesu=118, terebi=118, sumō=118, konban=119, mite=120,
    ),
    2: dict(
        arimasu=1, uchi=1, tabemasu=4, mimasu=5, nomimasu=6, yomimasu=9, shimasu=10, shite=10, ikimasu=2, ikitaidesu=2, arimasen=3, armiasen=3, arimsaen=3, kaimasu=3, hon=3,
        demo=3, **{'o-kane': 3}, koto=4, tabeta=4, tabete=4, mita=5, mite=5, anime=5, nonda=6, nonde=6,
        sake=6, **{'o-sake': 6}, itta=7, itte=7, yonda=9, manga=9, **{'nihon-go': 9, 'nihon-jin': 9},
        shita=10, yoyaku=10, gorufu=10, kinō=11, ban=11, sashimi=11, kesa=12, gogo=12, tenisu=12, koko=13,
        irasshaimase=15, sumimasen=15, **{'konʼnichiwa': 15}, onegai=15, depāto=15, nani=16, watashi=17,
        hitotsu=17, futatsu=17, densha=19, basu=19, takushii=19, kimasu=20, kimashita=20, ii=23, oishii=23,
        gyōza=25, gyōuza=25, miso=25, kaimono=26, intānetto=26, yo=27, hō=28, **{'asa-gohan': 28},
        rainen=30, tsukimashita=32, made=33, ueno=34, kōen=34, ikura=36, en=36, hyaku=36, sen=36, yon=36, kyū=36,
        otsuri=37, kirē=34, hokkaidō=39, kyonen=40, sō=41, ikimashō=44, tabemashō=44, nomimashō=44,
        shimashō=44, mimashō=44, **{'fuji-san': 44, 'miso-shiru': 44}, so=44, kaitai=46, kaitaidesu=46,
        konsāto=47, doko=48, ne=49, wakarimasu=51, wakarimasen=51, shibuya=52, kētai=52, tonkotsu=55,
        iie=61, ikemasu=64, yomemasu=64, nomemasu=64, nomemasen=64, kakimasu=65, mēru=65, kakemasen=66,
        yomemasen=66, hanashimasu=67, hanashimasen=67, hanasemasu=68, hanasemasen=68, ēgo=68, kakemasu=69,
        kaemasu=70, kaemasen=70, asoko=70, eki=71, kippu=76, smith=85, harumi=67,
    ),
}
NUMBER_TRACK = {1: dict(hitotsu=22, futatsu=87), 2: {}}

# People's names the voice should read in Japanese
NAMES = {'Paul': 'ポール', 'Smith': 'スミス', 'Harumi': 'はるみ'}
# Readings the kanji converter gets wrong
READINGS = {'お腹': 'おなか', 'お金': 'おかね', '日本人': 'にほんじん', '日本': 'にほん', '四百': 'よんひゃく', 'ご飯': 'ごはん'}

def spans(page):
    out = []
    for b in page.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                if s['text'].strip():
                    out.append(dict(x=s['bbox'][0], y=s['bbox'][1], f=s['font'], sz=round(s['size'], 1), t=s['text']))
    return out

isJP = lambda s: s['f'].startswith('HiraKaku')
isRom = lambda s: s['f'].startswith('Lucida')

def join_lines(ss):
    lines = []
    for s in sorted(ss, key=lambda s: s['y']):
        if lines and abs(s['y'] - lines[-1][0]['y']) <= 3: lines[-1].append(s)
        else: lines.append([s])
    txt = ' '.join(''.join(s['t'] for s in sorted(l, key=lambda s: s['x'])) for l in lines)
    return re.sub(r'\s+', ' ', txt).strip()

def parse_page(page):
    ss = [s for s in spans(page) if 35 < s['y'] < 490]
    heads = [s for s in ss if s['sz'] >= 9.9 and 'Bold' in s['f']]
    body = [s for s in ss if s not in heads]
    jp = sorted((s for s in body if isJP(s)), key=lambda s: s['y'])
    if not jp: return heads, []
    jx = min(s['x'] for s in jp)
    groups = []
    for s in jp:
        if groups and s['y'] - groups[-1][-1]['y'] < 12 and not any(
                isRom(o) and groups[-1][-1]['y'] + 3 < o['y'] < s['y'] - 3 for o in body):
            groups[-1].append(s)
        else:
            groups.append([s])
    left = [s for s in body if s['x'] < jx - 4 and not isJP(s)]
    items = []
    for gi, g in enumerate(groups):
        y0 = g[0]['y']; y1 = groups[gi + 1][0]['y'] - 3 if gi + 1 < len(groups) else 999
        cont = []
        for y in sorted({round(s['y']) for s in left if y0 - 4 <= s['y'] < y1}):
            if (not cont and abs(y - y0) <= 4) or (cont and y - cont[-1] <= 12): cont.append(y)
            elif cont: break
        en, label = [], None
        for s in left:
            if any(abs(s['y'] - y) <= 1.5 for y in cont):
                # Speaker labels in scenarios: SemiBold, or Bold next to English set in the Normal weight
                if 'SemiBold' in s['f'] or (s['x'] < jx - 100 and any(o['x'] > s['x'] + 40 and abs(o['y'] - s['y']) < 2 and 'Normal' in o['f'] for o in left)):
                    if abs(s['y'] - y0) <= 4: label = (label or '') + s['t']
                    continue
                en.append(s)
        rom, ly = [], g[-1]['y']
        for s in sorted((s for s in body if isRom(s) and s['x'] >= jx - 4 and ly < s['y'] < y1), key=lambda s: s['y']):
            if s['y'] - ly <= 13: rom.append(s); ly = max(ly, s['y'])
            else: break
        items.append(dict(y=y0, en=join_lines(en), jp=join_lines(g).replace(' ', ''), rom=join_lines(rom),
                          who=(label or '').strip() or None, used={id(s) for s in en + g + rom}))
    used = set().union(*(i['used'] for i in items))
    extra = sorted((s for s in body if id(s) not in used and 'SemiBold' not in s['f']
                    and not (s['sz'] <= 7.6 and re.fullmatch(r'\d+', s['t'].strip()))), key=lambda s: (s['y'], s['x']))
    paras = []
    for s in extra:
        if paras and s['y'] - paras[-1][-1]['y'] < 14: paras[-1].append(s)
        else: paras.append([s])
    for p in paras:
        txt = join_lines(p)
        if not txt or re.fullmatch(r'[\d\s]+', txt): continue
        if all('Bold' in s['f'] for s in p) and len(txt.split()) <= 3: continue
        after = [i for i in items if i['y'] > p[0]['y']]
        before = [i for i in items if i['y'] < p[0]['y']]
        if txt.startswith('NOTE!') or not after:
            (before[-1] if before else after[0]).setdefault('notes' if before else 'ctx', []).append(re.sub(r'^NOTE!\s*', '', txt))
        else:
            after[0].setdefault('ctx', []).append(txt)
    for i in items: i.pop('used'); i.pop('y')
    return [(h['sz'], h['t'].strip()) for h in sorted(heads, key=lambda h: h['y'])], items

def parse_tracks(doc, first, last):
    res = []
    for pn in range(first, last + 1):
        rows = {}
        for s in spans(doc[pn - 1]):
            if 35 < s['y'] < 495 and s['sz'] < 10: rows.setdefault(round(s['y']), []).append(s)
        cur = None
        for y in sorted(rows):
            r = sorted(rows[y], key=lambda s: s['x'])
            head = r[0]['t'].strip()
            if re.fullmatch(r'\d+', head):
                cur = dict(n=int(head), topic=' '.join(s['t'].strip() for s in r[1:])); res.append(cur)
            elif cur and head not in ('Track', 'Topic'):
                cur['topic'] = (cur['topic'] + ' ' + ' '.join(s['t'].strip() for s in r)).strip()
    seen, out = set(), []
    for t in res:
        t['topic'] = re.sub(r'\s+', ' ', t['topic']).strip()
        if t['n'] not in seen: seen.add(t['n']); out.append(t)
    return out

kks = pykakasi.kakasi()
def to_kana(jp):
    s = jp
    for en, ja in NAMES.items(): s = s.replace(en, ja)
    for k, v in READINGS.items(): s = s.replace(k, v)
    out = []
    for t in kks.convert(s):
        out.append(t['hira'] if re.search(r'[一-鿿々]', t['orig']) else t['orig'])
    return ''.join(out)

def say_text(jp):
    for en, ja in NAMES.items(): jp = jp.replace(en, ja)
    return jp

def track_for(book, rom):
    words = re.findall(r'[a-zāīūēōʼ\-]+', rom.lower())
    return max([TRACK_OF[book].get(w, 0) for w in words] or [0])

def build_book(cfg):
    doc = pymupdf.open(os.path.join(ROOT, cfg['pdf']))
    tracks = parse_tracks(doc, *cfg['tracks'])
    last_track = max(t['n'] for t in tracks)
    raw, section, sub = [], '', ''
    for pn in range(cfg['pages'][0], cfg['pages'][1] + 1):
        heads, items = parse_page(doc[pn - 1])
        big = [h for sz, h in heads if sz >= 15]
        small = [h for sz, h in heads if sz < 15]
        if big: section, sub = ' '.join(big), ''
        if small: sub = ' '.join(small)
        for it in items:
            it.update(page=pn, section=section, sub=sub)
            raw.append(it)
    # Sentences that run over a page break
    merged = []
    for it in raw:
        if merged and not merged[-1]['rom'] and it['page'] == merged[-1]['page'] + 1 < cfg['numbers_from']:
            prev = merged[-1]
            prev['en'] = prev['en'] + ' ' + it['en']; prev['jp'] += it['jp']; prev['rom'] = it['rom']
            prev.setdefault('notes', []).extend(it.get('notes', []))
            continue
        merged.append(it)
    out = []
    for it in merged:
        en, rom = it['en'], it['rom']
        is_num = it['page'] >= cfg['numbers_from']
        if is_num:
            m = re.match(r'^\s*([\d,]+)?\s*([a-zāīūēō\- ]*?)\s*/\s*([\d,]+)?\s*$', en)
            if not m: continue
            num = m.group(1) or m.group(3) or ''
            word = m.group(2).strip()
            en, rom = num, word or rom
            track = NUMBER_TRACK[cfg['book']].get(word, last_track - 1 if cfg['book'] == 1 else 36)
        else:
            en = re.sub(r'(?<=[a-z.?!])\d$', '', en.strip())      # footnote markers
            track = track_for(cfg['book'], rom)
        if not it['jp']: continue
        who = it.get('who')
        role = 'they' if who and who not in ('Traveller', 'You') else 'you'
        x = dict(en=en, jp=it['jp'], kana=to_kana(it['jp']), rom=rom.strip(), say=say_text(it['jp']), role=role,
                 track=max(track, 1), page=it['page'], section=it['section'], sub=it['sub'])
        if who: x['who'] = who
        if it.get('notes'): x['notes'] = it['notes']
        if it.get('ctx'): x['ctx'] = it['ctx']
        out.append(x)
    return dict(book=cfg['book'], title=cfg['title'], tracks=tracks, items=out)

# ── kana ↔ romaji sanity check (catches misread kanji) ──
def roughly(s):
    s = s.lower()
    s = re.sub(r'[^a-zāīūēō]', '', s)
    for a, b in [('ā', 'a'), ('ī', 'i'), ('ū', 'u'), ('ē', 'e'), ('ō', 'o'), ('ou', 'o'), ('oo', 'o'), ('uu', 'u'), ('aa', 'a'), ('ii', 'i'), ('ei', 'e'), ('ee', 'e')]:
        s = s.replace(a, b)
    return s.replace('wa', 'ha')

def kana_romaji(kana):
    return ''.join(t['hepburn'] for t in kks.convert(kana))

def sha(voice, text): return hashlib.sha1((voice + '\n' + text).encode()).hexdigest()[:12]

def synth(text, voice, key):
    body = json.dumps(dict(input=dict(text=text), voice=dict(languageCode='ja-JP', name=voice), audioConfig=dict(audioEncoding='MP3'))).encode()
    for attempt in range(1, 7):
        req = urllib.request.Request(f'https://texttospeech.googleapis.com/v1/text:synthesize?key={key}', body, {'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=60, context=SSL) as r: return base64.b64decode(json.load(r)['audioContent'])
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 6: raise RuntimeError(f'{e.code} {e.read()[:200]!r}')
            time.sleep(15 * attempt)

def main():
    books = [build_book(c) for c in BOOKS]
    import difflib
    flagged = 0
    for b in books:
        print(f"{b['title']}: {len(b['items'])} items, {len(b['tracks'])} tracks")
        for it in b['items']:
            if it['en'].isdigit() or ',' in it['en'] and it['en'].replace(',', '').isdigit(): continue
            r = difflib.SequenceMatcher(None, roughly(kana_romaji(it['kana'])), roughly(it['rom'])).ratio()
            if r < float(os.environ.get('KANA_CHECK', 0.85)):
                flagged += 1
                print(f"  check p{it['page']}: {it['kana']} | {it['rom']} ({r:.2f})")
    print(f'{flagged} kana readings to check')
    if CHECK: return
    key = os.environ.get('GOOGLE_TTS_KEY') or open(os.path.expanduser('~/.oroboro-tts-key')).read().strip()
    os.makedirs(CACHE, exist_ok=True)
    audio, todo = {}, []
    for b in books:
        for it in b['items']:
            # Women's lines in Leda's voice, everyone else (including you) in Iapetus's
            voice = VOICE_THEY if re.match(r'(Mrs|Ms|Miss|Waitress|Receptionist|Acquaintance|Passerby 2)\b', it.get('who') or '') else VOICE_YOU
            f = os.path.join(CACHE, sha(voice, it['say']) + '.mp3')
            if it['say'] not in audio: audio[it['say']] = f
            if not os.path.exists(f) and (voice, it['say'], f) not in todo: todo.append((voice, it['say'], f))
    print(f'{len(audio)} clips, {len(todo)} to record ({sum(len(t[1]) for t in todo)} characters)')
    for n, (voice, text, f) in enumerate(todo, 1):
        try:
            data = synth(text, voice, key)
            open(f, 'wb').write(data)
        except Exception as e:
            print('  ✗', text, e)
            if 'CERTIFICATE' in str(e) or '403' in str(e) or '400' in str(e): sys.exit('Stopping: fix the error above and run again.')
        if n % 25 == 0: print(f'  {n} / {len(todo)}')
    clips = {t: base64.b64encode(open(f, 'rb').read()).decode() for t, f in audio.items() if os.path.exists(f)}
    pack = dict(kind='paul-noble-pack', v=1, built=date.today().isoformat(), books=books, audio=clips)
    with open(OUT, 'w') as fh: json.dump(pack, fh, ensure_ascii=False, separators=(',', ':'))
    print(f'Wrote {OUT} ({os.path.getsize(OUT) / 1e6:.1f} MB, {len(clips)} clips)')

if __name__ == '__main__':
    main()
