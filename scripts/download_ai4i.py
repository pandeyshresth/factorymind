"""UCI AI4I 2020 Predictive Maintenance dataset download karo (10,000 rows, CC BY 4.0).

    python scripts/download_ai4i.py            # -> data/ai4i2020.csv
    cd backend && python -m app.ml.train --data ../data/ai4i2020.csv

Agar URL badal gaya ho to manually download karo:
https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset
"""
import io
import zipfile
from pathlib import Path

import httpx

URL = "https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip"
OUT = Path(__file__).resolve().parents[1] / "data" / "ai4i2020.csv"


def main():
    print(f"Downloading {URL} ...")
    r = httpx.get(URL, follow_redirects=True, timeout=60)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        OUT.write_bytes(z.read(name))
    print(f"Saved {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
