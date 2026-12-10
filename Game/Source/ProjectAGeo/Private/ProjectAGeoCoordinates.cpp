#include "ProjectAGeoCoordinates.h"

namespace
{
	// WGS 84
	constexpr double WgsA = 6378137.0;
	constexpr double WgsF = 1.0 / 298.257223563;
	constexpr double WgsE2 = WgsF * (2.0 - WgsF);

	// EPSG:7755 parameters (EPSG registry, via pyproj):
	// +proj=lcc +lat_0=24 +lon_0=80 +lat_1=12.472955 +lat_2=35.1728044444444 +x_0=4000000 +y_0=4000000
	constexpr double Lat0Deg = 24.0;
	constexpr double Lon0Deg = 80.0;
	constexpr double Lat1Deg = 12.472955;
	constexpr double Lat2Deg = 35.1728044444444;
	constexpr double FalseE = 4000000.0;
	constexpr double FalseN = 4000000.0;

	double Rad(double D) { return D * (UE_DOUBLE_PI / 180.0); }
	double Deg(double R) { return R * (180.0 / UE_DOUBLE_PI); }

	double Ecc() { return FMath::Sqrt(WgsE2); }

	double MFn(double Phi)
	{
		const double S = FMath::Sin(Phi);
		return FMath::Cos(Phi) / FMath::Sqrt(1.0 - WgsE2 * S * S);
	}

	double TFn(double Phi)
	{
		const double E = Ecc();
		const double S = FMath::Sin(Phi);
		return FMath::Tan(UE_DOUBLE_PI / 4.0 - Phi / 2.0) / FMath::Pow((1.0 - E * S) / (1.0 + E * S), E / 2.0);
	}

	struct FLcc
	{
		double N = 0.0, FF = 0.0, Rf = 0.0;
		FLcc()
		{
			const double P1 = Rad(Lat1Deg), P2 = Rad(Lat2Deg), P0 = Rad(Lat0Deg);
			const double M1 = MFn(P1), M2 = MFn(P2);
			const double T1 = TFn(P1), T2 = TFn(P2), T0 = TFn(P0);
			N = (FMath::Loge(M1) - FMath::Loge(M2)) / (FMath::Loge(T1) - FMath::Loge(T2));
			FF = M1 / (N * FMath::Pow(T1, N));
			Rf = WgsA * FF * FMath::Pow(T0, N);
		}
	};

	const FLcc& Lcc()
	{
		static const FLcc Instance;
		return Instance;
	}
}

FVector2D FProjectAMasterProjection::GeodeticToMaster(double LonDeg, double LatDeg)
{
	const FLcc& L = Lcc();
	const double R = WgsA * L.FF * FMath::Pow(TFn(Rad(LatDeg)), L.N);
	const double Theta = L.N * Rad(LonDeg - Lon0Deg);
	return FVector2D(FalseE + R * FMath::Sin(Theta), FalseN + L.Rf - R * FMath::Cos(Theta));
}

FVector2D FProjectAMasterProjection::MasterToGeodetic(double Easting, double Northing)
{
	const FLcc& L = Lcc();
	const double E = Ecc();
	const double Dx = Easting - FalseE;
	const double Dy = L.Rf - (Northing - FalseN);
	const double R = FMath::Sign(L.N) * FMath::Sqrt(Dx * Dx + Dy * Dy);
	const double T = FMath::Pow(R / (WgsA * L.FF), 1.0 / L.N);
	const double Theta = FMath::Atan2(Dx, Dy);
	double Phi = UE_DOUBLE_PI / 2.0 - 2.0 * FMath::Atan(T);
	for (int32 I = 0; I < 15; ++I)
	{
		const double S = FMath::Sin(Phi);
		const double Next = UE_DOUBLE_PI / 2.0 - 2.0 * FMath::Atan(T * FMath::Pow((1.0 - E * S) / (1.0 + E * S), E / 2.0));
		const bool bDone = FMath::Abs(Next - Phi) < 1e-14;
		Phi = Next;
		if (bDone)
		{
			break;
		}
	}
	return FVector2D(Deg(Theta / L.N) + Lon0Deg, Deg(Phi));
}

double FProjectAMasterProjection::ScaleFactor(double LatDeg)
{
	const FLcc& L = Lcc();
	const double Phi = Rad(LatDeg);
	return L.N * L.FF * FMath::Pow(TFn(Phi), L.N) / MFn(Phi);
}

FVector FProjectAWorldOrigin::MasterToUnreal(double Easting, double Northing, double HeightM) const
{
	using namespace ProjectAGeo;
	return FVector((Easting - EastingM) * UnrealUnitsPerMetre,
		-(Northing - NorthingM) * UnrealUnitsPerMetre,
		(HeightM - HeightDatumM) * UnrealUnitsPerMetre);
}

FVector FProjectAWorldOrigin::UnrealToMaster(const FVector& U) const
{
	using namespace ProjectAGeo;
	return FVector(U.X / UnrealUnitsPerMetre + EastingM,
		-U.Y / UnrealUnitsPerMetre + NorthingM,
		U.Z / UnrealUnitsPerMetre + HeightDatumM);
}

FVector FProjectAWorldOrigin::GeodeticToUnreal(double LonDeg, double LatDeg, double HeightM) const
{
	const FVector2D EN = FProjectAMasterProjection::GeodeticToMaster(LonDeg, LatDeg);
	return MasterToUnreal(EN.X, EN.Y, HeightM);
}

FVector FProjectAWorldOrigin::UnrealToGeodetic(const FVector& U) const
{
	const FVector M = UnrealToMaster(U);
	const FVector2D LL = FProjectAMasterProjection::MasterToGeodetic(M.X, M.Y);
	return FVector(LL.X, LL.Y, M.Z);
}

double FProjectATileKey::SizeM(int32 InLevel)
{
	switch (InLevel)
	{
	case 1: return 50000.0;
	case 2: return 10000.0;
	case 3: return 500.0;
	default: checkf(false, TEXT("unknown tile level %d"), InLevel); return 0.0;
	}
}

FProjectATileKey FProjectATileKey::At(double Easting, double Northing, int32 InLevel)
{
	const double S = SizeM(InLevel);
	FProjectATileKey K;
	K.Level = InLevel;
	K.Col = (int64)FMath::FloorToDouble(Easting / S);
	K.Row = (int64)FMath::FloorToDouble(Northing / S);
	return K;
}

FString FProjectATileKey::Id() const
{
	const int32 Digits = Level == 3 ? 5 : 4;
	auto Pad = [Digits](int64 V)
	{
		FString S = FString::Printf(TEXT("%lld"), V);
		while (S.Len() < Digits)
		{
			S = TEXT("0") + S;
		}
		return S;
	};
	return FString::Printf(TEXT("IN-L%d-E%s-N%s"), Level, *Pad(Col), *Pad(Row));
}

bool FProjectATileKey::FromId(const FString& Id, FProjectATileKey& Out)
{
	TArray<FString> Parts;
	Id.ParseIntoArray(Parts, TEXT("-"));
	if (Parts.Num() != 4 || Parts[0] != TEXT("IN") || Parts[1].Len() != 2 || Parts[1][0] != TCHAR('L')
		|| !Parts[2].StartsWith(TEXT("E"), ESearchCase::CaseSensitive) || !Parts[3].StartsWith(TEXT("N"), ESearchCase::CaseSensitive))
	{
		return false;
	}
	const int32 Lv = Parts[1][1] - TCHAR('0');
	const FString C = Parts[2].Mid(1);
	const FString R = Parts[3].Mid(1);
	auto AllDigits = [](const FString& S)
	{
		if (S.IsEmpty()) { return false; }
		for (TCHAR Ch : S) { if (!FChar::IsDigit(Ch)) { return false; } }
		return true;
	};
	if (Lv < 1 || Lv > 3 || !AllDigits(C) || !AllDigits(R))
	{
		return false;
	}
	Out.Level = Lv;
	Out.Col = FCString::Atoi64(*C);
	Out.Row = FCString::Atoi64(*R);
	return true;
}

FBox2D FProjectATileKey::BoundsM() const
{
	const double S = SizeM(Level);
	return FBox2D(FVector2D(Col * S, Row * S), FVector2D((Col + 1) * S, (Row + 1) * S));
}

FProjectATileKey FProjectATileKey::Parent() const
{
	check(Level > 1);
	const int64 Ratio = (int64)(SizeM(Level - 1) / SizeM(Level));
	auto FloorDiv = [](int64 Num, int64 Den) { return Num >= 0 ? Num / Den : -((-Num + Den - 1) / Den); };
	FProjectATileKey P;
	P.Level = Level - 1;
	P.Col = FloorDiv(Col, Ratio);
	P.Row = FloorDiv(Row, Ratio);
	return P;
}
