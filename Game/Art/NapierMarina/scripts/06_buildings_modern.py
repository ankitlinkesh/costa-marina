"""Element 6, redesigned streets: well-kept, present-day Chennai buildings (used by 06_buildings_build.py --modern <road,...>).

Styles: mixed (painted flats over shops, the common case; without trades a family house), apartment (glass balconies),
office (curtain wall), hotel, showroom (two glazed floors), campus (institutional blocks).  Clean paint, lit and stocked shops, no decay.  Shop and company names are invented.
Local frame as in 06_buildings_lib.py: x along the street front, y into the lot, z up, front face at y = 0.
"""
import json
import math
import os

import bpy
import numpy as np
from mathutils import Matrix, Vector

T = 0.25                                             # wall thickness
PAINTS = [(0.95, 0.94, 0.91), (0.95, 0.78, 0.42), (0.90, 0.62, 0.50), (0.42, 0.66, 0.68), (0.95, 0.91, 0.82), (0.70, 0.80, 0.70),
          (0.86, 0.52, 0.38), (0.93, 0.86, 0.70), (0.48, 0.60, 0.74), (0.95, 0.95, 0.95), (0.93, 0.83, 0.60), (0.82, 0.70, 0.78)]
TRIMS = [(0.97, 0.97, 0.96), (0.30, 0.31, 0.33), (0.97, 0.96, 0.93), (0.45, 0.42, 0.39)]
CAMPUS = [(0.94, 0.92, 0.86), (0.95, 0.95, 0.93), (0.92, 0.86, 0.74), (0.88, 0.88, 0.86)]
OFFICES = ["CORAL BAY", "MERIDIAN HOUSE", "TIDEWATER", "PALMYRA CENTRE"]
HOTELS = ["HOTEL SEABREEZE", "THE CASUARINA", "HOTEL NEITHAL"]


MAIN = ("WALL", "ADAMS", "SIVA", "MW")               # shopping streets wide enough for offices and hotels


class Modern:
    def __init__(self, L, MAT, module_coll, doors, wall_with_openings):
        self.L, self.MAT, self.walls = L, MAT, wall_with_openings
        self.doors = doors
        self.count = {}
        self.far = False                             # background lot: no plants
        self.shops = 0
        self.used = {}                               # boards used per trade: neighbours never show the same one
        self._materials()
        self._signs()
        self.plants = self._plants(module_coll)

    # ------------------------------------------------------------------ materials
    def _render(self, name, attr):
        """clean painted render: fine plaster grain x paint colour, only a little dust in the corners"""
        L = self.L
        mat = bpy.data.materials.new(name)
        b = L.NB(mat)
        tc = b.node("ShaderNodeTexCoord")
        uv = b.vscale(tc.outputs["UV"], 0.5)
        bw = b.node("ShaderNodeRGBToBW")
        b.link(b.tex(L.ph("painted_plaster_wall", "diff"), uv).outputs["Color"], bw.inputs[0])
        grain = b.mixf(0.2, 1.0, b.math("MULTIPLY", bw.outputs[0], 2.1))
        cc = b.node("ShaderNodeCombineColor")
        for i in range(3):
            b.link(grain, cc.inputs[i])
        col = b.mix(1.0, b.objattr(attr).outputs["Color"], cc.outputs[0], "MULTIPLY")
        ao = b.node("ShaderNodeAmbientOcclusion", samples=6)
        ao.inputs["Distance"].default_value = 0.3
        col = b.mix(b.math("MULTIPLY", b.math("SUBTRACT", 1.0, ao.outputs["AO"]), 0.3), col, (0.5, 0.48, 0.44, 1), "MULTIPLY")
        nm = b.normal_map(b.tex(L.ph("painted_plaster_wall", "nor_gl"), uv, False).outputs["Color"], 0.35)
        b.out(b.bsdf(col, 0.7, nm, spec=0.35).outputs[0])
        return mat

    def _panel(self, name, col, w, h, rough, metal=0.0, var=0.06, joint=0.35):
        """cladding panels w x h metres with fine joints and slight panel-to-panel variation"""
        L = self.L
        mat = bpy.data.materials.new(name)
        b = L.NB(mat)
        tc = b.node("ShaderNodeTexCoord")
        br = b.node("ShaderNodeTexBrick", offset=0.0)
        b.link(tc.outputs["UV"], br.inputs["Vector"])
        c = L.srgb(col)
        for k, v in (("Scale", 1.0), ("Brick Width", w), ("Row Height", h), ("Mortar Size", 0.006), ("Mortar Smooth", 0.1), ("Bias", 0.0),
                     ("Color1", tuple(x * (1 - var) for x in c) + (1,)), ("Color2", tuple(min(1, x * (1 + var)) for x in c) + (1,)),
                     ("Mortar", tuple(x * joint for x in c) + (1,))):
            br.inputs[k].default_value = v
        b.out(b.bsdf(br.outputs["Color"], rough, metal=metal).outputs[0])
        return mat

    def _tower_glass(self, name, col):
        """tinted facade glass: reflective and opaque, each pane a slightly different tone"""
        L = self.L
        mat = bpy.data.materials.new(name)
        b = L.NB(mat)
        rnd = b.node("ShaderNodeNewGeometry").outputs["Random Per Island"]
        c = np.array(col)
        sh = b.bsdf(b.mix(rnd, tuple(c * 0.6) + (1,), tuple(c * 1.5) + (1,)), 0.04, metal=0.35, spec=1.0)
        b.out(sh.outputs[0])
        return mat

    def _clear_glass(self):
        mat = bpy.data.materials.new("M6M_ClearGlass")
        b = self.L.NB(mat)
        fr = b.node("ShaderNodeFresnel", in_IOR=1.45)
        mix = b.node("ShaderNodeMixShader")
        tr = b.node("ShaderNodeBsdfTransparent", in_Color=(0.93, 0.97, 0.96, 1))
        gl = b.node("ShaderNodeBsdfGlossy", in_Roughness=0.02)
        b.link(fr.outputs[0], mix.inputs[0])
        b.link(tr.outputs[0], mix.inputs[1])
        b.link(gl.outputs[0], mix.inputs[2])
        b.out(mix.outputs[0])
        return mat

    def _materials(self):
        L, M = self.L, self.MAT
        f = L.flat
        M["m_wall"] = self._render("M6M_Render", "paint")
        M["m_trim"] = self._render("M6M_Trim", "trim")
        M["m_acp"] = self._panel("M6M_PanelLight", (0.86, 0.87, 0.88), 1.2, 0.9, 0.35, 0.3)
        M["m_acp_d"] = self._panel("M6M_PanelDark", (0.24, 0.26, 0.29), 1.2, 0.9, 0.35, 0.4)
        M["m_stone"] = self._panel("M6M_Stone", (0.80, 0.70, 0.57), 0.6, 0.3, 0.6, var=0.10, joint=0.6)
        M["m_stone_d"] = self._panel("M6M_StoneDark", (0.36, 0.34, 0.33), 0.6, 0.3, 0.5, var=0.15, joint=0.5)
        M["m_brick"] = L.textured("M6M_Brick", "large_red_bricks", 2.0, (1.0, 0.92, 0.86))
        M["m_paver"] = L.textured("M6M_Paver", "square_concrete_pavers", 2.0, (0.95, 0.94, 0.92))
        M["m_granite"] = L.textured("M6M_Granite", "granite_tile_04", 2.0)
        M["m_frame"] = f("M6M_FrameDark", (0.16, 0.17, 0.18), 0.35, metal=0.5)
        M["m_steel"] = f("M6M_Steel", (0.75, 0.76, 0.77), 0.25, metal=0.9)
        M["m_batten"] = f("M6M_WoodBatten", (0.58, 0.38, 0.23), 0.5)
        M["m_glass"] = self._tower_glass("M6M_GlassBlue", (0.045, 0.085, 0.11))
        M["m_spandrel"] = self._tower_glass("M6M_Spandrel", (0.025, 0.04, 0.05))
        M["m_clear"] = self._clear_glass()
        M["m_white"] = f("M6M_InteriorWhite", (0.92, 0.91, 0.89), 0.6)
        M["m_tile"] = f("M6M_InteriorFloor", (0.80, 0.77, 0.72), 0.2)
        M["m_oak"] = f("M6M_Oak", (0.70, 0.52, 0.34), 0.45)
        M["m_black"] = f("M6M_Black", (0.07, 0.07, 0.08), 0.4)
        M["m_green"] = f("M6M_PharmacyGreen", (0.05, 0.52, 0.33), 0.4)
        M["m_led"] = f("M6M_LedPanel", (1, 0.95, 0.88), 0.3, emit=(1.0, 0.95, 0.88), emit_str=14.0)
        M["m_letter"] = f("M6M_Letters", (0.97, 0.97, 0.95), 0.35, emit=(1, 0.98, 0.94), emit_str=0.8)
        M["m_solar"] = self._panel("M6M_Solar", (0.06, 0.09, 0.20), 1.0, 1.6, 0.12, 0.2, joint=3.0)
        M["m_awning"] = f("M6M_Awning", (0.55, 0.16, 0.12), 0.8)
        M["m_screen"] = f("M6M_Screens", (0.1, 0.1, 0.1), 0.15, emit=(0.35, 0.6, 1.0), emit_str=3.0)
        M["m_cloth"] = f("M6M_Garments", (0.5, 0.5, 0.5), 0.85, per_island=True, rnd_tints=[
            (0.62, 0.10, 0.20), (0.90, 0.68, 0.22), (0.10, 0.36, 0.42), (0.94, 0.90, 0.82), (0.20, 0.24, 0.50), (0.82, 0.42, 0.30),
            (0.36, 0.50, 0.32), (0.52, 0.20, 0.42)])
        M["m_pack"] = f("M6M_Packs", (0.5, 0.5, 0.5), 0.45, per_island=True, rnd_tints=[
            (0.95, 0.95, 0.95), (0.20, 0.55, 0.75), (0.95, 0.95, 0.95), (0.20, 0.62, 0.45), (0.95, 0.62, 0.25), (0.88, 0.90, 0.93)])
        M["m_book"] = f("M6M_Books", (0.5, 0.5, 0.5), 0.6, per_island=True, rnd_tints=[
            (0.60, 0.16, 0.14), (0.14, 0.26, 0.42), (0.90, 0.84, 0.70), (0.18, 0.38, 0.28), (0.86, 0.60, 0.20), (0.32, 0.22, 0.18)])

    def _signs(self):
        d = os.path.join(self.L.D6, "signs_modern")
        self.signs = {}
        for i, s in enumerate(json.load(open(os.path.join(d, "signs.json"), encoding="utf-8"))):
            mat = bpy.data.materials.new(f"M6_Sign_modern_{i:02d}")          # prefix: the build script maps 0-1 UVs on it
            b = self.L.NB(mat)
            t = b.tex(os.path.join(d, s["file"]), b.node("ShaderNodeTexCoord").outputs["UV"])
            t.extension = "EXTEND"
            sh = b.bsdf(t.outputs["Color"], 0.4)
            b.link(t.outputs["Color"], sh.inputs["Emission Color"])
            sh.inputs["Emission Strength"].default_value = 0.25
            b.out(sh.outputs[0])
            self.MAT[f"m_sign{i}"] = mat
            self.MAT[f"m_signbg{i}"] = self.L.flat(f"M6M_SignBack_{i:02d}", s["bg"], 0.4)
            self.signs.setdefault(s["trade"], []).append(i)

    def _plants(self, parent):
        """Poly Haven shrubs (CC0), one mesh each, scaled so the instance is 1 m tall with its foot at the origin"""
        out = []
        for a in ("shrub_01", "shrub_02", "shrub_04"):
            obs = self.L.append_ph(a)
            o = min((o for o in obs if o.type == "MESH"), key=lambda o: len(o.data.polygons))
            o.parent = None
            o.matrix_world = Matrix.Identity(4)
            bb = [Vector(v) for v in o.bound_box]
            lo, hi = [Vector([fn(v[k] for v in bb) for k in range(3)]) for fn in (min, max)]
            s = 1.0 / max(hi.z - lo.z, 1e-3)
            o.matrix_world = Matrix.Scale(s, 4) @ Matrix.Translation((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z))
            c = bpy.data.collections.new("MOD_M_" + a)
            parent.children.link(c)
            c.objects.link(o)
            out.append(c)
        return out

    # ------------------------------------------------------------------ parts
    def text(self, m, s, xc, zc, size, y, mat="m_letter", max_w=None):
        """raised letters on the plane y, centred at (xc, zc)"""
        cu = bpy.data.curves.new("txt", "FONT")
        cu.body, cu.size, cu.extrude = s, size, 0.03
        cu.resolution_u = 3
        cu.align_x, cu.align_y = "CENTER", "CENTER"
        ob = bpy.data.objects.new("txt", cu)
        me = bpy.data.meshes.new_from_object(ob)
        w = max((v.co.x for v in me.vertices), default=0) * 2
        k = min(1.0, max_w / w) if max_w and w > 0 else 1.0
        for p in me.polygons:
            m.face([(xc + me.vertices[i].co.x * k, y - 0.03 - me.vertices[i].co.z, zc + me.vertices[i].co.y * k) for i in p.vertices], mat)
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(cu)
        bpy.data.meshes.remove(me)

    def glazing(self, m, x0, x1, z0, z1, y, pane=1.3, glass="m_clear", frame="m_frame", rails=(), fw=0.05):
        n = max(1, int(round((x1 - x0) / pane)))
        xs = np.linspace(x0, x1, n + 1)
        zs = [z0, *[r for r in rails if z0 < r < z1], z1]
        for a, b in zip(xs[:-1], xs[1:]):
            for c, d in zip(zs[:-1], zs[1:]):
                g = fw / 2                    # separate panes: each gets its own tone
                m.face([(a + g, y, c + g), (b - g, y, c + g), (b - g, y, d - g), (a + g, y, d - g)], glass)
        for x in xs:
            m.box(max(x0, x - fw / 2), min(x1, x + fw / 2), y - 0.04, y + 0.06, z0, z1, frame)
        for z in zs:
            m.box(x0, x1, y - 0.04, y + 0.06, max(z0, z - fw / 2), min(z1, z + fw / 2), frame)

    def window(self, m, a, b, za, zb, hood=True, box=None):
        self.glazing(m, a, b, za, zb, 0.13, pane=0.8, glass="m_glass")
        m.box(a - 0.05, b + 0.05, -0.06, 0.1, za - 0.06, za, "m_trim")
        if box:                               # projecting frame around the opening
            for q in ((a - 0.1, a, za - 0.1, zb + 0.1), (b, b + 0.1, za - 0.1, zb + 0.1), (a, b, zb, zb + 0.1), (a, b, za - 0.1, za)):
                m.box(q[0], q[1], -0.22, 0.02, q[2], q[3], box)
        elif hood:                            # slim chajja
            m.box(a - 0.15, b + 0.15, -0.5, 0.0, zb + 0.06, zb + 0.14, "m_trim")

    def plant(self, insts, rng, x, y, z, h):
        if self.far:
            return
        insts.append((rng.choice(self.plants), Matrix.Translation((x, y, z)) @ Matrix.Rotation(rng.uniform(0, 6.28), 4, "Z") @ Matrix.Scale(h, 4)))

    def planter(self, m, insts, rng, x0, x1, y0, z, h=0.4):
        m.box(x0, x1, y0, y0 + 0.32, z, z + h, "m_stone_d")
        for x in np.arange(x0 + 0.25, x1 - 0.1, 0.45):
            self.plant(insts, rng, x, y0 + 0.16, z + h - 0.05, rng.uniform(0.4, 0.65))

    def interior(self, m, rng, x0, x1, depth, h, trade):
        """a lit, stocked shop between x0 and x1, from behind the glass to `depth`"""
        ya = T + 0.1
        m.box(x0, x1, ya, depth, -0.02, 0.02, "m_tile")
        m.box(x0, x1, depth, depth + 0.1, 0, h, "m_white")
        m.box(x0, x0 + 0.08, ya, depth, 0, h, "m_white")
        m.box(x1 - 0.08, x1, ya, depth, 0, h, "m_white")
        m.box(x0, x1, ya, depth, h, h + 0.08, "m_white")
        for x in np.arange(x0 + 0.9, x1 - 0.3, 1.6):
            for y in np.arange(ya + 0.7, depth - 0.3, 1.5):
                m.box(x - 0.45, x + 0.45, y - 0.15, y + 0.15, h - 0.04, h - 0.01, "m_led")
        shelf, goods, zs = {"textile": ("m_oak", "m_cloth", (0.5, 0.95, 1.4, 1.85, 2.3)), "cafe": ("m_oak", "m_pack", (1.5, 2.0)),
                            "pharmacy": ("m_white", "m_pack", (0.4, 0.8, 1.2, 1.6, 2.0, 2.4)), "electronics": ("m_white", "m_pack", (0.4,)),
                            "books": ("m_oak", "m_book", (0.3, 0.7, 1.1, 1.5, 1.9, 2.3))}[trade]

        def goods_row(u0, u1, put, z):
            u = u0
            while u < u1 - 0.06:
                w, g = {"textile": (rng.uniform(0.28, 0.4), rng.uniform(0.18, 0.34)), "books": (rng.uniform(0.04, 0.09), rng.uniform(0.2, 0.3))
                        }.get(trade, (rng.uniform(0.1, 0.22), rng.uniform(0.14, 0.28)))
                w = min(w, u1 - u)
                put(u, u + w - 0.01, z, z + g)
                u += w + 0.012
        for z in zs:                                                     # back wall and both side walls
            m.box(x0 + 0.1, x1 - 0.1, depth - 0.4, depth, z - 0.03, z, shelf)
            goods_row(x0 + 0.15, x1 - 0.15, lambda a, b, c, d: m.box(a, b, depth - 0.36, depth - 0.06, c, d, goods), z)
            if trade in ("pharmacy", "books", "textile"):
                for s0, s1 in ((x0 + 0.08, x0 + 0.42), (x1 - 0.42, x1 - 0.08)):
                    m.box(s0, s1, ya + 0.9, depth - 0.45, z - 0.03, z, shelf)
                    goods_row(ya + 0.95, depth - 0.5, lambda a, b, c, d: m.box(s0 + 0.03, s1 - 0.03, a, b, c, d, goods), z)
        xm = (x0 + x1) / 2
        if trade == "textile":
            for x in np.arange(x0 + 1.1, x1 - 0.9, 1.5):                 # rails of hanging garments behind the window
                m.box(x - 0.5, x + 0.5, ya + 0.9, ya + 0.93, 1.55, 1.58, "m_steel")
                for e in (x - 0.5, x + 0.48):
                    m.box(e, e + 0.02, ya + 0.9, ya + 0.93, 0, 1.55, "m_steel")
                for g in np.arange(x - 0.44, x + 0.42, 0.09):
                    m.box(g, g + 0.05, ya + 0.7, ya + 1.12, rng.uniform(0.35, 0.65), 1.5, "m_cloth")
        elif trade == "cafe":
            m.box(x0 + 0.08, x1 - 0.08, depth - 0.02, depth, 0, 1.4, "m_brick")
            for s0, s1, d in ((x0 + 0.08, x0 + 0.12, 1), (x1 - 0.12, x1 - 0.08, -1)):     # timber dado and framed pictures on the side walls
                m.box(s0, s1, ya, depth, 0, 1.0, "m_oak")
                for y in np.arange(ya + 0.5, depth - 0.9, 1.1):
                    m.box(s0, s1, y, y + 0.7, 1.35, 2.15, "m_black")
                    e = s1 + 0.003 if d > 0 else s0 - 0.003
                    m.box(min(e, e - d * 0.002), max(e, e - d * 0.002), y + 0.05, y + 0.65, 1.4, 2.1, "m_cloth")
            m.box(xm - 1.2, xm + 1.2, depth - 1.6, depth - 1.0, 0, 1.05, "m_oak")
            m.box(xm - 1.25, xm + 1.25, depth - 1.65, depth - 0.95, 1.05, 1.1, "m_granite")
            for x in np.arange(x0 + 0.9, x1 - 0.5, 1.5):
                y = ya + 0.9
                m.cyl(x, y, 0.72, 0.76, 0.34, "m_oak", 20)
                m.cyl(x, y, 0.02, 0.72, 0.03, "m_black", 8)
                m.cyl(x, y, 2.1, 2.3, 0.16, "m_black", 14, caps=(False, True), r1=0.05)
                m.cyl(x, y, 2.09, 2.11, 0.12, "m_led", 14)
                for sx in (-0.6, 0.6):
                    m.box(x + sx - 0.2, x + sx + 0.2, y - 0.2, y + 0.2, 0.42, 0.46, "m_oak")
                    m.box(x + sx * 1.3 - 0.02, x + sx * 1.3 + 0.02, y - 0.2, y + 0.2, 0.46, 0.85, "m_oak")
                    for lx in (-0.17, 0.17):
                        for ly in (-0.17, 0.17):
                            m.box(x + sx + lx - 0.015, x + sx + lx + 0.015, y + ly - 0.015, y + ly + 0.015, 0.02, 0.42, "m_black")
        elif trade == "pharmacy":
            m.box(x0 + 0.9, x1 - 0.9, depth - 1.5, depth - 1.0, 0, 1.0, "m_white")
            m.box(x0 + 0.9, x1 - 0.9, depth - 1.52, depth - 1.5, 0.7, 0.85, "m_green")
        elif trade == "electronics":
            for x in np.arange(x0 + 0.5, x1 - 0.9, 1.15):                # wall of televisions
                m.box(x, x + 1.0, depth - 0.1, depth - 0.04, 1.3, 1.9, "m_black")
                m.face([(x + 0.03, depth - 0.11, 1.33), (x + 0.97, depth - 0.11, 1.33), (x + 0.97, depth - 0.11, 1.87), (x + 0.03, depth - 0.11, 1.87)], "m_screen")
            for x in np.arange(x0 + 0.5, x1 - 1.3, 1.9):                 # demo tables
                m.box(x, x + 1.5, ya + 0.8, ya + 1.5, 0.82, 0.88, "m_oak")
                for e in (x + 0.05, x + 1.39):
                    m.box(e, e + 0.06, ya + 0.85, ya + 1.45, 0.02, 0.82, "m_white")
                for d in np.arange(x + 0.15, x + 1.3, 0.45):
                    m.box(d, d + 0.32, ya + 1.0, ya + 1.2, 0.88, 0.9, "m_steel")
                    m.box(d, d + 0.32, ya + 0.98, ya + 1.0, 0.9, 1.1, "m_black")

    def retail(self, m, rng, lot, W, D, h0, trades, y_sign=-0.18, wall="m_wall"):
        """ground floor of glazed shops with a fascia"""
        n = 2 if W > 8.4 and len(trades) > 1 else 1
        zt = min(3.0, h0 - 0.95)
        depth = min(5.5, D - 0.7)
        for k in range(n):
            x0, x1 = W * k / n + 0.22, W * (k + 1) / n - 0.22
            tr = trades[k % len(trades)]
            self.interior(m, rng, x0, x1, depth, zt, tr)
            self.glazing(m, x0, x1, 0.0, zt, T, pane=1.35, rails=(2.35,))
            xd = x0 + (x1 - x0) / max(1, round((x1 - x0) / 1.35)) * 0.88                       # door handle
            m.box(xd, xd + 0.03, T - 0.11, T - 0.08, 0.8, 1.5, "m_steel")
            self.fascia(m, rng, lot, x0 - 0.1, x1 + 0.1, zt + 0.06, h0 - 0.14, y_sign, tr)
        for x in [W * k / n for k in range(n + 1)]:
            m.box(max(0, x - 0.22), min(W, x + 0.22), 0.0, T + 0.1, 0.0, h0, wall)
        m.box(0, W, 0.0, T, zt, h0, wall)
        m.box(0, W, T, D, h0 - 0.15, h0, "m_white")

    def home_front(self, m, insts, rng, W, h0, y=0.0, wall="m_stone"):
        """ground floor without shops: slatted car gate, timber front door under a canopy, window, planter"""
        gate = W >= 6.5
        ops, x = [], 0.4
        if gate:
            ops.append((x, x + 2.6, 0.0, 2.4))
            x += 3.0
        ops.append((x, x + 1.1, 0.0, 2.3))
        door = x
        x += 1.6
        while x + 1.5 < W - 0.35:
            ops.append((x, x + 1.4, 0.8, 2.3))
            x += 2.3
        self.walls(m, 0, W, 0.0, h0, ops, y, y + T, wall)
        for k, o in enumerate(ops):
            if gate and k == 0:
                m.box(o[0], o[1], y + 0.22, y + 0.24, 0, 2.4, "m_black")
                for z in np.arange(0.06, 2.35, 0.14):
                    m.box(o[0], o[1], y + 0.08, y + 0.12, z, z + 0.1, "m_frame")
            elif o[0] == door:
                m.box(o[0], o[1], y + 0.12, y + 0.17, 0, 2.3, "m_batten")
                m.box(o[0] + 0.12, o[0] + 0.15, y + 0.05, y + 0.08, 0.8, 1.4, "m_steel")
            else:
                f = self.L.MB()
                self.window(f, *o)
                m.extend(f, 0, y, 0)
        m.box(door - 0.3, door + 1.4, y - 0.9, y, 2.45, 2.57, "m_trim")
        m.box(0, W, y + T, y + T + 0.1, h0 - 0.1, h0, "m_white")

    def fascia(self, m, rng, lot, x0, x1, z0, z1, y, trade):
        k = self.used[trade] = self.used.get(trade, -1) + 1
        i = self.signs[trade][k % len(self.signs[trade])]
        m.box(x0, x1, y, 0.0, z0, z1, f"m_signbg{i}")
        w = min(x1 - x0 - 0.1, (z1 - z0 - 0.04) * 4.8)
        h = w / 4.8
        xc, zc, yy = (x0 + x1) / 2, (z0 + z1) / 2, y - 0.004
        m.face([(xc - w / 2, yy, zc - h / 2), (xc + w / 2, yy, zc - h / 2), (xc + w / 2, yy, zc + h / 2), (xc - w / 2, yy, zc + h / 2)], f"m_sign{i}")
        lot["_signuv"] = [1]

    def shell(self, m, insts, rng, lot, W, D, levels, side="m_wall", hood=True, par=1.0):
        """plinth, forecourt, side and back walls (windows where no neighbour stands), roof, parapet, rooftop"""
        base, zf, roof = lot["_base"], lot["_zf"], levels[-1]
        m.box(0, W, 0.0, D, base, 0.0, "m_granite")
        if zf is not None:
            top = zf + 0.03
            m.box(0, W, -0.62, 0.0, base, top, "m_paver")
            n = max(1, int(round(-top / 0.16)))
            for k in range(n):
                m.box(0, W, -0.6 + 0.6 * (k + 1) / (n + 1), 0.0, top, top - top * (k + 1) / (n + 1), "m_granite")
        for s in "LRB":
            Ms, xr = {"B": (Matrix(((-1, 0, 0, W), (0, -1, 0, D), (0, 0, 1, 0), (0, 0, 0, 1))), (0.0, W)),
                      "L": (Matrix(((0, 1, 0, 0), (-1, 0, 0, D), (0, 0, 1, 0), (0, 0, 0, 1))), (0.0, D - T)),
                      "R": (Matrix(((0, -1, 0, W), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))), (T, D))}[s]
            f = self.L.MB()
            ops = []
            if not lot["_nb"][s]:
                n = max(1, int((xr[1] - xr[0]) / 3.0))
                for z in levels[1:-1]:
                    for k in range(n):
                        cx = xr[0] + (xr[1] - xr[0]) * (k + 0.5) / n
                        ops.append((cx - 0.75, cx + 0.75, z + 0.8, z + 2.4))
            self.walls(f, xr[0], xr[1], 0.0, roof + par, ops, 0.0, T, side)
            for (a, b, za, zb) in ops:
                self.window(f, a, b, za, zb, hood=hood)
            for z in levels[1:] if not side.startswith("m_acp") else ():
                f.box(xr[0], xr[1], -0.02, 0.0, z - 0.08, z, "m_trim")
            for fc, mm in zip(f.f, f.m):
                m.face([tuple(Ms @ Vector(f.v[i])) for i in fc], mm)
        m.box(0, W, T, D, roof - 0.15, roof, "m_paver", skip="z")
        for q in ((-0.03, T + 0.03, 0, D + 0.03), (W - T - 0.03, W + 0.03, 0, D + 0.03), (-0.03, W + 0.03, D - T - 0.03, D + 0.03)):
            m.box(*q, roof + par, roof + par + 0.06, "m_trim")
        sw, sd = min(3.0, W * 0.45), min(3.2, D * 0.35)                  # stair head, tanks behind a louvred screen, solar panels
        sx, sy = (0.3 if rng.random() < 0.5 else W - sw - 0.3), D - sd - 0.3
        m.box(sx, sx + sw, sy, sy + sd, roof, roof + 2.5, side)
        m.box(sx - 0.15, sx + sw + 0.15, sy - 0.15, sy + sd + 0.15, roof + 2.5, roof + 2.6, "m_trim")
        insts.append((self.doors["wood"], Matrix.Translation((sx + sw / 2, sy, roof))))
        tx, ty = sx + sw / 2, sy + sd / 2
        m.cyl(tx, ty, roof + 2.6, roof + 3.6, 0.5, "m_white", 20, caps=(False, False))
        m.cyl(tx, ty, roof + 3.6, roof + 3.8, 0.5, "m_white", 20, caps=(False, True), r1=0.2)
        for z in np.arange(roof + 2.7, roof + 3.9, 0.14):
            m.box(sx, sx + sw, sy - 0.02, sy + 0.02, z, z + 0.07, "m_acp")
        ox = sx + sw + 0.5 if sx < W / 2 else 0.5
        for k in range(int(max(0, (W - sw - 1.2)) / 1.1)):
            x, y = ox + k * 1.1, D - 3.0
            if y > 1.5:
                m.face([(x, y, roof + 0.5), (x + 1.0, y, roof + 0.5), (x + 1.0, y + 1.6, roof + 1.0), (x, y + 1.6, roof + 1.0)], "m_solar")

    def rail(self, m, x0, x1, y, z, glass):
        m.box(x0, x1, y - 0.02, y + 0.03, z + 1.03, z + 1.08, "m_steel" if glass else "m_frame")
        if glass:
            for a in np.arange(x0, x1 - 0.2, 1.25):
                b = min(a + 1.23, x1)
                m.face([(a, y, z + 0.06), (b, y, z + 0.06), (b, y, z + 1.03), (a, y, z + 1.03)], "m_clear")
        else:
            for x in np.arange(x0 + 0.02, x1, 0.11):
                m.box(x - 0.006, x + 0.006, y - 0.006, y + 0.006, z, z + 1.03, "m_frame")

    # ------------------------------------------------------------------ styles
    def mixed(self, m, insts, rng, lot, W, D, trades):
        F = (rng.choice([3, 3, 4]) if W >= 6.5 else 3) if trades else rng.choice([2, 2, 3, 3] if W >= 6.5 else [2, 3])
        h0, h = (4.1 if trades else 3.3), 3.2
        lv = [0.0] + [h0 + h * k for k in range(F)]
        brick = rng.random() < (0.6 if "cafe" in trades else 0.1)
        wall = "m_brick" if brick else "m_wall"
        self.shell(m, insts, rng, lot, W, D, lv, wall)
        if trades:
            self.retail(m, rng, lot, W, D, h0, trades, wall="m_stone_d" if not brick else wall)
        else:
            self.home_front(m, insts, rng, W, h0, wall=rng.choice([wall, wall, "m_stone", "m_stone_d"]))
        if trades and trades[0] == "cafe":
            m.face([(0.1, -1.25, 2.75), (W - 0.1, -1.25, 2.75), (W - 0.1, -0.02, 3.2), (0.1, -0.02, 3.2)], "m_awning")
            m.face([(0.1, -1.25, 2.55), (W - 0.1, -1.25, 2.55), (W - 0.1, -1.25, 2.75), (0.1, -1.25, 2.75)], "m_awning")
        strip = rng.choice([0, W - 1.5])                                 # stone-clad stair strip with a tall window
        bx0, bx1 = (1.5, W) if strip == 0 else (0.0, W - 1.5)
        n = max(1, int(round((bx1 - bx0) / 3.0)))
        bw = (bx1 - bx0) / n
        bal = rng.randrange(n)
        for z in lv[1:-1]:
            ops = []
            for k in range(n):
                cx = bx0 + bw * (k + 0.5)
                w = min(1.8, bw - 0.7)
                ops.append((cx - w / 2, cx + w / 2, z + (0.05 if k == bal else 0.75), z + 2.4))
            self.walls(m, bx0, bx1, z, z + h, ops, 0.0, T, wall)
            for k, (a, b, za, zb) in enumerate(ops):
                self.window(m, a, b, za, zb, hood=k != bal)
                if k == bal:
                    p, q = bx0 + bw * k + 0.1, bx0 + bw * (k + 1) - 0.1
                    m.box(p, q, -1.2, 0.0, z - 0.14, z + 0.02, "m_trim")
                    self.rail(m, p, q, -1.17, z, False)
                    for e in (p, q - 0.03):
                        m.box(e, e + 0.03, -1.17, 0.0, z + 1.03, z + 1.08, "m_frame")
                        for y in np.arange(-1.1, 0, 0.11):
                            m.box(e + 0.01, e + 0.022, y - 0.006, y + 0.006, z, z + 1.03, "m_frame")
                    m.box(p, q, -1.2, 0.0, z + 2.6, z + 2.68, "m_trim")
                    for x in np.arange(p + 0.3, q - 0.2, 0.55):
                        self.plant(insts, rng, x, -1.0, z + 0.02, rng.uniform(0.45, 0.8))
        sw = (strip + 0.45, strip + 1.05, lv[1] + 0.5, lv[-1] - 0.4)
        self.walls(m, strip, strip + 1.5, lv[1], lv[-1], [sw], -0.06, T, "m_stone")
        self.glazing(m, *sw, 0.1, pane=0.6, glass="m_glass", rails=np.arange(sw[2] + 1.0, sw[3], 1.0))
        m.box(0, W, 0.0, T, lv[-1], lv[-1] + 1.0, wall)
        m.box(-0.05, W + 0.05, -0.08, T + 0.05, lv[-1] + 1.0, lv[-1] + 1.08, "m_trim")
        m.box(0, W, -0.05, 0.0, lv[1] - 0.12, lv[1], "m_trim")
        return F, lv[-1]

    def apartment(self, m, insts, rng, lot, W, D, trades):
        F = rng.choice([5, 6] if trades or self.far else [4, 5]) if W >= 8 else 4
        h0, h = (4.1 if trades else 3.4), 3.15
        lv = [0.0] + [h0 + h * k for k in range(F)]
        self.shell(m, insts, rng, lot, W, D, lv)
        if trades:
            self.retail(m, rng, lot, W, D, h0, trades, wall="m_stone")
        else:
            self.home_front(m, insts, rng, W, h0)
        yb = 1.4
        sl = min(2.0, W * 0.25)                                          # column of timber battens on one side
        left = rng.random() < 0.5
        a0, a1 = (sl, W - T) if left else (T, W - sl)
        s0, s1 = (0.0, sl) if left else (W - sl, W)
        for i, z in enumerate(lv[1:-1]):
            m.box(0, W, -0.35, yb + T, z - 0.18, z + 0.04, "m_trim")     # balcony slab
            self.walls(m, T, W - T, z, z + h, [(a0 + 0.25, a1 - 0.25, z + 0.05, z + 2.55)], yb, yb + T, "m_wall")
            self.glazing(m, a0 + 0.25, a1 - 0.25, z + 0.05, z + 2.55, yb + 0.1, pane=1.2, glass="m_glass")
            self.rail(m, a0, a1, -0.3, z + 0.04, True)
            for x in np.arange(s0 + 0.05, s1 - 0.03, 0.13):
                m.box(x, x + 0.05, -0.3, -0.22, z + 0.04, z + h - 0.18, "m_batten")
            if (i + lot["id"]) % 2 == 0:
                for x in np.arange(a0 + 0.4, a0 + (a1 - a0) * 0.5, 0.6):
                    self.plant(insts, rng, x, 0.05, z + 0.04, rng.uniform(0.7, 1.15))
        for e in (0.0, W - T):
            m.box(e, e + T, 0.0, yb + T, lv[1], lv[-1] + 1.0, "m_wall")
        m.box(0, W, -0.35, yb + T, lv[-1] - 0.18, lv[-1] + 0.04, "m_trim")
        self.rail(m, T, W - T, -0.3, lv[-1] + 0.04, True)                # roof terrace with a pergola
        for x in np.linspace(0.3, W - 0.4, max(4, int(W / 0.7))):
            m.box(x, x + 0.08, -0.2, 2.6, lv[-1] + 2.5, lv[-1] + 2.64, "m_batten")
        for x in (0.3, W - 0.42):
            for y in (0.0, 2.4):
                m.box(x, x + 0.12, y, y + 0.12, lv[-1], lv[-1] + 2.5, "m_frame")
        self.planter(m, insts, rng, 0.8, W - 0.8, 0.3, lv[-1] + 0.02)
        return F, lv[-1]

    def office(self, m, insts, rng, lot, W, D, trades):
        F = rng.choice([6, 7]) if W >= 9 else 5
        h0, h = 4.6, 3.5
        lv = [0.0] + [h0 + h * k for k in range(F)]
        panel = rng.choice(["m_acp", "m_acp_d"])
        self.shell(m, insts, rng, lot, W, D, lv, panel, hood=False, par=1.4)
        self.retail(m, rng, lot, W, D, h0, trades[:1], wall=panel)
        x0, x1 = 0.45, W - 0.45
        n = max(3, int(round((x1 - x0) / 1.3)))
        for z in lv[1:-1]:
            self.glazing(m, x0, x1, z, z + 0.85, 0.1, pane=(x1 - x0) / n, glass="m_spandrel")
            self.glazing(m, x0, x1, z + 0.85, z + h, 0.1, pane=(x1 - x0) / n, glass="m_glass")
        if rng.random() < 0.5:
            for x in np.linspace(x0, x1, n + 1)[1:-1]:                   # vertical sun fins
                m.box(x - 0.03, x + 0.03, -0.4, 0.06, lv[1], lv[-1], "m_acp")
        else:
            for z in lv[1:-1]:                                           # horizontal sun shades
                m.box(x0, x1, -0.6, 0.06, z + 2.75, z + 2.81, "m_acp")
        for a, b in ((0, x0), (x1, W)):
            m.box(a, b, -0.45, T, lv[1], lv[-1] + 1.4, panel)
        m.box(x0, x1, -0.45, T, lv[-1], lv[-1] + 1.4, panel)
        m.box(0, W, -0.45, 0.1, lv[1] - 0.12, lv[1] + 0.02, panel)
        self.text(m, rng.choice(OFFICES), W / 2, lv[-1] + 0.7, 0.75, -0.45, "m_letter" if panel == "m_acp_d" else "m_frame", W - 1.2)
        return F, lv[-1]

    def hotel(self, m, insts, rng, lot, W, D, trades):
        F = rng.choice([5, 6]) if W >= 8 else 5
        h0, h = 4.4, 3.3
        lv = [0.0] + [h0 + h * k for k in range(F)]
        self.shell(m, insts, rng, lot, W, D, lv, hood=False)
        self.retail(m, rng, lot, W, D, h0, ["cafe"], wall="m_stone")
        n = max(2, int(round((W - 0.9) / 2.4)))
        bw = (W - 0.9) / n
        for z in lv[1:-1]:
            ops = [(0.9 + bw * (k + 0.5) - 0.75, 0.9 + bw * (k + 0.5) + 0.75, z + 0.5, z + 2.6) for k in range(n)]
            self.walls(m, 0, W, z, z + h, ops, 0.0, T, "m_wall")
            for o in ops:
                self.window(m, *o, box="m_batten")
            m.box(0.9, W, -0.04, 0.0, z - 0.06, z + 0.02, "m_trim")
        m.box(0, 0.9, -0.5, 0.0, lv[1], lv[-1] + 1.6, "m_stone_d")       # name blade with one letter per row
        name = rng.choice(HOTELS).split()[-1]
        step = min(1.1, (lv[-1] - lv[1]) / (len(name) + 1))
        for k, ch in enumerate(name):
            self.text(m, ch, 0.45, lv[-1] + 0.6 - k * step, step * 0.95, -0.5)
        m.box(0.9, W, 0.0, T, lv[-1], lv[-1] + 1.0, "m_wall")
        m.box(0.9, W + 0.05, -0.35, T + 0.05, lv[-1] + 0.9, lv[-1] + 1.02, "m_trim")
        m.box(0, W, -1.5, 0.0, 3.5, 3.66, "m_frame")                     # entrance canopy
        for x in np.arange(0.7, W - 0.4, 1.1):
            m.cyl(x, -0.9, 3.48, 3.5, 0.07, "m_led", 12)
        for x in (0.5, W - 0.5):
            m.cyl(x, -0.35, lot["_zf"] or 0.0, 0.5, 0.2, "m_stone_d", 16, r1=0.26)
            self.plant(insts, rng, x, -0.35, 0.45, 1.1)
        return F, lv[-1]

    def showroom(self, m, insts, rng, lot, W, D, trades):
        F = 3
        h0, h = 4.1, 3.7
        lv = [0.0] + [h0 + h * k for k in range(F)]
        self.shell(m, insts, rng, lot, W, D, lv, "m_acp", hood=False)
        self.retail(m, rng, lot, W, D, h0, trades[:1], y_sign=-0.3, wall="m_acp_d")
        up = self.L.MB()
        self.interior(up, rng, 0.4, W - 0.4, min(5.5, D - 0.7), 3.1, trades[0])
        m.extend(up, 0, 0, lv[1])
        self.glazing(m, 0.4, W - 0.4, lv[1], lv[1] + 3.1, 0.1, pane=1.6)
        m.box(0, W, 0.0, T, lv[1] + 3.1, lv[2], "m_acp")
        ops = [(0.8, W - 0.8, lv[2] + 0.9, lv[2] + 2.5)]
        self.walls(m, 0, W, lv[2], lv[-1], ops, 0.0, T, "m_acp")
        self.glazing(m, *ops[0], 0.12, pane=1.2, glass="m_glass")
        for e in (0.0, W - 0.4):
            m.box(e, e + 0.4, -0.3, T, lv[1], lv[-1] + 1.0, "m_acp_d")
        m.box(0.4, W - 0.4, -0.3, T, lv[-1], lv[-1] + 1.0, "m_acp_d")
        for z in (lv[1] + 3.15, lv[-1] - 0.1):
            m.box(0.4, W - 0.4, -0.3, 0.0, z, z + 0.1, "m_acp_d")
        return F, lv[-1]

    def campus(self, m, insts, rng, lot, W, D, trades):
        """institutional block: wide windows between slim piers, brick or sandstone infill, deep slab edges, entrance porch"""
        F = rng.choice([2, 3, 3, 4])
        h0, h = 3.8, 3.6
        lv = [0.0] + [h0 + h * k for k in range(F)]
        infill = rng.choice(["m_brick", "m_stone", "m_wall"])
        self.shell(m, insts, rng, lot, W, D, lv)
        n = max(2, int(round(W / 3.4)))
        bw = W / n
        mid = n // 2
        for fl, z in enumerate(lv[:-1]):
            top = lv[fl + 1]
            ops = [(bw * k + 0.45, bw * (k + 1) - 0.45, z + (0.0 if fl == 0 and k == mid else 0.9), z + 2.8) for k in range(n)]
            self.walls(m, 0, W, z, top, ops, 0.0, T, infill)
            for a, b, za, zb in ops:
                if za == 0.0:                                            # glazed entrance
                    self.glazing(m, a, b, za, zb, 0.12, pane=1.0, glass="m_glass", rails=(2.2,))
                else:
                    self.window(m, a, b, za, zb, hood=False)
            m.box(-0.05, W + 0.05, -0.55, 0.0, top - 0.2, top, "m_trim")
        for k in range(n + 1):
            x = min(max(bw * k, 0.15), W - 0.15)
            m.box(x - 0.15, x + 0.15, -0.4, 0.0, 0.0, lv[-1], "m_wall")
        m.box(0, W, 0.0, T, lv[-1], lv[-1] + 1.0, "m_wall")
        m.box(-0.05, W + 0.05, -0.08, T + 0.05, lv[-1] + 1.0, lv[-1] + 1.08, "m_trim")
        x0, x1 = bw * mid, bw * (mid + 1)
        m.box(x0 - 0.2, x1 + 0.2, -0.6, 0.0, 3.0, 3.2, "m_trim")
        return F, lv[-1]

    def build(self, lot, rng, W, D):
        """-> mesh builder, instances, floors, roof height; sets lot['_paint'] and lot['_trim']"""
        m, insts = self.L.MB(), []
        names = sorted(self.signs)
        n = self.shops
        trades = [names[(2 * n) % len(names)], names[(2 * n + 1) % len(names)]]
        k = lot["id"] % 10                                               # neighbours along the street never repeat a style
        self.far = lot["kind"] == "far"
        if lot["style"] == "shop":
            style = {0: "apartment", 1: "mixed", 2: "office", 3: "mixed", 4: "showroom", 5: "apartment", 6: "mixed", 7: "hotel", 8: "mixed",
                     9: "office"}[k]
            if lot["road"] not in MAIN and style in ("office", "hotel"):   # side streets stay lower
                style = "mixed"
        elif lot["style"] == "inst":
            style, trades = "campus", []
        else:
            style, trades = "apartment" if k in ((1, 3, 5, 7, 9) if self.far else (2, 5, 8)) else "mixed", []
        if W < 7.0 and style in ("office", "hotel", "showroom"):
            style = "mixed"
        if D < 7.0 and style == "apartment":
            style = "mixed"
        F, roof = getattr(self, style)(m, insts, rng, lot, W, D, trades)
        lot["_paint"], lot["_trim"] = (rng.choice(CAMPUS) if style == "campus" else PAINTS[(lot["id"] * 5) % len(PAINTS)]), rng.choice(TRIMS)
        self.shops += bool(trades)
        style += "" if trades or style == "campus" else " (homes)"
        self.count[style] = self.count.get(style, 0) + 1
        return m, insts, F, roof
