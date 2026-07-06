Set WshShell = WScript.CreateObject("WScript.Shell")
strDesktop = WshShell.SpecialFolders("Desktop")
strCurrentDir = WshShell.CurrentDirectory

strExePath = strCurrentDir & "\dist\MCBackupGuard.exe"

Set oShellLink = WshShell.CreateShortcut(strDesktop & "\MC_Guard.lnk")
oShellLink.TargetPath = strExePath
oShellLink.WindowStyle = 1
oShellLink.IconLocation = strExePath & ",0"
oShellLink.Description = "MC Backup"
oShellLink.WorkingDirectory = strCurrentDir & "\dist"
oShellLink.Save

MsgBox "Shortcut Created!", 64, "Done"
