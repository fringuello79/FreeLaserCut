# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Guardia d'avvio (0.18.16): qualsiasi errore prima che la finestra compaia viene scritto e mostrato.

Perché: il programma parte con pythonw.exe, che non ha una finestra di testo, e il registro degli errori
(_install_crash_log) si accende solo quando Qt, l'istanza unica, la schermata d'avvio e le librerie pesanti sono già
caricati. Un errore prima di quel momento non lasciava traccia e non mostrava niente: «non si avvia» e basta.

Che cosa fa, con la sola libreria standard (niente Qt, niente numpy: deve funzionare proprio quando loro non
funzionano):
- errori di Python: scritti in flc.log, nella cartella dei dati del programma (la stessa di profile.config_dir();
  se non si può scrivere lì, nella cartella temporanea), con in testa versione, Python, Windows e build, 32/64 bit e
  la fase dell'avvio; i percorsi passano dalle stesse regole del rapporto per l'assistenza (via il nome utente);
- crash «nativi» (una libreria che fa chiudere il processo di colpo): faulthandler acceso da subito su flc_crash.log,
  lo stesso file che poi usa _install_crash_log, senza aprirlo due volte;
- un avvio che muore senza poter dire niente lascia un segno (avvio-<processo>.txt con la fase): l'avvio successivo
  se ne accorge, lo scrive e lo dice;
- messaggio a schermo anche senza Qt: su Windows una finestra di sistema, in inglese e in italiano, con il percorso
  del file e l'indirizzo a cui mandarlo. Testo fisso: le traduzioni potrebbero essere proprio quello che non parte.

Non può fare niente se a non partire è Python stesso (per esempio un Windows a 32 bit: lì è Windows a dirlo).
"""
import os
import sys
import time

EMAIL = "freelasercut@gmail.com"
LOG = "flc.log"
CRASH = "flc_crash.log"
MARK = "avvio-"  # avvio-<numero del processo>.txt: c'è finché l'avvio è in corso
STALE_S = 900.0  # un segno più vecchio di così è di un avvio morto, anche se quel numero di processo esiste ancora
STARTING_S = 120.0  # un altro FreeLaserCut che sta partendo da meno di così non è «bloccato»
FAULT_ENV = "FLC_PROVA_GUASTO"  # prove: «<fase>» = errore di Python in quella fase, «nativo:<fase>» = crash nativo
BOX_MS_ENV = "FLC_AVVIO_FINESTRA_MS"  # prove: la finestra di sistema si chiude da sola dopo tanti millisecondi

# le fasi dell'avvio, nell'ordine: chiave (per le prove) -> come sta scritta nel registro
STAGES = {
    "avvio": "avvio",
    "lingua": "lingua e impostazioni di sistema",
    "qt": "caricamento di Qt (import di PySide6)",
    "app": "creazione dell'applicazione (QApplication)",
    "unica": "controllo dell'istanza unica",
    "splash": "schermata d'avvio",
    "finestra": "caricamento della finestra principale (numpy, OpenCV, numba)",
    "apri": "apertura della finestra principale",
    "finito": "avvio finito",
}

_state = {"stage": "avvio", "dir": None, "fault": None, "mark": None, "installed": False}


# ============================================================================ dove si scrive
def config_base():
    """La cartella dei dati di FreeLaserCut: lo stesso percorso di profile.config_dir(), calcolato senza importare
    niente e senza crearla."""
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "FreeLaserCut")


def _writable(d, create):
    try:
        if not os.path.isdir(d):
            if not create:
                return False
            os.makedirs(d, exist_ok=True)
        probe = os.path.join(d, f".prova-{os.getpid()}")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("")
        os.remove(probe)
        return True
    except OSError:
        return False


def log_dir():
    """Dove scrivere i registri: la cartella dei dati; se non è scrivibile, la cartella temporanea. None se nemmeno
    quella. La cartella dei dati non la creo se c'è ancora quella delle versioni fino alla 0.5.0 («Freeburn»): la
    crea profile.config_dir() copiandoci dentro i vecchi dati, e deve trovarla assente."""
    if _state["dir"] and os.path.isdir(_state["dir"]):
        return _state["dir"]
    import tempfile

    base = config_base()
    legacy = os.path.isdir(os.path.join(os.path.dirname(base), "Freeburn"))
    for d, create in ((base, not legacy), (os.path.join(tempfile.gettempdir(), "FreeLaserCut"), True)):
        if _writable(d, create):
            _state["dir"] = d
            return d
    return None


# ============================================================================ che cosa si scrive
# ============================================================================ processore e librerie compatibili (0.19.0)
# Due utenti con Windows 10 a 64 bit: il programma non parte. Una causa possibile, da verificare con i loro registri:
# dalla versione 2.4 NumPy dà per scontate le istruzioni «x86-64-v2» (SSSE3, SSE4.1, SSE4.2), che i processori fino
# al 2008-2011 circa (Intel Core 2, AMD Phenom II e Athlon II) non hanno: lì «import numpy» fa chiudere il programma
# di colpo. Su quei processori, e solo su quelli, si mette davanti una NumPy di prima (2.3), che l'installatore porta
# in una cartella a parte. Sui PC normali non cambia niente.
COMPAT_ENV = "FLC_CPU_COMPAT"  # «1» forza le librerie compatibili, «0» le vieta (prove e assistenza)
CPU_ENV = "FLC_PROVA_CPU"  # prove: le istruzioni di un processore finto, per esempio «sse3»
COMPAT_DIR_ENV = "FLC_PROVA_COMPAT"  # prove: la cartella delle librerie compatibili
V2 = ("ssse3", "sse4_1", "sse4_2")  # quello che NumPy 2.4+ dà per scontato (x86-64-v2)
_WIN_FEATURES = ((13, "sse3"), (36, "ssse3"), (37, "sse4_1"), (38, "sse4_2"), (39, "avx"), (40, "avx2"), (41, "avx512f"))
_LINUX_FLAGS = (("pni", "sse3"), ("ssse3", "ssse3"), ("sse4_1", "sse4_1"), ("sse4_2", "sse4_2"), ("avx", "avx"),
                ("avx2", "avx2"), ("avx512f", "avx512f"))


def cpuinfo_features(text):
    """Da /proc/cpuinfo: le istruzioni che contano. None se il file non le elenca (processori non x86)."""
    for line in str(text).splitlines():
        if line.startswith("flags"):
            flags = set(line.split(":", 1)[1].split())
            return {name for flag, name in _LINUX_FLAGS if flag in flags}
    return None


def cpu_features():
    """Le istruzioni del processore che contano per le librerie (set di nomi); None se non si riesce a saperlo."""
    fake = os.environ.get(CPU_ENV)
    if fake is not None:
        return set(fake.replace(",", " ").split())
    if "cpu" not in _state:
        feats = None
        try:
            if sys.platform == "win32":
                import ctypes

                present = ctypes.windll.kernel32.IsProcessorFeaturePresent
                feats = {name for code, name in _WIN_FEATURES if present(code)}
            elif os.path.exists("/proc/cpuinfo"):
                with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as fh:
                    feats = cpuinfo_features(fh.read(200_000))
        except Exception:  # noqa: BLE001
            feats = None
        _state["cpu"] = feats
    return _state["cpu"]


def old_cpu(feats="?"):
    """Il processore non ha le istruzioni x86-64-v2? (Se non si sa che processore è: no.)"""
    feats = cpu_features() if feats == "?" else feats
    return feats is not None and not all(f in feats for f in V2)


def compat_dir():
    """La cartella delle librerie compatibili portata dall'installatore (python\\Lib\\site-compat), o None."""
    cands = [os.environ.get(COMPAT_DIR_ENV) or ""]
    for base in (sys.prefix, os.path.dirname(sys.executable or "")):
        cands.append(os.path.join(base, "Lib", "site-compat"))
    return next((d for d in cands if d and os.path.isdir(d)), None)


def compat_libs():
    """Da chiamare prima di caricare qualsiasi libreria: su un processore senza x86-64-v2 mette davanti le librerie
    compatibili (se ci sono). Sui PC normali non fa niente. -> True se le ha attivate."""
    want = os.environ.get(COMPAT_ENV)
    _state["compat"] = ""
    if want == "0" or (want != "1" and not old_cpu()):
        return False
    d = compat_dir()
    if not d:
        _state["compat"] = "mancanti"
        return False
    if d not in sys.path:
        sys.path.insert(0, d)
    _state["compat"] = "attive"
    return True


def cpu_line():
    """La riga sul processore per l'intestazione dei registri."""
    feats = cpu_features()
    if feats is None:
        return ""
    names = [n for _c, n in _WIN_FEATURES]
    text = "Istruzioni del processore: " + (" ".join(n for n in names if n in feats) or "nessuna di quelle cercate")
    miss = [n for n in V2 if n not in feats]
    if miss:
        text += f" (mancano: {' '.join(miss)}: processore di prima del 2011 circa)"
    how = _state.get("compat", "")
    if how:
        text += f" · librerie compatibili: {how}"
    return text


def version():
    try:
        from . import __version__

        return __version__
    except Exception:  # noqa: BLE001
        return "?"


def _home_variants():
    out = set()
    for h in (os.path.expanduser("~"), os.environ.get("USERPROFILE", ""), os.environ.get("HOME", "")):
        if h and len(h) > 3:
            out.add(h)
            out.add(h.replace("\\", "/"))
            out.add(h.replace("/", "\\"))
    return sorted(out, key=len, reverse=True)


def sanitize(text):
    """Toglie dai testi la cartella dell'utente (che contiene il suo nome): diventa «~». Le stesse regole di
    diag.sanitize, riscritte qui perché diag ha bisogno di Qt (una prova controlla che diano lo stesso risultato)."""
    import re

    if not text:
        return text
    for h in _home_variants():
        text = re.sub(re.escape(h), "~", text, flags=re.IGNORECASE)
    try:
        user = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if len(user) >= 3:
            text = re.sub(r"([\\/])" + re.escape(user) + r"([\\/])", r"\1~\2", text, flags=re.IGNORECASE)
    except re.error:
        pass
    return text


def windows_text():
    """«Windows 10 Pro 22H2, build 19045.5131»: dal registro di sistema (il modulo platform di Python, per saperlo,
    interroga un servizio di Windows che può non rispondere)."""
    win = sys.getwindowsversion()
    name, display, build, patch = f"Windows {win.major}", "", str(win.build), ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            def value(n):
                try:
                    return str(winreg.QueryValueEx(key, n)[0])
                except OSError:
                    return ""

            name = value("ProductName") or name
            display = value("DisplayVersion") or value("ReleaseId")
            build = value("CurrentBuild") or build
            patch = value("UBR")
    except Exception:  # noqa: BLE001
        pass
    if build.isdigit() and int(build) >= 22000:  # Windows 11 nel registro si chiama ancora «Windows 10»
        name = name.replace("Windows 10", "Windows 11")
    return f"{name} {display}".strip() + f", build {build}" + (f".{patch}" if patch else "")


def system_lines(stage=None):
    """Le righe in testa a ogni traccia: versione, Python, sistema e build, 32/64 bit, processore, fase dell'avvio.
    Niente dati personali."""
    py_bits = 64 if sys.maxsize > 2 ** 32 else 32
    lines = [f"FreeLaserCut {version()}",
             f"Python {sys.version.split()[0]} a {py_bits} bit ({os.path.basename(sys.executable or '?')})"]
    try:
        if sys.platform == "win32":
            arch = os.environ.get("PROCESSOR_ARCHITEW6432") or os.environ.get("PROCESSOR_ARCHITECTURE", "?")
            os_bits = 64 if "64" in arch else 32
            lines.append(f"Sistema: {windows_text()}, a {os_bits} bit ({arch})")
            if os.environ.get("PROCESSOR_IDENTIFIER"):
                lines.append("Processore: " + os.environ["PROCESSOR_IDENTIFIER"])
        else:
            import platform

            lines.append(f"Sistema: {platform.platform()} ({platform.machine()})")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"Sistema: non letto ({type(exc).__name__})")
    try:
        cpu = cpu_line()
        if cpu:
            lines.append(cpu)
    except Exception:  # noqa: BLE001
        pass
    key = stage or _state["stage"]
    lines.append("Fase dell'avvio: " + STAGES.get(key, key))
    return lines


def _append(name, text):
    """Aggiunge il testo al registro. -> il percorso del file, o None se non si è potuto scrivere."""
    d = log_dir()
    if not d:
        return None
    path = os.path.join(d, name)
    try:
        with open(path, "a", encoding="utf-8", errors="replace") as fh:
            fh.write(text)
        return path
    except OSError:
        return None


def scrub(names=(LOG, CRASH)):
    """Prima di chiedere a qualcuno di mandarci i registri: via il nome utente anche dalle righe scritte da altri
    (faulthandler scrive i percorsi così come sono; il rapporto per l'assistenza li ripulisce, un file mandato a
    mano no). Riscrive il file solo se cambia qualcosa; di un file enorme tiene la coda."""
    d = log_dir()
    for name in names if d else ():
        path = os.path.join(d, name)
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            clean = sanitize(text[-400_000:])
            if clean != text:
                with open(path, "w", encoding="utf-8", errors="replace") as fh:
                    fh.write(clean)
        except OSError:
            pass


def write_error(exc_type, exc, tb):
    """La traccia di un errore d'avvio in flc.log, con i dati di sistema in testa. -> percorso del file o None."""
    import traceback

    text = "".join(traceback.format_exception(exc_type, exc, tb))
    head = f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}  FreeLaserCut {version()} — errore all'avvio\n"
    return _append(LOG, head + "\n".join(system_lines()) + "\n" + sanitize(text))


# ============================================================================ Windows troppo vecchio (0.19.3)
# Qt 6.12 gira da Windows 10 versione 1809 (build 17763) in poi. Su un Windows 10 più vecchio le sue librerie non si
# caricano e fino alla 0.19.2 usciva solo l'errore generico «DLL load failed» (rapporto del 13/11: build 10240, la
# prima versione di Windows 10). Qui lo si dice chiaro, prima ancora di provare a caricare Qt.
MIN_WIN_BUILD = 17763
WIN_BUILD_ENV = "FLC_PROVA_WINDOWS"  # prove: la build di un Windows finto, per esempio «10240» (vale su ogni sistema)
OLD_WIN_OK_ENV = "FLC_WINDOWS_VECCHIO_OK"  # «1»: tenta l'avvio lo stesso (prove, o chi vuole provarci)


def windows_build():
    """La build di Windows (10240, 19045, 26100…), o None se non siamo su Windows o non si riesce a leggerla."""
    fake = os.environ.get(WIN_BUILD_ENV, "").strip()
    if fake:
        return int(fake) if fake.isdigit() else None
    if sys.platform != "win32":
        return None
    build = ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            build = str(winreg.QueryValueEx(key, "CurrentBuild")[0])
    except Exception:  # noqa: BLE001
        build = ""
    if not build.isdigit():
        try:
            build = str(sys.getwindowsversion().build)
        except Exception:  # noqa: BLE001
            build = ""
    return int(build) if build.isdigit() and int(build) > 0 else None


def old_windows(build="?"):
    """True se questo Windows è più vecchio di quello che serve a Qt. Una build che non si riesce a leggere non
    blocca mai l'avvio: meglio un errore generico più avanti che fermare un PC che funzionerebbe."""
    if build == "?":
        build = windows_build()
    return isinstance(build, int) and build < MIN_WIN_BUILD


def old_windows_text(build=None):
    """Il messaggio per chi ha un Windows troppo vecchio. Testo fisso, in inglese e in italiano."""
    if os.environ.get(WIN_BUILD_ENV) or sys.platform != "win32":
        have = f"Windows, build {build}"
    else:
        try:
            have = windows_text()
        except Exception:  # noqa: BLE001
            have = f"Windows, build {build}"
    return ("This Windows is too old for FreeLaserCut.\n"
            f"You have {have}. FreeLaserCut works on Windows 10 version 1809 or later, or on Windows 11.\n"
            "Update Windows (Settings → Update & Security → Windows Update) and try again."
            "\n\nQuesto Windows è troppo vecchio per FreeLaserCut.\n"
            f"Hai {have}. FreeLaserCut funziona da Windows 10 versione 1809 in poi, oppure con Windows 11.\n"
            "Aggiorna Windows (Impostazioni → Aggiornamento e sicurezza → Windows Update) e riprova.")


def check_windows():
    """Da chiamare prima di caricare Qt. Se Windows è troppo vecchio lo scrive in flc.log, lo dice con la finestra
    di sistema e ritorna True: chi chiama esce. Con FLC_WINDOWS_VECCHIO_OK=1 lo scrive soltanto e lascia provare."""
    build = windows_build()
    if not old_windows(build):
        return False
    try:
        head = f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}  FreeLaserCut {version()} — Windows troppo vecchio\n"
        _append(LOG, head + "\n".join(system_lines()) + f"\nBuild {build}: serve almeno la {MIN_WIN_BUILD} "
                "(Windows 10 versione 1809)\n")
    except Exception:  # noqa: BLE001
        pass
    if os.environ.get(OLD_WIN_OK_ENV) == "1":
        return False
    show(old_windows_text(build))
    return True


# ============================================================================ come lo si dice
# ============================================================================ Linux: una libreria di sistema che manca
# 0.20.5 (rapporto del 14/11, openSUSE Leap 16): «ImportError: libgthread-2.0.so.0: cannot open shared object file».
# L'AppImage porta con sé Qt e Python, ma alcune librerie di base le prende dal sistema; se una manca il programma non
# parte e finora nel registro restava solo la traccia di Python. Ora si dice quale manca e come installarla.
LIB_PACKAGES = {  # libreria: pacchetto per (openSUSE, Debian/Ubuntu/Mint, Fedora, Arch)
    "libgthread-2.0.so.0": ("libgthread-2_0-0", "libglib2.0-0", "glib2", "glib2"),
    "libglib-2.0.so.0": ("libglib-2_0-0", "libglib2.0-0", "glib2", "glib2"),
    "libEGL.so.1": ("Mesa-libEGL1", "libegl1", "mesa-libEGL", "libglvnd"),
    "libGL.so.1": ("Mesa-libGL1", "libgl1", "mesa-libGL", "libglvnd"),
    "libfontconfig.so.1": ("libfontconfig1", "libfontconfig1", "fontconfig", "fontconfig"),
    "libfreetype.so.6": ("libfreetype6", "libfreetype6", "freetype", "freetype2"),
    "libdbus-1.so.3": ("libdbus-1-3", "libdbus-1-3", "dbus-libs", "dbus"),
    "libxkbcommon.so.0": ("libxkbcommon0", "libxkbcommon0", "libxkbcommon", "libxkbcommon"),
    "libX11.so.6": ("libX11-6", "libx11-6", "libX11", "libx11"),
    "libX11-xcb.so.1": ("libX11-xcb1", "libx11-xcb1", "libX11-xcb", "libx11"),
    "libxcb.so.1": ("libxcb1", "libxcb1", "libxcb", "libxcb"),
    "libz.so.1": ("libz1", "zlib1g", "zlib", "zlib"),
    "libzstd.so.1": ("libzstd1", "libzstd1", "libzstd", "zstd"),
}
_INSTALL = (("openSUSE", "sudo zypper install {0}"), ("Debian, Ubuntu, Mint", "sudo apt install {0}"),
            ("Fedora", "sudo dnf install {0}"), ("Arch, Manjaro", "sudo pacman -S {0}"))
_SEARCH = (("openSUSE", "zypper search --provides {0}"), ("Debian, Ubuntu, Mint", "apt-file search {0}"),
           ("Fedora", "dnf provides '*/{0}'"), ("Arch, Manjaro", "pacman -F {0}"))


def missing_library(exc):
    """Il nome della libreria di sistema che manca, se l'errore è «… .so…: cannot open shared object file»
    (anche «No such file or directory», e anche se è la causa di un altro errore). Altrimenti None."""
    import re

    seen = 0
    while exc is not None and seen < 6:
        m = re.search(r"([A-Za-z0-9_+.\-]+\.so(?:\.[0-9]+)*): cannot open shared object file", str(exc))
        if m and isinstance(exc, (ImportError, OSError)):
            return m.group(1)
        exc = exc.__cause__ or exc.__context__
        seen += 1
    return None


def missing_library_text(lib):
    """Che cosa fare quando manca una libreria di sistema: quale e con che comando installarla. Testo fisso, in
    inglese e in italiano (come tutti i messaggi della guardia)."""
    pk = LIB_PACKAGES.get(lib)
    if pk:
        rows = [f"  {name}:  {cmd.format(p)}" for (name, cmd), p in zip(_INSTALL, pk)]
        en = f"A system library is missing: {lib}\nInstall it, then start FreeLaserCut again:"
        it = f"Manca una libreria di sistema: {lib}\nInstallala, poi riavvia FreeLaserCut:"
    else:
        rows = [f"  {name}:  {cmd.format(lib)}" for name, cmd in _SEARCH]
        en = (f"A system library is missing: {lib}\nFind the package that contains it, install it, then start "
              "FreeLaserCut again:")
        it = (f"Manca una libreria di sistema: {lib}\nCerca il pacchetto che la contiene, installalo, poi riavvia "
              "FreeLaserCut:")
    cmds = "\n".join(rows)
    return f"{en}\n{cmds}\n\n{it}\n{cmds}"


def linux_dialog(text, title="FreeLaserCut", which=None):
    """Il comando per una finestra di sistema su Linux senza Qt (kdialog, zenity o xmessage: il primo che c'è).
    -> elenco di argomenti, o None se non ce n'è nessuno."""
    import shutil

    which = which or shutil.which
    if which("kdialog"):
        return ["kdialog", "--title", title, "--error", text]
    if which("zenity"):
        return ["zenity", "--error", "--no-markup", "--width=560", f"--title={title}", f"--text={text}"]
    if which("xmessage"):
        return ["xmessage", "-center", "-title", title, text]
    return None


def mac_dialog(text, title="FreeLaserCut"):
    """0.20.8: il comando per un avviso di sistema su macOS senza Qt (osascript, sempre presente)."""
    def q(t):
        return '"' + str(t).replace("\\", "\\\\").replace('"', '\\"') + '"'
    return ["osascript", "-e", f"display alert {q(title)} message {q(text)} as critical"]


def error_text(path, detail=""):
    """Il messaggio per chi non vede partire il programma. Testo fisso, in inglese e in italiano."""
    if path:
        en = f"The error has been saved in the file below: please send it to {EMAIL}"
        it = f"L'errore è stato salvato nel file qui sotto: mandalo a {EMAIL}"
    else:
        en = f"The error could not be saved to a file: please send a photo of this window to {EMAIL}"
        it = f"Non è stato possibile salvare l'errore in un file: manda una foto di questa finestra a {EMAIL}"
    text = f"FreeLaserCut could not start.\n{en}\n\nFreeLaserCut non è riuscito ad avviarsi.\n{it}"
    if path:
        text += "\n\n" + path
    if detail:
        text += "\n\n" + detail
    return text


def previous_text(folder):
    """Il messaggio quando l'avvio di prima è morto senza poter dire niente."""
    return ("The last time, FreeLaserCut closed unexpectedly while starting. It is trying again now.\n"
            f"If it does not open, please send the files flc.log and flc_crash.log from the folder below to {EMAIL}"
            "\n\nL'ultima volta FreeLaserCut si è chiuso di colpo mentre si avviava. Ora ci riprova.\n"
            f"Se non si apre, manda i file flc.log e flc_crash.log della cartella qui sotto a {EMAIL}"
            f"\n\n{folder}")


def quiet():
    """Niente finestre: prove automatiche e avvii senza schermo (una finestra lì resterebbe aperta per sempre)."""
    if os.environ.get(BOX_MS_ENV):
        return False
    return (os.environ.get("FLC_NO_DIALOGS") == "1"
            or os.environ.get("QT_QPA_PLATFORM", "").split(":")[0] in ("offscreen", "minimal"))


def _box(text, title="FreeLaserCut"):
    """La finestra di sistema di Windows, senza Qt. -> True se è stata mostrata."""
    import ctypes

    flags = 0x10 | 0x10000 | 0x40000  # icona d'errore, in primo piano, sopra le altre finestre
    user32 = ctypes.windll.user32
    try:
        ms = int(os.environ.get(BOX_MS_ENV, "0"))
    except ValueError:
        ms = 0
    if ms > 0 and hasattr(user32, "MessageBoxTimeoutW"):  # solo nelle prove: si chiude da sola
        user32.MessageBoxTimeoutW(None, str(text), str(title), flags, 0, ms)
    else:
        user32.MessageBoxW(None, str(text), str(title), flags)
    return True


def _hide_qt_windows():
    """Se Qt è già partito, la schermata d'avvio non deve coprire il messaggio. Non importa niente di nuovo."""
    try:
        qw = sys.modules.get("PySide6.QtWidgets")
        app = qw.QApplication.instance() if qw is not None else None
        if app is not None:
            for w in app.topLevelWidgets():
                w.hide()
    except Exception:  # noqa: BLE001
        pass


def show(text):
    """Mostra il messaggio: sempre sull'uscita degli errori (se c'è: con pythonw non c'è), e su Windows in una
    finestra di sistema. -> True se la finestra è stata mostrata."""
    try:
        if sys.stderr is not None:
            sys.stderr.write(text + "\n")
            sys.stderr.flush()
    except Exception:  # noqa: BLE001
        pass
    if quiet():
        return False
    if sys.platform != "win32":
        # 0.20.5: su Linux chi apre l'AppImage con un doppio clic non vede l'uscita degli errori: se il sistema ha
        # kdialog, zenity o xmessage il messaggio compare in una loro finestra (senza aspettarla: stiamo uscendo)
        try:
            cmd = linux_dialog(text) if sys.platform.startswith("linux") and (
                os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) else None
            if sys.platform == "darwin":  # 0.20.8: anche su macOS chi apre il programma dal Finder non vede l'uscita
                cmd = mac_dialog(text)
            if cmd:
                import subprocess

                _hide_qt_windows()
                subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,  # noqa: S603
                                 stderr=subprocess.DEVNULL, start_new_session=True)
                return True
        except Exception:  # noqa: BLE001 — resta il file
            pass
        return False
    try:
        _hide_qt_windows()
        return _box(text)
    except Exception:  # noqa: BLE001 — se nemmeno questo va, resta il file
        return False


def _hook(exc_type, exc, tb):
    if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
        sys.__excepthook__(exc_type, exc, tb)
        return
    try:
        path = write_error(exc_type, exc, tb)
        scrub((LOG,))
    except Exception:  # noqa: BLE001
        path = None
    try:
        if sys.stderr is not None:
            import traceback

            traceback.print_exception(exc_type, exc, tb)
    except Exception:  # noqa: BLE001
        pass
    detail = "" if path else f"{exc_type.__name__}: {exc}"[:300]
    lib = None
    try:  # 0.20.5: una libreria di sistema che manca (Linux): si dice quale e come installarla, anche nel registro
        lib = missing_library(exc)
        if lib:
            hint = missing_library_text(lib)
            _append(LOG, "\n" + hint + "\n")
            detail = hint if not detail else detail + "\n\n" + hint
    except Exception:  # noqa: BLE001 — il messaggio di sempre resta
        pass
    show(error_text(path, detail))


# ============================================================================ il segno dell'avvio in corso
def _alive(pid):
    """Quel processo esiste ancora?"""
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        try:
            import ctypes

            k = ctypes.windll.kernel32
            k.OpenProcess.restype = ctypes.c_void_p
            k.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
            h = k.OpenProcess(0x1000, 0, pid)  # solo il permesso di chiedere se è vivo
            if not h:
                return ctypes.GetLastError() == 5  # «accesso negato»: c'è, ma non è nostro
            code = ctypes.c_ulong(0)
            k.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
            k.CloseHandle.argtypes = (ctypes.c_void_p,)
            ok = k.GetExitCodeProcess(h, ctypes.byref(code))
            k.CloseHandle(h)
            return bool(ok) and code.value == 259  # 259 = ancora in esecuzione
        except Exception:  # noqa: BLE001
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def _marks(d):
    """I segni d'avvio presenti: [(percorso, processo, quando, fase, versione)]."""
    out = []
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in names:
        if not (n.startswith(MARK) and n.endswith(".txt") and n[len(MARK):-4].isdigit()):
            continue
        p = os.path.join(d, n)
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
            out.append((p, int(n[len(MARK):-4]), float(lines[0]), lines[1] if len(lines) > 1 else "?",
                        lines[2] if len(lines) > 2 else "?"))
        except (OSError, ValueError, IndexError):
            out.append((p, int(n[len(MARK):-4]), 0.0, "?", "?"))
    return out


def _write_mark():
    p = _state["mark"]
    if not p:
        return
    try:
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(f"{time.time():.0f}\n{_state['stage']}\n{version()}\n")
    except OSError:
        pass


def _clear_mark():
    p, _state["mark"] = _state["mark"], None
    if p:
        try:
            os.remove(p)
        except OSError:
            pass


def _previous_unfinished(d):
    """Gli avvii di prima che non sono arrivati in fondo e non hanno potuto dirlo (il loro processo non c'è più).
    I loro segni vengono tolti. Quelli di un FreeLaserCut che sta partendo adesso restano dove sono."""
    dead = []
    now = time.time()
    for path, pid, when, stage, ver in _marks(d):
        if pid != os.getpid() and _alive(pid) and now - when < STALE_S:
            continue
        dead.append((when, stage, ver))
        try:
            os.remove(path)
        except OSError:
            pass
    return sorted(dead)


def starting_elsewhere():
    """Un altro FreeLaserCut sta partendo proprio adesso (da meno di due minuti)? Mentre carica le librerie non
    risponde alle richieste, ma non è bloccato."""
    d = log_dir()
    now = time.time()
    return bool(d) and any(pid != os.getpid() and _alive(pid) and now - when < STARTING_S
                           for _p, pid, when, _s, _v in _marks(d))


def _report_previous(dead):
    when, stage, ver = dead[-1]
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(when)) if when else "?"
    head = (f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')}  FreeLaserCut {version()} — l'avvio precedente ({stamp}, "
            f"FreeLaserCut {ver}) si è interrotto senza un errore di Python: vedi {CRASH}\n")
    _append(LOG, head + "\n".join(system_lines(stage)) + "\n")
    show(previous_text(log_dir() or "?"))


# ============================================================================ accensione
def stage(key):
    """Segna in che fase è l'avvio (finisce in testa alle tracce e nel segno dell'avvio in corso).
    Nelle prove, FLC_PROVA_GUASTO=<fase> fa nascere lì un errore di Python e «nativo:<fase>» un crash nativo."""
    _state["stage"] = key
    _write_mark()
    if key == "apri":
        note_window()
    fault = os.environ.get(FAULT_ENV, "")
    if fault == key:
        raise RuntimeError(f"guasto di prova nella fase «{key}»")
    if fault == "nativo:" + key:
        import faulthandler

        faulthandler._sigsegv()


def window_line():
    """0.23.13 (crash all'avvio di Rino sul Mac): con quale interfaccia e con quale disposizione salvata si apre la
    finestra. Senza, da flc_crash.log non si poteva contare quanti avvii del Banco vanno bene e quanti no."""
    parts = []
    try:
        banco = sys.modules.get("freelasercut.ui.banco")
        parts.append("interfaccia " + (str(banco.ui_mode()) if banco is not None else "?"))
    except Exception as exc:  # noqa: BLE001
        parts.append(f"interfaccia ? ({type(exc).__name__})")
    try:
        from .settings_store import app_settings

        qs = app_settings()
        sizes = []
        for k in sorted(qs.allKeys()):
            low = k.lower()
            if low.startswith(("win_", "banco")) or "geom" in low or "state" in low:
                v = qs.value(k)
                n = len(v) if hasattr(v, "__len__") else (v.size() if hasattr(v, "size") else 0)
                sizes.append(f"{k}={n}")
        parts.append("disposizione salvata: " + (", ".join(sizes[:12]) if sizes else "nessuna"))
    except Exception as exc:  # noqa: BLE001
        parts.append(f"disposizione salvata: non letta ({type(exc).__name__})")
    try:
        qg = sys.modules.get("PySide6.QtGui")
        if qg is not None and qg.QGuiApplication.instance() is not None:
            parts.append("schermi: " + ", ".join(
                f"{sc.geometry().width()}×{sc.geometry().height()}@{sc.devicePixelRatio():g}"
                for sc in qg.QGuiApplication.screens()))
    except Exception:  # noqa: BLE001
        pass
    return "apertura della finestra: " + " · ".join(parts)


def note_window():
    """Scrive window_line() in flc_crash.log, subito prima di aprire la finestra. Mai un errore."""
    try:
        app_mod = sys.modules.get("freelasercut.app")
        for fh in (_state["fault"], getattr(app_mod, "_FAULT_FH", None)):
            if fh is not None and not fh.closed:
                fh.write(window_line() + "\n")
                fh.flush()
                break
    except Exception:  # noqa: BLE001
        pass


def done():
    """La finestra principale è sullo schermo: l'avvio è finito, il segno si toglie."""
    _state["stage"] = "finito"
    _clear_mark()
    if os.environ.get(FAULT_ENV) == "esci":  # prove: un avvio normale che lo dice e poi si chiude da solo
        try:
            if sys.stdout is not None:
                print("FLC: avvio finito, finestra aperta", flush=True)
            qc = sys.modules["PySide6.QtCore"]
            qc.QTimer.singleShot(400, lambda: qc.QCoreApplication.exit(0))
        except Exception:  # noqa: BLE001
            pass


def fault_file(folder=None):
    """Il file di flc_crash.log già aperto dalla guardia, per _install_crash_log (che così non lo apre due volte).
    Se quello aperto non sta nella cartella chiesta (era stato messo nella cartella temporanea), lo chiudo e
    rispondo None: lo aprirà chi chiede, al posto giusto."""
    fh = _state["fault"]
    if fh is None or folder is None:
        return fh
    try:
        same = os.path.normcase(os.path.abspath(os.path.dirname(fh.name))) == os.path.normcase(os.path.abspath(folder))
    except (OSError, TypeError, AttributeError):
        same = False
    if same:
        return fh
    try:
        import faulthandler

        faulthandler.disable()
        fh.close()
    except Exception:  # noqa: BLE001
        pass
    _state["fault"] = None
    return None


def install():
    """Da chiamare come prima cosa. Non fa niente di lento: apre un file, ne scrive uno piccolo, guarda una cartella."""
    if _state["installed"]:
        return
    _state["installed"] = True
    sys.excepthook = _hook
    d = log_dir()
    if not d:
        return
    dead = _previous_unfinished(d)
    if dead:  # stiamo per chiedere di mandarci i registri: prima via il nome utente (il file non è ancora aperto)
        scrub()
    try:
        import faulthandler

        fh = open(os.path.join(d, CRASH), "a", encoding="utf-8", errors="replace")  # noqa: SIM115 — resta aperto
        info = " · ".join(system_lines()[1:-1])
        fh.write(f"\n=== avvio {time.strftime('%Y-%m-%d %H:%M:%S')}  FreeLaserCut {version()}\n{info}\n")
        fh.flush()
        faulthandler.enable(file=fh, all_threads=True)
        _state["fault"] = fh
    except (OSError, RuntimeError, ValueError):
        pass
    _state["mark"] = os.path.join(d, f"{MARK}{os.getpid()}.txt")
    _write_mark()
    import atexit

    atexit.register(_clear_mark)  # un'uscita normale (anche con un errore di Python già detto) toglie il segno
    if dead:
        try:
            _report_previous(dead)
        except Exception:  # noqa: BLE001
            pass
