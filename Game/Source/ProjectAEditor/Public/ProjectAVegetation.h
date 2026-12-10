// Procedural vegetation meshes for imported worlds (no third-party assets).
// Species ids match projecta_geo/vegetation.py SPECIES. Meshes are built around a pivot at the base of the trunk,
// Z up, in cm. Material parameters go in Extras: X = part (see EFoliagePart), Y = part parameter.
#pragma once

#include "CoreMinimal.h"
#include "ProjectAMeshBuilder.h"

namespace ProjectAVegetation
{
	enum class EFoliagePart : uint8
	{
		Bark = 0,       // Y = bark ring frequency along UV.y (0 = none)
		PalmFrond = 1,  // UV.x in [-1, 1] across the frond, UV.y 0..1 along it; leaflets cut by the material
		LeafShell = 2,  // outer canopy clump; holes cut by world-space noise in the material
		LeafCore = 3,   // solid darker inner canopy, seen through the shell's holes
		Solid = 4,      // fruit, plain colour
		LeafCard = 5,   // canopy card; Y = style 0-9 (see M_Foliage) + card id / 16; alpha shapes cut by the material
	};

	constexpr int32 NumSpecies = 220;  // 0-1 coconut, 2-3 shade trees, 4 casuarina, 5 shrub, 6-8 flowering trees, 9 flowering shrub, 10 lamp post, 11 festival bunting,
	                                    // 12-13 rock outcrops, 14-33 Blender-built tree species, 34-45 street props, 46-51 rail scenery,
	                                    // 52-219 trees v2 (Tools/blender_scripts/trees/trees_v2.py): 14 Chennai species x 12 variants, OBJ treev_XX
	                                    // (coconut, palmyra, neem, rain tree, banyan, mango, gulmohar, ashoka, tamarind, peepal, jamun, pongamia, copperpod, casuarina)
	constexpr int32 FirstTreeV2 = 52, TreeV2Variants = 12, TreeV2Families = 14;
	static_assert(NumSpecies == FirstTreeV2 + TreeV2Families * TreeV2Variants, "trees v2 fill the species ids after FirstTreeV2");
	static_assert(NumSpecies <= 256, "species ids are stored as one byte (vegetation.py VEG_DTYPE)");

	/** Folder holding tree_NN.obj files written by Tools/blender_scripts/trees/make_trees.py (species 14 + NN). Empty = use the procedural stand-ins. */
	PROJECTAEDITOR_API void SetTreeDirectory(const FString& Dir);

	/** Radius of the trunk collision capsule (cm); 0 = not solid (shrubs). */
	PROJECTAEDITOR_API float TrunkRadiusCm(int32 Species);

	/** Short asset-safe name of a species id ("CoconutA", ...). */
	PROJECTAEDITOR_API const TCHAR* SpeciesName(int32 Species);

	/** Appends the mesh of one species variant. Returns the number of triangles added (0 for an unknown id). */
	PROJECTAEDITOR_API int32 BuildSpecies(int32 Species, FProjectATriSoup& Out);

	/** Tapered tube along a path (open ends). Radii per path point. UV.y runs 0..1 along the path. */
	PROJECTAEDITOR_API void AddTube(FProjectATriSoup& Out, TConstArrayView<FVector3f> Path, TConstArrayView<float> Radii, int32 Sides,
		const FLinearColor& Color, const FVector4f& Extra);

	/** Noise-displaced icosphere (Subdiv 0..3), radii per axis, smooth normals. */
	PROJECTAEDITOR_API void AddBlob(FProjectATriSoup& Out, const FVector3f& Center, const FVector3f& Radii, int32 Subdiv, float Bumpiness,
		uint32 Seed, const FLinearColor& Color, const FVector4f& Extra);
}
