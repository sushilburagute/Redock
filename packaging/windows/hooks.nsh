; Additions to Tauri's installer. See its installer.nsi for what runs when.

; Only packaging/windows/test_hooks.py sets these itself, so it never touches the real ones.
!ifndef REDOCK_DATA
  !define REDOCK_DATA "$LOCALAPPDATA\Redock"
  !define REDOCK_PROGRAM "$LOCALAPPDATA\Programs\Redock"
!endif

; By default it installs to %LOCALAPPDATA%\Redock, which is where Redock keeps the owner's
; own data. Programs belong beside that, not in it.
!macro KEEP_OUT_OF_DATA
  ${If} $INSTDIR == "${REDOCK_DATA}"
    StrCpy $INSTDIR "${REDOCK_PROGRAM}"
  ${EndIf}
!macroend

; Before the first page, so the folder it shows is the right one. Silent installs have no
; pages, so the same happens again before anything is copied.
!define MUI_CUSTOMFUNCTION_GUIINIT RedockChooseFolder
Function RedockChooseFolder
  !insertmacro KEEP_OUT_OF_DATA
FunctionEnd

; Tauri would close a running Redock by force, and that could cut off a change to an iPod.
; The service holds its lock for as long as it may still be writing, even after a crash.
!macro WAIT_FOR_REDOCK
  Push $0
  ${Do}
    ClearErrors
    ${IfNot} ${FileExists} "${REDOCK_DATA}\service.lock"
      ${Break}
    ${EndIf}
    ; Windows won't delete a file that a program has open.
    Delete "${REDOCK_DATA}\service.lock"
    ${IfNot} ${Errors}
      ${Break}
    ${EndIf}
    ${If} ${Silent}
      SetErrorLevel 2
      Quit
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Redock is open, and may be changing your iPod. Close it, wait a moment, then choose Retry." IDRETRY +3
      SetErrorLevel 2
      Quit
  ${Loop}
  Pop $0
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro WAIT_FOR_REDOCK
  !insertmacro KEEP_OUT_OF_DATA
  SetOutPath $INSTDIR
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro WAIT_FOR_REDOCK
!macroend
