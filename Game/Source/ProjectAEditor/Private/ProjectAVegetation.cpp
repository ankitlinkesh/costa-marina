#include "ProjectAVegetation.h"

#include "Math/RandomStream.h"
#include "Misc/FileHelper.h"

namespace
{
	using namespace ProjectAVegetation;

	FVector4f PartExtra(EFoliagePart Part, float Param = 0.f) { return FVector4f((float)(uint8)Part, Param, 0.f, 0.f); }

	FLinearColor Srgb(uint8 R, uint8 G, uint8 B) { return FLinearColor::FromSRGBColor(FColor(R, G, B)); }

	/** Triangle with per-vertex normals; winding follows the average normal (same rule as FProjectATriSoup::AddTri). */
	void AddTriSmooth(FProjectATriSoup& Out, const FVector3f& A, const FVector3f& B, const FVector3f& C, const FVector3f& NA, const FVector3f& NB,
		const FVector3f& NC, const FLinearColor& Col, const FVector2f& UA, const FVector2f& UB, const FVector2f& UC, const FVector4f& Extra)
	{
		const int32 First = Out.Positions.Num();
		Out.AddTri(A, B, C, (NA + NB + NC).GetSafeNormal(), Col, UA, UB, UC, Extra);
		// AddTri may have swapped B and C; put the matching smooth normals back.
		const bool bSwapped = Out.Positions[First + 1] == C && !(B == C);
		Out.Normals[First + 0] = NA;
		Out.Normals[First + 1] = bSwapped ? NC : NB;
		Out.Normals[First + 2] = bSwapped ? NB : NC;
	}

	void AddQuad(FProjectATriSoup& Out, const FVector3f& P00, const FVector3f& P10, const FVector3f& P11, const FVector3f& P01,
		const FVector3f& N00, const FVector3f& N10, const FVector3f& N11, const FVector3f& N01, const FLinearColor& Col,
		const FVector2f& U00, const FVector2f& U10, const FVector2f& U11, const FVector2f& U01, const FVector4f& Extra)
	{
		AddTriSmooth(Out, P00, P10, P11, N00, N10, N11, Col, U00, U10, U11, Extra);
		AddTriSmooth(Out, P00, P11, P01, N00, N11, N01, Col, U00, U11, U01, Extra);
	}

	/** Smooth pseudo-noise on the unit sphere, roughly in [-1, 1]. */
	float SphereNoise(const FVector3f& D, uint32 Seed)
	{
		const float S = (float)(Seed % 97) * 0.37f;
		return 0.55f * FMath::Sin(3.1f * D.X + 1.7f + S) * FMath::Sin(2.7f * D.Y + 0.4f + 2.f * S) * FMath::Sin(3.3f * D.Z + 2.1f)
			+ 0.45f * FMath::Sin(6.3f * D.X + 4.1f * D.Y + 0.9f + S) * FMath::Sin(5.7f * D.Z - 2.9f * D.Y + 0.3f * S);
	}

	/** Palm frond: V-folded strip that arches out and droops. Base at P, horizontal direction Dir, start elevation in degrees. */
	void AddFrond(FProjectATriSoup& Out, const FVector3f& P, const FVector3f& Dir, float LengthCm, float ElevDeg, float DroopDeg,
		float WidthCm, float FoldDeg, const FLinearColor& Col)
	{
		constexpr int32 Seg = 10;
		const FVector3f Side = FVector3f::CrossProduct(FVector3f::UpVector, Dir).GetSafeNormal();
		const FVector4f Extra = PartExtra(EFoliagePart::PalmFrond);
		const float Fold = FMath::DegreesToRadians(FoldDeg);
		TArray<FVector3f> Spine, Up;
		FVector3f Cur = P;
		for (int32 I = 0; I <= Seg; ++I)
		{
			const float T = (float)I / Seg;
			const float A = FMath::DegreesToRadians(ElevDeg - DroopDeg * T * T);
			const FVector3f Tan = (Dir * FMath::Cos(A) + FVector3f::UpVector * FMath::Sin(A)).GetSafeNormal();
			Spine.Add(Cur);
			Up.Add(FVector3f::CrossProduct(Tan, Side).GetSafeNormal());  // the frond's upper side
			Cur += Tan * (LengthCm / Seg);
		}
		for (int32 I = 0; I < Seg; ++I)
		{
			const float T0 = (float)I / Seg, T1 = (float)(I + 1) / Seg;
			auto W = [WidthCm](float T) { return WidthCm * FMath::Pow(FMath::Max(FMath::Sin(PI * FMath::Clamp(0.12f + T * 0.88f, 0.f, 0.98f)), 0.f), 0.6f) * (T < 0.06f ? 0.2f : 1.f); };
			for (const float S : { -1.f, 1.f })
			{
				// each half rises from the rachis by the fold angle
				const FVector3f O0 = (Side * S * FMath::Cos(Fold) + Up[I] * FMath::Sin(Fold)) * W(T0);
				const FVector3f O1 = (Side * S * FMath::Cos(Fold) + Up[I + 1] * FMath::Sin(Fold)) * W(T1);
				const FVector3f N0 = (Up[I] * FMath::Cos(Fold) - Side * S * FMath::Sin(Fold)).GetSafeNormal();
				const FVector3f N1 = (Up[I + 1] * FMath::Cos(Fold) - Side * S * FMath::Sin(Fold)).GetSafeNormal();
				AddQuad(Out, Spine[I], Spine[I] + O0, Spine[I + 1] + O1, Spine[I + 1], N0, N0, N1, N1, Col,
					FVector2f(0.f, T0), FVector2f(S, T0), FVector2f(S, T1), FVector2f(0.f, T1), Extra);
			}
		}
	}

	/** One canopy card: a square near the crown surface, lit with the smooth outward crown normal so the whole canopy shades like one soft mass. */
	void AddLeafCard(FProjectATriSoup& Out, FRandomStream& R, const FVector3f& Centre, const FVector3f& CrownCentre, const FVector3f& CrownRadii,
		float Size, const FLinearColor& Col, float Style)
	{
		const FVector3f Outward = ((Centre - CrownCentre) / CrownRadii).GetSafeNormal();
		const FVector3f Rnd(R.FRandRange(-1.f, 1.f), R.FRandRange(-1.f, 1.f), R.FRandRange(-1.f, 1.f));
		FVector3f Plane = (Outward * 0.7f + FVector3f(0.f, 0.f, 0.45f) + Rnd * 0.5f).GetSafeNormal();
		const FVector3f Ref = FMath::Abs(Plane.Z) < 0.9f ? FVector3f::UpVector : FVector3f::ForwardVector;
		FVector3f A = FVector3f::CrossProduct(Ref, Plane).GetSafeNormal();
		FVector3f B = FVector3f::CrossProduct(Plane, A);
		const float Roll = R.FRandRange(0.f, 2.f * PI);
		const FVector3f A2 = A * FMath::Cos(Roll) + B * FMath::Sin(Roll), B2 = B * FMath::Cos(Roll) - A * FMath::Sin(Roll);
		const float Half = Size * 0.5f * R.FRandRange(0.8f, 1.2f);
		const FVector3f P00 = Centre - A2 * Half - B2 * Half, P10 = Centre + A2 * Half - B2 * Half, P11 = Centre + A2 * Half + B2 * Half, P01 = Centre - A2 * Half + B2 * Half;
		const FVector3f Shape = (Outward * 0.8f + Plane * 0.2f).GetSafeNormal();
		AddQuad(Out, P00, P10, P11, P01, Shape, Shape, Shape, Shape, Col, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), FVector2f(0, 1), PartExtra(EFoliagePart::LeafCard, Style));
	}

	/** Fills the shell of an ellipsoid with cards. Cards deeper in the crown are darker; the top catches more light. BloomFrac of them are blossom clusters in BloomCol. */
	void ScatterCrown(FProjectATriSoup& Out, FRandomStream& R, const FVector3f& Centre, const FVector3f& Radii, float ZMin, int32 Count, float Size,
		const FLinearColor& LeafCol, const FLinearColor& BloomCol, float BloomFrac)
	{
		for (int32 I = 0; I < Count; ++I)
		{
			FVector3f D;
			do { D = FVector3f(R.FRandRange(-1.f, 1.f), R.FRandRange(-1.f, 1.f), R.FRandRange(-1.f, 1.f)); } while (D.SizeSquared() > 1.f || D.SizeSquared() < 0.05f);
			D.Normalize();
			const float Depth = FMath::Pow(R.FRand(), 0.45f);                       // 0 deep .. 1 on the surface, most cards near the surface
			const float F = 0.5f + 0.5f * Depth;
			FVector3f P = Centre + D * Radii * F;
			if (P.Z < ZMin) { P.Z = ZMin + (ZMin - P.Z) * 0.25f; }
			const bool bBloom = R.FRand() < BloomFrac;
			FLinearColor C = bBloom ? BloomCol : LeafCol;
			const float Lit = (0.52f + 0.48f * Depth) * (0.92f + 0.14f * D.Z) * R.FRandRange(0.88f, 1.12f);
			C = FLinearColor(C.R * Lit, C.G * Lit * R.FRandRange(0.96f, 1.06f), C.B * Lit, 1.f);
			AddLeafCard(Out, R, P, Centre, Radii, Size, C, bBloom ? 1.f : 0.f);
		}
	}

	int32 BuildCoconut(FProjectATriSoup& Out, uint32 Seed, float HeightCm, float Lean, int32 NumFronds)
	{
		const int32 Before = Out.NumTriangles();
		FRandomStream R(Seed);
		const FLinearColor Bark = Srgb(122, 110, 94), Frond = Srgb(78, 112, 38), Old = Srgb(120, 118, 50), Nut = Srgb(96, 104, 34);
		// Curved trunk: leans out, then bends back up towards the light.
		TArray<FVector3f> Path;
		TArray<float> Radii;
		constexpr int32 Seg = 12;
		for (int32 I = 0; I <= Seg; ++I)
		{
			const float T = (float)I / Seg;
			const float Off = Lean * HeightCm * (0.55f * T * T - 0.15f * T * T * T);
			Path.Add(FVector3f(Off, 0.f, HeightCm * T));
			Radii.Add(FMath::Lerp(22.f, 13.f, FMath::Sqrt(T)) * (I == 0 ? 1.35f : 1.f));
		}
		AddTube(Out, Path, Radii, 8, Bark, PartExtra(EFoliagePart::Bark, HeightCm / 25.f));
		const FVector3f Top = Path.Last();
		// crown: young fronds up, old fronds drooping, a few dead ones hanging
		for (int32 I = 0; I < NumFronds; ++I)
		{
			const float Az = I * 137.5f + R.FRandRange(-12.f, 12.f);
			const FVector3f Dir(FMath::Cos(FMath::DegreesToRadians(Az)), FMath::Sin(FMath::DegreesToRadians(Az)), 0.f);
			const float Age = (float)(I % 3) / 2.f + R.FRandRange(-0.15f, 0.15f);  // 0 young .. 1 old
			const float Elev = FMath::Lerp(55.f, -5.f, Age);
			const float Len = R.FRandRange(420.f, 520.f) * FMath::Lerp(0.85f, 1.f, Age);
			const FLinearColor C = Age > 0.9f ? Old : Frond;
			AddFrond(Out, Top + Dir * 10.f, Dir, Len, Elev, FMath::Lerp(55.f, 95.f, Age), 95.f, 28.f, C);
		}
		for (int32 I = 0; I < 7; ++I)
		{
			const float Az = R.FRandRange(0.f, 2.f * PI);
			const FVector3f C = Top + FVector3f(FMath::Cos(Az) * 26.f, FMath::Sin(Az) * 26.f, -35.f - R.FRandRange(0.f, 25.f));
			AddBlob(Out, C, FVector3f(13.f, 13.f, 15.f), 1, 0.f, Seed + I, Nut, PartExtra(EFoliagePart::Solid));
		}
		return Out.NumTriangles() - Before;
	}

	/** Shade tree: short trunk splitting into limbs, broad clumpy canopy (rain tree / neem / banyan type). */
	int32 BuildBroadleaf(FProjectATriSoup& Out, uint32 Seed, float CrownRadius, float CrownBase, float CrownTop, int32 NumClumps,
		const FLinearColor& Leaf, const FLinearColor& Core)
	{
		const int32 Before = Out.NumTriangles();
		FRandomStream R(Seed);
		const FLinearColor Bark = Srgb(88, 80, 70);
		const float TrunkTop = CrownBase * 0.62f;
		AddTube(Out, TArray<FVector3f>{ FVector3f(0, 0, -30), FVector3f(4, -3, TrunkTop * 0.5f), FVector3f(0, 0, TrunkTop) }, TArray<float>{ 42.f, 34.f, 30.f }, 9, Bark,
			PartExtra(EFoliagePart::Bark, 0.f));
		const FVector3f Fork(0, 0, TrunkTop);
		const int32 Limbs = 4;
		for (int32 I = 0; I < Limbs; ++I)
		{
			const float Az = I * (2.f * PI / Limbs) + R.FRandRange(-0.4f, 0.4f);
			const FVector3f End(FMath::Cos(Az) * CrownRadius * 0.55f, FMath::Sin(Az) * CrownRadius * 0.55f, CrownBase + (CrownTop - CrownBase) * 0.35f);
			const FVector3f Mid = FMath::Lerp(Fork, End, 0.5f) + FVector3f(0, 0, 60.f);
			AddTube(Out, TArray<FVector3f>{ Fork, Mid, End }, TArray<float>{ 22.f, 15.f, 8.f }, 6, Bark, PartExtra(EFoliagePart::Bark, 0.f));
		}
		// Canopy: a dark core mass wrapped in several hundred leaf cards (blossom clusters mixed in for flowering species).
		const bool bFlowering = !Leaf.Equals(Core, 0.01f);
		const float Zc = CrownBase + (CrownTop - CrownBase) * 0.45f;
		const FVector3f Rad(CrownRadius * 0.95f, CrownRadius * 0.95f, (CrownTop - CrownBase) * 0.55f);
		AddBlob(Out, FVector3f(0.f, 0.f, Zc), Rad * 0.62f, 2, 0.12f, Seed, Core, PartExtra(EFoliagePart::LeafCore));
		const FLinearColor Green = bFlowering ? Core : Leaf;
		ScatterCrown(Out, R, FVector3f(0.f, 0.f, Zc), Rad, CrownBase * 0.9f, NumClumps * 28, FMath::Clamp(CrownRadius * 0.23f, 80.f, 160.f), Green, Leaf, bFlowering ? 0.6f : 0.f);
		return Out.NumTriangles() - Before;
	}

	/** Boulder: a bumpy main mass with a smaller one leaning against it, in a rock colour. Plain colours (Solid part). */
	int32 BuildRock(FProjectATriSoup& Out, uint32 Seed, const FLinearColor& Main, const FLinearColor& Alt)
	{
		const int32 Before = Out.NumTriangles();
		AddBlob(Out, FVector3f(0, 0, 85.f), FVector3f(190.f, 150.f, 125.f), 3, 0.28f, Seed, Main, PartExtra(EFoliagePart::Solid));
		AddBlob(Out, FVector3f(140.f, 60.f, 70.f), FVector3f(110.f, 90.f, 80.f), 2, 0.3f, Seed * 3 + 1, Alt, PartExtra(EFoliagePart::Solid));
		return Out.NumTriangles() - Before;
	}

	/** Street lamp: slim pole with a curved arm reaching over the road (+X) and a lamp head. Plain colours only (Solid part). */
	int32 BuildLampPost(FProjectATriSoup& Out, uint32 Seed)
	{
		const int32 Before = Out.NumTriangles();
		FRandomStream R(Seed);
		const FLinearColor Metal = Srgb(58, 62, 66), Head = Srgb(210, 206, 190);
		const float H = 640.f;
		AddTube(Out, TArray<FVector3f>{ FVector3f(0, 0, 0), FVector3f(0, 0, 40.f), FVector3f(0, 0, H) }, TArray<float>{ 12.f, 7.f, 4.5f }, 8, Metal, PartExtra(EFoliagePart::Solid));
		AddTube(Out, TArray<FVector3f>{ FVector3f(0, 0, H), FVector3f(40.f, 0, H + 30.f), FVector3f(95.f, 0, H + 28.f), FVector3f(150.f, 0, H + 8.f) },
			TArray<float>{ 4.f, 3.4f, 3.f, 2.8f }, 6, Metal, PartExtra(EFoliagePart::Solid));
		AddTube(Out, TArray<FVector3f>{ FVector3f(138.f, 0, H + 10.f), FVector3f(172.f, 0, H + 6.f) }, TArray<float>{ 11.f, 9.f }, 8, Head, PartExtra(EFoliagePart::Solid));
		return Out.NumTriangles() - Before;
	}

	/** Festival bunting across a street: a pole at each end (x = -500 and +500, 10 m apart at scale 1), a sagging string, and flags. */
	int32 BuildBunting(FProjectATriSoup& Out, uint32 Seed)
	{
		const int32 Before = Out.NumTriangles();
		FRandomStream R(Seed);
		const FLinearColor Pole = Srgb(150, 120, 80), String = Srgb(220, 200, 170);
		const FLinearColor Flags[] = { Srgb(240, 150, 30), Srgb(210, 40, 110), Srgb(30, 170, 170), Srgb(60, 150, 70), Srgb(245, 240, 225), Srgb(215, 50, 40), Srgb(250, 205, 40) };
		const float PoleH = 560.f, Sag = 70.f, Half = 500.f;
		for (const float X : { -Half, Half })
		{
			AddTube(Out, TArray<FVector3f>{ FVector3f(X, 0, 0), FVector3f(X, 0, PoleH * 0.5f), FVector3f(X, 0, PoleH + 15.f) }, TArray<float>{ 7.f, 5.f, 3.5f }, 6, Pole, PartExtra(EFoliagePart::Solid));
		}
		auto Z = [&](float X) { const float T = X / Half; return PoleH - Sag * (1.f - T * T); };
		TArray<FVector3f> Path;
		TArray<float> Radii;
		for (int32 I = 0; I <= 20; ++I)
		{
			const float X = -Half + 2.f * Half * I / 20.f;
			Path.Add(FVector3f(X, 0, Z(X)));
			Radii.Add(1.6f);
		}
		AddTube(Out, Path, Radii, 4, String, PartExtra(EFoliagePart::Solid));
		constexpr int32 NumFlags = 19;
		for (int32 I = 0; I < NumFlags; ++I)
		{
			const float X = -Half + 70.f + (2.f * Half - 140.f) * (I + 0.5f) / NumFlags;
			const float W = 24.f, Len = R.FRandRange(34.f, 42.f), Z0 = Z(X) - 1.f;
			const FLinearColor C = Flags[(I + (int32)(Seed % 7)) % UE_ARRAY_COUNT(Flags)];
			const FVector3f A(X - W * 0.5f, 0, Z0), B(X + W * 0.5f, 0, Z0), T(X, 0, Z0 - Len);
			Out.AddTri(A, B, T, FVector3f(0, -1, 0), C, FVector2f(0, 0), FVector2f(1, 0), FVector2f(0.5f, 1), PartExtra(EFoliagePart::Solid));
			Out.AddTri(A, T, B, FVector3f(0, 1, 0), C, FVector2f(0, 0), FVector2f(0.5f, 1), FVector2f(1, 0), PartExtra(EFoliagePart::Solid));
		}
		return Out.NumTriangles() - Before;
	}

	/** Casuarina: tall straight stem, narrow open crown of drooping, wispy needle-like branchlets. */
	int32 BuildCasuarina(FProjectATriSoup& Out, uint32 Seed)
	{
		const int32 Before = Out.NumTriangles();
		FRandomStream R(Seed);
		const float H = 1500.f;
		AddTube(Out, TArray<FVector3f>{ FVector3f(0, 0, -20), FVector3f(6, 0, H * 0.5f), FVector3f(0, 4, H) }, TArray<float>{ 16.f, 11.f, 3.f }, 6, Srgb(100, 88, 76),
			PartExtra(EFoliagePart::Bark, 0.f));
		const FLinearColor Needle = Srgb(84, 104, 66), Dry = Srgb(110, 112, 76);
		constexpr int32 Branches = 84;
		for (int32 I = 0; I < Branches; ++I)
		{
			const float T = FMath::Pow((float)I / (Branches - 1), 0.8f);
			const float Z = FMath::Lerp(H * 0.30f, H * 0.99f, T);
			const float Reach = FMath::Lerp(260.f, 60.f, T) * R.FRandRange(0.75f, 1.15f);
			const float Az = FMath::DegreesToRadians(I * 137.5f + R.FRandRange(-20.f, 20.f));
			const FVector3f Dir(FMath::Cos(Az), FMath::Sin(Az), 0.f);
			const FVector3f Base = FVector3f(6.f * (1.f - T), 0.f, Z) + Dir * 5.f;
			AddFrond(Out, Base, Dir, Reach * 1.2f, R.FRandRange(15.f, 35.f), R.FRandRange(70.f, 110.f), R.FRandRange(26.f, 38.f), 12.f,
				R.FRand() < 0.2f ? Dry : Needle);
		}
		return Out.NumTriangles() - Before;
	}
	int32 BuildShrub(FProjectATriSoup& Out, uint32 Seed, const FLinearColor& Leaf, const FLinearColor& Core)
	{
		const int32 Before = Out.NumTriangles();
		FRandomStream R(Seed);
		// Leaf and Core colours come from the caller (flowering shrubs reuse this shape).
		const bool bFlowering = !Leaf.Equals(Core, 0.01f);
		AddBlob(Out, FVector3f(0.f, 0.f, 48.f), FVector3f(90.f, 90.f, 58.f), 1, 0.1f, Seed, Core, PartExtra(EFoliagePart::LeafCore));
		ScatterCrown(Out, R, FVector3f(0.f, 0.f, 50.f), FVector3f(110.f, 110.f, 72.f), 8.f, 90, 62.f, bFlowering ? Core : Leaf, Leaf, bFlowering ? 0.65f : 0.f);
		return Out.NumTriangles() - Before;
	}

	FString GTreeDir;

	/** Blender-built tree (OBJ in cm, per-vertex normals and UVs). The material name decides the part: bark_*, leafN_*, bloomN_*, frond_*, solid_* + a sRGB hex colour. */
	bool LoadTreeObj(const TCHAR* Prefix, int32 Index, FProjectATriSoup& Out)
	{
		if (GTreeDir.IsEmpty()) { return false; }
		TArray<FString> Lines;
		if (!FFileHelper::LoadFileToStringArray(Lines, *(GTreeDir / FString::Printf(TEXT("%s_%02d.obj"), Prefix, Index)))) { return false; }
		TArray<FVector3f> P, N;
		TArray<FVector2f> T;
		FVector4f Extra = PartExtra(EFoliagePart::Solid);
		FLinearColor Col = Srgb(90, 110, 50);
		for (const FString& L : Lines)
		{
			if (L.StartsWith(TEXT("v ")) || L.StartsWith(TEXT("vn ")) || L.StartsWith(TEXT("vt ")))
			{
				TArray<FString> W;
				L.ParseIntoArray(W, TEXT(" "), true);
				if (L.StartsWith(TEXT("vt "))) { if (W.Num() >= 3) { T.Add(FVector2f(FCString::Atof(*W[1]), FCString::Atof(*W[2]))); } }
				else if (W.Num() >= 4) { (L.StartsWith(TEXT("vn ")) ? N : P).Add(FVector3f(FCString::Atof(*W[1]), FCString::Atof(*W[2]), FCString::Atof(*W[3]))); }
			}
			else if (L.StartsWith(TEXT("usemtl ")))
			{
				FString Name = L.Mid(7).TrimStartAndEnd(), Head, Hex;
				if (!Name.Split(TEXT("_"), &Head, &Hex)) { Head = Name; Hex = TEXT("5a6e32"); }
				Col = FLinearColor::FromSRGBColor(FColor::FromHex(Hex));
				if (Head.StartsWith(TEXT("bark"))) { Extra = PartExtra(EFoliagePart::Bark, (float)FCString::Atoi(*Head.Mid(4))); }   // bark<rings>: leaf-scar rings (palms)
				else if (Head.StartsWith(TEXT("frond"))) { Extra = PartExtra(EFoliagePart::PalmFrond); }
				else if (Head.StartsWith(TEXT("leaf")) || Head.StartsWith(TEXT("bloom"))) { Extra = PartExtra(EFoliagePart::LeafCard, (float)FCString::Atoi(*Head.Right(1))); }
				else { Extra = PartExtra(EFoliagePart::Solid, Head.StartsWith(TEXT("solid")) ? (float)FCString::Atoi(*Head.Mid(5)) / 100.f : 0.f); }
			}
			else if (L.StartsWith(TEXT("f ")))
			{
				TArray<FString> W;
				L.ParseIntoArray(W, TEXT(" "), true);
				if (W.Num() < 4) { continue; }
				int32 Vi[3], Ti[3], Ni[3];
				bool bOk = true;
				for (int32 K = 0; K < 3; ++K)
				{
					TArray<FString> I;
					W[K + 1].ParseIntoArray(I, TEXT("/"), false);
					if (I.Num() < 3) { bOk = false; break; }
					Vi[K] = FCString::Atoi(*I[0]) - 1; Ti[K] = FCString::Atoi(*I[1]) - 1; Ni[K] = FCString::Atoi(*I[2]) - 1;
					bOk &= P.IsValidIndex(Vi[K]) && T.IsValidIndex(Ti[K]) && N.IsValidIndex(Ni[K]);
				}
				if (!bOk) { continue; }
				FVector4f E = Extra;
				if (E.X == (float)(uint8)EFoliagePart::LeafCard)
				{
					// card id 0..15 in the fraction of the style (M_Foliage seeds each card's leaf layout with it). Both triangles of a card
					// start at the card's first corner (tree_lib.Mesh.quad), so they get the same id.
					const FVector3f& C0 = P[Vi[0]];
					const uint32 Hash = (uint32)FMath::FloorToInt(C0.X * 0.73f) * 73856093u ^ (uint32)FMath::FloorToInt(C0.Y * 0.73f) * 19349663u
						^ (uint32)FMath::FloorToInt(C0.Z * 0.73f) * 83492791u;
					E.Y = FMath::FloorToFloat(E.Y) + (float)((Hash >> 7) % 16u) / 16.f;
				}
				AddTriSmooth(Out, P[Vi[0]], P[Vi[1]], P[Vi[2]], N[Ni[0]].GetSafeNormal(), N[Ni[1]].GetSafeNormal(), N[Ni[2]].GetSafeNormal(), Col,
					T[Ti[0]], T[Ti[1]], T[Ti[2]], E);
			}
		}
		return Out.NumTriangles() > 0;
	}
}

namespace ProjectAVegetation
{
	void SetTreeDirectory(const FString& Dir) { GTreeDir = Dir; }

	float TrunkRadiusCm(int32 Species)
	{
		static const float Radii[NumSpecies] = { 20.f, 20.f, 38.f, 30.f, 15.f, 0.f, 38.f, 30.f, 30.f, 0.f, 9.f, 0.f, 120.f, 120.f,
			34.f, 28.f, 38.f, 36.f, 46.f, 60.f, 30.f, 30.f, 22.f, 20.f, 19.f, 26.f, 8.f, 18.f, 34.f, 26.f, 24.f, 30.f, 24.f, 0.f,
			0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f, 0.f,
			0.f, 0.f, 0.f, 0.f, 0.f, 0.f };
		if (Species >= FirstTreeV2 && Species < NumSpecies)
		{
			// coconut, palmyra, neem, rain tree, banyan, mango, gulmohar, ashoka, tamarind, peepal, jamun, pongamia, copperpod, casuarina
			// (trees_v2.py COLLIDE_CM)
			static const float V2[TreeV2Families] = { 18.f, 30.f, 26.f, 48.f, 60.f, 32.f, 30.f, 16.f, 50.f, 55.f, 30.f, 26.f, 32.f, 14.f };
			return V2[FMath::Clamp((Species - FirstTreeV2) / TreeV2Variants, 0, TreeV2Families - 1)];
		}
		return Species >= 0 && Species < NumSpecies ? Radii[Species] : 0.f;
	}

	const TCHAR* SpeciesName(int32 Species)
	{
		static const TCHAR* Names[NumSpecies] = { TEXT("CoconutA"), TEXT("CoconutB"), TEXT("BroadleafA"), TEXT("BroadleafB"), TEXT("Casuarina"), TEXT("Shrub"),
				TEXT("FlameTree"), TEXT("Jacaranda"), TEXT("GoldenShower"), TEXT("Bougainvillea"), TEXT("LampPost"), TEXT("Bunting"), TEXT("RockA"), TEXT("RockB"),
				TEXT("TreeMango"), TEXT("TreeNeem"), TEXT("TreeTamarind"), TEXT("TreePeepal"), TEXT("TreeRainTree"), TEXT("TreeBanyan"), TEXT("TreeJamun"), TEXT("TreePongamia"),
				TEXT("TreeAshoka"), TEXT("TreeCoconutC"), TEXT("TreeCoconutD"), TEXT("TreePalmyra"), TEXT("TreeAreca"), TEXT("TreeCasuarinaB"), TEXT("TreeGulmohar"),
				TEXT("TreeJacaranda"), TEXT("TreeGoldenShower"), TEXT("TreeCopperpod"), TEXT("TreeFrangipani"), TEXT("TreeBanana"),
				TEXT("PropHatchWhite"), TEXT("PropHatchRed"), TEXT("PropSedanSilver"), TEXT("PropSedanBlue"), TEXT("PropSuvGrey"), TEXT("PropAutoRickshaw"), TEXT("PropMotorcycle"),
				TEXT("PropCityBus"), TEXT("PropUtilitySpan"), TEXT("PropUtilitySpanTransformer"), TEXT("PropBusShelter"), TEXT("PropHoarding"),
				TEXT("RailEmuCoach"), TEXT("RailExpressLoco"), TEXT("RailExpressCoach"), TEXT("RailMetroCar"), TEXT("RailStationPlatform"), TEXT("RailMetroStation") };
		if (Species >= FirstTreeV2 && Species < NumSpecies)
		{
			static TArray<FString> V2Names;
			if (V2Names.IsEmpty())
			{
				static const TCHAR* Fam[TreeV2Families] = { TEXT("Coconut"), TEXT("Palmyra"), TEXT("Neem"), TEXT("RainTree"), TEXT("Banyan"), TEXT("Mango"), TEXT("Gulmohar"),
					TEXT("Ashoka"), TEXT("Tamarind"), TEXT("Peepal"), TEXT("Jamun"), TEXT("Pongamia"), TEXT("Copperpod"), TEXT("Casuarina") };
				for (int32 I = 0; I < NumSpecies - FirstTreeV2; ++I)
				{
					V2Names.Add(FString::Printf(TEXT("V2%s%02d"), Fam[FMath::Min(I / TreeV2Variants, TreeV2Families - 1)], I % TreeV2Variants));
				}
			}
			return *V2Names[Species - FirstTreeV2];
		}
		return Species >= 0 && Species < NumSpecies && Names[Species] ? Names[Species] : TEXT("Unknown");
	}

	int32 BuildSpecies(int32 Species, FProjectATriSoup& Out)
	{
		switch (Species)
		{
		case 0: return BuildCoconut(Out, 11, 1250.f, 0.18f, 16);
		case 1: return BuildCoconut(Out, 12, 1500.f, 0.42f, 14);
		case 2: return BuildBroadleaf(Out, 21, 640.f, 380.f, 950.f, 13, Srgb(58, 86, 32), Srgb(58, 86, 32));   // wide umbrella (rain tree type)
		case 3: return BuildBroadleaf(Out, 22, 430.f, 300.f, 1000.f, 10, Srgb(66, 92, 40), Srgb(66, 92, 40));  // rounder, denser (neem type)
		case 4: return BuildCasuarina(Out, 41);
		case 5: return BuildShrub(Out, 51, Srgb(74, 96, 44), Srgb(74, 96, 44));
			// Flowering trees: the leaf shell carries the bloom colour, the inner canopy stays leaf green (seen through the shell's gaps).
			case 6: return BuildBroadleaf(Out, 23, 700.f, 360.f, 900.f, 14, Srgb(226, 66, 28), Srgb(54, 84, 34));    // flame tree / gulmohar: scarlet, wide flat crown
			case 7: return BuildBroadleaf(Out, 24, 520.f, 340.f, 1000.f, 12, Srgb(150, 112, 214), Srgb(60, 88, 40)); // jacaranda: lilac-purple
			case 8: return BuildBroadleaf(Out, 25, 480.f, 320.f, 950.f, 11, Srgb(226, 178, 48), Srgb(66, 92, 40));   // golden shower: warm yellow
			case 9: return BuildShrub(Out, 52, Srgb(214, 52, 128), Srgb(62, 88, 40));                                // bougainvillea: magenta
			case 10: return BuildLampPost(Out, 61);
			case 11: return BuildBunting(Out, 62);
			case 12: return BuildRock(Out, 71, Srgb(138, 128, 114), Srgb(124, 116, 104));   // warm grey granite
			case 13: return BuildRock(Out, 72, Srgb(156, 120, 92), Srgb(140, 108, 84));     // laterite-stained
		default: break;
		}
		if (Species >= FirstTreeV2 && Species < NumSpecies)
		{
			if (LoadTreeObj(TEXT("treev"), Species - FirstTreeV2, Out)) { return Out.NumTriangles(); }
			return BuildBroadleaf(Out, 300 + Species, 520.f, 330.f, 950.f, 10, Srgb(62, 92, 36), Srgb(62, 92, 36));   // stand-in if the OBJ is missing
		}
		if (Species >= 14 && Species < FirstTreeV2)
		{
			if (Species < 34 ? LoadTreeObj(TEXT("tree"), Species - 14, Out) : LoadTreeObj(TEXT("prop"), Species - 34, Out)) { return Out.NumTriangles(); }
			if (Species >= 34)
			{
				AddBlob(Out, FVector3f(0.f, 0.f, 70.f), FVector3f(200.f, 90.f, 70.f), 1, 0.f, (uint32)Species, Srgb(120, 124, 130), PartExtra(EFoliagePart::Solid, 0.4f));
				return Out.NumTriangles();
			}
			// stand-in when the Blender trees have not been built: a generic shade tree
			return BuildBroadleaf(Out, 200 + Species, 520.f, 330.f, 950.f, 10, Srgb(62, 92, 36), Srgb(62, 92, 36));
		}
		return 0;
	}

	void AddTube(FProjectATriSoup& Out, TConstArrayView<FVector3f> Path, TConstArrayView<float> Radii, int32 Sides, const FLinearColor& Color,
		const FVector4f& Extra)
	{
		const int32 N = Path.Num();
		if (N < 2 || Radii.Num() != N || Sides < 3)
		{
			return;
		}
		TArray<float> Along;
		Along.Add(0.f);
		for (int32 I = 1; I < N; ++I) { Along.Add(Along.Last() + FVector3f::Dist(Path[I - 1], Path[I])); }
		const float Total = FMath::Max(Along.Last(), 1.f);
		TArray<TArray<FVector3f>> Rings, Norms;
		for (int32 I = 0; I < N; ++I)
		{
			const FVector3f Tan = (Path[FMath::Min(I + 1, N - 1)] - Path[FMath::Max(I - 1, 0)]).GetSafeNormal();
			const FVector3f Ref = FMath::Abs(Tan.Z) < 0.9f ? FVector3f::UpVector : FVector3f::ForwardVector;
			const FVector3f A = FVector3f::CrossProduct(Ref, Tan).GetSafeNormal();
			const FVector3f B = FVector3f::CrossProduct(Tan, A);
			TArray<FVector3f>& Ring = Rings.AddDefaulted_GetRef();
			TArray<FVector3f>& Nr = Norms.AddDefaulted_GetRef();
			for (int32 S = 0; S <= Sides; ++S)
			{
				const float Ang = 2.f * PI * S / Sides;
				const FVector3f D = A * FMath::Cos(Ang) + B * FMath::Sin(Ang);
				Ring.Add(Path[I] + D * Radii[I]);
				Nr.Add(D);
			}
		}
		for (int32 I = 0; I + 1 < N; ++I)
		{
			const float V0 = Along[I] / Total, V1 = Along[I + 1] / Total;
			for (int32 S = 0; S < Sides; ++S)
			{
				const float U0 = (float)S / Sides, U1 = (float)(S + 1) / Sides;
				AddQuad(Out, Rings[I][S], Rings[I][S + 1], Rings[I + 1][S + 1], Rings[I + 1][S], Norms[I][S], Norms[I][S + 1], Norms[I + 1][S + 1],
					Norms[I + 1][S], Color, FVector2f(U0, V0), FVector2f(U1, V0), FVector2f(U1, V1), FVector2f(U0, V1), Extra);
			}
		}
	}

	void AddBlob(FProjectATriSoup& Out, const FVector3f& Center, const FVector3f& Radii, int32 Subdiv, float Bumpiness, uint32 Seed,
		const FLinearColor& Color, const FVector4f& Extra)
	{
		// icosahedron
		const float T = (1.f + FMath::Sqrt(5.f)) / 2.f;
		TArray<FVector3f> V = {
			{ -1, T, 0 }, { 1, T, 0 }, { -1, -T, 0 }, { 1, -T, 0 }, { 0, -1, T }, { 0, 1, T },
			{ 0, -1, -T }, { 0, 1, -T }, { T, 0, -1 }, { T, 0, 1 }, { -T, 0, -1 }, { -T, 0, 1 } };
		TArray<FIntVector> F = {
			{ 0, 11, 5 }, { 0, 5, 1 }, { 0, 1, 7 }, { 0, 7, 10 }, { 0, 10, 11 }, { 1, 5, 9 }, { 5, 11, 4 }, { 11, 10, 2 }, { 10, 7, 6 }, { 7, 1, 8 },
			{ 3, 9, 4 }, { 3, 4, 2 }, { 3, 2, 6 }, { 3, 6, 8 }, { 3, 8, 9 }, { 4, 9, 5 }, { 2, 4, 11 }, { 6, 2, 10 }, { 8, 6, 7 }, { 9, 8, 1 } };
		for (FVector3f& P : V) { P.Normalize(); }
		for (int32 L = 0; L < FMath::Clamp(Subdiv, 0, 3); ++L)
		{
			TMap<uint64, int32> Mid;
			auto MidPoint = [&](int32 A, int32 B)
			{
				const uint64 Key = ((uint64)FMath::Min(A, B) << 32) | (uint32)FMath::Max(A, B);
				if (const int32* Found = Mid.Find(Key)) { return *Found; }
				const int32 I = V.Add(((V[A] + V[B]) * 0.5f).GetSafeNormal());
				Mid.Add(Key, I);
				return I;
			};
			TArray<FIntVector> NF;
			for (const FIntVector& Tri : F)
			{
				const int32 A = MidPoint(Tri.X, Tri.Y), B = MidPoint(Tri.Y, Tri.Z), C = MidPoint(Tri.Z, Tri.X);
				NF.Append({ { Tri.X, A, C }, { Tri.Y, B, A }, { Tri.Z, C, B }, { A, B, C } });
			}
			F = MoveTemp(NF);
		}
		TArray<FVector3f> P, N;
		for (const FVector3f& D : V)
		{
			const float S = 1.f + Bumpiness * SphereNoise(D, Seed);
			P.Add(Center + D * Radii * S);
			N.Add((D / Radii).GetSafeNormal());  // ellipsoid normal
		}
		for (const FIntVector& Tri : F)
		{
			const FVector2f UV(0.f, 0.f);
			AddTriSmooth(Out, P[Tri.X], P[Tri.Y], P[Tri.Z], N[Tri.X], N[Tri.Y], N[Tri.Z], Color, UV, UV, UV, Extra);
		}
	}
}
