import os
import shutil
from pathlib import Path

def install_to_startup():
    startup_dir = Path(os.getenv("APPDATA")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    vbs_src = Path(__file__).parent / "start_kanix_background.vbs"
    vbs_dst = startup_dir / "start_kanix_background.vbs"

    if vbs_src.exists():
        shutil.copy2(vbs_src, vbs_dst)
        print("[OK] Successfully installed KANIX AI to Windows Startup!")
        print(f"Location: {vbs_dst}")
        return True
    else:
        print("[ERROR] VBS script not found.")
        return False

if __name__ == "__main__":
    install_to_startup()
