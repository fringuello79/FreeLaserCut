# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Ripresa di un lavoro interrotto (cavo staccato, corrente, arresto) da una riga precisa.

Ricostruisce lo stato modale fino alla riga N (coordinate, sistema G54/G55, unità,
laser M3/M4, potenza S, velocità F, aria) e prepara un programma che:
  1. ripristina lo stato senza muovere nulla;
  2. porta la testa, a laser spento, al punto in cui si era fermata;
  3. continua dalla riga N.
"""
import re
from freelasercut.i18n import tr  # noqa: E402

_W = re.compile(r"([A-Z])\s*(-?\d*\.?\d+)")


def analyse(lines, upto):
    st = {"x": None, "y": None, "abs": True, "cs": "G54", "laser": "M5", "s": 0.0, "f": None, "air": False,
          "header": [], "g92": False, "g55_zero": False, "motion": None}
    for i, raw in enumerate(lines[:upto]):
        line = raw.split(";")[0].strip().upper()
        if not line:
            continue
        if "G10" in line and "L2" in line and "P2" in line:
            st["g55_zero"] = True
        if re.search(r"G5[4-9](?![.\d])", line):
            st["cs"] = re.search(r"G5[4-9]", line).group(0)
        if "G92.1" in line:
            st["g92"] = False
        elif re.search(r"G92(?![.\d])", line):
            st["g92"] = True
        for letter, v in _W.findall(line):
            val = float(v)
            if letter == "G":
                if val == 90:
                    st["abs"] = True
                elif val == 91:
                    st["abs"] = False
                elif val in (0, 1, 2, 3):
                    st["motion"] = int(val)  # 0.23.7: il tipo di movimento in vigore (vale per le righe senza G)
            elif letter == "M":
                if val in (3, 4):
                    st["laser"] = f"M{int(val)}"
                elif val == 5:
                    st["laser"] = "M5"
                elif val in (7, 8, 106):  # 0.18.5: l'aria può essere M7 o M106, non solo M8
                    st["air"] = True
                    st["air_cmd"] = f"M{int(val)}"
                elif val in (9, 107):
                    st["air"] = False
                    st["air_off"] = f"M{int(val)}"
            elif letter == "S":
                st["s"] = val
            elif letter == "F":
                st["f"] = val
            elif letter == "X":
                st["x"] = val if st["abs"] else (st["x"] or 0.0) + val
            elif letter == "Y":
                st["y"] = val if st["abs"] else (st["y"] or 0.0) + val
            elif letter == "Z" and not st["abs"]:
                st["z_rel"] = True  # 0.21.0: lo Z si è mosso a passi (fra le passate)
    return st


def can_resume(lines, upto):
    st = analyse(lines, upto)
    if st["g92"]:
        return False, (tr("Il lavoro usa la «posizione attuale» (G92): dopo un'interruzione il riferimento è perso. "
                       "Riavvialo dall'inizio oppure usa le coordinate assolute o l'origine utente."))
    if not st["abs"]:
        return False, tr("Il lavoro usa coordinate relative (G91): non si può riprendere in sicurezza.")
    if st.get("z_rel"):
        return False, tr("Prima di questo punto il lavoro ha abbassato lo Z fra le passate: dopo un'interruzione "
                         "l'altezza della testa non si sa più. Riavvialo dall'inizio, con lo Z rimesso a fuoco.")
    return True, ""


def resume_program(lines, upto, back=0, feed=None):
    """Programma per riprendere dalla riga `upto` (indice nelle righe originali).
    back: righe di sicurezza da rifare prima del punto (sovrapposizione).
    feed (0.25.2): velocità dell'andata al punto, a laser spento (profile.approach_speed()); None = G0, la massima. Prima
    era sempre G0, anche con gli spostamenti lenti accesi, e proprio appena fatto l'homing."""
    start = max(0, upto - back)
    st = analyse(lines, start)
    while start > 0 and st["motion"] in (2, 3):
        # 0.23.7: in mezzo a una serie di archi (G-code di altri programmi) non si riparte: un arco non si può
        # «rimettere in vigore» senza muovere. Si torna alla riga che lo dichiara (qualche riga rifatta, come con back)
        start -= 1
        st = analyse(lines, start)
    out = ["; FreeLaserCut — ripresa dalla riga %d" % (start + 1), "G90 G21", "M5 S0"]
    if st["g55_zero"]:
        out.append("G10 L2 P2 X0 Y0")
    out.append(st["cs"])
    if st["air"]:
        out.append(st.get("air_cmd", "M8"))  # lo stesso comando del lavoro
    elif st.get("air_cmd") or st.get("air_off"):
        out.append(st.get("air_off", "M9"))  # un lavoro senza comandi dell'aria resta senza
    slow = False
    if st["x"] is not None and st["y"] is not None:
        if feed:
            out.append(f"G1 X{st['x']:.3f} Y{st['y']:.3f} S0 F{feed:g}")
            slow = True
        else:
            out.append(f"G0 X{st['x']:.3f} Y{st['y']:.3f}")
    if st["laser"] != "M5":
        out.append(f"{st['laser']} S0")
    # 0.23.7: lo stato si rimette com'era, non «sempre G1». Prima la riga era «G1 S… F…» in ogni caso, e allora:
    # - ripartendo su una riga di spostamento veloce scritta senza G0 (G-code di altri programmi: «G0 X.. Y..» e poi
    #   solo «X.. Y..») quello spostamento diventava un tratto inciso che nel lavoro non c'era;
    # - ripartendo prima della prima velocità del lavoro (interruzione nelle prime righe) usciva «G1 S0» senza F, che
    #   una scheda appena ripartita rifiuta (error:22, velocità non definita) fermando la ripresa.
    # E se in quel punto il laser era spento (M5) resta spento: prima veniva acceso comunque con M4, e le righe che
    # nel lavoro passavano a laser spento venivano incise (G-code di altri programmi, che spengono con il solo M5).
    s_now = st["s"]
    if st["motion"] == 1 and st["f"]:
        out.append(f"G1 S{s_now:g} F{st['f']:g}")
    else:
        words = ([f"S{s_now:g}"] if s_now else []) + ([f"F{st['f']:g}"] if st["f"] else [])
        if slow:  # l'andata lenta ha lasciato in vigore G1: si torna a G0, come dopo l'andata veloce
            out.append(" ".join(["G0"] + words))
        elif words:
            out.append(("G0 " if st["motion"] == 0 else "") + " ".join(words))
    out += lines[start:]
    return out
