"""
qm — 四角ポリゴン主体のモデリング用の関数集（run_script の中で `qm` として使える）

座標は Z が上、単位はメートル。関数はどれも、できたオブジェクトを返す。
面はすべて四角形で作り、穴は四角形の格子でふさぐ（頂点数が奇数の輪だけは三角形の扇になる）。
"""
from __future__ import annotations

import json
import math
import re

import bmesh
import bpy
from mathutils import Matrix, Vector

__all__ = ["material", "obj", "box", "cylinder", "lathe", "loft", "sweep", "tube", "quad_sphere", "cap_grid",
           "circle", "arc", "polygon", "helix", "airfoil", "ring", "nut", "washer", "bolt", "gear", "bevel_gear", "ball_bearing", "flange", "wheel",
           "pivot", "orient", "copy", "array", "radial", "mirror", "bevel", "subsurf", "solidify", "expect", "units", "catalog", "cut", "union", "intersect", "fillet", "cad", "MM", "METRIC", "HELP"]


# ---------------------------------------------------------------- マテリアルとオブジェクト

def material(name: str, color=None, metal: float | None = None, rough: float | None = None,
             tile: float | None = None, alpha: float | None = None, finish: str | None = None, flake=None, edge: float | None = None):
    """マテリアルを作る（同じ名前があればそれを使う）。textures の画像と同じ名前なら、その画像が貼られる。
    color: (r, g, b) 0〜1 / metal: 金属らしさ / rough: 粗さ / tile: 画像1枚が何メートル分か / alpha: 透明度 /
    finish: 仕上げ（"candy_paint" キャンディ塗装（金属の粒の下地に色の透明な層。明暗が強い）・"metallic_paint" 金属の粒の塗装・"gloss_paint" つやの塗装・"textured_plastic" しぼのある樹脂・"rubber"・
    "leather" 皮・"brushed" ヘアラインの金属・"cast" 鋳物・"braided" 編んだ被覆・"engraved" 彫りの模様（流れる等高線の細い溝）・"tire" タイヤのゴム（鈍いつや）・"clear_glass" 光を通すガラス（灯りのレンズ。色はガラスの色、alpha はビューアー用））。glb に載り、ビューアーの「高品質」（Cycles）が
    模様（UV なしで貼れる細かい凹凸・粗さのむら・金属の粒）とクリア層を組み立てる。flake：キャンディ塗装の下地の粒の色（(r, g, b)。
    金色の粒の下地に赤を重ねると、光の当たる所がオレンジ寄りに光る）。edge：縁の丸みの半径（メートル）。高品質の絵で、形の角を
    この半径で丸く見せる（Cycles の Bevel。形は変えないので、ブーリアンで作った複雑な外形でも崩れない。角に細い光の筋が入る）"""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if m.node_tree is None:  # Blender 4 以前。5 では常にノードがある
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    if color is not None:
        b.inputs["Base Color"].default_value = (*color[:3], 1)
    if metal is not None:
        b.inputs["Metallic"].default_value = metal
    if rough is not None:
        b.inputs["Roughness"].default_value = rough
    if alpha is not None:
        b.inputs["Alpha"].default_value = alpha
    if tile is not None:
        m["tile"] = float(tile)
    if finish is not None:
        m["finish"] = str(finish)
    if flake is not None:
        m["flake"] = [float(v) for v in flake][:3]
    if edge is not None:
        m["edge"] = float(edge)
    return m


def obj(name: str, bm, material=None, location=(0, 0, 0)):
    """bmesh からオブジェクトを作ってシーンに置く（bm はこの中で解放する）。material は1つかリスト"""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in (material if isinstance(material, (list, tuple)) else [material] if material else []):
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    ob.location = location
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _origin_shift(origin: str, h: float) -> float:
    return {"bottom": 0.0, "center": -h / 2, "top": -h}[origin]


# ---------------------------------------------------------------- 基本の形

def box(name: str, size=(1, 1, 1), segs=(1, 1, 1), origin: str = "bottom", material=None,
        location=(0, 0, 0), bevel: float | None = None):
    """箱。size=(幅X, 奥行Y, 高さZ)、segs=各方向の分割数、origin="bottom" なら底面の中心が原点。
    bevel を指定すると、その幅で角を丸める（Bevel モディファイア、2 分割）"""
    w, d, h = size
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(w, d, h), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0, 0, h / 2 + _origin_shift(origin, h)), verts=bm.verts)
    for axis, n, length in ((0, segs[0], w), (1, segs[1], d), (2, segs[2], h)):
        lo = -length / 2 if axis != 2 else _origin_shift(origin, h)
        for k in range(1, int(n)):
            co = [0, 0, 0]
            co[axis] = lo + length * k / n
            no = [0, 0, 0]
            no[axis] = 1
            bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=co, plane_no=no)
    ob = obj(name, bm, material, location)
    if bevel:
        globals()["bevel"](ob, bevel)
    return ob


def circle(n: int, r: float = 1.0, start: float = 0.0):
    """XY 平面の円周の点 [(x, y), ...]（反時計回り、n 個）"""
    return [(r * math.cos(start + 2 * math.pi * i / n), r * math.sin(start + 2 * math.pi * i / n)) for i in range(n)]


def arc(r: float, a0: float, a1: float, n: int):
    """円弧の点 [(x, y), ...]（角度は度、a0 から a1 まで n 分割 = n+1 点）"""
    return [(r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def cap_grid(bm, ring, relax: int = 30):
    """閉じた頂点の輪（BMVert のリスト、順番どおり）を、四角形の格子でふさぐ。作った面を返す。
    頂点数が偶数なら四角形だけ、奇数なら中心から三角形の扇になる"""
    n = len(ring)
    if n < 3:
        return []
    if n == 4:
        return [bm.faces.new(ring)]
    if n % 2:
        c = bm.verts.new(sum((v.co for v in ring), Vector()) / n)
        return [bm.faces.new((ring[i], ring[(i + 1) % n], c)) for i in range(n)]
    half = n // 2
    P = [v.co.copy() for v in ring]
    seg = [(P[(i + 1) % n] - P[i]).length for i in range(n)]

    def turn(i):  # 頂点 i での曲がり具合（角ほど大きい）
        a, b = P[i] - P[i - 1], P[(i + 1) % n] - P[i]
        if a.length < 1e-12 or b.length < 1e-12:
            return 0.0
        return a.angle(b)

    def side(i, k):
        return sum(seg[(i + t) % n] for t in range(k))

    best = None
    for s in range(n):
        for a in range(1, half):
            b = half - a
            c = [s, s + a, s + a + b, s + 2 * a + b]
            L = [side(c[0], a), side(c[1], b), side(c[2], a), side(c[3], b)]
            per = sum(L) or 1.0
            score = (abs(L[0] - L[2]) + abs(L[1] - L[3])) / per - 0.5 * sum(turn(x % n) for x in c)
            # 1マスがなるべく正方形に近い分け方を少し優先する
            score += 0.2 * abs(math.log(max(L[0] / a, 1e-9) / max(L[1] / b, 1e-9)))
            if best is None or score < best[0]:
                best = (score, s, a, b)
    _, s, a, b = best
    R = lambda k: ring[(s + k) % n]
    g = {}
    for i in range(a + 1):
        g[i, 0] = R(i)
        g[a - i, b] = R(a + b + i)
    for j in range(b + 1):
        g[a, j] = R(a + j)
        g[0, b - j] = R(2 * a + b + j)
    co = lambda i, j: g[i, j].co
    for i in range(1, a):
        for j in range(1, b):
            u, v = i / a, j / b
            p = ((1 - v) * co(i, 0) + v * co(i, b) + (1 - u) * co(0, j) + u * co(a, j)
                 - ((1 - u) * (1 - v) * co(0, 0) + u * (1 - v) * co(a, 0) + (1 - u) * v * co(0, b) + u * v * co(a, b)))
            g[i, j] = bm.verts.new(p)
    for _ in range(relax):
        for i in range(1, a):
            for j in range(1, b):
                g[i, j].co = (co(i - 1, j) + co(i + 1, j) + co(i, j - 1) + co(i, j + 1)) / 4
    return [bm.faces.new((g[i, j], g[i + 1, j], g[i + 1, j + 1], g[i, j + 1])) for i in range(a) for j in range(b)]


def loft(name: str, sections, closed: bool = True, cap: bool = True, loop: bool = False, material=None,
         location=(0, 0, 0)):
    """断面の輪（同じ点数の [(x, y, z), ...]）を順に四角形でつなぐ。cap で両端を四角形の格子でふさぐ。
    closed=False なら断面を開いた線として扱う（板状になる）。loop=True なら最後の断面を最初につなぐ（輪になる）"""
    n = len(sections[0])
    if any(len(s) != n for s in sections):
        raise ValueError("loft: 断面ごとの点数をそろえてください")
    bm = bmesh.new()
    rings = [[bm.verts.new(p) for p in s] for s in sections]
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if loop else [])
    for A, B in pairs:
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            bm.faces.new((A[i], A[j], B[j], B[i]))
    if closed and cap and not loop:
        cap_grid(bm, rings[0])
        cap_grid(bm, rings[-1])
    return obj(name, bm, material, location)


def lathe(name: str, profile, seg: int = 16, cap: bool = True, closed: bool = False, material=None, location=(0, 0, 0)):
    """回転体。profile=[(半径, 高さ), ...] を下から上へ。Z 軸まわりに回す。
    半径 0 の点は極（三角形）になる。端が半径>0 なら cap で四角形の格子でふさぐ（seg は偶数に）。
    closed=True なら断面を閉じた輪として扱い、ドーナツ状にする（タイヤ・Oリング・取っ手の輪）"""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        if abs(r) < 1e-9:
            rings.append([bm.verts.new((0, 0, z))])
        else:
            rings.append([bm.verts.new((x, y, z)) for x, y in circle(seg, r)])
    pairs = list(zip(rings, rings[1:])) + ([(rings[-1], rings[0])] if closed else [])
    for A, B in pairs:
        for i in range(seg):
            j = (i + 1) % seg
            if len(A) == 1 and len(B) == 1:
                continue
            if len(A) == 1:
                bm.faces.new((A[0], B[i], B[j]))
            elif len(B) == 1:
                bm.faces.new((A[i], A[j], B[0]))
            else:
                bm.faces.new((A[i], A[j], B[j], B[i]))
    if cap and not closed:
        for ring in (rings[0], rings[-1]):
            if len(ring) > 1:
                cap_grid(bm, ring)
    return obj(name, bm, material, location)


def cylinder(name: str, r: float = 0.5, h: float = 1.0, seg: int = 16, rows: int = 1, axis: str = "Z",
             origin: str = "bottom", material=None, location=(0, 0, 0)):
    """円柱。axis="Z" なら origin="bottom" で底面の中心が原点。axis="X" / "Y" のときは中心が原点"""
    z0 = _origin_shift(origin, h) if axis == "Z" else -h / 2
    ob = lathe(name, [(r, z0 + h * k / rows) for k in range(rows + 1)], seg=seg, cap=True, material=material)
    if axis != "Z":
        rot = Matrix.Rotation(math.radians(90), 4, "Y" if axis == "X" else "X")
        ob.data.transform(rot)
    ob.location = location
    return ob


def quad_sphere(name: str, size=1.0, n: int = 4, origin: str = "center", material=None, location=(0, 0, 0)):
    """四角形だけの球（立方体を膨らませたもの）。size は直径か (X, Y, Z) の大きさ。n は1面あたりの分割数"""
    sx, sy, sz = (size, size, size) if isinstance(size, (int, float)) else size
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    if n > 1:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=n - 1, use_grid_fill=True)
    for v in bm.verts:  # tan で等間隔に近づけてから球に
        q = Vector(math.tan(c * math.pi / 4) for c in v.co)
        v.co = q.normalized()
    # 分割数が奇数だと極に頂点がなく少し小さくなるので、外接箱がちょうど size になるようにそろえる
    ext = [max(v.co[i] for v in bm.verts) for i in range(3)]
    bmesh.ops.scale(bm, vec=(sx / 2 / ext[0], sy / 2 / ext[1], sz / 2 / ext[2]), verts=bm.verts)
    if origin == "bottom":
        bmesh.ops.translate(bm, vec=(0, 0, sz / 2), verts=bm.verts)
    return obj(name, bm, material, location)


def sweep(name: str, path, profile, up=None, closed_path: bool = False, cap: bool = True, scale=None,
          material=None):
    """断面（2D の点 [(u, v), ...]、反時計回り）を、道すじ [(x, y, z), ...] に沿って並べた形。
    断面の u は道すじの横方向、v は up 方向（up を省くと、なるべくねじれない向きを自動で選ぶ）。
    closed_path=True なら道すじを輪にする（箱に巻く帯・額縁・リング）。角は留め継ぎ（マイター）でつなぐ。
    scale は数値か、点ごとの倍率のリスト（先細りの管など）"""
    pts = [Vector(p) for p in path]
    n = len(pts)
    sc = scale if isinstance(scale, (list, tuple)) else [scale or 1.0] * n
    tans, miter = [], []
    for i in range(n):
        if closed_path or 0 < i < n - 1:
            a = (pts[i] - pts[i - 1]).normalized()
            b = (pts[(i + 1) % n] - pts[i]).normalized()
            t = (a + b).normalized() if (a + b).length > 1e-9 else b
            miter.append(1.0 / max(math.cos(a.angle(b) / 2), 0.2))
        else:
            t = (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized()
            miter.append(1.0)
        tans.append(t)
    if up is not None:
        upv = Vector(up).normalized()
        bins = [(upv - t * upv.dot(t)).normalized() for t in tans]
    else:
        ref = Vector((0, 0, 1)) if abs(tans[0].z) < 0.9 else Vector((1, 0, 0))
        b0 = (ref - tans[0] * ref.dot(tans[0])).normalized()
        bins = [b0]
        for t in tans[1:]:  # 前の向きを引き継いで、ねじれを抑える
            b = bins[-1] - t * bins[-1].dot(t)
            bins.append(b.normalized() if b.length > 1e-9 else bins[-1])
    sections = []
    for i, p in enumerate(pts):
        side = tans[i].cross(bins[i]).normalized()
        sections.append([p + (side * u * miter[i] + bins[i] * v) * sc[i] for u, v in profile])
    return loft(name, sections, closed=True, cap=cap, loop=closed_path, material=material)


def tube(name: str, points, radius=0.02, seg: int = 8, cap: bool = True, material=None):
    """線（[(x, y, z), ...]）に沿った丸い管。radius は数値か、点ごとの半径のリスト。取っ手・パイプ・つるなどに"""
    rad = radius if isinstance(radius, (list, tuple)) else [radius] * len(points)
    return sweep(name, points, circle(seg, 1.0), cap=cap, scale=rad, material=material)


# 円の分割の数：半径 [m] がこれより小さければ、この数（どれも 4 の倍数）。それより大きければ 128
SEG_STEPS = ((0.003, 12), (0.006, 16), (0.010, 24), (0.018, 32), (0.035, 48), (0.080, 64), (0.160, 96))


def seg_for(radius: float) -> int:
    """管・円柱のまわりの分割の数を、半径 [m] から決める（4 の倍数）。分割が少ないと、輪郭と光の筋が角ばって見える"""
    for lim, n in SEG_STEPS:
        if radius < lim:
            return n
    return 128


def bend(points, radius: float, t_min: float = 0.0, step: float = 9.0):
    """折れ線 [(x, y, z), ...] の角を、半径 radius の円弧で丸めた点の列（Vector のリスト）を返す。曲げた管・たわんだ線の道すじに使う
    （実物の管と線は、1 点で折れずに R でつながる）。両端の点はそのまま。
    角から円弧の始まり（接点）までの長さは、radius から決まる長さと t_min の大きいほう：ゆるい角は、t_min のぶん大きな半径でゆったり曲がる。
    ただし、となりの辺の 0.45 倍まで：短い辺を続けた道すじでは、半径が小さくなる（長い辺・少ない点で書く）。
    円弧は step 度ごとに分ける。2 度より浅い折れと、折り返し（172 度より深い）は、そのまま"""
    P = [Vector(p) for p in points]
    out = [P[0]]
    for i in range(1, len(P) - 1):
        c = P[i]
        u1, u2 = P[i - 1] - c, P[i + 1] - c
        l1, l2 = u1.length, u2.length
        turn = math.pi - u1.angle(u2) if l1 > 1e-9 and l2 > 1e-9 else 0.0
        if radius <= 0 or turn < math.radians(2) or turn > math.radians(172):
            out.append(c)
            continue
        u1, u2 = u1 / l1, u2 / l2
        t = min(max(radius * math.tan(turn / 2), t_min), 0.45 * l1, 0.45 * l2)
        ctr = c + (u1 + u2).normalized() * (t / math.sin(turn / 2))          # 円弧の中心（角の二等分線の上）
        v1, v2 = c + u1 * t - ctr, c + u2 * t - ctr
        n = max(3, math.ceil(math.degrees(turn) / step))
        out += [ctr + v1.slerp(v2, k / n) * v1.length for k in range(n + 1)]        # slerp は向きだけを返す（長さ 1）ので、半径を掛ける
    out.append(P[-1])
    return out


_bend_path = bend


def pipe(name: str, points, radius: float = 0.01, material=None, bend=None, seg=None, cap: bool = True):
    """曲げた管・ホース・配線。道すじの角の点 [(x, y, z), ...] を渡すと、角を円弧でつないだ丸い管にする
    （実物の管と線は、1 点で折れずに R でつながる。qm.tube は角を留め継ぎで折る）。
    bend: 曲げの半径 [m]。省くと太さ（半径）の 4 倍、細い線でも 18 mm。0 で角のまま。ゆるい角は、太さの 3 倍の長さをかけてゆったり曲げる
    seg: まわりの分割の数。省くと太さから決める（qm.seg_for）
    角から円弧の始まりまでは、となりの辺の 0.45 倍までしか取れない。短い辺を続けて段々に下ろすと、折れ線のままになるので、
    「まっすぐ → 角 → まっすぐ」の、長い辺・少ない点で道すじを書く。管の端は、相手の部品の中へ少し入れて終える（端の面を見せない）。
    丸めたあとの道すじ（留め具を並べる・ほかの部品とのすき間を測る）は qm.bend(points, 半径) で取れる"""
    r_b = max(4.0 * radius, 0.018) if bend is None else bend
    pts = _bend_path(points, r_b, 3.0 * radius) if r_b else [Vector(p) for p in points]
    return tube(name, pts, radius=radius, seg=seg or seg_for(radius), cap=cap, material=material)


# ---------------------------------------------------------------- 部品

# メートルねじ（並目）の寸法 [m]。
# s（六角の二面幅）と m（ナットの高さ）は ISO 4032 の値（最大値）。k（ボルト頭の高さ）と pitch（並目ピッチ）は
# ISO 4017 / ISO 261 の参考値（規格で要確認）。ここにない寸法は、bolt / nut の引数で直接指定する
METRIC = {
    "M3":  {"d": 0.003, "s": 0.0055, "m": 0.0024, "k": 0.002,  "pitch": 0.0005},
    "M4":  {"d": 0.004, "s": 0.007,  "m": 0.0032, "k": 0.0028, "pitch": 0.0007},
    "M5":  {"d": 0.005, "s": 0.008,  "m": 0.0047, "k": 0.0035, "pitch": 0.0008},
    "M6":  {"d": 0.006, "s": 0.010,  "m": 0.0052, "k": 0.004,  "pitch": 0.001},
    "M8":  {"d": 0.008, "s": 0.013,  "m": 0.0068, "k": 0.0053, "pitch": 0.00125},
    "M10": {"d": 0.010, "s": 0.016,  "m": 0.0084, "k": 0.0064, "pitch": 0.0015},
    "M12": {"d": 0.012, "s": 0.018,  "m": 0.0108, "k": 0.0075, "pitch": 0.00175},
}


def _spec(size, **over):
    if isinstance(size, str):
        if size.upper() not in METRIC:
            raise ValueError(f"{size} の寸法表がありません（{', '.join(METRIC)}）。d=, s=, m=, k= を数値で指定してください")
        sp = dict(METRIC[size.upper()])
    else:  # 直径を数値で渡したときは、おおよその比率で決める
        d = float(size)
        sp = {"d": d, "s": 1.6 * d, "m": 0.85 * d, "k": 0.65 * d, "pitch": 0.15 * d}
    sp.update({k: v for k, v in over.items() if v is not None})
    return sp


def polygon(n: int, r: float, start: float = 0.0, per_edge: int = 1):
    """正 n 角形の頂点 [(x, y), ...]（r は外接円の半径、反時計回り）。per_edge で各辺を分割する"""
    corners = [(r * math.cos(start + 2 * math.pi * i / n), r * math.sin(start + 2 * math.pi * i / n)) for i in range(n)]
    out = []
    for i in range(n):
        (x0, y0), (x1, y1) = corners[i], corners[(i + 1) % n]
        out += [(x0 + (x1 - x0) * k / per_edge, y0 + (y1 - y0) * k / per_edge) for k in range(per_edge)]
    return out


def airfoil(chord: float = 1.0, thickness: float = 0.12, camber: float = 0.0, camber_pos: float = 0.4, n: int = 12):
    """翼の断面（NACA 4 桁の式）の点 [(u, v), ...]。u は前縁 0 → 後縁 chord、v は厚み方向。点は 2n 個（偶数）。
    camber を負にすると下向きに反った翼（F1 のウイングのように下に押し付ける）になる"""
    def yt(x):
        return 5 * thickness * (0.2969 * math.sqrt(x) - 0.126 * x - 0.3516 * x ** 2 + 0.2843 * x ** 3 - 0.1036 * x ** 4)

    def yc(x):
        m, p = camber, camber_pos
        if m == 0:
            return 0.0
        return m / p ** 2 * (2 * p * x - x * x) if x < p else m / (1 - p) ** 2 * ((1 - 2 * p) + 2 * p * x - x * x)

    xs = [0.5 * (1 - math.cos(math.pi * i / n)) for i in range(n + 1)]   # 前縁・後縁を細かく
    upper = [(x, yc(x) + yt(x)) for x in reversed(xs)]                     # 後縁 → 前縁
    lower = [(x, yc(x) - yt(x)) for x in xs[1:-1]]                         # 前縁の次 → 後縁の手前
    return [(x * chord, y * chord) for x, y in upper + lower]


def helix(r: float, pitch: float, turns: float, per_turn: int = 16, z0: float = 0.0):
    """らせんの点 [(x, y, z), ...]（Z 軸まわり）。qm.tube と組み合わせて、ばね・コイル・ねじの山に"""
    n = max(2, int(round(turns * per_turn)))
    return [(r * math.cos(2 * math.pi * t / per_turn), r * math.sin(2 * math.pi * t / per_turn), z0 + pitch * t / per_turn)
            for t in range(n + 1)]


def _annulus(bm, outer, inner, z0: float, z1: float):
    """同じ点数の外側・内側の輪（2D）で、穴のあいた立体（上下・外壁・内壁）を四角形で作る"""
    O0 = [bm.verts.new((x, y, z0)) for x, y in outer]
    O1 = [bm.verts.new((x, y, z1)) for x, y in outer]
    I0 = [bm.verts.new((x, y, z0)) for x, y in inner]
    I1 = [bm.verts.new((x, y, z1)) for x, y in inner]
    n = len(outer)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((O0[i], O0[j], O1[j], O1[i]))   # 外壁
        bm.faces.new((I0[j], I0[i], I1[i], I1[j]))   # 内壁
        bm.faces.new((O1[i], O1[j], I1[j], I1[i]))   # 上
        bm.faces.new((O0[j], O0[i], I0[i], I0[j]))   # 下


def _mw(ob):
    """オブジェクトの今の置き方（ワールド行列）。親のない物は loc/rot/scale から直接作る
    （view_layer.update() はオブジェクトが何千もあると重いので、なるべく呼ばない）"""
    if ob.parent is None:
        return ob.matrix_basis.copy()
    bpy.context.view_layer.update()
    return ob.matrix_world.copy()


def _place(objects, location=(0, 0, 0), rotate=None):
    """原点を基準に回してから location へ動かす（rotate は度）"""
    objects = objects if isinstance(objects, (list, tuple)) else [objects]
    if rotate:
        pivot(objects, (0, 0, 0), rotate)
    for ob in objects:
        ob.matrix_world = Matrix.Translation(Vector(location)) @ _mw(ob)
    return objects


def ring(name: str, r_out: float, r_in: float, h: float, seg: int = 16, origin: str = "bottom", material=None,
         location=(0, 0, 0), rotate=None):
    """穴のあいた円柱（カラー・座金・管の一部・リム）。Z 方向に高さ h。rotate（度）で向きを変える"""
    bm = bmesh.new()
    z0 = _origin_shift(origin, h)
    _annulus(bm, circle(seg, r_out), circle(seg, r_in), z0, z0 + h)
    ob = obj(name, bm, material)
    return _place(ob, location, rotate)[0]


def nut(name: str, size="M8", s=None, m=None, material=None, location=(0, 0, 0), rotate=None):
    """六角ナット（ISO 4032 の寸法。size は "M3"〜"M12" か直径の数値）。底面の中心が原点、穴は Z 方向"""
    sp = _spec(size, s=s, m=m)
    R = sp["s"] / 2 / math.cos(math.pi / 6)
    bm = bmesh.new()
    _annulus(bm, polygon(6, R, per_edge=2), circle(12, sp["d"] / 2), 0.0, sp["m"])
    return _place(obj(name, bm, material), location, rotate)[0]


def washer(name: str, size="M8", material=None, location=(0, 0, 0), rotate=None):
    """平座金（寸法はおおよそ。内径 ≒ 1.08d、外径 ≒ 2d、厚み ≒ 0.18d）"""
    d = _spec(size)["d"]
    return ring(name, d, d * 0.54, d * 0.18, seg=16, material=material, location=location, rotate=rotate)


def bolt(name: str, size="M8", length: float = 0.03, thread: bool = False, s=None, k=None, material=None,
         location=(0, 0, 0), rotate=None):
    """六角ボルト（頭は上、軸は -Z へ length）。原点は頭の座面の中心。thread=True でねじ山の見た目を付ける。
    寸法は size（"M3"〜"M12" か直径の数値）から。向きは rotate（度）で変える"""
    sp = _spec(size, s=s, k=k)
    d, R = sp["d"], sp["s"] / 2 / math.cos(math.pi / 6)
    bm = bmesh.new()
    hex_pts, circ = polygon(6, R, per_edge=2), circle(12, d / 2)
    top = [bm.verts.new((x, y, sp["k"])) for x, y in hex_pts]
    bot = [bm.verts.new((x, y, 0.0)) for x, y in hex_pts]
    rings = [[bm.verts.new((x, y, 0.0)) for x, y in circ]]
    if thread:
        p = sp["pitch"]
        steps = max(2, int(length / (p / 2)))
        for t in range(1, steps + 1):
            z = -length * t / steps
            rr = d / 2 * (1.0 if t % 2 == 0 else 0.9)
            if t == steps:
                rr = d / 2 * 0.85  # 先端の面取り
            rings.append([bm.verts.new((x * rr / (d / 2), y * rr / (d / 2), z)) for x, y in circ])
    else:
        rings.append([bm.verts.new((x * 0.9, y * 0.9, -length)) for x, y in circ])
        rings.insert(1, [bm.verts.new((x, y, -length + d * 0.1)) for x, y in circ])
    for i in range(12):
        j = (i + 1) % 12
        bm.faces.new((bot[i], bot[j], top[j], top[i]))                  # 頭の側面
        bm.faces.new((bot[j], bot[i], rings[0][i], rings[0][j]))        # 頭の座面
        for A, B in zip(rings, rings[1:]):
            bm.faces.new((A[j], A[i], B[i], B[j]))                      # 軸
    cap_grid(bm, top)
    cap_grid(bm, rings[-1])
    return _place(obj(name, bm, material), location, rotate)[0]


# ---- 板を分ける線：すき間の縁を丸め（ハイライトが入る）、分けた板を少しずらす
def roll_edges(target, index: int, width: float, segments: int = 4, against=None, profile: float = 0.5, skip=None,
               material: int = -1, clamp: bool = True) -> int:
    """材質の番号 index の面（切り口など）と、ほかの面（against を渡せば、その番号の面だけ）のあいだの辺を、幅 width の丸みにする
    （面取りの段の数 segments。profile 0.5 で円弧）。target はオブジェクトか BMesh。material は丸みの面の材質の番号（-1 でとなりの面から）。
    丸みは、つながった辺のまとまりごとにかける。Blender の面取りは、重なりを防ぐために、1 回の面取りの中のいちばんきつい所に合わせて
    全部の丸みを縮める（皮の下の縁の、下を向いた細い帯を含めると、分ける線の丸みが 0 近くまで縮んだ）。
    skip(辺, 相手の面) が True を返す辺は丸めない（見えない帯など、丸みを縮める所を外す）。
    clamp=False で、この重なりの制限を外す（まわりに width より広い余地があると分かっている所だけ。きつい所で外すと、とげが出る）。
    丸めたあと、実際に付いた丸みの幅を測り、width より小さいまとまりを知らせる。戻り値は丸めたまとまりの数"""
    from mathutils.kdtree import KDTree
    own = not isinstance(target, bmesh.types.BMesh)
    bm = bmesh.new() if own else target
    if own:
        bm.from_mesh(target.data)

    def rim(e):
        if len(e.link_faces) != 2:
            return False
        fa, fb = e.link_faces
        if (fa.material_index == index) == (fb.material_index == index):
            return False
        o = fb if fa.material_index == index else fa
        return (against is None or o.material_index in against) and not (skip and skip(e, o))

    edges = [e for e in bm.edges if rim(e)]
    at = {}
    for e in edges:
        for v in e.verts:
            at.setdefault(v, []).append(e)
    groups, seen = [], set()
    for e in edges:                                  # 辺の並びの順にたどる（毎回同じ結果になる）
        if e in seen:
            continue
        seen.add(e)
        stack, g = [e], []
        while stack:
            x = stack.pop()
            g.append(x)
            for v in x.verts:
                for y in at[v]:
                    if y not in seen:
                        seen.add(y)
                        stack.append(y)
        groups.append(g)
    small = []
    for g in groups:
        g = [e for e in g if e.is_valid]
        if not g:
            continue
        segs = [(e.verts[0].co.copy(), e.verts[1].co.copy()) for e in g]
        before = set(bm.verts)
        bmesh.ops.bevel(bm, geom=g, offset=width, offset_type="OFFSET", segments=segments, profile=profile,
                        affect="EDGES", clamp_overlap=clamp, material=material)
        # 付いた丸みの幅：面取りで増えた頂点の、もとの辺からのいちばん遠い距離
        pts = []
        for a, b in segs:
            n = max(1, int((b - a).length / (width * 0.25)))
            pts += [a.lerp(b, i / n) for i in range(n + 1)]
        kd = KDTree(len(pts))
        for i, p in enumerate(pts):
            kd.insert(p, i)
        kd.balance()
        got = max((kd.find(v.co)[2] for v in bm.verts if v not in before), default=0.0)
        if got < width * 0.9:
            small.append((got, segs[0][0]))
    if small:
        name = target.name if own else "（BMesh）"
        small.sort(key=lambda q: q[0])
        txt = "、".join(f"{w * 1000:.1f} mm @ {tuple(round(c * 1000) for c in p)}" for w, p in small[:6])
        print(f"注意: {name} の縁の丸みが、{len(small)} か所のまとまりで {width * 1000:.1f} mm より小さい（{txt}。"
              f"切る面の近くの短い辺が、丸みを縮めている。skip で外すか、切る位置をずらす）")
    if own:
        bm.to_mesh(target.data)
        bm.free()
    return len(groups)


def panel_line(target, cutters, width: float = 0.0025, segments: int = 4, profile: float = 0.5, index=None, skip=None, against=None,
               clamp: bool = True):
    """板を分ける線：cutters（すき間の形。幅 2〜3 mm の薄い箱など）で target を切り、すき間の縁を幅 width の丸みにする。
    単純に切り落とした縁は、刃物で切ったように見える。縁が丸いと、そこに細い光の筋が入り、板の分け目らしく見える。
    すき間の壁と丸みの面は、となりの面の材質にする（index を渡すと、その番号にする）。skip・against・clamp は qm.roll_edges と同じ
    （厚い殻の外の面だけを丸めるときは、外の面の番号を against に渡す）。
    丸みを大きく取るには、切る面から width より近くに、ほかの辺を置かない。ほかの切り口とつながる縁は、つながった全体の中の
    きつい所で丸みが縮むので、分ける線を先に切って丸め、ほかの切り口はあとで切る。戻り値は target"""
    cutters = cutters if isinstance(cutters, (list, tuple)) else [cutters]
    k = max((p.material_index for p in target.data.polygons), default=0) + 1
    for o in cutters:
        for p in o.data.polygons:
            p.material_index = k
    cut(target, cutters)
    bm = bmesh.new()
    bm.from_mesh(target.data)
    roll_edges(bm, k, width, segments, against, profile, skip=skip, material=k, clamp=clamp)
    if index is not None:
        for f in bm.faces:
            if f.material_index == k:
                f.material_index = index
    else:
        todo = [f for f in bm.faces if f.material_index == k]
        while todo:                                  # すき間の壁と丸みの面に、となりの面の材質を移す
            left = []
            for f in todo:
                nb = [g.material_index for e in f.edges for g in e.link_faces if g.material_index != k]
                if nb:
                    f.material_index = max(set(nb), key=nb.count)
                else:
                    left.append(f)
            if len(left) == len(todo):
                for f in left:
                    f.material_index = 0
                break
            todo = left
    bm.to_mesh(target.data)
    bm.free()
    return target


def _loose_parts(me):
    """頂点が辺でつながった塊ごとの、頂点の番号のリスト"""
    parent = list(range(len(me.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for e in me.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        if a != b:
            parent[a] = b
    parts = {}
    for i in range(len(me.vertices)):
        parts.setdefault(find(i), []).append(i)
    return list(parts.values())


def nudge_shells(target, step, reference=None, direction=None, carry=(), reach: float = 0.006, lip=None):
    """分けた板（target の中の、つながっていない塊）を、板ごとに少しずらす。きっちりそろった板の分け目は CG らしく見え、
    0.3〜1 mm ほどの段があると、実物の板の合わせ目らしく見える。
    step：塊の中心（ワールドの Vector）を受けて、ずらす長さ（メートル）を返す関数。
    reference（切る前のなめらかな面。オブジェクトかメッシュ）を渡すと、頂点ごとに、いちばん近い面の向き（外向き）へずらす（曲がった板が
    面に沿って浮く）。direction（向き）を渡すと、その向きへまっすぐずらす。
    carry：いっしょに動かす部品（板に付くねじ・金具）。その中の塊ごとに、reach より近い板に付いているとみなし、その板と同じだけ動かす。
    lip：板の縁の反り（関数。点 p と塊の中心 c を受けて、そこで足す長さ（メートル）を返す）。分け目の近くだけ板の縁を少し浮かせると、
    分け目の両側で映り込みが切れて、段が見えるようになる（平行にずらすだけでは、映り込みがつながって見えない）。反りの分だけ、面の向きも傾ける。
    頂点の位置だけを動かす（面の向きの書き込みは保つ。lip のときは、書き込んだ向きを反りの分だけ傾けて書き直す）。戻り値は [(塊の中心, ずらした長さ), ...]"""
    from mathutils.bvhtree import BVHTree
    from mathutils.interpolate import poly_3d_calc
    if reference is None and direction is None:
        raise ValueError("qm.nudge_shells には reference か direction を渡す")
    if reference is not None:
        src = reference.data if hasattr(reference, "data") else reference
        ref = src.copy()
        if hasattr(reference, "matrix_world"):
            ref.transform(_mw(reference))
        RV = [v.co.copy() for v in ref.vertices]
        RN = [v.normal.copy() for v in ref.vertices]
        RF = [tuple(q.vertices) for q in ref.polygons]
        rtree = BVHTree.FromPolygons(RV, RF)
        RFN = [q.normal.copy() for q in ref.polygons]
        bpy.data.meshes.remove(ref)
        # 見本の面の向きを、相手の外の面にそろえる（見本を鏡写しで作ると、向きが裏返る）
        tm = target.data
        TM = _mw(target)
        TR = TM.to_3x3()
        ttree = BVHTree.FromPolygons([TM @ v.co for v in tm.vertices], [tuple(q.vertices) for q in tm.polygons])
        vote = 0.0
        for i in range(0, len(RF), max(1, len(RF) // 400)):
            c = sum((RV[j] for j in RF[i]), Vector()) / len(RF[i])
            hit = ttree.find_nearest(c)
            if hit[0] is not None:
                vote += (TR @ tm.polygons[hit[2]].normal).dot(RFN[i])
        if vote < 0:
            RN = [-n for n in RN]

        def along(p):
            loc, nor, i, _ = rtree.find_nearest(p)
            w = poly_3d_calc([RV[j] for j in RF[i]], loc)
            n = sum((RN[j] * wi for j, wi in zip(RF[i], w)), Vector())
            return n.normalized() if n.length > 1e-9 else nor
    else:
        dvec = Vector(direction).normalized()

        def along(p):
            return dvec

    me = target.data
    M = _mw(target)
    Mi = M.inverted()
    W = [M @ v.co for v in me.vertices]
    NW = M.to_3x3().inverted().transposed()          # 面の向きを、部品の中 → ワールドへ
    cn0 = [(NW @ Vector(q.vector)).normalized() for q in me.corner_normals] if lip is not None else None
    shells, out = [], []
    cen = [None] * len(W)
    for part in _loose_parts(me):
        c = sum((W[i] for i in part), Vector()) / len(part)
        d = float(step(c))
        shells.append((part, d, c))
        out.append((c, d))
        for i in part:
            cen[i] = c
            e = d + (lip(W[i], c) if lip is not None else 0.0)
            if e:
                me.vertices[i].co = Mi @ (W[i] + along(W[i]) * e)
    if lip is not None:                              # 反りの分だけ面の向きを傾ける（面 z = f(x, y) の向きは (-fx, -fy, 1)）
        h, grad = 0.0005, {}
        axes = (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
        new = []
        for li, lp in enumerate(me.loops):
            vi = lp.vertex_index
            g = grad.get(vi)
            if g is None:
                p, c = W[vi], cen[vi]
                g = Vector([(lip(p + a * h, c) - lip(p - a * h, c)) / (2 * h) for a in axes])
                grad[vi] = g
            n = cn0[li]
            new.append((n - (g - n * g.dot(n))).normalized() if g.length > 1e-9 else n)
        me.normals_split_custom_set([tuple((NW.inverted() @ n).normalized()) for n in new])
    me.update()
    if not carry:
        return out
    trees = []
    for part, d, c in shells:                        # 板ごとの、動かす前の面（ねじがどの板に付いているかを決める）
        ps = set(part)
        fs = [tuple(q.vertices) for q in me.polygons if q.vertices[0] in ps]
        trees.append((BVHTree.FromPolygons(W, fs) if fs else None, d, c))
    for ob in (carry if isinstance(carry, (list, tuple)) else [carry]):
        cm = ob.data
        CM = _mw(ob)
        CMi = CM.inverted()
        CW = [CM @ v.co for v in cm.vertices]
        for part in _loose_parts(cm):
            best, bd, bp, bc = None, reach, None, None
            for t, d, c in trees:
                if t is None:
                    continue
                for i in part:
                    hit = t.find_nearest(CW[i], bd)
                    if hit[0] is not None and hit[3] <= bd:
                        best, bd, bp, bc = d, hit[3], hit[0], c
            if best is not None:
                best += lip(bp, bc) if lip is not None else 0.0
            if best:
                mv = along(bp) * best
                for i in part:
                    cm.vertices[i].co = CMi @ (CW[i] + mv)
        cm.update()
    return out


# ---- 切ったあとの面の筋を消す：切る前のなめらかな面の向きを写す
def transfer_normals(target, reference, tol: float = 0.0003, angle: float = 8.0, sharp: float | None = 65.0, blend: float = 60.0) -> int:
    """target の面のうち、reference（切る前のなめらかな面。オブジェクトかメッシュ）に載っている面の角に、reference の面の向きを写す
    （カスタム法線）。穴・へこみ・分ける線を切ると、まわりの四角が細長い三角に割れて、頂点ごとに平均した向きがばらつき、
    光の当たる面に筋が見える。切る前の面の向きを写すと、切ったあとも面は切る前のとおりなめらかに光る。
    載っている面：頂点がみな reference から tol（メートル）以内で、面の向きが angle 度以内。へこみ・縁・内の面はそのまま。
    sharp（度）は reference の折り目の角度（それより鋭い辺は折り目のまま）。blend（度）：写した面ととなり合う面（縁の丸み・へこみの縁）の、
    共有する頂点の角も、向きの差が blend 度以内なら同じ向きにする（丸みが、外の面から折れ目なしに始まる）。0 で外す。
    reference は書き換えない。戻り値は写した面の数"""
    from mathutils.bvhtree import BVHTree
    from mathutils.interpolate import poly_3d_calc
    src = reference.data if hasattr(reference, "data") else reference
    ref = src.copy()
    if hasattr(reference, "matrix_world"):
        ref.transform(_mw(reference))
    ref.transform(_mw(target).inverted())          # target の中の座標で比べる
    ref.shade_smooth()
    if sharp is not None:
        ref.set_sharp_from_angle(angle=math.radians(sharp))
    V = [v.co.copy() for v in ref.vertices]
    F = [tuple(q.vertices) for q in ref.polygons]
    rn = [c.vector.copy() for c in ref.corner_normals]
    rf = [q.normal.copy() for q in ref.polygons]
    rl = [list(q.loop_indices) for q in ref.polygons]
    tree = BVHTree.FromPolygons(V, F)
    me = target.data
    out = [c.vector.copy() for c in me.corner_normals]
    cs, done, moved = math.cos(math.radians(angle)), 0, set()
    for q in me.polygons:
        c, new = q.center, []
        for li, vi in zip(q.loop_indices, q.vertices):
            co = me.vertices[vi].co
            if tree.find_nearest(co)[3] > tol:
                break
            loc, _, idx, _ = tree.find_nearest(co + (c - co) * 0.03)   # 面の内へ少し寄せて、折り目のどちら側の面かを決める
            d = q.normal.dot(rf[idx])
            if abs(d) < cs:
                break
            w = poly_3d_calc([V[j] for j in F[idx]], loc)
            nv = sum((rn[l] * wi for l, wi in zip(rl[idx], w)), Vector()).normalized()
            new.append((li, nv if d > 0 else -nv))
        else:
            for li, nv in new:
                out[li] = nv
            done += 1
            moved.add(q.index)
    if blend:
        at = {}
        for q in me.polygons:
            if q.index in moved:
                for li, vi in zip(q.loop_indices, q.vertices):
                    at.setdefault(vi, Vector())
                    at[vi] += out[li]
        cb = math.cos(math.radians(blend))
        for q in me.polygons:
            if q.index in moved:
                continue
            for li, vi in zip(q.loop_indices, q.vertices):
                if vi in at and at[vi].length > 1e-9:
                    nv = at[vi].normalized()
                    if q.normal.dot(nv) > cb:
                        out[li] = nv
    me.shade_smooth()
    me.normals_split_custom_set([tuple(v) for v in out])
    bpy.data.meshes.remove(ref)
    return done


# ---- へこみに座るねじ（外の板のねじ・ビス）：板に皿の形のへこみを切り、その底にねじの頭を置く
def screw_size(d: float, k=None, depth=None):
    """ねじの頭の直径 d から、頭の高さ k・へこみの深さ depth・へこみの底の半径を決める → (k, depth, r_floor)。
    既定は、低い丸い頭（k = 0.25 d）が、面より少し沈む深さ（k + 0.05 d）"""
    k = 0.25 * d if k is None else k
    depth = k + 0.05 * d if depth is None else depth
    return k, depth, 0.65 * d


def _seat_axes(n, turn: float = 0.0):
    """法線 n に直角な 2 本の軸（u × v = n）。turn（度）で n のまわりに回す"""
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = (ref - n * ref.dot(n)).normalized()
    v = n.cross(u)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return u * c + v * s, v * c - u * s


def seats(target, points, outward=None):
    """ねじの座（面の上の点と、外向きの法線の組）を探す：points（面の近くの点）ごとに、target の面のいちばん近い点と、その面の法線。
    outward（向き）を渡すと、法線をその側へそろえる（開いた板・面の向きが分からない部品に）。→ [(点, 法線), ...]"""
    from mathutils.bvhtree import BVHTree
    bm = bmesh.new()
    bm.from_mesh(target.data)
    bm.transform(_mw(target))
    tree = BVHTree.FromBMesh(bm)
    out = []
    for p in points:
        loc, nor, _, _ = tree.find_nearest(Vector(p))
        n = nor.normalized()
        if outward is not None and n.dot(Vector(outward)) < 0:
            n = -n
        out.append((loc.copy(), n))
    bm.free()
    return out


def recess_cutter(seats, d: float, depth=None, k=None, material_index=None, name: str = "_recess"):
    """ねじの座に、皿の形のへこみを切るための形（全部の座の分を 1 つの部品に）。qm.cut(相手, qm.recess_cutter(...)) で引く。
    へこみは、平らな底（半径 0.65 d）→ 45 度の壁 → 浅い角度の縁（面との角がやわらかくなる）。material_index を渡すと、
    切る形の面にその番号を付ける（切り口の面を、あとで見分けたいとき）"""
    k, depth, rf = screw_size(d, k, depth)
    lift = max(depth, 0.3 * d)                       # 面の外へ出す高さ（曲がった面でも、縁まで切れるように）
    r1 = rf + 0.75 * depth
    prof = [(rf, -depth), (r1, -0.25 * depth), (r1 + (0.25 * depth + lift) * 2.5, lift)]
    seg = seg_for(prof[-1][0])
    bm = bmesh.new()
    for p, n in seats:
        p, n = Vector(p), Vector(n).normalized()
        u, v = _seat_axes(n)
        rings = [[bm.verts.new(p + n * a + (u * math.cos(2 * math.pi * i / seg) + v * math.sin(2 * math.pi * i / seg)) * r)
                  for i in range(seg)] for r, a in prof]
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        for A, B in zip(rings, rings[1:]):
            for i in range(seg):
                j = (i + 1) % seg
                bm.faces.new((A[i], A[j], B[j], B[i]))
    ob = obj(name, bm)
    if material_index is not None:
        for f in ob.data.polygons:
            f.material_index = material_index
    return ob


def recess(target, seats, d: float, depth=None, k=None):
    """target の、ねじの座の所に、皿の形のへこみを切る（ブーリアン。qm.cad() のモデルで使う）。戻り値は target"""
    return cut(target, recess_cutter(seats, d, depth, k))


def screws(name: str, seats, d: float, depth=None, k=None, head: str = "slot", material=None, turn=None):
    """ねじの頭を、座に並べる（全部で 1 つの部品）。頭は面から depth だけ沈めて置く（qm.recess のへこみの底に座る。depth=0 で面の上）。
    head："slot"（すり割り）・"cross"（十字）・"hex"（六角の穴）。turn は頭の向き（度。数か、座ごとのリスト）で、
    書かなければ 1 本ずつ向きを変える（締めたねじは、溝の向きがそろわない）。短い軸が、相手の中へ入る"""
    k, depth, _ = screw_size(d, k, depth)
    r, sd, w = d / 2, 0.5 * k, 0.2 * d               # 頭の半径・溝の深さ・溝の幅
    seg = 24 if head == "hex" else max(16, seg_for(r))
    bm = bmesh.new()

    def prism(P, pts, a0, a1):                       # 外形（反時計回り）を a0〜a1 に押し出した立体
        lo = [bm.verts.new(P(x, y, a0)) for x, y in pts]
        hi = [bm.verts.new(P(x, y, a1)) for x, y in pts]
        bm.faces.new(list(reversed(lo)))
        bm.faces.new(hi)
        for i in range(len(pts)):
            j = (i + 1) % len(pts)
            bm.faces.new((lo[i], lo[j], hi[j], hi[i]))

    for i, (p, n) in enumerate(seats):
        p, n = Vector(p), Vector(n).normalized()
        t = (i * 47.0) % 180.0 if turn is None else (turn[i] if isinstance(turn, (list, tuple)) else turn)
        u, v = _seat_axes(n, t)
        o = p - n * depth                            # 座面（へこみの底）
        P = lambda x, y, a, o=o, u=u, v=v, n=n: o + u * x + v * y + n * a
        prism(P, circle(12, 0.3 * d), -0.6 * d, 0.02 * d)                    # 相手の中へ入る軸
        prism(P, circle(seg, r), 0.0, k - sd)                                # 頭の下の半分
        top0 = k - sd - 0.05 * k
        if head == "hex":                            # 六角の穴：外は丸、内は六角の輪
            outer, inner = circle(seg, r * 0.97), polygon(6, 0.3 * d / math.cos(math.pi / 6), per_edge=seg // 6)
            O0, O1 = [bm.verts.new(P(x, y, top0)) for x, y in outer], [bm.verts.new(P(x, y, k)) for x, y in outer]
            I0, I1 = [bm.verts.new(P(x, y, top0)) for x, y in inner], [bm.verts.new(P(x, y, k)) for x, y in inner]
            for a in range(seg):
                b = (a + 1) % seg
                bm.faces.new((O0[a], O0[b], O1[b], O1[a]))
                bm.faces.new((I0[b], I0[a], I1[a], I1[b]))
                bm.faces.new((O1[a], O1[b], I1[b], I1[a]))
                bm.faces.new((O0[b], O0[a], I0[a], I0[b]))
        else:                                        # 溝の両わき（すり割り：2 つの弓の形。十字：4 つの扇の形）の山
            a0 = math.asin(w / 2 / (r * 0.97))
            m = seg // (4 if head == "cross" else 2)
            for q in range(4 if head == "cross" else 2):
                if head == "cross":
                    b0, b1 = math.pi / 2 * q + a0, math.pi / 2 * (q + 1) - a0
                    mid = math.pi / 2 * q + math.pi / 4
                    pts = [(w / 2 * math.sqrt(2) * math.cos(mid), w / 2 * math.sqrt(2) * math.sin(mid))]
                else:
                    b0, b1 = math.pi * q + a0, math.pi * (q + 1) - a0
                    pts = []
                pts += [(r * 0.97 * math.cos(b0 + (b1 - b0) * j / m), r * 0.97 * math.sin(b0 + (b1 - b0) * j / m)) for j in range(m + 1)]
                prism(P, pts, top0, k)
    return obj(name, bm, material)


def recessed_screws(name: str, target, points, d: float, depth=None, k=None, head: str = "slot", material=None, outward=None, turn=None):
    """外の板のねじを、ひとまとめに作る：points（面の近くの点）から座を探し（qm.seats）、target にへこみを切り（qm.recess）、
    その底にねじの頭を並べる（qm.screws）。→ ねじの部品。板に載せただけのねじは、貼ったように見える（へこみの底に座らせる）"""
    ss = seats(target, points, outward)
    recess(target, ss, d, depth, k)
    return screws(name, ss, d, depth, k, head, material, turn)


def gear(name: str, teeth: int = 20, module: float = 0.002, width: float = 0.01, bore=None, material=None,
         location=(0, 0, 0), rotate=None):
    """平歯車（歯は台形で近似）。基準円の直径 = module × teeth、歯先 +module、歯底 -1.25×module。
    bore は軸穴の半径（省略時は歯底の円の 3 割）。Z 方向に厚み width、底面が原点"""
    rp = module * teeth / 2
    ra, rf = rp + module, rp - 1.25 * module
    rb = bore if bore is not None else rf * 0.3
    a = 2 * math.pi / teeth
    outer, inner = [], []
    for i in range(teeth):
        c = i * a
        for frac, rr in ((-0.25, rf), (-0.12, ra), (0.12, ra), (0.25, rf)):
            ang = c + frac * a
            outer.append((rr * math.cos(ang), rr * math.sin(ang)))
            inner.append((rb * math.cos(ang), rb * math.sin(ang)))
    bm = bmesh.new()
    _annulus(bm, outer, inner, 0.0, width)
    return _place(obj(name, bm, material), location, rotate)[0]


def bevel_gear(name: str, teeth: int = 30, module: float = 0.004, face: float = 0.02, pitch_angle: float = 45.0,
               material=None, location=(0, 0, 0), rotate=None):
    """かさ歯車（歯は台形で近似）。軸は Z、外側の端（ヒール）が z=0 で、頂点（軸どうしの交点）は +Z 側。
    pitch_angle は基準円すいの角度（度）。直交する 2 枚なら、角度の和を 90 にし、
    ピニオンは atan(z1/z2)、ギアは 90 - それ。基準円の半径 = module × teeth / 2"""
    rp = module * teeth / 2
    g = math.radians(pitch_angle)
    A = rp / math.sin(g)                        # 円すい距離（頂点までの長さ）
    s = max(0.2, (A - face) / A)                # つま先（内側の端）の縮み
    a = 2 * math.pi / teeth
    ra, rf = rp + module, rp - 1.25 * module
    ring = []
    for i in range(teeth):
        for frac, rr in ((-0.25, rf), (-0.12, ra), (0.12, ra), (0.25, rf)):
            ang = i * a + frac * a
            ring.append((rr * math.cos(ang), rr * math.sin(ang)))
    dz = face * math.cos(g)
    secs = [[(x, y, 0.0) for x, y in ring], [(x * s, y * s, dz) for x, y in ring]]
    ob = loft(name, secs, material=material)
    return _place(ob, location, rotate)[0]


def ball_bearing(name: str, d_in: float, d_out: float, width: float, balls: int = 10, material=None,
                 location=(0, 0, 0), rotate=None):
    """玉軸受（内輪・外輪・玉）。軸は Z、中心が原点。戻り値 [内輪, 外輪, 玉...]"""
    ri, ro = d_in / 2, d_out / 2
    t = (ro - ri) * 0.22
    inner = ring(f"{name}_Inner", ri + t, ri, width, seg=24, origin="center", material=material)
    outer = ring(f"{name}_Outer", ro, ro - t, width, seg=24, origin="center", material=material)
    pr, br = (ri + ro) / 2, (ro - ri - 2 * t) / 2 * 1.02   # 玉は内輪・外輪に少し触れる大きさ
    parts = [inner, outer]
    for k in range(balls):
        ang = 2 * math.pi * k / balls
        parts.append(quad_sphere(f"{name}_Ball{k + 1}", 2 * br, n=2, material=material,
                                 location=(pr * math.cos(ang), pr * math.sin(ang), 0)))
    return _place(parts, location, rotate)


def flange(name: str, r_in: float, r_out: float, thickness: float, bolts: int = 4, bolt_size="M8",
           material=None, bolt_material=None, location=(0, 0, 0), rotate=None):
    """フランジ（穴あきの円盤）と、上面の円周に並べたボルト。戻り値は [フランジ, ボルト...]"""
    seg = max(16, bolts * 4)
    fl = ring(name, r_out, r_in, thickness, seg=seg, material=material)
    rc = (r_in + r_out) / 2
    parts = [fl]
    for i in range(bolts):
        ang = 2 * math.pi * (i + 0.5) / bolts
        parts.append(bolt(f"{name}_Bolt_{i + 1}", bolt_size, length=thickness, material=bolt_material or material,
                          location=(rc * math.cos(ang), rc * math.sin(ang), thickness)))
    return _place(parts, location, rotate)


def wheel(name: str, radius: float = 0.33, width: float = 0.22, rim_radius=None, spokes: int = 5,
          tire_material=None, rim_material=None, location=(0, 0, 0), rotate=None):
    """車輪（タイヤ・リム・ハブ・スポーク）。軸は Z、中心が原点。車に付けるなら rotate=(90, 0, 0) で軸を Y に。
    戻り値は [タイヤ, リム, ハブ, スポーク...]"""
    rr = rim_radius or radius * 0.62
    hw, c = width / 2, min(width, radius - rr) * 0.25
    prof = [(rr, -hw * 0.9), (radius - c, -hw), (radius, -hw + c), (radius, hw - c), (radius - c, hw), (rr, hw * 0.9)]
    # 断面の各辺を分けて、なめらかに
    dense = []
    for i in range(len(prof)):
        (r0, z0), (r1, z1) = prof[i], prof[(i + 1) % len(prof)]
        dense += [(r0 + (r1 - r0) * t / 2, z0 + (z1 - z0) * t / 2) for t in range(2)]
    tire = lathe(f"{name}_Tire", dense, seg=32, closed=True, material=tire_material)
    rim = ring(f"{name}_Rim", rr, rr * 0.9, width * 0.85, seg=32, origin="center", material=rim_material)
    hub = cylinder(f"{name}_Hub", rr * 0.28, width * 0.5, seg=16, origin="center", material=rim_material)
    parts = [tire, rim, hub]
    if spokes:
        sp = box(f"{name}_Spoke_1", (rr * 0.66, rr * 0.16, width * 0.18), origin="center",
                 location=(rr * 0.28 + rr * 0.31, 0, 0), material=rim_material)
        parts += radial(sp, spokes)
    return _place(parts, location, rotate)


# ---------------------------------------------------------------- 配置と仕上げ

def pivot(objects, point, rotate=(0, 0, 0)):
    """オブジェクトを、point を中心に回す（度、X→Y→Z の順）。蝶番で開くふた、傾けた脚などに"""
    objects = objects if isinstance(objects, (list, tuple)) else [objects]
    p = Vector(point)
    rot = (Matrix.Rotation(math.radians(rotate[2]), 4, "Z") @ Matrix.Rotation(math.radians(rotate[1]), 4, "Y")
           @ Matrix.Rotation(math.radians(rotate[0]), 4, "X"))
    m = Matrix.Translation(p) @ rot @ Matrix.Translation(-p)
    for ob in objects:                # 置いたばかりの位置（loc/rot/scale）から回す
        ob.matrix_world = m @ _mw(ob)
    return objects


def orient(objects, origin=(0, 0, 0), x_axis=(1, 0, 0), z_axis=(0, 0, 1)):
    """原点に作った部品を、origin へ動かし、部品の X 軸を x_axis、Z 軸を z_axis の向きにする。
    （z_axis は x_axis に直交するよう自動で直す。棒・ダンパー・ロッドエンドを 2 点の間に据えるときに）"""
    objects = objects if isinstance(objects, (list, tuple)) else [objects]
    x = Vector(x_axis).normalized()
    z = Vector(z_axis)
    z = (z - x * z.dot(x))
    if z.length < 1e-9:
        z = x.orthogonal()
    z.normalize()
    y = z.cross(x)
    m = Matrix(((x.x, y.x, z.x, 0), (x.y, y.y, z.y, 0), (x.z, y.z, z.z, 0), (0, 0, 0, 1)))
    m = Matrix.Translation(Vector(origin)) @ m
    for ob in objects:
        ob.matrix_world = m @ _mw(ob)
    return objects


def copy(ob, name: str, location=None, rotate=None, scale=None):
    """オブジェクトを複製する（メッシュも別に持つ）。rotate は度"""
    new = ob.copy()
    new.data = ob.data.copy()
    new.name = new.data.name = name
    bpy.context.scene.collection.objects.link(new)
    if location is not None:
        new.location = location
    if rotate is not None:
        new.rotation_euler = [math.radians(a) for a in rotate]
    if scale is not None:
        new.scale = scale
    return new


def array(ob, count: int, offset, name: str | None = None):
    """直線に並べて複製する（ob を含めて count 個）。offset は 1 個ごとのずれ (dx, dy, dz)。戻り値は全部のリスト"""
    out = [ob]
    base = Vector(ob.location)
    label = re.sub(r"_1$", "", name or ob.name)
    for k in range(1, count):
        out.append(copy(ob, f"{label}_{k + 1}", location=tuple(base + Vector(offset) * k)))
    return out


def radial(ob, count: int, center=(0, 0, 0), axis: str = "Z", name: str | None = None):
    """center を通る軸のまわりに、等間隔に並べて複製する（ob を含めて count 個）。スポーク・ボルト円・花びらなどに"""
    base = re.sub(r"_1$", "", name or ob.name)
    out = [ob]
    for k in range(1, count):
        c = copy(ob, f"{base}_{k + 1}")
        rot = [0, 0, 0]
        rot["XYZ".index(axis.upper())] = 360 * k / count
        pivot(c, center, rot)
        out.append(c)
    return out


def mirror(ob, axis: str = "X", about: float = 0.0, name: str | None = None):
    """左右反転した複製を作る（axis 方向に、座標 about の面で反転）。形はメッシュに焼き込み、面の向きも直す"""
    new = copy(ob, name or (ob.name[:-2] + "_R" if ob.name.endswith("_L") else ob.name + "_Mirror"))
    me = new.data
    me.transform(_mw(ob))
    new.matrix_world = Matrix.Identity(4)
    i = "XYZ".index(axis.upper())
    flip = Matrix.Identity(4)
    flip[i][i] = -1
    me.transform(Matrix.Translation(Vector([about if k == i else 0 for k in range(3)])) @ flip
                 @ Matrix.Translation(Vector([-about if k == i else 0 for k in range(3)])))
    me.flip_normals()
    me.update()
    return new


def bevel(ob, width: float = 0.01, segments: int = 2, angle: float = 30.0):
    """角を丸める（Bevel モディファイア。angle 度より鋭い辺だけ）"""
    md = ob.modifiers.new("Bevel", "BEVEL")
    md.width, md.segments, md.limit_method = width, segments, "ANGLE"
    md.angle_limit = math.radians(angle)
    return ob


def subsurf(ob, levels: int = 1):
    """なめらかにする（Subdivision Surface。面が 4^levels 倍になる）"""
    md = ob.modifiers.new("Subdivision", "SUBSURF")
    md.levels = md.render_levels = levels
    return ob


def solidify(ob, thickness: float = 0.01):
    """板に厚みを付ける（Solidify モディファイア）"""
    md = ob.modifiers.new("Solidify", "SOLIDIFY")
    md.thickness = thickness
    return ob


def expect(target: str = "*", size=None, floating: bool = False, tol: float = 0.03):
    """仕上がりの寸法を宣言しておくと、サーバーが実際の寸法と照合する。
    target: オブジェクト名か "*"（全体）/ size: (幅X, 奥行Y, 高さZ)。分からない方向は None
    floating=True: 地面にも他の部品にも接していなくてよい（吊り下げる物など）/ tol: 許す差（割合）"""
    sc = bpy.context.scene
    items = json.loads(sc.get("qm_expect", "[]"))
    items.append({"target": target, "size": list(size) if size else None, "floating": floating, "tol": tol})
    sc["qm_expect"] = json.dumps(items)


def catalog(key: str, title: str, description: str = "", parts=None, labels=None, group: str = "", view: str = "front",
            context=None, section=None, left: str = "-X", explode=None):
    """図鑑の項目を登録する（ビューアーの「図鑑」ページで 1 項目 = 1 枚の図になる）。
    key: 項目の識別名（英数字） / title: 見出し（日本語でよい） / description: 説明文 / group: 章（例 "足まわり"）
    parts: この項目に入るオブジェクトの名前、または名前の先頭（例 ["Gearbox", "Clutch_"]）
    labels: 引き出し線を付ける部品 {"オブジェクト名（または先頭）": "表示する名前", ...}。同じ名前のオブジェクトがあればそれだけを指す
    view: 等角図をどこから見るか。"front"（右前の上、既定）/ "rear"（右後ろの上）/ "front-left" / "rear-left"。
    "-under" を付けると下から見る（"front-under" など。時計の受けや車の床下のように、裏の側を見せたい部品）
    （ステアリングホイールのように、見せたい面が後ろ = +Y を向いている部品は "rear"）
    context: 位置の目安として薄く描く周りの部品（名前か先頭）。配管・配線・センサーのように細かく散らばった部品に
    section: 断面図を足す。"X" / "Y" / "Z"（部品の中央で切る）か ("Y", 位置[m])。切り口は斜線で、部品ごとに向きを変える。
    切り口が正しく塗れるのは閉じたメッシュ（穴のない立体）だけ。小さい部品の切り口ほど上に描く（ケースの中の歯車が見える）
    left: 等角図の見出しの「左」の向き。"-X"（既定）か "+X"。前を -Y にして左を +X に置いたモデルは "+X" にすると、
    見出しの左右がモデルの左右と合う（view の "-left" は、どちらでもカメラを -X 側に置く）
    explode: 分解図を足す。{"名前か先頭": (dx, dy, dz)（メートル）, ...}。部品を組み立ての向きにずらした等角図を、もとの位置からの
    点線と引き出し線つきで描く。1 つの部品に複数の先頭が当たるときは、長い（くわしい）先頭のずらし方を使う。書いていない部品は動かさない"""
    sc = bpy.context.scene
    items = json.loads(sc.get("qm_catalog", "[]"))
    items = [i for i in items if i["key"] != key]
    items.append({"key": key, "title": title, "description": description, "group": group,
                  "parts": list(parts or []), "labels": dict(labels or {}), "view": view,
                  "context": list(context or []), "section": list(section) if isinstance(section, (list, tuple)) else section,
                  "left": left, "explode": {k: [float(c) for c in v] for k, v in (explode or {}).items()}})
    sc["qm_catalog"] = json.dumps(items, ensure_ascii=False)


MM = 0.001  # ミリをメートルに直す係数。寸法をミリで書くときに 120 * qm.MM のように使う


# ---------------------------------------------------------------- ブーリアン（立体の足し算・引き算）
# 鋳物の中の通路（ポート・ウォータージャケット・クランク室）や、ボルト穴・軸の穴を実物どおりにあけるときに使う。
# 結果の面は多角形・三角形が混ざる（CAD のデータと同じ）。使うときはスクリプトで qm.cad() を呼び、四角形の検査を外す


def _shells(bm):
    """面でつながった殻ごとの面のリスト（連結成分）"""
    seen, out = set(), []
    for f in bm.faces:
        if f in seen:
            continue
        seen.add(f)
        stack, comp = [f], []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for g in e.link_faces:
                    if g not in seen:
                        seen.add(g)
                        stack.append(g)
        out.append(comp)
    return out


def _orient_shells(bm) -> None:
    """面の向きを、殻ごとに外向きにそろえる。ほかの殻の中に入っている殻（中に閉じた空洞）は、材料の外＝空洞の中を向くよう
    逆にする（全体に recalc_face_normals をかけると、空洞の面まで外向きになり、体積が外側＋空洞になって、あとのブーリアンが
    空洞を材料とみなす）。殻の数が多いとき（13 以上）は、入れ子を調べずにそろえるだけ"""
    from mathutils.bvhtree import BVHTree
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    comps = _shells(bm)
    if len(comps) < 2 or len(comps) > 12:
        return
    trees = []
    for comp in comps:
        verts = sorted({v for f in comp for v in f.verts}, key=lambda v: v.index)
        index = {v: i for i, v in enumerate(verts)}
        trees.append(BVHTree.FromPolygons([v.co.copy() for v in verts], [[index[v] for v in f.verts] for f in comp], all_triangles=False))
    d = Vector((1.0, 0.0127, 0.0071)).normalized()
    size = max(max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts) for i in range(3)) or 1.0
    eps = size * 1e-6
    for i, comp in enumerate(comps):
        p0 = comp[0].calc_center_median()
        depth = 0
        for j, t in enumerate(trees):
            if j == i:
                continue
            n, pos = 0, p0
            while n < 200:
                h = t.ray_cast(pos, d)
                if h[0] is None:
                    break
                n += 1
                pos = h[0] + d * eps
            depth += n % 2
        if depth % 2 == 1:                       # 奇数個の殻の中にある ＝ 空洞（または空洞の中の島の外側の殻ではない）
            bmesh.ops.reverse_faces(bm, faces=comp)


def _boolean(target, others, op: str):
    others = [o for o in (others if isinstance(others, (list, tuple)) else [others]) if o is not None]
    if not others:
        return target
    col = bpy.data.collections.new("_qm_bool")
    bpy.context.scene.collection.children.link(col)
    for o in others:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
    mod = target.modifiers.new("qm_bool", "BOOLEAN")
    mod.operation = op
    mod.solver = "EXACT"
    mod.operand_type = "COLLECTION"
    mod.collection = col
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(target.evaluated_get(dg))
    old = target.data
    if len(me.polygons) == 0 and len(old.polygons) > 0 and op != "INTERSECT":
        # ブーリアンが失敗して形が消えた（道すじが折り返す管など）。元の形のまま残し、知らせる
        print(f"注意: {target.name} のブーリアン（{op}）に失敗したので、元の形のまま残しました")
        bpy.data.meshes.remove(me)
        target.modifiers.remove(mod)
        me = None
    else:
        # 評価した形には、ほかのモディファイア（厚み付け・面取りなど）も焼き込まれている。二重にかからないよう全部外す
        for md in list(target.modifiers):
            target.modifiers.remove(md)
    if me is None:
        for o in others:
            m_ = o.data
            bpy.data.objects.remove(o)
            if m_ and m_.users == 0:
                bpy.data.meshes.remove(m_)
        bpy.data.collections.remove(col)
        return target
    # ブーリアンが残す、ごく近い頂点とつぶれた面を片づける（検査で「重なった頂点」「つぶれた面」にならないように）
    bm = bmesh.new()
    bm.from_mesh(me)
    if bm.verts:
        size = max(max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts) for i in range(3)) or 1.0
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=size * 2e-5)
        bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=size * 2e-5)
        loose = [e for e in bm.edges if not e.link_faces]           # 面につながらない辺と頂点も消す
        if loose:
            bmesh.ops.delete(bm, geom=loose, context="EDGES")
        lv = [v for v in bm.verts if not v.link_edges]
        if lv:
            bmesh.ops.delete(bm, geom=lv, context="VERTS")
        _orient_shells(bm)
    bm.to_mesh(me)
    bm.free()
    target.data = me
    me.name = target.name
    if old.users == 0:
        bpy.data.meshes.remove(old)
    for o in others:
        m = o.data
        bpy.data.objects.remove(o)
        if m and m.users == 0:
            bpy.data.meshes.remove(m)
    bpy.data.collections.remove(col)
    return target


def cut(target, cutters):
    """target から cutters（オブジェクトかリスト）の形を引く。cutters は消える。戻り値は target"""
    return _boolean(target, cutters, "DIFFERENCE")


def union(target, others):
    """target に others を足して 1 つの部品にする。others は消える"""
    return _boolean(target, others, "UNION")


def intersect(target, other):
    """target と other の重なった所だけを残す（部品を平面で 2 つに分けるときなど）。other は消える"""
    return _boolean(target, other, "INTERSECT")


# ---------------------------------------------------------------- 丸みでつなぐ（フィレット）

class _Surf:
    """部品の面（ワールドの座標）：いちばん近い点・面の向き・なめらかな面の向き（角の法線を補間）・厚み（内へ光線）"""

    def __init__(self, ob):
        from mathutils.bvhtree import BVHTree
        me = ob.data.copy()                     # なめらかな面の向き：35 度より鋭い角は角のまま（カスタム法線があれば、それ）
        if not me.has_custom_normals:
            me.shade_smooth()
            me.set_sharp_from_angle(angle=math.radians(35))
        me.calc_loop_triangles()
        mw = ob.matrix_world
        nm = mw.to_3x3().inverted_safe().transposed()
        self.co = [mw @ v.co for v in me.vertices]
        self.tris = [tuple(lt.vertices) for lt in me.loop_triangles]
        cn = me.corner_normals
        self.tn = [tuple((nm @ cn[i].vector).normalized() for i in lt.loops) for lt in me.loop_triangles]
        self.mat = [me.polygons[lt.polygon_index].material_index for lt in me.loop_triangles]
        self.tree = BVHTree.FromPolygons(self.co, self.tris, all_triangles=True)
        # 鋭い角（35 度より）の辺。丸みが角のすぐそばに当たると、平らな面とほぼ重なる面ができて、あとのブーリアンで辺が壊れる
        from mathutils.kdtree import KDTree
        sharp = [e for e in me.edges if e.use_edge_sharp] if not me.has_custom_normals else []
        self.edges = [(self.co[e.vertices[0]], self.co[e.vertices[1]]) for e in sharp]
        self.half = max(((a - b).length / 2 for a, b in self.edges), default=0.0)
        self.kd = KDTree(len(self.edges))
        for i, (a, b) in enumerate(self.edges):
            self.kd.insert((a + b) / 2, i)
        self.kd.balance()
        bpy.data.meshes.remove(me)

    def near(self, p, dist=1e9):
        return self.tree.find_nearest(p, dist)

    def smooth_normal(self, p, dist=1e9):
        """p にいちばん近い点の、なめらかな面の向きと距離（元の部品の角の法線を、三角形の中で補間する）"""
        from mathutils.interpolate import poly_3d_calc
        q, _, i, d = self.tree.find_nearest(p, dist)
        if q is None:
            return None, None
        a, b, c = (self.co[k] for k in self.tris[i])
        w = poly_3d_calc([a, b, c], q)
        n = sum((self.tn[i][k] * w[k] for k in range(3)), Vector())
        return (n.normalized() if n.length > 1e-12 else n), d

    def edge_dist(self, q, limit):
        """q から鋭い角の辺までの距離（limit まで）"""
        from mathutils.geometry import intersect_point_line
        best = limit
        for _, i, _ in self.kd.find_range(q, limit + self.half):
            a, b = self.edges[i]
            h, t = intersect_point_line(q, a, b)
            h = a if t < 0 else b if t > 1 else h
            best = min(best, (q - h).length)
        return best

    def depth(self, q, g, limit):
        """面の点 q から内（-g）へ、反対側の面までの距離（limit まで）"""
        h = self.tree.ray_cast(q - g * (limit * 1e-4), -g, limit)
        return (h[3] if h[0] is not None else limit)


def _ball(SA, SB, p, r, tol):
    """p（交わる線の上の点）のそばで、2 つの面の両方から外へ r 離れた点（転がる球の中心）を探す。
    戻り値 (中心, A の接点, B の接点, A の外向き, B の外向き)。見つからなければ None"""
    qa, na, _, _ = SA.near(p)
    qb, nb, _, _ = SB.near(p)
    if qa is None or qb is None:
        return None
    k = na.dot(nb)
    if k < -0.9:                                # 面がほぼ向かい合う（薄い所の裏表）
        return None
    c = p + (na + nb) * (r / (1.0 + k))
    for _ in range(16):
        qa, fa, _, _ = SA.near(c)
        qb, fb, _, _ = SB.near(c)
        ga, gb = c - qa, c - qb
        sa, sb = ga.length, gb.length
        ga = ga / sa if sa > 1e-12 else fa.copy()
        gb = gb / sb if sb > 1e-12 else fb.copy()
        if ga.dot(fa) < 0:                      # 中心が A の中：符号付きの距離はマイナス、外向きは逆
            sa, ga = -sa, -ga
        if gb.dot(fb) < 0:
            sb, gb = -sb, -gb
        ea, eb = r - sa, r - sb
        if abs(ea) < tol and abs(eb) < tol:
            if (qa - p).length > 6 * r or (qb - p).length > 6 * r:
                return None
            if ga.dot(fa) < 0.97 or gb.dot(fb) < 0.97:     # 球が面ではなく角（部品の端の縁）に当たっている
                return None
            if SA.edge_dist(qa, 0.3 * r) < 0.3 * r or SB.edge_dist(qb, 0.3 * r) < 0.3 * r:   # 接点が鋭い角のすぐそば
                return None
            return c, qa, qb, ga, gb
        k = ga.dot(gb)
        det = 1.0 - k * k
        if det < 1e-8:
            return None
        st = ga * ((ea - k * eb) / det) + gb * ((eb - k * ea) / det)
        if st.length > r:
            st *= r / st.length
        c = c + st
    return None


def _seam_chains(U, SA, SB, eps):
    """和（U）の辺のうち、片側の面が A だけの上、もう片側の面が B だけの上にある辺（交わる線）を、つながった線（点の並び）に
    まとめる（A と B の面が同じ平面で重なった所の辺は、両側の面がどちらの上にもあるので選ばない）。戻り値 [(点の並び, 輪か)]"""
    mw = U.matrix_world
    me = U.data
    co = [mw @ v.co for v in me.vertices]
    ona = [SA.near(p, eps * 4)[0] is not None for p in co]     # 頂点は面の上にちょうど乗る（多角形の真ん中は曲面から外れる）
    onb = [SB.near(p, eps * 4)[0] is not None for p in co]
    side = [(all(ona[i] for i in f.vertices), all(onb[i] for i in f.vertices)) for f in me.polygons]
    adj, ef = {}, {}
    for f in me.polygons:
        for k in f.edge_keys:
            ef.setdefault(k, []).append(f.index)
    for (a, b), fs in ef.items():
        if len(fs) != 2:
            continue
        (a1, b1), (a2, b2) = side[fs[0]], side[fs[1]]
        if (a1 and not b1 and b2 and not a2) or (a2 and not b2 and b1 and not a1):
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)
    used, out = set(), []

    def walk(s, n):
        line = [s, n]
        used.add(frozenset((s, n)))
        while len(adj[line[-1]]) == 2:
            a, b = adj[line[-1]]
            nx = b if a == line[-2] else a
            key = frozenset((line[-1], nx))
            if key in used:
                break
            used.add(key)
            line.append(nx)
        return line
    for s in [v for v in adj if len(adj[v]) != 2]:         # 端と分かれ目から
        for n in adj[s]:
            if frozenset((s, n)) not in used:
                out.append(([co[i] for i in walk(s, n)], False))
    for s in adj:                                          # 残りは輪
        for n in adj[s]:
            if frozenset((s, n)) not in used:
                line = walk(s, n)
                if line[0] == line[-1]:
                    out.append(([co[i] for i in line[:-1]], True))
                else:
                    out.append(([co[i] for i in line], False))
    return out


def _open_edges(me, box=None) -> int:
    """2 枚の面に挟まれていない辺の数（閉じた立体なら 0）。box=(最小, 最大)（部品の中の座標）なら、その中の辺だけ数える"""
    n = [0] * len(me.edges)
    for p in me.polygons:
        for k in p.loop_indices:
            n[me.loops[k].edge_index] += 1
    if box is None:
        return sum(1 for c in n if c != 2)
    lo, hi = box
    out = 0
    for e, c in zip(me.edges, n):
        if c != 2:
            q = (me.vertices[e.vertices[0]].co + me.vertices[e.vertices[1]].co) / 2
            out += all(lo[i] <= q[i] <= hi[i] for i in range(3))
    return out


def _volume(me) -> float:
    bm = bmesh.new()
    bm.from_mesh(me)
    v = bm.calc_volume(signed=True)
    bm.free()
    return v


def _resample(pts, loop, step):
    seg = list(zip(pts, pts[1:] + ([pts[0]] if loop else [])))
    L = sum((b - a).length for a, b in seg)
    if L < 1e-9:
        return []
    n = max(2 if not loop else 6, math.ceil(L / step))
    targets = [L * k / n for k in range(n if loop else n + 1)]
    out, acc, i = [], 0.0, 0
    for t in targets:
        while i < len(seg) - 1 and acc + (seg[i][1] - seg[i][0]).length < t:
            acc += (seg[i][1] - seg[i][0]).length
            i += 1
        a, b = seg[i]
        ln = (b - a).length
        out.append(a.lerp(b, min(1.0, (t - acc) / ln)) if ln > 1e-12 else a.copy())
    return out


_BITE = 0.01      # 丸みの立体の円弧の半径を大きくする割合（面に約 8 度で食い込む）


def fillet(target, other, radius, seg: int = 8, step=None, taper: float = 0.5, normals: bool = True, material_index=None):
    """target と other を足して 1 つの部品にし、2 つの面が交わる線（継ぎ目）に、半径 radius の丸みを付ける（CAD のフィレット）。
    丸みは、両方の面に接しながら継ぎ目に沿って転がる球の通った跡で、どちらの面にもなめらかにつながる（面の向きが連続）。
    継ぎ目は和の結果から自動で探す（光線の向きや断面の位置を手で決めなくてよい）。
    - radius：半径（メートル）か、継ぎ目の上の点（Vector）を受けて半径を返す関数（0 を返した所には付けない）
    - seg：丸みの円弧の分割数（偶数）。step：継ぎ目に沿った断面の間隔（既定は半径の 1/3）
    - taper：半径を変えるときの、継ぎ目の長さあたりの変わり方の上限（0.5 なら長さ 1 で半径 0.5）。付けない所の手前や、
      球が収まらない所（面が向かい合う薄い所・曲がりのきつい所）では半径を少しずつ小さくし、端は部品の中へ沈めて終える
    - normals：書き出しの面の向き（カスタム法線）を、元の 2 つの面と丸みの正しい向きにする（ブーリアンの細い三角形で陰が乱れない）
    - material_index：丸みの面のマテリアルの番号（既定は、target のとなりの面と同じ）
    球が面ではなく部品の縁（鋭い角）に当たる所・接する面の向きが飛ぶ所・丸みの形が自分と交わる所は、半径を小さくしてやり直す。
    それでも付けられない所は付けずに、出力に「注意」と出す。粗い格子（球の面が 10 mm を超えるなど）では、継ぎ目に少し陰が出る
    other は消える。戻り値は target（qm.cad() と一緒に使う）"""
    from mathutils.interpolate import poly_3d_calc
    from mathutils.bvhtree import BVHTree
    seg = max(2, seg + seg % 2)
    bpy.context.view_layer.update()                         # 作ったばかりの部品の位置（matrix_world）を確かにする
    SA, SB = _Surf(target), _Surf(other)
    size = max((max(p[i] for p in SA.co + SB.co) - min(p[i] for p in SA.co + SB.co)) for i in range(3)) or 1.0
    eps = size * 1e-5
    rfun = radius if callable(radius) else (lambda p, r=float(radius): r)
    union(target, other)
    chains = _seam_chains(target, SA, SB, eps)
    arcs, solids = [], []                                   # 面の向きに使う円弧の帯、足す丸みの立体（断面の並び・輪か・材質）
    for pts, loop in chains:
        r_max = max((rfun(p) for p in pts), default=0.0)
        if r_max <= 0:
            continue
        stp = step or r_max / 3
        P = _resample(pts, loop, stp)
        n = len(P)
        if n < 2:
            continue
        T = [((P[(i + 1) % n] if loop or i < n - 1 else P[i]) - (P[i - 1] if loop or i > 0 else P[i])).normalized() for i in range(n)]
        rr = [max(0.0, rfun(p)) for p in P]
        r_min = max(r_max * 0.02, eps * 20)
        for attempt in range(10):
            # 半径を決める → 球の中心 → 隣どうしの断面を調べる → 丸みの立体を組んで、自分と交わらないかを調べる。
            # だめな所は半径を小さくしてやり直す（球が収まらない所・曲がりのきつい所・薄い所）
            for _ in range(2 if loop else 1):               # 半径の変わり方をならす（前から・後ろから）
                for i in (range(n) if loop else range(1, n)):
                    rr[i] = min(rr[i], rr[i - 1] + taper * stp)
                for i in (range(n - 1, -1, -1) if loop else range(n - 2, -1, -1)):
                    rr[i] = min(rr[i], rr[(i + 1) % n] + taper * stp)
            S = [_ball(SA, SB, P[i], rr[i], rr[i] * 1e-3) if rr[i] >= r_min else None for i in range(n)]
            bad = {i for i in range(n) if rr[i] >= r_min and S[i] is None}
            for i in range(n - (0 if loop else 1)):
                j = (i + 1) % n
                if not (S[i] and S[j]):
                    continue
                if S[i][3].dot(S[j][3]) < 0.7 or S[i][4].dot(S[j][4]) < 0.7:
                    bad |= {i, j}                           # 接する面の向きが飛んだ（薄い所で裏の面へ移った）
                    continue
                for t in (0.0, 0.5, 1.0):                   # 隣の円弧と交わる（継ぎ目の曲がりが半径よりきつい）
                    pa = S[i][0] + (S[i][1].lerp(S[i][2], t) - S[i][0]).normalized() * rr[i]
                    pb = S[j][0] + (S[j][1].lerp(S[j][2], t) - S[j][0]).normalized() * rr[j]
                    if (pb - pa).dot(T[i]) <= 0.05 * stp:
                        bad |= {i, j}
                        break
            if not bad:
                secs = [_fillet_section(SA, SB, P[i], rr[i], S[i], seg) if S[i] is not None and rr[i] >= r_min else None
                        for i in range(n)]
                built = []
                for run, whole in _runs(secs, loop):
                    ss = [secs[i][0] for i in run]
                    idx = list(run)
                    if not whole:
                        # 端：断面を中の点へ縮めた断面を足して、丸みを小さくすぼめて終える（端の半径は taper で小さくして
                        # ある）。部品の中へ沈める形は、薄い所（翼の後ろの縁など）で反対側の面を突き抜け、和が狂った
                        ends = [[secs[i][0][0] + T[i] * (sgn * stp * 0.3) + (q - secs[i][0][0]) * 0.05 for q in secs[i][0]]
                                for i, sgn in ((run[0], -1), (run[-1], 1))]          # 縮める先は断面の中の点（両方の部品の中）
                        ss = [ends[0]] + ss + [ends[1]]
                        idx = [run[0]] + idx + [run[-1]]
                    built.append((ss, whole, idx))
                    bad |= _self_hits(ss, whole, idx)
                if not bad:
                    break
            for i in bad:
                rr[i] = rr[i] * 0.6 if rr[i] * 0.6 >= r_min else 0.0
        else:
            print(f"注意: {target.name} の継ぎ目の一部に丸みを付けられませんでした（球が収まる半径が見つからない）")
            continue
        for ss, whole, idx in built:
            mats = [secs[i][2] for i in idx]
            mi = material_index if material_index is not None else max(set(mats), key=mats.count)
            solids.append((ss, whole, mi, min(rr[i] for i in idx)))
        arcs += [(secs[i][1], S[i][0]) for i in range(n) if secs[i] is not None]
    # 丸みの立体を 1 つずつ足す。辺が壊れた・体積が減った（立体が自分と交わって和が狂った）ときは、足さずに知らせる
    # 面がほぼ重なる所のブーリアンの結果は、わずかな違いで変わる（同じ形でも、動かす環境で成功したり失敗したりした）。
    # 失敗したら、立体を半径の 0.3% だけずらして足し直す（3 回まで）
    for ss, whole, mat, r_lo in solids:
        for shift in (Vector(), Vector((1, 0.31, 0.17)), Vector((-0.23, 1, 0.41)), Vector((0.29, -0.37, 1))):
            d = shift.normalized() * (r_lo * 0.003) if shift.length else shift
            w = loft("_fillet", [[tuple(q + d) for q in s] for s in ss], closed=True, cap=not whole, loop=whole)
            for mt in target.data.materials:                # target と同じマテリアルの並び（無いと、和で空の枠が足され、番号がずれた）
                w.data.materials.append(mt)
            for f in w.data.polygons:
                f.material_index = mat
            keep = target.data.copy()
            # 辺の壊れは、丸みの立体のまわりだけで数える（ほかの所に前からある壊れた辺は、ブーリアンのたびに数が少し変わる）
            inv = target.matrix_world.inverted_safe()
            pts = [inv @ q for s_ in ss for q in s_]
            pad = r_lo * 3 + 1e-6
            box = (Vector([min(q[i] for q in pts) - pad for i in range(3)]), Vector([max(q[i] for q in pts) + pad for i in range(3)]))
            bad0, vol0, ptr = _open_edges(target.data, box), _volume(target.data), target.data.as_pointer()
            union(target, w)
            same = target.data.as_pointer() == ptr
            failed = same or _open_edges(target.data, box) > bad0 or _volume(target.data) < vol0 * (1 - 1e-4)
            if failed and not same:
                broken = target.data
                target.data = keep
                bpy.data.meshes.remove(broken)
                keep.name = target.name
            else:
                bpy.data.meshes.remove(keep)
            if not failed:
                break
        else:
            print(f"注意: {target.name} の丸みの一部（{len(ss)} 断面）を足せませんでした")
    if normals and arcs:
        _fillet_normals(target, SA, SB, arcs, eps)
    return target


def _fillet_section(SA, SB, p, r, ball, seg):
    """丸みの立体の断面 [A と B の中の点, A の中, 円弧（面に食い込む）…, B の中] と、面の向きに使う接する円弧、材質の番号"""
    c, qa, qb, ga, gb = ball
    u, v = (qa - c).normalized(), (qb - c).normalized()
    ang = u.angle(v) if u.dot(v) < 0.999999 else 0.0

    def along(t, R):                                        # 円弧の上の点（t = 0 が A の接点、1 が B の接点。外へも伸ばせる）
        d = (u * math.sin((1 - t) * ang) + v * math.sin(t * ang)) / math.sin(ang) if ang > 1e-3 else u.lerp(v, t).normalized()
        return c + d * R
    # 面の向きに使う円弧：実際に見える円弧（半径を _BITE だけ大きくした円弧の、両方の面から出ている所。面と約 8 度で交わる）に、
    # 端で元の面の向きにちょうど合い、間はなめらかに回る向きを持たせる（交わる線で陰が切れない）
    # （曲がった面では交わる所が少しずれるので、接点まで伸ばし、交わる所より外は元の面の向きにする）
    t0 = min(0.25, math.acos(1 / (1 + _BITE)) / ang) if ang > 1e-3 else 0.0
    ts = sorted(set([j / seg for j in range(seg + 1)] + [t0, 1 - t0]))
    # 端の向きは、元の部品のなめらかな面の向き（格子の平らな面の向きに合わせると、多角形の円柱で、面ごとに陰がぎざぎざになった）
    na, nb = SA.smooth_normal(qa)[0], SB.smooth_normal(qb)[0]
    na = na if na is not None and na.length > 0.5 else ga
    nb = nb if nb is not None and nb.length > 0.5 else gb
    w = na.angle(nb) if na.dot(nb) < 0.999999 else 0.0

    def nrm(t):
        t = min(1.0, max(0.0, (t - t0) / (1 - 2 * t0)))
        return (na * math.sin((1 - t) * w) + nb * math.sin(t * w)) / math.sin(w) if w > 1e-3 else na.lerp(nb, t).normalized()
    true_arc = [(along(t, r * (1 + _BITE)), nrm(t)) for t in ts]
    # 立体に使う円弧は、半径を _BITE だけ大きくして、両方の面に約 8 度の角度で食い込ませる（ちょうど接する形のままだと、
    # 面の格子と円弧の弦がほぼ重なり、ブーリアンが細い面を残して辺が壊れる）。端は接点の向きで止める（そこは面の
    # r × _BITE だけ内。接点より先まで伸ばすと、円は面の外へ戻り、丸みの外の縁に小さな段ができた）
    arc = [along(j / seg, r * (1 + _BITE)) for j in range(seg + 1)]
    lim = min((qa - p).length, (qb - p).length) * 0.4 + r * 0.05      # 中の点は、面の手前の薄い所を突き抜けない深さ
    da = min(lim, r * 0.35, SA.depth(qa, ga, r * 2) * 0.3)
    db = min(lim, r * 0.35, SB.depth(qb, gb, r * 2) * 0.3)
    pin = p - (ga + gb).normalized() * min(da, db)
    return [pin, arc[0] - ga * da, *arc, arc[-1] - gb * db], true_arc, SA.mat[SA.near(qa)[2]]


def _runs(secs, loop):
    """断面のある所の続き [(番号の並び, 輪をひと回りしているか)]"""
    n = len(secs)
    runs, cur = [], []
    for i in range(n):
        if secs[i] is None:
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append(i)
    if cur:
        runs.append(cur)
    if loop and len(runs) == 1 and len(runs[0]) == n:
        return [(runs[0], True)]
    if loop and len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == n - 1:
        runs[0] = runs.pop() + runs[0]                     # 輪の始めと終わりをつなぐ
    return [(r, False) for r in runs if len(r) >= 2]


def _self_hits(ss, whole, idx):
    """断面の並びをつないだ立体が自分と交わる所の、断面の番号（idx の値）の集まり（となりどうしの面は数えない）"""
    from mathutils.bvhtree import BVHTree
    m = len(ss[0])
    bm = bmesh.new()
    rings = [[bm.verts.new(q) for q in s] for s in ss]
    owner = []
    pairs = list(range(len(ss) - 1)) + ([len(ss) - 1] if whole else [])
    for k in pairs:
        A, B = rings[k], rings[(k + 1) % len(ss)]
        for i in range(m):
            j = (i + 1) % m
            try:
                bm.faces.new((A[i], A[j], B[j], B[i]))
                owner.append(k)
            except ValueError:
                pass
    if not whole:
        for k in (0, len(ss) - 1):
            try:
                bm.faces.new(rings[k])
                owner.append(k)
            except ValueError:
                pass
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    hits = set()
    for a, b in tree.overlap(tree):
        if a >= b:
            continue
        fa, fb = bm.faces[a], bm.faces[b]
        if set(fa.verts) & set(fb.verts):
            continue
        for k in (owner[a], owner[b]):
            hits |= {idx[k], idx[(k + 1) % len(idx)]}
    bm.free()
    return hits


def _fillet_normals(ob, SA, SB, arcs, eps):
    """書き出しの面の向き：丸みの面の上の頂点は、球の中心へ向かう向き（丸みの内側が部品の外）。元の 2 つの面の上の頂点は、
    元の部品のなめらかな面の向き。どれでもない頂点（ほかの所）は、ふつうの向き（35 度より鋭い角は角のまま）"""
    from mathutils.bvhtree import BVHTree
    from mathutils.interpolate import poly_3d_calc
    co, tris, nor = [], [], []
    for a, b in zip(arcs, arcs[1:]):
        (pa, ca), (pb, cb) = a, b
        if (ca - cb).length > 4 * ((pa[0][0] - ca).length + (pb[0][0] - cb).length):
            continue                                       # 別の線の断面どうし
        base = len(co)
        co += [q for q, _ in pa] + [q for q, _ in pb]
        nor += [n for _, n in pa] + [n for _, n in pb]
        m = len(pa)
        for j in range(m - 1):
            tris += [(base + j, base + j + 1, base + m + j + 1), (base + j, base + m + j + 1, base + m + j)]
    tree = BVHTree.FromPolygons(co, tris, all_triangles=True) if tris else None
    me = ob.data
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(35))
    mw = ob.matrix_world
    inv = mw.to_3x3().transposed()                           # ワールドの向き → 部品の中の向き（回転と同じ大きさの拡大まで）
    tol = eps * 50
    tol_arc = tol + _BITE * max(((a[0][0] - c).length for a, c in arcs), default=0.0)
    cur = [c.vector.copy() for c in me.corner_normals]
    out = []
    for p in me.polygons:
        cen = mw @ p.center
        for li in p.loop_indices:
            q0 = mw @ me.vertices[me.loops[li].vertex_index].co
            q = q0.lerp(cen, 0.002)                        # 頂点から面の真ん中へ少し寄せる（角のどちらの面の側かが分かる）
            best = None
            if tree is not None:
                h, _, i, d = tree.find_nearest(q, tol_arc)
                if h is not None:
                    w = poly_3d_calc([co[k] for k in tris[i]], h)
                    best = (d, sum((nor[tris[i][k]] * w[k] for k in range(3)), Vector()))
            for S in (SA, SB):
                n, d = S.smooth_normal(q, tol)
                if n is not None and (best is None or d < best[0] - eps):
                    best = (d, n)
            n = (inv @ best[1]).normalized() if best is not None and best[1].length > 1e-9 else None
            out.append(n if n is not None and n.dot(cur[li]) > 0.5 else cur[li])
    me.normals_split_custom_set(out)


def cad(on: bool = True):
    """CAD のように作る（ブーリアンを使う）モデルでは、四角形の検査（Nゴン・三角形の割合）を外す。
    閉じているか・法線の向き・重なった頂点などの検査はそのまま"""
    bpy.context.scene["qm_cad"] = bool(on)


def units(u: str = "mm"):
    """報告の単位を切り替える（"mm" か "cm"）。モデル自体の単位はメートルのまま"""
    if u not in ("mm", "cm"):
        raise ValueError('units は "mm" か "cm"')
    bpy.context.scene["qm_units"] = u


HELP = """qm（四角ポリゴン主体のモデリング用の関数。run_script の中でそのまま使える。Z が上、メートル単位）

形を作る（どれもオブジェクトを返す。material は qm.material(...) の戻り値か、そのリスト）
- qm.box(name, size=(w, d, h), segs=(nx, ny, nz), origin="bottom"|"center", material, location, bevel=幅)
- qm.cylinder(name, r, h, seg=16, rows=1, axis="Z"|"X"|"Y", origin="bottom", material, location)   フタも四角形の格子
- qm.lathe(name, [(半径, 高さ), ...], seg=16, cap=True, material)   Z 軸まわりの回転体（壺・瓶・脚・取っ手の玉など）
- qm.loft(name, [断面の輪, ...], closed=True, cap=True, material)   断面（同じ点数の [(x,y,z),...]）を順につなぐ
- qm.tube(name, [(x,y,z), ...], radius=0.02 または点ごとのリスト, seg=8)   線に沿った管（取っ手・パイプ・つる）。角は留め継ぎで折れる
- qm.pipe(name, [(x,y,z), ...], radius=0.01, bend=None, seg=None)   曲げた管・ホース・配線。角の点だけを書けば、角を円弧（R）でつなぐ
    （実物の管と線は 1 点で折れない）。bend は曲げの半径（省くと太さの 4 倍、細い線でも 18 mm）、seg は省くと太さから決まる。
    短い辺を続けると半径が取れず折れ線のままになるので、長い辺・少ない点で書く。端は相手の部品の中へ少し入れる。
    qm.bend(点の列, 半径) は丸めたあとの点の列だけを返す（留め具を並べる・すき間を測る）。qm.seg_for(半径) は円の分割の数（太さから）
- qm.sweep(name, 道すじ[(x,y,z),...], 断面[(u,v),...], up=(0,0,1), closed_path=False)   断面を道すじに沿って並べる。
    closed_path=True で輪（箱に巻く帯・額縁）。角は留め継ぎ。断面 u は道すじの横、v は up 方向
- qm.quad_sphere(name, size=直径 または (X,Y,Z), n=4, origin="center"|"bottom")   四角形だけの球・楕円体
- qm.cap_grid(bm, [BMVert の輪])   自分で組んだ bmesh の穴を四角形の格子でふさぐ（頂点数は偶数に）
- qm.obj(name, bm, material)   自分で組んだ bmesh をオブジェクトにする（法線もそろえる）
- 点の補助: qm.circle(n, r) → [(x,y)...]、qm.arc(r, 開始角, 終了角, 分割数) → [(x,y)...]（度）、
    qm.polygon(n, r, per_edge=1) 正多角形、qm.helix(r, pitch, turns) らせん（qm.tube と組んでばね・コイル）、
    qm.airfoil(chord, thickness=0.12, camber=0) 翼の断面 [(u,v)...]（qm.loft で翼・羽根・プロペラに）

部品（寸法付き。どれも四角形だけの閉じた立体。rotate=(rx,ry,rz) 度で向きを変える）
- qm.bolt(name, "M8", length=0.03, thread=False)   六角ボルト。原点は頭の座面、軸は -Z へ。"M3"〜"M12"、または直径の数値
- qm.panel_line(target, cutters, width=0.0025, segments=4)   板を分ける線：すき間の形で切り、すき間の縁を丸める（光の筋が入る）。
  丸みを大きく取るには、切る面から width より近くに、ほかの辺を置かない。縁を丸めるだけなら qm.roll_edges(target, 材質の番号, width)
- qm.nudge_shells(target, step, reference=None, direction=None, carry=(), lip=None)   分けた板を、板ごとに少しずらす（0.3〜1 mm の段が、実物の
  合わせ目らしく見える）。step は塊の中心 → 長さの関数。reference（切る前の面）で面に沿って浮かせる。carry のねじ・金具も同じだけ動く。
  lip（点と塊の中心 → 足す長さの関数）で、分け目の近くだけ板の縁を反らせると、分け目の両側で映り込みが切れて段が見える（面の向きも傾ける）
- qm.transfer_normals(target, reference, tol=0.0003, angle=8, sharp=65)   切ったあとの面の筋を消す：穴・へこみ・分ける線を切る前に
  qm.copy で写しを取っておき、切ったあとで渡すと、切る前の面に載っている面に、切る前のなめらかな面の向きを写す（カスタム法線）
- qm.material(name, color, metal, rough, finish="metallic_paint")   仕上げ：candy_paint・metallic_paint・gloss_paint・textured_plastic・rubber・leather・
  brushed・cast・braided・clear_glass・engraved（彫りの模様）・tire（タイヤのゴム）。ビューアーの「高品質」で、細かい凹凸・粗さのむら・金属の粒・クリア層・光を通すガラスになる（UV は要らない）。
  edge=半径（メートル）：高品質の絵で、角をその半径で丸く見せる（形は変えない。ブーリアンで作った複雑な外形の面取りの代わりに。角に細い光の筋が入る）
- qm.recessed_screws(name, target, [(x,y,z), ...], d=0.008, head="slot")   外の板のねじ：面の近くの点から座を探し、target に皿の形のへこみを切って、
  その底にねじの頭を並べる（板に載せただけのねじは、貼ったように見える）。head は "slot"・"cross"・"hex"。qm.cad() のモデルで使う。
  分けて使うとき：qm.seats(target, points, outward=None) → [(点, 法線)...]、qm.recess(target, seats, d)（へこみを切る）、
  qm.recess_cutter(seats, d)（切る形だけ）、qm.screws(name, seats, d)（頭だけ。depth=0 で面の上）、qm.screw_size(d) → (頭の高さ, 深さ, 底の半径)
- qm.nut(name, "M8") / qm.washer(name, "M8")   六角ナット（ISO 4032 の寸法） / 平座金（おおよその寸法）
- qm.ring(name, r_out, r_in, h, seg=16)   穴のあいた円柱（カラー・管の一部・リム）
- qm.gear(name, teeth=20, module=0.002, width=0.01, bore=None)   平歯車（基準円の直径 = module × teeth）
- qm.bevel_gear(name, teeth, module, face, pitch_angle)   かさ歯車（直交 2 枚は角度の和 90。頂点は +Z 側）
- qm.ball_bearing(name, d_in, d_out, width, balls=10)   玉軸受（内輪・外輪・玉）→ リスト
- qm.flange(name, r_in, r_out, thickness, bolts=4, bolt_size="M8")   フランジとボルト → [フランジ, ボルト...]
- qm.wheel(name, radius=0.33, width=0.22, spokes=5, rotate=(90,0,0))   タイヤ・リム・ハブ・スポーク → リスト
- qm.lathe(..., closed=True)   断面を閉じた輪として回す（タイヤ・Oリング・ドーナツ）

置く・仕上げる
- qm.pivot(objs, point=(x,y,z), rotate=(rx,ry,rz))   point を軸に回す（蝶番のふた・傾けた脚。度）
- qm.orient(objs, origin, x_axis, z_axis)   原点に作った部品を、origin に、X 軸・Z 軸を指定の向きにして据える
- qm.copy(ob, name, location=, rotate=, scale=)   複製（左右の脚など）
- qm.array(ob, count, offset=(dx,dy,dz))   直線に並べる / qm.radial(ob, count, center=, axis="Z")   円周に並べる
- qm.mirror(ob, axis="X", about=0.0)   反転した複製（左右対称の部品。名前が _L なら _R になる）
- qm.bevel(ob, width, segments=2) / qm.subsurf(ob, levels=1) / qm.solidify(ob, thickness)
- qm.material(name, color=(r,g,b), metal=, rough=, tile=画像1枚のメートル, alpha=)

確かめる
- qm.expect("Body", size=(0.9, 0.55, 0.42))   寸法を宣言 → サーバーが照合して、違えば問題として返す
- qm.expect("*", size=(None, None, 1.2))   全体の高さだけ宣言、のようにも書ける
- qm.expect("Lamp", floating=True)   宙に浮いていてよい部品（それ以外は浮いていると指摘される）
- qm.expect("*", floating=True)   全体が地面に接していなくてよい（タイヤを外した図面用など）。部品どうしのつながりは引き続き見る
- qm.catalog(key, title, description, parts=[名前や先頭...], labels={先頭: 表示名}, group="章", view="front"|"rear", context=[薄く描く周りの部品], section="X"|"Y"|"Z"|("Y", 位置), left="-X"|"+X"（見出しの左の向き）,
    explode={先頭: (dx,dy,dz)}（分解図。部品を組み立ての向きにずらして描く。メートル）)
    図鑑の項目を登録する。ビューアーの「図鑑」で、項目ごとに等角図（引き出し線つき）・三面図（寸法線つき）・部品表の 1 枚になる。
    explode={先頭: (dx,dy,dz)} で分解図（部品を組み立ての向きにずらした等角図）も足せる
- qm.cut(target, [cutters]) / qm.union(target, [others]) / qm.intersect(target, other)
    ブーリアン（EXACT）で穴・通路・空洞をあける、足す、重なりだけ残す。使う側も消える。結果は多角形が混ざるので qm.cad() と一緒に
- qm.fillet(target, other, radius, seg=8)   2 つの部品を足して、交わる線（継ぎ目）に半径 radius の丸みを付ける（CAD のフィレット）。
    継ぎ目は自動で探し、両方の面に接して転がる球の跡で丸める。radius は数か、継ぎ目の上の点を受けて半径を返す関数（0 を返した所には
    付けない。例 lambda p: 0.02 if p.z > 0.1 else 0）。球が収まらない所は半径を小さくし、付けられない所は「注意」と出す。qm.cad() と一緒に
- qm.cad()   四角形の検査（Nゴン・三角形）を外す。鋳物・機械部品を実物どおりに作るとき
- qm.units("mm")   報告の寸法と位置をミリで出す（精密な部品や図面用）。qm.MM = 0.001 を掛けるとミリで書ける

例:
  wood = qm.material("Wood", tile=0.6)
  body = qm.box("Body", (0.9, 0.55, 0.42), material=wood, bevel=0.012)
  lid = qm.loft("Lid", [[(x, y, 0.42 + z) for y, z in sec] for x in (-0.45, 0.45)], material=wood)
  qm.pivot(lid, point=(0, 0.275, 0.42), rotate=(-35, 0, 0))
  qm.expect("Body", size=(0.9, 0.55, 0.42))
"""
