// Editor helpers for vehicles, callable from Python (unreal.ProjectAVehicleTools).
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "ProjectAVehicleTools.generated.h"

class UPhysicsAsset;
class USkeletalMesh;
class UStaticMesh;

UCLASS()
class PROJECTAEDITOR_API UProjectAVehicleTools : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/**
	 * Build a physics asset with one body on the `root` bone: a chassis box (full length, between ground clearance and the waistline)
	 * and a smaller cabin box. Wheel bones get no bodies (Chaos uses suspension traces for the wheels). Assigns it to the mesh.
	 * Sizes come from the mesh bounds; `ClearanceCm` is the gap under the chassis box, `WidthFraction` drops the mirrors.
	 */
	UFUNCTION(BlueprintCallable, Category = "Project A|Vehicles")
	static UPhysicsAsset* BuildChassisPhysics(USkeletalMesh* Mesh, const FString& AssetPath, float ClearanceCm = 22.f, float WaistCm = 78.f,
		float WidthFraction = 0.84f);

	/** Trunk collision for a scanned tree mesh (SM_Scan_<species>): one capsule round the lower trunk, sized from the species' trunk radius. */
	UFUNCTION(BlueprintCallable, Category = "Project A|Foliage")
	static bool ApplyScannedTreeCollision(UStaticMesh* Mesh);
};
