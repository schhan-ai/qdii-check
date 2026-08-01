Option Explicit

Dim shell, projectRoot, command
Set shell = CreateObject("WScript.Shell")
projectRoot = "C:\Users\schha\Documents\QDII"

command = "pythonw.exe " & Chr(34) & projectRoot & "\scripts\qdii_refresh_loop.py" & Chr(34)

shell.CurrentDirectory = projectRoot
shell.Run command, 0, False
