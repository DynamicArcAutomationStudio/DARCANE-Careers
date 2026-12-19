; Inno Setup script for the DArcane Careers Windows installer (DArcane-Careers-Setup-<version>.exe).
; Built by .github/workflows/release.yml after PyInstaller has produced dist\DarcaneCareers\.
; Build by hand:  iscc /DAppVersion=0.1.0 installer\darcane.iss

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif

[Setup]
; Never change AppId: Windows uses it to recognise updates of the same app.
AppId={{6F2B9A0E-3C41-4E7B-9D55-1A8C2F7E4B10}
AppName=DArcane Careers
AppVersion={#AppVersion}
AppVerName=DArcane Careers {#AppVersion}
AppPublisher=DArcane Careers contributors
AppPublisherURL=https://github.com/DynamicArcAutomationStudio/DArcane-Careers
AppSupportURL=https://github.com/DynamicArcAutomationStudio/DArcane-Careers/issues
; Per-user install: no administrator rights needed, works on most company PCs that allow installs at all.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\DArcane Careers
DefaultGroupName=DArcane Careers
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=DArcane-Careers-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; The logo in the side panel of the Welcome and Finish pages, the badge at the top right of the others.
; BMP rather than PNG: Inno Setup reads PNG only from version 6.5. Setup picks the size closest to the screen's DPI.
WizardImageFile=images\wizard-image-100.bmp,images\wizard-image-150.bmp,images\wizard-image-200.bmp
WizardSmallImageFile=images\wizard-small-100.bmp,images\wizard-small-150.bmp,images\wizard-small-200.bmp
UninstallDisplayName=DArcane Careers
; The badge, on the installer file and in Settings > Apps.
SetupIconFile=..\app\assets\darcane.ico
UninstallDisplayIcon={app}\DarcaneCareers.exe

[Dirs]
; Your files. Created now so the shortcut works; never removed by uninstall.
Name: "{%USERPROFILE}\DarcaneCareers"; Flags: uninsneveruninstall

[Files]
Source: "..\dist\DarcaneCareers\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\docs\DArcane-Careers-User-Guide.pdf"; DestDir: "{app}\docs"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\DArcane Careers Setup"; Filename: "{app}\DarcaneCareersSetup.exe"; WorkingDir: "{%USERPROFILE}\DarcaneCareers"; Comment: "Change what DArcane Careers looks for"
Name: "{group}\DArcane Careers Run now"; Filename: "{app}\DarcaneCareers.exe"; Parameters: "--pause run"; WorkingDir: "{%USERPROFILE}\DarcaneCareers"; Comment: "Check all career sites now"
Name: "{group}\My DArcane Careers files"; Filename: "{%USERPROFILE}\DarcaneCareers"; Comment: "Your tracker, sites list and settings"
Name: "{group}\DArcane Careers User Guide"; Filename: "{app}\docs\DArcane-Careers-User-Guide.pdf"; Check: GuideExists
Name: "{group}\Uninstall DArcane Careers"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\DarcaneCareersSetup.exe"; Description: "Start DArcane Careers Setup now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
; Remove the daily task. Your files in %USERPROFILE%\DarcaneCareers are kept.
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN DarcaneCareers /F"; Flags: runhidden; RunOnceId: "RemoveDailyTask"

[Code]
function GuideExists: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\docs\DArcane-Careers-User-Guide.pdf'));
end;
