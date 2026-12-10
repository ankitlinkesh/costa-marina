"""Registry of the Chennai building-parts kit: name, category, builder, default material variants, attach rule.

Attach rule fields (read by a future importer; see Documentation/Research/building_parts/INTEGRATION_NOTE.md):
  surface   facade_ground | facade_upper | facade_any | roof_edge | roof_free
  z_ref     ground (bottom of the building) | storey (floor level of the storey it is placed on) | roof (roof slab top)
  z_offset  metres added to z_ref for the piece origin
  x_align   bay (piece centred in a 3 m facade bay) | bay_start (piece starts at the bay start, spans the bay) | chain (pieces
            placed end to end along an edge) | free (anywhere along the edge / on the roof)
"""
import bp_pieces_facade as F
import bp_pieces_roof as R
import bp_pieces_shop as S
import bp_pieces_wall as Wl


def _a(surface, z_ref, z_offset, x_align, **kw):
    d = {"surface": surface, "z_ref": z_ref, "z_offset_m": z_offset, "x_align": x_align}
    d.update(kw)
    return d


def _p(name, cat, fn, slots, attach, note=""):
    return {"name": name, "category": cat, "fn": fn, "slots": slots, "attach": attach, "note": note}


SHOP = {"Paint": "cream", "Concrete": "cement", "Metal": "black", "Shutter": "galvanised"}
WIN = {"Trim": "white", "Concrete": "cement", "Metal": "green"}
PIECES = [
    # ---------------------------------------------------------------- shopfronts (3 m bay, ground floor)
    _p("SM_BP_Shop_Shutter_Closed", "shopfront", lambda: S.shopfront("closed", 1), SHOP,
       _a("facade_ground", "ground", 0.0, "bay_start", bay_m=3.0, depth_m=1.15),
       "rolling shutter down and padlocked; 0.6 m deep front, sunshade to 1.15 m"),
    _p("SM_BP_Shop_Shutter_Half", "shopfront", lambda: S.shopfront("half", 2), dict(SHOP, Shutter="slate", Paint="peach"),
       _a("facade_ground", "ground", 0.0, "bay_start", bay_m=3.0, depth_m=1.15), "shutter at 1.15 m, dim interior below"),
    _p("SM_BP_Shop_Shutter_Open", "shopfront", lambda: S.shopfront("open", 3), dict(SHOP, Shutter="green", Paint="lightgreen"),
       _a("facade_ground", "ground", 0.0, "bay_start", bay_m=3.0, depth_m=1.15),
       "open petty shop: glass counter, sweet jars, sachet strings, crates; the tube light uses the Light slot"),
    # ---------------------------------------------------------------- sign boards (3 m) and tube light
    *[_p("SM_BP_Sign_%s_%s" % (k.split("_")[0].capitalize(), k.split("_")[1].upper()), "sign", (lambda k=k, st=st, i=i: S.sign(k, st, i + 3)),
         {"Metal": "black" if st == "flex" else "aluminium"},
         _a("facade_ground", "ground", 3.10, "bay_start", bay_m=3.0, depth_m=0.18 if st == "flex" else 0.07),
         ("flex banner on an angle frame" if st == "flex" else "hand-painted tin board on battens") + "; text is invented")
      for i, (k, st) in enumerate([(s[0], s[1]) for s in __import__("bp_textures").SIGNS])],
    _p("SM_BP_TubeLight_Bracket", "sign", S.tube_bracket, {"Metal": "black"},
       _a("facade_ground", "ground", 4.05, "bay", depth_m=0.53), "1.2 m tube on two arms above a sign; Light slot = emissive"),
    # ---------------------------------------------------------------- windows, ventilators, chajja
    _p("SM_BP_Window_1p2_Bars", "window", lambda: F.window(1.2, 1.35, "bars", 11, 1), WIN,
       _a("facade_upper", "storey", 0.80, "bay", depth_m=0.61), "steel 3-casement window, plain bar grille, chajja"),
    _p("SM_BP_Window_1p2_Diamond", "window", lambda: F.window(1.2, 1.35, "diamond", 12, 0), dict(WIN, Trim="limewash", Metal="maroon"),
       _a("facade_upper", "storey", 0.80, "bay", depth_m=0.61), "flat-bar diamond lattice grille"),
    _p("SM_BP_Window_1p5_Scroll", "window", lambda: F.window(1.5, 1.35, "scroll", 13, 2), dict(WIN, Metal="black"),
       _a("facade_upper", "storey", 0.80, "bay", depth_m=0.61), "bars with a ring band and fanned lower bars"),
    _p("SM_BP_Window_1p5_Box", "window", lambda: F.window(1.5, 1.35, "box", 14, 1), dict(WIN, Metal="aluminium"),
       _a("facade_upper", "storey", 0.80, "bay", depth_m=0.73), "projecting box grille with potted plants"),
    _p("SM_BP_Window_1p8_Bars", "window", lambda: F.window(1.8, 1.35, "bars", 15, 1), dict(WIN, Metal="slate"),
       _a("facade_upper", "storey", 0.80, "bay", depth_m=0.61), "wide living-room window"),
    _p("SM_BP_Window_0p6_Louvre", "window", lambda: F.louvre_window(16), WIN,
       _a("facade_upper", "storey", 1.55, "free", depth_m=0.41), "toilet window, glass louvres"),
    _p("SM_BP_Ventilator_Jali", "window", lambda: F.ventilator(17), WIN,
       _a("facade_any", "storey", 2.15, "free", depth_m=0.27), "0.6 x 0.45 m precast jali ventilator with hood"),
    _p("SM_BP_Chajja_3m", "window", lambda: F.chajja_long(3.0, 18), {"Concrete": "cement"},
       _a("facade_any", "storey", 2.25, "chain", depth_m=0.60), "continuous sunshade; chain end to end"),
    # ---------------------------------------------------------------- balconies
    _p("SM_BP_Balcony_Grille_3m", "balcony", lambda: F.balcony("grille", 3.0, 21), {"Concrete": "cement", "Trim": "white", "Metal": "green"},
       _a("facade_upper", "storey", -0.125, "bay_start", bay_m=3.0, depth_m=1.02), "1.0 m slab, MS railing, door behind"),
    _p("SM_BP_Balcony_Parapet_3m", "balcony", lambda: F.balcony("parapet", 3.0, 22),
       {"Concrete": "cement", "Paint": "paleyellow", "Trim": "white"},
       _a("facade_upper", "storey", -0.125, "bay_start", bay_m=3.0, depth_m=1.03), "solid parapet with a row of slot cut-outs"),
    # ---------------------------------------------------------------- rooftop
    _p("SM_BP_Roof_Parapet_3m", "roof", lambda: R.parapet(3.0, False, 31), {"Paint": "cream", "Trim": "white"},
       _a("roof_edge", "roof", 0.0, "chain", depth_m=-0.145), "0.9 m parapet; body INSIDE the wall line (+Y)"),
    _p("SM_BP_Roof_Parapet_Jali_3m", "roof", lambda: R.parapet(3.0, True, 32), {"Paint": "cream", "Trim": "white"},
       _a("roof_edge", "roof", 0.0, "chain", depth_m=-0.145), "parapet with a band of square openings"),
    _p("SM_BP_Roof_Parapet_1m", "roof", lambda: R.parapet(1.0, False, 33), {"Paint": "cream", "Trim": "white"},
       _a("roof_edge", "roof", 0.0, "chain", depth_m=-0.145), "filler; scale X up to +-15 % to close a run"),
    _p("SM_BP_Roof_Tank_1000L", "roof", lambda: R.tank(1000, "platform", 34), {"Paint": "cement", "Concrete": "cement"},
       _a("roof_free", "roof", 0.0, "free", footprint_m=[1.3, 1.3]), "1000 L black HDPE tank on brick piers"),
    _p("SM_BP_Roof_Tank_500L_Stand", "roof", lambda: R.tank(500, "steel", 35), {"Metal": "black"},
       _a("roof_free", "roof", 0.0, "free", footprint_m=[1.08, 1.08]), "500 L tank on a 1.2 m MS stand"),
    _p("SM_BP_Roof_Mumty", "roof", lambda: R.mumty(False, 36), {"Paint": "cream", "Trim": "white", "Concrete": "cement", "Metal": "black"},
       _a("roof_free", "roof", 0.0, "free", footprint_m=[2.6, 3.2]), "staircase headroom block, steel door toward -Y"),
    _p("SM_BP_Roof_Mumty_Tank", "roof", lambda: R.mumty(True, 37), {"Paint": "skyblue", "Trim": "white", "Concrete": "cement", "Metal": "black"},
       _a("roof_free", "roof", 0.0, "free", footprint_m=[2.6, 3.2]), "mumty with a tank on top and an MS ladder"),
    _p("SM_BP_Roof_DishCluster", "roof", lambda: R.dish_cluster(38), {},
       _a("roof_free", "roof", 0.0, "free", footprint_m=[1.4, 2.0]), "GI mast, two dishes, old Yagi, cables"),
    _p("SM_BP_Roof_Clothesline", "roof", lambda: R.clothesline(39), {"Concrete": "cement"},
       _a("roof_free", "roof", 0.0, "free", footprint_m=[3.5, 0.5]), "two posts, two lines, clothes drying"),
    # ---------------------------------------------------------------- wall-mounted services
    _p("SM_BP_Wall_AC_Outdoor", "wall", lambda: Wl.ac_unit(False), {"Metal": "black"},
       _a("facade_upper", "storey", 0.05, "free", depth_m=0.44), "split-AC condenser on brackets, pipe run, drain hose"),
    _p("SM_BP_Wall_AC_Caged", "wall", lambda: Wl.ac_unit(True), {"Metal": "aluminium"},
       _a("facade_any", "storey", 0.05, "free", depth_m=0.44), "same unit inside an anti-theft MS cage"),
    _p("SM_BP_Wall_Drainpipe_3p2m", "wall", lambda: Wl.drainpipe("straight"), {},
       _a("facade_any", "storey", 0.0, "free", depth_m=0.15), "one storey of 110 mm PVC; stack per storey"),
    _p("SM_BP_Wall_Drainpipe_Top", "wall", lambda: Wl.drainpipe("top"), {},
       _a("facade_any", "roof", -0.74, "free", depth_m=0.25), "roof outlet with 45 degree offset; top is at the roof slab"),
    _p("SM_BP_Wall_Drainpipe_Shoe", "wall", lambda: Wl.drainpipe("shoe"), {},
       _a("facade_any", "ground", 0.0, "free", depth_m=0.55), "bottom bend and splash stain"),
    _p("SM_BP_Wall_MeterCluster", "wall", Wl.meter_cluster, {"Metal": "slate"},
       _a("facade_ground", "ground", 1.30, "free", depth_m=0.17), "three meters, MCBs, main switch, cables up"),
    _p("SM_BP_Wall_Dish", "wall", Wl.wall_dish, {"Metal": "black"},
       _a("facade_upper", "storey", 1.6, "free", depth_m=0.7), "0.6 m DTH dish on a wall bracket"),
    # ---------------------------------------------------------------- entrance
    _p("SM_BP_Entrance_Canopy", "entrance", Wl.entrance_canopy, {"Trim": "white", "Concrete": "cement", "Paint": "cream"},
       _a("facade_ground", "ground", 0.45, "free", depth_m=0.8), "door + RCC canopy; threshold at the plinth top (0.45 m)"),
    _p("SM_BP_Entrance_Steps_Ramp", "entrance", Wl.entrance_steps, {"Concrete": "cement", "Metal": "black"},
       _a("facade_ground", "ground", 0.0, "free", depth_m=1.8), "3 steps to a 0.45 m landing, two-wheeler ramp, hand rail"),
]
