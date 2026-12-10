"""Project A - Napier-Marina slice, element 3 (roads): the designed 2D road layout -> data/03_roads/layout.json + plan PNGs.

Run with the system Python (numpy + matplotlib):   python 03_roads_layout.py

AXIS CONVENTION (same as every NapierMarina script): Blender metres, X east, Y north, origin = SW corner of the slice:
    blender_x = UnrealX_m - 10200        blender_y = -UnrealY_m - 25850
The real skeleton (where each road runs) comes from the OSM centrelines in data/01_ground/roads_ref.json; widths, lanes, medians,
footpaths, kerb returns, islands, crossings and markings are designed here (decisions in data/03_roads/design.md).
Element 2 (Napier Bridge) fixes the two seams: ramp ends at bridge s = -86 / +86, same carriageway edges, median and kerb lines.
"""
import importlib.util
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.normpath(os.path.join(HERE, ".."))
D1 = os.path.join(ART, "data", "01_ground")
D3 = os.path.join(ART, "data", "03_roads")
os.makedirs(D3, exist_ok=True)
spec = importlib.util.spec_from_file_location("geom03", os.path.join(HERE, "03_roads_geom.py"))
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)
Align, Arm, Junction, STEP = G.Align, G.Arm, G.Junction, G.STEP

OSM = {r["id"]: r for r in json.load(open(os.path.join(D1, "roads_ref.json")))["roads"]}
SIZE = 1400.0


def way(*ids, rev=False):
    pts = []
    for i in ids:
        p = OSM[i]["pts"]
        pts += p if not pts else p[1:]
    P = np.array(pts, float)
    return P[::-1] if rev else P


def avg_ways(P, Q, n=None):
    """mid line of two roughly parallel ways (both resampled by fraction of length)"""
    P, Q = G.resample(P, 1.0), G.resample(Q, 1.0)
    n = n or max(len(P), len(Q))
    f = np.linspace(0, 1, n)
    fp = G.cumlen(P) / G.cumlen(P)[-1]
    fq = G.cumlen(Q) / G.cumlen(Q)[-1]
    a = np.c_[np.interp(f, fp, P[:, 0]), np.interp(f, fp, P[:, 1])]
    b = np.c_[np.interp(f, fq, Q[:, 0]), np.interp(f, fq, Q[:, 1])]
    return 0.5 * (a + b)


def clip_box(P, lo=0.0, hi=SIZE):
    """cut a polyline where it leaves the slice (keeps the part inside, cut exactly on the boundary)"""
    P = G.resample(P, 0.25)
    inside = (P[:, 0] >= lo) & (P[:, 0] <= hi) & (P[:, 1] >= lo) & (P[:, 1] <= hi)
    idx = np.nonzero(inside)[0]
    return P[idx[0]:idx[-1] + 1]


# ======================================================================= bridge frame (element 2)
C0 = np.array([590.68673529, 704.84402941])
U = np.array([0.23121452, 0.97290279])
NB = np.array([0.97290279, -0.23121452])
LB = 86.0
T_MED = 0.5 * ((7.4294 - 4.875) + (-7.4294 + 5.25))      # bridge median centre t = 0.1875
MED_B = (7.4294 - 4.875) - (-7.4294 + 5.25)               # 4.7330 between the inner kerb faces
SEAM_S = C0 - LB * U + T_MED * NB
SEAM_N = C0 + LB * U + T_MED * NB


def from_seam(seam, d, osm_path, blend=(6.0, 34.0), straight=10.0):
    """polyline leaving a bridge seam along direction d, blending into an OSM-derived path"""
    P = G.resample(osm_path, STEP)
    # start the OSM path where it passes the seam (closest point), then blend from the bridge line
    k = int(np.argmin(np.linalg.norm(P - seam, axis=1)))
    P = P[k:]
    s = G.cumlen(P)
    line = seam + s[:, None] * d
    w = G.smoothstep(blend[0], blend[1], s)[:, None]
    Q = (1 - w) * line + w * P
    return Q


# ======================================================================= alignments
AL = {}


def add(name, P, **kw):
    a = Align(name, P, **kw)
    AL[name] = a
    return a


def mid_ways(A, B, step=1.0):
    """centre line of two roughly parallel one-way carriageways: midpoint of each A point and its nearest B point"""
    A = G.resample(A, step)
    Bd = G.resample(B, 0.25)
    out, sep = [], []
    for a in A:
        d = np.linalg.norm(Bd - a, axis=1)
        k = int(np.argmin(d))
        out.append(0.5 * (a + Bd[k]))
        sep.append(float(d[k]))
    return np.array(out), np.array(sep)


def pts(*xy):
    return np.array(xy, float)


def ow(name, P, w=7.5, lanes=2, smooth=4.0, flow=1, **kw):
    """one-way carriageway (traffic along +s, or -s with flow=-1), kerbs both sides"""
    kw.setdefault("fpl", 2.5)
    kw.setdefault("fpr", 2.5)
    kw.setdefault("kerb_l", "bw")
    kw.setdefault("kerb_r", "bw")
    kw.setdefault("fp_l", "pavers")
    kw.setdefault("fp_r", "pavers")
    kw.setdefault("edge_col", "white")
    return add(name, G.gsmooth(G.resample(P), smooth) if smooth else P, cls="A", med=0.0, wl=w / 2, wr=w / 2,
               lanes_l=lanes, lanes_r=0, oneway=flow, **kw)


# --- Kamarajar Salai (Marina road), north -> south from the south seam.  left (+t) = east = southbound carriageway
kb = way("RS-28295241-000", "RS-28295241-001", "RS-28295241-002", "RS-28295241-003", "RS-28295241-004", "RS-28295241-005",
         "RS-28295241-006")                                    # SB (east), north -> south
kn = way("RS-369656802-020", "RS-369656802-021", "RS-369656802-022", "RS-369656802-023", "RS-369656802-024",
         "RS-369656802-025", "RS-369656802-026", "RS-369656802-027", rev=True)    # NB (west), reversed to run north -> south
kb = kb[kb[:, 1] < 585]
kn = kn[kn[:, 1] < 585]
k_mid = avg_ways(kb, kn)
k_mid = G.gsmooth(G.resample(k_mid), 25.0)
K_P = from_seam(SEAM_S, -U, np.r_[SEAM_S[None] - U[None] * 8.0, k_mid], blend=(10.0, 60.0))
K_P = clip_box(K_P)
K = add("K", K_P, name_real="Kamarajar Salai", smooth=0.0, cls="A",
        med=[(0, MED_B), (34, MED_B), (70, 3.6)], wl=[(0, 9.75), (40, 9.75), (80, 10.5)], wr=10.5,
        fpl=[(0, 3.4), (330, 3.4), (430, 6.0)], fpr=[(0, 3.4), (60, 3.0)],
        lanes_l=3, lanes_r=3, kerb_l="granite", kerb_r="bw", med_kerb="bw", fp_l=[(0, "pavers"), (432, "promenade")],
        fp_r="pavers", edge_col="white", start="seam_S", end="edge")
print("K length", round(K.L, 1))

# --- Swami Sivananda Salai: dual, from the west slice edge to Kamarajar Salai (left = north = eastbound)
sv_n = way("RS-241218778-004", "RS-241218778-005", "RS-102479337-000", "RS-1080616297-000")
sv_s = way("RS-22977771-001", "RS-102479338-000", "RS-102479306-000", "RS-102479306-001", "RS-102479306-002", rev=True)
sv_n = sv_n[sv_n[:, 0] < 545]
sv_s = sv_s[sv_s[:, 0] < 545]
sv_mid, sv_sep = mid_ways(sv_n, sv_s)
sv_mid = G.gsmooth(G.resample(sv_mid), 10.0)
sK, tK = K.project(sv_mid[-1])
SV_P = clip_box(np.r_[sv_mid, K.pt(sK - 2.0, 0.0)[None]])
SV = add("SIVA", G.gsmooth(G.resample(SV_P), 6.0), name_real="Swami Sivananda Salai", cls="A",
         med=2.5, wl=6.5, wr=6.5, fpl=2.5, fpr=2.5, lanes_l=2, lanes_r=2, kerb_l="bw", kerb_r="bw", med_kerb="bw",
         fp_l="pavers", fp_r="pavers", edge_col="yellow", start="edge", end="node")

# --- Wallajah Road: dual, from the west slice edge over the Buckingham Canal to Kamarajar Salai (Anna Square)
wl_n = way("RS-211435489-000", "RS-211435489-001", "RS-211435489-002", "RS-31897157-000", "RS-31897158-001",
           "RS-31897158-002")
wl_s = way("RS-629998502-001", "RS-629998502-002", "RS-629998502-003", "RS-629998502-004", "RS-22977706-000",
           "RS-22977703-001", "RS-22977703-002", rev=True)
wl_mid, wl_sep = mid_ways(wl_n, wl_s)
wl_mid = G.gsmooth(G.resample(wl_mid), 10.0)
sK, tK = K.project(wl_mid[-1])
WL_P = clip_box(np.r_[wl_mid[:-6], K.pt(sK, 0.0)[None]])
_wl = Align("tmp", WL_P)
# median follows the real separation of the two carriageways (minus 7 m carriageway), smoothed
_ss = np.arange(0, _wl.L, 20.0)
_sep = []
for s in _ss:
    p = _wl.pt(s, 0.0)
    a = np.min(np.linalg.norm(G.resample(wl_n, 0.5) - p, axis=1))
    b = np.min(np.linalg.norm(G.resample(wl_s, 0.5) - p, axis=1))
    _sep.append(a + b)
_med = np.clip(np.convolve(np.array(_sep) - 7.0, np.ones(3) / 3, "same"), 3.5, 11.0)
_med[0], _med[-1] = _med[1], _med[-2]
WL = add("WALL", G.gsmooth(G.resample(WL_P), 5.0), name_real="Wallajah Road", cls="A",
         med=[(float(s), float(m)) for s, m in zip(_ss, _med)], wl=7.0, wr=7.0, fpl=3.0, fpr=3.0, lanes_l=2, lanes_r=2,
         kerb_l="bw", kerb_r="bw", med_kerb="bw", fp_l="pavers_tactile", fp_r="pavers_tactile", edge_col="yellow",
         start="edge", end="node")

# --- Victoria Hostel Road (two-way) from the south slice edge to Wallajah Road
vh = way("RS-24888594-005", "RS-24888594-006", "RS-24888594-007")
vh = vh[vh[:, 1] <= 203.0]
sW, tW = WL.project(vh[-1])
_vh = Align("tmp", G.gsmooth(G.resample(clip_box(np.r_[vh, WL.pt(sW, 0.0)[None]])), 4.0))
# the OSM line runs on the canal's bank edge: the designed road sits 3.5 m further west (canal side keeps a 1.2 m footpath)
_off = 3.5 * (1 - G.smoothstep(_vh.L - 35.0, _vh.L - 8.0, _vh.s))
VH = add("VHR", _vh.P + _vh.Nl * _off[:, None], name_real="Victoria Hostel Road",
         cls="A", med=0.0, wl=3.6, wr=3.6, fpl=1.8, fpr=1.2, lanes_l=1, lanes_r=1, kerb_l="bw", kerb_r="bw",
         fp_l="pavers", fp_r="pavers", edge_col="white", start="edge", end="node")
# --- Adams Street (two-way) from Wallajah Road along the canal to Sivananda Salai
ad = way("RS-23894471-000", "RS-23894471-001", "RS-23894471-002")
sW, tW = WL.project(vh[-1])       # Adams Street meets Wallajah Road opposite Victoria Hostel Road (one crossroads)
ad = np.r_[ad[:1], ad[ad[:, 1] > 236]]
sS, tS = SV.project(ad[-1])
AD = add("ADAMS", G.gsmooth(G.resample(np.r_[WL.pt(sW, 0.0)[None], ad[1:-1], SV.pt(sS, 0.0)[None]]), 5.0),
         name_real="Adams Street", cls="A", med=0.0, wl=3.6, wr=3.6, fpl=1.8, fpr=1.8, lanes_l=1, lanes_r=1, kerb_l="bw",
         kerb_r="bw", fp_l="pavers", fp_r="pavers", edge_col="white", start="node", end="node")
# --- residential link Adams Street -> Sivananda Salai
r1 = way("RS-994918870-000")
sS, tS = SV.project(r1[-1])
RES1 = add("RES1", G.gsmooth(G.resample(np.r_[AD.pt(AD.project(r1[0])[0], 0.0)[None], r1[1:-1], SV.pt(sS, 0.0)[None]]), 4.0),
           cls="A", med=0.0, wl=3.0, wr=3.0, fpl=1.5, fpr=1.5, lanes_l=1, lanes_r=1, kerb_l="plain", kerb_r="plain",
           fp_l="pavers", fp_r="pavers", edge_col="white", centre="none", start="node", end="node")
# --- residential road north-west from Wallajah Road
r2 = way("RS-1188579664-001", "RS-1188579664-002", rev=True)
sW, tW = WL.project(r2[0])
RES2 = add("RES2", G.gsmooth(G.resample(clip_box(np.r_[WL.pt(sW, 0.0)[None], r2[2:]])), 4.0), cls="A", med=0.0, wl=3.0,
           wr=3.0, fpl=1.5, fpr=1.5, lanes_l=1, lanes_r=1, kerb_l="plain", kerb_r="plain", fp_l="pavers", fp_r="pavers",
           edge_col="white", centre="none", start="node", end="edge")

# --- Rajaji Salai, south -> north from the north seam (left = west = northbound), up to the War Memorial split
rn = way("RS-23025132-000")
rs = way("RS-217848752-003", "RS-217848752-004", "RS-217848752-005", rev=True)
rn = rn[rn[:, 1] < 1090]
rs = rs[rs[:, 1] < 1090]
r_mid = G.gsmooth(G.resample(avg_ways(rn, rs)), 20.0)
R_P = from_seam(SEAM_N, U, np.r_[SEAM_N[None] + U[None] * 8.0, r_mid[r_mid[:, 1] > 800]], blend=(14.0, 70.0))
R = add("R", R_P, name_real="Rajaji Salai", cls="A",
        med=[(0, MED_B), (60, MED_B), (110, 4.0), (-40, 4.0), (-1, 6.0)], wl=[(0, 10.5), (70, 10.5), (130, 7.5)],
        wr=[(0, 9.75), (70, 9.75), (130, 7.5)], fpl=[(0, 3.4), (60, 2.5)], fpr=[(0, 3.4), (60, 2.5)],
        lanes_l=[(0, 3), (100, 2)], lanes_r=[(0, 3), (100, 2)], kerb_l="bw", kerb_r="bw", med_kerb="bw", fp_l="pavers",
        fp_r="pavers", edge_col="white", start="seam_N", end="node")
print("R length", round(R.L, 1))
N0 = R.P[-1]
_p, _t, _n = R.frame(R.L)
RNB0 = _p + _n * (3.0 + 3.75)
RSB0 = _p - _n * (3.0 + 3.75)

# --- Varuna Salai: two-way, from Rajaji (west) to the east
va = way("RS-1089831755-003", "RS-1089831755-004", "RS-1089831755-005", "RS-1089831755-006", "RS-1089831755-007")[::-1]
sR, tR = R.project(np.array([630.0, 808.0]))
VA_P = np.r_[R.pt(sR, 0.0)[None], np.array([[650.0, 802.0]]), va[va[:, 0] > 660]]
VA = add("VARUNA", G.gsmooth(G.resample(clip_box(VA_P)), 8.0), name_real="Varuna Salai", cls="A",
         med=0.0, wl=4.75, wr=4.75, fpl=2.0, fpr=2.0, lanes_l=1, lanes_r=1, kerb_l="bw", kerb_r="bw",
         fp_l="pavers", fp_r="pavers", edge_col="white", start="node", end="edge")

# --- War Memorial rotary (clockwise one-way loop around the memorial island) and its approaches
# island side gets a 1.5 m paved verge, the outer side a 2.5 m footpath
_snw = 75.0      # RNB station of the south-link junction (wedge island south of it, memorial island north of it)
_sse = 72.0      # RSB station of the south-link junction
RNB = ow("RNB", np.r_[RNB0[None], (RNB0 + _t * 5)[None], pts((679, 1112), (679, 1126), (679, 1145), (678, 1164), (677, 1186), (677, 1205), (678, 1216),
                                   (680, 1230), (685, 1248))], name_real="Rajaji Salai (northbound, War Memorial west)",
         fpr=[(0, 0.0), (_snw, 0.0), (_snw + 8, 1.5)], start="node", end="node")
RNE = ow("RNE", pts((685, 1248), (694, 1264), (705, 1274), (715, 1282), (725, 1291), (734, 1299)),
         name_real="Rajaji Salai (War Memorial north)", fpr=1.5, start="node", end="node")
L9 = ow("L9", pts((734, 1299), (742, 1286), (750, 1272), (758, 1256)), name_real="Muthuswamy Road link (War Memorial east)",
        fpr=1.5, fpl=1.5, start="node", end="node")
RSB = ow("RSB", np.r_[RSB0[None], (RSB0 + _t * 5)[None], pts((703, 1120), (707, 1130), (717, 1146), (726, 1163), (732, 1172), (740, 1186), (744, 1193),
                                    (750, 1206), (754, 1219), (756, 1231), (760, 1252))],
         name_real="Rajaji Salai (southbound, War Memorial east)", fpl=[(0, 0.0), (_sse, 0.0), (_sse + 8, 1.5)], start="node",
         end="node", flow=-1)
SL = ow("SL", pts((740, 1186), (732, 1178), (716, 1171), (705, 1172), (694, 1176), (684, 1186), (678, 1200)),
        name_real="War Memorial south link", w=7.0, fpr=1.5, fpl=0.0, start="node", end="node")
mu_w = way("RS-27618351-001")
mu_e = way("RS-217848747-007", rev=True)
mu_mid, _ = mid_ways(mu_w[mu_w[:, 1] > 1345], mu_e)
MU = add("MU", G.gsmooth(G.resample(clip_box(np.r_[pts((674, 1352)), mu_mid[mu_mid[:, 1] > 1362]])), 6.0),
         name_real="Muthuswamy Road", cls="A", med=2.0, wl=7.0, wr=7.0, fpl=2.5, fpr=2.5, lanes_l=2, lanes_r=2,
         kerb_l="bw", kerb_r="bw", med_kerb="bw", fp_l="pavers", fp_r="pavers", edge_col="white", start="node", end="edge")
_p, _t, _n = MU.frame(0.0)
MU_L0, MU_R0 = _p + _n * 4.5, _p - _n * 4.5
MW = ow("MW", np.r_[pts((685, 1248), (685, 1266), (685, 1284), (685, 1301), (683, 1318)), (MU_L0 - _t * 9)[None], MU_L0[None]],
        name_real="Muthuswamy Road (westbound)", fpr=1.5, start="node", end="node")
ME = ow("ME", np.r_[MU_R0[None], (MU_R0 - _t * 6)[None], pts((693, 1336), (702, 1328), (715, 1318), (725, 1309), (734, 1299))],
        name_real="Muthuswamy Road (eastbound)", fpl=1.5, start="node", end="node")
rn_n = way("RS-217848751-002")
rs_n = way("RS-23025136-007", rev=True)
rr_mid, _ = mid_ways(rn_n, rs_n[rs_n[:, 1] > 1345])
RNORTH = add("RNORTH", G.gsmooth(G.resample(clip_box(np.r_[pts((781, 1340)), rr_mid[rr_mid[:, 1] > 1352]])), 6.0),
             name_real="Rajaji Salai (north)", cls="A", med=2.0, wl=7.5, wr=7.5, fpl=2.5, fpr=2.5, lanes_l=2, lanes_r=2,
             kerb_l="bw", kerb_r="bw", med_kerb="bw", fp_l="pavers", fp_r="pavers", edge_col="white", start="node",
             end="edge")
_p, _t, _n = RNORTH.frame(0.0)
RNO_L0, RNO_R0 = _p + _n * 4.75, _p - _n * 4.75
RN1 = ow("RN1", np.r_[pts((734, 1299), (745, 1308), (756, 1317)), (RNO_L0 - _t * 8)[None], RNO_L0[None]],
         name_real="Rajaji Salai (northbound, north of the memorial)", fpr=1.5, start="node", end="node")
RSN = ow("RSN", np.r_[RNO_R0[None], (RNO_R0 - _t * 6)[None], pts((774, 1318), (771, 1305), (768, 1294), (766, 1280), (764, 1268),
                                                                (760, 1252))],
         name_real="Rajaji Salai (southbound, north of the memorial)", fpl=1.5, start="node", end="node")
sv_e = way("RS-240340248-000")
SVCE = add("SVC_E", G.gsmooth(G.resample(np.r_[RSB.pt(RSB.project(sv_e[-1])[0], 0.0)[None], sv_e[::-1][1:]]), 4.0),
           name_real="port access road", cls="A", med=0.0, wl=3.5, wr=3.5, fpl=1.5, fpr=1.5, lanes_l=1, lanes_r=1,
           kerb_l="plain", kerb_r="plain", fp_l="pavers", fp_r="pavers", edge_col="white", start="node", end="edge")

# ======================================================================= junctions
JUNCS = []


def thru(al, xy, label):
    s, _ = al.project(xy)
    return [Arm(al, s, +1, label + "+"), Arm(al, s, -1, label + "-")], s


def end_arm(al, label, at="end"):
    return Arm(al, al.L if at == "end" else 0.0, -1 if at == "end" else +1, label)


def make_j(name, xy, arms, **kw):
    j = Junction(name, xy, arms, **kw)
    JUNCS.append(j)
    return j


a_k, sJ = thru(K, SV.P[-1], "K")
make_j("J_SIVA", K.pt(sJ, 0.0), a_k + [end_arm(SV, "SIVA")], radii={("K+", "SIVA"): 9.0, ("SIVA", "K-"): 6.0},
       info=dict(signal=True, crossings={"SIVA": None, "K+": None}))
a_k2, sJ2 = thru(K, WL.P[-1], "K")
make_j("J_WALL", K.pt(sJ2, 0.0), a_k2 + [end_arm(WL, "WALL")], radii={("K+", "WALL"): 12.0, ("WALL", "K-"): 12.0},
       info=dict(signal=True, crossings={"WALL": None, "K+": None}))
a_r, sJ3 = thru(R, VA.P[0], "R")
make_j("J_VARUNA", R.pt(sJ3, 0.0), a_r + [end_arm(VA, "VARUNA", at="start")],
       radii={("R-", "VARUNA"): 12.0, ("VARUNA", "R+"): 14.0},
       info=dict(signal=True, crossings={"VARUNA": None}, through_median=["R"]))
# Wallajah Road west: Victoria Hostel Road (south) and Adams Street (north) meet just west of the canal bridges
a_w, sJw = thru(WL, VH.P[-1], "W")
make_j("J_WALLW", WL.pt(sJw, 0.0), a_w + [end_arm(VH, "VHR"), end_arm(AD, "ADAMS", at="start")],
       radii={("W+", "ADAMS"): 4.0, ("ADAMS", "W-"): 7.0, ("W-", "VHR"): 7.0, ("VHR", "W+"): 7.0},
       info=dict(signal=True, crossings={"VHR": None, "ADAMS": None}))
a_w2, sJw2 = thru(WL, RES2.P[0], "W")
make_j("J_RES2", WL.pt(sJw2, 0.0), a_w2 + [end_arm(RES2, "RES2", at="start")], default_r=6.0,
       info=dict(signal=False, through_median=["WALL"]))
a_s, sJs = thru(SV, AD.P[-1], "S")
make_j("J_ADAMS_SIVA", SV.pt(sJs, 0.0), a_s + [end_arm(AD, "ADAMS")], default_r=6.0,
       info=dict(signal=False, crossings={"ADAMS": None}))
a_s2, sJs2 = thru(SV, RES1.P[-1], "S")
make_j("J_RES1_SIVA", SV.pt(sJs2, 0.0), a_s2 + [end_arm(RES1, "RES1")], default_r=5.0,
       info=dict(signal=False, through_median=["SIVA"]))
a_ad, sJa = thru(AD, RES1.P[0], "A")
make_j("J_ADAMS_RES1", AD.pt(sJa, 0.0), a_ad + [end_arm(RES1, "RES1", at="start")], default_r=5.0, info=dict(signal=False))
# War Memorial rotary
make_j("J_RSPLIT", N0, [end_arm(R, "R"), end_arm(RNB, "RNB", at="start"), end_arm(RSB, "RSB", at="start")],
       radii={("RNB", "RSB"): None, ("R", "RNB"): None, ("RSB", "R"): None}, min_mouth=0.3,
       info=dict(signal=False, through_median=["R"], split=True))
a_n, sN = thru(RNB, SL.P[-1], "N")
make_j("J_SW", RNB.pt(sN, 0.0), a_n + [end_arm(SL, "SL")], radii={("N+", "SL"): 9.0, ("SL", "N-"): 6.0},
       info=dict(signal=False, crossings={"N-": None}, giveway=["N-"]))
a_b, sB = thru(RSB, SL.P[0], "B")
make_j("J_SE", RSB.pt(sB, 0.0), a_b + [end_arm(SL, "SL", at="start")], radii={("B-", "SL"): 6.0, ("SL", "B+"): 9.0},
       info=dict(signal=False, crossings={"B-": None}))
a_b2, sB2 = thru(RSB, SVCE.P[0], "B")
make_j("J_E", RSB.pt(sB2, 0.0), a_b2 + [end_arm(SVCE, "SVC", at="start")], default_r=7.0, info=dict(signal=False, giveway=["SVC"]))
make_j("J_NW", RNB.P[-1], [end_arm(RNB, "RNB"), end_arm(RNE, "RNE", at="start"), end_arm(MW, "MW", at="start")],
       radii={("RNE", "MW"): 6.0, ("MW", "RNB"): 14.0}, info=dict(signal=False, crossings={"MW": None}))
make_j("J_N", RNE.P[-1], [end_arm(RNE, "RNE"), end_arm(ME, "ME"), end_arm(RN1, "RN1", at="start"),
                          end_arm(L9, "L9", at="start")],
       radii={("ME", "RN1"): 9.0, ("RNE", "ME"): 10.0, ("L9", "RNE"): 6.0, ("RN1", "L9"): 6.0},
       info=dict(signal=False, crossings={"ME": None}, giveway=["ME"]))
make_j("J_NE", L9.P[-1], [end_arm(L9, "L9"), end_arm(RSN, "RSN"), end_arm(RSB, "RSB")],
       radii={("L9", "RSN"): 4.0}, info=dict(signal=False, giveway=["RSN"]))
make_j("J_MS", MU.P[0], [end_arm(MU, "MU", at="start"), end_arm(MW, "MW"), end_arm(ME, "ME", at="start")],
       radii={("MW", "ME"): None, ("MU", "MW"): None, ("ME", "MU"): None}, min_mouth=0.3,
       info=dict(signal=False, through_median=["MU"], split=True))
make_j("J_RNS", RNORTH.P[0], [end_arm(RNORTH, "RNO", at="start"), end_arm(RN1, "RN1"), end_arm(RSN, "RSN", at="start")],
       radii={("RN1", "RSN"): None, ("RNO", "RN1"): None, ("RSN", "RNO"): None}, min_mouth=0.3,
       info=dict(signal=False, through_median=["RNORTH"], split=True))
# pedestrian crossings on the two bridge seams: the bridge's kerbs / footpaths / median taper flush at the ramp ends, which
# become the dropped kerbs of a signalised zebra crossing right at each ramp end (stop lines sit on the bridge approach)
MIDBLOCK_CROSSINGS = [("K", 0.5, 4.5), ("R", 0.5, 4.5)]

# free lengths of every arm (distance to the next node on the same alignment, or to the alignment end)
nodes_on = {}
for j in JUNCS:
    for a in j.arms:
        nodes_on.setdefault(a.al.name, []).append(a.sJ)
for j in JUNCS:
    for a in j.arms:
        others = [s for s in nodes_on[a.al.name] if (s - a.sJ) * a.d > 1e-6]
        if others:
            nxt = min(others, key=lambda s: abs(s - a.sJ))
            a.smax = abs(nxt - a.sJ) * 0.5
        else:
            a.smax = (a.al.L - a.sJ) if a.d > 0 else a.sJ
        a.smax = min(a.smax, 80.0)
for j in JUNCS:
    j.solve()
    print(j.name, [(a.label, round(a.mouth, 2)) for a in j.arms], [round(c["R"], 1) if not c["straight"] else "straight"
                                                                     for c in j.corners])


# ======================================================================= design products (ribbons, medians, crossings, kerb runs, markings)
EXT = 0.30          # asphalt runs this far under the kerbs / footpaths
NOSE_SET = 1.5      # median nose set back from the junction mouth (no crossing on that arm)
CROSS_GAP = 1.0     # zebra crossing starts this far beyond the mouth
CROSS_W = 4.0       # zebra crossing width (along the road)
STOP_GAP = 1.2      # stop line this far behind the crossing
STOP_W = 0.30
MIN_MED = 1.5


def arm_cross(j, a):
    c = j.info.get("crossings", {}).get(a.label)
    if a.label not in j.info.get("crossings", {}):
        return None
    gap, w = c if isinstance(c, (tuple, list)) else (CROSS_GAP, CROSS_W)
    return gap, w


# --- crossings: (align, s0, s1, kind)
CROSSINGS = []
for j in JUNCS:
    for a in j.arms:
        c = arm_cross(j, a)
        if c:
            d0, d1 = a.mouth + c[0], a.mouth + c[0] + c[1]
            s0, s1 = sorted((a.svals(d0), a.svals(d1)))
            CROSSINGS.append(dict(al=a.al.name, s0=float(s0), s1=float(s1), junction=j.name, arm=a.label))
for name, s0, s1 in MIDBLOCK_CROSSINGS:
    CROSSINGS.append(dict(al=name, s0=s0, s1=s1, junction=None, arm=None))

# --- segments (asphalt ribbons between junction mouths) and median ranges
SEGS = []
MEDIANS = []
for al in AL.values():
    bnd = []   # (s, kind, junction, arm)  kind: 'end' (a segment ends here) / 'start'
    for j in JUNCS:
        for a in j.arms:
            if a.al is al:
                if a.d > 0:
                    bnd.append((a.svals(a.mouth), "start", j, a))
                else:
                    bnd.append((a.svals(a.mouth), "end", j, a))
    bnd.sort(key=lambda b: b[0])
    cur = (0.0, al.info.get("start", "edge"), None, None)
    for s, kind, j, a in bnd:
        if kind == "end":
            SEGS.append(dict(al=al.name, s0=float(cur[0]), s1=float(s), start=cur[1], end="node", j0=cur[2] and cur[2].name,
                             j1=j.name, a0=cur[3] and cur[3].label, a1=a.label))
            cur = None
        else:
            cur = (s, "node", j, a)
    if cur is not None:
        SEGS.append(dict(al=al.name, s0=float(cur[0]), s1=al.L, start=cur[1], end=al.info.get("end", "edge"),
                         j0=cur[2] and cur[2].name, j1=None, a0=cur[3] and cur[3].label, a1=None))

JBYNAME = {j.name: j for j in JUNCS}


def arm_of(jn, label):
    for a in JBYNAME[jn].arms:
        if a.label == label:
            return a


for seg in SEGS:
    al = AL[seg["al"]]
    # median nose offsets
    m0, m1 = seg["s0"], seg["s1"]
    e0, e1 = seg["start"], seg["end"]
    for which in (0, 1):
        jn, lab = (seg["j0"], seg["a0"]) if which == 0 else (seg["j1"], seg["a1"])
        if jn is None:
            continue
        j, a = JBYNAME[jn], arm_of(jn, lab)
        if al.name in j.info.get("through_median", []):
            continue
        c = arm_cross(j, a)
        off = (c[0] + c[1] + 0.6) if c else NOSE_SET
        if which == 0:
            m0 = seg["s0"] + off
            m0 += 0.5 * float(al.val("med", m0))
            e0 = "nose"
        else:
            m1 = seg["s1"] - off
            m1 -= 0.5 * float(al.val("med", m1))
            e1 = "nose"
    seg["med_range"] = (m0, m1, e0, e1)

# merge median ranges through 'through_median' junctions, then cut at crossings and openings
for al in AL.values():
    segs = [s for s in SEGS if s["al"] == al.name]
    segs.sort(key=lambda s: s["s0"])
    ranges = []
    for sg in segs:
        m0, m1, e0, e1 = sg["med_range"]
        if ranges and ranges[-1][3] not in ("nose",) and e0 not in ("nose",) and sg["j0"] is not None:
            r = ranges[-1]
            ranges[-1] = (r[0], m1, r[2], e1)
        else:
            ranges.append((m0, m1, e0, e1))
    cuts = []
    for c in CROSSINGS:
        if c["al"] == al.name:
            hm0 = 0.5 * float(al.val("med", c["s0"]))
            hm1 = 0.5 * float(al.val("med", c["s1"]))
            cuts.append((c["s0"] - 0.6 - hm0, c["s1"] + 0.6 + hm1, "nose"))
    cuts += [(a, b, "nose") for a, b in al.info.get("med_openings", [])]
    for m0, m1, e0, e1 in ranges:
        pieces = [(m0, m1, e0, e1)]
        for c0, c1, kind in cuts:
            nxt = []
            for p0, p1, k0, k1 in pieces:
                if c1 <= p0 or c0 >= p1:
                    nxt.append((p0, p1, k0, k1))
                    continue
                if c0 > p0:
                    nxt.append((p0, c0, k0, kind))
                if c1 < p1:
                    nxt.append((c1, p1, kind, k1))
            pieces = nxt
        for p0, p1, k0, k1 in pieces:
            ss = np.arange(p0, p1, 1.0)
            if len(ss) and float(np.min(al.val("med", np.r_[ss, p1]))) < 0.8:
                continue
            if p1 - p0 >= MIN_MED:
                MEDIANS.append(dict(al=al.name, s0=float(p0), s1=float(p1), end0=k0, end1=k1))


def median_loop(m):
    """closed kerb line around a median (road on the left -> clockwise), noses = semicircles"""
    al = AL[m["al"]]
    ss = np.arange(m["s0"], m["s1"], STEP).tolist() + [m["s1"]]
    ss = np.array(ss)
    hw = al.val("med", ss) * 0.5
    right = al.pt(ss, -hw)
    left = al.pt(ss, hw)
    pts = [right[::-1]]
    # cap at s0 (from right edge to left edge)
    p, tng, n = al.frame(m["s0"])
    r0 = float(hw[0])
    if m["end0"] == "nose":
        ang = np.linspace(0, math.pi, max(6, int(math.pi * r0 / STEP)))[1:-1]
        cap = p[None] + r0 * (-np.cos(ang)[:, None] * n[None] - np.sin(ang)[:, None] * tng[None])
        pts.append(cap)
    pts.append(left)
    p, tng, n = al.frame(m["s1"])
    r1 = float(hw[-1])
    if m["end1"] == "nose":
        ang = np.linspace(0, math.pi, max(6, int(math.pi * r1 / STEP)))[1:-1]
        cap = p[None] + r1 * (np.cos(ang)[:, None] * n[None] + np.sin(ang)[:, None] * tng[None])
        pts.append(cap)
    P = np.concatenate(pts)
    if G.poly_area(P) > 0:
        P = P[::-1]
    return P


for m in MEDIANS:
    m["loop"] = median_loop(m)

# --- kerb pieces -> runs (road on the left of the run direction)
PIECES = []


def side_info(al, side):
    k = "l" if side == "L" else "r"
    return al.info.get("kerb_" + k), al.info.get("fp_" + k, "pavers")


def fp_type_at(spec, s):
    """footpath type: a name, or a list of (s, name) steps"""
    if isinstance(spec, str):
        return [spec] * len(np.atleast_1d(s))
    steps = sorted(spec)
    out = []
    for x in np.atleast_1d(s):
        cur = steps[0][1]
        for s0, nm in steps:
            if x >= s0:
                cur = nm
        out.append(cur)
    return out


for seg in SEGS:
    al = AL[seg["al"]]
    ss = np.arange(seg["s0"], seg["s1"], STEP).tolist() + [seg["s1"]]
    ss = np.array(ss)
    for side in ("L", "R"):
        P = al.pt(ss, al.edge_t(side, ss))
        fp = al.fp(side, ss)
        kerb, fpt = side_info(al, side)
        fpt = fp_type_at(fpt, ss)
        if side == "L":
            P, fp, fpt = P[::-1], fp[::-1], fpt[::-1]
        PIECES.append(dict(P=P, fp=fp, kerb=kerb, fptype=fpt, src=f"{al.name}:{side}", seam=None))
for j in JUNCS:
    for c in j.corners:
        A, B = c["A"], c["B"]
        P = j.corner_line(c, 0.0)
        sa, sb = A.svals(A.mouth), B.svals(B.mouth)
        fa = float(A.al.fp(A.side("left"), sa))
        fb = float(B.al.fp(B.side("right"), sb))
        u = G.cumlen(P)
        u = u / max(u[-1], 1e-9)
        fp = fa + (fb - fa) * G.smoothstep(0.15, 0.85, u)
        kerb, fpt = side_info(A.al, A.side("left"))
        fpt = fp_type_at(fpt, [sa])[0]
        PIECES.append(dict(P=P, fp=fp, kerb=kerb, fptype=[fpt] * len(P), src=f"{j.name}:{A.label}/{B.label}", seam=None))


def chain(pieces):
    key = lambda p: (round(float(p[0]), 2), round(float(p[1]), 2))
    starts = {}
    for i, pc in enumerate(pieces):
        starts.setdefault(key(pc["P"][0]), []).append(i)
    used = set()
    runs = []
    # start from pieces whose start is not another piece's end (open runs), then closed loops
    ends = {key(pc["P"][-1]) for pc in pieces}
    order = [i for i, pc in enumerate(pieces) if key(pc["P"][0]) not in ends] + list(range(len(pieces)))
    for i0 in order:
        if i0 in used:
            continue
        run = [i0]
        used.add(i0)
        while True:
            k = key(pieces[run[-1]]["P"][-1])
            nxt = [i for i in starts.get(k, []) if i not in used]
            if not nxt:
                break
            run.append(nxt[0])
            used.add(nxt[0])
        P = np.concatenate([pieces[run[0]]["P"]] + [pieces[i]["P"][1:] for i in run[1:]])
        fp = np.concatenate([pieces[run[0]]["fp"]] + [pieces[i]["fp"][1:] for i in run[1:]])
        kerb = np.concatenate([[pieces[run[0]]["kerb"]] * len(pieces[run[0]]["P"])] +
                              [[pieces[i]["kerb"]] * (len(pieces[i]["P"]) - 1) for i in run[1:]])
        fpt = np.concatenate([list(pieces[run[0]]["fptype"])] + [list(pieces[i]["fptype"])[1:] for i in run[1:]])
        closed = key(P[0]) == key(P[-1]) and len(run) > 1
        runs.append(dict(P=P, fp=fp, kerb=kerb.tolist(), fptype=fpt.tolist(), closed=closed,
                         src=[pieces[i]["src"] for i in run]))
    return runs


RUNS = chain(PIECES)
# closed kerb runs with no footpath anywhere are traffic islands (filled like medians, median kerbs)
for r in RUNS:
    if r["closed"] and float(np.mean(np.asarray(r["fp"]) < 0.05)) > 0.7 and G.poly_area(r["P"]) < 0:
        r["island"] = True
        r["fp"] = np.zeros(len(r["P"]))
        r["kerb"] = ["bw"] * len(r["P"])
for m in MEDIANS:
    al = AL[m["al"]]
    P = m["loop"]
    RUNS.append(dict(P=np.r_[P, P[:1]], fp=np.zeros(len(P) + 1), kerb=[al.info.get("med_kerb", "bw")] * (len(P) + 1),
                     fptype=["median"] * (len(P) + 1), closed=True, src=[f"median:{al.name}:{m['s0']:.1f}"], median=True))


# --- crossing footprints and kerb drop factors
def crossing_poly(c, pad=1.0):
    al = AL[c["al"]]
    ss = np.linspace(c["s0"], c["s1"], 9)
    tl = al.edge_t("L", ss) + al.fp("L", ss) + pad
    tr = al.edge_t("R", ss) - al.fp("R", ss) - pad
    return np.r_[al.pt(ss, tr), al.pt(ss[::-1], tl[::-1])]


CPOLY = [crossing_poly(c) for c in CROSSINGS]
for r in RUNS:
    P = r["P"]
    dropped = np.zeros(len(P), bool)
    for c, poly in zip(CROSSINGS, CPOLY):
        al = AL[c["al"]]
        # only kerbs that run along this road at the crossing (not the far side of another road)
        inside = G.point_in_poly(P, poly)
        dropped |= inside
    u = G.cumlen(P)
    drop = np.ones(len(P))
    if dropped.any():
        ud = u[dropped]
        dist = np.min(np.abs(u[:, None] - ud[None, :]), axis=1)
        drop = G.smoothstep(0.0, 1.8, dist)       # 1.8 m ramp each side (1:12 for 15 cm)
    r["drop"] = drop

# --- markings (strips: two parallel point lines, col)
MARKS = []


def strip(al, s0, s1, t0, t1, col, kind):
    if s1 - s0 < 0.05:
        return
    n = max(1, int(math.ceil((s1 - s0) / 0.5)))
    ss = np.linspace(s0, s1, n + 1)
    t0 = np.broadcast_to(np.asarray(t0, float), ss.shape) if np.ndim(t0) == 0 else np.interp(ss, t0[0], t0[1])
    t1 = np.broadcast_to(np.asarray(t1, float), ss.shape) if np.ndim(t1) == 0 else np.interp(ss, t1[0], t1[1])
    MARKS.append(dict(L=al.pt(ss, t0), R=al.pt(ss, t1), col=col, kind=kind, al=al.name))


def cut_ranges(a, b, cuts):
    out, cur = [], a
    for c0, c1 in sorted(cuts):
        if c1 <= cur or c0 >= b:
            continue
        if c0 > cur:
            out.append((cur, c0))
        cur = max(cur, c1)
    if cur < b:
        out.append((cur, b))
    return out


GIVEWAY = {}
for j in JUNCS:
    for lab in j.info.get("giveway", []):
        GIVEWAY[(j.name, lab)] = True


def carriageways(al, s):
    """[(t_right, t_left, flow, lanes)] at station s (t ascending); flow +1 = traffic along +s"""
    hm = 0.5 * float(al.val("med", s))
    eL, eR = float(al.edge_t("L", s)), float(al.edge_t("R", s))
    ow_ = al.info.get("oneway", 0)

    def nl(key):
        v = al.info.get(key, 1)
        if isinstance(v, list):
            v = int(v[-1][1]) if s > v[-1][0] else int(v[0][1])
        return int(v)
    if ow_:
        return [(eR, eL, ow_, nl("lanes_l"))]
    if hm > 0.05:
        return [(hm, eL, +1, nl("lanes_l")), (eR, -hm, -1, nl("lanes_r"))]
    return [(0.0, eL, +1, nl("lanes_l")), (eR, 0.0, -1, nl("lanes_r"))]


for seg in SEGS:
    al = AL[seg["al"]]
    s0, s1 = seg["s0"], seg["s1"]
    sm_ = 0.5 * (s0 + s1)
    cuts = [(c["s0"] - 0.4, c["s1"] + 0.4) for c in CROSSINGS if c["al"] == al.name]
    ecol = al.info.get("edge_col", "white")
    bridge_style = al.name in ("K", "R")
    e_in, e_w = (0.45, 0.18) if bridge_style else (0.45, 0.15)
    # stop lines (signalised) / give-way lines on the approach carriageways
    stops = []
    for which, jn, lab in ((0, seg["j0"], seg["a0"]), (1, seg["j1"], seg["a1"])):
        if jn is None:
            continue
        j, a = JBYNAME[jn], arm_of(jn, lab)
        gw = GIVEWAY.get((jn, lab), False)
        if not (j.info.get("signal") or gw):
            continue
        c = arm_cross(j, a)
        dist = a.mouth + (c[0] + c[1] + STOP_GAP if c else 1.0)
        sst = float(a.svals(dist))
        for t0_, t1_, flow, n_ in carriageways(al, sst):
            if flow == -a.d:                 # traffic on this carriageway flows toward the node
                stops.append((sst, t0_, t1_, a.d, "giveway" if (gw and not j.info.get("signal")) else "stop"))
    for sst, t0_, t1_, d, kind in stops:
        tA, tB = t0_ + e_in + e_w, t1_ - e_in - e_w
        if abs(t0_) < 1e-6:
            tA = t0_ + 0.08
        if abs(t1_) < 1e-6:
            tB = t1_ - 0.08
        if kind == "stop":
            strip(al, sst - (STOP_W if d < 0 else 0), sst + (0 if d < 0 else STOP_W), tA, tB, "white", "stop")
        else:
            for k_ in range(2):
                a0 = sst + d * (k_ * 0.45)
                t = tA
                while t < tB - 0.2:
                    strip(al, min(a0, a0 + d * 0.2), max(a0, a0 + d * 0.2), t, min(t + 0.6, tB), "white", "giveway")
                    t += 0.9
    lim0 = s0 + 0.3
    lim1 = s1 - 0.3
    ss = np.arange(s0, s1 + 0.01, 1.0)
    if ss[-1] < s1:
        ss = np.r_[ss, s1]
    # edge lines: outer kerbs and median faces
    for side in ("L", "R"):
        sg = 1 if side == "L" else -1
        te = al.edge_t(side, ss)
        for a_, b_ in cut_ranges(lim0, lim1, cuts):
            strip(al, a_, b_, (ss, te - sg * e_in), (ss, te - sg * (e_in + e_w)), ecol, "edge")
        if al.val("med", sm_) > 0.1:
            tm = sg * 0.5 * al.val("med", ss)
            for a_, b_ in cut_ranges(lim0, lim1, cuts):
                strip(al, a_, b_, (ss, tm + sg * e_in), (ss, tm + sg * (e_in + e_w)), ecol, "edge")
    # lane lines (3 m dash, 5 m gap; solid for 15 m before a stop line), centre line on undivided two-way roads
    cws = carriageways(al, sm_)
    for ci_, (t0_, t1_, flow, n_) in enumerate(cws):
        solid = [(min(sst, sst + d * 15.0), max(sst, sst + d * 15.0)) for sst, a0, a1, d, k in stops
                 if abs(a0 - t0_) < 2.0 or abs(a1 - t1_) < 2.0]
        lo = np.array([carriageways(al, x)[ci_][0] for x in ss])
        hi = np.array([carriageways(al, x)[ci_][1] for x in ss])
        for k in range(1, n_):
            fr = k / n_
            tk = lo * (1 - fr) + hi * fr
            ph = 3.5 if flow > 0 else 0.5
            s = s0 + ((ph - s0) % 8.0)
            while s < s1:
                for a_, b_ in cut_ranges(max(s, lim0), min(s + 3.0, lim1), cuts + solid):
                    strip(al, a_, b_, (ss, tk - 0.06), (ss, tk + 0.06), "white", "lane")
                s += 8.0
            for z0, z1 in solid:
                for a_, b_ in cut_ranges(max(z0, lim0), min(z1, lim1), cuts):
                    strip(al, a_, b_, (ss, tk - 0.06), (ss, tk + 0.06), "white", "lane")
    if not al.info.get("oneway") and al.val("med", sm_) < 0.1 and al.info.get("centre", "broken") == "broken":
        s = s0 + 2.0
        while s < s1 - 1:
            for a_, b_ in cut_ranges(max(s, lim0), min(s + 3.0, lim1), cuts):
                strip(al, a_, b_, -0.06, 0.06, "white", "centre")
            s += 7.5

# stop lines for the mid-block (bridge seam) crossings: +s traffic stops before s0 (on the bridge approach), -s after s1
for name, c0, c1 in MIDBLOCK_CROSSINGS:
    al = AL[name]
    for t0_, t1_, flow, n_ in carriageways(al, c1 + 2.0):
        tA, tB = t0_ + 0.63, t1_ - 0.63
        if flow > 0:
            strip(al, c0 - 0.9 - STOP_W, c0 - 0.9, tA, tB, "white", "stop")
        else:
            strip(al, c1 + STOP_GAP, c1 + STOP_GAP + STOP_W, tA, tB, "white", "stop")

# zebra crossings
for c in CROSSINGS:
    al = AL[c["al"]]
    sm = 0.5 * (c["s0"] + c["s1"])
    tl, tr = float(al.edge_t("L", sm)), float(al.edge_t("R", sm))
    hm = 0.5 * float(al.val("med", sm))
    med_here = any(m["al"] == al.name and m["s0"] < c["s1"] and m["s1"] > c["s0"] for m in MEDIANS)
    t = tr + 0.4
    while t + 0.5 <= tl - 0.4 + 1e-6:
        if not (med_here and (t + 0.5 > -hm - 0.3 and t < hm + 0.3)):
            strip(al, c["s0"], c["s1"], t, t + 0.5, "white", "zebra")
        t += 1.0

print("segments", len(SEGS), "medians", len(MEDIANS), "runs", len(RUNS), "crossings", len(CROSSINGS), "marks", len(MARKS))


# ======================================================================= export
def L2(a):
    return np.round(np.asarray(a, float), 4).tolist()


OUT = dict(
    note="Element 3 road layout (Blender metres, x east, y north). Generated by scripts/03_roads_layout.py.",
    params=dict(EXT=EXT),
    alignments={a.name: dict(P=L2(a.P), s=L2(a.s), Nl=L2(a.Nl), cls=a.cls, info={k: v for k, v in a.info.items()},
                             med=L2(a.val("med", a.s)), edgeL=L2(a.edge_t("L", a.s)), edgeR=L2(a.edge_t("R", a.s)),
                             fpl=L2(a.fp("L", a.s)), fpr=L2(a.fp("R", a.s)), camber=L2(a.val("camber", a.s)))
                for a in AL.values()},
    segments=SEGS and [dict({k: v for k, v in s.items() if k != "med_range"}) for s in SEGS],
    junctions=[dict(name=j.name, xy=L2(j.xy), poly=L2(j.polygon(EXT)), poly_kerb=L2(j.polygon(0.0)), info=j.info,
                    arms=[dict(al=a.al.name, sJ=a.sJ, d=a.d, mouth=a.mouth, label=a.label) for a in j.arms])
               for j in JUNCS],
    medians=[dict(al=m["al"], s0=m["s0"], s1=m["s1"], end0=m["end0"], end1=m["end1"], loop=L2(m["loop"])) for m in MEDIANS],
    runs=[dict(P=L2(r["P"]), fp=L2(r["fp"]), kerb=r["kerb"], fptype=r["fptype"], drop=L2(r["drop"]), closed=r["closed"],
               src=r["src"], median=r.get("median", False), island=r.get("island", False)) for r in RUNS],
    crossings=CROSSINGS,
    marks=[dict(L=L2(m["L"]), R=L2(m["R"]), col=m["col"], kind=m["kind"], al=m["al"]) for m in MARKS],
)
json.dump(OUT, open(os.path.join(D3, "layout.json"), "w"))
print("wrote", os.path.join(D3, "layout.json"))

# ======================================================================= plan plot
if __name__ == "__main__":
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def plot(ax):
        for r in OSM.values():
            P = np.array(r["pts"])
            ax.plot(P[:, 0], P[:, 1], "-", color="0.85", lw=0.5, zorder=0)
        for sg in SEGS:
            al = AL[sg["al"]]
            ss = np.linspace(sg["s0"], sg["s1"], max(2, int((sg["s1"] - sg["s0"]) / 2)))
            a = al.pt(ss, al.edge_t("L", ss) + EXT)
            b = al.pt(ss, al.edge_t("R", ss) - EXT)
            P = np.r_[a, b[::-1]]
            ax.fill(P[:, 0], P[:, 1], color="0.55", alpha=0.6, lw=0)
        for j in JUNCS:
            P = j.polygon(EXT)
            ax.fill(P[:, 0], P[:, 1], color="0.35", alpha=0.6, lw=0)
        for r in RUNS:
            P = r["P"]
            if not r.get("median"):
                T = np.gradient(P, axis=0)
                T /= np.maximum(np.linalg.norm(T, axis=1)[:, None], 1e-9)
                nb = np.c_[T[:, 1], -T[:, 0]]
                B = P + nb * r["fp"][:, None]
                Q = np.r_[P, B[::-1]]
                ax.fill(Q[:, 0], Q[:, 1], color="tan", alpha=0.7, lw=0)
            else:
                ax.fill(P[:, 0], P[:, 1], color="olivedrab", alpha=0.8, lw=0)
            low = r["drop"] < 0.99
            ax.plot(P[:, 0], P[:, 1], "-", color="k", lw=0.8)
            ax.plot(P[low, 0], P[low, 1], ".", color="red", ms=1.5)
        for m in MARKS:
            Q = np.r_[m["L"], m["R"][::-1]]
            ax.fill(Q[:, 0], Q[:, 1], color="white" if m["col"] == "white" else "gold", lw=0)
        for a in AL.values():
            ax.plot(a.P[:, 0], a.P[:, 1], "b-.", lw=0.3)

    sub = sys.argv[1:] or ["all"]
    views = {"all": (0, 1400, 0, 1400), "siva": (500, 640, 560, 660), "wall": (420, 560, 140, 260), "var": (560, 720, 760, 880),
             "wm": (620, 840, 1060, 1400), "west": (0, 420, 150, 760), "wallw": (120, 260, 160, 280)}
    for v in sub if sub != ["all"] else views:
        x0, x1, y0, y1 = views[v]
        fig, ax = plt.subplots(figsize=(12, 12 * (y1 - y0) / (x1 - x0)))
        plot(ax)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_aspect("equal")
        ax.grid(True, lw=0.3)
        fig.savefig(os.path.join(D3, f"plan_{v}.png"), dpi=80, bbox_inches="tight")
        plt.close(fig)
