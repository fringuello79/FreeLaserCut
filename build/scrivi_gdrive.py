# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""0.23.11 (Google Drive per tutti): scrive freelasercut/gdrive_build.json per gli installatori.

Prende il segreto dall'ambiente (GDRIVE_CLIENT_SECRET, dai segreti del repository su GitHub: Settings → Secrets and
variables → Actions) e l'ID del client da freelasercut/gdrive.py. Senza segreto non scrive niente: l'installatore
esce come prima (Google Drive solo con il file del client caricato a mano). Il segreto non viene mai stampato.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "freelasercut", "gdrive_build.json")


def main():
    sec = os.environ.get("GDRIVE_CLIENT_SECRET", "").strip()
    if not sec:
        print("Google Drive: nessun segreto fra i segreti del repository, il file del client non si mette")
        return 0
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,200}", sec):
        print("Google Drive: il segreto non ha la forma attesa, il file del client non si mette")
        return 1
    src = open(os.path.join(ROOT, "freelasercut", "gdrive.py"), encoding="utf-8").read()
    m = re.search(r'^CLIENT_ID = "([^"]+)"', src, re.M)
    if not m:
        print("Google Drive: CLIENT_ID non trovato in gdrive.py")
        return 1
    with open(DEST, "w", encoding="utf-8") as fh:
        json.dump({"client_id": m.group(1), "client_secret": sec}, fh)
    print("Google Drive: file del client messo nel programma (segreto di", len(sec), "caratteri)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
