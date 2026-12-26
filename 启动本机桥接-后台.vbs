Option Explicit
Dim fso, shell, root, python, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(WScript.ScriptFullName)
python = root & "\.venv\Scripts\python.exe"
If Not fso.FileExists(python) Then WScript.Quit 1
shell.CurrentDirectory = root
cmd = """" & python & """ -m backend.bridge"
shell.Run cmd, 0, True
