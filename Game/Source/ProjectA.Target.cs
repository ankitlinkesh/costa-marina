using UnrealBuildTool;

public class ProjectATarget : TargetRules
{
	public ProjectATarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		ExtraModuleNames.AddRange(new string[] { "ProjectA", "ProjectAGeo" });
	}
}
