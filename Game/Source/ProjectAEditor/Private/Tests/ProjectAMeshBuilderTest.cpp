#include "ProjectAMeshBuilder.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

namespace
{
	/** Engine convention (FStaticMeshOperations): face normal = (P1 - P2) x (P0 - P2). */
	FVector3f EngineFaceNormal(const FProjectATriSoup& S, int32 Tri)
	{
		const FVector3f& P0 = S.Positions[Tri * 3], & P1 = S.Positions[Tri * 3 + 1], & P2 = S.Positions[Tri * 3 + 2];
		return FVector3f::CrossProduct(P1 - P2, P0 - P2).GetSafeNormal();
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAMeshRoadTest, "ProjectA.Mesh.RoadRibbon",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAMeshRoadTest::RunTest(const FString& Parameters)
{
	FProjectATriSoup S;
	const FVector Pivot(1000, 2000, 0);
	const TArray<FVector> Pts = { FVector(0, 0, 100), FVector(1000, 0, 110), FVector(1000, 1000, 120), FVector(1000, 1000.5, 120) };
	const int32 Tris = ProjectAMesh::AddRoadRibbon(S, Pts, 700.0, 25.0, FLinearColor::Gray, Pivot);
	TestEqual(TEXT("duplicate point dropped -> 2 quads"), Tris, 4);
	TestEqual(TEXT("soup size"), S.NumTriangles(), 4);
	for (int32 T = 0; T < S.NumTriangles(); ++T)
	{
		TestTrue(TEXT("road faces up"), EngineFaceNormal(S, T).Z > 0.99f);
	}
	// First cross-section: 3.5 m either side of (0,0), relative to pivot, lifted by 25 cm.
	// Winding may be flipped, so pick the two vertices of triangle 0 that lie on the first cross-section (X = -1000).
	TArray<FVector3f> Section;
	for (int32 K = 0; K < 3; ++K)
	{
		if (FMath::IsNearlyEqual(S.Positions[K].X, -1000.f, 0.5f)) { Section.Add(S.Positions[K]); }
	}
	TestTrue(TEXT("width"), Section.Num() == 2 && FMath::IsNearlyEqual(FVector3f::Dist(Section[0], Section[1]), 700.f, 0.5f));
	TestTrue(TEXT("pivot + z offset"), FMath::IsNearlyEqual(S.Positions[0].Z, 125.f) && FMath::IsNearlyEqual(S.Positions[0].X, -1000.f));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAMeshBuildingTest, "ProjectA.Mesh.Building",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAMeshBuildingTest::RunTest(const FString& Parameters)
{
	// 10 m x 20 m box, ring closed, given in both windings: result must be identical in orientation.
	const TArray<FVector2D> CW = { {0, 0}, {1000, 0}, {1000, 2000}, {0, 2000}, {0, 0} };
	TArray<FVector2D> CCW = CW;
	Algo::Reverse(CCW);
	const TArray<const TArray<FVector2D>*> Rings = { &CW, &CCW };
	for (const TArray<FVector2D>* Ring : Rings)
	{
		FProjectATriSoup S;
		const int32 Tris = ProjectAMesh::AddBuilding(S, *Ring, {}, -150.0, 900.0, FLinearColor::White, FLinearColor::Gray, FVector::ZeroVector);
		TestEqual(TEXT("4 walls x 2 + roof 2"), Tris, 10);
		const FVector2D Centre(500, 1000);
		for (int32 T = 0; T < S.NumTriangles(); ++T)
		{
			const FVector3f N = EngineFaceNormal(S, T);
			const FVector3f Mid = (S.Positions[T * 3] + S.Positions[T * 3 + 1] + S.Positions[T * 3 + 2]) / 3.f;
			if (FMath::Abs(N.Z) > 0.5f)
			{
				TestTrue(TEXT("roof faces up"), N.Z > 0.99f);
				TestTrue(TEXT("roof height"), FMath::IsNearlyEqual(Mid.Z, 900.f));
			}
			else
			{
				const FVector2f Out = FVector2f(Mid.X, Mid.Y) - FVector2f(Centre);
				TestTrue(TEXT("wall faces outward"), FVector2f::DotProduct(FVector2f(N.X, N.Y), Out) > 0.f);
			}
			TestTrue(TEXT("stored normal matches winding"), FVector3f::DotProduct(N, S.Normals[T * 3]) > 0.99f);
		}
	}
	FProjectATriSoup Tiny;
	TestEqual(TEXT("sliver skipped"), ProjectAMesh::AddBuilding(Tiny, { {0, 0}, {50, 0}, {50, 50} }, {}, 0, 300, FLinearColor::White, FLinearColor::Gray, FVector::ZeroVector), 0);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAMeshRoadSkirtTest, "ProjectA.Mesh.RoadSkirt",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAMeshRoadSkirtTest::RunTest(const FString& Parameters)
{
	FProjectATriSoup S;
	const TArray<FVector> Pts = { FVector(0, 0, 100), FVector(1000, 0, 100), FVector(2000, 0, 100) };
	const int32 Tris = ProjectAMesh::AddRoadRibbon(S, Pts, 600.0, 12.0, FLinearColor::Gray, FVector::ZeroVector, FVector4f::Zero(), 90.0);
	TestEqual(TEXT("2 road quads + 2 x 2 skirt quads"), Tris, 12);
	float MinZ = TNumericLimits<float>::Max(), MaxAbsY = 0.f;
	for (int32 T = 4; T < S.NumTriangles(); ++T)
	{
		const FVector3f N = EngineFaceNormal(S, T);
		TestTrue(TEXT("skirt faces up and outward"), N.Z > 0.5f && FMath::Abs(N.Y) > 0.2f);
		for (int32 K = 0; K < 3; ++K)
		{
			MinZ = FMath::Min(MinZ, S.Positions[T * 3 + K].Z);
			MaxAbsY = FMath::Max(MaxAbsY, FMath::Abs(S.Positions[T * 3 + K].Y));
			TestTrue(TEXT("skirt uses the shoulder colour (u = 0 or 1)"), S.UVs[T * 3 + K].X == 0.f || S.UVs[T * 3 + K].X == 1.f);
		}
	}
	TestTrue(TEXT("skirt reaches below the terrain"), MinZ < 100.f - 20.f);
	TestTrue(TEXT("skirt reaches outward"), FMath::IsNearlyEqual(MaxAbsY, 390.f, 1.f));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAMeshWaterTest, "ProjectA.Mesh.Water",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAMeshWaterTest::RunTest(const FString& Parameters)
{
	// A closed square (closing vertex repeated, as in the tile JSON) with per-vertex heights.
	const TArray<FVector2D> Ring = { FVector2D(0, 0), FVector2D(1000, 0), FVector2D(1000, 1000), FVector2D(0, 1000), FVector2D(0, 0) };
	const TArray<double> Z = { 500.0, 500.0, 500.0, 500.0, 500.0 };
	FProjectATriSoup S;
	const FVector Pivot(100, 100, 100);
	TestEqual(TEXT("square -> 2 triangles"), ProjectAMesh::AddWaterSurface(S, Ring, Z, 8.0, FLinearColor::White, Pivot), 2);
	for (int32 I = 0; I < S.Positions.Num(); ++I)
	{
		TestTrue(TEXT("height = level + lift - pivot"), FMath::IsNearlyEqual(S.Positions[I].Z, 500.f + 8.f - 100.f, 0.01f));
		TestTrue(TEXT("UVs are world metres/10 (tangent space is defined)"), S.UVs[I].X >= 0.f && S.UVs[I].Y >= 0.f);
	}
	for (int32 T = 0; T < S.NumTriangles(); ++T)
	{
		TestTrue(TEXT("faces up"), EngineFaceNormal(S, T).Z > 0.99f);
	}
	// Per-vertex heights are kept (a river profile), and a mismatched height array is rejected.
	FProjectATriSoup R;
	const TArray<double> Sloped = { 0.0, 0.0, 400.0, 400.0, 0.0 };
	ProjectAMesh::AddWaterSurface(R, Ring, Sloped, 0.0, FLinearColor::White, FVector::ZeroVector);
	float MaxZ = -1.f;
	for (const FVector3f& P : R.Positions) { MaxZ = FMath::Max(MaxZ, P.Z); }
	TestTrue(TEXT("per-vertex heights are kept"), FMath::IsNearlyEqual(MaxZ, 400.f, 0.01f));
	FProjectATriSoup Bad;
	TestEqual(TEXT("height array must match the ring"), ProjectAMesh::AddWaterSurface(Bad, Ring, TArray<double>{ 1.0 }, 0.0, FLinearColor::White, FVector::ZeroVector), 0);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAMeshBuildingDetailTest, "ProjectA.Mesh.BuildingDetail",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAMeshBuildingDetailTest::RunTest(const FString& Parameters)
{
	const TArray<FVector2D> Rect = { FVector2D(0, 0), FVector2D(1000, 0), FVector2D(1000, 600), FVector2D(0, 600) };
	bool bSawGable = false, bSawParapet = false;
	for (uint32 Seed = 0; Seed < 60; ++Seed)
	{
		FProjectATriSoup S;
		const int32 Tris = ProjectAMesh::AddBuildingDetail(S, Rect, 600.0, FLinearColor::White, FLinearColor::Red, FLinearColor::White, FVector::ZeroVector, Seed,
			FVector4f(0.f, (float)Seed, 0.f, 0.f));
		TestTrue(TEXT("detail adds triangles"), Tris > 0 && S.NumTriangles() == Tris);
		bool bTile = false;
		for (const FVector4f& E : S.Extras) { bTile |= E.Z == 2.f; }
		if (bTile)
		{
			bSawGable = true;
			int32 TileTris = 0, Soffit = 0;
			for (int32 T = 0; T < S.NumTriangles(); ++T)
			{
				TileTris += S.Extras[T * 3].Z == 2.f ? 1 : 0;
				Soffit += EngineFaceNormal(S, T).Z < -0.9f ? 1 : 0;
			}
			TestTrue(TEXT("gable or hip: 4 slopes, plus end triangles (hip) or gable walls, plus a 2-triangle soffit"), TileTris >= 4 && Soffit == 2 && Tris >= 8);
			for (int32 T = 0; T < 4; ++T)
			{
				TestTrue(TEXT("roof slopes face up"), EngineFaceNormal(S, T).Z > 0.8f);
				for (int32 K = 0; K < 3; ++K) { TestTrue(TEXT("roof sits on the walls"), S.Positions[T * 3 + K].Z >= 600.f); }
			}
		}
		else
		{
			bSawParapet = true;
			TestTrue(TEXT("parapet has 4 triangles per edge"), Tris >= 16);
		}
	}
	TestTrue(TEXT("both roof kinds occur"), bSawGable && bSawParapet);
	// An L-shaped footprint is not a rectangle: never a gable.
	const TArray<FVector2D> L = { FVector2D(0, 0), FVector2D(1200, 0), FVector2D(1200, 400), FVector2D(400, 400), FVector2D(400, 1200), FVector2D(0, 1200) };
	for (uint32 Seed = 0; Seed < 30; ++Seed)
	{
		FProjectATriSoup S;
		ProjectAMesh::AddBuildingDetail(S, L, 600.0, FLinearColor::White, FLinearColor::Red, FLinearColor::White, FVector::ZeroVector, Seed, FVector4f::Zero());
		for (const FVector4f& E : S.Extras) { TestTrue(TEXT("L shape gets no gable"), E.Z != 2.f); }
	}
	return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAMeshConcaveRoofTest, "ProjectA.Mesh.ConcaveRoof",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAMeshConcaveRoofTest::RunTest(const FString& Parameters)
{
	// A U-shaped block with a doubled vertex (the kind of footprint ear clipping gives up on) and a courtyard building:
	// every roof triangle must lie inside the footprint (the old centroid fan put roof sheets across the street).
	auto Inside = [](const TArray<FVector2D>& Ring, const FVector2D& P)
	{
		bool In = false;
		for (int32 I = 0, J = Ring.Num() - 1; I < Ring.Num(); J = I++)
		{
			if (((Ring[I].Y > P.Y) != (Ring[J].Y > P.Y)) && (P.X < (Ring[J].X - Ring[I].X) * (P.Y - Ring[I].Y) / (Ring[J].Y - Ring[I].Y) + Ring[I].X)) { In = !In; }
		}
		return In;
	};
	const TArray<FVector2D> U = { {0, 0}, {3000, 0}, {3000, 2000}, {2000, 2000}, {2000, 600}, {2000, 600}, {1000, 600}, {1000, 2000}, {0, 2000} };
	const TArray<TArray<FVector2D>> NoHoles;
	const TArray<FVector2D> Sq = { {0, 0}, {3000, 0}, {3000, 3000}, {0, 3000} };
	const TArray<TArray<FVector2D>> Court = { { {1000, 1000}, {2000, 1000}, {2000, 2000}, {1000, 2000} } };
	struct FCase { const TArray<FVector2D>* Outer; const TArray<TArray<FVector2D>>* Holes; double RoofArea; };
	for (const FCase& Case : { FCase{ &U, &NoHoles, 3000.0 * 2000.0 - 1000.0 * 1400.0 }, FCase{ &Sq, &Court, 3000.0 * 3000.0 - 1000.0 * 1000.0 } })
	{
		FProjectATriSoup S;
		ProjectAMesh::AddBuilding(S, *Case.Outer, *Case.Holes, 0.0, 900.0, FLinearColor::White, FLinearColor::Gray, FVector::ZeroVector, FVector4f(0, 0, 0, 0));
		double Area = 0.0;
		int32 Roof = 0;
		for (int32 T = 0; T < S.NumTriangles(); ++T)
		{
			const FVector3f& A = S.Positions[T * 3], & B = S.Positions[T * 3 + 1], & C = S.Positions[T * 3 + 2];
			if (A.Z < 899.f || B.Z < 899.f || C.Z < 899.f) { continue; }   // walls
			++Roof;
			const FVector2D Ctr((A.X + B.X + C.X) / 3.0, (A.Y + B.Y + C.Y) / 3.0);
			bool bOk = Inside(*Case.Outer, Ctr);
			for (const TArray<FVector2D>& H : *Case.Holes) { bOk &= !Inside(H, Ctr); }
			TestTrue(TEXT("roof triangle inside the footprint"), bOk);
			Area += FMath::Abs((B.X - A.X) * (C.Y - A.Y) - (C.X - A.X) * (B.Y - A.Y)) * 0.5;
		}
		TestTrue(TEXT("has a roof"), Roof > 0);
		TestTrue(TEXT("roof covers the footprint (minus courtyard), nothing more"), FMath::Abs(Area - Case.RoofArea) < 0.01 * Case.RoofArea);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAMeshJunctionTest, "ProjectA.Mesh.JunctionAndKerb",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAMeshJunctionTest::RunTest(const FString& Parameters)
{
	// junction surface: a 10 m square as two triangles plus one degenerate one (dropped), lifted 13 cm, UV in metres with width 2
	FProjectATriSoup S;
	const FVector Pivot(1000, 0, 0);
	const TArray<FVector> V = { FVector(0, 0, 50), FVector(1000, 0, 50), FVector(1000, 1000, 50), FVector(0, 1000, 50), FVector(500, 0, 50) };
	const TArray<int32> T = { 0, 1, 2, 0, 2, 3, 0, 4, 1 };
	TestEqual(TEXT("degenerate triangle dropped"), ProjectAMesh::AddFlatTriangles(S, V, T, 13.0, FLinearColor::Gray, Pivot, FVector4f(2.f, 1.f, 6.f, 0.f)), 2);
	for (int32 K = 0; K < S.NumTriangles(); ++K)
	{
		TestTrue(TEXT("surface faces up"), EngineFaceNormal(S, K).Z > 0.99f);
	}
	for (int32 K = 0; K < S.Positions.Num(); ++K)
	{
		TestTrue(TEXT("lifted"), FMath::IsNearlyEqual(S.Positions[K].Z, 63.f));
		TestTrue(TEXT("UV x * width = metres from pivot"), FMath::IsNearlyEqual(S.UVs[K].X * 2.f, S.Positions[K].X / 100.f, 1e-4f));
		TestTrue(TEXT("UV y * 4 = metres"), FMath::IsNearlyEqual(S.UVs[K].Y * 4.f, S.Positions[K].Y / 100.f, 1e-4f));
	}

	// kerb: a straight 2 m kerb = top (2 tris) + two faces (2 tris each); faces point away from the centreline
	FProjectATriSoup K;
	const TArray<FVector> P = { FVector(0, 0, 0), FVector(200, 0, 0) };
	TestEqual(TEXT("kerb triangles"), ProjectAMesh::AddKerb(K, P, 24.0, 15.0, 30.0, FLinearColor::Gray, FVector::ZeroVector, FVector4f(0.24f, 1.f, 8.f, 0.f)), 6);
	float MinZ = 1e9f, MaxZ = -1e9f, MaxY = 0.f;
	for (const FVector3f& Q : K.Positions) { MinZ = FMath::Min(MinZ, Q.Z); MaxZ = FMath::Max(MaxZ, Q.Z); MaxY = FMath::Max(MaxY, FMath::Abs(Q.Y)); }
	TestTrue(TEXT("kerb spans -30..15 cm"), FMath::IsNearlyEqual(MinZ, -30.f) && FMath::IsNearlyEqual(MaxZ, 15.f));
	TestTrue(TEXT("kerb 24 cm wide"), FMath::IsNearlyEqual(MaxY, 12.f));
	for (int32 Tri = 2; Tri < K.NumTriangles(); ++Tri)
	{
		const FVector3f N = EngineFaceNormal(K, Tri);
		const float Y = (K.Positions[Tri * 3].Y + K.Positions[Tri * 3 + 1].Y + K.Positions[Tri * 3 + 2].Y) / 3.f;
		TestTrue(TEXT("face points outwards"), FMath::Abs(N.Z) < 0.01f && N.Y * Y > 0.f);
	}
	return true;
}

#endif
