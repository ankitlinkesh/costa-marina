// Reference vectors generated with pyproj (EPSG:7755) through projecta_geo.crs, so C++ and Python agree.
#include "ProjectAGeoCoordinates.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

namespace
{
	struct FGeoVec
	{
		double Lon, Lat, E, N, K;
	};

	const FGeoVec GeoVectors[] = {
		{80.2707, 13.0827, 4029298.068141, 2808090.132128, 0.997990839},  // Chennai
		{80.1924, 12.6208, 4020893.297282, 2757040.922737, 0.999502589},  // Mahabalipuram
		{80.0, 24.0, 4000000.000000, 4000000.000000, 0.980533791},        // false origin
		{68.1, 23.7, 2811387.079241, 4017644.963361, 0.980546700},        // Kutch
		{97.4, 28.0, 5678036.911332, 4538629.956856, 0.982946741},        // Arunachal
		{93.84, 6.75, 5564899.533863, 2177412.195683, 1.024421141},       // Indira Point
		{77.2, 28.6, 3730600.613964, 4502945.319637, 0.983731309},        // Delhi
		{74.8, 34.1, 3522026.040823, 5112324.722051, 0.996343074},        // Srinagar
		{72.8777, 19.076, 3262657.989180, 3483398.477963, 0.984092398},   // Mumbai
	};
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAGeoProjectionTest, "ProjectA.Geo.Projection",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAGeoProjectionTest::RunTest(const FString& Parameters)
{
	for (const FGeoVec& V : GeoVectors)
	{
		const FVector2D EN = FProjectAMasterProjection::GeodeticToMaster(V.Lon, V.Lat);
		TestTrue(FString::Printf(TEXT("forward E at %.4f,%.4f: %.6f vs %.6f"), V.Lon, V.Lat, EN.X, V.E), FMath::Abs(EN.X - V.E) < 1e-3);
		TestTrue(FString::Printf(TEXT("forward N at %.4f,%.4f: %.6f vs %.6f"), V.Lon, V.Lat, EN.Y, V.N), FMath::Abs(EN.Y - V.N) < 1e-3);

		const FVector2D LL = FProjectAMasterProjection::MasterToGeodetic(V.E, V.N);
		TestTrue(FString::Printf(TEXT("inverse lon at %.4f: %.12f"), V.Lon, LL.X), FMath::Abs(LL.X - V.Lon) < 1e-8);
		TestTrue(FString::Printf(TEXT("inverse lat at %.4f: %.12f"), V.Lat, LL.Y), FMath::Abs(LL.Y - V.Lat) < 1e-8);

		const double K = FProjectAMasterProjection::ScaleFactor(V.Lat);
		TestTrue(FString::Printf(TEXT("scale at %.4f: %.9f vs %.9f"), V.Lat, K, V.K), FMath::Abs(K - V.K) < 1e-8);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAGeoUnrealTest, "ProjectA.Geo.UnrealRoundTrip",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAGeoUnrealTest::RunTest(const FString& Parameters)
{
	// chn_mah_proto origin and spawn landmark, from Data/Generated/unreal/chn_mah_proto/world.json
	FProjectAWorldOrigin O;
	O.Name = TEXT("chn_mah_proto");
	O.EastingM = 4020000.0;
	O.NorthingM = 2780000.0;

	const FVector Spawn = O.MasterToUnreal(4030669.416739002, 2804843.889284314, 4.477);
	TestTrue(TEXT("spawn X"), FMath::Abs(Spawn.X - 1066941.7) < 0.1);
	TestTrue(TEXT("spawn Y"), FMath::Abs(Spawn.Y - -2484388.9) < 0.1);
	TestTrue(TEXT("spawn Z"), FMath::Abs(Spawn.Z - 447.7) < 0.1);

	const FVector2D OriginLL = FProjectAMasterProjection::MasterToGeodetic(O.EastingM, O.NorthingM);
	TestTrue(TEXT("origin lon"), FMath::Abs(OriginLL.X - 80.18445068948535) < 1e-8);
	TestTrue(TEXT("origin lat"), FMath::Abs(OriginLL.Y - 12.828519325894792) < 1e-8);

	double MaxErr = 0.0;
	for (int32 I = 0; I <= 20; ++I)
	{
		const FVector U(-1000000.0 + I * 150000.0, -4000000.0 + I * 350000.0, 1234.5);
		const FVector G = O.UnrealToGeodetic(U);
		MaxErr = FMath::Max(MaxErr, (O.GeodeticToUnreal(G.X, G.Y, G.Z) - U).Size());
	}
	TestTrue(FString::Printf(TEXT("round trip max error %.3g cm"), MaxErr), MaxErr < 1e-3);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FProjectAGeoTileTest, "ProjectA.Geo.Tiles",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FProjectAGeoTileTest::RunTest(const FString& Parameters)
{
	// Marina Beach (E 4030669, N 2804844) lies in IN-L2-E0403-N0280.
	const FProjectATileKey K = FProjectATileKey::At(4030669.4, 2804843.9, 2);
	TestEqual(TEXT("marina L2"), K.Id(), FString(TEXT("IN-L2-E0403-N0280")));
	TestEqual(TEXT("marina L3"), FProjectATileKey::At(4030669.4, 2804843.9, 3).Id(), FString(TEXT("IN-L3-E08061-N05609")));
	TestEqual(TEXT("marina L1"), K.Parent().Id(), FString(TEXT("IN-L1-E0080-N0056")));

	FProjectATileKey P;
	TestTrue(TEXT("parse canonical"), FProjectATileKey::FromId(TEXT("IN-L2-E0402-N0280"), P));
	TestTrue(TEXT("parsed value"), P.Level == 2 && P.Col == 402 && P.Row == 280);
	TestFalse(TEXT("reject alias"), FProjectATileKey::FromId(TEXT("IN-TN-CHN-008"), P));
	TestTrue(TEXT("bounds"), P.BoundsM().Min.Equals(FVector2D(4020000.0, 2800000.0)) && P.BoundsM().Max.Equals(FVector2D(4030000.0, 2810000.0)));
	return true;
}

#endif
