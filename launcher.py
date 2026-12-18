import os
from pathlib import Path
import sys

from dotenv import load_dotenv
import streamlit.web.cli as stcli

# Explicit imports so PyInstaller traces local modules and key runtime libs
import ai_engine  # noqa: F401
import pdf_utils  # noqa: F401


def main() -> None:
  if getattr(sys, "frozen", False):
    exe_dir = Path(sys.executable).parent
    load_dotenv(exe_dir / ".env")
    bundle_dir = Path(sys._MEIPASS)
  else:
    bundle_dir = Path(__file__).parent
    load_dotenv(bundle_dir / ".env")

  os.chdir(bundle_dir)
  app_path = bundle_dir / "app.py"

  sys.argv = [
      "streamlit",
      "run",
      str(app_path),
      "--global.developmentMode=false",
      *sys.argv[1:],
  ]
  sys.exit(stcli.main())


if __name__ == "__main__":
  main()
