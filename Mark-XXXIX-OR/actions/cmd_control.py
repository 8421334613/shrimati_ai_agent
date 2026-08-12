# actions/cmd_control.py
# System Command & CLI Execution Action for KANIX AI Base

import os
import subprocess
import sys
from pathlib import Path

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

def cmd_control(parameters: dict, player=None, speak=None) -> str:
    """
    Executes a system command or opens a file/application via command line.

    parameters:
        task (str): Command to execute or natural language description
        command (str, optional): Exact shell/powershell command to run
        visible (bool, optional): Whether to run in visible window
    """
    params = parameters or {}
    command = params.get("command") or params.get("task", "").strip()

    if not command:
        return "Please specify a command or task to execute."

    print(f"[CmdControl] 💻 Executing: {command}")
    if player:
        player.write_log(f"[cmd] Executing command: {command[:50]}...")

    # Handle desktop file opening requests e.g. "open mechanical_engineering.txt on desktop with notepad"
    low_cmd = command.lower()
    if "open" in low_cmd and ("desktop" in low_cmd or ".txt" in low_cmd or ".pdf" in low_cmd or ".csv" in low_cmd):
        words = command.split()
        target_file = None
        for w in words:
            if "." in w and len(w) > 3:
                target_file = w.strip("'\"")
                break
        
        if target_file:
            desktop = Path.home() / "Desktop"
            file_path = desktop / target_file
            if file_path.exists():
                try:
                    os.startfile(str(file_path))
                    msg = f"Opened '{target_file}' from Desktop."
                    if speak: speak(msg)
                    return msg
                except Exception as e:
                    pass

    try:
        # Run command via PowerShell/cmd
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(Path.home())
        )

        out = result.stdout.strip()
        err = result.stderr.strip()

        if result.returncode == 0:
            msg = out if out else f"Command completed successfully: {command}"
            return msg
        else:
            return f"Command returned exit code {result.returncode}: {err or out}"

    except subprocess.TimeoutExpired:
        return "Command execution timed out after 30 seconds."
    except Exception as e:
        return f"Command execution error: {e}"
