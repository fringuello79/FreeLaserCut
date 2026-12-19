<!-- FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later -->
# Regole di lavoro sul codice di FreeLaserCut

## Prima di cambiare qualcosa
- Trova il punto giusto in [ARCHITETTURA.md](ARCHITETTURA.md): apri solo i file indicati per quell'area, non tutto il
  programma. I file molto grandi (`ui/main_window.py`, `ui/banco.py`, `grbl.py`) si leggono per sezioni: cerca il
  titolo della sezione (`# ====… lavoro`) o il nome della funzione, non leggerli interi.
- Lancia `python tools/impatto.py <file>`: dice chi usa quel file e quali prove lo controllano. Per una funzione o una
  costante: `python tools/impatto.py --nome <nome>`.
- Del registro delle novità leggi solo la voce in cima di `CHANGELOG.md`.

## Mentre lavori
- Una modifica per volta, sul suo ramo (mai direttamente su `main`).
- I calcoli stanno in `core/` e nei moduli senza Qt; le finestre in `ui/`. Una regola nuova va nella parte senza
  interfaccia, così si prova da sola.
- Testi dell'interfaccia in italiano, sempre dentro `tr()` (`freelasercut/i18n.py`); le traduzioni stanno in
  `freelasercut/locale/<lingua>.json`.
- Le funzioni nuove in prova restano dietro il codice amministratore (`freelasercut/admin.py`).
- Ogni file nuovo comincia con l'intestazione `FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later`.
- Niente codice o dati copiati da programmi o siti che non lo consentono; ogni libreria nuova va in
  `LICENZE-TERZE-PARTI.md` e in `licenze-terze-parti/`.
- Sicurezza della macchina prima di tutto: un lavoro non deve mai uscire dall'area, la testa non deve passare nelle
  zone vietate, il laser si spegne in ogni caso di errore.

## Prima di consegnare
1. Le prove dirette indicate da `tools/impatto.py` passano (`python tests/<file>`; con «banco» per l'interfaccia Banco).
2. Ogni difetto corretto e ogni funzione nuova ha la sua prova in `tests/`, aggiunta a `tests/run_tests.py` con una
   descrizione (da lì si rigenera `tests/INDICE.md`).
3. Se cambia il ruolo di un file, o ne nasce uno nuovo, aggiorna la riga in `ARCHITETTURA.md`.
4. Dopo il push GitHub lancia tutte le prove su Windows e Linux («Prove automatiche»): si va avanti solo con la
   spunta verde.

## Versioni
- Il numero sta in `freelasercut/__init__.py` (`__version__`), nella voce nuova in cima a `CHANGELOG.md` e nella
  riga «Versione» di `README.md`.
- La pubblicazione parte con l'etichetta `vX.Y.Z` (workflow «Installatori»), solo quando l'autore la chiede.
- Correzioni e funzioni si raccolgono in poche versioni; si pubblica subito solo per un difetto di sicurezza o
  bloccante.
