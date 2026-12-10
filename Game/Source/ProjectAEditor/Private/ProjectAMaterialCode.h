// HLSL bodies for Project A's procedural world materials (Custom material expressions).
// Look target: Documentation/ART_DIRECTION.md (South Indian coast, golden hour). Colours are linear.
// Everything is procedural so it works without third-party textures; swap in scanned materials later.
#pragma once

namespace ProjectAMaterialCode
{
	// Shared helpers: hash without sin() (stable at large world coordinates), value noise, fBm.
	// Declared as a struct with methods, which is the usual way to get functions inside a Custom node.
	static const TCHAR* Helpers = TEXT(R"HLSL(
struct PAF
{
	float h(float2 p) { float3 p3 = frac(float3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return frac((p3.x + p3.y) * p3.z); }
	float vn(float2 p)
	{
		float2 i = floor(p); float2 f = frac(p); f = f * f * (3.0 - 2.0 * f);
		return lerp(lerp(h(i), h(i + float2(1, 0)), f.x), lerp(h(i + float2(0, 1)), h(i + float2(1, 1)), f.x), f.y);
	}
	float fbm(float2 p)
	{
		float s = 0.0, a = 0.5;
		for (int k = 0; k < 5; k++) { s += a * vn(p); p = p * 2.03 + 17.1; a *= 0.5; }
		return s;
	}
	// Bare earth: laterite tones with pebbly grain.
	float3 soil(float2 m)
	{
		float3 c = lerp(float3(0.150, 0.105, 0.070), float3(0.200, 0.160, 0.115), vn(m * 0.11));
		return c * (0.80 + 0.35 * vn(m * 2.7)) * (0.9 + 0.2 * vn(m * 9.3));
	}
	// Grass from fresh green (dry = 0) to sun-bleached straw (dry = 1), clumpy at several scales.
	float3 grass(float2 m, float dry)
	{
		float d = saturate(dry + (fbm(m * 0.04) - 0.5) * 0.9 + (vn(m * 0.7) - 0.5) * 0.4);
		float3 c = lerp(float3(0.040, 0.105, 0.016), float3(0.095, 0.130, 0.036), d);   // lush: fresh green to a still-green late-summer tone
		return c * (0.70 + 0.45 * vn(m * 3.1)) * (0.85 + 0.3 * vn(m * 11.0));
	}
	// Fractal coverage mask: share of grass vs soil with ragged edges (amount 0..1).
	float patches(float2 m, float amount)
	{
		float g = fbm(m * 0.035) * 0.65 + vn(m * 0.31) * 0.25 + vn(m * 1.9) * 0.10;
		return smoothstep(0.62 - amount * 0.3, 0.68 - amount * 0.3, g);
	}
	// Micro relief height for the detail normal (metres-ish, unitless).
	float relief(float2 m)  // octaves rotated against each other so value-noise grid lines do not line up
	{
		float2 a = float2(m.x * 0.80 - m.y * 0.60, m.x * 0.60 + m.y * 0.80);
		float2 b = float2(m.x * 0.28 + m.y * 0.96, -m.x * 0.96 + m.y * 0.28);
		return vn(a * 1.3) * 0.65 + vn(b * 4.7 + 7.3) * 0.35;
	}
	// Which photo texture family a land-cover class uses: x sand, y grass, z bare laterite soil.
	float3 fam(int c, float2 m)
	{
		if (c == 2 || c == 3 || c == 12) return float3(1, 0, 0);
		if (c == 1 || c == 4 || c == 5 || c == 7 || c == 8) return float3(0, 1, 0);
		if (c == 9)  { float g = patches(m, 0.93); return float3(0, g, 1.0 - g); }   // same soil/grass patches as the class colour
		if (c == 0)  { float g = patches(m, 0.88);  return float3(0, g, 1.0 - g); }
		return float3(0, 0, 1);
	}
	// Terrain colour and roughness for one land-cover class (ids from projecta_geo/landcover.py).
	void cls(int c, float2 m, out float3 col, out float r)
	{
		float n1 = fbm(m * 0.02);
		float n2 = vn(m * 0.15);
		float n3 = vn(m * 1.3);
		r = 0.9;
		if (c == 1)      { col = lerp(float3(0.040, 0.068, 0.026), float3(0.062, 0.090, 0.036), n2); r = 0.92; }   // lake bed above the water line: damp reeds (the water surface is its own mesh)
		else if (c == 2) { col = float3(0.30, 0.25, 0.18); r = 0.6; }                                                // sea bed
		else if (c == 3 || c == 12) { col = lerp(float3(0.46, 0.38, 0.27), float3(0.58, 0.50, 0.37), n2); r = 0.8; } // sand
		else if (c == 4) { col = lerp(float3(0.022, 0.045, 0.014), float3(0.050, 0.075, 0.020), n2); r = 0.95; }     // forest
		else if (c == 5) { col = grass(m, 0.05); }                                                                    // grass, parks
		else if (c == 6) { col = lerp(float3(0.050, 0.092, 0.024), float3(0.095, 0.115, 0.040), n2); }               // scrub
		else if (c == 7)                                                                                             // rice paddies: bunded fields
		{
			float2 cell = m / 42.0;
			float2 id = floor(cell);
			float2 fc = frac(cell);
			float pr = h(id);
			float edge = min(min(fc.x, 1.0 - fc.x), min(fc.y, 1.0 - fc.y));
			float3 crop = pr < 0.66 ? lerp(float3(0.055, 0.135, 0.022), float3(0.090, 0.190, 0.030), n3)      // young rice
				: (pr < 0.76 ? float3(0.20, 0.17, 0.06) * (0.85 + 0.3 * n3)                                   // ripe gold
				: lerp(float3(0.040, 0.062, 0.045), float3(0.060, 0.085, 0.060), n3));                        // flooded
			col = lerp(crop, float3(0.17, 0.13, 0.08), 1.0 - smoothstep(0.02, 0.05, edge));                // earthen bund
		}
		else if (c == 8)  { col = lerp(float3(0.045, 0.080, 0.030), float3(0.035, 0.060, 0.032), n2); r = 0.92; }    // wetland
		else if (c == 9)  { col = lerp(soil(m) * float3(0.9, 0.95, 0.95), grass(m, 0.15), patches(m, 0.93)); }    // residential: packed earth, garden patches
		else if (c == 10) { col = lerp(lerp(float3(0.170, 0.160, 0.150), float3(0.130, 0.115, 0.095), n2), grass(m, 0.1), patches(m, 0.45)); r = 0.85; }  // dense urban: concrete, packed earth
		else if (c == 11) { col = lerp(float3(0.200, 0.130, 0.080), float3(0.240, 0.180, 0.120), n2); }            // bare laterite
		else  // unmapped: red-brown soil broken up by dry grass
		{
			col = lerp(soil(m) * float3(0.9, 0.95, 0.95), grass(m, 0.25), patches(m, 0.88));
		}
	}
};
PAF pa;
)HLSL");

	// Inputs: WP (absolute world position), N (vertex normal WS), LC (land-cover texture object).
	// Tokens replaced at import: {CX} {CY} {Q} {W} {H}. Outputs: return BaseColor; Rough; Nrm (micro relief, tangent space).
	static const TCHAR* Terrain = TEXT(R"HLSL(
float2 m = WP.xy / 100.0;
float2 t = (WP.xy - float2({CX}, {CY})) / {Q};
t += (float2(pa.vn(m * 0.05), pa.vn(m * 0.05 + 31.7)) - 0.5) * 1.6;   // organic class borders
int2 i0 = int2(floor(t));
float2 f = frac(t);
float3 col = 0;
float rough = 0;
float3 fm = 0;
[unroll] for (int k = 0; k < 4; k++)
{
	int2 o = int2(k & 1, k >> 1);
	int2 q = clamp(i0 + o, int2(0, 0), int2({W} - 1, {H} - 1));
	int c = (int)round(LC.Load(int3(q, 0)).r * 255.0);
	float w = (o.x ? f.x : 1.0 - f.x) * (o.y ? f.y : 1.0 - f.y);
	float3 cc; float rr;
	pa.cls(c, m, cc, rr);
	col += w * cc;
	rough += w * rr;
	fm += w * pa.fam(c, m);
}
float slope = 1.0 - saturate(N.z);
col = lerp(col, float3(0.16, 0.12, 0.09) * (0.8 + 0.4 * pa.vn(m * 0.5)), smoothstep(0.42, 0.65, slope));
col *= 0.88 + 0.24 * pa.fbm(m * 0.7);
// Photo textures (Poly Haven, CC0), sampled in world metres with gradients from the same position. Each family is the product of
// a fine tiling and a rotated, ~5x coarser tiling of the same photo (as ratios to its average colour), which breaks up the regular
// lattice that one axis-aligned tiling shows at grazing angles. (Texture UVs stay precise enough at |m| ~ 5e4.)
float2 mw = m - floor(m / 256.0) * 256.0;
float2 gx = ddx(m), gy = ddy(m);
float2 rm = float2(m.x * 0.857 - m.y * 0.515, m.x * 0.515 + m.y * 0.857);
float2 rgx = float2(gx.x * 0.857 - gx.y * 0.515, gx.x * 0.515 + gx.y * 0.857);
float2 rgy = float2(gy.x * 0.857 - gy.y * 0.515, gy.x * 0.515 + gy.y * 0.857);
float3 relS = SD.SampleGrad(SDSampler, m / 3.2, gx / 3.2, gy / 3.2).rgb / float3(0.2278, 0.1746, 0.1105)
            * pow(SD.SampleGrad(SDSampler, rm / 17.0, rgx / 17.0, rgy / 17.0).rgb / float3(0.2278, 0.1746, 0.1105), 0.6);
float3 relG = GD.SampleGrad(GDSampler, m / 2.0, gx / 2.0, gy / 2.0).rgb / float3(0.3238, 0.2387, 0.1086)
            * pow(GD.SampleGrad(GDSampler, rm / 11.3, rgx / 11.3, rgy / 11.3).rgb / float3(0.3238, 0.2387, 0.1086), 0.6);
float3 relL = LD.SampleGrad(LDSampler, m / 2.56, gx / 2.56, gy / 2.56).rgb / float3(0.1329, 0.0503, 0.0284)
            * pow(LD.SampleGrad(LDSampler, rm / 13.7, rgx / 13.7, rgy / 13.7).rgb / float3(0.1329, 0.0503, 0.0284), 0.6);
// The class colour (calibrated to this coast) sets the overall colour; the photo only adds detail (mostly brightness, a little hue).
float3 rel = fm.x * relS + fm.y * relG + fm.z * relL;
float relL1 = dot(rel, float3(0.3, 0.59, 0.11));
col *= clamp(lerp(relL1.xxx, rel, 0.35), 0.25, 2.8);
float rS = SR.SampleGrad(SRSampler, mw / 3.2, gx / 3.2, gy / 3.2).r;
float rG = GR.SampleGrad(GRSampler, mw / 2.0, gx / 2.0, gy / 2.0).r;
float rL = LR.SampleGrad(LRSampler, mw / 2.56, gx / 2.56, gy / 2.56).r;
float2 nS = SN.SampleGrad(SNSampler, mw / 3.2, gx / 3.2, gy / 3.2).xy * 2.0 - 1.0;
float2 nG = GN.SampleGrad(GNSampler, mw / 2.0, gx / 2.0, gy / 2.0).xy * 2.0 - 1.0;
float2 nL = LN.SampleGrad(LNSampler, mw / 2.56, gx / 2.56, gy / 2.56).xy * 2.0 - 1.0;
float2 nxy = (fm.x * nS + fm.y * nG + fm.z * nL) * 0.9;
Nrm = float3(nxy, sqrt(saturate(1.0 - dot(nxy, nxy))));
Rough = max(fm.x * rS + fm.y * rG + fm.z * rL, 0.88);   // low roughness catches the grazing low sun as a pale sheen over the whole ground
return col;
)HLSL");

	// Inputs: UV0 (u across 0..1, v = metres/4 along), P1 (width_m, lanes), P2 (code, oneway), WP.
	// code: 0 no markings, 1 town road, 2 highway, 3 unpaved, 4/5 rail, 6 junction surface (UV0 in plain metres with P1.x = 2;
	// no markings), 7 road paint (zebra stripes across, or solid when P2.y = 1), 8 kerb (painted black and white every metre).
	// Outputs: BaseColor; Rough.
	static const TCHAR* Road = TEXT(R"HLSL(
float W = max(P1.x, 2.0);
float lanes = max(P1.y, 1.0);
float code = P2.x;
float v = UV0.y * 4.0;
float x = UV0.x * W;
float2 m = WP.xy / 100.0;
float n = pa.fbm(m * 0.8);
float patchy = pa.vn(m * 0.08);
// Photo textures (Poly Haven, CC0) in road-aligned metres: x across, v along. Two tilings blended by a low-frequency
// mask hide the repetition. Asphalt: AD/AN/AR. Unpaved: laterite LD.
float2 q = float2(x, v);
float2 gx = float2(ddx(x), ddx(v)), gy = float2(ddy(x), ddy(v));
float2 qb = float2(q.x * 0.8 - q.y * 0.6, q.x * 0.6 + q.y * 0.8) / 9.0 + 0.37;
float2 gxb = float2(gx.x * 0.8 - gx.y * 0.6, gx.x * 0.6 + gx.y * 0.8) / 9.0;
float2 gyb = float2(gy.x * 0.8 - gy.y * 0.6, gy.x * 0.6 + gy.y * 0.8) / 9.0;
float tb = smoothstep(0.35, 0.65, pa.fbm(m * 0.07));
Rough = 0.88;
Nrm = float3(0, 0, 1);
if (code > 7.5 && code < 8.5)   // kerb: concrete, painted in alternating black and white metre blocks as on Chennai's main roads
{
	float blk = (float)(frac(v / 2.0) < 0.5);
	float wear = smoothstep(0.2, 0.7, pa.vn(m * 2.5) + 0.25 * n);
	float3 conc = float3(0.42, 0.41, 0.38) * (0.85 + 0.3 * n);
	float3 paintc = lerp(float3(0.035, 0.035, 0.035), float3(0.62, 0.62, 0.58), blk);
	Rough = 0.82;
	Nrm = float3(0, 0, 1);
	return lerp(conc, paintc, wear);
}
if (code > 8.5)   // rail (3D): rusty brown web, a bright worn running band on top
{
	float top = (float)(UV0.x > 0.15 && UV0.x < 0.85);
	float rust = pa.fbm(m * 3.0);
	Rough = lerp(0.75, 0.28, top);
	Nrm = float3(0, 0, 1);
	return lerp(lerp(float3(0.11, 0.065, 0.04), float3(0.17, 0.10, 0.06), rust), float3(0.42, 0.42, 0.43), top);
}
if (code > 3.5 && code < 5.5)   // railway: 4 = ballasted broad-gauge track, 5 = metro concrete slab track. Sleepers across, two steel rails along.
{
	float cx = abs(x - W * 0.5);
	float gauge = code > 4.5 ? 1.435 : 1.676;
	float stone = pa.fbm(m * 7.0);
	float3 col = code > 4.5 ? lerp(float3(0.30, 0.30, 0.29), float3(0.38, 0.38, 0.37), pa.fbm(m * 1.5)) : lerp(float3(0.10, 0.10, 0.10), float3(0.24, 0.235, 0.23), stone);
	float sleeperMask = (float)(frac(v / 0.65) < 0.2) * (float)(cx < gauge * 0.5 + 0.7);
	col = lerp(col, float3(0.40, 0.39, 0.37) * (0.85 + 0.3 * stone), sleeperMask * (code > 4.5 ? 0.0 : 1.0));   // concrete sleepers
	float rail = (float)(abs(cx - gauge * 0.5) < 0.036);
	col = lerp(col, float3(0.30, 0.28, 0.27), rail);
	col *= lerp(0.55, 1.0, smoothstep(0.0, 0.5, min(x, W - x)));   // shoulders fall away into the ground
	Rough = lerp(0.9, 0.32, rail);
	Nrm = float3(0, 0, 1);
	return col;
}
if (code > 2.5 && code < 3.5)
{
	float3 dirt = lerp(LD.SampleGrad(LDSampler, q / 2.56, gx / 2.56, gy / 2.56).rgb, LD.SampleGrad(LDSampler, qb, gxb, gyb).rgb, tb);
	float3 dr = dirt / float3(0.1329, 0.0503, 0.0284);
	Rough = 0.95;
	return lerp(float3(0.20, 0.13, 0.08), float3(0.27, 0.19, 0.12), n) * clamp(lerp(dot(dr, float3(0.3, 0.59, 0.11)).xxx, dr, 0.35), 0.3, 2.5);
}
float3 aT = lerp(AD.SampleGrad(ADSampler, q / 2.4, gx / 2.4, gy / 2.4).rgb, AD.SampleGrad(ADSampler, qb, gxb, gyb).rgb, tb);
float rT = AR.SampleGrad(ARSampler, q / 2.4, gx / 2.4, gy / 2.4).r;
float2 nA = AN.SampleGrad(ANSampler, q / 2.4, gx / 2.4, gy / 2.4).xy * 2.0 - 1.0;
Nrm = float3(nA * 0.8, sqrt(saturate(1.0 - dot(nA * 0.8, nA * 0.8))));
Rough = clamp(rT, 0.5, 0.95);
float3 ar = aT / float3(0.2434, 0.2275, 0.2154);   // photo detail relative to the texture's own average
// (a 0.040-0.090 range made large dark blotches)
float3 asph = lerp(float3(0.052, 0.052, 0.054), float3(0.078, 0.075, 0.070), saturate(patchy * 1.2 - 0.2)) * (0.85 + 0.3 * n)
	* clamp(lerp(dot(ar, float3(0.3, 0.59, 0.11)).xxx, ar, 0.3), 0.3, 2.5);
// Road wear (research: worn, patched, lived-in surfaces sell realism more than texture resolution). In road metres (x across,
// v along; on junction surfaces plain world metres): oil-darkened lane centres, rectangular tar patches, potholes on town roads.
bool town = (code > 0.5 && code < 1.5) || (code > 5.5 && code < 6.5);
if (code > 0.5 && code < 2.5)
{
	float lw = W / max(lanes, 1.0);
	float lc = abs(frac(x / lw) - 0.5) * lw;                       // distance from the lane centre line
	asph *= 1.0 - 0.16 * exp(-lc * lc / 0.18) * (0.6 + 0.4 * pa.vn(float2(v * 0.07, 1.3)));
}
if (code > 5.5 && code < 6.5)
{
	// merged road surface (world metres, no road direction): traffic grime, sun-bleached dusty areas, hairline cracks, sealed joints
	float grime = smoothstep(0.35, 0.75, pa.fbm(m * 0.11));
	asph *= lerp(1.0, 0.82, grime * 0.7);
	float bleach = smoothstep(0.55, 0.85, pa.fbm(m * 0.045 + 3.1));
	asph = lerp(asph, float3(0.105, 0.098, 0.088) * (0.9 + 0.2 * n), bleach * 0.45);
	float cr = abs(pa.vn(m * 0.9 + pa.vn(m * 3.0) * 0.6) - 0.5);
	float crack = (1.0 - smoothstep(0.004, 0.012, cr)) * smoothstep(0.45, 0.7, pa.vn(m * 0.2 + 7.7));
	asph = lerp(asph, asph * 0.45, crack);
	float sealed = (1.0 - smoothstep(0.010, 0.030, cr)) * smoothstep(0.62, 0.8, pa.vn(m * 0.17 + 1.9));
	asph = lerp(asph, float3(0.03, 0.03, 0.032), sealed * 0.8);   // black bitumen crack sealing
	Rough = lerp(Rough, 0.55, sealed * 0.6);
}
float2 pc = floor(float2(x / 2.6, v / 4.2));
float ph = pa.h(pc + 17.31);
float2 pf = frac(float2(x / 2.6, v / 4.2));
// irregular patch: an inset rectangle whose edges wander with noise, faded in over a few cm, only slightly darker than the road
// (at 0.55-0.75 of the asphalt a patch read as a hard black box at speed)
float inset = min(min(pf.x - 0.12, 0.88 - pf.x), min(pf.y - 0.10, 0.90 - pf.y)) + 0.07 * (pa.vn(m * 3.5) - 0.5);
float patchA = (float)(ph > (town ? 0.92 : 0.96)) * smoothstep(0.0, 0.05, inset);
asph = lerp(asph, asph * lerp(0.80, 0.90, pa.h(pc + 3.7)) * (0.92 + 0.16 * pa.vn(m * 6.0)), patchA);   // fresher tar
Rough = lerp(Rough, 0.6, patchA * 0.7);
Nrm = lerp(Nrm, float3(0, 0, 1), patchA * 0.4);
if (town)
{
	float2 hc = floor(m / 5.0);
	if (pa.h(hc + 41.7) > 0.975)
	{
		float2 ctr = (hc + 0.25 + 0.5 * float2(pa.h(hc + 2.1), pa.h(hc + 5.9))) * 5.0;
		float rad = 0.3 + 0.35 * pa.h(hc + 8.3);
		float2 dv = m - ctr;
		float d = length(dv);
		float hole = 1.0 - smoothstep(rad * 0.75, rad, d);
		float rim = (1.0 - smoothstep(rad, rad * 1.5, d)) * (1.0 - hole);
		asph = lerp(asph, float3(0.10, 0.085, 0.065), rim * 0.6);     // broken edge with dust
		asph = lerp(asph, asph * 0.35, hole);
		Nrm.xy += (d > 1e-3 ? -dv / d : float2(0, 0)) * hole * 0.6;   // dished
		Nrm = normalize(Nrm);
		Rough = lerp(Rough, 0.95, hole);
	}
}
float hw = 0.07;
float paint = 0.0;
if (code > 0.5 && code < 1.5 && P2.y < 0.5 && lanes >= 2.0)
	paint = max(paint, (float)(abs(x - W * 0.5) < hw) * (float)(frac(v / 9.0) < 0.35));
if (code > 6.5)   // road paint over the junction surface: zebra stripes (0.5 m paint, 0.5 m gap across) or a solid stop line
	paint = P2.y > 0.5 ? 1.0 : (float)(frac(x / 1.0 + 0.25) < 0.5) * (float)(min(x, W - x) > 0.2);
if (code > 1.5 && code < 2.5)
{
	paint = max(paint, (float)(abs(x - 0.35) < hw * 1.3));
	paint = max(paint, (float)(abs(x - (W - 0.35)) < hw * 1.3));
	for (int k = 1; k < 8; k++)
	{
		if (k < lanes)
		{
			float lx = W * k / lanes;
			paint = max(paint, (float)(abs(x - lx) < hw) * (float)(frac(v / 12.0) < 0.3));
		}
	}
}
paint *= smoothstep(0.15, 0.45, pa.vn(m * 3.0) + 0.3);   // worn paint
paint *= code < 6.5 ? smoothstep(0.18, 0.32, pa.vn(float2(v / 25.0, 5.0))) : 1.0;   // whole stretches faded away, as on most town roads
paint *= 1.0 - patchA;                                   // tar patches are laid over the old markings
if (code < 5.5)
{
	// sand and dust creep in from the edges, wider in drifts (coastal Chennai), narrower where traffic sweeps it
	float sw = 0.25 + 0.9 * pa.vn(float2(v * 0.045, x > W * 0.5 ? 7.0 : 3.0)) * (code > 1.5 ? 0.4 : 1.0);
	float edge = smoothstep(0.0, sw, min(x, W - x) + 0.15 * (pa.fbm(m * 2.5) - 0.5));
	asph = lerp(float3(0.13, 0.115, 0.09) * (0.85 + 0.3 * n), asph, edge);   // dusty shoulders (not on junction surfaces)
	Rough = lerp(0.95, Rough, edge);
}
Rough = lerp(Rough, 0.6, paint);
Nrm = lerp(Nrm, float3(0, 0, 1), paint * 0.7);
return lerp(asph, float3(0.55, 0.55, 0.52), paint);
)HLSL");

	// Inputs: UV0 (u = metres/3 along wall; roof tiles: tile columns/rows), WP, N (vertex normal WS), VC (wall colour, sRGB-encoded),
	// P1 (base_z_m, seed), P2 (x = kind: 0 wall, 1 plain trim, 2 roof tiles, 3 concrete), BD/BN (stucco photo diffuse and normal).
	// Outputs: BaseColor; Rough; Nrm.
	static const TCHAR* Building = TEXT(R"HLSL(
float3 base = pow(saturate(VC.rgb), 2.2);
float2 m = WP.xy / 100.0;
// The seed is an interpolated vertex value: a one-bit difference between pixels would be amplified by the hash into per-pixel noise, so snap it.
float seed = frac(floor(P1.y + 0.5) * 0.6180339) * 29.0;
float kind = floor(P2.x + 0.5);
Rough = 0.85;
Emis = float3(0, 0, 0);
// Wall tangent (direction of increasing UV0.x): written into the mesh as P2.y = +/-1 (see AddWalls). Pixel footprint from derivatives.
float2 dux = ddx(UV0), duy = ddy(UV0);
float3 Tw = normalize(float3(-N.y, N.x, 0.0) * (P2.y < 0.0 ? -1.0 : 1.0));
float pxM = max(abs(dux.x), abs(duy.x)) * 3.0;   // wall metres per screen pixel
// Stucco photo (Poly Haven CC0) as detail around the wall colour: ratio to its own average colour, mostly brightness.
float2 suv = UV0 * 1.9;
// Ray-tracing hit shaders (hardware Lumen, path tracer) have no screen derivatives, so plain Sample() does not compile there:
// they take a fixed mip instead.
#if RAYHITGROUPSHADER || RAYCALLABLESHADER || RAYGENSHADER
float3 stcRaw = BD.SampleLevel(BDSampler, suv, 2).rgb;
float2 snRaw = BN.SampleLevel(BNSampler, suv, 2).xy;
#else
float3 stcRaw = BD.Sample(BDSampler, suv).rgb;
float2 snRaw = BN.Sample(BNSampler, suv).xy;
#endif
float3 stc = stcRaw / float3(0.6807, 0.6517, 0.6290);
float3 detail = clamp(lerp(dot(stc, float3(0.3, 0.59, 0.11)).xxx, stc, 0.2), 0.6, 1.5);
float2 sn = (snRaw * 2.0 - 1.0) * 0.7;
Nrm = float3(sn, sqrt(saturate(1.0 - dot(sn, sn))));
if (kind > 2.5)   // concrete (bridge and flyover decks, barriers, piers): UV0 = (metres along, metres up from the soffit / footing)
{
	Rough = 0.88;
	float vert = 1.0 - abs(N.z);
	float lum = dot(stc, float3(0.3, 0.59, 0.11));
	float3 c = base * clamp(lerp(1.0, lum, 0.9), 0.6, 1.4) * (0.78 + 0.4 * pa.fbm(m * 0.08)) * (0.88 + 0.24 * pa.vn(m * 0.9));
	float fade = saturate(1.0 - (pxM - 0.03) / 0.06);   // fine lines give way at distance
	// formwork panels (2.4 m x 1.2 m) and expansion joints every 30 m along the deck
	float2 g = abs(frac(UV0 / float2(2.4, 1.2)) - 0.5);
	float seam = saturate(smoothstep(0.488, 0.498, g.x) + smoothstep(0.482, 0.497, g.y)) * vert * fade;
	float joint = (1.0 - smoothstep(0.0, 0.025, abs(frac(UV0.x / 30.0 + 0.5) - 0.5) * 30.0)) * fade;
	// rain streaks running down vertical faces, a dark drip line along the deck soffit, grime near the ground on piers
	float streak = smoothstep(0.4, 0.8, pa.vn(float2(UV0.x * 2.7, UV0.y * 0.12))) * vert * (0.6 + 0.4 * smoothstep(0.0, 1.5, UV0.y));
	float drip = (1.0 - smoothstep(0.0, 0.35, UV0.y)) * vert;
	float grime = (1.0 - smoothstep(0.0, 2.5, UV0.y)) * vert;
	c *= (1.0 - 0.3 * seam) * (1.0 - 0.55 * joint) * (1.0 - 0.38 * streak) * (1.0 - 0.32 * drip);
	c = lerp(c, c * float3(0.62, 0.66, 0.54), 0.75 * grime);       // damp, slightly green at the foot
	Nrm = normalize(lerp(float3(0, 0, 1), Nrm, 0.45));
	return c;
}
if (kind > 1.5)   // clay roof tiles: UV0 = (tile columns, tile rows); lit upper part, shadowed lower lip, seams between tiles
{
	float tcol = floor(UV0.x), trow = floor(UV0.y);
	float2 f = frac(UV0);
	float rnd = pa.h(float2(tcol, trow) + seed);
	float lip = smoothstep(0.0, 0.3, f.y) * (1.0 - 0.4 * smoothstep(0.7, 1.0, f.y));
	float seam = smoothstep(0.0, 0.1, f.x) * smoothstep(1.0, 0.9, f.x);
	Rough = 0.72;
	// When a tile covers only a few pixels (far or grazing) the pattern would alias into moire rings: fade it to the average tile colour.
	float tileAA = saturate((max(max(abs(dux.x), abs(duy.x)), max(abs(dux.y), abs(duy.y))) - 0.2) / 0.3);
	Nrm = lerp(normalize(float3((f.x - 0.5) * 0.9, -(f.y - 0.5) * 0.5, 1.0)), float3(0, 0, 1), tileAA);
	float3 tileCol = base * (0.62 + 0.5 * rnd) * (0.55 + 0.5 * lip * seam) * (0.85 + 0.3 * pa.vn(m * 0.7));
	return lerp(tileCol, base * 0.74 * (0.85 + 0.3 * pa.vn(m * 0.7)), tileAA);
}
if (kind > 0.5)   // parapet, water tank, gable ends: plain painted surface
{
	return base * detail;
}
if (N.z > 0.6)    // flat roof
{
	Rough = 0.9;
	return base * 0.75 * (0.7 + 0.5 * pa.fbm(m * 0.6)) * detail;
}
float zf = (WP.z / 100.0 - P1.x) / 3.2;
float fx = frac(UV0.x);
float fy = frac(zf);
float wh = pa.h(float2(floor(UV0.x), floor(zf)) + seed * 17.0);
bool upper = zf > 1.0;
// Kit building parts (windows, shopfronts, signs) stand in front of this wall edge: the importer sets P2.x = kind + 0.25 there
// (ProjectAImportWorldCommandlet MarkKitEdges). No painted windows, shutters, shops or signboard behind them.
float noPaint = step(0.125, P2.x - kind);
float win = (float)upper * (1.0 - noPaint);
float3 trim = lerp(base, float3(0.86, 0.82, 0.74), 0.6);
// window: outer frame, inner glass, projecting sill, and shutters on some
float outer = (float)(fx > 0.20) * (float)(fx < 0.80) * (float)(fy > 0.30) * (float)(fy < 0.85) * win;
float inner = (float)(fx > 0.255) * (float)(fx < 0.745) * (float)(fy > 0.355) * (float)(fy < 0.795) * win;
float sill = (float)(fx > 0.17) * (float)(fx < 0.83) * (float)(fy > 0.265) * (float)(fy <= 0.30) * win;
float shutter = (float)(wh < 0.30) * win * (float)(fy > 0.30) * (float)(fy < 0.85)
	* ((float)(fx > 0.115) * (float)(fx <= 0.20) + (float)(fx >= 0.80) * (float)(fx < 0.885));
float3 shutterCol = lerp(float3(0.05, 0.16, 0.12), float3(0.16, 0.06, 0.04), step(0.5, pa.h(float2(floor(UV0.x), seed))));
float3 glass = lerp(float3(0.018, 0.022, 0.028), float3(0.10, 0.085, 0.065), step(0.72, wh));
float streak = pa.vn(float2(UV0.x * 6.0, zf * 0.3) + seed);
float3 wall = base * detail * (0.80 + 0.28 * streak);
// Lived-in Chennai facades (research: wear and "who lives here" detail sell realism). Owners repaint bay by bay, so tone shifts
// between bays; monsoon rain leaves dark streaks running down the walls and under every sill.
float bayH = pa.h(float2(floor(UV0.x), seed + 11.0));
wall *= lerp(float3(1.0, 1.0, 1.0), float3(1.06, 1.02, 0.94), step(0.7, bayH)) * lerp(1.0, 0.9, step(0.85, bayH));
float rainN = pa.vn(float2(UV0.x * 9.0 + seed, zf * 0.18));
float rain = smoothstep(0.55, 0.85, rainN) * (0.55 + 0.45 * pa.vn(float2(UV0.x * 31.0, zf * 0.6)));
float underSill = (float)(fx > 0.2) * (float)(fx < 0.8) * smoothstep(0.30, 0.0, fy) * win
	* smoothstep(0.35, 0.75, pa.vn(float2(UV0.x * 40.0, zf * 2.0 + seed)));
wall *= 1.0 - 0.32 * saturate(rain + underSill * 0.9);
wall = lerp(wall, wall * float3(0.55, 0.50, 0.46), smoothstep(0.55, 0.0, zf) * 0.8);   // damp plinth
wall = lerp(wall, trim, (float)(fy < 0.045) * (float)upper * 0.9);                       // floor band / cornice
float shop = (float)(zf < 0.9) * (float)(zf > 0.06) * (float)(fx > 0.1) * (float)(fx < 0.9) * (1.0 - noPaint);
float3 shopCol = lerp(float3(0.10, 0.10, 0.11), float3(0.13, 0.20, 0.22), step(0.6, pa.h(float2(floor(UV0.x), seed + 3.0))));
float rib = 0.82 + 0.18 * step(0.5, frac(zf * 36.0));   // roller-shutter slats
wall = lerp(wall, shopCol * (0.8 + 0.4 * wh) * rib, shop * 0.85);
// Painted shop signboard over the shutters (most Chennai shopfronts): a bold board colour per building, light or dark lettering
// blocks in two rows, a thin border. Lettering is abstract (no readable text), so nothing real is copied.
float sbH = pa.h(float2(seed, 7.0));
float board = (float)(zf > 0.9) * (float)(zf < 1.12) * (float)(sbH > 0.25) * (1.0 - noPaint);
if (board > 0.5)
{
	float3 boardCols[6] = { float3(0.55, 0.05, 0.04), float3(0.62, 0.42, 0.02), float3(0.04, 0.16, 0.42),
		float3(0.03, 0.30, 0.12), float3(0.72, 0.70, 0.64), float3(0.45, 0.05, 0.30) };
	float3 bc = boardCols[(int)(pa.h(float2(seed, floor(UV0.x * 0.5) + 2.0)) * 5.99)];
	float3 ink = dot(bc, float3(0.3, 0.59, 0.11)) > 0.35 ? float3(0.03, 0.03, 0.04) : float3(0.85, 0.80, 0.55);
	float by = (zf - 0.9) / 0.22;                                       // 0..1 up the board
	float row = (float)(abs(by - 0.62) < 0.16) + (float)(abs(by - 0.28) < 0.09) * 0.8;
	float glyph = step(0.42, pa.h(float2(floor(UV0.x * 14.0), floor(by * 3.0) + seed)))
		* (float)(frac(UV0.x * 14.0) > 0.18) * (float)(frac(UV0.x * 14.0) < 0.86);
	float border = (float)(by < 0.06 || by > 0.94);
	float3 b2 = lerp(bc, ink, saturate(row * glyph));
	b2 = lerp(b2, ink * 0.6 + bc * 0.4, border);
	wall = lerp(wall, b2 * (0.85 + 0.25 * pa.vn(m * 1.7)), 0.95);      // sun-faded unevenly
	Nrm = float3(0, 0, 1);
}
float3 col = wall;
col = lerp(col, trim, max(outer * (1.0 - inner), sill));
float slats = 0.78 + 0.22 * step(0.5, frac(zf * 44.0));   // louvres
col = lerp(col, shutterCol * slats, shutter);
Nrm = lerp(Nrm, float3(0, 0, 1), shutter * 0.9);   // no stucco grain on the painted wood
float isShopGlass = shop * (float)(wh > 0.48) * (float)(zf < 0.9);
float openAny = max(inner, isShopGlass);
float3 emis = float3(0, 0, 0);
Rough = 0.85;
if (openAny > 0.5)
{
	// Interior mapping: a room box behind the glass, a recessed reveal around it, curtains or a blind, a mullion cross.
	bool isShop = isShopGlass > 0.5;
	float2 key = float2(floor(UV0.x), floor(zf)) + seed * 13.0;
	float h1 = pa.h(key + 11.3), h2 = pa.h(key + 27.1), h3 = pa.h(key + 5.7), h4 = pa.h(key + 41.9);
	float3 V = normalize(CV);
	float3 r = float3(-dot(V, Tw), -V.z, max(dot(V, N), 0.05));   // view ray continuing into the wall: along it, up, depth
	float2 rmin = isShop ? float2(0.30, 0.20) : float2(0.765, 1.136);
	float2 rmax = isShop ? float2(2.70, 2.80) : float2(2.235, 2.544);
	float rec = isShop ? 0.04 : 0.22;
	float2 p = float2(fx * 3.0, fy * 3.2);
	float2 q = p + r.xy * (rec / r.z);                              // where the ray meets the glass plane
	float3 c = wall * 0.5;
	float3 outc = c;
	float lit = 0.0;
	float bars = 0.0;
	if (q.x < rmin.x || q.x > rmax.x || q.y < rmin.y || q.y > rmax.y)
	{
		// the ray hit the side of the recess before the glass: left or right reveal, the head, or the sill
		float tu = (r.x > 0.0 ? rmax.x - p.x : rmin.x - p.x) / (abs(r.x) < 1.0e-4 ? 1.0e-4 : r.x);
		float tv = (r.y > 0.0 ? rmax.y - p.y : rmin.y - p.y) / (abs(r.y) < 1.0e-4 ? 1.0e-4 : r.y);
		outc = (tu < tv ? wall * 0.62 : (r.y > 0.0 ? wall * 0.38 : wall * 1.0));
	}
	else
	{
		float rd = isShop ? 2.6 : 3.8;
		float tb = rd / r.z;
		float tx = (r.x > 0.0 ? 3.0 - q.x : 0.0 - q.x) / (abs(r.x) < 1.0e-4 ? 1.0e-4 : r.x);
		float ty = (r.y > 0.0 ? 3.2 - q.y : 0.0 - q.y) / (abs(r.y) < 1.0e-4 ? 1.0e-4 : r.y);
		float t = min(tb, min(tx, ty));
		float2 hp = q + r.xy * t;
		float3 wallc = lerp(float3(0.62, 0.55, 0.42), float3(0.38, 0.46, 0.52), step(0.5, h1));
		wallc = lerp(wallc, float3(0.58, 0.34, 0.30), step(0.8, h2));
		wallc = lerp(wallc, float3(0.82, 0.80, 0.74), step(0.9, h4));
		if (t >= tb)   // back wall: a wardrobe or shelving, a picture
		{
			c = wallc;
			c = lerp(c, wallc * 0.32, step(0.55, h1) * (float)(abs(hp.x - lerp(0.9, 2.1, h4)) < 0.5) * (float)(hp.y < 2.1));
			c = lerp(c, float3(0.55, 0.42, 0.24), step(0.6, h3) * (float)(abs(hp.x - 1.5) < 0.3) * (float)(abs(hp.y - 1.9) < 0.22));
			if (isShop)
			{
				c = lerp(c, float3(0.75, 0.62, 0.40), (float)(frac(hp.y * 2.2) < 0.18) * (float)(hp.y > 0.6) * (float)(hp.y < 2.4));   // shelves
			}
		}
		else if (t >= tx && tx <= ty)
		{
			c = wallc * 0.78;
		}
		else if (r.y < 0.0)
		{
			c = float3(0.30, 0.20, 0.13) * (0.8 + 0.4 * step(0.5, frac(hp.x * 4.0)));   // floor boards
		}
		else
		{
			c = float3(0.82, 0.80, 0.74);
		}
		float depthK = saturate((rec + r.z * t) / (rec + rd));
		c *= lerp(1.15, 0.5, depthK);
		// curtains drawn back at the sides, or a blind, at the glass plane
		float cu = (q.x - rmin.x) / (rmax.x - rmin.x);
		float cv = (q.y - rmin.y) / (rmax.y - rmin.y);
		float curtain = step(0.4, h3) * max((float)(cu < lerp(0.18, 0.5, h4)), (float)(cu > 1.0 - lerp(0.18, 0.4, h4)));
		float blind = step(0.86, h2) * (float)(cv > 1.0 - lerp(0.2, 0.8, h4));
		float3 curCol = h1 > 0.66 ? float3(0.55, 0.20, 0.18) : (h1 > 0.33 ? float3(0.80, 0.74, 0.58) : float3(0.30, 0.40, 0.52));
		if (isShop) { curtain = 0.0; blind = 0.0; }
		float cm = max(curtain, blind);
		c = lerp(c, curCol * (0.8 + 0.2 * pa.h(float2(floor(q.x * 9.0), 3.0))), cm * 0.9);
		bars = isShop ? 0.0 : max((float)(abs(q.x - 0.5 * (rmin.x + rmax.x)) < 0.025), (float)(abs(q.y - 0.5 * (rmin.y + rmax.y)) < 0.025));
		lit = isShop ? step(0.3, h4) : step(0.7, h2);
		outc = c * 0.3;
		emis = c * float3(1.0, 0.84, 0.58) * (lit > 0.5 ? 0.35 : 0.02);   // (full strength blew lit shops out to white in daylight)
	}
	float fade = saturate((pxM - 0.02) / 0.04);   // far away the parallax gives way to plain dark glass
	outc = lerp(outc, float3(0.03, 0.035, 0.04), fade);
	emis *= (1.0 - fade) * (1.0 - bars);
	outc = lerp(outc, trim * 0.75, bars);
	col = lerp(col, outc, 1.0);
	// satin, not a mirror: Lumen traces reflections for anything smoother than r.Lumen.Reflections.MaxRoughnessToTrace (0.4) at low
	// resolution, and on these big flat windows they broke up into noisy blocks (0.08 and 0.35 both showed it). Above 0.4 the glass
	// takes the smooth reflections from Lumen's probes instead.
	Rough = bars > 0.5 ? 0.6 : 0.55;
	Nrm = float3(0, 0, 1);
}
Emis = emis;
return col;
)HLSL");

	// Vegetation (ProjectAVegetation.cpp). Inputs: VC (sRGB-encoded colour), UV0, P1 (part, param), WP, N (vertex normal WS),
	// R (per-instance random). Outputs: BaseColor; Rough; Mask (opacity mask, masked material).
	static const TCHAR* Foliage = TEXT(R"HLSL(
// Leaf-card shapes (mirrored for previews in Tools/blender_scripts/trees/foliage_mask.py; keep the constants in step).
struct PAL
{
	float h(float2 p) { float3 p3 = frac(float3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return frac((p3.x + p3.y) * p3.z); }
	// leaflet (mode 0) or fine pinna lined with small overlapping leaflets (mode 1); x along from its base, y across
	bool leaflet(float x, float y, float sz, float wr, float mode, inout float shade, inout float vein)
	{
		float tt = x / max(sz, 1e-4);
		if (tt <= 0.0 || tt >= 1.0) { return false; }
		if (mode < 0.5)
		{
			float yc = y - 0.10 * sz * tt * tt;   // a little falcate
			float w = 0.5 * wr * sz * pow(max(sin(3.14159265 * pow(tt, 0.75)), 1e-5), 0.7);
			if (abs(yc) >= w) { return false; }
			shade = 0.82 + 0.25 * clamp(yc / max(w, 1e-4), -1.0, 1.0);   // folded along the midrib
			vein = (float)(abs(yc) < 0.0022);
			return true;
		}
		float lp = 0.017;
		float le = 0.030 * (1.0 - 0.55 * tt * tt);
		float ay = abs(y);
		float xs = x - ay * 0.45;   // leaflets lean towards the pinna tip
		float j = floor(xs / lp);
		float dx = (xs - (j + 0.5) * lp) / (lp * 0.52);
		float dy = (ay - le * 0.5) / max(le * 0.5, 1e-4);
		if (dx * dx + dy * dy >= 1.0 && ay >= 0.0018) { return false; }
		shade = 0.7 + 0.3 * h(float2(j, sz * 97.0));
		vein = (float)(ay < 0.0018);
		return true;
	}
	// one compound leaf from the twig point (0.5, 0.02): rachis, leaflet pairs, optional terminal leaflet
	void pinnate(float2 uv, float seed, float i, float n, float pairs, float ll, float wr, float fwd, float term, float mode, float Lmin, float Lmax,
		float spread, float bsz, float miss, float plf, inout float cov, inout float shade, inout float vein)
	{
		float hs = h(float2(seed, i * 3.7 + 1.0));
		float hs2 = h(float2(seed, i * 5.3 + 2.0));
		float mid = (n - 1.0) * 0.5;
		float ang = (i - mid) * spread + (hs - 0.5) * 0.45;
		float L = Lmin + (Lmax - Lmin) * hs2 * (1.0 - 0.35 * abs(i - mid));
		float bend = (h(float2(seed, i * 2.1 + 9.0)) - 0.5) * 0.5;
		float bx = 0.5 + (h(float2(seed, 4.4)) - 0.5) * 0.12;
		float2 p = uv - float2(bx, 0.02);
		float sa = sin(ang), ca = cos(ang);
		float s = p.x * sa + p.y * ca;
		float t = p.x * ca - p.y * sa;
		t -= bend * s * s / max(L, 1e-3);
		if (s < -0.05 || s > L + ll * 1.2 || abs(t) > ll * 1.25 + 0.01) { return; }
		float pl = plf * L;
		float pitch = (L - pl) / pairs;
		if (s > 0.0 && s < L && abs(t) < 0.0045 * (1.0 - 0.5 * s / L) + 0.0015) { cov = 1.0; vein = 0.8; }
		float side = t >= 0.0 ? 1.0 : -1.0;
		float at = abs(t);
		float jc = floor((s - at * cos(fwd) / sin(fwd) - pl) / pitch - side * 0.12);
		for (int k = -1; k <= 1; k++)
		{
			float j = jc + (float)k;
			float r1 = h(float2(j * 1.37 + side * 11.0, seed));
			float r2 = h(float2(j * 2.71 + side * 5.0, seed + 3.3));
			if (j < 0.0 || j >= pairs || r1 <= miss) { continue; }
			float sj = pl + (j + 0.5 + side * 0.12) * pitch;
			float pos = (j + 0.5) / pairs;
			float sz = ll * (bsz + (1.0 - bsz) * sqrt(max(sin(3.14159265 * saturate(pos * 0.85 + 0.1)), 0.0))) * (0.86 + 0.28 * r2);
			float a = fwd + (r1 - 0.5) * 0.35;
			float qs = s - sj, qt = at - 0.003;
			float sh = 0.5, vn = 0.0;
			if (leaflet(qs * cos(a) + qt * sin(a), -qs * sin(a) + qt * cos(a), sz, wr, mode, sh, vn)) { cov = 1.0; shade = sh * (0.55 + 0.45 * r2); vein = vn; }
		}
		if (term > 0.5)
		{
			float sh = 0.5, vn = 0.0;
			if (leaflet(s - (L - 0.01), t, ll * 0.95, wr, mode, sh, vn)) { cov = 1.0; shade = sh * (0.55 + 0.45 * hs); vein = vn; }
		}
	}
	// peepal: five heart-shaped leaves with drawn-out drip tips on long slender petioles
	void peepal(float2 uv, float seed, inout float cov, inout float shade, inout float vein)
	{
		for (int i = 0; i < 5; i++)
		{
			float f = (float)i + seed;
			float ang = ((float)i - 2.0) * 0.48 + (h(float2(f, 1.7)) - 0.5) * 0.35;
			float pl = 0.14 + 0.12 * h(float2(f, 2.9));
			float bl = 0.36 + 0.12 * h(float2(f, 3.3));
			float2 p = uv - float2(0.5, 0.02);
			float sa = sin(ang), ca = cos(ang);
			float s = p.x * sa + p.y * ca;
			float t = p.x * ca - p.y * sa;
			float tt = (s - pl) / bl;
			float W = 0.5 * bl * 0.78;
			float ss = saturate((tt - 0.32) / 0.68);
			float b = (0.32 - tt) / 0.34;
			float w = tt < 0.32 ? W * sqrt(max(1.0 - b * b, 0.0)) : W * pow(max(1.0 - ss * ss * (3.0 - 2.0 * ss), 1e-5), 1.4) + 0.0035;
			bool notch = tt < 0.06 && abs(t) < 0.03 * (1.0 - tt / 0.06);
			if (tt > 0.0 && tt < 1.0 && abs(t) < w && !notch)
			{
				cov = 1.0;
				shade = 0.6 + 0.4 * h(float2(f, 5.5)) + 0.12 * clamp(t / max(w, 1e-4), -1.0, 1.0);
				float lat = frac(tt * 7.0 - abs(t) / bl * 3.0);
				vein = max((float)(abs(t) < 0.003), (float)(lat < 0.06) * 0.5);
			}
			else if (s > 0.0 && s < pl && abs(t) < 0.004) { cov = 1.0; shade = 0.5; vein = 1.0; }
		}
	}
	// casuarina: hanging bunches of fine jointed green twigs
	void casuarina(float2 uv, float seed, inout float cov, inout float shade)
	{
		for (int i = 0; i < 18; i++)
		{
			float f = (float)i + seed;
			float x0 = 0.5 + (h(float2(f, 1.1)) - 0.5) * 0.75;
			float ln = 0.55 + 0.42 * h(float2(f, 2.2));
			float v = uv.y;
			float x = x0 + (h(float2(f, 3.3)) - 0.5) * 0.3 * v + 0.025 * sin(v * 9.0 + h(float2(f, 4.4)) * 6.28);
			float w = 0.0085 * (1.0 - 0.6 * v / ln);
			if (v > 0.02 && v < ln && abs(uv.x - x) < w) { cov = 1.0; shade = 0.45 + 0.55 * h(float2(f, 5.5)); }
		}
	}
};
PAL lf;
float part = P1.x;
float3 base = pow(saturate(VC.rgb), 2.2);
float3 tint = lerp(float3(0.82, 0.92, 0.72), float3(1.18, 1.06, 0.80), R);   // per-tree: deeper green .. sun-dried yellow-green
Rough = 0.8;
Mask = 1.0;
if (part < 0.5)   // bark, optional leaf-scar rings
{
	float v = UV0.y;
	float ring = P1.y > 0.0 ? lerp(0.72, 1.0, smoothstep(0.05, 0.3, abs(frac(v * P1.y) - 0.5))) : 1.0;
	float n = pa.vn(float2(UV0.x * 9.0, v * 60.0 + R * 40.0));
	Rough = 0.92;
	return base * ring * (0.75 + 0.45 * n);
}
if (part < 1.5)   // palm frond: angled leaflets, bare tips, dry ends
{
	float au = abs(UV0.x);
	float v = UV0.y;
	// ~80 narrow leaflets a side on a 5-6 m frond, slanting forward; uneven lengths (preview port: preview_render.frond_mask)
	float k = v * 80.0 - au * 6.0 + R * 7.0;
	float leaflet = (float)(frac(k) < 0.52);
	float len = 0.97 - 0.28 * pa.h(float2(floor(k), R * 53.0 + sign(UV0.x)));
	Mask = max((float)(au < 0.03), leaflet * (float)(au < len) * (float)(v > 0.04));
	float3 c = base * tint * (0.78 + 0.45 * pa.vn(float2(v * 18.0, au * 4.0 + R * 9.0)));
	c = lerp(c, float3(0.16, 0.12, 0.05), smoothstep(0.80, 1.0, v) * 0.55);
	Rough = 0.55;
	return c;
}
if (part < 2.5)   // canopy shell: clumps of leaves with gaps
{
	float3 q = WP / 26.0;
	float n = pa.vn(q.xy + q.z * 1.71) * 0.55 + pa.vn(q.yz * 2.3 + 13.1) * 0.45;
	Mask = (float)(n > 0.42);
	float sun = 0.62 + 0.38 * saturate(N.z * 0.5 + 0.5);
	Rough = 0.7;
	return base * tint * sun * (0.72 + 0.55 * pa.vn(q.xy * 3.1 + q.z));
}
if (part < 3.5)   // inner canopy
{
	return base * tint * 0.5;
}
if (part > 4.5)   // canopy card; P1.y = style: 0 leaf spray, 1 blossom cluster, 2 long narrow leaves, 3 one large leaf, 4 feathery compound leaf, 5 hanging raceme
{
	float2 uv = UV0;
	float cov = 0.0;
	float shade = 0.5;
	float vein = 0.0;
	// P1.y = style + card id / 16 (LoadTreeObj): every card gets its own layout instead of one pattern per tree
	float style = floor(P1.y + 0.015625);
	float seed = R * 31.0 + floor(frac(P1.y + 0.015625) * 16.0) * 7.31;
	if (style < 0.5)
	{
		for (int i = 0; i < 16; i++)
		{
			float f = (float)i + seed;
			float a = pa.h(float2(f, 1.3)) * 6.2831853;
			float rr = sqrt(pa.h(float2(f, 7.7))) * 0.36;
			float2 c = 0.5 + rr * float2(cos(a), sin(a));
			float ang = a + (pa.h(float2(f, 4.1)) - 0.5) * 1.6;
			float2 d = uv - c;
			float2 q = float2(d.x * cos(ang) + d.y * sin(ang), -d.x * sin(ang) + d.y * cos(ang));
			float taper = saturate(0.5 - q.x / 0.34);
			float e = (q.x * q.x) / (0.17 * 0.17) + (q.y * q.y) / (0.062 * 0.062 * (0.35 + taper));
			if (e < 1.0)
			{
				cov = 1.0;
				shade = pa.h(float2(f, 2.2));
				vein = (float)(abs(q.y) < 0.006) * (float)(q.x > -0.1);
			}
		}
	}
	else if (style < 1.5)
	{
		for (int i = 0; i < 26; i++)
		{
			float f = (float)i + seed;
			float2 c = 0.5 + 0.8 * (float2(pa.h(float2(f, 1.1)), pa.h(float2(f, 2.3))) - 0.5) * 0.95;
			float rad = 0.045 + 0.035 * pa.h(float2(f, 3.7));
			float dd = length(uv - c) / rad;
			if (dd < 1.0)
			{
				cov = 1.0;
				shade = lerp(0.35, 1.0, saturate(1.15 - dd)) * (0.8 + 0.2 * pa.h(float2(f, 5.1)));
			}
		}
	}
	else if (style < 2.5)   // long narrow leaves / needles, base low, tips up the card
	{
		for (int i = 0; i < 18; i++)
		{
			float f = (float)i + seed;
			float bx = 0.1 + 0.8 * pa.h(float2(f, 1.9));
			float ang = (pa.h(float2(f, 3.3)) - 0.5) * 0.7;
			float len = 0.5 + 0.45 * pa.h(float2(f, 6.1));
			float2 d = uv - float2(bx, 0.03);
			float2 q = float2(d.y * cos(ang) + d.x * sin(ang), d.x * cos(ang) - d.y * sin(ang));   // q.x along the leaf
			float t = q.x / len;
			float wdt = 0.032 * (1.0 - t * 0.85);
			if (t > 0.0 && t < 1.0 && abs(q.y) < wdt)
			{
				cov = 1.0;
				shade = pa.h(float2(f, 2.2));
				vein = (float)(abs(q.y) < 0.004);
			}
		}
	}
	else if (style < 3.5)   // one large leaf, pointed tip, midrib and side veins
	{
		float t = (uv.y - 0.03) / 0.94;
		float halfw = 0.44 * pow(saturate(sin(3.14159 * pow(saturate(t), 0.8))), 0.75);
		float xx = uv.x - 0.5;
		if (t > 0.0 && t < 1.0 && abs(xx) < halfw)
		{
			cov = 1.0;
			shade = 0.55 + 0.45 * pa.h(float2(floor(t * 9.0) + seed, 5.0));
			float side = frac(t * 7.0 + abs(xx) * 5.0);
			vein = max((float)(abs(xx) < 0.012), (float)(side < 0.05) * 0.8);
		}
	}
	else if (style < 4.5)   // pinnate compound leaves (neem): four leaves fanning from the twig, 7 pairs of rounded lanceolate leaflets
	{
		for (int k = 0; k < 4; k++) { lf.pinnate(uv, seed, (float)k, 4.0, 7.0, 0.115, 0.30, 0.92, 1.0, 0.0, 0.60, 0.84, 0.42, 0.6, 0.04, 0.10, cov, shade, vein); }
	}
	else if (style > 5.5 && style < 6.5)   // fine bipinnate (rain tree, gulmohar, copperpod, tamarind): pinnae of small overlapping leaflets
	{
		for (int k = 0; k < 3; k++) { lf.pinnate(uv, seed, (float)k, 3.0, 6.0, 0.17, 1.0, 1.05, 1.0, 1.0, 0.62, 0.84, 0.52, 0.45, 0.02, 0.20, cov, shade, vein); }
	}
	else if (style > 6.5 && style < 7.5)   // casuarina twigs
	{
		lf.casuarina(uv, seed, cov, shade);
	}
	else if (style > 7.5 && style < 8.5)   // peepal leaf cluster
	{
		lf.peepal(uv, seed, cov, shade, vein);
	}
	else if (style > 8.5)   // broad pinnate (pongamia): two leaves of 3 pairs + a terminal broad elliptic leaflet
	{
		for (int k = 0; k < 2; k++) { lf.pinnate(uv, seed, (float)k, 2.0, 3.0, 0.22, 0.50, 0.78, 1.0, 0.0, 0.66, 0.82, 0.70, 0.75, 0.04, 0.10, cov, shade, vein); }
	}
	else   // hanging raceme: strands of small blossoms from the top of the card downwards
	{
		for (int k = 0; k < 4; k++)
		{
			float cx = 0.2 + 0.2 * k + 0.05 * (pa.h(float2(k + seed, 8.1)) - 0.5);
			float len = 0.65 + 0.3 * pa.h(float2(k + seed, 9.3));
			float row = uv.y * 12.0;
			float fy = frac(row) - 0.5;
			float2 d = float2((uv.x - cx) * 12.0, fy);
			float taper = 1.0 - uv.y / len * 0.5;
			if (uv.y > 0.02 && uv.y < len && length(d) < 0.75 * taper)
			{
				cov = 1.0;
				shade = lerp(0.45, 1.0, saturate(1.0 - length(d) / (0.75 * taper)));
			}
		}
	}
	Mask = cov;
	float sun = 0.58 + 0.42 * saturate(N.z * 0.5 + 0.5);
	Rough = 0.6;
	float3 c0 = base * tint * sun * (0.62 + 0.62 * shade);
	return lerp(c0, c0 * 0.7, vein);
}
Rough = P1.y > 0.0 ? P1.y : 0.6;   // solid parts: P1.y is the roughness (props); 0 = default
return base;
)HLSL");

	// Inland water (lakes, ponds, reservoirs, rivers): calm, murky green-brown, small ripples. Same inputs/outputs as Sea.
	static const TCHAR* Water = TEXT(R"HLSL(
float2 p = WP.xy / 100.0;
float2 d = 0;
float2 dirs[4] = { float2(0.80, 0.60), float2(-0.30, 0.95), float2(0.95, -0.20), float2(0.20, 0.98) };
float lens[4] = { 7.0, 3.1, 1.5, 0.8 };
float stp[4] = { 0.016, 0.018, 0.016, 0.012 };
for (int k = 0; k < 4; k++)
{
	float w = 6.2831853 / lens[k];
	float ph = dot(dirs[k], p) * w + T * sqrt(9.81 * w) * 0.5;
	d += dirs[k] * stp[k] * cos(ph);
}
Nrm = normalize(float3(-d.x, -d.y, 1.0));
Rough = 0.05;
float3 v = normalize(CV);
float fres = pow(1.0 - saturate(v.z), 4.0);
Emis = float3(0.46, 0.43, 0.36) * fres * 0.4;   // warm, so far water takes the golden sky instead of washing out to cold white
float var = pa.fbm(p * 0.01);
return lerp(float3(0.010, 0.022, 0.018), float3(0.028, 0.040, 0.024), var);
)HLSL");

	// Inputs: WP, T (time, s), CV (camera vector WS). Outputs: BaseColor; Rough; Nrm (tangent space); Emis.
	static const TCHAR* Sea = TEXT(R"HLSL(
float2 p = WP.xy / 100.0;
float2 d = 0;
float2 dirs[5] = { float2(0.80, 0.60), float2(-0.30, 0.95), float2(0.95, -0.20), float2(0.20, 0.98), float2(-0.70, 0.70) };
float lens[5] = { 41.0, 17.0, 9.0, 4.3, 2.1 };
float stp[5] = { 0.10, 0.08, 0.07, 0.05, 0.04 };
for (int k = 0; k < 5; k++)
{
	float w = 6.2831853 / lens[k];
	float ph = dot(dirs[k], p) * w + T * sqrt(9.81 * w);
	d += dirs[k] * stp[k] * cos(ph);
}
float2 e = float2(0.35, 0);
float nb = pa.vn(p * 0.9 + T * 0.25);
d += float2(pa.vn(p * 0.9 + e + T * 0.25) - nb, pa.vn(p * 0.9 + e.yx + T * 0.25) - nb) * 0.6;
Nrm = normalize(float3(-d.x, -d.y, 1.0));
Rough = 0.07;
float var = pa.fbm(p * 0.004);
// Sky reflection at grazing angles (Fresnel), so the far sea reads bright like the real Bay of Bengal haze line.
float3 v = normalize(CV);
float fres = pow(1.0 - saturate(v.z), 4.0);
Emis = float3(0.42, 0.52, 0.62) * fres * 1.1;
return lerp(float3(0.006, 0.026, 0.034), float3(0.012, 0.042, 0.046), var);
)HLSL");
}
