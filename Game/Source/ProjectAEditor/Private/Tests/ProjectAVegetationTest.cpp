#include "ProjectAVegetation.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAVegetationMeshTest, "ProjectA.Mesh.Vegetation",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAVegetationMeshTest::RunTest(const FString& Parameters)
{
	// Expected rough size per species (cm): max height range, max horizontal reach.
	const FVector2f Height[ProjectAVegetation::NumSpecies] = { { 1100, 1900 }, { 1300, 2100 }, { 800, 1300 }, { 800, 1400 }, { 1200, 1700 }, { 80, 250 }, { 800, 1300 }, { 800, 1400 }, { 800, 1400 }, { 80, 250 }, { 650, 800 }, { 540, 680 }, { 150, 330 }, { 150, 330 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 300, 2300 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 },
		{ 50, 3200 } };
	for (int32 S = 0; S < ProjectAVegetation::NumSpecies; ++S)
	{
		FProjectATriSoup Soup;
		const int32 Tris = ProjectAVegetation::BuildSpecies(S, Soup);
		const FString Name = ProjectAVegetation::SpeciesName(S);
		TestTrue(Name + TEXT(" has triangles"), Tris > 50 && Tris < 30000);
		TestEqual(Name + TEXT(" soup consistent"), Soup.Normals.Num(), Soup.Positions.Num());
		TestEqual(Name + TEXT(" extras per vertex"), Soup.Extras.Num(), Soup.Positions.Num());
		FBox3f B(ForceInit);
		bool bUnit = true, bFinite = true;
		for (int32 I = 0; I < Soup.Positions.Num(); ++I)
		{
			B += Soup.Positions[I];
			bUnit &= FMath::IsNearlyEqual(Soup.Normals[I].Size(), 1.f, 1e-3f);
			bFinite &= !Soup.Positions[I].ContainsNaN();
		}
		TestTrue(Name + TEXT(" unit normals"), bUnit);
		TestTrue(Name + TEXT(" finite positions"), bFinite);
		TestTrue(Name + TEXT(" height in range"), B.Max.Z > Height[S].X && B.Max.Z < Height[S].Y);
		TestTrue(FString::Printf(TEXT("%s rooted near the pivot (box %s)"), *Name, *B.ToString()), (B.Min.Z > -100.f || S >= 50) && B.Min.Z < 120.f);
		TestTrue(Name + TEXT(" reach under 25 m"), FMath::Max(FMath::Abs(B.Min.X), FMath::Abs(B.Max.X)) < 2500.f);
	}
	FProjectATriSoup None;
	TestEqual(TEXT("unknown species adds nothing"), ProjectAVegetation::BuildSpecies(99, None), 0);
	return true;
}

#endif
