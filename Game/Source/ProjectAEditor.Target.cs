using UnrealBuildTool;

public class ProjectAEditorTarget : TargetRules
{
	public ProjectAEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		ExtraModuleNames.AddRange(new string[] { "ProjectA", "ProjectAGeo", "ProjectAEditor" });
	}
}
