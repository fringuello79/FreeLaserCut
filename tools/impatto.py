# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Impatto di una modifica: chi usa un modulo e quali prove lanciare.

Legge gli «import» di freelasercut/ e di tests/ (non esegue niente) e risponde a due domande prima di cambiare un file:
1. quali moduli lo usano, direttamente e attraverso altri moduli;
2. quali suite di tests/ lo provano, direttamente o attraverso i moduli che lo usano.

Uso:
    python tools/impatto.py freelasercut/core/gcode.py        (uno o più file o moduli: core/gcode, core.gcode, gcode)
    python tools/impatto.py --nome generate_job                (dove compare un nome: funzione, classe, costante)
    python tools/impatto.py --tutti                            (riepilogo: i moduli più usati)

Le prove si lanciano una per una con «python tests/<file>», tutte con «python tests/run_tests.py».
"""
import ast
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = "freelasercut"
MAX_PROVE = 30  # oltre, conviene il giro completo


def _modname(path):
    rel = path.relative_to(ROOT).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _scan():
    mods = {}
    for p in sorted((ROOT / PKG).rglob("*.py")):
        mods[_modname(p)] = p
    tests = sorted((ROOT / "tests").glob("*.py"))
    return mods, tests


def _resolve(mods, base_pkg, level, module, names):
    """Moduli del pacchetto citati da un import (relativo o assoluto)."""
    if level:
        parts = base_pkg.split(".")
        if level > 1:
            parts = parts[: len(parts) - (level - 1)]
        prefix = ".".join(parts)
        target = f"{prefix}.{module}" if module else prefix
    else:
        target = module or ""
    out = set()
    if target in mods:
        out.add(target)
    for n in names:
        cand = f"{target}.{n}" if target else n
        if cand in mods:
            out.add(cand)
    if not out:  # from freelasercut.core.document import X -> il modulo più lungo che esiste
        t = target
        while t and t not in mods:
            t = t.rpartition(".")[0]
        if t:
            out.add(t)
    return {m for m in out if m.split(".")[0] == PKG}


def _imports(mods, path, own=None):
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return set()
    if own is None:
        base_pkg = ""
    elif path.name == "__init__.py":
        base_pkg = own
    else:
        base_pkg = own.rpartition(".")[0]
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                found |= _resolve(mods, "", 0, a.name, [])
        elif isinstance(node, ast.ImportFrom):
            found |= _resolve(mods, base_pkg, node.level, node.module, [a.name for a in node.names])
    found.discard(own)
    return found


def _graph():
    mods, tests = _scan()
    users = defaultdict(set)  # modulo -> moduli che lo importano
    for name, p in mods.items():
        for dep in _imports(mods, p, own=name):
            users[dep].add(name)
    test_uses = {t: _imports(mods, t) for t in tests}
    return mods, users, test_uses


def _closure(users, start):
    seen, todo = set(), list(start)
    while todo:
        m = todo.pop()
        for u in users.get(m, ()):
            if u not in seen and u not in start:
                seen.add(u)
                todo.append(u)
    return seen


def _match(mods, arg):
    a = arg.replace("\\", "/").removesuffix(".py").strip("/")
    a = a.removeprefix(PKG + "/").replace("/", ".")
    hits = [m for m in mods if m == f"{PKG}.{a}" or m == a]
    if not hits:
        hits = [m for m in mods if m.endswith("." + a)]
    return hits


def _short(m):
    return m.removeprefix(PKG + ".") or PKG


def impatto(args):
    mods, users, test_uses = _graph()
    start = set()
    for a in args:
        h = _match(mods, a)
        if not h:
            print(f"? «{a}»: nessun modulo con questo nome")
        elif len(h) > 1:
            print(f"? «{a}» è ambiguo: {', '.join(_short(x) for x in h)}")
        else:
            start |= set(h)
    if not start:
        return 1
    direct = set().union(*(users.get(m, set()) for m in start)) - start
    indirect = _closure(users, start) - direct
    print("Modifica a:", ", ".join(_short(m) for m in sorted(start)))
    print(f"\nLo usano direttamente ({len(direct)}):")
    for m in sorted(direct):
        print("  ", _short(m))
    print(f"\nLo usano attraverso altri moduli: {len(indirect)} (la finestra principale raccoglie quasi tutto)")
    if 0 < len(indirect) <= 15:
        print("   " + ", ".join(_short(m) for m in sorted(indirect)))
    touched = start | direct | indirect
    t_direct = sorted(t.name for t, u in test_uses.items() if u & start)
    t_all = sorted(t.name for t, u in test_uses.items() if u & touched)
    print(f"\nProve che lo usano direttamente ({len(t_direct)}):")
    for t in t_direct[:MAX_PROVE]:
        print("   python tests/" + t)
    if len(t_direct) > MAX_PROVE:
        print(f"   … e altre {len(t_direct) - MAX_PROVE}")
    print(f"\nProve toccate in tutto (anche attraverso altri moduli): {len(t_all)}")
    if len(t_direct) > MAX_PROVE:
        print("\nConsiglio: modulo molto usato, lanciare tutte le prove: python tests/run_tests.py")
    else:
        print("\nConsiglio: lanciare le prove dirette qui sopra; il giro completo («Prove automatiche» su GitHub) "
              "si avvia a mano quando la versione è pronta: si pubblica solo con la spunta verde.")
    return 0


def nome(word):
    pat = re.compile(r"\b" + re.escape(word) + r"\b")
    files = sorted((ROOT / PKG).rglob("*.py")) + sorted((ROOT / "tests").glob("*.py"))
    hits = []
    for p in files:
        n = sum(1 for line in p.read_text(encoding="utf-8", errors="replace").splitlines() if pat.search(line))
        if n:
            hits.append((p.relative_to(ROOT).as_posix(), n))
    print(f"«{word}» compare in {len(hits)} file:")
    for f, n in hits:
        print(f"   {f}  ({n})")
    return 0


def tutti():
    mods, users, _ = _graph()
    rank = sorted(mods, key=lambda m: -len(users.get(m, ())))
    print("Moduli più usati (una modifica qui tocca molto: provare tutto):")
    for m in rank[:20]:
        print(f"   {len(users.get(m, ())):3d}  {_short(m)}")
    return 0


def mappa(text=None):
    """ARCHITETTURA.md è aggiornata? File citati che non esistono più e moduli che la mappa non cita."""
    if text is None:
        text = (ROOT / "ARCHITETTURA.md").read_text(encoding="utf-8")
    cited = set()
    for tok in re.findall(r"`([^`]+)`", text):
        for part in re.split(r"[\s,()+]+", tok):
            if part.endswith((".py", "/")) and not part.startswith(("python", "#")):
                cited.add(part)
    bad = []
    for c in sorted(cited):
        cands = [ROOT / c, ROOT / PKG / c, ROOT / PKG / "ui" / c]
        if "*" not in c and "<" not in c and not any(p.exists() for p in cands):
            bad.append(c)
    mods, _ = _scan()
    missing = []
    for m, p in sorted(mods.items()):
        rel = p.relative_to(ROOT / PKG).as_posix()
        if p.name == "__init__.py" and p.parent != ROOT / PKG:
            continue  # i pacchetti si citano con la cartella
        folder = rel.split("/")[0] + "/" if "/" in rel else None
        if rel in cited or (folder in cited and folder not in ("core/", "ui/")):
            continue
        missing.append(rel)
    globs = [re.sub(r"<[^>]+>", "*", c) for c in cited if "*" in c or "<" in c]
    missing = [m for m in missing if not any(Path(m).match(g.removeprefix("ui/")) for g in globs)]
    print(f"ARCHITETTURA.md: {len(bad)} file citati che non esistono, {len(missing)} moduli non citati.")
    for b in bad:
        print("   non esiste:", b)
    for m in missing:
        print("   manca nella mappa:", m)
    return 1 if bad or missing else 0


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--nome" and len(argv) > 1:
        return nome(argv[1])
    if argv[0] == "--tutti":
        return tutti()
    if argv[0] == "--mappa":
        return mappa()
    return impatto(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
