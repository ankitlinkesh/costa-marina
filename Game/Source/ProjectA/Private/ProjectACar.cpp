#include "ProjectACar.h"

#include "Camera/CameraComponent.h"
#include "ChaosWheeledVehicleMovementComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/LocalPlayer.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerStart.h"
#include "EngineUtils.h"
#include "GameFramework/SpringArmComponent.h"
#include "HAL/IConsoleManager.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/CommandLine.h"
#include "PhysicsEngine/PhysicsAsset.h"
#include "Engine/World.h"
#include "Engine/OverlapResult.h"
#include "Engine/StaticMeshActor.h"
#include "UObject/ConstructorHelpers.h"
#include "UnrealClient.h"
#include "RHI.h"
#include "EngineUtils.h"
#include "ProjectATimeOfDay.h"

DEFINE_LOG_CATEGORY_STATIC(LogProjectACar, Log, All);

const FName AProjectACar::WheelBones[4] = { TEXT("wheel_fl"), TEXT("wheel_fr"), TEXT("wheel_rl"), TEXT("wheel_rr") };

namespace
{
	// Measured on the model by prep_car.py (CAR_OK line): wheel radius 38.4 cm, tyre width 28 cm, wheelbase 280 cm, track 195 cm.
	constexpr float WheelRadiusCm = 38.4f;
	constexpr float WheelWidthCm = 28.f;
	constexpr float RoadFriction = 3.2f;       // FrictionForceMultiplier on tarmac
	constexpr float OffRoadGrip = 0.7f;        // share of that grip on terrain (grass, dirt, sand)
	constexpr float OffRoadDragN = 1300.f;     // extra rolling resistance per off-road wheel at 100 km/h (N), linear in speed
	const TCHAR* CarDir = TEXT("/Game/Vehicles/Car01/");

	void TuneWheel(UChaosVehicleWheel* W, bool bFront)
	{
		W->WheelRadius = WheelRadiusCm;
		W->WheelWidth = WheelWidthCm;
		W->WheelMass = 22.f;
		W->FrictionForceMultiplier = RoadFriction;
		W->CorneringStiffness = 1200.f;
		W->SideSlipModifier = 1.f;
		W->SlipThreshold = 25.f;
		W->SkidThreshold = 25.f;
		W->AxleType = bFront ? EAxleType::Front : EAxleType::Rear;
		W->bAffectedBySteering = bFront;
		W->MaxSteerAngle = bFront ? 38.f : 0.f;
		W->bAffectedByBrake = true;
		W->bAffectedByHandbrake = !bFront;
		W->bAffectedByEngine = true;          // all-wheel drive, rear-biased (see the differential)
		W->bABSEnabled = true;
		W->bTractionControlEnabled = true;
		W->MaxBrakeTorque = bFront ? 3200.f : 2200.f;
		W->MaxHandBrakeTorque = 5000.f;
		W->SuspensionMaxRaise = 10.f;
		W->SuspensionMaxDrop = 10.f;
		W->SuspensionDampingRatio = 0.75f;
		W->SpringRate = 650.f;
		W->SpringPreload = 120.f;
		W->RollbarScaling = 0.6f;
		W->SweepShape = ESweepShape::Spherecast;
	}
}

UProjectACarWheelFront::UProjectACarWheelFront() { TuneWheel(this, true); }
UProjectACarWheelRear::UProjectACarWheelRear() { TuneWheel(this, false); }

AProjectACar::AProjectACar()
{
	PrimaryActorTick.bCanEverTick = true;

	static ConstructorHelpers::FObjectFinderOptional<USkeletalMesh> BodyMesh(TEXT("/Game/Vehicles/Car01/SK_Car01.SK_Car01"));
	if (BodyMesh.Succeeded())
	{
		GetMesh()->SetSkeletalMesh(BodyMesh.Get());
	}
	GetMesh()->SetSimulatePhysics(true);
	GetMesh()->SetCollisionProfileName(UCollisionProfile::Vehicle_ProfileName);
	GetMesh()->BodyInstance.bUseCCD = true;   // road surfaces are thin trimesh sheets over the terrain: a kerb hit at speed tunnelled the car under the asphalt
	// Unreal materials (made by setup_car.py) over the FBX ones, by slot name: clear paint, tinted glass, dark trim, lit lamps.
	static const TCHAR* SlotMaterials[][2] = {
		{ TEXT("Paint_1_Carmine"), TEXT("M_Car01_Paint") }, { TEXT("Paint_2_Carmine"), TEXT("M_Car01_PaintDark") },
		{ TEXT("Glass"), TEXT("M_Car01_Glass") }, { TEXT("Mirror"), TEXT("M_Car01_Mirror") }, { TEXT("Material_2"), TEXT("M_Car01_Trim") },
		{ TEXT("Dashboard"), TEXT("M_Car01_Display") }, { TEXT("Headlight"), TEXT("M_Car01_Headlight") },
		{ TEXT("Brakelight"), TEXT("M_Car01_Brakelight") }, { TEXT("Signallight"), TEXT("M_Car01_Signal") } };
	for (const auto& SM : SlotMaterials)
	{
		const FString Path = FString::Printf(TEXT("/Game/Vehicles/Car01/%s.%s"), SM[1], SM[1]);   // must outlive the finder
		ConstructorHelpers::FObjectFinder<UMaterialInterface> Mat(*Path);
		if (Mat.Succeeded())
		{
			GetMesh()->SetMaterialByName(SM[0], Mat.Object);
		}
	}

	static const TCHAR* WheelAssets[4] = {
		TEXT("/Game/Vehicles/Car01/SM_Car01_Wheel_FL.SM_Car01_Wheel_FL"), TEXT("/Game/Vehicles/Car01/SM_Car01_Wheel_FR.SM_Car01_Wheel_FR"),
		TEXT("/Game/Vehicles/Car01/SM_Car01_Wheel_RL.SM_Car01_Wheel_RL"), TEXT("/Game/Vehicles/Car01/SM_Car01_Wheel_RR.SM_Car01_Wheel_RR") };
	for (int32 I = 0; I < 4; ++I)
	{
		ConstructorHelpers::FObjectFinderOptional<UStaticMesh> WheelMesh(WheelAssets[I]);
		UStaticMeshComponent* C = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("Wheel_%s"), *WheelBones[I].ToString()));
		C->SetupAttachment(GetMesh());
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetGenerateOverlapEvents(false);
		if (WheelMesh.Succeeded())
		{
			C->SetStaticMesh(WheelMesh.Get());
		}
		WheelMeshes.Add(C);
	}

	ChaseArm = CreateDefaultSubobject<USpringArmComponent>(TEXT("ChaseArm"));
	ChaseArm->SetupAttachment(GetMesh());
	ChaseArm->SetRelativeLocation(FVector(0.f, 0.f, 110.f));
	ChaseArm->SetRelativeRotation(FRotator(-9.f, 0.f, 0.f));
	ChaseArm->TargetArmLength = 720.f;
	ChaseArm->SocketOffset = FVector(0.f, 0.f, 60.f);
	ChaseArm->bEnableCameraLag = true;
	ChaseArm->CameraLagSpeed = 9.f;
	ChaseArm->bEnableCameraRotationLag = true;
	ChaseArm->CameraRotationLagSpeed = 6.f;
	ChaseArm->bInheritPitch = false;
	ChaseArm->bInheritRoll = false;
	ChaseArm->bDoCollisionTest = true;
	ChaseCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("ChaseCamera"));
	ChaseCamera->SetupAttachment(ChaseArm, USpringArmComponent::SocketName);
	ChaseCamera->FieldOfView = 80.f;

	CockpitCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("CockpitCamera"));
	CockpitCamera->SetupAttachment(GetMesh());
	// driver's eyes: this concept car has a centre seat and wheel. Measured from the model (prep_car.py coordinates): the seat back rises to
	// z 104 at x 0..20, the cushion runs to x 45, the wheel is at x 78..91 (top z 80) and the roof is at z 112, so the head sits just in
	// front of the seat back. x 10 put the camera inside the seat back and filled the view with red upholstery.
	CockpitCamera->SetRelativeLocation(FVector(35.f, 0.f, 97.f));
	CockpitCamera->FieldOfView = 85.f;
	CockpitCamera->SetAutoActivate(false);
	for (UCameraComponent* Cam : { ChaseCamera.Get(), CockpitCamera.Get() })
	{
		Cam->PostProcessSettings.bOverride_MotionBlurAmount = true;
		Cam->PostProcessSettings.MotionBlurAmount = 0.05f;   // a hint only: blur lowered perceived speed in a 2017 study; FOV and shake carry it
		Cam->PostProcessSettings.bOverride_MotionBlurMax = true;
		Cam->PostProcessSettings.MotionBlurMax = 2.f;
	}

	UChaosWheeledVehicleMovementComponent* M = CastChecked<UChaosWheeledVehicleMovementComponent>(GetVehicleMovement());
	M->Mass = 1450.f;
	M->ChassisWidth = 200.f;
	M->ChassisHeight = 125.f;
	M->DragCoefficient = 0.31f;
	M->DownforceCoefficient = 0.6f;
	M->bEnableCenterOfMassOverride = false;   // the override is in root-bone space; the chassis boxes already give a low centre of mass
	M->CenterOfMassOverride = FVector(-5.f, 0.f, 42.f);
	M->bReverseAsBrake = true;
	M->bThrottleAsBrake = true;
	M->bLegacyWheelFrictionPosition = false;
	M->WheelSetups.SetNum(4);
	for (int32 I = 0; I < 4; ++I)
	{
		M->WheelSetups[I].WheelClass = I < 2 ? UProjectACarWheelFront::StaticClass() : UProjectACarWheelRear::StaticClass();
		M->WheelSetups[I].BoneName = WheelBones[I];
		M->WheelSetups[I].AdditionalOffset = FVector::ZeroVector;
	}

	FRichCurve* Torque = M->EngineSetup.TorqueCurve.GetRichCurve();
	Torque->Reset();
	for (const FVector2f K : { FVector2f(0, 0.45f), FVector2f(1500, 0.72f), FVector2f(3000, 0.9f), FVector2f(4800, 1.f), FVector2f(6600, 0.92f), FVector2f(7600, 0.7f) })
	{
		Torque->AddKey(K.X, K.Y);
	}
	M->EngineSetup.MaxTorque = 620.f;
	M->EngineSetup.MaxRPM = 7600.f;
	M->EngineSetup.EngineIdleRPM = 900.f;
	M->EngineSetup.EngineBrakeEffect = 0.12f;
	M->EngineSetup.EngineRevUpMOI = 5.f;
	M->EngineSetup.EngineRevDownRate = 600.f;

	M->DifferentialSetup.DifferentialType = EVehicleDifferential::AllWheelDrive;
	M->DifferentialSetup.FrontRearSplit = 0.35f;

	M->TransmissionSetup.bUseAutomaticGears = true;
	M->TransmissionSetup.bUseAutoReverse = true;
	M->TransmissionSetup.FinalRatio = 3.7f;
	M->TransmissionSetup.ForwardGearRatios = { 3.3f, 2.15f, 1.55f, 1.18f, 0.94f, 0.77f };
	M->TransmissionSetup.ReverseGearRatios = { 3.1f };
	M->TransmissionSetup.ChangeUpRPM = 7000.f;
	M->TransmissionSetup.ChangeDownRPM = 2300.f;
	M->TransmissionSetup.GearChangeTime = 0.18f;
	M->TransmissionSetup.TransmissionEfficiency = 0.92f;

	M->SteeringSetup.SteeringType = ESteeringType::Ackermann;
	FRichCurve* Steer = M->SteeringSetup.SteeringCurve.GetRichCurve();
	Steer->Reset();
	Steer->AddKey(0.f, 1.f);      // full lock when slow
	Steer->AddKey(40.f, 0.62f);   // mph
	Steer->AddKey(90.f, 0.38f);
	Steer->AddKey(150.f, 0.26f);
}

void AProjectACar::BeginPlay()
{
	Super::BeginPlay();
	for (int32 I = 0; I < 4; ++I)
	{
		const int32 Bone = GetMesh()->GetBoneIndex(WheelBones[I]);
		WheelRest[I] = Bone != INDEX_NONE ? GetMesh()->GetBoneLocation(WheelBones[I], EBoneSpaces::ComponentSpace) : FVector::ZeroVector;
		if (Bone == INDEX_NONE)
		{
			UE_LOG(LogProjectACar, Error, TEXT("car mesh has no bone %s; run Game/Scripts/setup_car.py"), *WheelBones[I].ToString());
		}
		WheelMeshes[I]->SetRelativeLocation(WheelRest[I]);
	}
	UE_LOG(LogProjectACar, Display, TEXT("car ready: wheel FL at %s, RR at %s (component space, cm)"), *WheelRest[0].ToString(), *WheelRest[3].ToString());
	FParse::Value(FCommandLine::Get(), TEXT("PAAutoDrive="), AutoDriveSeconds);
	if (AutoDriveSeconds > 0.f)
	{
		AutoDriveStart = GetActorLocation();
		UE_LOG(LogProjectACar, Display, TEXT("[ProjectACar] autodrive %.0f s from %s"), AutoDriveSeconds, *AutoDriveStart.ToString());
	}
}

void AProjectACar::NotifyControllerChanged()
{
	Super::NotifyControllerChanged();
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (UEnhancedInputLocalPlayerSubsystem* Sub = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
		{
			BuildInput();
			Sub->AddMappingContext(Mapping, 0);
		}
	}
}

void AProjectACar::BuildInput()
{
	if (Mapping)
	{
		return;
	}
	Mapping = NewObject<UInputMappingContext>(this, TEXT("IMC_ProjectACar"));
	auto Make = [this](const TCHAR* Name, EInputActionValueType Type)
	{
		UInputAction* A = NewObject<UInputAction>(this, Name);
		A->ValueType = Type;
		return A;
	};
	auto Neg = [this](FEnhancedActionKeyMapping& Map) { Map.Modifiers.Add(NewObject<UInputModifierNegate>(this)); };

	ThrottleAction = Make(TEXT("IA_Throttle"), EInputActionValueType::Axis1D);
	Mapping->MapKey(ThrottleAction, EKeys::W);
	Mapping->MapKey(ThrottleAction, EKeys::Up);
	Mapping->MapKey(ThrottleAction, EKeys::Gamepad_RightTriggerAxis);

	BrakeAction = Make(TEXT("IA_Brake"), EInputActionValueType::Axis1D);
	Mapping->MapKey(BrakeAction, EKeys::S);
	Mapping->MapKey(BrakeAction, EKeys::Down);
	Mapping->MapKey(BrakeAction, EKeys::Gamepad_LeftTriggerAxis);

	SteerAction = Make(TEXT("IA_Steer"), EInputActionValueType::Axis1D);
	Mapping->MapKey(SteerAction, EKeys::D);
	Mapping->MapKey(SteerAction, EKeys::Right);
	Neg(Mapping->MapKey(SteerAction, EKeys::A));
	Neg(Mapping->MapKey(SteerAction, EKeys::Left));
	FEnhancedActionKeyMapping& Stick = Mapping->MapKey(SteerAction, EKeys::Gamepad_LeftX);
	UInputModifierDeadZone* Dz = NewObject<UInputModifierDeadZone>(this);
	Dz->LowerThreshold = 0.12f;
	Stick.Modifiers.Add(Dz);

	HandbrakeAction = Make(TEXT("IA_Handbrake"), EInputActionValueType::Boolean);
	Mapping->MapKey(HandbrakeAction, EKeys::SpaceBar);
	Mapping->MapKey(HandbrakeAction, EKeys::Gamepad_FaceButton_Bottom);

	CameraAction = Make(TEXT("IA_Camera"), EInputActionValueType::Boolean);
	Mapping->MapKey(CameraAction, EKeys::C);
	Mapping->MapKey(CameraAction, EKeys::Gamepad_FaceButton_Top);

	ResetAction = Make(TEXT("IA_Reset"), EInputActionValueType::Boolean);
	Mapping->MapKey(ResetAction, EKeys::R);
	Mapping->MapKey(ResetAction, EKeys::Gamepad_Special_Left);

	RespawnAction = Make(TEXT("IA_Respawn"), EInputActionValueType::Boolean);   // back to the PlayerStart (Napier Bridge)
	Mapping->MapKey(RespawnAction, EKeys::BackSpace);
	Mapping->MapKey(RespawnAction, EKeys::Gamepad_Special_Right);

	TimeAction = Make(TEXT("IA_TimeSkip"), EInputActionValueType::Boolean);   // skip an hour (day-night cycle)
	Mapping->MapKey(TimeAction, EKeys::T);
	Mapping->MapKey(TimeAction, EKeys::Gamepad_DPad_Up);

	LookAction = Make(TEXT("IA_Look"), EInputActionValueType::Axis2D);
	FEnhancedActionKeyMapping& LookX = Mapping->MapKey(LookAction, EKeys::Gamepad_RightX);
	FEnhancedActionKeyMapping& LookY = Mapping->MapKey(LookAction, EKeys::Gamepad_RightY);
	UInputModifierSwizzleAxis* Sw = NewObject<UInputModifierSwizzleAxis>(this);
	Sw->Order = EInputAxisSwizzle::YXZ;
	LookY.Modifiers.Add(Sw);
	(void)LookX;

	MouseLookAction = Make(TEXT("IA_MouseLook"), EInputActionValueType::Axis2D);
	Mapping->MapKey(MouseLookAction, EKeys::Mouse2D);
}

void AProjectACar::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	BuildInput();
	UEnhancedInputComponent* EIC = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!EIC)
	{
		UE_LOG(LogProjectACar, Error, TEXT("Enhanced Input is not the default input component; check DefaultInput.ini"));
		return;
	}
	for (ETriggerEvent E : { ETriggerEvent::Triggered, ETriggerEvent::Completed })
	{
		EIC->BindAction(ThrottleAction, E, this, &AProjectACar::OnThrottle);
		EIC->BindAction(BrakeAction, E, this, &AProjectACar::OnBrake);
		EIC->BindAction(SteerAction, E, this, &AProjectACar::OnSteer);
		EIC->BindAction(HandbrakeAction, E, this, &AProjectACar::OnHandbrake);
		EIC->BindAction(LookAction, E, this, &AProjectACar::OnLook);
	}
	EIC->BindAction(MouseLookAction, ETriggerEvent::Triggered, this, &AProjectACar::OnMouseLook);
	EIC->BindAction(CameraAction, ETriggerEvent::Started, this, &AProjectACar::OnCamera);
	EIC->BindAction(ResetAction, ETriggerEvent::Started, this, &AProjectACar::OnReset);
	EIC->BindAction(TimeAction, ETriggerEvent::Started, this, &AProjectACar::OnTimeSkip);
	EIC->BindAction(RespawnAction, ETriggerEvent::Started, this, &AProjectACar::OnRespawn);
}

void AProjectACar::OnTimeSkip()
{
	for (TActorIterator<AProjectATimeOfDay> It(GetWorld()); It; ++It)
	{
		It->SkipHours(1.f);
	}
}

void AProjectACar::OnThrottle(const FInputActionValue& V) { GetVehicleMovement()->SetThrottleInput(V.Get<float>()); }
void AProjectACar::OnBrake(const FInputActionValue& V) { GetVehicleMovement()->SetBrakeInput(V.Get<float>()); }
void AProjectACar::OnSteer(const FInputActionValue& V) { SteerTarget = V.Get<float>(); }   // applied, filtered, in UpdateSteering
void AProjectACar::OnHandbrake(const FInputActionValue& V) { GetVehicleMovement()->SetHandbrakeInput(V.Get<bool>()); }
void AProjectACar::OnLook(const FInputActionValue& V) { Look = V.Get<FVector2D>(); }

void AProjectACar::OnMouseLook(const FInputActionValue& V)
{
	const FVector2D D = V.Get<FVector2D>();
	MouseLook.X = FRotator::NormalizeAxis(MouseLook.X + D.X * 0.3f);
	MouseLook.Y = FMath::Clamp(MouseLook.Y + D.Y * 0.3f, -30.f, 35.f);
	MouseIdle = 0.f;
}

void AProjectACar::OnCamera()
{
	bCockpit = !bCockpit;
	ChaseCamera->SetActive(!bCockpit);
	CockpitCamera->SetActive(bCockpit);
}

void AProjectACar::OnReset() { ResetUpright(); }

void AProjectACar::OnRespawn()
{
	TActorIterator<APlayerStart> Start(GetWorld());
	if (!Start)
	{
		return;
	}
	SetActorLocationAndRotation(Start->GetActorLocation() + FVector(0.f, 0.f, 60.f), FRotator(0.f, Start->GetActorRotation().Yaw, 0.f), false, nullptr,
		ETeleportType::TeleportPhysics);
	GetMesh()->SetPhysicsLinearVelocity(FVector::ZeroVector);
	GetMesh()->SetPhysicsAngularVelocityInDegrees(FVector::ZeroVector);
}

void AProjectACar::NotifyHit(UPrimitiveComponent* MyComp, AActor* Other, UPrimitiveComponent* OtherComp, bool bSelfMoved, FVector HitLocation,
	FVector HitNormal, FVector NormalImpulse, const FHitResult& Hit)
{
	Super::NotifyHit(MyComp, Other, OtherComp, bSelfMoved, HitLocation, HitNormal, NormalImpulse, Hit);
	if (AutoDriveSeconds > 0.f && HitLogs < 12)
	{
		++HitLogs;
		UE_LOG(LogProjectACar, Display, TEXT("[ProjectACar] contact with %s / %s (%s) at %s normal %s"), Other ? *Other->GetName() : TEXT("-"),
			OtherComp ? *OtherComp->GetName() : TEXT("-"), OtherComp ? *OtherComp->GetClass()->GetName() : TEXT("-"), *HitLocation.ToString(),
			*HitNormal.ToString());
	}
}

void AProjectACar::ResetUpright()
{
	const FRotator Yaw(0.f, GetActorRotation().Yaw, 0.f);
	SetActorLocationAndRotation(GetActorLocation() + FVector(0.f, 0.f, 120.f), Yaw, false, nullptr, ETeleportType::TeleportPhysics);
	GetMesh()->SetPhysicsLinearVelocity(FVector::ZeroVector);
	GetMesh()->SetPhysicsAngularVelocityInDegrees(FVector::ZeroVector);
}

float AProjectACar::GetSpeedKmh() const { return GetVehicleMovement()->GetForwardSpeed() * 0.036f; }
int32 AProjectACar::GetGear() const { return GetVehicleMovement()->GetCurrentGear(); }
float AProjectACar::GetEngineRpm() const
{
	const UChaosWheeledVehicleMovementComponent* M = Cast<UChaosWheeledVehicleMovementComponent>(GetVehicleMovement());
	return M ? M->GetEngineRotationSpeed() : 0.f;
}

void AProjectACar::UpdateWheelVisuals()
{
	const UChaosWheeledVehicleMovementComponent* M = Cast<UChaosWheeledVehicleMovementComponent>(GetVehicleMovement());
	if (!M)
	{
		return;
	}
	for (int32 I = 0; I < 4 && I < M->Wheels.Num(); ++I)
	{
		const UChaosVehicleWheel* W = M->Wheels[I];
		if (!W)
		{
			continue;
		}
		// same as Chaos's own wheel controller: pitch = spin, yaw = steer, offset along the suspension axis
		WheelMeshes[I]->SetRelativeLocationAndRotation(WheelRest[I] - W->GetSuspensionAxis() * W->GetSuspensionOffset(),
			FRotator(W->GetRotationAngle(), W->GetSteerAngle(), 0.f));
	}
}

void AProjectACar::UpdateSurfaces()
{
	UChaosWheeledVehicleMovementComponent* M = Cast<UChaosWheeledVehicleMovementComponent>(GetVehicleMovement());
	if (!M || M->Wheels.Num() < 4)
	{
		return;
	}
	FCollisionQueryParams Q(TEXT("CarSurface"), false, this);
	OffRoadWheels = 0;
	for (int32 I = 0; I < 4; ++I)
	{
		const FVector W = GetMesh()->GetComponentTransform().TransformPosition(WheelRest[I]);
		FHitResult Hit;
		uint8 Surface = 2;
		if (GetWorld()->LineTraceSingleByChannel(Hit, W + GetActorUpVector() * 20.f, W - GetActorUpVector() * (WheelRadiusCm + 40.f), ECC_Visibility, Q))
		{
			// the importer names road chunk meshes SM_Roads_*; bridges and decks are SM_Structures_* (paved too); everything else is terrain
			const UStaticMeshComponent* SMC = Cast<UStaticMeshComponent>(Hit.GetComponent());
			const FString HitMesh = SMC && SMC->GetStaticMesh() ? SMC->GetStaticMesh()->GetName() : FString();
			Surface = (HitMesh.StartsWith(TEXT("SM_Roads")) || HitMesh.StartsWith(TEXT("SM_Structures"))) ? 0 : 1;
		}
		OffRoadWheels += Surface == 1 ? 1 : 0;
		if (Surface != WheelSurface[I] && Surface != 2)
		{
			M->SetWheelFrictionMultiplier(I, Surface == 0 ? RoadFriction : RoadFriction * OffRoadGrip);
		}
		WheelSurface[I] = Surface;
	}
	if (OffRoadWheels > 0)
	{
		const FVector V = GetMesh()->GetPhysicsLinearVelocity();
		const float Speed = V.Size();                     // cm/s
		if (Speed > 50.f)
		{
			const float N = OffRoadDragN * OffRoadWheels * FMath::Min(Speed / 2778.f, 2.f);   // 2778 cm/s = 100 km/h
			GetMesh()->AddForce(-V / Speed * N * 100.f);   // newtons -> kg cm/s^2
		}
	}
}

void AProjectACar::UpdateSteering(float DeltaSeconds)
{
	// Input filtering (Forza's "Normal" steering does the same): the wheel turns in at a limited rate that falls with speed and
	// returns to centre faster than it turns in, so a full stick flick at 150 km/h is a smooth lane change, not a spin. The
	// speed-dependent lock itself is SteeringSetup's curve.
	const float Kmh = FMath::Abs(GetSpeedKmh());
	const float InRate = FMath::GetMappedRangeValueClamped(FVector2f(20.f, 180.f), FVector2f(6.f, 2.2f), Kmh);   // full lock per second
	const float Rate = (FMath::Abs(SteerTarget) < FMath::Abs(SteerApplied) || SteerTarget * SteerApplied < 0.f) ? InRate * 1.8f : InRate;
	SteerApplied = FMath::FInterpConstantTo(SteerApplied, SteerTarget, DeltaSeconds, Rate);
	GetVehicleMovement()->SetSteeringInput(SteerApplied);
}

void AProjectACar::UpdateStability()
{
	// Stability assist: damp the part of the yaw rate the driver did not ask for (bicycle model: v tan(steer) / wheelbase), more
	// at speed. Catches snap oversteer on a gamepad without making the car understeer through normal corners. Off when slow or
	// on the handbrake, so slides on purpose still work.
	if (!bStabilityAssist || !GetMesh()->IsSimulatingPhysics())
	{
		return;
	}
	const float Speed = GetVehicleMovement()->GetForwardSpeed();        // cm/s
	if (FMath::Abs(Speed) < 800.f)
	{
		return;
	}
	const UChaosWheeledVehicleMovementComponent* M = Cast<UChaosWheeledVehicleMovementComponent>(GetVehicleMovement());
	if (!M || M->Wheels.Num() < 2 || !M->Wheels[0] || M->GetHandbrakeInput())
	{
		return;
	}
	constexpr float WheelbaseCm = 280.f;
	const float SteerRad = FMath::DegreesToRadians(0.5f * (M->Wheels[0]->GetSteerAngle() + M->Wheels[1]->GetSteerAngle()));
	const float WantYaw = Speed * FMath::Tan(SteerRad) / WheelbaseCm;      // rad/s
	const FVector Up = GetActorUpVector();
	const float Yaw = FVector::DotProduct(GetMesh()->GetPhysicsAngularVelocityInRadians(), Up);
	const float Excess = Yaw - WantYaw;
	if (FMath::Abs(Excess) < 0.08f)
	{
		return;
	}
	const float Gain = FMath::GetMappedRangeValueClamped(FVector2f(1000.f, 4000.f), FVector2f(0.15f, 0.55f), FMath::Abs(Speed));
	const float Inertia = GetMesh()->GetInertiaTensor().Z;                  // kg cm^2
	GetMesh()->AddTorqueInRadians(-Up * Excess * Gain * Inertia * 4.f, NAME_None, false);
}

void AProjectACar::UpdateCameraFeel(float DeltaSeconds)
{
	// Speed sensation (research: wider FOV with speed and light shake carry it; motion blur lowers perceived speed): chase FOV
	// 72 -> 86 degrees from 40 to 220 km/h, a small low-frequency shake above 150 km/h, cockpit FOV widens a little.
	const float Kmh = FMath::Abs(GetSpeedKmh());
	const float T = FMath::Clamp((Kmh - 40.f) / 180.f, 0.f, 1.f);
	const float Ease = T * T * (3.f - 2.f * T);
	ChaseCamera->SetFieldOfView(FMath::FInterpTo(ChaseCamera->FieldOfView, FMath::Lerp(72.f, 86.f, Ease), DeltaSeconds, 3.f));
	CockpitCamera->SetFieldOfView(FMath::FInterpTo(CockpitCamera->FieldOfView, FMath::Lerp(82.f, 90.f, Ease), DeltaSeconds, 3.f));
	ShakeTime += DeltaSeconds;
	const float Amp = FMath::Clamp((Kmh - 150.f) / 100.f, 0.f, 1.f) * 1.6f;   // cm
	const FVector Shake(0.f, FMath::PerlinNoise1D(ShakeTime * 7.f) * Amp, FMath::PerlinNoise1D(ShakeTime * 9.f + 31.f) * Amp);
	ChaseCamera->SetRelativeLocation(Shake);
	CockpitCamera->SetRelativeLocation(FVector(35.f, 0.f, 97.f) + Shake * 0.5f);
}

void AProjectACar::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	UpdateWheelVisuals();
	UpdateSurfaces();
	if (AutoDriveSeconds <= 0.f)
	{
		UpdateSteering(DeltaSeconds);
	}
	UpdateStability();
	UpdateCameraFeel(DeltaSeconds);
	// right stick or mouse orbits the chase camera; it eases back behind the car when released / 2 s after the mouse stops
	MouseIdle += DeltaSeconds;
	if (MouseIdle > 2.f)
	{
		MouseLook = FMath::Vector2DInterpTo(MouseLook, FVector2D::ZeroVector, DeltaSeconds, 1.5f);
	}
	const FRotator Target(-9.f - Look.Y * 25.f + MouseLook.Y, Look.X * 150.f + MouseLook.X, 0.f);
	ChaseArm->SetRelativeRotation(FMath::RInterpTo(ChaseArm->GetRelativeRotation(), Target, DeltaSeconds, 6.f));
	if (AutoDriveSeconds > 0.f)
	{
		UpdateAutoDrive(DeltaSeconds);
	}
}

float AProjectACar::AutoDriveSteer()
{
	// Keep the test drive on the road: probe a row of points across the road some distance ahead, find the run of road surface nearest
	// the current heading and steer at its middle. Steering at zero let the car drift off curves onto the sand.
	const FVector Loc = GetActorLocation();
	const FVector Fwd = GetActorForwardVector().GetSafeNormal2D();
	const FVector Right = GetActorRightVector().GetSafeNormal2D();
	const float Ahead = FMath::Clamp(GetMesh()->GetPhysicsLinearVelocity().Size2D() * 0.8f, 1200.f, 4000.f);   // cm, ~0.8 s ahead
	constexpr int32 N = 25;
	constexpr float Step = 75.f;                                                                             // +-9 m across
	bool bRoad[N];
	FCollisionQueryParams Q(TEXT("CarAutoSteer"), false, this);
	for (int32 I = 0; I < N; ++I)
	{
		const FVector P = Loc + Fwd * Ahead + Right * ((I - N / 2) * Step);
		FHitResult Hit;
		bRoad[I] = false;
		if (GetWorld()->LineTraceSingleByChannel(Hit, P + FVector(0, 0, 3000), P - FVector(0, 0, 3000), ECC_Visibility, Q))
		{
			const UStaticMeshComponent* SMC = Cast<UStaticMeshComponent>(Hit.GetComponent());
			const FString HitMesh = SMC && SMC->GetStaticMesh() ? SMC->GetStaticMesh()->GetName() : FString();
			bRoad[I] = HitMesh.StartsWith(TEXT("SM_Roads")) || HitMesh.StartsWith(TEXT("SM_Structures"));
		}
	}
	float Best = TNumericLimits<float>::Max();
	float Target = 0.f;
	bool bFound = false;
	for (int32 I = 0; I < N;)
	{
		if (!bRoad[I]) { ++I; continue; }
		int32 J = I;
		while (J + 1 < N && bRoad[J + 1]) { ++J; }
		const float Mid = ((I + J) * 0.5f - N / 2) * Step;
		if (FMath::Abs(Mid) < Best) { Best = FMath::Abs(Mid); Target = Mid; bFound = true; }
		I = J + 1;
	}
	if (!bFound)
	{
		return 0.f;
	}
	const float Angle = FMath::Atan2(Target, Ahead);                 // radians, + is to the right
	return FMath::Clamp(Angle / FMath::DegreesToRadians(12.f), -1.f, 1.f);
}

void AProjectACar::UpdateAutoDrive(float DeltaSeconds)
{
	AutoDriveTime += DeltaSeconds;
	++PerfFrames;
	PerfSeconds += DeltaSeconds;
	GetVehicleMovement()->SetThrottleInput(AutoDriveTime > 1.f ? 1.f : 0.f);
	GetVehicleMovement()->SetSteeringInput(AutoDriveSteer());
	if (AutoDriveTime >= AutoDriveNextLog)
	{
		AutoDriveNextLog += 1.f;
		const UChaosWheeledVehicleMovementComponent* M = Cast<UChaosWheeledVehicleMovementComponent>(GetVehicleMovement());
		int32 Contact = 0;
		for (int32 I = 0; M && I < M->GetNumWheels(); ++I)
		{
			Contact += M->GetWheelState(I).bInContact ? 1 : 0;
		}
		const FVector L = GetActorLocation();
		if (AutoDriveTime < 2.5f)
		{
			// diagnostics: what is under each wheel, and is the body really simulating
			UE_LOG(LogProjectACar, Display, TEXT("[ProjectACar] diag simulating=%d mass=%.0f kg vel=%s phys_asset=%s wheels=%d"),
				GetMesh()->IsSimulatingPhysics(), GetMesh()->GetMass(), *GetMesh()->GetPhysicsLinearVelocity().ToString(),
				GetMesh()->GetPhysicsAsset() ? *GetMesh()->GetPhysicsAsset()->GetName() : TEXT("none"), M ? M->Wheels.Num() : -1);
			FCollisionQueryParams Q(TEXT("CarDiag"), true, this);
			UE_LOG(LogProjectACar, Display, TEXT("[ProjectACar] diag gravity world=%.0f body_gravity=%d"), GetWorld()->GetGravityZ(), GetMesh()->IsGravityEnabled());
			TArray<FOverlapResult> Over;
			const FCollisionObjectQueryParams AllObjects(FCollisionObjectQueryParams::AllObjects);
			GetWorld()->OverlapMultiByObjectType(Over, GetActorLocation() + GetActorUpVector() * 50.f, GetActorQuat(), AllObjects,
				FCollisionShape::MakeBox(FVector(230.f, 110.f, 40.f)), Q);
			for (const FOverlapResult& O : Over)
			{
				const UPrimitiveComponent* C = O.GetComponent();
				UE_LOG(LogProjectACar, Display, TEXT("[ProjectACar] diag overlapping %s / %s (object type %d, mobility %d)"),
					O.GetActor() ? *O.GetActor()->GetName() : TEXT("-"), C ? *C->GetName() : TEXT("-"), C ? (int32)C->GetCollisionObjectType() : -1,
					C ? (int32)C->Mobility : -1);
			}
			for (int32 I = 0; I < 4; ++I)
			{
				const FVector W = GetMesh()->GetComponentTransform().TransformPosition(WheelRest[I]);
				FHitResult Hit;
				const bool bHit = GetWorld()->LineTraceSingleByChannel(Hit, W + FVector(0, 0, 200), W - FVector(0, 0, 600), ECC_WorldDynamic, Q);
				UE_LOG(LogProjectACar, Display, TEXT("[ProjectACar] diag wheel %d at z=%.1f: ground %s z=%.1f (%s); wheel mesh %s visible=%d at %s"), I, W.Z,
					bHit ? TEXT("hit") : TEXT("none"), bHit ? Hit.ImpactPoint.Z : 0.0, bHit && Hit.GetComponent() ? *Hit.GetComponent()->GetName() : TEXT("-"),
					WheelMeshes[I]->GetStaticMesh() ? *WheelMeshes[I]->GetStaticMesh()->GetName() : TEXT("NONE"), WheelMeshes[I]->IsVisible(),
					*WheelMeshes[I]->GetComponentLocation().ToString());
			}
		}
		// performance over the last second: average frame time and the GPU's time for the last frame
		const float FrameMs = PerfFrames > 0 ? PerfSeconds * 1000.f / PerfFrames : 0.f;
		const float GpuMs = FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles());
		PerfFrames = 0;
		PerfSeconds = 0.f;
		UE_LOG(LogProjectACar, Display, TEXT("[ProjectACar] t=%.1f speed=%.1f km/h gear=%d rpm=%.0f wheels_on_ground=%d offroad=%d dist=%.1f m z=%.1f cm pitch=%.1f roll=%.1f fps=%.0f frame=%.1f ms gpu=%.1f ms ram=%.1f GB"),
			AutoDriveTime, GetSpeedKmh(), GetGear(), GetEngineRpm(), Contact, OffRoadWheels, FVector::Dist2D(L, AutoDriveStart) / 100.f, L.Z,
			GetActorRotation().Pitch, GetActorRotation().Roll, FrameMs > 0.f ? 1000.f / FrameMs : 0.f, FrameMs, GpuMs,
			FPlatformMemory::GetStats().UsedPhysical / 1073741824.0);
	}
	const float ShotEvery = FMath::Max(2.f, AutoDriveSeconds / 4.f);
	const float NextShot = 1.5f + AutoDriveShots * ShotEvery;
	// shot 2 is from the cockpit; switch a second early so the shot is not taken on the camera cut (that frame is all motion blur)
	const bool bWantCockpit = AutoDriveShots == 2 && AutoDriveTime >= NextShot - 1.f;
	if (AutoDriveShots < 4 && bWantCockpit != bCockpit && (bWantCockpit || AutoDriveTime >= NextShot - 1.f))
	{
		OnCamera();
	}
	if (AutoDriveTime >= NextShot && AutoDriveShots < 4)
	{
		FScreenshotRequest::RequestScreenshot(FString::Printf(TEXT("drive_%d"), AutoDriveShots), false, false);
		++AutoDriveShots;
	}
	if (AutoDriveTime >= AutoDriveSeconds)
	{
		UE_LOG(LogProjectACar, Display, TEXT("[ProjectACar] autodrive done"));
		AutoDriveSeconds = 0.f;
		UKismetSystemLibrary::QuitGame(this, nullptr, EQuitPreference::Quit, false);
	}
}
