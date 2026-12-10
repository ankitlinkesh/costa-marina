#include "ProjectATimeOfDay.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Materials/MaterialInterface.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "GameFramework/Pawn.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/UObjectIterator.h"
#include "Algo/Sort.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

AProjectATimeOfDay::AProjectATimeOfDay()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Root")));
	Grade = CreateDefaultSubobject<UPostProcessComponent>(TEXT("Grade"));
	Grade->SetupAttachment(GetRootComponent());
	Grade->bUnbound = true;
	Grade->Priority = 10.f;   // above any level grade
	// Filmic coastal grade: mild contrast, warm highlights, slightly cool (not teal) shadows, small bloom, subtle vignette.
	// White balance, saturation and exposure bias follow the time of day in Apply().
	FPostProcessSettings& S = Grade->Settings;
	S.bOverride_AutoExposureBias = true;              S.AutoExposureBias = -0.3f;
	S.bOverride_WhiteTemp = true;                     S.WhiteTemp = 6500.f;
	S.bOverride_ColorSaturation = true;               S.ColorSaturation = FVector4(1.0, 1.0, 1.0, 1.0);
	S.bOverride_ColorContrast = true;                 S.ColorContrast = FVector4(1.05, 1.05, 1.05, 1.0);
	S.bOverride_ColorGainHighlights = true;           S.ColorGainHighlights = FVector4(1.02, 1.0, 0.97, 1.0);
	S.bOverride_ColorGainShadows = true;              S.ColorGainShadows = FVector4(0.98, 0.99, 1.02, 1.0);
	S.bOverride_BloomIntensity = true;                S.BloomIntensity = 0.45f;
	S.bOverride_VignetteIntensity = true;             S.VignetteIntensity = 0.25f;
	// local exposure keeps shaded streets readable under a bright tropical sky without flattening the sunlit side
	S.bOverride_LocalExposureHighlightContrastScale = true; S.LocalExposureHighlightContrastScale = 0.8f;
	S.bOverride_LocalExposureShadowContrastScale = true;    S.LocalExposureShadowContrastScale = 0.85f;
}

void AProjectATimeOfDay::SolarPosition(float LatDeg, int32 Day, float H, float& OutEl, float& OutAz)
{
	// Declination (Cooper) and hour angle in local solar time; elevation and azimuth from north, clockwise.
	const double Lat = FMath::DegreesToRadians((double)LatDeg);
	const double Dec = FMath::DegreesToRadians(-23.44 * FMath::Cos(2.0 * UE_DOUBLE_PI / 365.0 * (Day + 10)));
	const double Ha = FMath::DegreesToRadians(15.0 * (H - 12.0));
	const double SinEl = FMath::Sin(Lat) * FMath::Sin(Dec) + FMath::Cos(Lat) * FMath::Cos(Dec) * FMath::Cos(Ha);
	const double El = FMath::Asin(FMath::Clamp(SinEl, -1.0, 1.0));
	const double Az = FMath::Atan2(-FMath::Sin(Ha), FMath::Tan(Dec) * FMath::Cos(Lat) - FMath::Sin(Lat) * FMath::Cos(Ha));
	OutEl = (float)FMath::RadiansToDegrees(El);
	OutAz = (float)FMath::Fmod(FMath::RadiansToDegrees(Az) + 360.0, 360.0);
}

void AProjectATimeOfDay::BeginPlay()
{
	Super::BeginPlay();
	FParse::Value(FCommandLine::Get(), TEXT("PATime="), Hour);
	FParse::Value(FCommandLine::Get(), TEXT("PADay="), DayOfYear);
	float AutoDrive = 0.f;
	if (FParse::Value(FCommandLine::Get(), TEXT("PAAutoDrive="), AutoDrive) && AutoDrive > 0.f)
	{
		DayLengthMinutes = 0.f;      // tests are repeatable: time stands still unless asked otherwise
	}
	FParse::Value(FCommandLine::Get(), TEXT("PADayMinutes="), DayLengthMinutes);
	Hour = FMath::Fmod(FMath::Fmod(Hour, 24.f) + 24.f, 24.f);
	FindScene();
	Apply();
}

void AProjectATimeOfDay::FindScene()
{
	for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
	{
		UDirectionalLightComponent* C = Cast<UDirectionalLightComponent>(It->GetLightComponent());
		if (C && C->IsUsedAsAtmosphereSunLight() && C->GetAtmosphereSunLightIndex() == 0 && !Sun)
		{
			Sun = *It;
			BaseSunIntensity = C->Intensity > 0.f ? C->Intensity : 10.f;
		}
	}
	for (TActorIterator<AExponentialHeightFog> It(GetWorld()); It; ++It)
	{
		Fog = *It;
		break;
	}
	for (TActorIterator<ASkyAtmosphere> It(GetWorld()); It; ++It)
	{
		Atmosphere = It->GetComponent();
		break;
	}
	for (TActorIterator<AVolumetricCloud> It(GetWorld()); It; ++It)
	{
		Clouds = It->FindComponentByClass<UVolumetricCloudComponent>();
		break;
	}
	if (!Atmosphere)
	{
		Atmosphere = NewObject<USkyAtmosphereComponent>(this, TEXT("SkyAtmosphere"));
		Atmosphere->RegisterComponent();
	}
	if (!Clouds)
	{
		Clouds = NewObject<UVolumetricCloudComponent>(this, TEXT("Clouds"));
		Clouds->SetMaterial(LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst.m_SimpleVolumetricCloud_Inst")));
		Clouds->RegisterComponent();
	}
	// Humid Bay of Bengal air: more and taller Mie haze than the clear-air default (whiter horizon, wide glow around the sun).
	Atmosphere->SetMieScatteringScale(0.0065f);
	Atmosphere->SetMieAbsorptionScale(0.0006f);
	Atmosphere->SetMieAnisotropy(0.8f);
	Atmosphere->SetMieExponentialDistribution(1.8f);
	// Cheaper cloud tracing than the defaults (the default layer stays: a lower base smeared the simple cloud material).
	Clouds->SetViewSampleCountScale(0.6f);
	Clouds->SetReflectionViewSampleCountScale(0.25f);
	Clouds->SetShadowViewSampleCountScale(0.5f);
	Clouds->SetShadowReflectionViewSampleCountScale(0.25f);
	if (Fog)
	{
		// The sky atmosphere carries the distance haze; the height fog is only a thin warm humid layer near the ground.
		UExponentialHeightFogComponent* F = Fog->GetComponent();
		F->SetFogDensity(0.008f);
		F->SetFogHeightFalloff(0.15f);
		F->SetStartDistance(3000.f);
		F->SetFogMaxOpacity(0.85f);
		F->SetDirectionalInscatteringExponent(8.f);
		F->SetSkyAtmosphereAmbientContributionColorScale(FLinearColor(0.6f, 0.6f, 0.6f));
	}
	if (Sun)
	{
		// moon: a dim, cool second atmosphere light that takes over after dusk
		FActorSpawnParameters P;
		P.ObjectFlags |= RF_Transient;
		Moon = GetWorld()->SpawnActor<ADirectionalLight>(FVector(0, 0, 100000), FRotator(-45.f, 0.f, 0.f), P);
		if (UDirectionalLightComponent* M = Moon ? Cast<UDirectionalLightComponent>(Moon->GetLightComponent()) : nullptr)
		{
			M->SetMobility(EComponentMobility::Movable);
			M->SetAtmosphereSunLight(true);
			M->SetAtmosphereSunLightIndex(1);
			M->SetUseTemperature(true);
			M->SetTemperature(7800.f);
			M->SetCastShadows(false);
			M->SetIntensity(0.f);
		}
	}
	UE_LOG(LogTemp, Display, TEXT("[ProjectATime] sun %s, fog %s, start %s, day %d, day length %.0f min"), Sun ? TEXT("found") : TEXT("MISSING"),
		Fog ? TEXT("found") : TEXT("missing"), *GetClockText(), DayOfYear, DayLengthMinutes);
}

void AProjectATimeOfDay::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (DayLengthMinutes > 0.f)
	{
		Hour = FMath::Fmod(Hour + DeltaSeconds * 24.f / (DayLengthMinutes * 60.f), 24.f);
		Apply();
	}
	UpdateNightLights(DeltaSeconds);
}

void AProjectATimeOfDay::SkipHours(float Hours)
{
	Hour = FMath::Fmod(FMath::Fmod(Hour + Hours, 24.f) + 24.f, 24.f);
	Apply();
}

FString AProjectATimeOfDay::GetClockText() const
{
	const int32 Mins = FMath::FloorToInt(Hour * 60.f) % (24 * 60);
	return FString::Printf(TEXT("%02d:%02d"), Mins / 60, Mins % 60);
}

void AProjectATimeOfDay::Apply()
{
	if (!Sun)
	{
		return;
	}
	auto LightRotation = [](float ElDeg, float AzDeg)
	{
		// direction towards the light in east/north/up, then into Unreal (X east, Y south); the light travels the other way
		const float El = FMath::DegreesToRadians(ElDeg), Az = FMath::DegreesToRadians(AzDeg);
		const FVector ToLight(FMath::Sin(Az) * FMath::Cos(El), -FMath::Cos(Az) * FMath::Cos(El), FMath::Sin(El));
		return (-ToLight).Rotation();
	};
	float El, Az;
	SolarPosition(LatitudeDeg, DayOfYear, Hour, El, Az);
	const float Day = FMath::SmoothStep(-4.f, 6.f, El);            // 0 at night, 1 once the sun is clear of the horizon
	const float High = FMath::SmoothStep(2.f, 40.f, El);            // 0 golden, 1 neutral daylight
	Night = 1.f - FMath::SmoothStep(-3.f, 3.f, El);                  // lamps come on around sunset
	Sun->SetActorRotation(LightRotation(FMath::Max(El, -6.f), Az)); // (just below the horizon the atmosphere still glows)
	if (UDirectionalLightComponent* S = Cast<UDirectionalLightComponent>(Sun->GetLightComponent()))
	{
		S->SetIntensity(BaseSunIntensity * Day);
		S->SetTemperature(FMath::Lerp(4800.f, 5800.f, High));   // the sky atmosphere reddens the low sun itself; this only adds a little warmth
		// Two atmosphere lights compete for forward shading (water, translucency, fog): the sun leads by day, the moon by night.
		const int32 SunPriority = Day > 0.25f ? 1 : 0;
		if (S->ForwardShadingPriority != SunPriority)
		{
			S->ForwardShadingPriority = SunPriority;
			S->MarkRenderStateDirty();
		}
	}
	if (Moon)
	{
		float MEl, MAz;
		SolarPosition(LatitudeDeg, DayOfYear, Hour + 12.f, MEl, MAz);  // roughly opposite the sun (a full-moon night)
		Moon->SetActorRotation(LightRotation(FMath::Max(MEl, 20.f), MAz));
		if (UDirectionalLightComponent* M = Cast<UDirectionalLightComponent>(Moon->GetLightComponent()))
		{
			M->SetIntensity(0.35f * (1.f - Day));
			const int32 MoonPriority = Day > 0.25f ? 0 : 1;
			if (M->ForwardShadingPriority != MoonPriority)
			{
				M->ForwardShadingPriority = MoonPriority;
				M->MarkRenderStateDirty();
			}
		}
	}
	if (Grade)
	{
		FPostProcessSettings& G = Grade->Settings;
		// moonlight is ~5 EV below the sun; let the eye adapt only part of that so night reads as night.
		// Centred on sunset (El 0): fully adapting at dusk (bias -0.3) washed the lamp-lit road white and lit up the car glass.
		G.AutoExposureBias = FMath::Lerp(-0.3f, -3.0f, 1.f - FMath::SmoothStep(-6.f, 6.f, El));
		// neutral at golden hour and night (cooling it turned twilight cold blue), slightly warm the white tropical noon
		G.WhiteTemp = 6500.f + 200.f * High * Day;
		const float Sat = FMath::Lerp(0.85f, FMath::Lerp(1.0f, 1.05f, High), Day);
		G.ColorSaturation = FVector4(Sat, Sat, Sat, 1.0);
	}
	if (Fog)
	{
		UExponentialHeightFogComponent* F = Fog->GetComponent();
		const FLinearColor Golden(0.55f, 0.36f, 0.18f), Noon(0.36f, 0.34f, 0.30f);
		F->SetDirectionalInscatteringColor(FMath::Lerp(Golden, Noon, High) * Day);
		// warm-neutral humid haze on top of the sky's own colour (a blue tint here turned distance grey-blue)
		F->SetFogInscatteringColor(FMath::Lerp(FLinearColor(0.30f, 0.24f, 0.18f), FLinearColor(0.24f, 0.23f, 0.21f), High) * FMath::Lerp(0.06f, 1.f, Day));
	}
}

void AProjectATimeOfDay::UpdateNightLights(float DeltaSeconds)
{
	constexpr int32 PoolSize = 24, ShadowLamps = 4;
	APawn* Player = UGameplayStatics::GetPlayerPawn(this, 0);
	if (!Player)
	{
		return;
	}
	auto MakeSpot = [this](const TCHAR* Name)
	{
		USpotLightComponent* L = NewObject<USpotLightComponent>(this, Name);
		L->SetMobility(EComponentMobility::Movable);
		L->SetIntensityUnits(ELightUnits::Candelas);
		L->SetUseTemperature(true);
		L->SetCastShadows(false);
		L->SetVisibility(false);
		L->RegisterComponent();
		return L;
	};
	// headlights: two spots on the player's car, low beam angled slightly down
	if (HeadlightOwner.Get() != Player)
	{
		for (USpotLightComponent* L : Headlights) { if (L) { L->DestroyComponent(); } }
		Headlights.Reset();
		for (int32 Side = 0; Side < 2; ++Side)
		{
			USpotLightComponent* L = MakeSpot(Side ? TEXT("HeadlightR") : TEXT("HeadlightL"));
			L->AttachToComponent(Player->GetRootComponent(), FAttachmentTransformRules::KeepRelativeTransform);
			L->SetRelativeLocationAndRotation(FVector(215.f, Side ? 62.f : -62.f, 70.f), FRotator(-4.f, Side ? 2.f : -2.f, 0.f));
			L->SetTemperature(5600.f);
			L->SetIntensity(9000.f);
			L->SetAttenuationRadius(6000.f);
			L->SetInnerConeAngle(14.f);
			L->SetOuterConeAngle(32.f);
			L->SetCastShadows(Side == 0);   // one shadow-casting beam is enough to ground the scene
			Headlights.Add(L);
		}
		HeadlightOwner = Player;
	}
	const bool bLit = Night > 0.02f;
	for (USpotLightComponent* L : Headlights)
	{
		if (L) { L->SetVisibility(bLit); }
	}
	// imported slice street lights are placed in the level, always on unless switched here
	if (PlacedLampsLit < 0)
	{
		for (TActorIterator<AActor> It(GetWorld()); It; ++It)
		{
			// any imported slice element (NM_DRESSING street lamps, NM_NAPIERBRIDGE deck lamps, ...)
			if (It->Tags.ContainsByPredicate([](const FName& T) { return T.ToString().StartsWith(TEXT("NM_")); }))
			{
				TArray<USpotLightComponent*> Spots;
				It->GetComponents(Spots);
				for (USpotLightComponent* S : Spots) { PlacedLamps.Add(S); }
			}
		}
	}
	if (PlacedLampsLit != int8(bLit))
	{
		PlacedLampsLit = int8(bLit);
		for (const TWeakObjectPtr<USpotLightComponent>& S : PlacedLamps)
		{
			if (S.IsValid()) { S->SetVisibility(bLit); }
		}
	}
	if (LampPool.Num() == 0)
	{
		for (int32 I = 0; I < PoolSize; ++I)
		{
			USpotLightComponent* L = MakeSpot(*FString::Printf(TEXT("StreetLamp%d"), I));
			L->SetTemperature(3000.f);        // warm LED / sodium mix of Chennai streets
			L->SetIntensity(2500.f);
			L->SetAttenuationRadius(2200.f);
			L->SetInnerConeAngle(35.f);
			L->SetOuterConeAngle(68.f);
			L->SetSourceRadius(12.f);
			L->SetCastShadows(I < ShadowLamps);
			L->SetWorldRotation(FRotator(-90.f, 0.f, 0.f));
			LampPool.Add(L);
		}
	}
	if (!bLit)
	{
		for (USpotLightComponent* L : LampPool) { L->SetVisibility(false); }
		return;
	}
	// re-read the lamp posts of the loaded cells now and then (World Partition streams them in and out)
	LampScanTimer -= DeltaSeconds;
	if (LampScanTimer <= 0.f)
	{
		LampScanTimer = 3.f;
		LampHeads.Reset();
		const FVector HeadLocal(155.f, 0.f, 646.f);   // lamp head in the lamp-post mesh (ProjectAVegetation BuildLampPost)
		const FVector P = Player->GetActorLocation();
		for (TObjectIterator<UInstancedStaticMeshComponent> It; It; ++It)
		{
			UInstancedStaticMeshComponent* C = *It;
			if (!IsValid(C) || C->GetWorld() != GetWorld() || !C->GetName().StartsWith(TEXT("ISM_LampPost")))
			{
				continue;
			}
			if (FVector::DistSquared2D(C->Bounds.Origin, P) > FMath::Square(C->Bounds.SphereRadius + 40000.f))
			{
				continue;
			}
			FTransform T;
			for (int32 I = 0; I < C->GetInstanceCount(); ++I)
			{
				if (C->GetInstanceTransform(I, T, true) && FVector::DistSquared2D(T.GetLocation(), P) < FMath::Square(40000.f))
				{
					LampHeads.Add(T.TransformPosition(HeadLocal));
				}
			}
		}
	}
	{
		static int32 LastLogged = -1;
		if (LampHeads.Num() != LastLogged)
		{
			LastLogged = LampHeads.Num();
			UE_LOG(LogTemp, Display, TEXT("[ProjectALamps] %d lamp posts within 400 m"), LampHeads.Num());
		}
	}
	// a few times a second: move the pool to the lamps nearest the car
	LampPickTimer -= DeltaSeconds;
	if (LampPickTimer > 0.f)
	{
		return;
	}
	LampPickTimer = 0.25f;
	const FVector P = Player->GetActorLocation() + Player->GetActorForwardVector() * 1500.f;   // favour the road ahead
	TArray<TPair<float, int32>> Near;
	Near.Reserve(LampHeads.Num());
	for (int32 I = 0; I < LampHeads.Num(); ++I)
	{
		Near.Emplace((float)FVector::DistSquared(LampHeads[I], P), I);
	}
	const int32 N = FMath::Min(PoolSize, Near.Num());
	if (N > 0)
	{
		Algo::Sort(Near, [](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	}
	for (int32 I = 0; I < LampPool.Num(); ++I)
	{
		USpotLightComponent* L = LampPool[I];
		if (I < N)
		{
			L->SetWorldLocation(LampHeads[Near[I].Value] - FVector(0, 0, 12.f));
			L->SetIntensity(2500.f * Night);
			L->SetVisibility(true);
		}
		else
		{
			L->SetVisibility(false);
		}
	}
}
