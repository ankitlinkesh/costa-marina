#include "ProjectAImportWorldCommandlet.h"

#include "ProjectAGeoCoordinates.h"
#include "ProjectAMeshBuilder.h"
#include "ProjectAVegetation.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Materials/MaterialInstanceConstant.h"
#include "Dom/JsonObject.h"
#include "Editor.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/TargetPoint.h"
#include "Engine/World.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Factories/MaterialFactoryNew.h"
#include "Factories/WorldFactory.h"
#include "FileHelpers.h"
#include "GameFramework/PlayerStart.h"
#include "HAL/FileManager.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Landscape.h"
#include "LocationVolume.h"
#include "Builders/CubeBuilder.h"
#include "LandscapeInfo.h"
#include "LandscapeSubsystem.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpressionConstant.h"
#include "Materials/MaterialExpressionConstant3Vector.h"
#include "Materials/MaterialExpressionVertexColor.h"
#include "Materials/MaterialExpressionCustom.h"
#include "Materials/MaterialExpressionTextureCoordinate.h"
#include "Materials/MaterialExpressionTextureObject.h"
#include "Materials/MaterialExpressionTime.h"
#include "Materials/MaterialExpressionCameraVectorWS.h"
#include "Materials/MaterialExpressionPerInstanceRandom.h"
#include "Materials/MaterialExpressionVertexNormalWS.h"
#include "Materials/MaterialExpressionWorldPosition.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/Texture2D.h"
#include "ProjectAMaterialCode.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "PhysicsEngine/BodySetup.h"
#include "PhysicsEngine/SphylElem.h"
#include "PhysicsEngine/BoxElem.h"
#include "Engine/CollisionProfile.h"
#include "RenderingThread.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "StaticMeshAttributes.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"
#include "UObject/UObjectIterator.h"

DEFINE_LOG_CATEGORY_STATIC(LogProjectAImport, Log, All);

namespace
{
	const TCHAR* GeneratedRoot = TEXT("/Game/Generated");

	TSharedPtr<FJsonObject> LoadJson(const FString& Path)
	{
		FString Text;
		if (!FFileHelper::LoadFileToString(Text, *Path))
		{
			UE_LOG(LogProjectAImport, Error, TEXT("cannot read %s"), *Path);
			return nullptr;
		}
		TSharedPtr<FJsonObject> Obj;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
		if (!FJsonSerializer::Deserialize(Reader, Obj) || !Obj.IsValid())
		{
			UE_LOG(LogProjectAImport, Error, TEXT("invalid JSON in %s: %s"), *Path, *Reader->GetErrorMessage());
			return nullptr;
		}
		return Obj;
	}

	FVector ToVec(const TArray<TSharedPtr<FJsonValue>>& A)
	{
		return FVector(A[0]->AsNumber(), A[1]->AsNumber(), A.Num() > 2 ? A[2]->AsNumber() : 0.0);
	}

	FVector ToVec(const TSharedPtr<FJsonValue>& V) { return ToVec(V->AsArray()); }

	TArray<FVector2D> ToRing(const TArray<TSharedPtr<FJsonValue>>& A)
	{
		TArray<FVector2D> R;
		R.Reserve(A.Num());
		for (const TSharedPtr<FJsonValue>& P : A)
		{
			const TArray<TSharedPtr<FJsonValue>>& XY = P->AsArray();
			R.Add(FVector2D(XY[0]->AsNumber(), XY[1]->AsNumber()));
		}
		return R;
	}

	FString StringField(const TSharedPtr<FJsonObject>& O, const TCHAR* Key)
	{
		FString S;
		O->TryGetStringField(Key, S);
		return S;
	}

	double NumberField(const TSharedPtr<FJsonObject>& O, const TCHAR* Key, double Default)
	{
		double D = Default;
		if (!O->TryGetNumberField(Key, D)) { return Default; }
		return D;
	}

	FLinearColor Srgb(uint8 R, uint8 G, uint8 B) { return FLinearColor::FromSRGBColor(FColor(R, G, B)); }

	/** Deterministic pseudo-random in [0,1) from an OSM id, so colours are stable across rebuilds. */
	double StableUnit(int64 Id, uint32 Salt)
	{
		uint64 X = (uint64)Id * 0x9E3779B97F4A7C15ull + Salt * 0xBF58476D1CE4E5B9ull;
		X ^= X >> 31; X *= 0x94D049BB133111EBull; X ^= X >> 29;
		return (double)(X >> 11) / (double)(1ull << 53);
	}

	FLinearColor RoadColor(const FString& Class, bool bPaved)
	{
		if (!bPaved || Class == TEXT("track")) { return Srgb(128, 104, 78); }
		if (Class == TEXT("path")) { return Srgb(150, 140, 125); }
		if (Class == TEXT("national_highway") || Class == TEXT("state_highway")) { return Srgb(58, 58, 60); }
		if (Class == TEXT("major_local_road") || Class == TEXT("district_road")) { return Srgb(66, 66, 67); }
		return Srgb(78, 77, 76);
	}

	/** Designed areas (zone 0): a vivid South Indian palette of painted houses. Designed, not observed. */
	FLinearColor WallColorDesigned(int64 Id, double X, double Y)
	{
		// Refined palette: each ~40 m block shares a soft theme (so streets read as coherent), with the odd bold accent house.
		struct FTheme { FColor Base, Accent; };
		static const FTheme Themes[] = {
			{ FColor(248, 240, 222), FColor(196, 108, 76) },   // warm white / terracotta
			{ FColor(244, 226, 174), FColor(66, 142, 140) },   // butter / teal
			{ FColor(238, 208, 198), FColor(78, 124, 100) },   // blush / deep green
			{ FColor(208, 222, 198), FColor(232, 170, 54) },   // sage / saffron
			{ FColor(202, 224, 238), FColor(226, 116, 98) },   // sky / coral
			{ FColor(236, 216, 188), FColor(76, 100, 160) },   // sand / indigo
		};
		const int64 Cell = ((int64)FMath::FloorToDouble(X / 4000.0) * 73856093) ^ ((int64)FMath::FloorToDouble(Y / 4000.0) * 19349663);
		const FTheme& T = Themes[(int32)(StableUnit(Cell, 21) * UE_ARRAY_COUNT(Themes))];
		const bool bAccent = StableUnit(Id, 22) < 0.20;
		FLinearColor C = FLinearColor::FromSRGBColor(bAccent ? T.Accent : T.Base);
		return C * (0.93 + 0.14 * (float)StableUnit(Id, 23));
	}

	/** Clay tile colours for gable roofs. */
	FLinearColor TileColorDesigned(int64 Id)
	{
		static const FColor Palette[] = { FColor(170, 82, 56), FColor(150, 66, 48), FColor(186, 100, 66), FColor(160, 90, 62), FColor(132, 70, 54) };
		return FLinearColor::FromSRGBColor(Palette[(int32)(StableUnit(Id, 12) * UE_ARRAY_COUNT(Palette))]);
	}

	/** Concrete flat roofs. */
	FLinearColor FlatRoofColorDesigned(int64 Id)
	{
		const uint8 G = (uint8)(150 + 26 * StableUnit(Id, 13));
		return FLinearColor::FromSRGBColor(FColor(G, G - 3, G - 8));
	}

	FLinearColor WallColor(const TSharedPtr<FJsonObject>& B, int64 Id)
	{
		const FString Tag = StringField(B, TEXT("colour")).ToLower();
		if (Tag == TEXT("white")) { return Srgb(232, 230, 224); }
		if (Tag == TEXT("grey") || Tag == TEXT("gray")) { return Srgb(165, 165, 162); }
		if (Tag == TEXT("yellow")) { return Srgb(226, 200, 120); }
		if (Tag == TEXT("red") || Tag == TEXT("brown")) { return Srgb(165, 90, 70); }
		if (Tag == TEXT("blue")) { return Srgb(150, 180, 205); }
		// Untagged (most of them): a palette of common South Indian facade tones. Procedural, not observed.
		static const FColor Palette[] = {
			FColor(236, 230, 214), FColor(232, 216, 176), FColor(222, 202, 160), FColor(214, 186, 156),
			FColor(196, 208, 214), FColor(226, 224, 220), FColor(218, 196, 192), FColor(206, 214, 190),
		};
		const int32 I = (int32)(StableUnit(Id, 1) * UE_ARRAY_COUNT(Palette));
		return FLinearColor::FromSRGBColor(Palette[I]);
	}

	FLinearColor RoofColor(const TSharedPtr<FJsonObject>& B, int64 Id)
	{
		const FString Shape = StringField(B, TEXT("roof_shape"));
		if ((Shape == TEXT("gabled") || Shape == TEXT("hipped")) && StableUnit(Id, 2) < 0.6) { return Srgb(158, 84, 60); }
		const uint8 G = (uint8)(150 + 30 * StableUnit(Id, 3));
		return Srgb(G, G - 4, G - 10);
	}

	UMaterial* MakeMaterial(const FString& Name, TFunctionRef<void(UMaterial*)> Setup)
	{
		const FString PkgName = FString(GeneratedRoot) / TEXT("Materials") / Name;
		UPackage* Pkg = CreatePackage(*PkgName);
		UMaterialFactoryNew* Factory = NewObject<UMaterialFactoryNew>();
		UMaterial* M = CastChecked<UMaterial>(Factory->FactoryCreateNew(UMaterial::StaticClass(), Pkg, *Name, RF_Public | RF_Standalone, nullptr, GWarn));
		Setup(M);
		M->PreEditChange(nullptr);
		M->PostEditChange();
		FAssetRegistryModule::AssetCreated(M);
		Pkg->MarkPackageDirty();
		return M;
	}

	template <typename T>
	T* AddExpr(UMaterial* M)
	{
		T* E = NewObject<T>(M);
		M->GetExpressionCollection().AddExpression(E);
		return E;
	}

	UMaterial* MakeConstantMaterial(const FString& Name, const FLinearColor& Color, float Roughness)
	{
		return MakeMaterial(Name, [&](UMaterial* M)
		{
			auto* C = AddExpr<UMaterialExpressionConstant3Vector>(M);
			C->Constant = Color;
			auto* R = AddExpr<UMaterialExpressionConstant>(M);
			R->R = Roughness;
			M->GetEditorOnlyData()->BaseColor.Connect(0, C);
			M->GetEditorOnlyData()->Roughness.Connect(0, R);
		});
	}

	UMaterial* MakeVertexColorMaterial(const FString& Name, float Roughness)
	{
		return MakeMaterial(Name, [&](UMaterial* M)
		{
			auto* VC = AddExpr<UMaterialExpressionVertexColor>(M);
			auto* R = AddExpr<UMaterialExpressionConstant>(M);
			R->R = Roughness;
			M->GetEditorOnlyData()->BaseColor.Connect(0, VC);
			M->GetEditorOnlyData()->Roughness.Connect(0, R);
		});
	}

	struct FCustomIn
	{
		const TCHAR* Name;
		UMaterialExpression* Expr;
	};

	/**
	 * Material driven by one Custom HLSL node. Outputs: 0 BaseColor, then Rough (always), then Nrm if bNormal, then Mask if bMasked.
	 * bMasked makes a two-sided masked material for instanced Nanite foliage.
	 */
	UMaterial* MakeCustomMaterial(const FString& Name, const FString& Body, TFunctionRef<TArray<FCustomIn>(UMaterial*)> MakeInputs, bool bNormal,
		bool bMasked = false, bool bEmissive = false)
	{
		return MakeMaterial(Name, [&](UMaterial* M)
		{
			auto* C = AddExpr<UMaterialExpressionCustom>(M);
			C->Code = FString(ProjectAMaterialCode::Helpers) + Body;
			C->OutputType = CMOT_Float3;
			C->Description = Name;
			C->Inputs.Empty();
			for (const FCustomIn& In : MakeInputs(M))
			{
				FCustomInput CI;
				CI.InputName = In.Name;
				CI.Input.Connect(0, In.Expr);
				C->Inputs.Add(CI);
			}
			FCustomOutput Rough;
			Rough.OutputName = TEXT("Rough");
			Rough.OutputType = CMOT_Float1;
			C->AdditionalOutputs.Add(Rough);
			if (bNormal)
			{
				FCustomOutput N;
				N.OutputName = TEXT("Nrm");
				N.OutputType = CMOT_Float3;
				C->AdditionalOutputs.Add(N);
			}
			if (bEmissive)
			{
				FCustomOutput E;
				E.OutputName = TEXT("Emis");
				E.OutputType = CMOT_Float3;
				C->AdditionalOutputs.Add(E);
			}
			if (bMasked)
			{
				FCustomOutput Mask;
				Mask.OutputName = TEXT("Mask");
				Mask.OutputType = CMOT_Float1;
				C->AdditionalOutputs.Add(Mask);
			}
			C->RebuildOutputs();
			M->GetEditorOnlyData()->BaseColor.Connect(0, C);
			M->GetEditorOnlyData()->Roughness.Connect(1, C);
			if (bNormal)
			{
				M->GetEditorOnlyData()->Normal.Connect(2, C);
			}
			const int32 EmisIndex = bNormal ? 3 : 2;
			if (bEmissive)
			{
				M->GetEditorOnlyData()->EmissiveColor.Connect(EmisIndex, C);
			}
			if (bMasked)
			{
				M->GetEditorOnlyData()->OpacityMask.Connect(EmisIndex + (bEmissive ? 1 : 0), C);
				M->BlendMode = BLEND_Masked;
				M->TwoSided = true;
				M->SetUsageByFlag(MATUSAGE_InstancedStaticMeshes, true);
				M->SetUsageByFlag(MATUSAGE_Nanite, true);
			}
		});
	}

	UMaterialExpression* WorldPos(UMaterial* M) { return AddExpr<UMaterialExpressionWorldPosition>(M); }
	UMaterialExpression* NormalWS(UMaterial* M) { return AddExpr<UMaterialExpressionVertexNormalWS>(M); }
	UMaterialExpression* TexCoord(UMaterial* M, int32 Index)
	{
		auto* T = AddExpr<UMaterialExpressionTextureCoordinate>(M);
		T->CoordinateIndex = Index;
		return T;
	}

	/** 8-bit class map, read with Load() in the terrain material (no filtering, no mips, uncompressed). */
	UTexture2D* MakeClassTexture(const FString& PkgDir, const FString& Name, const TArray64<uint8>& Gray, int32 W, int32 H)
	{
		UPackage* Pkg = CreatePackage(*(PkgDir / Name));
		UTexture2D* T = NewObject<UTexture2D>(Pkg, *Name, RF_Public | RF_Standalone);
		T->Source.Init(W, H, 1, 1, TSF_G8, Gray.GetData());
		T->SRGB = false;
		T->CompressionSettings = TC_Grayscale;
		T->CompressionNone = true;
		T->Filter = TF_Nearest;
		T->MipGenSettings = TMGS_NoMipmaps;
		T->NeverStream = true;
		T->LODGroup = TEXTUREGROUP_Pixels2D;
		T->PostEditChange();
		FAssetRegistryModule::AssetCreated(T);
		Pkg->MarkPackageDirty();
		return T;
	}

	enum class EPhotoKind { Color, Normal, Mask };

	/** Photo texture from a JPG on disk (Poly Haven CC0 maps, Data/Source/polyhaven). Normals are GL maps; green is flipped for Unreal. */
	UTexture2D* ImportPhotoTexture(const FString& File, const FString& Name, EPhotoKind Kind)
	{
		TArray<uint8> Bytes;
		IImageWrapperModule& IWM = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
		TSharedPtr<IImageWrapper> W = IWM.CreateImageWrapper(EImageFormat::JPEG);
		TArray64<uint8> Raw;
		if (!FFileHelper::LoadFileToArray(Bytes, *File) || !W->SetCompressed(Bytes.GetData(), Bytes.Num()) || !W->GetRaw(ERGBFormat::BGRA, 8, Raw))
		{
			UE_LOG(LogProjectAImport, Error, TEXT("cannot read photo texture %s (see DATA_SOURCES_AND_LICENSING.md, Poly Haven section)"), *File);
			return nullptr;
		}
		UPackage* Pkg = CreatePackage(*(FString(GeneratedRoot) / TEXT("Textures") / Name));
		UTexture2D* T = NewObject<UTexture2D>(Pkg, *Name, RF_Public | RF_Standalone);
		T->Source.Init(W->GetWidth(), W->GetHeight(), 1, 1, TSF_BGRA8, Raw.GetData());
		T->SRGB = Kind == EPhotoKind::Color;
		T->CompressionSettings = Kind == EPhotoKind::Normal ? TC_Normalmap : Kind == EPhotoKind::Mask ? TC_Masks : TC_Default;
		T->LODGroup = Kind == EPhotoKind::Normal ? TEXTUREGROUP_WorldNormalMap : TEXTUREGROUP_World;
		T->bFlipGreenChannel = Kind == EPhotoKind::Normal;
		T->AddressX = TA_Wrap;
		T->AddressY = TA_Wrap;
		T->PostEditChange();
		FAssetRegistryModule::AssetCreated(T);
		Pkg->MarkPackageDirty();
		return T;
	}

	UMaterialExpression* PhotoObj(UMaterial* M, UTexture2D* T, EMaterialSamplerType Sampler)
	{
		auto* E = AddExpr<UMaterialExpressionTextureObject>(M);
		E->Texture = T;
		E->SamplerType = Sampler;
		return E;
	}

	UStaticMesh* MakeStaticMesh(const FProjectATriSoup& Soup, const FString& PkgDir, const FString& Name, UMaterialInterface* Material,
		bool bNanite)
	{
		const FString PkgName = PkgDir / Name;
		UPackage* Pkg = CreatePackage(*PkgName);
		UStaticMesh* SM = NewObject<UStaticMesh>(Pkg, *Name, RF_Public | RF_Standalone);

		FMeshDescription MD;
		FStaticMeshAttributes Attr(MD);
		Attr.Register();
		TVertexAttributesRef<FVector3f> Pos = Attr.GetVertexPositions();
		TVertexInstanceAttributesRef<FVector3f> Nrm = Attr.GetVertexInstanceNormals();
		TVertexInstanceAttributesRef<FVector4f> Col = Attr.GetVertexInstanceColors();
		TVertexInstanceAttributesRef<FVector2f> UV = Attr.GetVertexInstanceUVs();
		UV.SetNumChannels(3);
		const FPolygonGroupID PG = MD.CreatePolygonGroup();
		Attr.GetPolygonGroupMaterialSlotNames()[PG] = TEXT("Main");

		const int32 N = Soup.Positions.Num();
		MD.ReserveNewVertices(N);
		MD.ReserveNewVertexInstances(N);
		MD.ReserveNewTriangles(N / 3);
		TArray<FVertexInstanceID, TInlineAllocator<3>> Tri;
		for (int32 I = 0; I < N; I += 3)
		{
			Tri.Reset();
			for (int32 K = 0; K < 3; ++K)
			{
				const FVertexID V = MD.CreateVertex();
				Pos[V] = Soup.Positions[I + K];
				const FVertexInstanceID VI = MD.CreateVertexInstance(V);
				Nrm[VI] = Soup.Normals[I + K];
				Col[VI] = FVector4f(Soup.Colors[I + K]);
				UV.Set(VI, 0, Soup.UVs[I + K]);
				const FVector4f& X = Soup.Extras[I + K];
				UV.Set(VI, 1, FVector2f(X.X, X.Y));
				UV.Set(VI, 2, FVector2f(X.Z, X.W));
				Tri.Add(VI);
			}
			MD.CreateTriangle(PG, Tri);
		}

		SM->GetStaticMaterials().Add(FStaticMaterial(Material, TEXT("Main"), TEXT("Main")));
		FStaticMeshSourceModel& Src = SM->AddSourceModel();
		Src.BuildSettings.bRecomputeNormals = false;
		Src.BuildSettings.bRecomputeTangents = true;
		Src.BuildSettings.bGenerateLightmapUVs = false; // Lumen, no baked lighting
		Src.BuildSettings.bRemoveDegenerates = true;
		SM->CreateMeshDescription(0, MoveTemp(MD));
		SM->CommitMeshDescription(0);

		FMeshNaniteSettings Nanite = SM->GetNaniteSettings();
		Nanite.bEnabled = bNanite;
		SM->SetNaniteSettings(Nanite);

		SM->CreateBodySetup();
		SM->GetBodySetup()->CollisionTraceFlag = CTF_UseComplexAsSimple;
		SM->MarkPackageDirty();
		FAssetRegistryModule::AssetCreated(SM);
		return SM;
	}

	AStaticMeshActor* SpawnMeshActor(UWorld* World, UStaticMesh* Mesh, const FVector& Location, const FString& Label, bool bSpatial)
	{
		// No forced object name: World Partition derives each actor's external package from a unique id; the label is for people.
		AStaticMeshActor* A = World->SpawnActor<AStaticMeshActor>(Location, FRotator::ZeroRotator);
		A->GetStaticMeshComponent()->SetStaticMesh(Mesh);
		A->GetStaticMeshComponent()->SetMobility(EComponentMobility::Static);
		A->SetActorLabel(Label);
		A->SetIsSpatiallyLoaded(bSpatial);
		return A;
	}

	struct FChunk
	{
		FProjectATriSoup Roads;
		FProjectATriSoup Buildings;
		FVector Pivot;
		FString Name;
		FProjectATriSoup Water;
		FProjectATriSoup Structures;              // bridge/flyover/viaduct decks, piers, masts, wires: exact collision, not Nanite
		TArray<TArray<FVector>> BuildingHulls;    // per building: footprint at bottom and top (chunk-local cm), simple collision
			TArray<FTransform> Vegetation[ProjectAVegetation::NumSpecies];
		bool HasVegetation() const
		{
			for (const TArray<FTransform>& V : Vegetation) { if (V.Num()) { return true; } }
			return false;
		}
		TMap<uint32, TArray<FTransform>> Kits;    // kit pieces (walls, gates, building parts): key = piece | variant << 16 | solid << 24
	};

	/** One record of Data/Generated/unreal/<world>/kits/<tile>.bin (projecta_geo/kit_placement.py KIT_DTYPE). */
#pragma pack(push, 1)
	struct FKitRecord
	{
		float X, Y, Z, Yaw, ScaleX, ScaleZ;
		uint16 Piece;
		uint8 Variant, Flags;
	};
#pragma pack(pop)
	static_assert(sizeof(FKitRecord) == 28, "must match KIT_DTYPE");

	/** Kit placements of one tile: the piece table and, per building, the footprint edges that parts cover (kits/<tile>.json). */
	struct FKitTile
	{
		TArray<FString> Pieces;
		TMap<FString, TArray<FString>> Variants;          // "CW.Paint" -> colour names, index = variant nibble
		TMap<int64, TMap<int32, TSet<int32>>> Masked;     // osm id -> footprint index -> edge indices (open ring order)
		TSet<int64> Buildings;                            // buildings with parts: no AddBuildingDetail (the kit gives roof and facade)
		bool bLoaded = false;
	};

	/** One record of Data/Generated/unreal/<world>/vegetation/<tile>.bin (projecta_geo/vegetation.py VEG_DTYPE). */
#pragma pack(push, 1)
	struct FVegRecord
	{
		float X, Y, Z, Yaw, Scale;
		uint8 Species, Pad[3];
	};
#pragma pack(pop)
	static_assert(sizeof(FVegRecord) == 24, "must match VEG_DTYPE");

	struct FImporter
	{
		FString WorldId;
		FString WorldDir;
		FProjectAWorldOrigin Origin;
		TSharedPtr<FJsonObject> WorldDoc;
		UWorld* World = nullptr;
		UMaterial* TerrainMat = nullptr;
		bool bAppend = false;   // -Append: add tiles to the map an earlier run made (one editor process per tile keeps memory flat)
		UMaterial* SeaMat = nullptr;
		UMaterial* RoadMat = nullptr;
		UMaterial* BuildingMat = nullptr;
		UMaterial* FoliageMat = nullptr;
			UMaterial* WaterMat = nullptr;
		TArray<UStaticMesh*> VegMeshes;
		double ChunkM = 1000.0;

		FString ContentDir() const { return FString(GeneratedRoot) / TEXT("Worlds") / WorldId; }

		bool LoadWorld()
		{
			WorldDoc = LoadJson(WorldDir / TEXT("world.json"));
			if (!WorldDoc) { return false; }
			const TSharedPtr<FJsonObject> O = WorldDoc->GetObjectField(TEXT("origin"));
			Origin.Name = O->GetStringField(TEXT("name"));
			Origin.EastingM = O->GetNumberField(TEXT("easting_m"));
			Origin.NorthingM = O->GetNumberField(TEXT("northing_m"));
			Origin.HeightDatumM = O->GetNumberField(TEXT("height_datum_m"));
			UE_LOG(LogProjectAImport, Display, TEXT("world %s origin E%.1f N%.1f, %d tiles"), *WorldId, Origin.EastingM, Origin.NorthingM,
				WorldDoc->GetArrayField(TEXT("tiles")).Num());
			return true;
		}

		void CreateMap()
		{
			// Tear down the editor's startup world first, in the same order as UEditorEngine::EditorDestroyWorld.
			{
				FWorldContext& Ctx = GEditor->GetEditorWorldContext();
				if (UWorld* Old = Ctx.World())
				{
					Old->DestroyWorld(true);
					Ctx.SetCurrentWorld(nullptr);
					GWorld = nullptr;
					CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
				}
			}

			const FString MapName = TEXT("L_") + WorldId;
			if (bAppend)
			{
				// Opening the map does not load its World Partition actors, so earlier tiles cost no memory here.
				World = UEditorLoadingAndSavingUtils::LoadMap(ContentDir() / MapName);
				if (!World) { UE_LOG(LogProjectAImport, Fatal, TEXT("append: could not open %s"), *(ContentDir() / MapName)); }
				World->AddToRoot();
				return;
			}
			UPackage* Pkg = CreatePackage(*(ContentDir() / MapName));
			UWorldFactory* Factory = NewObject<UWorldFactory>();
			Factory->WorldType = EWorldType::Editor;
			Factory->bInformEngineOfWorld = true;
			Factory->bCreateWorldPartition = true;
			Factory->bEnableWorldPartitionStreaming = true;
			World = CastChecked<UWorld>(Factory->FactoryCreateNew(UWorld::StaticClass(), Pkg, *MapName, RF_Public | RF_Standalone, nullptr, GWarn));
			FWorldContext& Ctx = GEditor->GetEditorWorldContext();
			Ctx.SetCurrentWorld(World);
			GWorld = World;
			World->AddToRoot();
			World->UpdateWorldComponents(true, true);
			FAssetRegistryModule::AssetCreated(World);
			Pkg->MarkPackageDirty();
		}

		TMap<FString, UTexture2D*> Photo;

		/** Poly Haven maps used by the terrain and road materials. Returns false (and logs) if any is missing. */
		bool LoadPhotoTextures()
		{
			const FString Dir = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("../Data/Source/polyhaven"));
			struct FSet { const TCHAR* Slug; bool bNormal; bool bRough; };
			static const FSet Sets[] = {
				{ TEXT("coast_sand_01"), true, true }, { TEXT("leafy_grass"), true, true },
				{ TEXT("red_laterite_soil_stones"), true, true }, { TEXT("asphalt_04"), true, true }, { TEXT("white_stucco"), true, true },
			};
			bool bOk = true;
			for (const FSet& S : Sets)
			{
				const FString Slug = S.Slug;
				const struct { const TCHAR* Suffix; EPhotoKind Kind; } Maps[] = {
					{ TEXT("diff"), EPhotoKind::Color }, { TEXT("nor_gl"), EPhotoKind::Normal }, { TEXT("rough"), EPhotoKind::Mask } };
				for (const auto& Mp : Maps)
				{
					const FString Key = Slug + TEXT("_") + Mp.Suffix;
					UTexture2D* T = ImportPhotoTexture(Dir / Slug / (Key + TEXT("_2k.jpg")), TEXT("T_") + Key, Mp.Kind);
					bOk &= T != nullptr;
					Photo.Add(Key, T);
				}
			}
			return bOk;
		}

		void CreateMaterials()
		{
			if (bAppend)
			{
				auto Load = [](const TCHAR* N) { return LoadObject<UMaterial>(nullptr, *FString::Printf(TEXT("%s/Materials/%s.%s"), GeneratedRoot, N, N)); };
				RoadMat = Load(TEXT("M_Road")); BuildingMat = Load(TEXT("M_Building")); FoliageMat = Load(TEXT("M_Foliage"));
				WaterMat = Load(TEXT("M_Water")); SeaMat = Load(TEXT("M_Sea"));
				if (!RoadMat || !BuildingMat || !FoliageMat || !WaterMat)
				{
					UE_LOG(LogProjectAImport, Fatal, TEXT("append: materials from the first run are missing"));
				}
				return;
			}
			if (!LoadPhotoTextures())
			{
				UE_LOG(LogProjectAImport, Fatal, TEXT("photo textures missing: download them first (Data/Source/polyhaven, see DATA_SOURCES_AND_LICENSING.md)"));
			}
			RoadMat = MakeCustomMaterial(TEXT("M_Road"), ProjectAMaterialCode::Road, [this](UMaterial* M)
			{
				return TArray<FCustomIn>{ { TEXT("UV0"), TexCoord(M, 0) }, { TEXT("P1"), TexCoord(M, 1) }, { TEXT("P2"), TexCoord(M, 2) }, { TEXT("WP"), WorldPos(M) },
					{ TEXT("AD"), PhotoObj(M, Photo[TEXT("asphalt_04_diff")], SAMPLERTYPE_Color) },
					{ TEXT("AN"), PhotoObj(M, Photo[TEXT("asphalt_04_nor_gl")], SAMPLERTYPE_Normal) },
					{ TEXT("AR"), PhotoObj(M, Photo[TEXT("asphalt_04_rough")], SAMPLERTYPE_Masks) },
					{ TEXT("LD"), PhotoObj(M, Photo[TEXT("red_laterite_soil_stones_diff")], SAMPLERTYPE_Color) } };
			}, true);
			BuildingMat = MakeCustomMaterial(TEXT("M_Building"), ProjectAMaterialCode::Building, [this](UMaterial* M)
			{
				return TArray<FCustomIn>{ { TEXT("UV0"), TexCoord(M, 0) }, { TEXT("WP"), WorldPos(M) }, { TEXT("N"), NormalWS(M) },
					{ TEXT("VC"), AddExpr<UMaterialExpressionVertexColor>(M) }, { TEXT("P1"), TexCoord(M, 1) }, { TEXT("P2"), TexCoord(M, 2) },
					{ TEXT("BD"), PhotoObj(M, Photo[TEXT("white_stucco_diff")], SAMPLERTYPE_Color) },
					{ TEXT("BN"), PhotoObj(M, Photo[TEXT("white_stucco_nor_gl")], SAMPLERTYPE_Normal) },
					{ TEXT("CV"), AddExpr<UMaterialExpressionCameraVectorWS>(M) } };
			}, true, false, true);
			FoliageMat = MakeCustomMaterial(TEXT("M_Foliage"), ProjectAMaterialCode::Foliage, [](UMaterial* M)
			{
				return TArray<FCustomIn>{ { TEXT("VC"), AddExpr<UMaterialExpressionVertexColor>(M) }, { TEXT("UV0"), TexCoord(M, 0) },
					{ TEXT("P1"), TexCoord(M, 1) }, { TEXT("WP"), WorldPos(M) }, { TEXT("N"), NormalWS(M) },
					{ TEXT("R"), AddExpr<UMaterialExpressionPerInstanceRandom>(M) } };
			}, false, true);
			WaterMat = MakeCustomMaterial(TEXT("M_Water"), ProjectAMaterialCode::Water, [](UMaterial* M)
			{
				return TArray<FCustomIn>{ { TEXT("WP"), WorldPos(M) }, { TEXT("T"), AddExpr<UMaterialExpressionTime>(M) },
					{ TEXT("CV"), AddExpr<UMaterialExpressionCameraVectorWS>(M) } };
			}, true, false, true);
			SeaMat = MakeCustomMaterial(TEXT("M_Sea"), ProjectAMaterialCode::Sea, [](UMaterial* M)
			{
				return TArray<FCustomIn>{ { TEXT("WP"), WorldPos(M) }, { TEXT("T"), AddExpr<UMaterialExpressionTime>(M) },
					{ TEXT("CV"), AddExpr<UMaterialExpressionCameraVectorWS>(M) } };
			}, true, false, true);
		}

		/** Terrain material needs the land-cover texture and the lattice placement, so it is made with the terrain. */
		UMaterial* MakeTerrainMaterial(const FVector& Corner, double QuadCm, int32 SizeX, int32 SizeY)
		{
			FString File = WorldDir / TEXT("landcover") / TEXT("landcover_designed.png"); // rice paddies painted into designed land (zones.py)
			if (!FPaths::FileExists(File)) { File = WorldDir / TEXT("landcover") / TEXT("landcover.png"); }
			TArray<uint8> Bytes;
			IImageWrapperModule& IWM = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
			TSharedPtr<IImageWrapper> W = IWM.CreateImageWrapper(EImageFormat::PNG);
			TArray64<uint8> Gray;
			if (!FFileHelper::LoadFileToArray(Bytes, *File) || !W->SetCompressed(Bytes.GetData(), Bytes.Num())
				|| W->GetWidth() != SizeX || W->GetHeight() != SizeY || !W->GetRaw(ERGBFormat::Gray, 8, Gray))
			{
				UE_LOG(LogProjectAImport, Warning, TEXT("no usable land-cover map at %s (expected %dx%d); terrain gets a flat colour. Run `pa.ps1 landcover`."),
					*File, SizeX, SizeY);
				return MakeConstantMaterial(TEXT("M_Terrain"), Srgb(118, 112, 80), 0.92f);
			}
			UTexture2D* Lc = MakeClassTexture(ContentDir(), TEXT("T_Landcover"), Gray, SizeX, SizeY);
			FString Body = ProjectAMaterialCode::Terrain;
			Body.ReplaceInline(TEXT("{CX}"), *FString::Printf(TEXT("%.3f"), Corner.X));
			Body.ReplaceInline(TEXT("{CY}"), *FString::Printf(TEXT("%.3f"), Corner.Y));
			Body.ReplaceInline(TEXT("{Q}"), *FString::Printf(TEXT("%.9f"), QuadCm));
			Body.ReplaceInline(TEXT("{W}"), *FString::FromInt(SizeX));
			Body.ReplaceInline(TEXT("{H}"), *FString::FromInt(SizeY));
			UE_LOG(LogProjectAImport, Display, TEXT("land-cover texture %dx%d"), SizeX, SizeY);
			return MakeCustomMaterial(TEXT("M_Terrain"), Body, [this, Lc](UMaterial* M)
			{
				auto* TO = AddExpr<UMaterialExpressionTextureObject>(M);
				TO->Texture = Lc;
				TO->SamplerType = SAMPLERTYPE_LinearGrayscale;
				auto Tx = [&](const TCHAR* Key, EMaterialSamplerType S) { return PhotoObj(M, Photo[Key], S); };
				return TArray<FCustomIn>{ { TEXT("WP"), WorldPos(M) }, { TEXT("N"), NormalWS(M) }, { TEXT("LC"), TO },
					{ TEXT("SD"), Tx(TEXT("coast_sand_01_diff"), SAMPLERTYPE_Color) }, { TEXT("SN"), Tx(TEXT("coast_sand_01_nor_gl"), SAMPLERTYPE_Normal) },
					{ TEXT("SR"), Tx(TEXT("coast_sand_01_rough"), SAMPLERTYPE_Masks) },
					{ TEXT("GD"), Tx(TEXT("leafy_grass_diff"), SAMPLERTYPE_Color) }, { TEXT("GN"), Tx(TEXT("leafy_grass_nor_gl"), SAMPLERTYPE_Normal) },
					{ TEXT("GR"), Tx(TEXT("leafy_grass_rough"), SAMPLERTYPE_Masks) },
					{ TEXT("LD"), Tx(TEXT("red_laterite_soil_stones_diff"), SAMPLERTYPE_Color) },
					{ TEXT("LN"), Tx(TEXT("red_laterite_soil_stones_nor_gl"), SAMPLERTYPE_Normal) },
					{ TEXT("LR"), Tx(TEXT("red_laterite_soil_stones_rough"), SAMPLERTYPE_Masks) } };
			}, true);
		}

		FBox WorldBoundsCm() const
		{
			FBox B(ForceInit);
			for (const TSharedPtr<FJsonValue>& T : WorldDoc->GetArrayField(TEXT("tiles")))
			{
				const TArray<TSharedPtr<FJsonValue>>& BB = T->AsObject()->GetArrayField(TEXT("bounds_unreal_cm"));
				B += FVector(BB[0]->AsNumber(), BB[1]->AsNumber(), 0);
				B += FVector(BB[2]->AsNumber(), BB[3]->AsNumber(), 0);
			}
			return B;
		}

		void CreateEnvironment()
		{
			// Golden-hour start (see Documentation/ART_DIRECTION.md): low sun rising over the Bay of Bengal, light travelling west.
			ADirectionalLight* Sun = World->SpawnActor<ADirectionalLight>(FVector(0, 0, 100000), FRotator(-6.0, 180.0 + 12.0, 0));
			Sun->SetActorLabel(TEXT("Sun"));
			// The DirectionalLight actor's root carries a built-in -46 degree pitch that SpawnActor adds to, so the sun sat near 52 degrees
			// elevation instead of 6. Set the world rotation explicitly: 8 degrees above the horizon, rising over the Bay of Bengal.
			Sun->SetActorRotation(FRotator(-17.0, 180.0 + 12.0, 0));   // 17 degrees: still warm and long-shadowed, but lit grass reads green, not straw-gold
			UDirectionalLightComponent* SunC = CastChecked<UDirectionalLightComponent>(Sun->GetLightComponent());
			SunC->SetMobility(EComponentMobility::Movable);
			SunC->SetAtmosphereSunLight(true);
			SunC->SetIntensity(10.f);
			SunC->SetUseTemperature(true);
			SunC->SetTemperature(5000.f);  // warm low sun (the atmosphere reddens it further)

			AActor* Sky = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity);
			USkyAtmosphereComponent* Atmo = NewObject<USkyAtmosphereComponent>(Sky, TEXT("SkyAtmosphere"));
			Sky->SetRootComponent(Atmo);
			Atmo->RegisterComponent();
			Sky->AddInstanceComponent(Atmo);
			UVolumetricCloudComponent* Cloud = NewObject<UVolumetricCloudComponent>(Sky, TEXT("VolumetricCloud"));
			Cloud->SetupAttachment(Atmo);
			Cloud->RegisterComponent();
			Sky->AddInstanceComponent(Cloud);
			Sky->SetActorLabel(TEXT("SkyAtmosphere"));
			Atmo->SetMieScatteringScale(0.004f);   // default clear-air haze: more hides the blue sky (measured against a real low-sun sky)
			Atmo->SetMieAnisotropy(0.85f);         // strong forward glow around the sun

			ASkyLight* SkyLight = World->SpawnActor<ASkyLight>(FVector(0, 0, 50000), FRotator::ZeroRotator);
			SkyLight->SetActorLabel(TEXT("SkyLight"));
			USkyLightComponent* SL = SkyLight->GetLightComponent();
			SL->SetMobility(EComponentMobility::Movable);
			SL->bRealTimeCapture = true;

			AExponentialHeightFog* Fog = World->SpawnActor<AExponentialHeightFog>(FVector(0, 0, 0), FRotator::ZeroRotator);
			Fog->SetActorLabel(TEXT("HeightFog"));
			UExponentialHeightFogComponent* FogC = Fog->GetComponent();
			// Light coastal haze; the sky atmosphere already provides aerial perspective.
			FogC->SetFogDensity(0.0035f);
			FogC->SetFogInscatteringColor(FLinearColor(0.30f, 0.34f, 0.40f));
			FogC->SetDirectionalInscatteringColor(FLinearColor(0.55f, 0.36f, 0.18f));  // golden glow towards the sun
			FogC->SetDirectionalInscatteringExponent(6.f);
			FogC->SetFogHeightFalloff(0.2f);
			FogC->SetVolumetricFog(true);
			FogC->SetVolumetricFogScatteringDistribution(0.6f);

			APostProcessVolume* PP = World->SpawnActor<APostProcessVolume>(FVector::ZeroVector, FRotator::ZeroRotator);
			PP->SetActorLabel(TEXT("PostProcess"));
			PP->bUnbound = true;
			FPostProcessSettings& S = PP->Settings;
			S.bOverride_BloomIntensity = true;        S.BloomIntensity = 0.8f;
			S.bOverride_VignetteIntensity = true;     S.VignetteIntensity = 0.3f;
			S.bOverride_WhiteTemp = true;             S.WhiteTemp = 6800.f;     // above 6500 K warms the image (7200 K plus the grade was too orange)
			S.bOverride_ColorSaturation = true;       S.ColorSaturation = FVector4(1.08, 1.06, 1.0, 1.0);
			S.bOverride_ColorContrast = true;         S.ColorContrast = FVector4(1.06, 1.06, 1.06, 1.0);
			S.bOverride_AutoExposureBias = true;      S.AutoExposureBias = -0.3f;
			S.bOverride_SceneFringeIntensity = true;  S.SceneFringeIntensity = 0.15f;
			S.bOverride_FilmGrainIntensity = true;    S.FilmGrainIntensity = 0.05f;
			// Grade towards the GTA VI / Horizon look (research: coherent light and a strong grade matter more than texture detail):
			// warm highlights, slightly cool shadows, local exposure so shaded streets keep detail under a bright tropical sky,
			// and higher Lumen gather and reflection quality (they use the hardware ray tracing enabled in DefaultEngine.ini).
			// (highlights kept nearly neutral: with the 7200 K white balance and the low sun, a stronger warm gain turned the roads orange)
			S.bOverride_ColorGainHighlights = true;   S.ColorGainHighlights = FVector4(1.01, 1.0, 0.98, 1.0);
			S.bOverride_ColorGainShadows = true;      S.ColorGainShadows = FVector4(0.97, 0.99, 1.03, 1.0);
			S.bOverride_ColorContrastShadows = true;  S.ColorContrastShadows = FVector4(1.04, 1.04, 1.04, 1.0);
			S.bOverride_LocalExposureHighlightContrastScale = true; S.LocalExposureHighlightContrastScale = 0.75f;
			S.bOverride_LocalExposureShadowContrastScale = true;    S.LocalExposureShadowContrastScale = 0.8f;
			S.bOverride_LumenFinalGatherQuality = true;  S.LumenFinalGatherQuality = 1.5f;
			S.bOverride_LumenReflectionQuality = true;   S.LumenReflectionQuality = 1.5f;
			S.bOverride_LumenSceneLightingQuality = true; S.LumenSceneLightingQuality = 1.5f;

			for (AActor* A : TArray<AActor*>{ Sun, Sky, SkyLight, Fog, PP })
			{
				if (A->CanChangeIsSpatiallyLoadedFlag())
				{
					A->SetIsSpatiallyLoaded(false);
				}
				A->SetFolderPath(TEXT("Environment"));
			}

			// Sea: one plane at mean sea level covering the world plus a margin. The DEM sea floor is a flat -5 m placeholder.
			const FBox B = WorldBoundsCm().ExpandBy(FVector(3000000, 3000000, 0));
			UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
			AStaticMeshActor* Sea = SpawnMeshActor(World, Plane, FVector(B.GetCenter().X, B.GetCenter().Y, 0.0), TEXT("Sea"), false);
			Sea->SetActorScale3D(FVector(B.GetSize().X / 100.0, B.GetSize().Y / 100.0, 1.0));
			Sea->GetStaticMeshComponent()->SetMaterial(0, SeaMat);
			Sea->GetStaticMeshComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			// One 100 km quad has a useless distance field; Lumen reflections from the water then hit the sea itself
			// and leave a dark screen-sized patch. Keep it out of distance-field and indirect lighting.
			Sea->GetStaticMeshComponent()->bAffectDistanceFieldLighting = false;
			Sea->GetStaticMeshComponent()->SetAffectDynamicIndirectLighting(false);
			Sea->GetStaticMeshComponent()->SetCastShadow(false);
			Sea->SetFolderPath(TEXT("Environment"));
		}

		bool CreateTerrain()
		{
			const TSharedPtr<FJsonObject> HM = LoadJson(WorldDir / TEXT("heightmaps") / TEXT("heightmaps.json"));
			if (!HM) { return false; }
			const int32 Px = (int32)HM->GetNumberField(TEXT("pixels_per_tile"));
			const double QuadCm = HM->GetNumberField(TEXT("unreal_scale_xy_cm_per_quad"));
			const double ZScale = HM->GetNumberField(TEXT("z_scale_percent"));
			const int32 Q = Px - 1;
			const TArray<TSharedPtr<FJsonValue>>& Tiles = HM->GetArrayField(TEXT("tiles"));
			int32 NX = 0, NY = 0;
			for (const TSharedPtr<FJsonValue>& T : Tiles)
			{
				NX = FMath::Max(NX, (int32)T->AsObject()->GetNumberField(TEXT("x")) + 1);
				NY = FMath::Max(NY, (int32)T->AsObject()->GetNumberField(TEXT("y")) + 1);
			}
			const int32 SizeX = NX * Q + 1, SizeY = NY * Q + 1;
			const int32 QuadsPerSection = 63, SectionsPerComponent = 2;
			if (Q % (QuadsPerSection * SectionsPerComponent) != 0)
			{
				UE_LOG(LogProjectAImport, Error, TEXT("tile size %d quads is not a multiple of the component size"), Q);
				return false;
			}
			TArray<uint16> Heights;
			Heights.Init(32768 - 5 * 128, SizeX * SizeY); // fill (never visible: every tile covers its block)

			IImageWrapperModule& IWM = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper"));
			FVector Corner(TNumericLimits<double>::Max(), TNumericLimits<double>::Max(), 0);
			for (const TSharedPtr<FJsonValue>& TV : Tiles)
			{
				const TSharedPtr<FJsonObject> T = TV->AsObject();
				const int32 TX = (int32)T->GetNumberField(TEXT("x")), TY = (int32)T->GetNumberField(TEXT("y"));
				const FVector Loc = ToVec(T->GetArrayField(TEXT("unreal_location_cm")));
				Corner.X = FMath::Min(Corner.X, Loc.X - TX * Q * QuadCm);
				Corner.Y = FMath::Min(Corner.Y, Loc.Y - TY * Q * QuadCm);

				TArray<uint8> Bytes;
				const FString File = WorldDir / TEXT("heightmaps") / T->GetStringField(TEXT("file"));
				TSharedPtr<IImageWrapper> W = IWM.CreateImageWrapper(EImageFormat::PNG);
				TArray64<uint8> Raw;
				if (!FFileHelper::LoadFileToArray(Bytes, *File) || !W->SetCompressed(Bytes.GetData(), Bytes.Num())
					|| W->GetWidth() != Px || W->GetHeight() != Px || !W->GetRaw(ERGBFormat::Gray, 16, Raw))
				{
					UE_LOG(LogProjectAImport, Error, TEXT("cannot decode %s as %dx%d 16-bit grey"), *File, Px, Px);
					return false;
				}
				const uint16* Src = reinterpret_cast<const uint16*>(Raw.GetData());
				uint16 Lo = MAX_uint16, Hi = 0;
				for (int32 R = 0; R < Px; ++R)
				{
					for (int32 C = 0; C < Px; ++C)
					{
						const uint16 V = Src[R * Px + C];
						Lo = FMath::Min(Lo, V);
						Hi = FMath::Max(Hi, V);
						Heights[(TY * Q + R) * SizeX + (TX * Q + C)] = V;
					}
				}
				// Check decoding (byte order, scaling) against the pipeline's recorded range.
				const double LoM = (Lo - 32768.0) * ZScale / 128.0 / 100.0, HiM = (Hi - 32768.0) * ZScale / 128.0 / 100.0;
				const double ExpLo = T->GetNumberField(TEXT("min_m")), ExpHi = T->GetNumberField(TEXT("max_m"));
				if (FMath::Abs(LoM - ExpLo) > 0.05 || FMath::Abs(HiM - ExpHi) > 0.05)
				{
					UE_LOG(LogProjectAImport, Error, TEXT("%s height range %.2f..%.2f m, expected %.2f..%.2f m"), *File, LoM, HiM, ExpLo, ExpHi);
					return false;
				}
			}

			ALandscape* Land = World->SpawnActor<ALandscape>(FVector(Corner.X, Corner.Y, 0.0), FRotator::ZeroRotator);
			Land->SetActorRelativeScale3D(FVector(QuadCm, QuadCm, ZScale));
			TerrainMat = MakeTerrainMaterial(Corner, QuadCm, SizeX, SizeY);
			Land->LandscapeMaterial = TerrainMat;
			Land->SetActorLabel(TEXT("Terrain"));
			TMap<FGuid, TArray<uint16>> HeightData;
			HeightData.Add(FGuid(), MoveTemp(Heights));
			TMap<FGuid, TArray<FLandscapeImportLayerInfo>> Layers;
			Layers.Add(FGuid(), TArray<FLandscapeImportLayerInfo>());
			Land->Import(FGuid::NewGuid(), 0, 0, SizeX - 1, SizeY - 1, SectionsPerComponent, QuadsPerSection, HeightData, TEXT(""), Layers,
				ELandscapeImportAlphamapType::Additive, TArrayView<const FLandscapeLayer>());
			FlushRenderingCommands();
			ULandscapeInfo* Info = Land->GetLandscapeInfo();
			check(Info);
			Info->UpdateLayerInfoMap(Land);
			// Streaming proxies of 4x4 components (504 quads = 5 km).
			World->GetSubsystem<ULandscapeSubsystem>()->ChangeGridSize(Info, 4);
			FlushRenderingCommands();
			UE_LOG(LogProjectAImport, Display, TEXT("terrain %dx%d vertices, %.1f cm/quad, corner (%.0f, %.0f)"), SizeX, SizeY, QuadCm, Corner.X, Corner.Y);
			return true;
		}

		static bool IsSolidProp(int32 S) { return (S >= 34 && S <= 41) || S == 44 || S == 45 || (S >= 46 && S <= 50); }

		/** Procedural tree and shrub meshes (ProjectAVegetation.cpp), one per species id. */
		void CreateVegetationMeshes()
		{
			const FString Dir = ContentDir() / TEXT("Vegetation");
			int32 NScanned = 0;
			for (int32 S = 0; S < ProjectAVegetation::NumSpecies; ++S)
			{
				// Scanned species (Poly Haven CC0 trees, imported by Game/Scripts/setup_foliage.ps1) replace the procedural mesh when present.
				// file names follow the Python species names: TreeRainTree -> rain_tree, Shrub -> shrub
				FString Base = ProjectAVegetation::SpeciesName(S);
				if (Base.StartsWith(TEXT("Tree")) && Base.Len() > 4 && FChar::IsUpper(Base[4])) { Base.RightChopInline(4); }
				FString Snake;
				for (int32 Ci = 0; Ci < Base.Len(); ++Ci)
				{
					if (Ci > 0 && FChar::IsUpper(Base[Ci])) { Snake.AppendChar(TEXT('_')); }
					Snake.AppendChar(FChar::ToLower(Base[Ci]));
				}
				const FString ScanName = FString(TEXT("SM_Scan_")) + Snake;
				if (UStaticMesh* Scan = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Foliage/Scanned/%s.%s"), *ScanName, *ScanName), nullptr, LOAD_NoWarn | LOAD_Quiet))
				{
					// trunk collision is applied when the scans are imported (setup_foliage.py); loading and re-saving 30 full scans here ran
					// the importer past 100 GB, so they are used as they are
					VegMeshes.Add(Scan);
					++NScanned;
					UE_LOG(LogProjectAImport, Display, TEXT("vegetation mesh %s: scanned (%s)"), ProjectAVegetation::SpeciesName(S), *ScanName);
					continue;
				}
				if (bAppend)
				{
					const FString Name = FString(TEXT("SM_")) + ProjectAVegetation::SpeciesName(S);
					UStaticMesh* Old = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s/%s.%s"), *(ContentDir() / TEXT("Vegetation")), *Name, *Name));
					if (Old)
					{
						VegMeshes.Add(Old);
						continue;
					}
					// a species added since the first run (e.g. trees v2): build it now instead of failing the append
					UE_LOG(LogProjectAImport, Display, TEXT("append: %s is new, building it"), *Name);
				}
				FProjectATriSoup Soup;
				const int32 Tris = ProjectAVegetation::BuildSpecies(S, Soup);
				UStaticMesh* SM = MakeStaticMesh(Soup, Dir, FString(TEXT("SM_")) + ProjectAVegetation::SpeciesName(S), FoliageMat, true);
				FMeshNaniteSettings Nanite = SM->GetNaniteSettings();
				Nanite.ShapePreservation = ENaniteShapePreservation::PreserveArea; // keep thin foliage from vanishing at distance
				SM->SetNaniteSettings(Nanite);
				// Collision: one capsule around the lower trunk (what a car or person hits); canopy and shrubs are not solid.
				UBodySetup* Body = SM->GetBodySetup();
				Body->AggGeom.SphylElems.Reset();
				Body->CollisionTraceFlag = CTF_UseSimpleAsComplex;
				const float TrunkR = ProjectAVegetation::TrunkRadiusCm(S);
				if (TrunkR > 0.f)
				{
					FKSphylElem Cap(TrunkR, 400.f);
					Cap.Center = FVector(0, 0, 200.0 + TrunkR);
					Body->AggGeom.SphylElems.Add(Cap);
				}
				// Vehicles, bus shelter, hoarding and train cars are solid boxes; the platform is solid up to its deck. Wire spans and the metro hall are not.
				if (IsSolidProp(S) && Soup.Positions.Num() > 0)
				{
					FBox3f B(ForceInit);
					for (const FVector3f& P : Soup.Positions) { B += P; }
					if (S == 50) { B.Max.Z = 86.f; }
					FKBoxElem Box(B.GetSize().X, B.GetSize().Y, B.GetSize().Z);
					Box.Center = FVector(B.GetCenter());
					Body->AggGeom.BoxElems.Add(Box);
				}
				VegMeshes.Add(SM);
				UE_LOG(LogProjectAImport, Display, TEXT("vegetation mesh %s: %d triangles"), ProjectAVegetation::SpeciesName(S), Tris);
			}
			TArray<UStaticMesh*> ToBuild;   // the scanned meshes are already built (Nanite) by setup_foliage
			for (UStaticMesh* M : VegMeshes) { if (!M->GetName().StartsWith(TEXT("SM_Scan_"))) { ToBuild.Add(M); } }
			UStaticMesh::BatchBuild(ToBuild);
			UE_LOG(LogProjectAImport, Display, TEXT("vegetation: %d scanned species, %d procedural (process %.1f GB committed)"), NScanned, ToBuild.Num(),
				FPlatformMemory::GetStats().UsedVirtual / 1073741824.0);
		}

		/** Reads the tile's vegetation records into chunk instance lists. Returns the number of instances, -1 on error. */
		int64 LoadVegetation(const FString& TileId, TMap<FIntPoint, FChunk>& Chunks)
		{
			const FString File = WorldDir / TEXT("vegetation") / (TileId + TEXT(".bin"));
			TArray64<uint8> Bytes;
			if (!FFileHelper::LoadFileToArray(Bytes, *File))
			{
				UE_LOG(LogProjectAImport, Warning, TEXT("no vegetation file %s (run `pa.ps1 vegetation`)"), *File);
				return 0;
			}
			if (Bytes.Num() % sizeof(FVegRecord) != 0)
			{
				UE_LOG(LogProjectAImport, Error, TEXT("%s: size %lld is not a multiple of %d"), *File, Bytes.Num(), (int32)sizeof(FVegRecord));
				return -1;
			}
			const int64 N = Bytes.Num() / sizeof(FVegRecord);
			const FVegRecord* Recs = reinterpret_cast<const FVegRecord*>(Bytes.GetData());
			for (int64 I = 0; I < N; ++I)
			{
				const FVegRecord& R = Recs[I];
				if (R.Species >= ProjectAVegetation::NumSpecies) { continue; }
				FChunk& C = ChunkFor(Chunks, R.X, R.Y);
				C.Vegetation[R.Species].Emplace(FRotator(0.0, R.Yaw, 0.0), FVector(R.X, R.Y, R.Z), FVector(R.Scale));
			}
			return N;
		}

		void SpawnVegetation(const FChunk& C, const FString& Folder)
		{
			AActor* A = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform(C.Pivot));
			USceneComponent* Root = NewObject<USceneComponent>(A, TEXT("Root"));
			Root->SetMobility(EComponentMobility::Static);
			A->SetRootComponent(Root);
			Root->RegisterComponent();
			A->AddInstanceComponent(Root);
			A->SetActorLocation(C.Pivot);
			for (int32 S = 0; S < ProjectAVegetation::NumSpecies; ++S)
			{
				if (C.Vegetation[S].IsEmpty()) { continue; }
				UInstancedStaticMeshComponent* ISM = NewObject<UInstancedStaticMeshComponent>(A, *FString::Printf(TEXT("ISM_%s"), ProjectAVegetation::SpeciesName(S)));
				ISM->SetupAttachment(Root);
				ISM->SetMobility(EComponentMobility::Static);
				ISM->SetStaticMesh(VegMeshes[S]);
				const bool bSolid = ProjectAVegetation::TrunkRadiusCm(S) > 0.f || IsSolidProp(S) || VegMeshes[S]->GetName().StartsWith(TEXT("SM_Scan_"));
				ISM->SetCollisionProfileName(bSolid ? UCollisionProfile::BlockAll_ProfileName : UCollisionProfile::NoCollision_ProfileName);
				ISM->InstancingRandomSeed = (int32)(GetTypeHash(C.Name) % 100000) * 8 + S + 1;
				if ((ProjectAVegetation::TrunkRadiusCm(S) <= 0.f || (S >= 10 && S < 14)) && S < 46)   // trees and rail scenery are never culled by distance
				{
					ISM->SetCullDistances(0, S >= 10 ? 90000 : 60000); // shrubs 600 m, street props 900 m
				}
				ISM->RegisterComponent();
				A->AddInstanceComponent(ISM);
				ISM->AddInstances(C.Vegetation[S], false, true, false);
			}
			A->SetActorLabel(TEXT("Vegetation_") + C.Name);
			A->SetIsSpatiallyLoaded(true);
			A->SetFolderPath(*Folder);
		}

		// ---- Kits: compound walls and Chennai building parts (Game/Art, imported by Game/Scripts/import_kits.ps1) ----------------------
		TMap<FString, UStaticMesh*> KitMeshes;
		TMap<FString, UMaterialInterface*> KitMaterials;

		UStaticMesh* KitMesh(const FString& Name)
		{
			if (UStaticMesh** Found = KitMeshes.Find(Name)) { return *Found; }
			const FString Dir = Name.StartsWith(TEXT("SM_CW_")) ? TEXT("/Game/Art/CompoundWalls/Meshes") : TEXT("/Game/Art/BuildingParts/Meshes");
			UStaticMesh* SM = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s/%s.%s"), *Dir, *Name, *Name));
			if (!SM) { UE_LOG(LogProjectAImport, Warning, TEXT("kit mesh %s missing (run Game/Scripts/import_kits.ps1)"), *Name); }
			KitMeshes.Add(Name, SM);
			return SM;
		}

		UMaterialInterface* KitMaterial(const FString& Kit, const FString& Name)
		{
			if (UMaterialInterface** Found = KitMaterials.Find(Name)) { return *Found; }
			const FString Dir = Kit == TEXT("CW") ? TEXT("/Game/Art/CompoundWalls/Materials") : TEXT("/Game/Art/BuildingParts/Materials");
			UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *FString::Printf(TEXT("%s/%s.%s"), *Dir, *Name, *Name));
			KitMaterials.Add(Name, M);
			return M;
		}

		/** Reads kits/<tile>.json: piece table, colour variants and the facade edges covered by parts. Missing file = no kits. */
		void LoadKitTile(const FString& TileId, FKitTile& K)
		{
			const FString File = WorldDir / TEXT("kits") / (TileId + TEXT(".json"));
			if (!IFileManager::Get().FileExists(*File))
			{
				UE_LOG(LogProjectAImport, Warning, TEXT("no kit placements %s (run `pa.ps1 kits`)"), *File);
				return;
			}
			const TSharedPtr<FJsonObject> Doc = LoadJson(File);
			if (!Doc) { return; }
			for (const TSharedPtr<FJsonValue>& V : Doc->GetArrayField(TEXT("pieces"))) { K.Pieces.Add(V->AsString()); }
			for (const TPair<FString, TSharedPtr<FJsonValue>>& KitKV : Doc->GetObjectField(TEXT("variants"))->Values)
			{
				for (const TPair<FString, TSharedPtr<FJsonValue>>& SlotKV : KitKV.Value->AsObject()->Values)
				{
					TArray<FString>& L = K.Variants.Add(KitKV.Key + TEXT(".") + SlotKV.Key);
					for (const TSharedPtr<FJsonValue>& N : SlotKV.Value->AsArray()) { L.Add(N->AsString()); }
				}
			}
			for (const TSharedPtr<FJsonValue>& BV : Doc->GetArrayField(TEXT("buildings")))
			{
				const TSharedPtr<FJsonObject> B = BV->AsObject();
				const int64 Id = (int64)B->GetNumberField(TEXT("osm_id"));
				K.Buildings.Add(Id);
				TMap<int32, TSet<int32>>& PerFp = K.Masked.Add(Id);
				for (const TPair<FString, TSharedPtr<FJsonValue>>& FpKV : B->GetObjectField(TEXT("masked"))->Values)
				{
					TSet<int32>& Edges = PerFp.Add(FCString::Atoi(*FpKV.Key));
					for (const TSharedPtr<FJsonValue>& E : FpKV.Value->AsArray()) { Edges.Add((int32)E->AsNumber()); }
				}
			}
			K.bLoaded = true;
		}

		/**
		 * Marks the outer-wall triangles of the masked edges so the Building material skips its painted windows, shopfronts and signboard
		 * there (the kit's windows and shops stand in front). AddWalls emits two triangles per outer edge, in ring order after OpenRing,
		 * skipping edges shorter than 1 cm, before any hole walls; the flag is Extra.Z (material P2.x) = kind 0 + 0.25.
		 */
		static void MarkKitEdges(FProjectATriSoup& Soup, int32 FirstVertex, const TArray<FVector2D>& OuterIn, const TSet<int32>& Edges)
		{
			TArray<FVector2D> R = OuterIn;
			if (R.Num() > 1 && R[0].Equals(R.Last(), 0.01)) { R.Pop(); }
			for (int32 I = R.Num() - 1; I > 0; --I) { if (R[I].Equals(R[I - 1], 0.01)) { R.RemoveAt(I); } }
			int32 Tri = FirstVertex / 3;
			for (int32 I = 0; I < R.Num(); ++I)
			{
				if (FVector2D::Distance(R[I], R[(I + 1) % R.Num()]) < 1.0) { continue; }
				if (Edges.Contains(I))
				{
					for (int32 V = Tri * 3; V < Tri * 3 + 6 && V < Soup.Extras.Num(); ++V) { Soup.Extras[V].Z = 0.25f; }
				}
				Tri += 2;
			}
		}

		/** Reads the tile's kit records into chunk instance lists. Returns the number of instances. */
		int64 LoadKits(const FString& TileId, const FKitTile& K, TMap<FIntPoint, FChunk>& Chunks)
		{
			if (!K.bLoaded) { return 0; }
			const FString File = WorldDir / TEXT("kits") / (TileId + TEXT(".bin"));
			TArray64<uint8> Bytes;
			if (!FFileHelper::LoadFileToArray(Bytes, *File) || Bytes.Num() % sizeof(FKitRecord) != 0)
			{
				UE_LOG(LogProjectAImport, Error, TEXT("%s: missing or not a multiple of %d bytes"), *File, (int32)sizeof(FKitRecord));
				return 0;
			}
			const int64 N = Bytes.Num() / sizeof(FKitRecord);
			const FKitRecord* Recs = reinterpret_cast<const FKitRecord*>(Bytes.GetData());
			for (int64 I = 0; I < N; ++I)
			{
				const FKitRecord& R = Recs[I];
				if (R.Piece >= K.Pieces.Num()) { continue; }
				FChunk& C = ChunkFor(Chunks, R.X, R.Y);
				const uint32 Key = (uint32)R.Piece | ((uint32)R.Variant << 16) | ((uint32)(R.Flags & 1) << 24);
				C.Kits.FindOrAdd(Key).Emplace(FRotator(0.0, R.Yaw, 0.0), FVector(R.X - C.Pivot.X, R.Y - C.Pivot.Y, R.Z - C.Pivot.Z),
					FVector(R.ScaleX, 1.0, R.ScaleZ));
			}
			return N;
		}

		/** Cull distance (cm) by size class, from INTEGRATION_NOTE (building parts): small 60 m, medium 120 m, large 250 m, walls 400 m. */
		static int32 KitCullCm(const FString& Name)
		{
			static const TCHAR* Small[] = { TEXT("Drainpipe"), TEXT("MeterCluster"), TEXT("MeterBox"), TEXT("NumberPlaque"), TEXT("TubeLight"),
				TEXT("Wall_Dish"), TEXT("Kolam"), TEXT("Ventilator"), TEXT("Louvre") };
			for (const TCHAR* S : Small) { if (Name.Contains(S)) { return 6000; } }
			if (Name.Contains(TEXT("Window")) || Name.Contains(TEXT("_AC_")) || Name.Contains(TEXT("Sign_")) || Name.Contains(TEXT("Entrance"))
				|| Name.Contains(TEXT("Clothesline")) || Name.Contains(TEXT("DishCluster"))) { return 12000; }
			if (Name.StartsWith(TEXT("SM_CW_"))) { return 40000; }
			return 25000;   // shopfronts, balconies, parapets, tanks, mumty
		}

		/** One actor per chunk with one HISM per (piece, colour variant, solid). Paint/Metal/Shutter slots take the variant's instance. */
		void SpawnKits(const FChunk& C, const FKitTile& K, const FString& Folder)
		{
			AActor* A = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform(C.Pivot));
			USceneComponent* Root = NewObject<USceneComponent>(A, TEXT("Root"));
			Root->SetMobility(EComponentMobility::Static);
			A->SetRootComponent(Root);
			Root->RegisterComponent();
			A->AddInstanceComponent(Root);
			A->SetActorLocation(C.Pivot);
			TArray<uint32> Keys;
			C.Kits.GetKeys(Keys);
			Keys.Sort();
			for (const uint32 Key : Keys)
			{
				const FString& Name = K.Pieces[Key & 0xFFFF];
				UStaticMesh* SM = KitMesh(Name);
				if (!SM) { continue; }
				const uint8 Variant = (Key >> 16) & 0xFF;
				const bool bSolid = (Key >> 24) & 1;
				UHierarchicalInstancedStaticMeshComponent* H = NewObject<UHierarchicalInstancedStaticMeshComponent>(A,
					*FString::Printf(TEXT("HISM_%s_%02x%s"), *Name.RightChop(3), Variant, bSolid ? TEXT("") : TEXT("_nc")));
				H->SetupAttachment(Root);
				H->SetMobility(EComponentMobility::Static);
				H->SetStaticMesh(SM);
				// colour variant: the default instance on each slot is MI_<kit>_<Slot>_<name>; swap Paint / Metal / Shutter by the variant nibbles
				const FString Kit = Name.Mid(3, 2);
				for (int32 S = 0; S < SM->GetStaticMaterials().Num(); ++S)
				{
					const UMaterialInterface* Def = SM->GetMaterial(S);
					if (!Def) { continue; }
					TArray<FString> Parts;
					Def->GetName().ParseIntoArray(Parts, TEXT("_"));
					if (Parts.Num() < 4 || Parts[0] != TEXT("MI")) { continue; }
					const FString& Slot = Parts[2];
					const int32 Idx = Slot == TEXT("Paint") ? (Variant & 15) : (Variant >> 4);
					const TArray<FString>* Names = K.Variants.Find(Kit + TEXT(".") + Slot);
					if (!Names || Names->IsEmpty()) { continue; }
					if (UMaterialInterface* M = KitMaterial(Kit, FString::Printf(TEXT("MI_%s_%s_%s"), *Kit, *Slot, *(*Names)[Idx % Names->Num()])))
					{
						H->SetMaterial(S, M);
					}
				}
				H->SetCollisionProfileName(bSolid ? UCollisionProfile::BlockAll_ProfileName : UCollisionProfile::NoCollision_ProfileName);
				const int32 Cull = KitCullCm(Name);
				H->SetCullDistances(Cull * 3 / 4, Cull);
				if (Cull <= 6000) { H->bCastDynamicShadow = false; }   // small props: no shadow cost
				H->InstancingRandomSeed = (int32)(GetTypeHash(C.Name) % 100000) * 16 + (int32)(Key % 15) + 1;
				H->RegisterComponent();
				A->AddInstanceComponent(H);
				H->AddInstances(C.Kits[Key], false, false, false);
			}
			A->SetActorLabel(TEXT("Kits_") + C.Name);
			A->SetIsSpatiallyLoaded(true);
			A->SetFolderPath(*Folder);
		}

		FChunk& ChunkFor(TMap<FIntPoint, FChunk>& Chunks, double X, double Y)
		{
			const FVector M = Origin.UnrealToMaster(FVector(X, Y, 0));
			const FIntPoint K((int32)FMath::FloorToDouble(M.X / ChunkM), (int32)FMath::FloorToDouble(M.Y / ChunkM));
			FChunk* C = Chunks.Find(K);
			if (!C)
			{
				C = &Chunks.Add(K);
				C->Pivot = Origin.MasterToUnreal((K.X + 0.5) * ChunkM, (K.Y + 0.5) * ChunkM, 0.0);
				C->Name = FString::Printf(TEXT("E%05d_N%05d"), K.X, K.Y); // km on the EPSG:7755 plane
			}
			return *C;
		}

		bool ImportTile(const FString& TileId, bool bRoads, bool bBuildings, bool bVegetation, bool bWater, int64& OutTris, bool bKits = false)
		{
			const double T0 = FPlatformTime::Seconds();
			const TSharedPtr<FJsonObject> Doc = LoadJson(WorldDir / TEXT("tiles") / (TileId + TEXT(".json")));
			if (!Doc) { return false; }
			TMap<FIntPoint, FChunk> Chunks;
			FKitTile Kit;
			if (bKits) { LoadKitTile(TileId, Kit); }
			int32 NRoads = 0, NBuildings = 0, NSkipped = 0, NWater = 0, NJunctions = 0;

				if (bWater)
				{
					// Flat surfaces for lakes, ponds, reservoirs, rivers and canals. Heights come from the tiler (one level per standing
					// water body, a smoothed profile along rivers). Treatment tanks and drains are not drawn.
					const double Lift = 8.0; // above the terrain, which is flat at the same level inside lakes
					for (const TSharedPtr<FJsonValue>& WV : Doc->GetArrayField(TEXT("water_areas")))
					{
						const TSharedPtr<FJsonObject> W = WV->AsObject();
						const FString Kind = StringField(W, TEXT("kind"));
						if (Kind == TEXT("wastewater") || Kind == TEXT("drain") || Kind == TEXT("ditch")) { continue; }
						const TArray<TSharedPtr<FJsonValue>>* ZArr;
						if (!W->TryGetArrayField(TEXT("outer_z_cm"), ZArr)) { continue; }
						const TArray<FVector2D> Outer = ToRing(W->GetArrayField(TEXT("outer")));
						TArray<double> Z;
						for (const TSharedPtr<FJsonValue>& V : *ZArr) { Z.Add(V->AsNumber()); }
						if (Outer.Num() < 3 || Z.Num() != Outer.Num()) { continue; }
						FBox2D BB(Outer);
						FChunk& C = ChunkFor(Chunks, BB.GetCenter().X, BB.GetCenter().Y);
						if (ProjectAMesh::AddWaterSurface(C.Water, Outer, Z, Lift, FLinearColor::White, C.Pivot) > 0) { ++NWater; }
					}
				}

			if (bRoads)
			{

				// Merged road surfaces (projecta_geo/road_surface.py): one surface per area cut along the terrain lattice, paint on top,
				// and a skirt into the ground along the outline. When present they replace the per-segment ribbons and junction pads.
				const TArray<TSharedPtr<FJsonValue>>* Surfaces;
				const bool bMerged = Doc->TryGetArrayField(TEXT("road_surfaces"), Surfaces);
				if (bMerged)
				{
					const double SurfZ = 12.0;
					auto Points = [](const TArray<TSharedPtr<FJsonValue>>& A) { TArray<FVector> P; for (const TSharedPtr<FJsonValue>& V : A) { P.Add(ToVec(V)); } return P; };
					for (const TSharedPtr<FJsonValue>& SV : *Surfaces)
					{
						const TSharedPtr<FJsonObject> S = SV->AsObject();
						const TArray<FVector> V = Points(S->GetArrayField(TEXT("verts_cm")));
						if (V.Num() < 3) { continue; }
						TArray<int32> Tri;
						for (const TSharedPtr<FJsonValue>& I : S->GetArrayField(TEXT("tris"))) { Tri.Add((int32)I->AsNumber()); }
						FBox2D BB(ForceInit);
						for (const FVector& P : V) { BB += FVector2D(P); }
						FChunk& C = ChunkFor(Chunks, BB.GetCenter().X, BB.GetCenter().Y);
						const float Code = (float)NumberField(S, TEXT("code"), 6.0);
						const FLinearColor Col = Code < 4.f ? RoadColor(TEXT("track"), false) : RoadColor(TEXT("city_street"), true);
						ProjectAMesh::AddFlatTriangles(C.Roads, V, Tri, SurfZ, Col, C.Pivot, FVector4f(2.f, 1.f, Code, 0.f));
					}
					const TArray<TSharedPtr<FJsonValue>>* Paint;
					if (Doc->TryGetArrayField(TEXT("road_paint"), Paint))
					{
						const FLinearColor PaintCol = Srgb(235, 235, 228);
						for (const TSharedPtr<FJsonValue>& PV : *Paint)
						{
							const TSharedPtr<FJsonObject> P = PV->AsObject();
							const TArray<FVector> Pts = Points(P->GetArrayField(TEXT("points_cm")));
							if (Pts.Num() < 2) { continue; }
							const double Wm = NumberField(P, TEXT("width_m"), 0.12);
							FChunk& C = ChunkFor(Chunks, Pts[0].X, Pts[0].Y);
							ProjectAMesh::AddRoadRibbon(C.Roads, Pts, Wm * 100.0, SurfZ + 2.5, PaintCol, C.Pivot, FVector4f((float)Wm, 1.f, 7.f, 1.f));
						}
					}
					const TArray<TSharedPtr<FJsonValue>>* Skirts;
					if (Doc->TryGetArrayField(TEXT("road_skirts"), Skirts))
					{
						const FLinearColor Edge = RoadColor(TEXT("track"), false) * 0.8f;
						const FVector4f Ex(2.f, 1.f, 3.f, 0.f);
						for (const TSharedPtr<FJsonValue>& KV : *Skirts)
						{
							const TArray<FVector> Pts = Points(KV->AsObject()->GetArrayField(TEXT("points_cm")));
							if (Pts.Num() < 2) { continue; }
							FChunk& C = ChunkFor(Chunks, Pts[0].X, Pts[0].Y);
							for (int32 I = 0; I + 1 < Pts.Num(); ++I)
							{
								const FVector A = Pts[I] - C.Pivot, B = Pts[I + 1] - C.Pivot;
								const FVector2D D = FVector2D(B - A).GetSafeNormal();
								const FVector3f N((float)D.Y, (float)-D.X, 0.f);
								auto P3 = [](const FVector& Q, double Dz) { return FVector3f((float)Q.X, (float)Q.Y, (float)(Q.Z + Dz)); };
								// both windings: the outline's direction is not known here
								const FVector3f A0 = P3(A, -40.0), B0 = P3(B, -40.0), A1 = P3(A, SurfZ), B1 = P3(B, SurfZ);
								const FVector2f U(0, 0);
								C.Roads.AddTri(A0, B0, B1, N, Edge, U, U, U, Ex); C.Roads.AddTri(A0, B1, A1, N, Edge, U, U, U, Ex);
								C.Roads.AddTri(A0, B1, B0, -N, Edge, U, U, U, Ex); C.Roads.AddTri(A0, A1, B1, -N, Edge, U, U, U, Ex);
							}
						}
					}
				}
				for (const TSharedPtr<FJsonValue>& RV : Doc->GetArrayField(TEXT("roads")))
				{
					const TSharedPtr<FJsonObject> R = RV->AsObject();
					if (R->GetBoolField(TEXT("tunnel"))) { ++NSkipped; continue; } // underground: not drawn on the surface
					TArray<FVector> Pts;
					for (const TSharedPtr<FJsonValue>& P : R->GetArrayField(TEXT("points_cm"))) { Pts.Add(ToVec(P)); }
					if (Pts.Num() < 2) { continue; }
					FBox2D BB(ForceInit);
					for (const FVector& P : Pts) { BB += FVector2D(P); }
					FChunk& C = ChunkFor(Chunks, BB.GetCenter().X, BB.GetCenter().Y);
					const double W = NumberField(R, TEXT("width_m"), 3.0) * 100.0;
					const bool bBridge = R->GetBoolField(TEXT("bridge"));
					if (bMerged && !bBridge) { ++NRoads; continue; }   // drawn as part of the merged surface
					// Higher classes drawn slightly higher so they win at junction overlaps.
					const FString Class = StringField(R, TEXT("road_class"));
					const double Bias = Class == TEXT("national_highway") ? 6 : Class == TEXT("state_highway") ? 5 : Class == TEXT("major_local_road") ? 4
						: Class == TEXT("district_road") ? 3 : Class == TEXT("city_street") ? 2 : 1;
					const bool bPaved = R->GetBoolField(TEXT("paved"));
					const double Lanes = NumberField(R, TEXT("lanes"), 1.0);
					const bool bHighway = Class == TEXT("national_highway") || Class == TEXT("state_highway") || Class == TEXT("major_local_road");
					const bool bTown = Class == TEXT("district_road") || Class == TEXT("city_street") || Class == TEXT("village_road");
					const float Code = (!bPaved || Class == TEXT("track")) ? 3.f : bHighway ? 2.f : bTown ? 1.f : 0.f;
					const FVector4f Extra((float)(W / 100.0), (float)Lanes, Code, NumberField(R, TEXT("oneway"), 0.0) != 0.0 ? 1.f : 0.f);
					ProjectAMesh::AddRoadRibbon(C.Roads, Pts, W, (bBridge ? 30.0 : 8.0) + Bias * 0.5, RoadColor(Class, bPaved), C.Pivot, Extra, bBridge ? 0.0 : 50.0);
					if (bBridge)
					{
						// deck slab, parapets and piers under a bridge or flyover (terrain heights under the deck come with the tile)
						TArray<double> Ground;
						const TArray<TSharedPtr<FJsonValue>>* GA;
						if (R->TryGetArrayField(TEXT("ground_z_cm"), GA)) { for (const TSharedPtr<FJsonValue>& V : *GA) { Ground.Add(V->AsNumber()); } }
						ProjectAMesh::AddDeck(C.Structures, Pts, Ground, W + 60.0, 120.0, 85.0, 2400.0, Srgb(132, 130, 124), C.Pivot, FVector4f(0.f, 0.f, 1.f, 0.f));
					}
					++NRoads;
				}

				// junctions (projecta_geo/junctions.py): one rounded surface over the overlapping ribbons, kerbs on the corners, zebra
				// crossings and stop lines. Drawn above the highest ribbon (8 + 6 * 0.5 cm) so lane lines stop at the junction box.
				const TArray<TSharedPtr<FJsonValue>>* Junctions;
				if (Doc->TryGetArrayField(TEXT("junctions"), Junctions))
				{
					auto Points = [](const TArray<TSharedPtr<FJsonValue>>& A) { TArray<FVector> P; for (const TSharedPtr<FJsonValue>& V : A) { P.Add(ToVec(V)); } return P; };
					const FLinearColor Asphalt = RoadColor(TEXT("city_street"), true), Paint = Srgb(235, 235, 228), Kerb = Srgb(170, 168, 160);
					for (const TSharedPtr<FJsonValue>& JV : *Junctions)
					{
						const TSharedPtr<FJsonObject> J = JV->AsObject();
						const FVector Node = ToVec(J->GetArrayField(TEXT("node_cm")));
						FChunk& C = ChunkFor(Chunks, Node.X, Node.Y);
						for (const TSharedPtr<FJsonValue>& PV : J->GetArrayField(TEXT("pads")))
						{
							if (bMerged) { break; }   // junction surfaces are part of the merged surface
							const TSharedPtr<FJsonObject> Pad = PV->AsObject();
							TArray<int32> Tri;
							for (const TSharedPtr<FJsonValue>& I : Pad->GetArrayField(TEXT("tris"))) { Tri.Add((int32)I->AsNumber()); }
							ProjectAMesh::AddFlatTriangles(C.Roads, Points(Pad->GetArrayField(TEXT("verts_cm"))), Tri, 13.0, Asphalt, C.Pivot, FVector4f(2.f, 1.f, 6.f, 0.f));   // width 2 (the shader's minimum): UV in plain metres
						}
						for (const TSharedPtr<FJsonValue>& KV : J->GetArrayField(TEXT("kerbs")))
						{
							ProjectAMesh::AddKerb(C.Roads, Points(KV->AsArray()), 24.0, 13.0 + 15.0, 30.0, Kerb, C.Pivot, FVector4f(0.24f, 1.f, 8.f, 0.f));
						}
						for (const TCHAR* Kind : { TEXT("zebras"), TEXT("stop_lines") })
						{
							const bool bSolid = FCString::Strcmp(Kind, TEXT("stop_lines")) == 0;
							for (const TSharedPtr<FJsonValue>& SV : J->GetArrayField(Kind))
							{
								const TSharedPtr<FJsonObject> S = SV->AsObject();
								const double Wm = NumberField(S, TEXT("width_m"), 3.0);
								const TArray<FVector> Seg = { ToVec(S->GetArrayField(TEXT("a_cm"))), ToVec(S->GetArrayField(TEXT("b_cm"))) };
								// 4 cm over the junction surface (+13): at 1 cm the stripes sank into the pad and the crowned ribbons and looked bitten
								ProjectAMesh::AddRoadRibbon(C.Roads, Seg, Wm * 100.0, 17.0, Paint, C.Pivot, FVector4f((float)Wm, 1.f, 7.f, bSolid ? 1.f : 0.f));
							}
						}
						++NJunctions;
					}
				}

				// railways: ballast / slab track, viaducts and overhead-line masts and wires. Tunnels are not drawn; street trams are skipped.
				const TArray<TSharedPtr<FJsonValue>>* Rails;
				if (Doc->TryGetArrayField(TEXT("railways"), Rails))
				{
					for (const TSharedPtr<FJsonValue>& RV : *Rails)
					{
						const TSharedPtr<FJsonObject> R = RV->AsObject();
						if ((R->HasField(TEXT("tunnel")) && R->GetBoolField(TEXT("tunnel"))) || StringField(R, TEXT("kind")) == TEXT("tram")) { continue; }
						TArray<FVector> Pts;
						for (const TSharedPtr<FJsonValue>& P : R->GetArrayField(TEXT("points_cm"))) { Pts.Add(ToVec(P)); }
						if (Pts.Num() < 2) { continue; }
						FBox2D BB(ForceInit);
						for (const FVector& P : Pts) { BB += FVector2D(P); }
						FChunk& C = ChunkFor(Chunks, BB.GetCenter().X, BB.GetCenter().Y);
						const FString Cls = StringField(R, TEXT("rail_class"));
						const bool bMetro = Cls == TEXT("metro"), bYard = Cls == TEXT("yard");
						const double W = bMetro ? 480.0 : bYard ? 380.0 : 460.0;
						const FVector4f Extra((float)(W / 100.0), 1.f, bMetro ? 5.f : 4.f, 0.f);
						TArray<double> Ground;
						const TArray<TSharedPtr<FJsonValue>>* GA;
						const bool bElevated = R->TryGetArrayField(TEXT("ground_z_cm"), GA);
						if (bElevated) { for (const TSharedPtr<FJsonValue>& V : *GA) { Ground.Add(V->AsNumber()); } }
						ProjectAMesh::AddRoadRibbon(C.Roads, Pts, W, bElevated ? 26.0 : 14.0, Srgb(118, 112, 104), C.Pivot, Extra, bElevated ? 0.0 : 90.0);
						{
							// two steel rails standing on the track bed (code 9 in M_Road): the flat ribbon alone read as a painted strip
							const double HalfGauge = bMetro ? 71.75 : 83.8, BedZ = bElevated ? 26.0 : 14.0;
							for (const double Sd : { -1.0, 1.0 })
							{
								TArray<FVector> RailPts;
								for (int32 I = 0; I < Pts.Num(); ++I)
								{
									const FVector2D T = (FVector2D(Pts[FMath::Min(I + 1, Pts.Num() - 1)]) - FVector2D(Pts[FMath::Max(I - 1, 0)])).GetSafeNormal();
									RailPts.Add(Pts[I] + FVector(-T.Y * HalfGauge * Sd, T.X * HalfGauge * Sd, BedZ));
								}
								ProjectAMesh::AddKerb(C.Roads, RailPts, 7.0, 16.0, 4.0, Srgb(70, 62, 56), C.Pivot, FVector4f(0.07f, 1.f, 9.f, 0.f));
							}
						}
						if (bElevated)
						{
							ProjectAMesh::AddDeck(C.Structures, Pts, Ground, W + (bMetro ? 90.0 : 140.0), bMetro ? 170.0 : 130.0, 70.0, bMetro ? 3000.0 : 2400.0,
								Srgb(128, 127, 122), C.Pivot, FVector4f(0.f, 0.f, 1.f, 0.f));
						}
						if (!bYard)
						{
							// overhead line: a mast every 48 m on alternating sides and a contact wire along the track
							double Acc = 0.0, NextMast = 2400.0, NextWire = 0.0;
							TArray<FVector> Wire;
							const double WireH = 620.0, MastH = 700.0;
							int32 MastNo = 0;
							for (int32 I = 0; I + 1 < Pts.Num(); ++I)
							{
								const double SegLen = FVector2D::Distance(FVector2D(Pts[I]), FVector2D(Pts[I + 1]));
								if (SegLen < 1.0) { continue; }
								const FVector2D T = (FVector2D(Pts[I + 1]) - FVector2D(Pts[I])) / SegLen, N(-T.Y, T.X);
								while (NextMast <= Acc + SegLen)
								{
									const double F = (NextMast - Acc) / SegLen;
									const FVector Pm = FMath::Lerp(Pts[I], Pts[I + 1], F);
									const double Sd = (MastNo++ & 1) ? 1.0 : -1.0;
									const FVector Base(Pm.X + N.X * Sd * (W * 0.5 + 130.0), Pm.Y + N.Y * Sd * (W * 0.5 + 130.0), Pm.Z);
									ProjectAMesh::AddMast(C.Structures, Base, -N * Sd, MastH, W * 0.5 + 130.0, Srgb(96, 98, 100), C.Pivot, FVector4f(0.f, 0.f, 1.f, 0.f));
									NextMast += 4800.0;
								}
								while (NextWire <= Acc + SegLen)
								{
									const FVector Pw = FMath::Lerp(Pts[I], Pts[I + 1], (NextWire - Acc) / SegLen);
									Wire.Add(FVector(Pw.X, Pw.Y, Pw.Z + WireH));
									NextWire += 1200.0;
								}
								Acc += SegLen;
							}
							if (Wire.Num() >= 2) { ProjectAMesh::AddWire(C.Structures, Wire, 7.0, Srgb(40, 40, 42), C.Pivot, FVector4f(0.f, 0.f, 1.f, 0.f)); }
						}
					}
				}
			}
			if (bBuildings)
			{
				for (const TSharedPtr<FJsonValue>& BV : Doc->GetArrayField(TEXT("buildings")))
				{
					const TSharedPtr<FJsonObject> B = BV->AsObject();
					const int64 Id = (int64)B->GetNumberField(TEXT("osm_id"));
					const double Base = B->GetNumberField(TEXT("base_z_cm"));
					const double H = NumberField(B, TEXT("height_m"), 3.0) * 100.0;
					const double MinH = NumberField(B, TEXT("min_height_m"), 0.0) * 100.0;
					const bool bDesigned = (int32)NumberField(B, TEXT("zone"), 2.0) == 0;
					const bool bKitParts = Kit.Buildings.Contains(Id);              // kit gives this building its facade and roof parts
					const TMap<int32, TSet<int32>>* KitMask = bKitParts ? Kit.Masked.Find(Id) : nullptr;
					int32 FpIdx = -1;
						FBox2D CenterBox(ToRing(B->GetArrayField(TEXT("footprints_cm"))[0]->AsObject()->GetArrayField(TEXT("outer"))));
						const FVector2D Ctr = CenterBox.GetCenter();
						const FLinearColor Wall = bDesigned ? WallColorDesigned(Id, Ctr.X, Ctr.Y) : WallColor(B, Id), Roof = bDesigned ? FlatRoofColorDesigned(Id) : RoofColor(B, Id);
					for (const TSharedPtr<FJsonValue>& FV : B->GetArrayField(TEXT("footprints_cm")))
					{
						++FpIdx;
						const TSharedPtr<FJsonObject> F = FV->AsObject();
						const TArray<FVector2D> Outer = ToRing(F->GetArrayField(TEXT("outer")));
						TArray<TArray<FVector2D>> Holes;
						for (const TSharedPtr<FJsonValue>& HV : F->GetArrayField(TEXT("holes"))) { Holes.Add(ToRing(HV->AsArray())); }
						if (Outer.Num() < 3) { continue; }
						FBox2D BB(Outer);
						FChunk& C = ChunkFor(Chunks, BB.GetCenter().X, BB.GetCenter().Y);
						// Walls run down to 0.5 m below the lowest ground under the footprint, so a slope never leaves a gap; Base is the floor (the highest ground).
						const double Bottom = MinH > 0 ? Base + MinH : FMath::Min(NumberField(B, TEXT("ground_min_z_cm"), Base) - 50.0, Base - 50.0);
						const FVector4f Extra((float)(Base / 100.0), (float)(StableUnit(Id, 4) * 100.0), 0.f, 0.f);
						const int32 FirstVertex = C.Buildings.Positions.Num();
						ProjectAMesh::AddBuilding(C.Buildings, Outer, Holes, Bottom, Base + H, Wall, Roof, C.Pivot, Extra);
						if (KitMask && KitMask->Contains(FpIdx) && C.Buildings.Positions.Num() > FirstVertex)
						{
							MarkKitEdges(C.Buildings, FirstVertex, Outer, (*KitMask)[FpIdx]);
						}
						{
							// Collision: the footprint extruded from the bottom to the roof, as one convex piece per building. Nanite meshes
							// collide through a heavily simplified fallback mesh, which let cars drive through walls.
							TArray<FVector>& Hull = C.BuildingHulls.AddDefaulted_GetRef();
							for (const FVector2D& P : Outer)
							{
								Hull.Add(FVector(P.X - C.Pivot.X, P.Y - C.Pivot.Y, FMath::Max(Bottom, Base - 20.0) - C.Pivot.Z));
								Hull.Add(FVector(P.X - C.Pivot.X, P.Y - C.Pivot.Y, Base + H - C.Pivot.Z));
							}
						}
						if (bDesigned && Holes.Num() == 0 && !bKitParts)
						{
							ProjectAMesh::AddBuildingDetail(C.Buildings, Outer, Base + H, Wall, TileColorDesigned(Id), Srgb(238, 232, 216), C.Pivot, (uint32)Id, Extra, Base);
						}
					}
					++NBuildings;
				}
			}

			const int64 NKits = bKits ? LoadKits(TileId, Kit, Chunks) : 0;
			int64 NVeg = 0;
			if (bVegetation)
			{
				NVeg = LoadVegetation(TileId, Chunks);
				if (NVeg < 0) { return false; }
			}

			const FString Dir = ContentDir() / TEXT("Tiles") / TileId;
			const FString Folder = FString::Printf(TEXT("Tiles/%s"), *TileId);
			TArray<UStaticMesh*> Meshes;
			TArray<TPair<UStaticMesh*, FChunk*>> Spawns;
			Chunks.KeySort([](const FIntPoint& A, const FIntPoint& B) { return A.X != B.X ? A.X < B.X : A.Y < B.Y; });
			for (TPair<FIntPoint, FChunk>& KV : Chunks)
			{
				FChunk& C = KV.Value;
				if (!C.Roads.IsEmpty())
				{
					UStaticMesh* SM = MakeStaticMesh(C.Roads, Dir, TEXT("SM_Roads_") + C.Name, RoadMat, false);
					Meshes.Add(SM);
					Spawns.Emplace(SM, &C);
					OutTris += C.Roads.NumTriangles();
				}
				if (!C.Water.IsEmpty())
					{
						UStaticMesh* SM = MakeStaticMesh(C.Water, Dir, TEXT("SM_Water_") + C.Name, WaterMat, false);
						Meshes.Add(SM);
						Spawns.Emplace(SM, &C);
						OutTris += C.Water.NumTriangles();
					}
					if (!C.Buildings.IsEmpty())
				{
					UStaticMesh* SM = MakeStaticMesh(C.Buildings, Dir, TEXT("SM_Buildings_") + C.Name, BuildingMat, true);
					UBodySetup* Body = SM->GetBodySetup();
					Body->AggGeom.EmptyElements();
					static const bool bNoHulls = FParse::Param(FCommandLine::Get(), TEXT("NoBuildingHulls"));
					for (const TArray<FVector>& Hull : bNoHulls ? TArray<TArray<FVector>>() : C.BuildingHulls)
					{
						if (Hull.Num() < 6) { continue; }
						FKConvexElem E;
						E.VertexData = Hull;
						E.UpdateElemBox();
						Body->AggGeom.ConvexElems.Add(MoveTemp(E));
					}
					Body->CollisionTraceFlag = CTF_UseSimpleAsComplex;
					Body->InvalidatePhysicsData();
					Meshes.Add(SM);
					Spawns.Emplace(SM, &C);
					OutTris += C.Buildings.NumTriangles();
				}
				if (!C.Structures.IsEmpty())
				{
					UStaticMesh* SM = MakeStaticMesh(C.Structures, Dir, TEXT("SM_Structures_") + C.Name, BuildingMat, false);
					Meshes.Add(SM);
					Spawns.Emplace(SM, &C);
					OutTris += C.Structures.NumTriangles();
				}
			}
			UStaticMesh::BatchBuild(Meshes);
			for (const TPair<UStaticMesh*, FChunk*>& S : Spawns)
			{
				const FString Label = S.Key->GetName().RightChop(3); // drop "SM_"
				AStaticMeshActor* A = SpawnMeshActor(World, S.Key, S.Value->Pivot, Label, true);
					if (Label.StartsWith(TEXT("Water_")))
					{
						// Not solid, and kept out of distance-field lighting like the sea (a huge flat surface confuses Lumen reflections).
						UStaticMeshComponent* SC = A->GetStaticMeshComponent();
						SC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
						SC->bAffectDistanceFieldLighting = false;
						SC->SetCastShadow(false);
					}
				A->SetFolderPath(*Folder);
			}
			for (const TPair<FIntPoint, FChunk>& KV : Chunks)
			{
				if (KV.Value.HasVegetation()) { SpawnVegetation(KV.Value, Folder); }
				if (KV.Value.Kits.Num()) { SpawnKits(KV.Value, Kit, Folder); }
			}
			UE_LOG(LogProjectAImport, Display, TEXT("%s: %d roads (%d tunnels skipped), %d junctions, %d buildings, %d water, %lld plants, %lld kit pieces, %d chunks, %d meshes, %.1fs, process %.1f GB committed"),
				*TileId, NRoads, NSkipped, NJunctions, NBuildings, NWater, NVeg, NKits, Chunks.Num(), Meshes.Num(), FPlatformTime::Seconds() - T0, FPlatformMemory::GetStats().UsedVirtual / 1073741824.0);
			{
				const FPlatformMemoryStats Mem = FPlatformMemory::GetStats();
				if (Mem.UsedVirtual / 1073741824.0 > 48.0 && Mem.AvailablePhysical / 1073741824.0 < 3.0)
				{
					UE_LOG(LogProjectAImport, Error, TEXT("memory guard: %.1f GB committed and %.1f GB RAM free after tile %s; stopping"),
						Mem.UsedVirtual / 1073741824.0, Mem.AvailablePhysical / 1073741824.0, *TileId);
					return false;
				}
			}
			return true;
		}

		void PlaceSpawn()
		{
			const TSharedPtr<FJsonObject>* Landmarks;
			if (!WorldDoc->TryGetObjectField(TEXT("landmarks"), Landmarks)) { return; }
			for (const TCHAR* Key : { TEXT("spawn"), TEXT("destination") })
			{
				const TSharedPtr<FJsonObject>* LM;
				if (!(*Landmarks)->TryGetObjectField(Key, LM) || !(*LM)->GetBoolField(TEXT("found"))) { continue; }
				const TSharedPtr<FJsonObject> Road = (*LM)->GetObjectField(TEXT("nearest_drivable_road"));
				const FVector Loc = ToVec(Road->GetArrayField(TEXT("location_cm"))) + FVector(0, 0, 200);
				const FRotator Rot(0, Road->GetNumberField(TEXT("unreal_yaw_deg")), 0);
				const FString Label = FString(Key) + TEXT("_") + (*LM)->GetStringField(TEXT("label")).Replace(TEXT(" "), TEXT("")).Replace(TEXT(","), TEXT(""));
				AActor* A = FCString::Strcmp(Key, TEXT("spawn")) == 0
					? (AActor*)World->SpawnActor<APlayerStart>(Loc, Rot)
					: (AActor*)World->SpawnActor<ATargetPoint>(Loc, Rot);
				A->SetActorLabel(Label);
				A->SetIsSpatiallyLoaded(false);
				A->SetFolderPath(TEXT("Gameplay"));
				UE_LOG(LogProjectAImport, Display, TEXT("%s at %s yaw %.1f"), *Label, *Loc.ToString(), Rot.Yaw);

				// Editor convenience: a 6 km x 6 km region around each landmark that World Partition loads when the map opens.
				ALocationVolume* Vol = World->SpawnActor<ALocationVolume>(FVector(Loc.X, Loc.Y, 0.0), FRotator::ZeroRotator);
				UCubeBuilder* Cube = NewObject<UCubeBuilder>();
				Cube->X = 600000.0;
				Cube->Y = 600000.0;
				Cube->Z = 400000.0;
				Cube->Build(World, Vol);
				Vol->bIsAutoLoad = true;
				Vol->SetActorLabel(TEXT("AutoLoad_") + Label);
				Vol->SetFolderPath(TEXT("Gameplay"));
				Vol->PostEditChange();
			}
		}
	};

	bool SaveAll()
	{
		TArray<UPackage*> Dirty;
		FEditorFileUtils::GetDirtyWorldPackages(Dirty);
		FEditorFileUtils::GetDirtyContentPackages(Dirty);
		UE_LOG(LogProjectAImport, Display, TEXT("saving %d packages"), Dirty.Num());
		// Saving builds the Nanite data of every chunk mesh. All 6000+ at once ran the editor out of memory, so save in batches
		// and collect garbage in between.
		bool bOk = true;
		constexpr int32 Batch = 60;
		for (int32 I = 0; I < Dirty.Num(); I += Batch)
		{
			TArray<UPackage*> Group;
			for (int32 K = I; K < FMath::Min(I + Batch, Dirty.Num()); ++K) { Group.Add(Dirty[K]); }
			bOk &= UEditorLoadingAndSavingUtils::SavePackages(Group, true);
			CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS, true);
			// Memory guard: on this 32 GB laptop a run once grew past 100 GB committed while saving and nearly froze the machine.
			// Stop cleanly instead (the next run starts from scratch anyway).
			const FPlatformMemoryStats Mem = FPlatformMemory::GetStats();
			const double UsedGB = Mem.UsedVirtual / 1073741824.0, FreePhysGB = Mem.AvailablePhysical / 1073741824.0;
			if ((I / Batch) % 20 == 0)
			{
				UE_LOG(LogProjectAImport, Display, TEXT("saved %d / %d (process %.1f GB committed, %.1f GB RAM free)"), FMath::Min(I + Batch, Dirty.Num()), Dirty.Num(), UsedGB, FreePhysGB);
			}
			if (UsedGB > 48.0 && FreePhysGB < 3.0)
			{
				UE_LOG(LogProjectAImport, Error, TEXT("memory guard: %.1f GB committed and %.1f GB RAM free after %d of %d packages; stopping"), UsedGB, FreePhysGB, FMath::Min(I + Batch, Dirty.Num()), Dirty.Num());
				return false;
			}
		}
		return bOk;
	}
}

UProjectAImportWorldCommandlet::UProjectAImportWorldCommandlet()
{
	IsClient = false;
	IsEditor = true;
	IsServer = false;
	LogToConsole = true;
}

int32 UProjectAImportWorldCommandlet::Main(const FString& Params)
{
	FImporter Imp;
	FString TilesArg = TEXT("all"), PartsArg = TEXT("env,terrain,roads,buildings,water,vegetation"), DataDir;
	if (!FParse::Value(*Params, TEXT("World="), Imp.WorldId))
	{
		UE_LOG(LogProjectAImport, Error, TEXT("usage: -run=ProjectAImportWorld -World=<id> [-Tiles=all|ID,ID] [-Parts=env,terrain,roads,buildings,water,vegetation,kits] [-DataDir=path]"));
		return 1;
	}
	FParse::Value(*Params, TEXT("Tiles="), TilesArg, false);
	FParse::Value(*Params, TEXT("Parts="), PartsArg, false);
	if (!FParse::Value(*Params, TEXT("DataDir="), DataDir))
	{
		DataDir = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("../Data/Generated/unreal"));
	}
	Imp.WorldDir = DataDir / Imp.WorldId;
	ProjectAVegetation::SetTreeDirectory(FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("../Data/Source/trees")));
	TArray<FString> Parts;
	PartsArg.ParseIntoArray(Parts, TEXT(","));
	if (!Imp.LoadWorld()) { return 2; }

	TArray<FString> Tiles;
	if (TilesArg == TEXT("all"))
	{
		for (const TSharedPtr<FJsonValue>& T : Imp.WorldDoc->GetArrayField(TEXT("tiles"))) { Tiles.Add(T->AsObject()->GetStringField(TEXT("tile_id"))); }
	}
	else
	{
		TilesArg.ParseIntoArray(Tiles, TEXT(","));
	}

	Imp.bAppend = FParse::Param(*Params, TEXT("Append"));
	// Regenerate derived content from scratch (not when appending tiles to a map an earlier run made).
	// World Partition keeps one package per actor under __ExternalActors__/__ExternalObjects__, outside /Game/Generated,
	// so those must go too or the new map picks up stale actors from the previous import.
	for (const TCHAR* Sub : { TEXT("Generated"), TEXT("__ExternalActors__/Generated"), TEXT("__ExternalObjects__/Generated") })
	{
		if (Imp.bAppend) { break; }
		const FString Dir = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / Sub);
		if (IFileManager::Get().DirectoryExists(*Dir))
		{
			UE_LOG(LogProjectAImport, Display, TEXT("removing previous %s"), *Dir);
			if (!IFileManager::Get().DeleteDirectory(*Dir, true, true))
			{
				UE_LOG(LogProjectAImport, Error, TEXT("could not remove %s"), *Dir);
				return 6;
			}
		}
	}

	Imp.CreateMaterials();
	Imp.CreateMap();
	if (Parts.Contains(TEXT("env"))) { Imp.CreateEnvironment(); }
	if (Parts.Contains(TEXT("terrain")) && !Imp.CreateTerrain()) { return 3; }
	int64 Tris = 0;
	const bool bRoads = Parts.Contains(TEXT("roads")), bBuildings = Parts.Contains(TEXT("buildings"));
	const bool bVegetation = Parts.Contains(TEXT("vegetation"));
	const bool bWater = Parts.Contains(TEXT("water"));
	const bool bKits = Parts.Contains(TEXT("kits"));   // compound walls and building parts (kits/<tile>.bin; assets from import_kits.ps1)
	if (bVegetation) { Imp.CreateVegetationMeshes(); }
	if (bRoads || bBuildings || bVegetation || bWater || bKits)
	{
		for (const FString& T : Tiles)
		{
			if (!Imp.ImportTile(T, bRoads, bBuildings, bVegetation, bWater, Tris, bKits)) { return 4; }
			// Save each tile as it is done and drop the meshes' source data (it is in the saved packages), so memory stays flat:
			// keeping every chunk mesh until one final save grew the importer by 10-16 GB per city tile, past 100 GB.
			if (!SaveAll()) { UE_LOG(LogProjectAImport, Error, TEXT("save failed after %s"), *T); return 5; }
			int32 Freed = 0;
			const FString Prefix = Imp.ContentDir() / TEXT("Tiles") / T;
			for (TObjectIterator<UStaticMesh> It; It; ++It)
			{
				if (It->GetPathName().StartsWith(Prefix) && !It->GetOutermost()->IsDirty())
				{
					It->ClearMeshDescriptions();
					++Freed;
				}
			}
			CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS, true);
			UE_LOG(LogProjectAImport, Display, TEXT("%s saved, source data of %d meshes released (process %.1f GB committed)"), *T, Freed,
				FPlatformMemory::GetStats().UsedVirtual / 1073741824.0);
		}
	}
	if (!Imp.bAppend) { Imp.PlaceSpawn(); }
	UE_LOG(LogProjectAImport, Display, TEXT("%lld triangles of roads and buildings"), Tris);
	if (!SaveAll()) { UE_LOG(LogProjectAImport, Error, TEXT("save failed")); return 5; }
	UE_LOG(LogProjectAImport, Display, TEXT("import complete: %s"), *(Imp.ContentDir() / (TEXT("L_") + Imp.WorldId)));

	return 0;
}
