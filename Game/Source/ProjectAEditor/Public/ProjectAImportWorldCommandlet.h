// Imports a generated Project A world (Data/Generated/unreal/<world>) into a World Partition map.
//
//   UnrealEditor-Cmd ProjectA.uproject -run=ProjectAImportWorld -World=chn_mah_proto [-Tiles=all|ID,ID] [-Parts=env,terrain,roads,buildings]
//
// Everything under /Game/Generated/ is regenerated from scratch on each run (it is derived data and git-ignored).
#pragma once

#include "CoreMinimal.h"
#include "Commandlets/Commandlet.h"
#include "ProjectAImportWorldCommandlet.generated.h"

UCLASS()
class UProjectAImportWorldCommandlet : public UCommandlet
{
	GENERATED_BODY()

public:
	UProjectAImportWorldCommandlet();
	virtual int32 Main(const FString& Params) override;
};
