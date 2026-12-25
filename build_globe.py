# SUBWAY PULSE — globe edition. TouchDesigner network builder.
# Textport:  SP_DIR='/Users/<you>/Desktop/2026-2/SubwayPulse'; exec(open(SP_DIR+'/build_globe.py', encoding='utf-8').read())
# Builds /project1/subway_pulse (replacing the old one) and writes build_log.txt.
#
# Interaction (view the CONTAINER: press F1, or op('/project1/subway_pulse').openViewer()):
#   globe scene : drag = rotate, click a pin = select / deselect (max 4), ENTER = show maps
#   both scenes : LOCAL / UTC toggle, time slider (drag), play/pause button
#   map scene   : GLOBE button (top centre) = back to the globe

import os, traceback

HERE = globals().get('SP_DIR') or os.path.expanduser('~/Desktop/2026-2/SubwayPulse')
LOG = []


def log(*a):
    LOG.append(' '.join(str(x) for x in a))


def safe(fn, label):
    try:
        return fn()
    except Exception:
        log('ERROR in', label, traceback.format_exc())


def setp(o, **kw):
    for k, v in kw.items():
        try:
            setattr(o.par, k, v)
        except Exception as e:
            log('  par fail', o.path, k, v, repr(e))


RW, RH = 1280, 720
S = RW / 1920.0

CORE = r'''
# ---------------------------------------------------------------- core: data, state machine, layout, input
import numpy as np, csv, os, math

_c = {}
st = {'frame': -1, 'last': None, 'T': 7.0, 'blend': 0.0, 'scene': 0.0, 'scene_target': 0.0,
      'sel': [], 'rot': 2.2, 'tilt': 0.35, 'spin': 0.05, 'drag': None, 'pressed': False, 'press_uv': None,
      'slider_drag': False, 'idle': 0.0, 'hover': -1, 'slot_xf': {}}
SCENE_W, SCENE_H = 1920.0, 1080.0


def P():
    return parent().par


def ddir():
    return P().Datadir.eval()


def _rows(name):
    with open(os.path.join(ddir(), name), encoding='utf-8') as f:
        r = list(csv.reader(f))
    return r[0], r[1:]


def reload():
    _c.clear()


def cities():
    if 'cities' not in _c:
        h, rows = _rows('cities.csv')
        _c['cities'] = [{'id': r[0], 'label': r[1], 'local': r[2], 'tz': float(r[3]), 'lat': float(r[4]),
                         'lon': float(r[5]), 'aspect': float(r[6]), 'source': r[7], 'metric': r[8],
                         'v': np.array([float(x) for x in r[9:33]])} for r in rows]
        _c['cidx'] = {c['id']: i for i, c in enumerate(_c['cities'])}
    return _c['cities']


def cidx():
    cities()
    return _c['cidx']


def segments():
    if 'seg' not in _c:
        h, rows = _rows('segments.csv')
        ci = cidx()
        num = np.array([[float(x) for x in r[2:]] for r in rows], dtype=np.float32)
        d = {'city': np.array([ci[r[0]] for r in rows]), 'p0': num[:, 0:2], 'p1': num[:, 2:4], 'rgb': num[:, 4:7],
             'v': num[:, 7:31]}
        d['len'] = np.linalg.norm(d['p1'] - d['p0'], axis=1) + 1e-6
        _c['seg'] = d
    return _c['seg']


def stations():
    if 'sta' not in _c:
        h, rows = _rows('stations.csv')
        ci = cidx()
        _c['sta'] = {'city': np.array([ci[r[0]] for r in rows]),
                     'xy': np.array([[float(r[3]), float(r[4])] for r in rows], dtype=np.float32),
                     'inter': np.array([int(r[5]) for r in rows]),
                     'v': np.array([[float(x) for x in r[6:30]] for r in rows], dtype=np.float32)}
    return _c['sta']


def globe():
    if 'globe' not in _c:
        h, rows = _rows('globe.csv')
        a = np.array([[float(x) for x in r[1:7]] for r in rows], dtype=np.float32)
        _c['globe'] = {'a': a[:, 0:3], 'b': a[:, 3:6], 'coast': np.array([r[0] == 'coast' for r in rows])}
    return _c['globe']


# ---------------------------------------------------------------- colour ramps
def light(x):
    stops = np.array([0.0, 0.3, 0.65, 0.85, 1.0])
    cols = np.array([[0.10, 0.12, 0.18], [0.35, 0.42, 0.55], [0.95, 0.92, 0.86], [1.0, 0.78, 0.45], [1.0, 0.52, 0.18]])
    x = np.clip(x, 0, 1)
    return np.stack([np.interp(x, stops, cols[:, i]) for i in range(3)], 1)


def sample(v, hours):
    h0 = np.floor(hours).astype(int) % 24
    h1 = (h0 + 1) % 24
    f = (hours - np.floor(hours)).astype(np.float32)
    n = np.arange(len(v))
    a, b = v[n, h0], v[n, h1]
    nod = (a < 0) & (b < 0)
    a = np.where(a < 0, b, a); b = np.where(b < 0, a, b)
    out = a * (1 - f) + b * f
    out[nod] = -1
    return out


# ---------------------------------------------------------------- layout of the map scene
def slot_rects(n):
    """centre x, centre y, width, height of each panel (scene units, origin centre, y up)."""
    # usable band: above the bottom bar (y > -420) and below the top edge
    top, bot = 540, -420
    cy, h = (top + bot) / 2, top - bot
    if n <= 1:
        return [(0, cy, 1920, h)]
    if n == 2:
        return [(-480, cy, 960, h), (480, cy, 960, h)]
    if n == 3:
        return [(-640, cy, 640, h), (0, cy, 640, h), (640, cy, 640, h)]
    h2 = h / 2
    return [(-480, top - h2 / 2, 960, h2), (480, top - h2 / 2, 960, h2),
            (-480, bot + h2 / 2, 960, h2), (480, bot + h2 / 2, 960, h2)]


def map_scale(rect, aspect):
    cx, cy, w, h = rect
    # map box: longest side 1 -> fits inside the panel with margins for labels
    aw, ah = (1.0, 1.0 / aspect) if aspect >= 1 else (aspect, 1.0)
    return min((w - 120) / aw, (h - 150) / ah)


def targets():
    cs = cities()
    sel = st['sel']
    rects = slot_rects(len(sel))
    out = {}
    for i, c in enumerate(cs):
        if c['id'] in sel:
            r = rects[sel.index(c['id'])]
            out[i] = (r[0], r[1] - 30, map_scale(r, c['aspect']), 1.0)
        else:
            prev = st['slot_xf'].get(i, (0, 0, 300, 0))
            out[i] = (prev[0], prev[1], prev[2], 0.0)
    return out


def xf():
    """current (animated) transform per city: cx, cy, scale, alpha (already multiplied by the scene fade)."""
    sc = st['scene']
    return {i: (a, b, s, al * sc) for i, (a, b, s, al) in st['slot_xf'].items()}


# ---------------------------------------------------------------- globe projection
def rotm():
    r, t = st['rot'], st['tilt']
    Ry = np.array([[math.cos(r), 0, math.sin(r)], [0, 1, 0], [-math.sin(r), 0, math.cos(r)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]])
    return Rx @ Ry


GLOBE_R = 390.0
GLOBE_C = (0.0, 30.0)


def project(p3):
    q = p3 @ rotm().T
    return np.stack([q[:, 0] * GLOBE_R + GLOBE_C[0], q[:, 1] * GLOBE_R + GLOBE_C[1]], 1), q[:, 2]


def city_xyz():
    cs = cities()
    out = []
    for c in cs:
        lo, la = math.radians(c['lon']), math.radians(c['lat'])
        out.append((math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)))
    return np.array(out)


def pins():
    xy, z = project(city_xyz())
    return xy, z


# ---------------------------------------------------------------- clock
def hours():
    cs = cities()
    T, b = st['T'], st['blend']
    return np.array([(T + b * c['tz']) % 24.0 for c in cs], dtype=np.float32)


def fmt(h):
    return '{:02d}:{:02d}'.format(int(h) % 24, int((h % 1) * 60))


# ---------------------------------------------------------------- UI geometry (scene units)
def ui_rects():
    """name -> (cx, cy, w, h). y up, origin centre."""
    return {
        'mode_local': (-560, -480, 150, 46), 'mode_utc': (-405, -480, 150, 46),
        'play': (-270, -480, 56, 46),
        'slider': (130, -480, 640, 6),
        'enter': (720, -480, 220, 56),
        'back': (720, -480, 220, 56),
    }


def inside(r, x, y, pad=8):
    cx, cy, w, h = r
    return abs(x - cx) <= w / 2 + pad and abs(y - cy) <= h / 2 + pad


# ---------------------------------------------------------------- per-frame update (called once per frame)
def update():
    f = absTime.frame
    if st['frame'] == f:
        return
    st['frame'] = f
    now = absTime.seconds
    dt = 0 if st['last'] is None else max(0.0, min(0.1, now - st['last']))
    st['last'] = now
    p = P()
    cities()
    # --- input from the Panel CHOP (u, v in 0..1 of the container; lselect)
    pan = op('panel')
    down = float(pan['lselect']) > 0.5
    if down or st['pressed']:
        u, v = float(pan['u']), float(pan['v'])          # select position
    else:
        u, v = float(pan['rollu']), float(pan['rollv'])  # hover position
    x, y = (u - 0.5) * SCENE_W, (v - 0.5) * SCENE_H
    R = ui_rects()
    scene_maps = st['scene_target'] > 0.5
    if down and not st['pressed']:            # press
        st['pressed'] = True; st['press_uv'] = (x, y); st['idle'] = 0
        st['moved'] = 0.0
        if inside(R['slider'], x, y, pad=22):
            st['slider_drag'] = True
        elif not scene_maps and not any(inside(R[k], x, y) for k in ('mode_local', 'mode_utc', 'play', 'enter')):
            st['drag'] = (x, y, st['rot'], st['tilt'])
    elif down and st['pressed']:              # drag
        if st['slider_drag']:
            sx, sy, sw, sh = R['slider']
            p.Hour = max(0.0, min(23.99, (x - (sx - sw / 2)) / sw * 24.0))
            p.Play = False
        elif st['drag'] is not None:
            x0, y0, r0, t0 = st['drag']
            st['moved'] = max(st['moved'], abs(x - x0) + abs(y - y0))
            st['rot'] = r0 + (x - x0) * 0.006
            st['tilt'] = max(-1.2, min(1.2, t0 - (y - y0) * 0.006))
    elif not down and st['pressed']:          # release = click
        st['pressed'] = False
        was_drag = st['drag'] is not None and st.get('moved', 0) > 6
        st['drag'] = None
        if st['slider_drag']:
            st['slider_drag'] = False
        elif not was_drag:
            click(x, y, scene_maps)
    st['idle'] += dt
    # --- auto spin when idle on the globe
    over_globe = math.hypot(x - GLOBE_C[0], y - GLOBE_C[1]) < GLOBE_R * 1.08
    st['spin'] += ((0.0 if over_globe else 0.10) - st['spin']) * (1 - math.exp(-dt * 3))
    if st['drag'] is None and not scene_maps:
        st['rot'] += dt * st['spin']
    # --- clock
    if p.Play.eval():
        st['T'] = (st['T'] + dt * p.Speed.eval()) % 24.0
        p.Hour = round(st['T'], 3)
    else:
        st['T'] = float(p.Hour.eval()) % 24.0
    target = 1.0 if p.Mode.eval() == 'utc' else 0.0
    k = 1 - math.exp(-dt * 2.4)
    st['blend'] += (target - st['blend']) * k
    st['scene'] += (st['scene_target'] - st['scene']) * (1 - math.exp(-dt * 2.0))
    if abs(st['scene'] - st['scene_target']) < 0.004:
        st['scene'] = st['scene_target']
    if abs(st['blend'] - target) < 0.002:
        st['blend'] = target
    # --- animate panel transforms
    tg = targets()
    for i, t in tg.items():
        cur = st['slot_xf'].get(i, (t[0], t[1], t[2], 0.0))
        kk = 1 - math.exp(-dt * 3.0)
        st['slot_xf'][i] = tuple(c + (tt - c) * kk for c, tt in zip(cur, t))
    # hover pin
    st['hover'] = -1
    if not scene_maps:
        xy, z = pins()
        d = np.hypot(xy[:, 0] - x, xy[:, 1] - y)
        d[z < 0.05] = 1e9
        i = int(np.argmin(d))
        if d[i] < 34:
            st['hover'] = i


def click(x, y, scene_maps):
    p = P()
    R = ui_rects()
    if inside(R['mode_local'], x, y):
        p.Mode = 'local'; return
    if inside(R['mode_utc'], x, y):
        p.Mode = 'utc'; return
    if inside(R['play'], x, y):
        p.Play = not p.Play.eval(); return
    if scene_maps:
        if inside(R['back'], x, y):
            st['scene_target'] = 0.0
        return
    if inside(R['enter'], x, y) and st['sel']:
        st['scene_target'] = 1.0; return
    xy, z = pins()
    d = np.hypot(xy[:, 0] - x, xy[:, 1] - y)
    d[z < 0.05] = 1e9
    i = int(np.argmin(d))
    if d[i] < 34:
        cid = cities()[i]['id']
        if cid in st['sel']:
            st['sel'].remove(cid)
        elif len(st['sel']) < 4:
            st['sel'].append(cid)


# ---------------------------------------------------------------- text helpers for Text TOP expressions
def slot_city(i):
    sel = st['sel']
    return cities()[cidx()[sel[i]]] if i < len(sel) else None


def slot_info(i):
    """(name, local, clock, x_left, x_right, y_top, alpha) in scene units for panel i."""
    c = slot_city(i)
    if c is None:
        return ('', '', '', 0, 0, 0, 0.0)
    r = slot_rects(len(st['sel']))[i]
    cx, cy, w, h = r
    hrs = hours()[cidx()[c['id']]]
    a = st['scene']
    return (c['label'], c['local'], fmt(hrs), cx - w / 2 + 34, cx + w / 2 - 34, cy + h / 2 - 22, a)


LABEL_OFF = {'seoul': (-1, 14), 'tokyo': (1, -12), 'taipei': (1, -6), 'london': (-1, 12), 'paris': (1, -14),
             'nyc': (1, 0), 'melbourne': (1, 0)}


def pin_layout():
    """label boxes for all pins, nudged apart so they never overlap (computed once per frame)."""
    if _c.get('pl_frame') == absTime.frame:
        return _c['pl']
    xy, z = pins()
    cs = cities()
    boxes = []
    for i, c in enumerate(cs):
        side, dy = LABEL_OFF.get(c['id'], (1, 0))
        w = 15.5 * len(c['label'])
        x = xy[i, 0] + (24 if side > 0 else -24 - w)
        y = xy[i, 1] + 11 + dy
        boxes.append([x, y, w, z[i]])
    order = sorted(range(len(boxes)), key=lambda k: -boxes[k][1])   # top to bottom
    placed = []
    for k in order:
        x, y, w, zz = boxes[k]
        if zz < 0.05:
            continue
        for _ in range(6):
            hit = [p for p in placed if abs((boxes[p][0] + boxes[p][2] / 2) - (x + w / 2)) < (boxes[p][2] + w) / 2 + 6
                   and abs(boxes[p][1] - y) < 30]
            if not hit:
                break
            y = min(boxes[p][1] for p in hit) - 31
        boxes[k][1] = y
        placed.append(k)
    _c['pl'] = boxes; _c['pl_frame'] = absTime.frame
    return boxes


def pin_info(i):
    xy, z = pins()
    c = cities()[i]
    vis = max(0.0, min(1.0, (z[i] - 0.05) * 6)) * (1 - st['scene'])
    b = pin_layout()[i]
    return (c['label'], float(b[0]), float(b[1]), vis)
'''

STATE_CB = r'''
def onCook(scriptOp):
    core = op('core').module
    core.update()
    s = core.st
    scriptOp.clear()
    scriptOp.numSamples = 1
    for k, v in (('scene', s['scene']), ('blend', s['blend']), ('nsel', len(s['sel'])), ('T', s['T'])):
        scriptOp.appendChan(k).vals = [v]
    return
'''

# map-scene line segments (instanced rectangles)
SEG_CB = r'''
import numpy as np
def onCook(scriptOp):
    core = op('core').module
    core.update()
    d = core.segments()
    if core.st['scene'] < 0.005:
        scriptOp.clear(); scriptOp.numSamples = 1
        for k in ('tx', 'ty', 'rz', 'sx', 'sy', 'cr', 'cg', 'cb', 'ca'):
            scriptOp.appendChan(k).vals = [0.0]
        return
    hrs = core.hours()[d['city']]
    v = core.sample(d['v'], hrs)
    nod = v < 0
    vv = np.clip(v, 0, 1)
    X = core.xf()
    n = len(v)
    cx = np.zeros(n); cy = np.zeros(n); sc = np.zeros(n); al = np.zeros(n)
    for i, (a, b, s, al_) in X.items():
        m = d['city'] == i
        cx[m], cy[m], sc[m], al[m] = a, b, s, al_
    p0 = d['p0'] * sc[:, None] + np.stack([cx, cy], 1)
    p1 = d['p1'] * sc[:, None] + np.stack([cx, cy], 1)
    mid = (p0 + p1) / 2; dv = p1 - p0
    L = np.linalg.norm(dv, axis=1)
    ang = np.degrees(np.arctan2(dv[:, 1], dv[:, 0]))
    k = np.sqrt(np.clip(sc / 420.0, 0.6, 2.2))
    width = np.where(nod, 1.2, 1.4 + 6.0 * vv ** 1.4) * k
    if parent().par.Officialcolors.eval():
        rgb = d['rgb'] * np.where(nod, 0.16, 0.22 + 0.62 * vv)[:, None]
    else:
        rgb = core.light(np.maximum(vv, 0.30)) * (0.62 + 0.38 * vv)[:, None]
    rgb[nod] = 0.12
    rgb = rgb * al[:, None]
    vis = al > 0.01
    scriptOp.clear(); scriptOp.numSamples = n
    for kname, arr in {'tx': mid[:, 0], 'ty': mid[:, 1], 'rz': ang, 'sx': np.where(vis, L + width * 0.9, 0),
                       'sy': np.where(vis, width, 0), 'cr': rgb[:, 0], 'cg': rgb[:, 1], 'cb': rgb[:, 2],
                       'ca': al}.items():
        scriptOp.appendChan(kname).vals = np.asarray(arr, dtype=np.float32).tolist()
    return
'''

PART_CB = r'''
import numpy as np
_p = {}
def onCook(scriptOp):
    core = op('core').module
    core.update()
    d = core.segments()
    if not _p or _p.get('n') != len(d['len']):
        n_per = np.clip((d['len'] * 400 / 16).astype(int), 1, 40)
        seg = np.repeat(np.arange(len(n_per)), n_per)
        idx = np.concatenate([np.arange(k) for k in n_per])
        rng = np.random.default_rng(7)
        _p.update(n=len(d['len']), seg=seg, rank=(idx + rng.random(len(idx))) / n_per[seg],
                  phase=rng.random(len(idx)), dir=np.where(idx % 2 == 0, 1.0, -1.0))
    seg = _p['seg']
    if core.st['scene'] < 0.005:
        scriptOp.clear(); scriptOp.numSamples = 1
        for k in ('tx', 'ty', 'sx', 'sy', 'cr', 'cg', 'cb', 'ca'):
            scriptOp.appendChan(k).vals = [0.0]
        return
    hrs = core.hours()[d['city'][seg]]
    v = core.sample(d['v'][seg], hrs)
    vv = np.clip(v, 0, 1)
    X = core.xf()
    cs = d['city'][seg]
    cx = np.zeros(len(seg)); cy = np.zeros(len(seg)); sc = np.zeros(len(seg)); al = np.zeros(len(seg))
    for i, (a, b, s, al_) in X.items():
        m = cs == i
        cx[m], cy[m], sc[m], al[m] = a, b, s, al_
    p0 = d['p0'][seg] * sc[:, None] + np.stack([cx, cy], 1)
    p1 = d['p1'][seg] * sc[:, None] + np.stack([cx, cy], 1)
    L = np.linalg.norm(p1 - p0, axis=1) + 1e-6
    t = absTime.seconds
    speed = 70.0 * (1.15 - 0.85 * vv) * np.sqrt(np.clip(sc / 420.0, 0.6, 2.2))
    u = (_p['phase'] + _p['dir'] * t * speed / L) % 1.0
    pos = p0 + (p1 - p0) * u[:, None]
    dv = (p1 - p0) / L[:, None]
    pos += np.stack([-dv[:, 1], dv[:, 0]], 1) * (_p['dir'][:, None] * 1.2)
    visible = (_p['rank'] < 0.08 + 0.92 * vv) & (v >= 0) & (al > 0.01)
    col = core.light(0.35 + 0.65 * vv)
    a = np.where(visible, (0.12 + 0.88 * vv ** 1.5) * al, 0.0)
    size = np.where(visible, 1.6 + 1.6 * vv, 0.0)
    scriptOp.clear(); scriptOp.numSamples = len(seg)
    for k, arr in {'tx': pos[:, 0], 'ty': pos[:, 1], 'sx': size, 'sy': size,
                   'cr': col[:, 0] * a, 'cg': col[:, 1] * a, 'cb': col[:, 2] * a, 'ca': a}.items():
        scriptOp.appendChan(k).vals = np.asarray(arr, dtype=np.float32).tolist()
    return
'''

ST_CB = r'''
import numpy as np
def onCook(scriptOp):
    core = op('core').module
    core.update()
    d = core.stations()
    if core.st['scene'] < 0.005:
        scriptOp.clear(); scriptOp.numSamples = 1
        for k in ('tx', 'ty', 'sx', 'sy', 'cr', 'cg', 'cb', 'ca'):
            scriptOp.appendChan(k).vals = [0.0]
        return
    hrs = core.hours()[d['city']]
    v = core.sample(d['v'], hrs)
    vv = np.clip(v, 0, 1); nod = v < 0
    X = core.xf(); n = len(v)
    cx = np.zeros(n); cy = np.zeros(n); sc = np.zeros(n); al = np.zeros(n)
    for i, (a, b, s, al_) in X.items():
        m = d['city'] == i
        cx[m], cy[m], sc[m], al[m] = a, b, s, al_
    xy = d['xy'] * sc[:, None] + np.stack([cx, cy], 1)
    k = np.sqrt(np.clip(sc / 420.0, 0.6, 2.2))
    col = core.light(np.maximum(vv, 0.2)) * (0.55 + 0.45 * vv)[:, None]
    col[nod] = 0.15
    col = col * al[:, None]
    size = (np.where(nod, 2.0, 2.4 + 7.0 * vv ** 1.5) + d['inter'] * 1.2) * k * (al > 0.01)
    scriptOp.clear(); scriptOp.numSamples = n
    for kk, arr in {'tx': xy[:, 0], 'ty': xy[:, 1], 'sx': size, 'sy': size,
                    'cr': col[:, 0], 'cg': col[:, 1], 'cb': col[:, 2], 'ca': al}.items():
        scriptOp.appendChan(kk).vals = np.asarray(arr, dtype=np.float32).tolist()
    return
'''

# globe: coastlines + graticule as instanced rectangles in screen space
GLOBE_CB = r'''
import numpy as np
def onCook(scriptOp):
    core = op('core').module
    core.update()
    g = core.globe()
    if core.st['scene'] > 0.995:
        scriptOp.clear(); scriptOp.numSamples = 1
        for k in ('tx', 'ty', 'rz', 'sx', 'sy', 'cr', 'cg', 'cb', 'ca'):
            scriptOp.appendChan(k).vals = [0.0]
        return
    A, za = core.project(g['a'])
    B, zb = core.project(g['b'])
    z = (za + zb) / 2
    mid = (A + B) / 2; dv = B - A
    L = np.linalg.norm(dv, axis=1)
    ang = np.degrees(np.arctan2(dv[:, 1], dv[:, 0]))
    front = np.clip(z * 3 + 0.4, 0, 1)                 # back side fades out
    coast = g['coast']
    base = np.where(coast, 0.55, 0.10)
    a = base * (0.12 + 0.88 * front) * (1 - core.st['scene'])
    w = np.where(coast, 1.3, 0.8)
    col = np.where(coast[:, None], [[0.62, 0.68, 0.80]], [[0.35, 0.40, 0.52]]) * a[:, None]
    keep = z > -0.2                                   # drop the far side entirely (fewer instances = faster)
    mid, ang, L, w, col, a = mid[keep], ang[keep], L[keep], w[keep], col[keep], a[keep]
    scriptOp.clear(); scriptOp.numSamples = len(L)
    for k, arr in {'tx': mid[:, 0], 'ty': mid[:, 1], 'rz': ang, 'sx': L + 0.5, 'sy': w,
                   'cr': col[:, 0], 'cg': col[:, 1], 'cb': col[:, 2], 'ca': a}.items():
        scriptOp.appendChan(k).vals = np.asarray(arr, dtype=np.float32).tolist()
    return
'''

# pins + UI rectangles (screen space)
UI_CB = r'''
import numpy as np, math
def onCook(scriptOp):
    core = op('core').module
    core.update()
    s = core.st
    cs = core.cities()
    xy, z = core.pins()
    hrs = core.hours()
    t = absTime.seconds
    rows = []  # tx, ty, sx, sy, r, g, b, a  (pins)
    rects = []  # UI chrome
    gscene = 1 - s['scene']
    for i, c in enumerate(cs):
        vis = max(0.0, min(1.0, (z[i] - 0.05) * 6)) * gscene
        if vis <= 0.01:
            continue
        val = float(np.interp(hrs[i], np.arange(25), np.append(c['v'], c['v'][0])))
        col = core.light(np.array([0.35 + 0.65 * val]))[0]
        r = 7 + 10 * val          # steady glow: size/brightness follow crowding, no flicker
        sel = c['id'] in s['sel']
        hov = s['hover'] == i
        if sel or hov:  # ring
            rr = r + 12
            rows.append((xy[i, 0], xy[i, 1], rr * 2, rr * 2, 0.95 * vis, 0.95 * vis, 0.95 * vis, vis))
            rows.append((xy[i, 0], xy[i, 1], rr * 2 - 4, rr * 2 - 4, 0.03, 0.035, 0.05, 1.0 * vis))
        rows.append((xy[i, 0], xy[i, 1], r * 2, r * 2, *(col * vis), vis))
    # UI chrome: mode toggle, play, slider, enter / back
    R = core.ui_rects()
    utc = parent().par.Mode.eval() == 'utc'
    def btn(name, on, alpha=1.0):
        cx, cy, w, h = R[name]
        c = (0.93, 0.94, 0.96) if on else (0.16, 0.18, 0.22)
        rects.append((cx, cy, w, h, c[0] * alpha, c[1] * alpha, c[2] * alpha, alpha))
    btn('mode_local', not utc); btn('mode_utc', utc); btn('play', parent().par.Play.eval())
    sx, sy, sw, sh = R['slider']
    rects.append((sx, sy, sw, 3, 0.25, 0.27, 0.32, 1))
    hx = sx - sw / 2 + sw * (s['T'] / 24.0)
    rects.append(((sx - sw / 2 + hx) / 2, sy, hx - (sx - sw / 2), 3, 0.95, 0.85, 0.65, 1))
    rows.append((hx, sy, 18, 18, 0.98, 0.95, 0.9, 1))   # slider knob is round
    if gscene > 0.02:
        btn('enter', len(s['sel']) > 0, alpha=gscene * (1.0 if s['sel'] else 0.5))
    if s['scene'] > 0.02:
        btn('back', True, alpha=s['scene'])
    use = rows if scriptOp.name == 'ui_pins' else rects
    a = np.array(use, dtype=np.float32) if use else np.zeros((1, 8), np.float32)
    scriptOp.clear(); scriptOp.numSamples = len(a)
    for j, k in enumerate(['tx', 'ty', 'sx', 'sy', 'cr', 'cg', 'cb', 'ca']):
        scriptOp.appendChan(k).vals = a[:, j].tolist()
    return
'''


def build():
    try:
        op('/').time.play = True
    except Exception:
        log('timeline play failed')
    root = op('/project1')
    old = root.op('subway_pulse')
    if old:
        old.destroy()
    sp = root.create(containerCOMP, 'subway_pulse')
    setp(sp, w=RW, h=RH)
    pg = sp.appendCustomPage('Subway Pulse')
    pg.appendFolder('Datadir', label='Data Folder')
    pg.appendToggle('Play', label='Play')
    pg.appendFloat('Speed', label='Speed (hours / sec)')
    pg.appendFloat('Hour', label='Hour')
    m = pg.appendMenu('Mode', label='Time Mode')
    m[0].menuNames = ['local', 'utc']; m[0].menuLabels = ['Local time (same clock)', 'UTC (same moment)']
    pg.appendToggle('Officialcolors', label='Use official line colours')
    pg.appendFloat('Traildecay', label='Trail decay (0.80-0.98)')
    sp.par.Datadir.expr = "project.folder + '/data'"; sp.par.Datadir.mode = ParMode.EXPRESSION
    sp.par.Play = True; sp.par.Speed = 0.6; sp.par.Hour = 7.0; sp.par.Traildecay = 0.9
    sp.par.Hour.normMin, sp.par.Hour.normMax = 0, 24

    core = sp.create(textDAT, 'core'); core.text = CORE; core.nodeX, core.nodeY = -1000, 600
    panel = sp.create(panelCHOP, 'panel'); panel.nodeX, panel.nodeY = -1000, 400
    setp(panel, component='..', select='u v rollu rollv lselect')
    tick = sp.create(constantCHOP, 'tick'); tick.nodeX, tick.nodeY = -1000, 200
    tick.par.name0 = 'frame'; tick.par.value0.expr = 'absTime.frame'; tick.par.value0.mode = ParMode.EXPRESSION

    def script_chop(name, cb, x, y):
        t = sp.create(textDAT, name + '_cb'); t.text = cb; t.nodeX, t.nodeY = x - 200, y
        s = sp.create(scriptCHOP, name); s.nodeX, s.nodeY = x, y
        s.par.callbacks = t.name
        s.inputConnectors[0].connect(tick)
        return s

    state = script_chop('state', STATE_CB, -600, 600)
    segs = script_chop('segs', SEG_CB, -600, 400)
    parts = script_chop('parts', PART_CB, -600, 200)
    stas = script_chop('stas', ST_CB, -600, 0)
    glob = script_chop('globe_segs', GLOBE_CB, -600, -200)
    ui_p = script_chop('ui_pins', UI_CB, -600, -400)
    ui_r = script_chop('ui_rects', UI_CB, -600, -600)

    def geo(name, chop, shape, y, additive=True, rot=True):
        g = sp.create(geometryCOMP, name); g.nodeX, g.nodeY = -200, y
        for c in list(g.children):
            c.destroy()
        if shape == 'rect':
            s = g.create(rectangleSOP, 'shape'); setp(s, sizex=1, sizey=1)
        else:
            s = g.create(circleSOP, 'shape'); setp(s, type='poly', divs=24, radx=0.5, rady=0.5)
        s.render = True; s.display = True
        mat = sp.create(constantMAT, name + '_mat'); mat.nodeX, mat.nodeY = 0, y
        if additive:
            safe(lambda: setp(mat, blending=True, srcblend='one', destblend='one'), 'blend')
        g.par.material = mat.name
        g.par.instancing = True; g.par.instanceop = chop.name
        setp(g, instancetx='tx', instancety='ty', instancesx='sx', instancesy='sy',
             instancer='cr', instanceg='cg', instanceb='cb', instancea='ca')
        if rot:
            setp(g, instancerz='rz')
        return g

    geo('lines', segs, 'rect', 400, additive=False)
    geo('particles', parts, 'circle', 200)
    geo('stations', stas, 'circle', 0)
    geo('globe', glob, 'rect', -200)
    geo('uipins', ui_p, 'circle', -400, additive=False, rot=False)
    geo('uirects', ui_r, 'rect', -600, additive=False, rot=False)

    cam = sp.create(cameraCOMP, 'cam'); cam.nodeX, cam.nodeY = 200, -600
    setp(cam, projection='ortho', orthowidth=1920, tz=10)

    def render(name, geos, x, y):
        r = sp.create(renderTOP, name); r.nodeX, r.nodeY = x, y
        setp(r, camera='cam', geometry=geos, outputresolution='custom', resolutionw=RW, resolutionh=RH,
             bgcolorr=0, bgcolorg=0, bgcolorb=0, bgcolora=0)
        safe(lambda: setp(r, antialias='aa8'), 'aa')
        return r

    r_maps = render('render_maps', 'lines stations', 400, 400)
    r_part = render('render_particles', 'particles', 400, 200)
    r_glob = render('render_globe', 'globe', 400, -200)
    r_ui = render('render_ui', 'uirects uipins', 400, -400)

    def top(kind, name, x, y, *ins, **pars):
        t = sp.create(kind, name); t.nodeX, t.nodeY = x, y
        for i, src in enumerate(ins):
            t.inputConnectors[i].connect(src)
        setp(t, **pars)
        return t

    # glow on maps
    gb = top(blurTOP, 'maps_blur', 600, 500, r_maps, size=10)
    gl = top(levelTOP, 'maps_glowlvl', 800, 500, gb, brightness1=0.85)
    maps = top(addTOP, 'maps_glow', 1000, 400, r_maps, gl)
    # particle trails (feedback)
    fb = top(feedbackTOP, 'trail_fb', 600, 300, r_part)
    dec = top(levelTOP, 'trail_decay', 800, 300, fb)
    dec.par.brightness1.expr = 'parent().par.Traildecay'; dec.par.brightness1.mode = ParMode.EXPRESSION
    safe(lambda: setp(dec, blacklevel=0.025), 'trail blacklevel')        # small leftovers snap to black (no ghosts)
    safe(lambda: setp(dec, format='rgba8fixed'), 'trail 8bit')       # fixed format clamps the negative remainder to 0
    tadd = top(addTOP, 'trail_add', 1000, 250, r_part, dec)
    tout = top(nullTOP, 'trail_out', 1150, 250, tadd)
    setp(fb, top='trail_out')
    tgl = top(blurTOP, 'trail_glow', 1150, 150, tout, size=6)
    # globe glow
    gbb = top(blurTOP, 'globe_blur', 600, -100, r_glob, size=6)
    glob_all = top(addTOP, 'globe_all', 800, -200, r_glob, gbb)
    bg = top(constantTOP, 'bg', 1600, 300, outputresolution='custom', resolutionw=RW, resolutionh=RH,
             colorr=0.035, colorg=0.04, colorb=0.055)
    # one additive composite of every light layer (alpha is ignored -> no dark ghosts from the trail buffer)
    comp = sp.create(compositeTOP, 'scene_mix'); comp.nodeX, comp.nodeY = 1750, 100
    for i, src in enumerate((bg, maps, tout, tgl, glob_all)):
        comp.inputConnectors[i].connect(src)
    setp(comp, operand='add')
    safe(lambda: setp(comp, outputresolution='custom', resolutionw=RW, resolutionh=RH), 'comp res')
    ui_glow = top(blurTOP, 'ui_blur', 600, -500, r_ui, size=4)
    ui_all = top(addTOP, 'ui_all', 800, -450, r_ui, ui_glow)
    last = top(overTOP, 'over_ui', 1900, 100, ui_all, comp)

    # ---- text
    FONTS = os.path.join(HERE, 'fonts')
    BEBAS = os.path.join(FONTS, 'BebasNeue-Regular.ttf')
    PRET = os.path.join(FONTS, 'Pretendard-Light.ttf')
    nx = [2000]

    def text(name, size, x_expr, y_expr, text_expr, alignx='left', aligny='top', alpha_expr='1',
             font=BEBAS, fontname=None, col=(0.93, 0.94, 0.96)):
        t = sp.create(textTOP, name); t.nodeX, t.nodeY = nx[0], -200
        setp(t, outputresolution='custom', resolutionw=RW, resolutionh=RH, alignx=alignx, aligny=aligny, bgalpha=0,
             fontcolorr=col[0], fontcolorg=col[1], fontcolorb=col[2], positionunit='pixels',
             fontsizexunit='pixels', fontsizeyunit='pixels', fontsizex=size * S, fontsizey=size * S)
        safe(lambda: setp(t, antialias='aa8'), 'aa')
        if fontname:
            safe(lambda: setp(t, font=fontname), 'font')
        else:
            safe(lambda: setp(t, fontfile=font), 'fontfile')
        F = "op('core').module"
        # Text TOP position origin = image corner/centre matching the alignment (y up)
        ox = {'left': '0', 'center': '960', 'right': '1920'}[alignx]
        oy = {'top': '540', 'center': '0', 'bottom': '-540'}[aligny]
        for par, expr in (('text', text_expr), ('positionx', '((%s) - %s + 960) * %f' % (x_expr, ox, S)),
                          ('positiony', '((%s) - %s) * %f' % (y_expr, oy, S)), ('fontalpha', alpha_expr)):
            p = getattr(t.par, par)
            p.expr = expr.replace('F.', F + '.') + (" + ('' if absTime.frame >= 0 else '')" if par == 'text' else ' + 0 * absTime.frame')
            p.mode = ParMode.EXPRESSION
        o = sp.create(overTOP, 'ov_' + name); o.nodeX, o.nodeY = nx[0], -350
        o.inputConnectors[0].connect(t)
        o.inputConnectors[1].connect(chain[0])
        chain[0] = o
        nx[0] += 150
        return t

    chain = [last]
    # map-scene panel labels (4 slots)
    for i in range(4):
        text('slot%d_name' % i, 60, 'F.slot_info(%d)[3]' % i, 'F.slot_info(%d)[5]' % i, 'F.slot_info(%d)[0]' % i,
             alpha_expr='F.slot_info(%d)[6]' % i)
        text('slot%d_local' % i, 30, 'F.slot_info(%d)[3] + 1' % i, 'F.slot_info(%d)[5] - 66' % i,
             'F.slot_info(%d)[1]' % i, font=PRET, alpha_expr='F.slot_info(%d)[6]' % i, col=(0.80, 0.82, 0.86))
        text('slot%d_clock' % i, 52, 'F.slot_info(%d)[4]' % i, 'F.slot_info(%d)[5]' % i, 'F.slot_info(%d)[2]' % i,
             alignx='right', alpha_expr='F.slot_info(%d)[6] * F.st["blend"]' % i)
    # pin labels (globe)
    for i in range(7):
        text('pin%d' % i, 30, 'F.pin_info(%d)[1]' % i, 'F.pin_info(%d)[2]' % i, 'F.pin_info(%d)[0]' % i,
             alpha_expr='F.pin_info(%d)[3] * (1.0 if (F.cities()[%d]["id"] in F.st["sel"] or F.st["hover"] == %d) else 0.55)' % (i, i, i))
    # title + hint (globe)
    text('title', 64, '-900', '500', "'SUBWAY PULSE'", alpha_expr='1 - F.st["scene"]')
    text('hint', 22, '-898', '440',
         "'SELECT UP TO 4 CITIES  ·  %d / 4' % len(F.st['sel'])", font=PRET,
         alpha_expr='(1 - F.st["scene"]) * 0.7', col=(0.72, 0.74, 0.79))
    # bottom bar labels
    text('lbl_local', 26, '-560', '-480', "'LOCAL'", alignx='center', aligny='center',
         alpha_expr='1', col=(0.08, 0.09, 0.12))
    op_ll = sp.op('lbl_local')
    op_ll.par.fontcolorr.expr = "0.08 if parent().par.Mode == 'local' else 0.75"; op_ll.par.fontcolorr.mode = ParMode.EXPRESSION
    op_ll.par.fontcolorg.expr = "0.09 if parent().par.Mode == 'local' else 0.77"; op_ll.par.fontcolorg.mode = ParMode.EXPRESSION
    op_ll.par.fontcolorb.expr = "0.12 if parent().par.Mode == 'local' else 0.82"; op_ll.par.fontcolorb.mode = ParMode.EXPRESSION
    text('lbl_utc', 26, '-405', '-480', "'UTC'", alignx='center', aligny='center', alpha_expr='1')
    op_lu = sp.op('lbl_utc')
    op_lu.par.fontcolorr.expr = "0.08 if parent().par.Mode == 'utc' else 0.75"; op_lu.par.fontcolorr.mode = ParMode.EXPRESSION
    op_lu.par.fontcolorg.expr = "0.09 if parent().par.Mode == 'utc' else 0.77"; op_lu.par.fontcolorg.mode = ParMode.EXPRESSION
    op_lu.par.fontcolorb.expr = "0.12 if parent().par.Mode == 'utc' else 0.82"; op_lu.par.fontcolorb.mode = ParMode.EXPRESSION
    text('lbl_play', 24, '-270', '-480', "'II' if parent().par.Play else '>'", alignx='center', aligny='center',
         col=(0.08, 0.09, 0.12))
    text('lbl_enter', 30, '720', '-480', "'ENTER  >'", alignx='center', aligny='center',
         alpha_expr='(1 - F.st["scene"]) * (1.0 if F.st["sel"] else 0.4)', col=(0.08, 0.09, 0.12))
    text('lbl_back', 30, '720', '-480', "'<  GLOBE'", alignx='center', aligny='center',
         alpha_expr='F.st["scene"]', col=(0.08, 0.09, 0.12))
    # shared clock: above the slider (UTC tag when in UTC mode)
    text('clock_main', 64, '-160', '-420', "F.fmt(F.st['T'])", alignx='left', aligny='center')
    text('clock_tag', 22, '-30', '-420', "'UTC' if F.st['blend'] > 0.5 else 'LOCAL'", alignx='left', aligny='center',
         font=PRET, col=(0.6, 0.62, 0.68))

    out = sp.create(nullTOP, 'OUT'); out.nodeX, out.nodeY = nx[0] + 200, -350
    out.inputConnectors[0].connect(chain[0])
    out.viewer = True
    safe(lambda: setattr(sp.par, 'top', out), 'container background')
    pw = op('/perform')
    if pw:
        safe(lambda: setp(pw, winop=sp.path, winw=RW, winh=RH), 'perform window')
    for n in ('state', 'segs', 'parts', 'stas', 'globe_segs', 'ui_pins', 'ui_rects'):
        o = sp.op(n)
        safe(lambda: o.cook(force=True), 'cook ' + n)
        log(n, 'samples', o.numSamples, 'errors', o.errors(), o.scriptErrors() if hasattr(o, 'scriptErrors') else '')
    for n in ('slot0_name', 'pin0', 'title', 'clock_main', 'OUT'):
        o = sp.op(n)
        log(n, 'errors', o.errors(), 'warn', o.warnings())
    log('built', sp.path, len(sp.children), 'children')


if os.path.normpath(project.folder) != os.path.normpath(HERE):
    safe(lambda: project.save(os.path.join(HERE, 'SubwayPulse.toe')), 'pre-save')
safe(build, 'build')
with open(os.path.join(HERE, 'build_log.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(LOG))
print('\n'.join(LOG))
