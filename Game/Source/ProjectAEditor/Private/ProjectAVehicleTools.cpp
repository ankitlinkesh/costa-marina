#include "ProjectAVehicleTools.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "Engine/SkeletalMesh.h"
#include "PhysicsEngine/BodySetup.h"
#include "PhysicsEngine/PhysicsAsset.h"
#include "PhysicsEngine/SkeletalBodySetup.h"
#include "ReferenceSkeleton.h"
#include "Engine/StaticMesh.h"
#include "ProjectAVegetation.h"
#include "UObject/Package.h"

UPhysicsAsset* UProjectAVehicleTools::BuildChassisPhysics(USkeletalMesh* Mesh, const FString& AssetPath, float ClearanceCm, float WaistCm, float WidthFraction)
{
	if (!Mesh)
	{
		return nullptr;
	}
	const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
	if (Ref.FindBoneIndex(TEXT("root")) == INDEX_NONE)
	{
		UE_LOG(LogTemp, Error, TEXT("BuildChassisPhysics: %s has no `root` bone"), *Mesh->GetName());
		return nullptr;
	}
	const FBox B = Mesh->GetImportedBounds().GetBox();
	const FVector Size = B.GetSize();
	const FVector C = B.GetCenter();
	const float Top = B.Max.Z;

	UPackage* Pkg = CreatePackage(*AssetPath);
	const FName Name(*FPackageName::GetLongPackageAssetName(AssetPath));
	UPhysicsAsset* PA = NewObject<UPhysicsAsset>(Pkg, Name, RF_Public | RF_Standalone | RF_Transactional);
	PA->SetPreviewMesh(Mesh, false);

	USkeletalBodySetup* Body = NewObject<USkeletalBodySetup>(PA, NAME_None, RF_Transactional);
	Body->BoneName = TEXT("root");
	Body->PhysicsType = PhysType_Default;
	Body->CollisionTraceFlag = CTF_UseSimpleAsComplex;
	// chassis: full length (a little short of the bumpers), between the ground clearance and the waistline
	FKBoxElem Chassis(Size.X * 0.96f, Size.Y * WidthFraction, WaistCm - ClearanceCm);
	Chassis.Center = FVector(C.X, C.Y, (WaistCm + ClearanceCm) * 0.5f);
	Body->AggGeom.BoxElems.Add(Chassis);
	// cabin: the middle 45 % of the length, up to the roof
	FKBoxElem Cabin(Size.X * 0.45f, Size.Y * WidthFraction * 0.8f, FMath::Max(10.f, Top - WaistCm - 4.f));
	Cabin.Center = FVector(C.X - Size.X * 0.04f, C.Y, (Top - 4.f + WaistCm) * 0.5f);
	Cabin.SetContributeToMass(false);   // collision only: keeps the centre of mass down in the chassis, like a real car's
	Body->AggGeom.BoxElems.Add(Cabin);
	// Shapes live in the root bone's space, not the component's. Blender's root bone points up, so without this the chassis box
	// becomes a 4 m pillar standing under the car.
	const FTransform RootTM = Ref.GetRefBonePose()[Ref.FindBoneIndex(TEXT("root"))];
	for (FKBoxElem& E : Body->AggGeom.BoxElems)
	{
		const FQuat LocalRot = RootTM.GetRotation().Inverse() * E.Rotation.Quaternion();
		E.Center = RootTM.InverseTransformPosition(E.Center);
		E.Rotation = LocalRot.Rotator();
		// the root bone can carry the FBX unit scale (x100 from Blender): sizes must be divided by it as well
		const FVector S = RootTM.GetScale3D().GetAbs();
		const FVector Local = LocalRot.Inverse().RotateVector(FVector(E.X, E.Y, E.Z)).GetAbs();
		E.X = Local.X / FMath::Max(S.X, 1e-4);
		E.Y = Local.Y / FMath::Max(S.Y, 1e-4);
		E.Z = Local.Z / FMath::Max(S.Z, 1e-4);
	}
	Body->CreatePhysicsMeshes();
	PA->SkeletalBodySetups.Add(Body);
	PA->UpdateBodySetupIndexMap();
	PA->UpdateBoundsBodiesArray();

	Mesh->Modify();
	Mesh->SetPhysicsAsset(PA);
	FAssetRegistryModule::AssetCreated(PA);
	PA->MarkPackageDirty();
	Mesh->MarkPackageDirty();
	UE_LOG(LogTemp, Display, TEXT("BuildChassisPhysics: root bone %s scale %s; %s bounds %s; chassis %s at %s; cabin %s at %s"), *RootTM.GetRotation().Rotator().ToString(), *RootTM.GetScale3D().ToString(), *Mesh->GetName(), *Size.ToString(),
		*FVector(Chassis.X, Chassis.Y, Chassis.Z).ToString(), *Chassis.Center.ToString(), *FVector(Cabin.X, Cabin.Y, Cabin.Z).ToString(),
		*Cabin.Center.ToString());
	return PA;
}

bool UProjectAVehicleTools::ApplyScannedTreeCollision(UStaticMesh* Mesh)
{
	if (!Mesh)
	{
		return false;
	}
	// SM_Scan_<snake name> -> species id (same naming rule as the world importer)
	const FString Want = Mesh->GetName().RightChop(8).ToLower();
	for (int32 S = 0; S < ProjectAVegetation::NumSpecies; ++S)
	{
		FString Base = ProjectAVegetation::SpeciesName(S);
		if (Base.StartsWith(TEXT("Tree")) && Base.Len() > 4 && FChar::IsUpper(Base[4])) { Base.RightChopInline(4); }
		FString Snake;
		for (int32 I = 0; I < Base.Len(); ++I)
		{
			if (I > 0 && FChar::IsUpper(Base[I])) { Snake.AppendChar(TEXT('_')); }
			Snake.AppendChar(FChar::ToLower(Base[I]));
		}
		if (Snake != Want)
		{
			continue;
		}
		Mesh->Modify();
		Mesh->CreateBodySetup();
		UBodySetup* Body = Mesh->GetBodySetup();
		Body->AggGeom.EmptyElements();
		Body->CollisionTraceFlag = CTF_UseSimpleAsComplex;
		const float R = ProjectAVegetation::TrunkRadiusCm(S);
		if (R > 0.f)
		{
			FKSphylElem Cap(R, 400.f);
			Cap.Center = FVector(0, 0, 200.0 + R);
			Body->AggGeom.SphylElems.Add(Cap);
		}
		else
		{
			// shrubs: a small solid stem, so a car stops at the bush instead of driving through it
			FKSphylElem Cap(25.f, 80.f);
			Cap.Center = FVector(0, 0, 65.0);
			Body->AggGeom.SphylElems.Add(Cap);
		}
		Body->InvalidatePhysicsData();
		Body->CreatePhysicsMeshes();
		Mesh->MarkPackageDirty();
		return true;
	}
	return false;
}
