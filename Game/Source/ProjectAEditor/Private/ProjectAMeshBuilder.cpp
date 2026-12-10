#include "ProjectAMeshBuilder.h"
#include "CompGeom/PolygonTriangulation.h"
#include "ConstrainedDelaunay2.h"
#include "Curve/GeneralPolygon2.h"

void FProjectATriSoup::AddTri(const FVector3f& A, const FVector3f& B, const FVector3f& C, const FVector3f& N, const FLinearColor& Col,
	const FVector2f& UA, const FVector2f& UB, const FVector2f& UC, const FVector4f& Extra)
{
	// Unreal renders clockwise triangles (viewed from the front) as front faces in its left-handed space.
	// Orient so that the geometric normal agrees with N.
	const FVector3f Geo = FVector3f::CrossProduct(B - A, C - A);
	const bool bFlip = FVector3f::DotProduct(Geo, N) > 0.f;
	Positions.Add(A);
	Positions.Add(bFlip ? C : B);
	Positions.Add(bFlip ? B : C);
	UVs.Add(UA);
	UVs.Add(bFlip ? UC : UB);
	UVs.Add(bFlip ? UB : UC);
	for (int32 I = 0; I < 3; ++I)
	{
		Normals.Add(N);
		Colors.Add(Col);
		Extras.Add(Extra);
	}
}

namespace
{
	TArray<FVector2D> OpenRing(TConstArrayView<FVector2D> Ring)
	{
		TArray<FVector2D> R(Ring.GetData(), Ring.Num());
		if (R.Num() > 1 && R[0].Equals(R.Last(), 0.01))
		{
			R.Pop();
		}
		// drop consecutive duplicates
		for (int32 I = R.Num() - 1; I > 0; --I)
		{
			if (R[I].Equals(R[I - 1], 0.01))
			{
				R.RemoveAt(I);
			}
		}
		return R;
	}

	void AddWalls(FProjectATriSoup& Out, const TArray<FVector2D>& Ring, bool bIsHole, double BaseZ, double TopZ,
		const FLinearColor& Color, const FVector& Pivot, int32& Tris, const FVector4f& Extra)
	{
		const int32 N = Ring.Num();
		if (N < 3)
		{
			return;
		}
		// Outward direction for an edge depends on the ring winding (and is reversed for holes).
		const double Area = ProjectAMesh::SignedArea(Ring);
		const double Side = (Area > 0.0 ? 1.0 : -1.0) * (bIsHole ? -1.0 : 1.0);
		const float H = (float)(TopZ - BaseZ);
		FVector4f WallExtra = Extra;
		WallExtra.W = (float)Side;   // direction of increasing UV.x along the wall = Side * (-N.y, N.x); used by the window interiors
		for (int32 I = 0; I < N; ++I)
		{
			const FVector2D P0 = Ring[I] - FVector2D(Pivot);
			const FVector2D P1 = Ring[(I + 1) % N] - FVector2D(Pivot);
			const FVector2D D = P1 - P0;
			const double Len = D.Size();
			if (Len < 1.0)
			{
				continue;
			}
			// For a ring with positive signed area (shoelace, X/Y as stored) the outward normal is (dy, -dx).
			const FVector3f Nrm = FVector3f(FVector2f(D.Y * Side, -D.X * Side) / (float)Len, 0.f);
			const float Z0 = (float)(BaseZ - Pivot.Z), Z1 = (float)(TopZ - Pivot.Z);
			const FVector3f A((float)P0.X, (float)P0.Y, Z0), B((float)P1.X, (float)P1.Y, Z0);
			const FVector3f C((float)P1.X, (float)P1.Y, Z1), Dd((float)P0.X, (float)P0.Y, Z1);
			const float U = (float)(Len / 300.0), V = H / 300.f; // ~3 m texture repeat
			Out.AddTri(A, B, C, Nrm, Color, FVector2f(0, V), FVector2f(U, V), FVector2f(U, 0), WallExtra);
			Out.AddTri(A, C, Dd, Nrm, Color, FVector2f(0, V), FVector2f(U, 0), FVector2f(0, 0), WallExtra);
			Tris += 2;
		}
	}
}

double ProjectAMesh::SignedArea(TConstArrayView<FVector2D> Ring)
{
	double A = 0.0;
	const int32 N = Ring.Num();
	for (int32 I = 0; I < N; ++I)
	{
		const FVector2D& P = Ring[I];
		const FVector2D& Q = Ring[(I + 1) % N];
		A += P.X * Q.Y - Q.X * P.Y;
	}
	return 0.5 * A;
}

int32 ProjectAMesh::AddRoadRibbon(FProjectATriSoup& Out, TConstArrayView<FVector> Points, double WidthCm, double ZOffsetCm,
	const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra, double SkirtCm)
{
	TArray<FVector> P;
	P.Reserve(Points.Num());
	for (const FVector& Pt : Points)
	{
		if (P.Num() == 0 || FVector2D::Distance(FVector2D(P.Last()), FVector2D(Pt)) > 1.0)
		{
			P.Add(Pt);
		}
	}
	if (P.Num() < 2)
	{
		return 0;
	}
	const double Half = WidthCm * 0.5;
	TArray<FVector3f> L, R, Out2D;
	TArray<float> Dist;
	double Acc = 0.0;
	for (int32 I = 0; I < P.Num(); ++I)
	{
		const FVector2D Prev = FVector2D(P[FMath::Max(I - 1, 0)]);
		const FVector2D Next = FVector2D(P[FMath::Min(I + 1, P.Num() - 1)]);
		FVector2D T = (Next - Prev).GetSafeNormal();
		if (I > 0)
		{
			Acc += FVector2D::Distance(FVector2D(P[I - 1]), FVector2D(P[I]));
		}
		// Mitre: scale the offset at joints so the ribbon keeps its width, capped for sharp turns.
		double Scale = 1.0;
		if (I > 0 && I < P.Num() - 1)
		{
			const FVector2D T0 = (FVector2D(P[I]) - FVector2D(P[I - 1])).GetSafeNormal();
			const double C = FVector2D::DotProduct(T0, T);
			Scale = 1.0 / FMath::Max(C, 0.5);
		}
		const FVector2D Nrm(-T.Y, T.X);
		const FVector Base = P[I] - Pivot + FVector(0, 0, ZOffsetCm);
		const FVector2D Off = Nrm * Half * Scale;
		L.Add(FVector3f((float)(Base.X + Off.X), (float)(Base.Y + Off.Y), (float)Base.Z));
		R.Add(FVector3f((float)(Base.X - Off.X), (float)(Base.Y - Off.Y), (float)Base.Z));
		Dist.Add((float)(Acc / 400.0));
		Out2D.Add(FVector3f((float)Nrm.X, (float)Nrm.Y, 0.f) * (float)Scale);
	}
	int32 Tris = 0;
	const FVector3f Up(0, 0, 1);
	for (int32 I = 0; I + 1 < P.Num(); ++I)
	{
		Out.AddTri(L[I], R[I], R[I + 1], Up, Color, FVector2f(0, Dist[I]), FVector2f(1, Dist[I]), FVector2f(1, Dist[I + 1]), Extra);
		Out.AddTri(L[I], R[I + 1], L[I + 1], Up, Color, FVector2f(0, Dist[I]), FVector2f(1, Dist[I + 1]), FVector2f(0, Dist[I + 1]), Extra);
		Tris += 2;
	}
	if (SkirtCm > 0.0)
	{
		// Sloped shoulders from each edge down below the terrain, so the raised ribbon blends in instead of showing a step.
		const float Drop = (float)(ZOffsetCm + 40.0);
		for (const float S : { 1.f, -1.f })
		{
			const TArray<FVector3f>& E = S > 0.f ? L : R;
			const float U = S > 0.f ? 0.f : 1.f;
			for (int32 I = 0; I + 1 < P.Num(); ++I)
			{
				const FVector3f O0 = Out2D[I] * S * (float)SkirtCm, O1 = Out2D[I + 1] * S * (float)SkirtCm;
				const FVector3f A = E[I], B = E[I + 1], C = E[I + 1] + O1 - FVector3f(0, 0, Drop), D = E[I] + O0 - FVector3f(0, 0, Drop);
				const FVector3f N = (Out2D[I].GetSafeNormal() * S * Drop + FVector3f(0, 0, (float)SkirtCm)).GetSafeNormal();
				Out.AddTri(A, B, C, N, Color, FVector2f(U, Dist[I]), FVector2f(U, Dist[I + 1]), FVector2f(U, Dist[I + 1]), Extra);
				Out.AddTri(A, C, D, N, Color, FVector2f(U, Dist[I]), FVector2f(U, Dist[I + 1]), FVector2f(U, Dist[I]), Extra);
				Tris += 2;
			}
		}
	}
	return Tris;
}

int32 ProjectAMesh::AddBuildingDetail(FProjectATriSoup& Out, TConstArrayView<FVector2D> OuterIn, double TopZ, const FLinearColor& WallColor,
	const FLinearColor& TileColor, const FLinearColor& TrimColor, const FVector& Pivot, uint32 Seed, const FVector4f& BaseExtra, double BaseZ)
{
	const TArray<FVector2D> Ring = OpenRing(OuterIn);
	const double SArea = SignedArea(Ring);
	const double Area = FMath::Abs(SArea);
	if (Ring.Num() < 3 || Area < 1.0e4)
	{
		return 0;
	}
	auto Rnd = [Seed](uint32 Salt)
	{
		uint32 X = Seed * 2654435761u + Salt * 40503u;
		X ^= X >> 15; X *= 2246822519u; X ^= X >> 13; X *= 3266489917u; X ^= X >> 16;
		return (float)(X & 0xFFFFFF) / (float)0x1000000;
	};
	// oriented bounding rectangle: the edge direction whose enclosing box is smallest
	double BestArea = TNumericLimits<double>::Max(), MinU = 0, MaxU = 0, MinV = 0, MaxV = 0;
	FVector2D BU(1, 0), BV(0, 1);
	for (int32 I = 0; I < Ring.Num(); ++I)
	{
		const FVector2D E = (Ring[(I + 1) % Ring.Num()] - Ring[I]).GetSafeNormal();
		if (E.IsNearlyZero()) { continue; }
		const FVector2D V(-E.Y, E.X);
		double U0 = 1e30, U1 = -1e30, V0 = 1e30, V1 = -1e30;
		for (const FVector2D& P : Ring)
		{
			const double Pu = FVector2D::DotProduct(P, E), Pv = FVector2D::DotProduct(P, V);
			U0 = FMath::Min(U0, Pu); U1 = FMath::Max(U1, Pu); V0 = FMath::Min(V0, Pv); V1 = FMath::Max(V1, Pv);
		}
		if ((U1 - U0) * (V1 - V0) < BestArea)
		{
			BestArea = (U1 - U0) * (V1 - V0); BU = E; BV = V; MinU = U0; MaxU = U1; MinV = V0; MaxV = V1;
		}
	}
	if (MaxV - MinV > MaxU - MinU)
	{
		Swap(BU, BV); Swap(MinU, MinV); Swap(MaxU, MaxV);
	}
	const double LenU = MaxU - MinU, LenV = MaxV - MinV;
	const double Fill = Area / BestArea;
	const bool bRect = Fill > 0.9 && BestArea < 6.0e6 && LenV > 350.0 && LenV < 1400.0 && LenU < 4000.0;   // pitched roofs only on clean rectangles
	const FVector2D PivotXY(Pivot.X, Pivot.Y);
	auto P3 = [&](double U, double V, double Z)
	{
		const FVector2D Q = BU * U + BV * V - PivotXY;
		return FVector3f((float)Q.X, (float)Q.Y, (float)(Z - Pivot.Z));
	};
	int32 Tris = 0;
	const FVector4f Tile(BaseExtra.X, BaseExtra.Y, 2.f, 0.f), Plain(BaseExtra.X, BaseExtra.Y, 1.f, 0.f);
	const float RoofKind = Rnd(1);   // < 0.30 gable, < 0.62 hip, else flat roof with parapet

	// Sunshades (chajjas) over every upper-floor window, found by the same per-metre layout as the wall material, and an awning over the shop front.
	auto AddFacadeDepth = [&]()
	{
		if (BaseZ < 0.0) { return; }
		const int32 Floors = FMath::RoundToInt((float)((TopZ - BaseZ) / 320.0));
		const double Side = SArea > 0.0 ? 1.0 : -1.0;
		const FVector3f Up(0, 0, 1), Down(0, 0, -1);
		if (Floors >= 2 && Floors <= 6)
		{
			auto V3 = [&](const FVector2D& Q, double Zv) { return FVector3f((float)(Q.X - Pivot.X), (float)(Q.Y - Pivot.Y), (float)(Zv - Pivot.Z)); };
			// A box standing out from the wall: base edge A-B on the wall, Depth along Nrm, from Z0 to Z1 (five faces; the wall hides the sixth).
			auto OutBox = [&](const FVector2D& A, const FVector2D& B, const FVector2D& N2, double Depth, double Z0, double Z1, const FLinearColor& Col)
			{
				const FVector2D A2 = A + N2 * Depth, B2 = B + N2 * Depth;
				const FVector2D Tn = (B - A).GetSafeNormal();
				const FVector3f N3((float)N2.X, (float)N2.Y, 0.f), L3((float)-Tn.X, (float)-Tn.Y, 0.f), R3((float)Tn.X, (float)Tn.Y, 0.f);
				const FVector2f U0(0, 0), U1(1, 0), U2(1, 1), U3(0, 1);
				Out.AddTri(V3(A2, Z0), V3(B2, Z0), V3(B2, Z1), N3, Col, U0, U1, U2, Plain);
				Out.AddTri(V3(A2, Z0), V3(B2, Z1), V3(A2, Z1), N3, Col, U0, U2, U3, Plain);
				Out.AddTri(V3(A, Z1), V3(B, Z1), V3(B2, Z1), Up, Col, U0, U1, U2, Plain);
				Out.AddTri(V3(A, Z1), V3(B2, Z1), V3(A2, Z1), Up, Col, U0, U2, U3, Plain);
				Out.AddTri(V3(A, Z0), V3(B2, Z0), V3(B, Z0), Down, Col, U0, U2, U1, Plain);
				Out.AddTri(V3(A, Z0), V3(A2, Z0), V3(B2, Z0), Down, Col, U0, U3, U2, Plain);
				Out.AddTri(V3(A, Z0), V3(A2, Z0), V3(A2, Z1), L3, Col, U0, U1, U2, Plain);
				Out.AddTri(V3(A, Z0), V3(A2, Z1), V3(A, Z1), L3, Col, U0, U2, U3, Plain);
				Out.AddTri(V3(B, Z0), V3(B2, Z0), V3(B2, Z1), R3, Col, U0, U1, U2, Plain);
				Out.AddTri(V3(B, Z0), V3(B2, Z1), V3(B, Z1), R3, Col, U0, U2, U3, Plain);
				Tris += 10;
			};
			const FLinearColor AcCol = FLinearColor::FromSRGBColor(FColor(214, 216, 214));
			for (int32 I = 0; I < Ring.Num(); ++I)
			{
				const FVector2D P0 = Ring[I], D = Ring[(I + 1) % Ring.Num()] - Ring[I];
				const double Len = D.Size();
				if (Len < 420.0) { continue; }
				const FVector2D T = D / Len, Nrm(D.Y * Side / Len, -D.X * Side / Len);
				const int32 Bays = FMath::FloorToInt((float)(Len / 300.0 - 0.83)) + 1;
				for (int32 K = 0; K < Bays; ++K)
				{
					const FVector2D E0 = P0 + T * ((K + 0.17) * 300.0), E1 = P0 + T * ((K + 0.83) * 300.0);
					const FVector2D F0 = E0 + Nrm * 40.0, F1 = E1 + Nrm * 40.0;
					const bool bBalcony = Rnd(100 + (uint32)(I * 53 + K)) < 0.14f;
					if (bBalcony)
					{
						// First-floor balcony: slab and a solid balustrade on three sides.
						const FVector2D BA = P0 + T * ((K + 0.06) * 300.0), BB = P0 + T * ((K + 0.94) * 300.0);
						const double Zf = BaseZ + 320.0;
						OutBox(BA, BB, Nrm, 110.0, Zf - 14.0, Zf, TrimColor);
						OutBox(BA + Nrm * 104.0, BB + Nrm * 104.0, Nrm, 6.0, Zf, Zf + 92.0, TrimColor);
						OutBox(BA, BA + Nrm * 104.0, -T, 6.0, Zf, Zf + 92.0, TrimColor);
						OutBox(BB, BB + Nrm * 104.0, T, 6.0, Zf, Zf + 92.0, TrimColor);
					}
					for (int32 F = 1; F < Floors; ++F)
					{
						if (bBalcony && F == 1) { continue; }
						const double Z = BaseZ + (F + 0.865) * 320.0, Th = 7.0;
						Out.AddTri(V3(E0, Z + Th), V3(E1, Z + Th), V3(F1, Z + Th), Up, TrimColor, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
						Out.AddTri(V3(E0, Z + Th), V3(F1, Z + Th), V3(F0, Z + Th), Up, TrimColor, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
						const FVector3f N3((float)Nrm.X, (float)Nrm.Y, 0.f);
						Out.AddTri(V3(F0, Z), V3(F1, Z), V3(F1, Z + Th), N3, TrimColor, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
						Out.AddTri(V3(F0, Z), V3(F1, Z + Th), V3(F0, Z + Th), N3, TrimColor, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
						Out.AddTri(V3(E0, Z), V3(F1, Z), V3(E1, Z), Down, TrimColor, FVector2f(0, 0), FVector2f(1, 1), FVector2f(1, 0), Plain);
						Out.AddTri(V3(E0, Z), V3(F0, Z), V3(F1, Z), Down, TrimColor, FVector2f(0, 0), FVector2f(0, 1), FVector2f(1, 1), Plain);
						Tris += 6;
						// a split air-conditioner under some windows
						if (!bBalcony && Rnd(300 + (uint32)(I * 71 + K * 7 + F)) < 0.07f)
						{
							const double Zw = BaseZ + F * 320.0 + 22.0;
							OutBox(P0 + T * ((K + 0.5) * 300.0 - 42.0), P0 + T * ((K + 0.5) * 300.0 + 42.0), Nrm, 26.0, Zw, Zw + 32.0, AcCol);
						}
					}
				}
			}
		}
		// Shop awning along one long side of a clean rectangle: one canvas bay per 3 m, alternating with cream stripes, small gaps between.
		if (Fill > 0.93 && bRect && LenU > 600.0 && Rnd(7) < 0.42)
		{
			static const FColor Awn[] = { FColor(196, 52, 44), FColor(30, 110, 132), FColor(224, 164, 38), FColor(54, 120, 70), FColor(150, 58, 110), FColor(214, 92, 40) };
			const FLinearColor AwnCol = FLinearColor::FromSRGBColor(Awn[(int32)(Rnd(8) * 5.99f)]), Cream = FLinearColor::FromSRGBColor(FColor(232, 226, 208));
			const double V = Rnd(9) < 0.5 ? MinV : MaxV, Dir = V == MinV ? -1.0 : 1.0;
			const double ZTop = BaseZ + 292.0, ZOut = BaseZ + 238.0, Reach = 120.0;
			const int32 NumBays = FMath::Max(1, FMath::FloorToInt((float)((LenU - 140.0) / 150.0)));
			const double BayW = (LenU - 140.0) / NumBays;
			const FVector2D Nw = BV * Dir;
			const FVector3f NSlope((float)Nw.X * 0.5f, (float)Nw.Y * 0.5f, 0.86f), NFront((float)Nw.X, (float)Nw.Y, 0.f);
			for (int32 K = 0; K < NumBays && K < 40; ++K)
			{
				const double U0 = MinU + 70.0 + K * BayW + 4.0, U1 = MinU + 70.0 + (K + 1) * BayW - 4.0;
				const FLinearColor Col = (K & 1) ? Cream : AwnCol;
				const FVector3f A = P3(U0, V, ZTop), B = P3(U1, V, ZTop), C = P3(U1, V + Dir * Reach, ZOut), Dd = P3(U0, V + Dir * Reach, ZOut);
				Out.AddTri(A, B, C, NSlope.GetSafeNormal(), Col, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
				Out.AddTri(A, C, Dd, NSlope.GetSafeNormal(), Col, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
				const FVector3f C2 = P3(U1, V + Dir * Reach, ZOut - 20.0), D2 = P3(U0, V + Dir * Reach, ZOut - 20.0);
				Out.AddTri(Dd, C, C2, NFront, Col * 0.85f, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
				Out.AddTri(Dd, C2, D2, NFront, Col * 0.85f, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
				Tris += 4;
			}
		}
	};

	if (bRect && RoofKind < 0.62f)
	{
		// Clay-tile roof, ridge along the long axis, eaves overhanging the walls: a gable (gable-end triangles on the walls) or a hip (four slopes).
		const bool bHip = RoofKind >= 0.30f;
		const double Ov = 45.0, Pitch = FMath::DegreesToRadians(24.0 + 8.0 * Rnd(2));
		const double Mid = 0.5 * (MinV + MaxV), Half = LenV * 0.5 + Ov, Rise = Half * FMath::Tan(Pitch);
		const double U0 = MinU - Ov, U1 = MaxU + Ov, Z0 = TopZ + 2.0;
		double RU0 = U0, RU1 = U1;
		if (bHip)
		{
			RU0 = U0 + Half; RU1 = U1 - Half;
			if (RU0 > RU1) { RU0 = RU1 = 0.5 * (U0 + U1); }
		}
		const FVector3f A0 = P3(U0, Mid - Half, Z0), A1 = P3(U1, Mid - Half, Z0), R0 = P3(RU0, Mid, Z0 + Rise), R1 = P3(RU1, Mid, Z0 + Rise);
		const FVector3f B0 = P3(U0, Mid + Half, Z0), B1 = P3(U1, Mid + Half, Z0);
		const float S = (float)FMath::Sin(Pitch), C = (float)FMath::Cos(Pitch);
		const FVector3f NA((float)(-BV.X) * S, (float)(-BV.Y) * S, C), NB((float)BV.X * S, (float)BV.Y * S, C);
		const float Cols = (float)((U1 - U0) / 22.0), Rows = (float)(Half / FMath::Cos(Pitch) / 26.0);
		// Tile coordinates follow the roof plane, so a hip's trapezoid keeps a straight tile grid across both of its triangles.
		const float CR0 = (float)((RU0 - U0) / 22.0), CR1 = (float)((RU1 - U0) / 22.0);
		const FVector2f T00(0, 0), T10(Cols, 0), T11(CR1, Rows), T01(CR0, Rows);
		Out.AddTri(A0, A1, R1, NA.GetSafeNormal(), TileColor, T00, T10, T11, Tile);
		Out.AddTri(B0, B1, R1, NB.GetSafeNormal(), TileColor, T00, T10, T11, Tile);
		Tris += 2;
		if (RU1 - RU0 > 1.0)
		{
			Out.AddTri(A0, R1, R0, NA.GetSafeNormal(), TileColor, T00, T11, T01, Tile);
			Out.AddTri(B0, R1, R0, NB.GetSafeNormal(), TileColor, T00, T11, T01, Tile);
			Tris += 2;
		}
		if (bHip)
		{
			const float EndCols = (float)(2.0 * Half / 22.0);
			const FVector3f NE0((float)(-BU.X) * S, (float)(-BU.Y) * S, C), NE1((float)BU.X * S, (float)BU.Y * S, C);
			Out.AddTri(A0, B0, R0, NE0.GetSafeNormal(), TileColor, FVector2f(0, 0), FVector2f(EndCols, 0), FVector2f(EndCols * 0.5f, Rows), Tile);
			Out.AddTri(B1, A1, R1, NE1.GetSafeNormal(), TileColor, FVector2f(0, 0), FVector2f(EndCols, 0), FVector2f(EndCols * 0.5f, Rows), Tile);
			Tris += 2;
		}
		else
		{
			const double GRise = LenV * 0.5 * FMath::Tan(Pitch);
			for (const double EndU : { MinU, MaxU })
			{
				const FVector2D Out2 = BU * (EndU == MinU ? -1.0 : 1.0);
				Out.AddTri(P3(EndU, MinV, TopZ), P3(EndU, MaxV, TopZ), P3(EndU, Mid, TopZ + GRise), FVector3f((float)Out2.X, (float)Out2.Y, 0.f), WallColor,
					FVector2f(0, 0), FVector2f(1, 0), FVector2f(0.5f, 1), Plain);
				++Tris;
			}
		}
		// Soffit: the underside of the overhang, so the eaves are never see-through from the street.
		const FVector3f Down(0, 0, -1);
		Out.AddTri(A0, B1, A1, Down, TrimColor * 0.8f, T00, T11, T10, Plain);
		Out.AddTri(A0, B0, B1, Down, TrimColor * 0.8f, T00, T01, T11, Plain);
		Tris += 2;
		AddFacadeDepth();
		return Tris;
	}

	// Flat roof: a parapet all round (outer and inner faces), and on some a water tank.
	AddWalls(Out, Ring, false, TopZ, TopZ + 55.0, TrimColor, Pivot, Tris, Plain);
	AddWalls(Out, Ring, true, TopZ, TopZ + 55.0, TrimColor, Pivot, Tris, Plain);
	if (bRect && Rnd(3) < 0.5 && LenU > 500.0)
	{
		const double Cu = 0.5 * (MinU + MaxU) + (Rnd(4) - 0.5) * LenU * 0.4, Cv = 0.5 * (MinV + MaxV) + (Rnd(5) - 0.5) * LenV * 0.3;
		const double Rad = 52.0, H = 115.0, Z0 = TopZ + 2.0;
		const FLinearColor Tank = FLinearColor::FromSRGBColor(FColor(176, 186, 196));
		constexpr int32 Sides = 10;
		for (int32 I = 0; I < Sides; ++I)
		{
			const double A0 = 2.0 * PI * I / Sides, A1 = 2.0 * PI * (I + 1) / Sides;
			const FVector3f B0 = P3(Cu + FMath::Cos(A0) * Rad, Cv + FMath::Sin(A0) * Rad, Z0), B1 = P3(Cu + FMath::Cos(A1) * Rad, Cv + FMath::Sin(A1) * Rad, Z0);
			const FVector3f T0 = P3(Cu + FMath::Cos(A0) * Rad, Cv + FMath::Sin(A0) * Rad, Z0 + H), T1 = P3(Cu + FMath::Cos(A1) * Rad, Cv + FMath::Sin(A1) * Rad, Z0 + H);
			const double Am = 0.5 * (A0 + A1);
			const FVector2D N2 = BU * FMath::Cos(Am) + BV * FMath::Sin(Am);
			const FVector3f N((float)N2.X, (float)N2.Y, 0.f);
			Out.AddTri(B0, B1, T1, N, Tank, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
			Out.AddTri(B0, T1, T0, N, Tank, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
			Out.AddTri(T0, T1, P3(Cu, Cv, Z0 + H + 8.0), FVector3f(0, 0, 1), Tank, FVector2f(0, 0), FVector2f(1, 0), FVector2f(0.5f, 1), Plain);
			Tris += 3;
		}
	}
	AddFacadeDepth();
	return Tris;
}

int32 ProjectAMesh::AddDeck(FProjectATriSoup& Out, TConstArrayView<FVector> Points, TConstArrayView<double> GroundZ, double WidthCm, double ThickCm,
	double ParapetCm, double PierSpacingCm, const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra)
{
	TArray<FVector> P;
	TArray<double> G;
	for (int32 I = 0; I < Points.Num(); ++I)
	{
		if (P.Num() == 0 || FVector2D::Distance(FVector2D(P.Last()), FVector2D(Points[I])) > 1.0)
		{
			P.Add(Points[I]);
			G.Add(GroundZ.IsValidIndex(I) ? GroundZ[I] : -1.0e7);
		}
	}
	if (P.Num() < 2) { return 0; }
	const double Half = WidthCm * 0.5;
	TArray<FVector2D> Lt, Rt, Nr;
	for (int32 I = 0; I < P.Num(); ++I)
	{
		const FVector2D Prev = FVector2D(P[FMath::Max(I - 1, 0)]), Next = FVector2D(P[FMath::Min(I + 1, P.Num() - 1)]);
		const FVector2D T = (Next - Prev).GetSafeNormal();
		double Scale = 1.0;
		if (I > 0 && I < P.Num() - 1)
		{
			const FVector2D T0 = (FVector2D(P[I]) - FVector2D(P[I - 1])).GetSafeNormal();
			Scale = 1.0 / FMath::Max(FVector2D::DotProduct(T0, T), 0.5);
		}
		const FVector2D N(-T.Y, T.X);
		Nr.Add(N);
		Lt.Add(FVector2D(P[I]) + N * Half * Scale);
		Rt.Add(FVector2D(P[I]) - N * Half * Scale);
	}
	auto V3 = [&](const FVector2D& XY, double Z) { return FVector3f((float)(XY.X - Pivot.X), (float)(XY.Y - Pivot.Y), (float)(Z - Pivot.Z)); };
	const FVector3f Up(0, 0, 1), Down(0, 0, -1);
	// kind 3 = concrete in M_Building: UV0 = (metres along the deck, metres above the deck soffit) on side faces, (along, across) underneath
	const FVector4f Plain(Extra.X, Extra.Y, 3.f, 0.f);
	const FVector2f U0(0, 0), U1(1, 0), U2(1, 1), U3(0, 1);
	TArray<double> S;   // distance along the deck, cm
	S.Add(0.0);
	for (int32 I = 1; I < P.Num(); ++I) { S.Add(S.Last() + FVector2D::Distance(FVector2D(P[I - 1]), FVector2D(P[I]))); }
	// Jersey-type barrier: wide at the road, narrow on top; the outer face is the deck fascia (drip line and streaks come from the shader).
	const double BaseIn = 52.0, TopIn = 22.0, Kerb = 18.0;
	int32 Tris = 0;
	auto Quad = [&](const FVector3f& A, const FVector3f& B, const FVector3f& C, const FVector3f& D, const FVector3f& Nn, const FLinearColor& Col,
		const FVector2f& Ua, const FVector2f& Ub, const FVector2f& Uc, const FVector2f& Ud)
	{
		Out.AddTri(A, B, C, Nn, Col, Ua, Ub, Uc, Plain);
		Out.AddTri(A, C, D, Nn, Col, Ua, Uc, Ud, Plain);
		Tris += 2;
	};
	for (int32 I = 0; I + 1 < P.Num(); ++I)
	{
		const double Zt0 = P[I].Z, Zt1 = P[I + 1].Z, Zb0 = Zt0 - ThickCm, Zb1 = Zt1 - ThickCm;
		const float S0 = (float)(S[I] / 100.0), S1 = (float)(S[I + 1] / 100.0);
		const float Hp = (float)((ThickCm + ParapetCm) / 100.0), Hd = (float)(ThickCm / 100.0), Hk = (float)((ThickCm + Kerb) / 100.0);
		const FVector3f NL((float)Nr[I].X, (float)Nr[I].Y, 0.f), NR = -NL;
		const FLinearColor Under = Color * 0.72f, Side = Color, TopC = Color * 1.08f;
		Quad(V3(Lt[I], Zb0), V3(Rt[I], Zb0), V3(Rt[I + 1], Zb1), V3(Lt[I + 1], Zb1), Down, Under,
			FVector2f(S0, 0.f), FVector2f(S0, (float)(WidthCm / 100.0)), FVector2f(S1, (float)(WidthCm / 100.0)), FVector2f(S1, 0.f));
		for (int32 Sd = 0; Sd < 2; ++Sd)
		{
			const TArray<FVector2D>& E = Sd == 0 ? Lt : Rt;
			const FVector2D In0 = Sd == 0 ? -Nr[I] : Nr[I], In1 = Sd == 0 ? -Nr[I + 1] : Nr[I + 1];
			const FVector3f NOut = Sd == 0 ? NL : NR, NIn = -NOut;
			Quad(V3(E[I], Zb0), V3(E[I + 1], Zb1), V3(E[I + 1], Zt1 + ParapetCm), V3(E[I], Zt0 + ParapetCm), NOut, Side,
				FVector2f(S0, 0.f), FVector2f(S1, 0.f), FVector2f(S1, Hp), FVector2f(S0, Hp));
			Quad(V3(E[I], Zt0 + ParapetCm), V3(E[I + 1], Zt1 + ParapetCm), V3(E[I + 1] + In1 * TopIn, Zt1 + ParapetCm), V3(E[I] + In0 * TopIn, Zt0 + ParapetCm), Up, TopC,
				FVector2f(S0, Hp), FVector2f(S1, Hp), FVector2f(S1, Hp), FVector2f(S0, Hp));
			const FVector3f NSlope = (NIn * 0.93f + Up * 0.36f).GetSafeNormal();
			Quad(V3(E[I] + In0 * TopIn, Zt0 + ParapetCm), V3(E[I + 1] + In1 * TopIn, Zt1 + ParapetCm), V3(E[I + 1] + In1 * (BaseIn - 6.0), Zt1 + Kerb),
				V3(E[I] + In0 * (BaseIn - 6.0), Zt0 + Kerb), NSlope, Side, FVector2f(S0, Hp), FVector2f(S1, Hp), FVector2f(S1, Hk), FVector2f(S0, Hk));
			Quad(V3(E[I] + In0 * (BaseIn - 6.0), Zt0 + Kerb), V3(E[I + 1] + In1 * (BaseIn - 6.0), Zt1 + Kerb), V3(E[I + 1] + In1 * BaseIn, Zt1),
				V3(E[I] + In0 * BaseIn, Zt0), NIn, Side * 0.9f, FVector2f(S0, Hk), FVector2f(S1, Hk), FVector2f(S1, Hd), FVector2f(S0, Hd));
		}
	}
	// lamp posts along road bridges and flyovers (decks wider than a rail track): every 30 m, alternate sides, arm over the road
	if (WidthCm > 900.0 && S.Last() > 2500.0)
	{
		const FLinearColor Pole = FLinearColor::FromSRGBColor(FColor(92, 95, 98));
		const FVector4f Paint(Extra.X, Extra.Y, 1.f, 0.f);
		int32 Side = 0;
		for (double At = 1500.0; At < S.Last() - 500.0; At += 3000.0, ++Side)
		{
			int32 I = 0;
			while (I + 2 < P.Num() && S[I + 1] < At) { ++I; }
			const double F = (At - S[I]) / FMath::Max(S[I + 1] - S[I], 1.0);
			const bool bRight = (Side & 1) != 0;
			const FVector2D Edge = FMath::Lerp(bRight ? Rt[I] : Lt[I], bRight ? Rt[I + 1] : Lt[I + 1], F);
			const FVector2D InN = bRight ? Nr[I] : -Nr[I], T(-Nr[I].Y, Nr[I].X);
			const double Zd = FMath::Lerp(P[I].Z, P[I + 1].Z, F) + ParapetCm;
			auto PBox = [&](const FVector2D& C, const FVector2D& Ax, double Ha, double Hb, double Z0, double Z1)
			{
				const FVector2D By(-Ax.Y, Ax.X);
				const FVector2D Cs[4] = { C - Ax * Ha - By * Hb, C + Ax * Ha - By * Hb, C + Ax * Ha + By * Hb, C - Ax * Ha + By * Hb };
				for (int32 K = 0; K < 4; ++K)
				{
					const FVector2D E0 = Cs[K], E1 = Cs[(K + 1) % 4], O = ((E0 + E1) * 0.5 - C).GetSafeNormal();
					const FVector3f Nn((float)O.X, (float)O.Y, 0.f);
					Out.AddTri(V3(E0, Z0), V3(E1, Z0), V3(E1, Z1), Nn, Pole, U0, U1, U2, Paint);
					Out.AddTri(V3(E0, Z0), V3(E1, Z1), V3(E0, Z1), Nn, Pole, U0, U2, U3, Paint);
				}
				Out.AddTri(V3(Cs[0], Z1), V3(Cs[1], Z1), V3(Cs[2], Z1), Up, Pole, U0, U1, U2, Paint);
				Out.AddTri(V3(Cs[0], Z1), V3(Cs[2], Z1), V3(Cs[3], Z1), Up, Pole, U0, U2, U3, Paint);
				Out.AddTri(V3(Cs[0], Z0), V3(Cs[2], Z0), V3(Cs[1], Z0), Down, Pole, U0, U2, U1, Paint);
				Out.AddTri(V3(Cs[0], Z0), V3(Cs[3], Z0), V3(Cs[2], Z0), Down, Pole, U0, U3, U2, Paint);
				Tris += 12;
			};
			const FVector2D Base = Edge + InN * 14.0;
			PBox(Base, T, 9.0, 9.0, Zd, Zd + 880.0);                                            // pole
			PBox(Base + InN * 110.0, InN, 110.0, 5.0, Zd + 860.0, Zd + 875.0);                 // arm over the road
			PBox(Base + InN * 205.0, InN, 32.0, 14.0, Zd + 845.0, Zd + 862.0);                 // lamp head
		}
	}
	// piers: a column and a cap beam under the deck every PierSpacingCm, wherever the deck is well clear of the ground
	if (PierSpacingCm > 0.0 && GroundZ.Num() > 0)
	{
		double Acc = 0.0, NextAt = PierSpacingCm * 0.5;
		for (int32 I = 0; I + 1 < P.Num(); ++I)
		{
			const double SegLen = FVector2D::Distance(FVector2D(P[I]), FVector2D(P[I + 1]));
			while (NextAt <= Acc + SegLen && SegLen > 1.0)
			{
				const double F = (NextAt - Acc) / SegLen;
				const FVector2D C = FMath::Lerp(FVector2D(P[I]), FVector2D(P[I + 1]), F);
				const double DeckBottom = FMath::Lerp(P[I].Z, P[I + 1].Z, F) - ThickCm;
				const double Ground = FMath::Lerp(G[I], G[I + 1], F);
				const FVector2D T = (FVector2D(P[I + 1]) - FVector2D(P[I])).GetSafeNormal(), N(-T.Y, T.X);
				if (Ground > -1.0e6 && DeckBottom - Ground > 220.0)
				{
					auto Box = [&](double HalfAlong, double HalfAcross, double Z0, double Z1)
					{
						const FVector2D A = C - T * HalfAlong - N * HalfAcross, B = C + T * HalfAlong - N * HalfAcross, Cc = C + T * HalfAlong + N * HalfAcross, D = C - T * HalfAlong + N * HalfAcross;
						const FVector2D Cs[4] = { A, B, Cc, D };
						for (int32 K = 0; K < 4; ++K)
						{
							const FVector2D E0 = Cs[K], E1 = Cs[(K + 1) % 4];
							const FVector2D Out2 = ((E0 + E1) * 0.5 - C).GetSafeNormal();
							const FVector3f Nn((float)Out2.X, (float)Out2.Y, 0.f);
							Out.AddTri(V3(E0, Z0), V3(E1, Z0), V3(E1, Z1), Nn, Color * 0.9f, U0, U1, U2, Plain);
							Out.AddTri(V3(E0, Z0), V3(E1, Z1), V3(E0, Z1), Nn, Color * 0.9f, U0, U2, U3, Plain);
						}
						Out.AddTri(V3(A, Z0), V3(B, Z0), V3(Cc, Z0), Down, Color * 0.8f, U0, U1, U2, Plain);
						Out.AddTri(V3(A, Z0), V3(Cc, Z0), V3(D, Z0), Down, Color * 0.8f, U0, U2, U3, Plain);
						Tris += 10;
					};
					{
						// octagonal column; UV0.y = metres up from the footing (concrete grime and rain streaks in the shader)
						const double R = FMath::Clamp(WidthCm * 0.11, 70.0, 140.0), Z0 = Ground - 80.0, Z1 = DeckBottom - 70.0;
						for (int32 K = 0; K < 8; ++K)
						{
							const double A0 = PI * 2.0 * K / 8.0 + PI / 8.0, A1 = PI * 2.0 * (K + 1) / 8.0 + PI / 8.0;
							const FVector2D E0 = C + (T * FMath::Cos(A0) + N * FMath::Sin(A0)) * R, E1 = C + (T * FMath::Cos(A1) + N * FMath::Sin(A1)) * R;
							const FVector2D O = ((E0 + E1) * 0.5 - C).GetSafeNormal();
							const FVector3f Nn((float)O.X, (float)O.Y, 0.f);
							const float Ua = (float)(K * R * 0.0077), Ub = (float)((K + 1) * R * 0.0077), H = (float)((Z1 - Z0) / 100.0);
							Out.AddTri(V3(E0, Z0), V3(E1, Z0), V3(E1, Z1), Nn, Color * 0.92f, FVector2f(Ua, 0.f), FVector2f(Ub, 0.f), FVector2f(Ub, H), Plain);
							Out.AddTri(V3(E0, Z0), V3(E1, Z1), V3(E0, Z1), Nn, Color * 0.92f, FVector2f(Ua, 0.f), FVector2f(Ub, H), FVector2f(Ua, H), Plain);
							Tris += 2;
						}
					}
					Box(130.0, Half * 0.92, DeckBottom - 100.0, DeckBottom);                                // cap beam
				}
				NextAt += PierSpacingCm;
			}
			Acc += SegLen;
		}
	}
	return Tris;
}

int32 ProjectAMesh::AddMast(FProjectATriSoup& Out, const FVector& P, const FVector2D& SideDir, double HeightCm, double ReachCm, const FLinearColor& Color,
	const FVector& Pivot, const FVector4f& Extra)
{
	const FVector4f Plain(Extra.X, Extra.Y, 1.f, 0.f);
	const FVector2D S = SideDir.GetSafeNormal(), T(-S.Y, S.X);
	auto V3 = [&](const FVector2D& XY, double Z) { return FVector3f((float)(XY.X - Pivot.X), (float)(XY.Y - Pivot.Y), (float)(Z - Pivot.Z)); };
	const FVector2D C(P.X, P.Y);
	int32 Tris = 0;
	auto Box = [&](const FVector2D& Ctr, const FVector2D& Ax, const FVector2D& Ay, double Hx, double Hy, double Z0, double Z1)
	{
		const FVector2D Cs[4] = { Ctr - Ax * Hx - Ay * Hy, Ctr + Ax * Hx - Ay * Hy, Ctr + Ax * Hx + Ay * Hy, Ctr - Ax * Hx + Ay * Hy };
		for (int32 K = 0; K < 4; ++K)
		{
			const FVector2D E0 = Cs[K], E1 = Cs[(K + 1) % 4];
			const FVector2D O = ((E0 + E1) * 0.5 - Ctr).GetSafeNormal();
			const FVector3f Nn((float)O.X, (float)O.Y, 0.f);
			Out.AddTri(V3(E0, Z0), V3(E1, Z0), V3(E1, Z1), Nn, Color, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
			Out.AddTri(V3(E0, Z0), V3(E1, Z1), V3(E0, Z1), Nn, Color, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
		}
		Out.AddTri(V3(Cs[0], Z1), V3(Cs[1], Z1), V3(Cs[2], Z1), FVector3f(0, 0, 1), Color, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
		Out.AddTri(V3(Cs[0], Z1), V3(Cs[2], Z1), V3(Cs[3], Z1), FVector3f(0, 0, 1), Color, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
		Tris += 10;
	};
	Box(C, S, T, 14.0, 14.0, P.Z - 40.0, P.Z + HeightCm);
	Box(C - S * (ReachCm * 0.5), S, T, ReachCm * 0.5, 8.0, P.Z + HeightCm - 30.0, P.Z + HeightCm - 14.0);   // cantilever arm over the track
	return Tris;
}

int32 ProjectAMesh::AddWire(FProjectATriSoup& Out, TConstArrayView<FVector> Points, double WidthCm, const FLinearColor& Color, const FVector& Pivot,
	const FVector4f& Extra)
{
	const FVector4f Plain(Extra.X, Extra.Y, 1.f, 0.f);
	int32 Tris = 0;
	const double H = WidthCm * 0.5;
	for (int32 I = 0; I + 1 < Points.Num(); ++I)
	{
		const FVector A = Points[I] - Pivot, B = Points[I + 1] - Pivot;
		const FVector2D T = FVector2D(B - A).GetSafeNormal(), N(-T.Y, T.X);
		const FVector3f A0((float)(A.X + N.X * H), (float)(A.Y + N.Y * H), (float)A.Z), A1((float)(A.X - N.X * H), (float)(A.Y - N.Y * H), (float)A.Z);
		const FVector3f B0((float)(B.X + N.X * H), (float)(B.Y + N.Y * H), (float)B.Z), B1((float)(B.X - N.X * H), (float)(B.Y - N.Y * H), (float)B.Z);
		Out.AddTri(A0, A1, B1, FVector3f(0, 0, 1), Color, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
		Out.AddTri(A0, B1, B0, FVector3f(0, 0, 1), Color, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
		const FVector3f C0((float)A.X, (float)A.Y, (float)(A.Z + H)), C1((float)A.X, (float)A.Y, (float)(A.Z - H));
		const FVector3f D0((float)B.X, (float)B.Y, (float)(B.Z + H)), D1((float)B.X, (float)B.Y, (float)(B.Z - H));
		Out.AddTri(C0, C1, D1, FVector3f((float)N.X, (float)N.Y, 0.f), Color, FVector2f(0, 0), FVector2f(1, 0), FVector2f(1, 1), Plain);
		Out.AddTri(C0, D1, D0, FVector3f((float)N.X, (float)N.Y, 0.f), Color, FVector2f(0, 0), FVector2f(1, 1), FVector2f(0, 1), Plain);
		Tris += 4;
	}
	return Tris;
}

int32 ProjectAMesh::AddWaterSurface(FProjectATriSoup& Out, TConstArrayView<FVector2D> OuterIn, TConstArrayView<double> ZCm,
	double ZOffsetCm, const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra)
{
	if (OuterIn.Num() < 3 || ZCm.Num() != OuterIn.Num())
	{
		return 0;
	}
	// Open the ring and drop consecutive duplicates, keeping the height array in step.
	TArray<FVector2D> Ring;
	TArray<double> Z;
	for (int32 I = 0; I < OuterIn.Num(); ++I)
	{
		if (Ring.Num() == 0 || !Ring.Last().Equals(OuterIn[I], 0.01))
		{
			Ring.Add(OuterIn[I]);
			Z.Add(ZCm[I]);
		}
	}
	if (Ring.Num() > 1 && Ring[0].Equals(Ring.Last(), 0.01))
	{
		Ring.Pop();
		Z.Pop();
	}
	if (Ring.Num() < 3 || FMath::Abs(SignedArea(Ring)) < 1.0e4)
	{
		return 0;
	}
	TArray<FVector2d> Poly;
	Poly.Reserve(Ring.Num());
	for (const FVector2D& V : Ring)
	{
		Poly.Add(FVector2d(V.X - Pivot.X, V.Y - Pivot.Y));
	}
	TArray<UE::Geometry::FIndex3i> Idx;
	PolygonTriangulation::TriangulateSimplePolygon<double>(Poly, Idx, false);
	const FVector3f Up(0, 0, 1);
	auto Vtx = [&](int32 I) { return FVector3f((float)Poly[I].X, (float)Poly[I].Y, (float)(Z[I] + ZOffsetCm - Pivot.Z)); };
	auto Uv = [&](int32 I) { return FVector2f((float)((Poly[I].X + Pivot.X) / 1000.0), (float)((Poly[I].Y + Pivot.Y) / 1000.0)); };
	for (const UE::Geometry::FIndex3i& T : Idx)
	{
		Out.AddTri(Vtx(T.A), Vtx(T.B), Vtx(T.C), Up, Color, Uv(T.A), Uv(T.B), Uv(T.C), Extra);
	}
	return Idx.Num();
}

int32 ProjectAMesh::AddBuilding(FProjectATriSoup& Out, TConstArrayView<FVector2D> OuterIn, const TArray<TArray<FVector2D>>& Holes,
	double BaseZ, double TopZ, const FLinearColor& WallColor, const FLinearColor& RoofColor, const FVector& Pivot,
	const FVector4f& Extra)
{
	const TArray<FVector2D> Outer = OpenRing(OuterIn);
	if (Outer.Num() < 3 || TopZ <= BaseZ || FMath::Abs(SignedArea(Outer)) < 1.0e4) // < 1 m^2: skip slivers
	{
		return 0;
	}
	int32 Tris = 0;
	AddWalls(Out, Outer, false, BaseZ, TopZ, WallColor, Pivot, Tris, Extra);
	for (const TArray<FVector2D>& Hole : Holes)
	{
		AddWalls(Out, OpenRing(Hole), true, BaseZ, TopZ, WallColor, Pivot, Tris, Extra);
	}

	TArray<FVector2d> Poly;
	Poly.Reserve(Outer.Num());
	for (const FVector2D& V : Outer)
	{
		Poly.Add(FVector2d(V.X - Pivot.X, V.Y - Pivot.Y));
	}
	TArray<UE::Geometry::FIndex3i> Idx;
	if (Holes.Num() == 0)
	{
		PolygonTriangulation::TriangulateSimplePolygon<double>(Poly, Idx, false);
	}
	double Covered = 0.0;
	for (const UE::Geometry::FIndex3i& T : Idx)
	{
		const FVector2d &A = Poly[T.A], &B = Poly[T.B], &C = Poly[T.C];
		Covered += FMath::Abs((B.X - A.X) * (C.Y - A.Y) - (C.X - A.X) * (B.Y - A.Y)) * 0.5;
	}
	if (Holes.Num() > 0 || Covered < 0.98 * FMath::Abs(SignedArea(Outer)))
	{
		// Ear clipping gives up on awkward footprints (touching or doubled-back edges) and cannot do courtyards. A constrained Delaunay
		// triangulation handles both and never puts a triangle outside the footprint (the old centroid fan did, which drew roof sheets
		// across streets on L- and U-shaped buildings). If it fails too, the roof is left out rather than guessed.
		UE::Geometry::TConstrainedDelaunay2<double> CDT;
		CDT.FillRule = UE::Geometry::TConstrainedDelaunay2<double>::EFillRule::Odd;
		CDT.Add(UE::Geometry::TPolygon2<double>(Poly));
		for (const TArray<FVector2D>& Hole : Holes)
		{
			TArray<FVector2d> HP;
			for (const FVector2D& V : OpenRing(Hole)) { HP.Add(FVector2d(V.X - Pivot.X, V.Y - Pivot.Y)); }
			if (HP.Num() >= 3) { CDT.Add(UE::Geometry::TPolygon2<double>(HP), true); }
		}
		Idx.Reset();
		if (CDT.Triangulate())
		{
			Poly = CDT.Vertices;
			Idx = CDT.Triangles;
		}
	}
	const float Z = (float)(TopZ - Pivot.Z);
	const FVector3f Up(0, 0, 1);
	for (const UE::Geometry::FIndex3i& T : Idx)
	{
		const FVector2d& A = Poly[T.A];
		const FVector2d& B = Poly[T.B];
		const FVector2d& C = Poly[T.C];
		Out.AddTri(FVector3f((float)A.X, (float)A.Y, Z), FVector3f((float)B.X, (float)B.Y, Z), FVector3f((float)C.X, (float)C.Y, Z), Up, RoofColor,
			FVector2f((float)(A.X / 500.0), (float)(A.Y / 500.0)), FVector2f((float)(B.X / 500.0), (float)(B.Y / 500.0)), FVector2f((float)(C.X / 500.0), (float)(C.Y / 500.0)),
			Extra);
		++Tris;
	}
	return Tris;
}

int32 ProjectAMesh::AddFlatTriangles(FProjectATriSoup& Out, TConstArrayView<FVector> Verts, TConstArrayView<int32> Tris, double ZOffsetCm,
	const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra)
{
	const FVector3f Up(0, 0, 1);
	const float W = FMath::Max(Extra.X, 0.01f);
	auto Vtx = [&](int32 I) { const FVector P = Verts[I] - Pivot; return FVector3f((float)P.X, (float)P.Y, (float)(P.Z + ZOffsetCm)); };
	auto Uv = [&](int32 I) { const FVector P = Verts[I] - Pivot; return FVector2f((float)(P.X / 100.0) / W, (float)(P.Y / 400.0)); };
	int32 N = 0;
	for (int32 K = 0; K + 2 < Tris.Num(); K += 3)
	{
		const int32 A = Tris[K], B = Tris[K + 1], C = Tris[K + 2];
		if (!Verts.IsValidIndex(A) || !Verts.IsValidIndex(B) || !Verts.IsValidIndex(C))
		{
			continue;
		}
		const FVector2D E1 = FVector2D(Verts[B] - Verts[A]), E2 = FVector2D(Verts[C] - Verts[A]);
		if (FMath::Abs(E1.X * E2.Y - E1.Y * E2.X) < 1.0)   // degenerate (< 0.5 cm^2)
		{
			continue;
		}
		Out.AddTri(Vtx(A), Vtx(B), Vtx(C), Up, Color, Uv(A), Uv(B), Uv(C), Extra);
		++N;
	}
	return N;
}

int32 ProjectAMesh::AddKerb(FProjectATriSoup& Out, TConstArrayView<FVector> Points, double WidthCm, double HeightCm, double DepthCm,
	const FLinearColor& Color, const FVector& Pivot, const FVector4f& Extra)
{
	TArray<FVector> P;
	for (const FVector& Pt : Points)
	{
		if (P.Num() == 0 || FVector2D::Distance(FVector2D(P.Last()), FVector2D(Pt)) > 1.0)
		{
			P.Add(Pt);
		}
	}
	if (P.Num() < 2)
	{
		return 0;
	}
	int32 Tris = AddRoadRibbon(Out, P, WidthCm, HeightCm, Color, Pivot, Extra);
	double Acc = 0.0;
	TArray<float> Dist;
	TArray<FVector2D> Side;
	for (int32 I = 0; I < P.Num(); ++I)
	{
		if (I > 0) { Acc += FVector2D::Distance(FVector2D(P[I - 1]), FVector2D(P[I])); }
		Dist.Add((float)(Acc / 400.0));
		const FVector2D T = (FVector2D(P[FMath::Min(I + 1, P.Num() - 1)]) - FVector2D(P[FMath::Max(I - 1, 0)])).GetSafeNormal();
		double Scale = 1.0;
		if (I > 0 && I < P.Num() - 1)
		{
			Scale = 1.0 / FMath::Max(FVector2D::DotProduct((FVector2D(P[I]) - FVector2D(P[I - 1])).GetSafeNormal(), T), 0.5);
		}
		Side.Add(FVector2D(-T.Y, T.X) * Scale);   // same mitre as AddRoadRibbon, so the faces meet the top's edges
	}
	for (const double S : { 1.0, -1.0 })
	{
		for (int32 I = 0; I + 1 < P.Num(); ++I)
		{
			auto At = [&](int32 K, double Z)
			{
				const FVector Q = P[K] - Pivot + FVector(Side[K] * (WidthCm * 0.5 * S), Z);
				return FVector3f((float)Q.X, (float)Q.Y, (float)Q.Z);
			};
			const FVector3f A = At(I, -DepthCm), B = At(I + 1, -DepthCm), C = At(I + 1, HeightCm), D = At(I, HeightCm);
			const FVector2D Nd = (Side[I] + Side[I + 1]).GetSafeNormal() * S;
			const FVector3f N((float)Nd.X, (float)Nd.Y, 0.f);
			Out.AddTri(A, B, C, N, Color, FVector2f(0, Dist[I]), FVector2f(0, Dist[I + 1]), FVector2f(0, Dist[I + 1]), Extra);
			Out.AddTri(A, C, D, N, Color, FVector2f(0, Dist[I]), FVector2f(0, Dist[I + 1]), FVector2f(0, Dist[I]), Extra);
			Tris += 2;
		}
	}
	return Tris;
}
