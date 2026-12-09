"""Paths, demo-mode switch and template integrity settings."""
import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
BASE_DIR = Path(os.environ.get("I129_BASE_DIR", APP_DIR.parent)).resolve()

FORM_TEMPLATE = BASE_DIR / "forms" / "i-129.pdf"
# SHA-256 of the fresh USCIS download (edition 09/09/26) verified on Dec 8, 2026.
FORM_TEMPLATE_SHA256 = "32c309d2585cb2818a3def7975541919b1b4c3e87a7c10823599af954567e8e1"

PASSPORT_DIR = BASE_DIR / "passport_images"
WORK_DIR = BASE_DIR / "work"        # per-passport review state (local only)
OUTPUT_DIR = BASE_DIR / "output"    # signed-off, filled PDFs
LOG_DIR = BASE_DIR / "logs"         # session log: no PII values, ever
INTAKE_FILE = APP_DIR / "data" / "intake_demo.json"

# Demo mode is the ONLY mode in which a cloud model (Claude) may be called,
# and only for files inside PASSPORT_DIR (the synthetic specimens).
DEMO_MODE = os.environ.get("I129_DEMO_MODE", "1") == "1"
CLAUDE_MODEL = os.environ.get("I129_CLAUDE_MODEL", "claude-sonnet-5-5")

HOST = "127.0.0.1"   # never bind to the network
PORT = int(os.environ.get("I129_PORT", "8129"))

CLOUD_SYNC_MARKERS = ("Library/Mobile Documents", "iCloud", "Dropbox", "OneDrive", "Google Drive", "GoogleDrive")


def cloud_sync_warning():
    s = str(BASE_DIR)
    hits = [m for m in CLOUD_SYNC_MARKERS if m.lower() in s.lower()]
    return f"Working folder looks cloud-synced ({', '.join(hits)}). Move it to a local-only folder before using real client data." if hits else None
