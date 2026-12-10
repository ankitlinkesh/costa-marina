// Project A: the drivable car (Chaos wheeled vehicle). Model: Khronos "Car Concept" (CC BY 4.0, Eric Chadwick / Darmstadt Graphics Group),
// logos removed and rigged by Tools/blender_scripts/vehicle/prep_car.py, imported by Game/Scripts/setup_car.py.
#pragma once

#include "CoreMinimal.h"
#include "WheeledVehiclePawn.h"
#include "ChaosVehicleWheel.h"
#include "ProjectACar.generated.h"

class UCameraComponent;
class USpringArmComponent;
class UStaticMeshComponent;
class UInputAction;
class UInputMappingContext;
struct FInputActionValue;

UCLASS()
class PROJECTA_API UProjectACarWheelFront : public UChaosVehicleWheel
{
	GENERATED_BODY()
public:
	UProjectACarWheelFront();
};

UCLASS()
class PROJECTA_API UProjectACarWheelRear : public UChaosVehicleWheel
{
	GENERATED_BODY()
public:
	UProjectACarWheelRear();
};

UCLASS(config = Game)
class PROJECTA_API AProjectACar : public AWheeledVehiclePawn
{
	GENERATED_BODY()

public:
	AProjectACar();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void NotifyControllerChanged() override;
	virtual void NotifyHit(UPrimitiveComponent* MyComp, AActor* Other, UPrimitiveComponent* OtherComp, bool bSelfMoved, FVector HitLocation,
		FVector HitNormal, FVector NormalImpulse, const FHitResult& Hit) override;

	/** km/h, signed (negative when reversing). */
	UFUNCTION(BlueprintPure, Category = "Project A")
	float GetSpeedKmh() const;
	UFUNCTION(BlueprintPure, Category = "Project A")
	int32 GetGear() const;
	UFUNCTION(BlueprintPure, Category = "Project A")
	float GetEngineRpm() const;
	/** Wheels currently on terrain rather than a road (0-4). */
	UFUNCTION(BlueprintPure, Category = "Project A")
	int32 GetOffRoadWheels() const { return OffRoadWheels; }

	/** Put the car back on its wheels, a little above where it is, facing the same way. */
	UFUNCTION(BlueprintCallable, Category = "Project A")
	void ResetUpright();

	static const FName WheelBones[4];

protected:
	UPROPERTY(VisibleAnywhere, Category = "Camera")
	TObjectPtr<USpringArmComponent> ChaseArm;
	UPROPERTY(VisibleAnywhere, Category = "Camera")
	TObjectPtr<UCameraComponent> ChaseCamera;
	UPROPERTY(VisibleAnywhere, Category = "Camera")
	TObjectPtr<UCameraComponent> CockpitCamera;
	UPROPERTY(VisibleAnywhere, Category = "Wheels")
	TArray<TObjectPtr<UStaticMeshComponent>> WheelMeshes;

	UPROPERTY(Transient)
	TObjectPtr<UInputMappingContext> Mapping;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> ThrottleAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> BrakeAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> SteerAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> HandbrakeAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> CameraAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> ResetAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> LookAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> TimeAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> RespawnAction;
	UPROPERTY(Transient)
	TObjectPtr<UInputAction> MouseLookAction;

private:
	void BuildInput();
	void OnThrottle(const FInputActionValue& V);
	void OnBrake(const FInputActionValue& V);
	void OnSteer(const FInputActionValue& V);
	void OnHandbrake(const FInputActionValue& V);
	void OnLook(const FInputActionValue& V);
	void OnMouseLook(const FInputActionValue& V);
	void OnCamera();
	void OnReset();
	void OnTimeSkip();
	void OnRespawn();
	void UpdateWheelVisuals();
	void UpdateSurfaces();
	void UpdateAutoDrive(float DeltaSeconds);
	float AutoDriveSteer();
	void UpdateSteering(float DeltaSeconds);
	void UpdateStability();
	void UpdateCameraFeel(float DeltaSeconds);

	/** Yaw-damping stability assist (see UpdateStability). */
	UPROPERTY(EditAnywhere, Category = "Project A")
	bool bStabilityAssist = true;
	float SteerTarget = 0.f;
	float SteerApplied = 0.f;
	float ShakeTime = 0.f;
	int32 PerfFrames = 0;
	float PerfSeconds = 0.f;

	FVector WheelRest[4] = {};
	uint8 WheelSurface[4] = { 255, 255, 255, 255 };   // 0 road, 1 off-road, 2 airborne
	int32 OffRoadWheels = 0;
	bool bCockpit = false;
	FVector2D Look = FVector2D::ZeroVector;
	FVector2D MouseLook = FVector2D::ZeroVector;   // mouse orbit offset (yaw, pitch degrees); eases back after MouseIdle s
	float MouseIdle = 0.f;

	// -PAAutoDrive=<seconds>: follow the road on full throttle, log speed, position and wheel contact, take screenshots, then quit.
	float AutoDriveSeconds = 0.f;
	float AutoDriveTime = 0.f;
	float AutoDriveNextLog = 0.f;
	int32 AutoDriveShots = 0;
	int32 HitLogs = 0;
	FVector AutoDriveStart = FVector::ZeroVector;
};
