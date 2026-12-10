// Project A: day-night cycle in the Forza Horizon manner. The sun follows real solar geometry for the world's latitude
// (Chennai, 13 N) through the day; a dim moon light takes over at night; the sky atmosphere and the real-time sky light
// follow the sun; sun colour, strength, the haze and the grade (white balance, saturation, exposure) are set from its elevation.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ProjectATimeOfDay.generated.h"

class ADirectionalLight;
class AExponentialHeightFog;
class UPostProcessComponent;
class USpotLightComponent;
class USkyAtmosphereComponent;
class UVolumetricCloudComponent;

UCLASS()
class PROJECTA_API AProjectATimeOfDay : public AActor
{
	GENERATED_BODY()
public:
	AProjectATimeOfDay();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	/** Local solar time, hours 0..24. Start with -PATime=<hours> (default 9.5). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Project A")
	float Hour = 9.5f;
	/** Real minutes for a full game day (0 = time stands still). -PADayMinutes=<m>; default 48, or 0 during -PAAutoDrive. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Project A")
	float DayLengthMinutes = 48.f;
	/** Day of the year 1..365 (sets the sun's declination). -PADay=<n>; default 15 (mid January). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Project A")
	int32 DayOfYear = 15;
	UPROPERTY(EditAnywhere, Category = "Project A")
	float LatitudeDeg = 13.0f;

	UFUNCTION(BlueprintCallable, Category = "Project A")
	void SkipHours(float Hours);
	UFUNCTION(BlueprintPure, Category = "Project A")
	FString GetClockText() const;

	/** Sun position for a local solar hour: elevation and azimuth (from north, clockwise), degrees. */
	static void SolarPosition(float LatitudeDeg, int32 DayOfYear, float Hour, float& OutElevationDeg, float& OutAzimuthDeg);

private:
	void Apply();
	void UpdateNightLights(float DeltaSeconds);
	void FindScene();

	UPROPERTY(Transient)
	TObjectPtr<ADirectionalLight> Sun;
	UPROPERTY(Transient)
	TObjectPtr<ADirectionalLight> Moon;
	UPROPERTY(Transient)
	TObjectPtr<AExponentialHeightFog> Fog;
	UPROPERTY(Transient)
	TObjectPtr<USkyAtmosphereComponent> Atmosphere;
	UPROPERTY(Transient)
	TObjectPtr<UVolumetricCloudComponent> Clouds;
	/** The level's grade and exposure, following the time of day (at night it keeps eye adaptation from turning moonlight back into day). */
	UPROPERTY(VisibleAnywhere, Category = "Project A")
	TObjectPtr<UPostProcessComponent> Grade;
	float BaseSunIntensity = 10.f;
	/** 0 by day, 1 at night (from the sun's elevation); drives street lamps and headlights. */
	float Night = 0.f;
	/** Street lamps: a pool of real spot lights moved to the lamp posts nearest the player (316 k lamps cannot all be lights). */
	UPROPERTY(Transient)
	TArray<TObjectPtr<USpotLightComponent>> LampPool;
	UPROPERTY(Transient)
	TArray<TObjectPtr<USpotLightComponent>> Headlights;
	TArray<FVector> LampHeads;          // world positions of the lamp heads in the loaded cells
	TArray<TWeakObjectPtr<USpotLightComponent>> PlacedLamps;   // level spot lights of actors tagged NM_* (imported slice lamps)
	int8 PlacedLampsLit = -1;
	float LampScanTimer = 0.f, LampPickTimer = 0.f;
	TWeakObjectPtr<APawn> HeadlightOwner;
};
