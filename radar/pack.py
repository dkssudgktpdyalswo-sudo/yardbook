#!/usr/bin/env python3
"""신상 레이더 리포트 파일 만들기 (월요일 예약 작업이 씀).

리포트는 공개 저장소(yardbook)에 올라가니까 AES-GCM으로 잠가서 올린다.
키는 백야 앱 설정에만 있고, 앱이 탭을 열 때 받아서 푼다.

  python3 radar/pack.py show --file radar/<id>.json --key <키>
      → 지난 리포트(가장 최근 주)를 JSON으로 출력 (없으면 {})
  python3 radar/pack.py add --file radar/<id>.json --key <키> --report new.json
      → 이번 주 리포트를 맨 앞에 넣고(같은 주가 있으면 바꿈) 최근 12주만 남겨 다시 잠금

필요: pip install cryptography
"""
import re
import argparse, base64, json, os, sys, datetime

KEEP = 12


def b64d(s):
    s = s.strip()
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def b64e(b):
    return base64.b64encode(b).decode()


def aes():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        return AESGCM
    except ImportError:
        sys.exit('cryptography가 없습니다: pip install cryptography')


def load(path, key):
    if not os.path.exists(path):
        return []
    env = json.load(open(path, encoding='utf-8'))
    if env.get('v') != 1 or env.get('alg') != 'A256GCM':
        sys.exit('모르는 파일 형식입니다')
    pt = aes()(key).decrypt(base64.b64decode(env['iv']), base64.b64decode(env['ct']), b'yardbook-radar-v1')
    data = json.loads(pt.decode('utf-8'))
    return data.get('reports', [])


def save(path, key, reports):
    iv = os.urandom(12)
    pt = json.dumps({'reports': reports}, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    ct = aes()(key).encrypt(iv, pt, b'yardbook-radar-v1')
    env = {'v': 1, 'alg': 'A256GCM', 'iv': b64e(iv), 'ct': b64e(ct), 'at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(env, f, separators=(',', ':'))
        f.write('\n')


def hs(v):
    v = str(v or '').strip()[:500]
    return v if v.startswith('https://') else ''


def cint(v):
    try:
        return int(str(v).replace(',', '')) if v not in (None, '') else None
    except ValueError:
        return None


def s(v, n=400):
    return str(v or '').strip()[:n]


def evt(e):  # 흐름 근거 (왜 뜰까)
    if not isinstance(e, dict): return {}
    o = {'sum': s(e.get('sum'), 120), 'where': s(e.get('where'), 60), 'tags': [s(x, 30) for x in (e.get('tags') or [])[:8] if s(x, 30)], 'num': s(e.get('num'), 60), 'numS': s(e.get('numS'), 120), 'why': s(e.get('why'), 160), 'miss': s(e.get('miss'), 120)}
    c = cint(e.get('conf'))
    if c in (1, 2, 3): o['conf'] = c
    return {k: v for k, v in o.items() if v not in ('', [], None)}


def evi(e):  # 품번 근거 (왜 이 품번?)
    if not isinstance(e, dict): return {}
    o = {'sum': s(e.get('sum'), 120), 'trend': s(e.get('trend'), 120), 'sales': s(e.get('sales'), 60), 'salesS': s(e.get('salesS'), 120), 'priceS': s(e.get('priceS'), 120), 'season': s(e.get('season'), 20), 'warn': s(e.get('warn'), 120), 'checked': s(e.get('checked'), 80)}
    if e.get('salesOk') is False: o['salesOk'] = False
    return {k: v for k, v in o.items() if v not in ('', [], None)}


def clean(r):
    """앱이 읽는 모양으로 다듬기 (모르는 칸은 버림)."""
    s = lambda v, n=400: str(v or '').strip()[:n]
    if not s(r.get('date'), 10):
        sys.exit('date(YYYY-MM-DD)가 없습니다')
    out = {
        'date': s(r.get('date'), 10),
        'week': s(r.get('week'), 40),
        'summary': s(r.get('summary'), 300),
        'trends': [], 'items': [],
        'agency': s(r.get('agency'), 4000),
        'note': s(r.get('note'), 300),
    }
    for t in (r.get('trends') or [])[:14]:
        if not s(t.get('title'), 80):
            continue
        rv = t.get('reviews')
        try:
            rv = int(str(rv).replace(',', '')) if rv not in (None, '') else None
        except ValueError:
            rv = None
        prods = []
        for pd in (t.get('products') or [])[:4]:
            if not isinstance(pd, dict) or not s(pd.get('name'), 80):
                continue
            pr = pd.get('reviews')
            try:
                pr = int(str(pr).replace(',', '')) if pr not in (None, '') else None
            except ValueError:
                pr = None
            pu, pi = s(pd.get('url'), 500), s(pd.get('img'), 500)
            prods.append({'name': s(pd.get('name'), 80), 'shop': s(pd.get('shop'), 30), 'reviews': pr, 'url': pu if pu.startswith('https://') else '', 'img': pi if pi.startswith('https://') else ''})
        out['trends'].append({'title': s(t.get('title'), 80), 'reviews': rv, 'evidence': s(t.get('evidence'), 300), 'baekya': s(t.get('baekya'), 300), 'new': bool(t.get('new')), 'src': s(t.get('src'), 20), 'seg': s(t.get('seg'), 10), 'stage': s(t.get('stage'), 10), 'sig': s(t.get('sig'), 20), 'metric': s(t.get('metric'), 40), 'colors': [{'name': s(c.get('name'), 16), 'hex': s(c.get('hex'), 7) if re.fullmatch(r'#[0-9A-Fa-f]{6}', s(c.get('hex'), 7)) else '', 'why': s(c.get('why'), 50)} for c in (t.get('colors') or [])[:6] if isinstance(c, dict) and s(c.get('name'), 16)], 'trendline': [round(float(x), 2) for x in (t.get('trendline') or [])[:16] if isinstance(x, (int, float))], 'products': prods, 'ev': evt(t.get('ev'))})
    for it in (r.get('items') or [])[:120]:
        if not s(it.get('code'), 60):
            continue
        url = s(it.get('url'), 500)
        if url and not url.startswith('https://'):
            url = ''
        img = s(it.get('img'), 500)
        try:
            pr = int(it.get('prio') or 0)
        except (TypeError, ValueError):
            pr = 0
        out['items'].append({'kind': s(it.get('kind'), 20), 'code': s(it.get('code'), 60), 'shop': s(it.get('shop'), 80), 'addr': s(it.get('addr'), 80), 'url': url, 'desc': s(it.get('desc'), 200),
                             'stat': s(it.get('stat'), 120), 'price': s(it.get('price'), 40), 'why': s(it.get('why'), 200), 'prio': pr if pr in (1, 2, 3) else 0, 'pick': bool(it.get('pick')),
                             'for': s(it.get('for'), 80), 'colors': cint(it.get('colors')), 'spot': bool(it.get('spot')), 'img': img if img.startswith('https://') else '',
                             'mix': s(it.get('mix'), 80), 'same': s(it.get('same'), 120), 'part': s(it.get('part'), 8), 'mat': s(it.get('mat'), 10), 'pat': s(it.get('pat'), 10), 'ev': evi(it.get('ev')),
                             'wear': [{'img': hs(w.get('img')), 'url': hs(w.get('url')), 'note': s(w.get('note'), 60)} for w in (it.get('wear') or [])[:4] if isinstance(w, dict) and hs(w.get('img'))],
                             'like': [{'name': s(x.get('name'), 80), 'shop': s(x.get('shop'), 40), 'mix': s(x.get('mix'), 80), 'reviews': cint(x.get('reviews')), 'url': hs(x.get('url')), 'img': hs(x.get('img'))} for x in (it.get('like') or [])[:3] if isinstance(x, dict) and s(x.get('name'), 80)],
                             'alts': [{'shop': s(a.get('shop'), 80), 'price': s(a.get('price'), 40), 'url': s(a.get('url'), 500) if s(a.get('url'), 500).startswith('https://') else ''} for a in (it.get('alts') or [])[:4] if isinstance(a, dict) and s(a.get('shop'), 80)]})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['show', 'add'])
    ap.add_argument('--file', required=True)
    ap.add_argument('--key', required=True)
    ap.add_argument('--report')
    a = ap.parse_args()
    key = b64d(a.key)
    if len(key) != 32:
        sys.exit('키 길이가 맞지 않습니다')
    reports = load(a.file, key)
    if a.cmd == 'show':
        print(json.dumps(reports[0] if reports else {}, ensure_ascii=False, indent=1))
        return
    if not a.report:
        sys.exit('--report가 필요합니다')
    new = clean(json.load(open(a.report, encoding='utf-8')))
    reports = [new] + [r for r in reports if r.get('date') != new['date']]
    reports.sort(key=lambda r: r.get('date', ''), reverse=True)
    save(a.file, key, reports[:KEEP])
    print(f"저장: {a.file} · {new['date']} · 흐름 {len(new['trends'])} · 품번 {len(new['items'])} · 보관 {min(len(reports), KEEP)}주")


if __name__ == '__main__':
    main()
