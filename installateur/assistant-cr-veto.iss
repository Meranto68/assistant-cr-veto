; Installateur Windows (Inno Setup 6) : iscc /DVersion=0.2.2 installateur\assistant-cr-veto.iss
; Installation pour l'utilisateur courant, sans droits administrateur.

#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{8C2B6E1E-5E7A-4C55-9C64-3F4A2C0E6B11}
AppName=Assistant compte rendu véto
AppVersion={#Version}
AppPublisher=Assistant compte rendu véto (logiciel libre)
AppPublisherURL=https://github.com/Meranto68/assistant-cr-veto
DefaultDirName={localappdata}\Programs\AssistantCRVeto
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=sortie
OutputBaseFilename=AssistantCRVeto-Setup-{#Version}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=Assistant compte rendu véto
CloseApplications=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "..\dist\AssistantCRVeto\*"; DestDir: "{app}\moteur"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\extension\*"; DestDir: "{app}\extension"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "aide.html"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Démarrage automatique à l'ouverture de session ; le gardien relance le moteur s'il s'arrête.
Name: "{userstartup}\Assistant compte rendu véto"; Filename: "{app}\moteur\moteur.exe"; Parameters: "gardien"; WorkingDir: "{app}\moteur"
Name: "{userprograms}\Assistant compte rendu véto\Aide et installation de l'extension"; Filename: "{app}\aide.html"
Name: "{userprograms}\Assistant compte rendu véto\Dossier de l'extension"; Filename: "{app}\extension"
Name: "{userprograms}\Assistant compte rendu véto\Relancer le moteur"; Filename: "{app}\moteur\moteur.exe"; Parameters: "gardien"; WorkingDir: "{app}\moteur"
Name: "{userprograms}\Assistant compte rendu véto\Désinstaller"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\moteur\moteur.exe"; Parameters: "gardien"; WorkingDir: "{app}\moteur"; Flags: nowait
Filename: "{app}\aide.html"; Description: "Ouvrir l'aide pour installer l'extension"; Flags: shellexec postinstall nowait skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM moteur.exe /T"; Flags: runhidden; RunOnceId: "ArretMoteur"

[UninstallDelete]
; Les données du poste : connexion ChatGPT, réglages, modèle de transcription, file d'attente.
Type: filesandordirs; Name: "{localappdata}\AssistantCRVeto"
Type: filesandordirs; Name: "{app}"

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  { Mise à jour : arrêter l'ancien moteur avant de remplacer ses fichiers. }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM moteur.exe /T', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
