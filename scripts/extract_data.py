from pathlib import Path
import requests
import zipfile
import io
from datetime import datetime
import time

# ============================================================
# CONFIGURATION
# ============================================================

API_KEY = "KODA_API_KEY"  # Replace with your actual API key

BASE_URL = (
    "https://api.koda.trafiklab.se/KoDa/api/v2/"
    "gtfs-static/sl"
)

OUTPUT_DIR = Path("data")
OUTPUT_DIR.mkdir(exist_ok=True)

# ============================================================
# MONTHS TO DOWNLOAD
# ============================================================

months = [
    "2025-08-01",
    "2025-09-01",
    "2025-10-01",
    "2025-11-01",
    "2025-12-01",
    "2026-01-01",
    "2026-02-01",
    "2026-03-01",
    "2026-04-01",
    "2026-05-01",
    "2026-06-01",
    "2026-07-01",
]

# ============================================================
# DOWNLOAD LOOP
# ============================================================

for date in months:

    folder = OUTPUT_DIR / date

    if folder.exists():
        print(f"✓ {date} already exists. Skipping.")
        continue

    folder.mkdir(parents=True, exist_ok=True)

    print(f"\nDownloading {date}")

    response = requests.get(
        BASE_URL,
        params={
            "date": date,
            "key": API_KEY
        },
        timeout=300
    )

    if response.status_code != 200:
        print(f"Failed ({response.status_code})")
        continue

    try:
        with zipfile.ZipFile(io.BytesIO(response.content)) as z:
            z.extractall(folder)

        print(f"Saved to {folder}")

    except zipfile.BadZipFile:
        print(f"Invalid ZIP for {date}")

    time.sleep(10)