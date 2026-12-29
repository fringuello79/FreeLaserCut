# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Prepara la cartella build/stage per l'installatore Windows di FreeLaserCut.

Uso (da Windows, Linux o macOS, con Python 3.10 o più recente e internet):

    python build/prepara_installer.py
    makensis -DVER=<versione> build/installer.nsi   (NSIS 3: https://nsis.sourceforge.io)

Il risultato è build/FreeLaserCut-<versione>-Setup.exe. Lo script:
1. scarica Python per Windows (python-build-standalone) e lo estrae in build/stage/python;
2. installa le librerie per Windows (ruote ufficiali da PyPI) dentro quel Python;
3. toglie gli strumenti di sviluppo che il programma non usa;
4. copia il programma in build/stage/app, più licenze e README.
"""
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request

BUILD = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BUILD)
STAGE = os.path.join(BUILD, "stage")
CACHE = os.path.join(BUILD, "cache")

PY_RELEASE = "20261026"
PY_VERSION = "3.14.10"
PY_URL = (f"https://github.com/astral-sh/python-build-standalone/releases/download/{PY_RELEASE}/"
          f"cpython-{PY_VERSION}+{PY_RELEASE}-x86_64-pc-windows-msvc-install_only_stripped.tar.gz")

PACKAGES = [
    "PySide6-Essentials==6.12.0",
    "numpy==2.5.4",
    "pyserial==3.5",
    "pillow==13.0.0",
    "opencv-python==5.0.0.93",
    "pyclipper==1.4.0",
    "segno==1.6.6",
    "python-barcode==0.16.1",
    "svgelements==1.9.6",
    "ezdxf==1.4.5",
    "Hershey-Fonts==2.1.0",
    "numba==0.68.1",
    "pygame-ce==2.5.8",  # 0.21.2: solo per leggere il joystick fisico (SDL2); LGPL 2.1, libreria separata
    "pyusb==1.3.1",  # 0.22.5: Studia la macchina, K40 con il driver libusb-win32 (solo Python, BSD-3)
]

# 0.19.0: librerie «di prima» per i processori senza le istruzioni x86-64-v2 (fino al 2008-2011 circa), che NumPy
# dalla 2.4 dà per scontate. Vanno in python\\Lib\\site-compat e si usano solo su quei processori
# (freelasercut/startup_guard.compat_libs). Devono andare d'accordo con le altre librerie qui sopra (numba: numpy < 2.6).
COMPAT_PACKAGES = [
    "numpy==2.3.5",
]

# cartelle che il programma non usa (strumenti per sviluppatori, Tk, file di sviluppo)
TRIM_PYTHON = ["tcl", "include", "libs"]
TRIM_SITE = ["bin", "share", "test", "tests"]
TRIM_PYSIDE = ["qml", "metatypes", "typesystems", "include", "glue"]
TRIM_PYGAME = ["docs", "examples", "tests", "__briefcase", "__pyinstaller"]  # 0.21.2: guida, esempi e prove di pygame-ce


def step(msg):
    print(f"\n== {msg}", flush=True)


def version():
    with open(os.path.join(ROOT, "freelasercut", "__init__.py"), encoding="utf-8") as fh:
        return re.search(r'__version__ = "([^"]+)"', fh.read()).group(1)


def scarica(url, dest, tentativi=6):
    """Scarica con qualche nuovo tentativo: un 504 momentaneo di GitHub non deve far fallire l'installatore."""
    import time

    for n in range(1, tentativi + 1):
        print("scarico", url, f"(tentativo {n})" if n > 1 else "")
        try:
            urllib.request.urlretrieve(url, dest + ".part")
            os.replace(dest + ".part", dest)
            return
        except OSError as exc:  # HTTPError e URLError sono OSError
            if os.path.exists(dest + ".part"):
                os.remove(dest + ".part")
            if n == tentativi:
                raise
            pausa = min(10 * 2 ** (n - 1), 60)
            print("  non riuscito:", exc, f"— riprovo tra {pausa} s")
            time.sleep(pausa)


def scrivi_avvertenze(cartella):
    """1.0: il testo della pagina «Avvertenze» dell'installatore, lo stesso del programma, in italiano e in inglese
    (l'installatore ha una lingua sola). Con il BOM: senza, NSIS sbaglia le lettere accentate. -> il percorso"""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from freelasercut import avvertenze

    path = os.path.join(cartella, "AVVERTENZE.txt")
    with open(path, "w", encoding="utf-8-sig", newline="\r\n") as fh:
        fh.write(avvertenze.testo("it") + "\n" + "-" * 60 + "\n\n" + avvertenze.testo("en"))
    return path


def main():
    ver = version()
    step(f"FreeLaserCut {ver}: preparo {STAGE}")
    shutil.rmtree(STAGE, ignore_errors=True)
    os.makedirs(CACHE, exist_ok=True)

    step("Python per Windows")
    archive = os.path.join(CACHE, os.path.basename(PY_URL).replace("+", "_"))
    if not os.path.exists(archive):
        scarica(PY_URL, archive)
    with tarfile.open(archive) as tf:
        tf.extractall(STAGE, filter="data") if sys.version_info >= (3, 12) else tf.extractall(STAGE)
    py = os.path.join(STAGE, "python")
    for d in TRIM_PYTHON:
        shutil.rmtree(os.path.join(py, d), ignore_errors=True)

    step("Librerie (ruote per Windows, Python 3.14)")
    site = os.path.join(py, "Lib", "site-packages")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--target", site,
                           "--platform", "win_amd64", "--python-version", "3.14", "--implementation", "cp",
                           "--abi", "cp314", "--only-binary=:all:", "--upgrade", *PACKAGES])
    for d in TRIM_SITE:
        shutil.rmtree(os.path.join(site, d), ignore_errors=True)
    step("Librerie compatibili per i processori più vecchi")
    compat = os.path.join(py, "Lib", "site-compat")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--target", compat,
                               "--platform", "win_amd64", "--python-version", "3.14", "--implementation", "cp",
                               "--abi", "cp314", "--only-binary=:all:", "--no-deps", "--upgrade", *COMPAT_PACKAGES])
        for d in TRIM_SITE:
            shutil.rmtree(os.path.join(compat, d), ignore_errors=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        # servono solo ai PC più vecchi: se non si riescono a scaricare, l'installatore per tutti si costruisce lo stesso
        # (il programma se ne accorge e nei registri scrive «librerie compatibili: mancanti»)
        print(f"ATTENZIONE: librerie compatibili non installate ({exc}): l'installatore ne farà a meno")
        shutil.rmtree(compat, ignore_errors=True)
    for d in TRIM_PYGAME:
        shutil.rmtree(os.path.join(site, "pygame", d), ignore_errors=True)
    pyside = os.path.join(site, "PySide6")
    for d in TRIM_PYSIDE:
        shutil.rmtree(os.path.join(pyside, d), ignore_errors=True)
    for name in os.listdir(pyside):
        if name.lower().endswith(".exe"):
            os.remove(os.path.join(pyside, name))
    # la cartella app\ entra nel percorso di Python da sola: il programma parte da qualsiasi cartella
    with open(os.path.join(site, "freelasercut_app.pth"), "w", encoding="utf-8") as fh:
        fh.write("../../../app\n")

    step("Programma, licenze, README")
    shutil.copytree(os.path.join(ROOT, "freelasercut"), os.path.join(STAGE, "app", "freelasercut"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for f in ("LICENSE", "README.md", "LICENZE-TERZE-PARTI.md", "CHANGELOG.md"):
        shutil.copy2(os.path.join(ROOT, f), STAGE)
    shutil.copytree(os.path.join(ROOT, "licenze-terze-parti"), os.path.join(STAGE, "licenze-terze-parti"))
    scrivi_avvertenze(STAGE)

    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(STAGE) for f in fs)
    step(f"Pronto: {size / 1e6:.0f} MB in {STAGE}")
    print(f"Ora: makensis -DVER={ver} build{os.sep}installer.nsi")


if __name__ == "__main__":
    main()
