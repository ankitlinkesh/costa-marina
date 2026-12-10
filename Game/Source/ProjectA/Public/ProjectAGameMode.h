// Project A game mode: the player drives AProjectACar from the map's PlayerStart (the importer puts it on the spawn road).
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "ProjectAGameMode.generated.h"

UCLASS()
class PROJECTA_API AProjectAGameMode : public AGameModeBase
{
	GENERATED_BODY()
public:
	AProjectAGameMode();
	virtual APawn* SpawnDefaultPawnAtTransform_Implementation(AController* NewPlayer, const FTransform& SpawnTransform) override;
	/** Spawns the day-night cycle (AProjectATimeOfDay) unless the level already has one. */
	virtual void StartPlay() override;
};

/** Plain speed / gear readout, bottom right. */
UCLASS()
class PROJECTA_API AProjectAHUD : public AHUD
{
	GENERATED_BODY()
public:
	virtual void DrawHUD() override;
};
