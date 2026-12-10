// Geometry builders for imported world content: road ribbons and extruded buildings.
// Pure geometry into a simple triangle soup, so it can be unit-tested without assets.
#pragma once

#include "CoreMinimal.h"

/** Triangle soup with per-vertex normal and colour (linear). One vertex per corner, no sharing. */
struct PROJECTAEDITOR_API FProjectATriSoup
{
	TArray<FVector3f> Positions;
	TArray<FVector3f> Normals;
	TArray<FLinearColor> Colors;
	TArray<FVector2f> UVs;
	/** Per-vertex material parameters, written to UV channels 1 (xy) and 2 (zw). Exact floats, unlike vertex colour. */
	TArray<FVector4f> Extras;

	int32 NumTriangles() const { return Positions.Num() / 3; }
	bool IsEmpty() const { return Positions.Num() == 0; }

	void AddTri(const FVector3f& A, const FVector3f& B, const FVector3f& C, const FVector3f& N, const FLinearColor& Col,
		const FVector2f& UA = FVector2f::ZeroVector, const FVector2f& UB = FVector2f::ZeroVector, const FVector2f& UC = FVector2f::ZeroVector,
		const FVector4f& Extra = FVector4f::Zero());
};

namespace ProjectAMesh
{
	/**
	 * Flat ribbon along a polyline (Unreal cm). Each point is lifted by ZOffset.
	 * Vertices are positioned relative to Pivot (the owning actor's location). SkirtCm > 0 adds sloped shoulders that reach
	 * SkirtCm outwards and down below the terrain.
	 * Returns the number of triangles added.
	 */
	PROJECTAEDITOR_API int32 AddRoadRibbon(FProjectATriSoup& Out, TConstArrayView<FVector> Points, double WidthCm, double ZOffsetCm,
		const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra = FVector4f::Zero(), double SkirtCm = 0.0);

	/**
	 * Extruded building: walls around the outer ring and a flat roof (holes are walled but not cut from the roof yet).
	 * Ring is 2D Unreal cm (closed or open). Walls span [BaseZ, TopZ].
	 */
	PROJECTAEDITOR_API int32 AddBuilding(FProjectATriSoup& Out, TConstArrayView<FVector2D> Outer, const TArray<TArray<FVector2D>>& Holes,
		double BaseZ, double TopZ, const FLinearColor& WallColor, const FLinearColor& RoofColor, const FVector& Pivot,
		const FVector4f& Extra = FVector4f::Zero());

	/**
	 * Water surface: the polygon's outer ring (holes are ignored) triangulated at per-vertex heights ZCm (parallel to Outer),
	 * lifted by ZOffsetCm, normal up. UVs are world metres/10 so tangent space is defined for the water normal map.
	 */
	PROJECTAEDITOR_API int32 AddWaterSurface(FProjectATriSoup& Out, TConstArrayView<FVector2D> Outer, TConstArrayView<double> ZCm,
		double ZOffsetCm, const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra = FVector4f::Zero());

	/**
	 * Roof and roofline detail for a designed-area building whose walls and flat cap were already added by AddBuilding:
	 * a clay-tile gable or hip roof (with soffit) on small near-rectangular footprints, otherwise a parapet (plus a rooftop water tank on some).
	 * With BaseZ >= 0 (floor level) it also adds sunshades over upper-floor windows and, on some clean rectangles, a shop awning.
	 * TopZ is the wall top. BaseExtra carries (base_z_m, seed); the material kind goes in Extra.z (1 plain trim, 2 roof tiles).
	 */
	PROJECTAEDITOR_API int32 AddBuildingDetail(FProjectATriSoup& Out, TConstArrayView<FVector2D> Outer, double TopZ, const FLinearColor& WallColor,
		const FLinearColor& TileColor, const FLinearColor& TrimColor, const FVector& Pivot, uint32 Seed, const FVector4f& BaseExtra,
		double BaseZ = -1.0);

	/**
	 * Elevated deck under a ribbon (road bridge, flyover, rail viaduct): a slab of ThickCm below the deck-top polyline Points, a concrete parapet of
	 * ParapetCm on both edges, and a pier (column with cap beam) every PierSpacingCm down to GroundZ (parallel to Points; empty = no piers).
	 * Plain concrete: material kind 1 in Extra.z. Returns the triangles added.
	 */
	PROJECTAEDITOR_API int32 AddDeck(FProjectATriSoup& Out, TConstArrayView<FVector> Points, TConstArrayView<double> GroundZ, double WidthCm, double ThickCm,
		double ParapetCm, double PierSpacingCm, const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra);

	/** Overhead-line mast (box) beside a track at P with the given side direction, plus a cantilever arm reaching over the track. */
	PROJECTAEDITOR_API int32 AddMast(FProjectATriSoup& Out, const FVector& P, const FVector2D& SideDir, double HeightCm, double ReachCm, const FLinearColor& Color,
		const FVector& Pivot, const FVector4f& Extra);

	/** Thin wire along a polyline (two crossed strips of WidthCm), e.g. a contact wire. */
	PROJECTAEDITOR_API int32 AddWire(FProjectATriSoup& Out, TConstArrayView<FVector> Points, double WidthCm, const FLinearColor& Color, const FVector& Pivot,
		const FVector4f& Extra);

	/**
	 * Flat surface from given triangles (Verts in Unreal cm, Tris as index triples into Verts), lifted by ZOffsetCm, normal up.
	 * For junction surfaces: UV0 = (metres from the pivot in X / Extra.x, metres from the pivot in Y / 4), so the road
	 * material's across/along metres (UV0.x * width, UV0.y * 4) are plain world metres. Returns the triangles added.
	 */
	PROJECTAEDITOR_API int32 AddFlatTriangles(FProjectATriSoup& Out, TConstArrayView<FVector> Verts, TConstArrayView<int32> Tris, double ZOffsetCm,
		const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra);

	/**
	 * Kerb along a polyline (its centreline, Unreal cm, on the ground): a box section WidthCm wide reaching from DepthCm below the
	 * points to HeightCm above them (top and both faces; open ends). UV0 = (0..1 across the top / 0 on the faces, metres/4 along).
	 */
	PROJECTAEDITOR_API int32 AddKerb(FProjectATriSoup& Out, TConstArrayView<FVector> Points, double WidthCm, double HeightCm, double DepthCm,
		const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra);

	/** Signed area (cm^2) in Unreal XY. Unreal Y points south, so >0 means clockwise as seen on a north-up map. */
	PROJECTAEDITOR_API double SignedArea(TConstArrayView<FVector2D> Ring);
}
