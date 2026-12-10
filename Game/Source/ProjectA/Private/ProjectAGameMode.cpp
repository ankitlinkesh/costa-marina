#include "ProjectAGameMode.h"

#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/World.h"
#include "ProjectACar.h"
#include "ProjectATimeOfDay.h"
#include "EngineUtils.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "TimerManager.h"

AProjectAGameMode::AProjectAGameMode()
{
	DefaultPawnClass = AProjectACar::StaticClass();
	HUDClass = AProjectAHUD::StaticClass();
}

APawn* AProjectAGameMode::SpawnDefaultPawnAtTransform_Implementation(AController* NewPlayer, const FTransform& SpawnTransform)
{
	// drop the car from a little above the PlayerStart so the wheels settle onto the road instead of starting inside it
	FTransform T = SpawnTransform;
	T.AddToTranslation(FVector(0.f, 0.f, 60.f));
	T.SetRotation(FRotator(0.f, SpawnTransform.Rotator().Yaw, 0.f).Quaternion());
	// -PASpawn=X,Y,Z,Yaw (Unreal cm, degrees): start somewhere else than the PlayerStart (drive.ps1 -Spawn <place>)
	FString SpawnArg;
	TArray<FString> Parts;
	const bool bOverride = FParse::Value(FCommandLine::Get(), TEXT("PASpawn="), SpawnArg, false) && SpawnArg.ParseIntoArray(Parts, TEXT(",")) == 4;
	if (bOverride)
	{
		T.SetLocation(FVector(FCString::Atod(*Parts[0]), FCString::Atod(*Parts[1]), FCString::Atod(*Parts[2]) + 150.0));
		T.SetRotation(FRotator(0.f, FCString::Atof(*Parts[3]), 0.f).Quaternion());
	}
	FActorSpawnParameters P;
	P.Instigator = GetInstigator();
	P.ObjectFlags |= RF_Transient;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
	APawn* Pawn = GetWorld()->SpawnActor<APawn>(GetDefaultPawnClassForController(NewPlayer), T, P);
	AProjectACar* Car = Cast<AProjectACar>(Pawn);
	if (bOverride && Car)
	{
		// World Partition may not have streamed the ground in yet this far from the PlayerStart: hold the car still until a trace
		// down finds a surface, then set it just above it (gives up holding after ~20 s)
		Car->GetMesh()->SetSimulatePhysics(false);
		TSharedRef<int32> Tries = MakeShared<int32>(0);
		FTimerHandle H;
		GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(Car, [Car, Tries]()
		{
			const FVector L = Car->GetActorLocation();
			FHitResult Hit;
			FCollisionQueryParams Q(TEXT("SpawnGround"), false, Car);
			const bool bGround = Car->GetWorld()->LineTraceSingleByChannel(Hit, L + FVector(0, 0, 3000), L - FVector(0, 0, 5000), ECC_Visibility, Q);
			if (bGround || ++(*Tries) > 80)
			{
				if (bGround)
				{
					Car->SetActorLocation(Hit.ImpactPoint + FVector(0, 0, 80), false, nullptr, ETeleportType::TeleportPhysics);
				}
				Car->GetMesh()->SetSimulatePhysics(true);
				UE_LOG(LogTemp, Display, TEXT("[ProjectASpawn] car placed at %s (%s)"), *Car->GetActorLocation().ToString(), bGround ? TEXT("ground found") : TEXT("no ground"));
				Car->GetWorldTimerManager().ClearAllTimersForObject(Car);
			}
		}), 0.25f, true);
	}
	return Pawn;
}

void AProjectAGameMode::StartPlay()
{
	if (!TActorIterator<AProjectATimeOfDay>(GetWorld()))
	{
		FActorSpawnParameters P;
		P.ObjectFlags |= RF_Transient;
		GetWorld()->SpawnActor<AProjectATimeOfDay>(FVector::ZeroVector, FRotator::ZeroRotator, P);
	}
	Super::StartPlay();
}

void AProjectAHUD::DrawHUD()
{
	Super::DrawHUD();
	const AProjectACar* Car = Cast<AProjectACar>(GetOwningPawn());
	if (!Car || !Canvas)
	{
		return;
	}
	UFont* Big = GEngine->GetLargeFont();
	UFont* Small = GEngine->GetSmallFont();
	const float S = Canvas->ClipY / 1080.f;
	const int32 Gear = Car->GetGear();
	const FString Speed = FString::Printf(TEXT("%d"), FMath::RoundToInt(FMath::Abs(Car->GetSpeedKmh())));
	const FString GearTxt = Gear < 0 ? TEXT("R") : Gear == 0 ? TEXT("N") : FString::FromInt(Gear);
	const float X = Canvas->ClipX - 260.f * S, Y = Canvas->ClipY - 170.f * S;
	DrawText(Speed, FLinearColor::White, X, Y, Big, 3.2f * S);
	DrawText(TEXT("km/h"), FLinearColor(0.8f, 0.8f, 0.8f), X + 4.f * S, Y + 92.f * S, Small, 1.4f * S);
	DrawText(GearTxt, FLinearColor::White, X + 170.f * S, Y + 18.f * S, Big, 2.0f * S);
	DrawText(FString::Printf(TEXT("%04.0f rpm"), Car->GetEngineRpm()), FLinearColor(0.7f, 0.7f, 0.7f), X + 60.f * S, Y + 92.f * S, Small, 1.4f * S);
	for (TActorIterator<AProjectATimeOfDay> It(GetWorld()); It; ++It)
	{
		DrawText(It->GetClockText(), FLinearColor::White, Canvas->ClipX - 150.f * S, 30.f * S, Big, 1.6f * S);   // clock, top right
		break;
	}
	DrawText(TEXT("W/S or triggers: drive   A/D or stick: steer   Space: handbrake   C: camera   R: reset   Backspace: respawn at Napier   T: +1 hour"),
		FLinearColor(1.f, 1.f, 1.f, 0.55f), 24.f * S, Canvas->ClipY - 40.f * S, Small, 1.1f * S);
}
