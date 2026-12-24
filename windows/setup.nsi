!if /FileExists "${NSISDIR}\Stubs\lzma_solid-amd64-unicode"
  Target amd64-unicode
!endif
Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "version.nsh"
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\CadenceAudio"

Name "Cadence"
OutFile "Cadence-${VERSION}-Setup-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\Cadence"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 16
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Cadence"
VIAddVersionKey "FileDescription" "Cadence media downloader setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Cadence contributors"

!define MUI_ICON "payload\cadence.ico"
!define MUI_UNICON "payload\cadence.ico"
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchCadence
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function LaunchCadence
  Exec '"$INSTDIR\runtime\pythonw.exe" -B "$INSTDIR\dwn.py"'
FunctionEnd

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONSTOP "Cadence requires 64-bit Windows 10 or later." /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
FunctionEnd

Section "Cadence"
  SetRegView 64
  SetOutPath "$INSTDIR"
  File /r "payload\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Cadence.lnk" "$INSTDIR\runtime\pythonw.exe" '-B "$INSTDIR\dwn.py"' "$INSTDIR\cadence.ico"
  CreateShortcut "$DESKTOP\Cadence.lnk" "$INSTDIR\runtime\pythonw.exe" '-B "$INSTDIR\dwn.py"' "$INSTDIR\cadence.ico"
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "Cadence"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\cadence.ico"
  WriteRegStr HKCU "${REGKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${REGKEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  SetRegView 64
  Delete "$SMPROGRAMS\Cadence.lnk"
  Delete "$DESKTOP\Cadence.lnk"
  DeleteRegKey HKCU "${REGKEY}"
  !include "remove-files.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
