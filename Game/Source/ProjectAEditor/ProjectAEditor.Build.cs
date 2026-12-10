using UnrealBuildTool;

public class ProjectAEditor : ModuleRules
{
	public ProjectAEditor(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "ProjectAGeo" });
		PrivateDependencyModuleNames.AddRange(new string[] {
			"UnrealEd",
			"Landscape",
			"Json",
			"ImageWrapper",
			"MeshDescription",
			"StaticMeshDescription",
			"GeometryCore",
			"GeometryAlgorithms",
			"AssetRegistry",
			"RenderCore",
			"PhysicsCore",
		});
	}
}
