"""Hand-modelled landmarks (Blender, see Tools/blender_scripts) that replace the plain OSM building block.

The footprint, position and ground height stay real (OSM way + DEM); the building itself is a *designed* stylised model and is
labelled as such. The tiler drops the OSM block listed here so the model is not buried inside an extruded box.
"""
from __future__ import annotations

import json
import math

import numpy as np
from shapely.geometry import Polygon

# osm_id of the replaced building way -> model spec. builder = Tools/blender_scripts/lm_<builder>.py; materials = engine material per FBX slot.
GRANITE = ["granite"]
TEMPLE = ["granite", "whitewash", "ochre", "dark"]
MODELS = {
    370135158: {"id": "shore_temple", "name": "Mamallapuram Shore Temple", "asset": "SM_ShoreTemple", "builder": "shore_temple", "materials": GRANITE},
    576022688: {"id": "dharmaraja_ratha", "name": "Dharmaraja Ratha", "asset": "SM_DharmarajaRatha", "builder": "ratha_tower", "materials": GRANITE},
    576022690: {"id": "bhima_ratha", "name": "Bhima Ratha", "asset": "SM_BhimaRatha", "builder": "ratha_long", "materials": GRANITE},
    576022684: {"id": "arjuna_ratha", "name": "Arjuna Ratha", "asset": "SM_ArjunaRatha", "builder": "ratha_tower", "materials": GRANITE},
    576022681: {"id": "draupadi_ratha", "name": "Draupadi Ratha", "asset": "SM_DraupadiRatha", "builder": "ratha_tower", "materials": GRANITE},
    597062759: {"id": "ganesh_ratha", "name": "Ganesh Ratha", "asset": "SM_GaneshRatha", "builder": "ratha_long", "materials": GRANITE},
    597062775: {"id": "old_lighthouse_temple", "name": "Old Lighthouse (Olakkanesvara temple)", "asset": "SM_OldLighthouse", "builder": "ratha_tower", "materials": GRANITE},
    1552901513: {"id": "mahabalipuram_lighthouse", "name": "Mahabalipuram Lighthouse", "asset": "SM_MahabalipuramLighthouse", "builder": "lighthouse",
                 "materials": ["granite", "whitewash", "dark"]},
    753671961: {"id": "krishnas_butterball", "name": "Krishna's Butterball", "asset": "SM_KrishnasButterball", "builder": "boulder", "materials": GRANITE},
    # Chennai gopurams and temples. Slots: granite, whitewash, ochre, dark.
    597062769: {"id": "rayala_gopuram", "name": "Rayala Gopuram", "asset": "SM_RayalaGopuram", "builder": "temple", "materials": TEMPLE, "opts": {"tiers": 4}},
    8171518: {"id": "sthalasayana_perumal", "name": "Sthalasayana Perumal Temple", "asset": "SM_SthalasayanaPerumal", "builder": "temple_complex",
              "materials": TEMPLE, "relation": True},
    680969892: {"id": "marundeeswarar", "name": "Marundeeswarar Temple", "asset": "SM_Marundeeswarar", "builder": "temple_complex", "materials": TEMPLE},
    5492630: {"id": "parthasarathy", "name": "Parthasarathy Swamy Temple", "asset": "SM_Parthasarathy", "builder": "temple", "materials": TEMPLE,
              "relation": True, "opts": {"tiers": 5, "height": 22.0}},
    355055046: {"id": "vedhapureeswarar", "name": "Sri Vedhapureeswarar Temple", "asset": "SM_Vedhapureeswarar", "builder": "temple_complex", "materials": TEMPLE},
    # Fort St. George and Chennai's colonial / Indo-Saracenic buildings. Slots: wall, dark, trim.
    1089790865: {"id": "fort_museum", "name": "Fort St. George Museum", "asset": "SM_FortMuseum", "builder": "colonial", "materials": ["whitewash", "dark", "whitewash"],
                 "opts": {"style": "georgian"}},
    1091157976: {"id": "st_georges_gate", "name": "St. George's Gate, Fort St. George", "asset": "SM_StGeorgesGate", "builder": "colonial",
                 "materials": ["whitewash", "dark", "whitewash"], "opts": {"style": "gate", "floors": 1}},
    1104067952: {"id": "high_court_museum", "name": "Madras High Court Museum", "asset": "SM_HighCourtMuseum", "builder": "colonial",
                 "materials": ["ochre", "dark", "whitewash"], "opts": {"style": "indo"}},
    60184: {"id": "ripon_building", "name": "Ripon Building", "asset": "SM_RiponBuilding", "builder": "colonial", "materials": ["whitewash", "dark", "whitewash"],
            "relation": True, "opts": {"style": "ripon"}},
    14377429: {"id": "chepauk_palace", "name": "Chepauk Palace", "asset": "SM_ChepaukPalace", "builder": "colonial", "materials": ["ochre", "dark", "whitewash"],
               "relation": True, "all_pieces": True, "opts": {"style": "indo"}},
    1115403900: {"id": "san_thome_basilica", "name": "San Thome Basilica", "asset": "SM_SanThomeBasilica", "builder": "church",
                 "materials": ["whitewash", "dark", "whitewash"], "opts": {"style": "gothic"}},
    952172166: {"id": "st_georges_cathedral", "name": "St. George's Cathedral", "asset": "SM_StGeorgesCathedral", "builder": "church",
                "materials": ["whitewash", "dark", "whitewash"], "opts": {"style": "classical"}},
}


def replaced_osm_ids() -> set[int]:
    return set(MODELS)


def long_axis_yaw_deg(outer) -> float:
    """Yaw (degrees, Unreal: +X east, counter-clockwise looking down) of the footprint's long axis, folded to (-90, 90]."""
    a = np.asarray(outer, float)
    c = a - a.mean(0)
    w, v = np.linalg.eigh(np.cov(c.T))
    d = v[:, int(np.argmax(w))]
    yaw = math.degrees(math.atan2(d[1], d[0]))
    if yaw > 90:
        yaw -= 180
    elif yaw <= -90:
        yaw += 180
    return yaw


def build_placements(tile_docs: list[dict]) -> list[dict]:
    """Placement records from the tile documents (before the replaced blocks are dropped, tiles still carry them in 'replaced_models')."""
    out = []
    for doc in tile_docs:
        for r in doc.get("replaced_models", []):
            out.append(r)
    return out


def write_placements(path, placements: list[dict]) -> None:
    doc = {"version": 1, "note": "Designed stylised models standing on real footprints; see landmark_models.py", "models": placements}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1), encoding="utf-8")


def oriented_box(outer) -> dict:
    """Minimum rotated rectangle of the footprint: centre (cm), length and width (m, length >= width) and yaw (deg) of the long axis."""
    rect = Polygon(np.asarray(outer, float)).minimum_rotated_rectangle
    pts = np.asarray(rect.exterior.coords)[:4]
    e0, e1 = pts[1] - pts[0], pts[2] - pts[1]
    long_e, short_e = (e0, e1) if np.hypot(*e0) >= np.hypot(*e1) else (e1, e0)
    yaw = math.degrees(math.atan2(long_e[1], long_e[0]))
    if yaw > 90:
        yaw -= 180
    elif yaw <= -90:
        yaw += 180
    c = pts.mean(0)
    return {"centre_cm": [round(float(c[0]), 1), round(float(c[1]), 1)], "length_m": round(float(np.hypot(*long_e)) / 100, 2),
            "width_m": round(float(np.hypot(*short_e)) / 100, 2), "yaw_deg": round(yaw, 2)}
