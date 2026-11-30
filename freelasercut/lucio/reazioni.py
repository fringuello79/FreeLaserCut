# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Piccole reazioni di Lucio a certe parole della domanda. Le parole non sono scritte qui: c'è solo la loro impronta
(sha256), così si scoprono provando. Conta solo una parola che comincia con la maiuscola. Niente Qt: si prova da solo."""
import hashlib
import re

_PAROLA = re.compile(r"[^\W\d_]+")
_IMPRONTE = frozenset((
    "03317a4f41f48cca", "072feca01afa8b0b", "09a8138605836721", "0f90493df592abd7",
    "1a801863e66e1074", "1b2274eae725eb1e", "1c6d37b6e219e37b", "2bc9973880963a26",
    "40a438d489ffc99e", "40fbbd530f3efa3a", "4339a57c9f2231b3", "4e1b1b606308ac14",
    "6016793f50600f22", "803ed956f2d6327f", "8bce7de947057ef4", "a6299c8d8e4da236",
    "a7692dea726e0ddd", "b10999fcefb30394", "b7ad0270e71350a3", "ba0ab8aafc7880a3",
    "c041f9c0d42b38ee", "c8ad5b3ad784a461", "cb0fa254cd09e30b", "dff4fe8cfd3c8962",
    "e08c903aa70f1aec", "e3b162eadb76b5a5", "eb3f9a94089323d9", "efc852e95a1c1077",
    "f13122dbc98d6e36", "f5708a560f403ba4", "fa201af2a9332c5f",
))


def impronta(parola):
    return hashlib.sha256(("lucio·" + parola.casefold()).encode("utf-8")).hexdigest()[:16]


def arrossisce(testo):
    """True se nella domanda c'è una delle parole, scritta con la maiuscola."""
    for w in _PAROLA.findall(str(testo or "")):
        if w[0].isupper() and impronta(w) in _IMPRONTE:
            return True
    return False
