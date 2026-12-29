# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""1.0: la Release esce solo se le prove automatiche sono verdi su questo stesso codice.

Uso (dentro l'azione «Installatori», quando si pubblica un tag): python build/attendi_prove.py
Legge i giri di prove.yml e aspetta che finisca quello di questo codice. Vale un giro verde sullo stesso commit oppure su
un commit con gli stessi identici file (stesso «tree» di Git: di solito il ramo di lavoro, provato prima di pubblicare).
Esce con 0 = verdi; 1 = rosse, mancanti o troppo lente: gli installatori restano fra gli artefatti, la Release non esce.
"""
import json
import os
import sys
import time
import urllib.request

OGNI = 60  # s fra una lettura e l'altra
TETTO = 210 * 60  # s: un giro intero su Windows arriva a circa 100 minuti
SENZA = 20 * 60  # s da aspettare se non c'è nessun giro su questo codice


def giudizio(giri, sha, tree):
    """-> "verde" | "aspetta" | "rosso" | "manca", dai giri di GitHub (i più recenti prima)."""
    miei = [g for g in giri if g.get("head_sha") == sha
            or (tree and (g.get("head_commit") or {}).get("tree_id") == tree)]
    if any(g.get("status") == "completed" and g.get("conclusion") == "success" for g in miei):
        return "verde"
    if any(g.get("status") != "completed" for g in miei):
        return "aspetta"
    return "rosso" if miei else "manca"


def leggi(url, token):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "FreeLaserCut",
                                               **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def attendi(prendi, sha, tree, dormi=time.sleep, ora=time.monotonic, say=print):
    """`prendi()` -> l'elenco dei giri. Una lettura andata male non decide niente: si riprova."""
    t0, prima = ora(), None
    while True:
        try:
            g = giudizio(prendi(), sha, tree)
        except Exception as exc:  # noqa: BLE001 — rete o GitHub momentaneamente giù
            say(f"lettura non riuscita, riprovo: {exc}")
            g = prima or "aspetta"
        if g != prima:
            say(f"prove: {g}")
            prima = g
        passati = ora() - t0
        if g == "verde":
            return 0
        if g == "rosso":
            say("::error::Le prove automatiche di questo codice sono rosse: la Release non esce. Se era un intoppo del "
                "server, fai ripartire le prove (Re-run failed jobs) e, quando sono verdi, quest'azione.")
            return 1
        if passati > (SENZA if g == "manca" else TETTO):
            say("::error::Nessun giro di prove su questo codice" if g == "manca" else "::error::Prove troppo lente")
            say("Avvia «Prove automatiche» a mano su main e, quando è verde, fai ripartire quest'azione "
                "(Re-run failed jobs).")
            return 1
        dormi(OGNI)


def main():
    repo, sha, token = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"], os.environ.get("GITHUB_TOKEN", "")
    api = f"https://api.github.com/repos/{repo}"
    tree = leggi(f"{api}/git/commits/{sha}", token)["tree"]["sha"]
    return attendi(lambda: leggi(f"{api}/actions/workflows/prove.yml/runs?per_page=50", token)["workflow_runs"], sha, tree)


if __name__ == "__main__":
    sys.exit(main())
