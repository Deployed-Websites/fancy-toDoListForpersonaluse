' Runs at login (copied into the Startup folder). Starts the tray hidden; tray.py waits 90s before starting the server and never opens the dashboard by itself.
CreateObject("WScript.Shell").Run "pythonw.exe ""C:\Users\khait\Downloads\fancy-todo-repo\tray.py"" --autostart", 0, False
