"""Software preview renderer for the tree meshes: leaf cards and fronds are cut with the same alpha masks as M_Foliage
(foliage_mask.py), so previews show what the game draws. CPU only (numpy), z-buffered splatting of dense barycentric samples.

render(items, cam, size) -> HxWx3 float image, items = [(tree_lib.Mesh, offset (x, y, z), R per-instance random)].
cam: dict(kind="ortho", centre=(x, z), width=m, view_dir="y") or dict(kind="persp", eye=(x,y,z), target=(x,y,z), fov=deg).
Lighting is a preview approximation (sun + sky + crown-depth occlusion), not the engine's.
"""
import math

import numpy as np

import foliage_mask as FM

SUN = np.array([0.45, -0.55, 0.70])
SUN = SUN / np.linalg.norm(SUN)


def _mesh_arrays(mesh, off, R):
    P, N, UV, C, part, par = [], [], [], [], [], []
    for mat, tris in mesh.groups.items():
        head, hexs = mat.split("_", 1) if "_" in mat else (mat, "5a6e32")
        col = np.array([int(hexs[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]) ** 2.2
        if head.startswith("bark"):
            pk, pp = 0, float(head[4:] or 0)
        elif head.startswith("frond"):
            pk, pp = 1, 0.0
        elif head.startswith(("leaf", "bloom")):
            pk, pp = 5, float(head[-1])
        else:
            pk, pp = 4, 0.0
        for p, n, uv in tris:
            P.append(p)
            N.append(n)
            UV.append(uv)
            C.append(col)
            part.append(pk)
            par.append(pp)
    P = np.asarray(P, np.float64) + np.asarray(off)[None, None, :]
    return dict(P=P, N=np.asarray(N, np.float64), UV=np.asarray(UV, np.float64), C=np.asarray(C), part=np.asarray(part),
                par=np.asarray(par), R=np.full(len(P), R))


def card_ids(P0_m):
    """Same card id as LoadTreeObj (hash of the card's first corner in cm)."""
    q = np.floor(P0_m * 100.0 * 0.73).astype(np.int64) & 0xFFFFFFFF
    hsh = ((q[:, 0] * 73856093) & 0xFFFFFFFF) ^ ((q[:, 1] * 19349663) & 0xFFFFFFFF) ^ ((q[:, 2] * 83492791) & 0xFFFFFFFF)
    return (hsh >> 7) % 16


def frond_mask(u, v, R):
    """Palm frond leaflets: keep in step with the frond branch of the Foliage HLSL."""
    au = np.abs(u)
    if FM.LEGACY:
        k = v * 44.0 - au * 1.6 + R * 7.0
        return (au < 0.045) | ((np.mod(k, 1.0) < 0.58) & (au < 0.96 - 0.3 * FM.h(np.floor(k), R * 53.0 + np.sign(u))))
    k = v * 80.0 - au * 6.0 + R * 7.0
    leaflet = np.mod(k, 1.0) < 0.52
    ln = 0.97 - 0.28 * FM.h(np.floor(k), R * 53.0 + np.sign(u))
    return (au < 0.03) | (leaflet & (au < ln) & (v > 0.04))


def _project(P, cam, W, H):
    if cam["kind"] == "ortho":
        cx, cz = cam["centre"]
        s = W / cam["width"]
        x = (P[..., 0] - cx) * s + W / 2
        y = H / 2 - (P[..., 2] - cz) * s
        d = P[..., 1]
        return x, y, d, np.ones_like(d, bool)
    eye, tgt = np.asarray(cam["eye"], float), np.asarray(cam["target"], float)
    f = tgt - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    rel = P - eye
    zc = rel @ f
    xc = rel @ r
    yc = rel @ u
    foc = (W / 2) / math.tan(math.radians(cam["fov"]) / 2)
    zz = np.maximum(zc, 1e-3)
    return W / 2 + xc / zz * foc, H / 2 - yc / zz * foc, zc, zc > 0.15


def render(items, cam, size=(1600, 900), bg_top=(0.62, 0.72, 0.82), bg_bot=(0.86, 0.87, 0.84), occlusion=True, max_batch=3_000_000):
    W, H = size
    zbuf = np.full(W * H, np.inf)
    cbuf = np.zeros((W * H, 3))
    for mesh, off, R in items:
        A = _mesh_arrays(mesh, off, R)
        if not len(A["P"]):
            continue
        # crown-depth occlusion: leaves deep inside the crown are darker (stands in for the self-shadowing the engine does)
        occ = np.ones(len(A["P"]))
        leafy = A["part"] == 5
        if occlusion and leafy.sum() > 50:
            cen = A["P"][leafy].mean(axis=(0, 1))
            dd = A["P"][:, 0, :] - cen
            sc = np.percentile(np.abs(A["P"][leafy][:, 0, :] - cen), 92, axis=0) + 1e-3
            rel = np.sqrt(((dd / sc) ** 2).sum(1))
            occ = np.where(leafy, 0.38 + 0.62 * np.clip(rel, 0, 1) ** 1.4, 1.0)
            occ = np.where(~leafy & (A["part"] != 4), 0.55 + 0.45 * np.clip(rel, 0, 1), occ)
        cid = card_ids(A["P"][:, 0, :] - np.asarray(off)[None, :])
        x, y, d, ok = _project(A["P"], cam, W, H)
        valid = ok.all(1)
        inview = valid & (x.max(1) >= 0) & (x.min(1) < W) & (y.max(1) >= 0) & (y.min(1) < H)
        idx = np.nonzero(inview)[0]
        if not len(idx):
            continue
        e = np.maximum.reduce([np.hypot(x[idx, a] - x[idx, b], y[idx, a] - y[idx, b]) for a, b in ((0, 1), (1, 2), (2, 0))])
        nsub = np.clip(np.ceil(e * 1.5), 1, 900).astype(int)
        for n in np.unique(nsub):
            sel = idx[nsub == n]
            i_, j_ = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
            m = (i_ + j_) <= n
            ba = (i_[m] / n)[None, :]
            bb = (j_[m] / n)[None, :]
            bc = 1.0 - ba - bb
            per = max(1, max_batch // ba.shape[1])
            for s0 in range(0, len(sel), per):
                t = sel[s0:s0 + per]

                def interp(V):
                    return V[t, 0, None] * ba + V[t, 1, None] * bb + V[t, 2, None] * bc
                px = interp(x).ravel()
                py = interp(y).ravel()
                pd = interp(d).ravel()
                tri = np.repeat(t, ba.shape[1])
                keep = (px >= 0) & (px < W) & (py >= 0) & (py < H)
                px, py, pd, tri = px[keep], py[keep], pd[keep], tri[keep]
                ubar = np.repeat(np.arange(len(t)), ba.shape[1])[keep]
                wa, wb, wc = ba.repeat(len(t), 0).ravel()[keep], bb.repeat(len(t), 0).ravel()[keep], bc.repeat(len(t), 0).ravel()[keep]
                uv = (A["UV"][tri, 0] * wa[:, None] + A["UV"][tri, 1] * wb[:, None] + A["UV"][tri, 2] * wc[:, None])
                nr = (A["N"][tri, 0] * wa[:, None] + A["N"][tri, 1] * wb[:, None] + A["N"][tri, 2] * wc[:, None])
                nr /= np.linalg.norm(nr, axis=1, keepdims=True) + 1e-9
                part = A["part"][tri]
                alive = np.ones(len(tri), bool)
                shade = np.full(len(tri), 0.5)
                vein = np.zeros(len(tri))
                Rv = A["R"][tri]
                fr = part == 1
                if fr.any():
                    alive[fr] = frond_mask(uv[fr, 0], uv[fr, 1], Rv[fr])
                lc = part == 5
                if lc.any():
                    st = A["par"][tri]
                    seed = Rv * 31.0 + cid[tri] * 7.31
                    for s in np.unique(st[lc]):
                        g = lc & (st == s)
                        cv, sh, vn = FM.mask(int(s), uv[g], seed[g])
                        alive[g] = cv
                        shade[g] = sh
                        vein[g] = vn
                if not alive.any():
                    continue
                px, py, pd, tri, uv, nr, part, shade, vein, Rv = (a[alive] for a in (px, py, pd, tri, uv, nr, part, shade, vein, Rv))
                base = A["C"][tri]
                tint = np.array([0.82, 0.92, 0.72])[None, :] * (1 - Rv[:, None]) + np.array([1.18, 1.06, 0.80])[None, :] * Rv[:, None]
                col = base.copy()
                leaf = part == 5
                sun = 0.58 + 0.42 * np.clip(nr[:, 2] * 0.5 + 0.5, 0, 1)
                col[leaf] = (base * tint * (sun * (0.62 + 0.62 * shade))[:, None])[leaf] * (1 - 0.3 * vein[leaf, None])
                fro = part == 1
                col[fro] = (base * tint)[fro] * (0.78 + 0.2 * np.sin(uv[fro, 1] * 40.0)[:, None] * 0.2)
                col[fro] *= 1 - 0.55 * 0.6 * np.clip((uv[fro, 1] - 0.8) / 0.2, 0, 1)[:, None]
                bk = (part == 0) & (A["par"][tri] > 0)
                if bk.any():
                    ring = 0.72 + 0.28 * np.clip((np.abs(np.mod(uv[bk, 1] * A["par"][tri][bk], 1.0) - 0.5) - 0.05) / 0.25, 0, 1)
                    col[bk] *= ring[:, None]
                ndl = (nr @ SUN)
                lam = np.where(leaf | fro, 0.35 + 0.65 * np.abs(ndl) * np.where(ndl > 0, 1.0, 0.55), 0.3 + 0.7 * np.clip(ndl, 0, 1))
                light = (lam * occ[tri])[:, None] * np.array([1.25, 1.18, 1.05]) + np.array([0.22, 0.26, 0.32]) * occ[tri][:, None] * 0.6
                rgb = col * light
                pix = py.astype(np.int64) * W + px.astype(np.int64)
                o = np.lexsort((pd, pix))
                pix, pd, rgb = pix[o], pd[o], rgb[o]
                first = np.r_[True, pix[1:] != pix[:-1]]
                pix, pd, rgb = pix[first], pd[first], rgb[first]
                w = pd < zbuf[pix]
                zbuf[pix[w]] = pd[w]
                cbuf[pix[w]] = rgb[w]
    img = cbuf.reshape(H, W, 3)
    empty = np.isinf(zbuf).reshape(H, W)
    grad = np.linspace(0, 1, H)[:, None, None]
    bg = np.array(bg_top)[None, None, :] * (1 - grad) + np.array(bg_bot)[None, None, :] * grad
    lin = np.clip(img * 1.6, 0, None)
    out = np.clip(lin / (1 + lin * 0.35), 0, 1) ** (1 / 2.2)                 # soft tone map, to sRGB
    out = np.where(empty[..., None], bg.repeat(W, 1), out)
    return out


def save(img, path):
    from PIL import Image
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(path)
