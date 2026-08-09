# actions/sys_health_agent.py
# System Health & Junk Cleaner Agent for KANIX AI Base

import os
import sys
import shutil
import tempfile
import subprocess
from pathlib import Path

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = get_base_dir()


def _get_system_status() -> str:
    """Fetches system CPU, RAM, and Disk metrics."""
    status_parts = []
    try:
        import psutil
        cpu_usage = psutil.cpu_percent(interval=0.5)
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        status_parts.append(f"💻 CPU Usage: {cpu_usage}%")
        status_parts.append(f"🧠 RAM Usage: {ram.percent}% ({ram.used / (1024**3):.1f} GB / {ram.total / (1024**3):.1f} GB)")
        status_parts.append(f"💾 Storage: {disk.percent}% used ({disk.free / (1024**3):.1f} GB free)")

    except ImportError:
        # Fallback using shutil / os
        total, used, free = shutil.disk_usage(BASE_DIR)
        status_parts.append("💻 System Monitor (psutil not installed):")
        status_parts.append(f"💾 Primary Disk Free Space: {free / (1024**3):.1f} GB free of {total / (1024**3):.1f} GB")

    return "\n".join(status_parts)


def _get_top_processes(count: int = 5) -> str:
    """Lists top processes by RAM/CPU."""
    try:
        import psutil
        processes = []
        for proc in psutil.process_iter(['pid', 'name', 'cpu_percent', 'memory_percent']):
            try:
                processes.append(proc.info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        sorted_by_mem = sorted(processes, key=lambda p: p['memory_percent'] or 0, reverse=True)[:count]
        proc_lines = [f"📊 Top {count} High Memory Processes:"]
        for p in sorted_by_mem:
            name = p.get('name', 'Unknown')
            mem = p.get('memory_percent', 0.0) or 0.0
            proc_lines.append(f"  • {name} (PID {p.get('pid')}): {mem:.1f}% RAM")
        return "\n".join(proc_lines)

    except ImportError:
        return "Top process list requires 'psutil' package."


def _clean_junk_files(target_dir: Path = None) -> str:
    """Cleans temporary files and __pycache__ folders."""
    cleaned_bytes = 0
    removed_files = 0
    removed_dirs = 0

    temp_folders = []
    win_temp = os.environ.get("TEMP")
    if win_temp and os.path.exists(win_temp):
        temp_folders.append(Path(win_temp))

    # Clean __pycache__ & .pyc in BASE_DIR
    clean_target = target_dir or BASE_DIR
    print(f"[SysHealthAgent] 🧹 Cleaning junk files in {clean_target} and temp folders...")

    for root, dirs, files in os.walk(clean_target):
        for d in list(dirs):
            if d == "__pycache__":
                pycache_path = Path(root) / d
                try:
                    for item in pycache_path.rglob("*"):
                        if item.is_file():
                            cleaned_bytes += item.stat().st_size
                    shutil.rmtree(pycache_path, ignore_errors=True)
                    removed_dirs += 1
                except Exception:
                    pass

        for f in files:
            if f.endswith(".pyc") or f.endswith(".pyo") or f.endswith(".tmp"):
                file_path = Path(root) / f
                try:
                    cleaned_bytes += file_path.stat().st_size
                    file_path.unlink(missing_ok=True)
                    removed_files += 1
                except Exception:
                    pass

    # Clean safe temp files in Windows TEMP
    if temp_folders:
        for temp_path in temp_folders:
            try:
                for item in temp_path.glob("*.tmp"):
                    try:
                        size = item.stat().st_size
                        item.unlink(missing_ok=True)
                        cleaned_bytes += size
                        removed_files += 1
                    except Exception:
                        pass
            except Exception:
                pass

    mb_cleaned = cleaned_bytes / (1024 * 1024)
    return f"🧹 Cleanup Complete: Removed {removed_files} temp files and {removed_dirs} cache directories. Freed ~{mb_cleaned:.2f} MB space."


def sys_health_agent(parameters: dict, player=None, speak=None) -> str:
    """
    Monitors system performance and cleans temporary junk files.

    Parameters:
        action (str): status | clean_junk | top_processes (default: status)
        count (int, optional): Number of processes for top_processes
    """
    params = parameters or {}
    action = params.get("action", "status").strip().lower()
    count = int(params.get("count", 5))

    print(f"[SysHealthAgent] ⚡ Action: {action}")
    if player:
        player.write_log(f"[SysHealthAgent] Running action: {action}...")

    if action == "clean_junk" or "clean" in action:
        result = _clean_junk_files()
        if speak:
            speak("Sir, system junk files and pycache have been cleaned.")
        return result

    elif action == "top_processes" or "processes" in action or "top" in action:
        result = _get_top_processes(count)
        return result

    else:  # status
        status_info = _get_system_status()
        if speak:
            speak("Sir, system health status report is ready.")
        return status_info
