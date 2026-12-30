<!-- FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later -->
# Mappa del codice di FreeLaserCut

Dove sta ogni cosa, per aprire solo i file che servono. Chi usa un file e quali prove lo controllano:
`python tools/impatto.py <file>` (sempre aggiornato, legge il codice). Le prove per area: [tests/INDICE.md](tests/INDICE.md).

## Come è fatto
- `freelasercut/core/`: il motore (geometria, documento, testo, immagini, G-code). **Non usa Qt**: si prova da solo.
- `freelasercut/*.py`: macchina, telecamere, rete, servizi. Quasi tutti senza Qt; dove c'è una finestra, sta in `ui/`.
- `freelasercut/ui/`: le finestre. Due interfacce sugli stessi comandi: **Classica** (`ui/main_window.py`) e **Banco**
  (`ui/banco.py`, riusa i comandi della Classica e cambia solo la disposizione).
- Percorso di un lavoro: documento (`core/document.py`) → G-code (`core/gcode.py`) → invio alla scheda (`grbl.py`)
  → macchina vera, Wi-Fi (`netport.py`), K40 (`k40/ponte.py`) o simulatore (`sim.py`).

## File molto usati: una modifica qui tocca tutto il programma
`i18n.py` (traduzioni), `core/document.py`, `core/geom.py`, `theme.py`, `profile.py`, `ui/style.py`, `fontscale.py`,
`grbl.py`, `core/gcode.py`, `diag.py`. Dopo una modifica qui: tutte le prove (`python tests/run_tests.py`).

## Per area

### Disegno e documento
| Che cosa | Dove |
| --- | --- |
| Forme, livelli, salvataggio `.flcut` | `core/document.py` |
| Geometria di base (mm, Y in su) | `core/geom.py` |
| Nodi e tracciati, operazioni sulle forme | `core/nodes.py`, `core/ops.py`, `core/simplify.py`, `core/trim.py` (Forbici) |
| Testo, testo su tracciato, testo variabile | `core/text.py`, `ui/dialogs_textpath.py`, `core/variables.py`, `ui/dialogs_vars.py` |
| Galleria di forme, ingranaggi, puzzle, QR e codici a barre | `core/shapes_lib.py`, `core/gears.py`, `core/puzzle.py`, `core/codes.py` |
| Aggancio, guide, misura dei lati | `core/snapping.py`, `core/guides.py`, `core/lati.py` |
| Quote che tengono la distanza (strumento Quota), pulsante con i due righelli | `core/ties.py` + `ui/ties_ui.py`, `ui/tools.py` (`QuotaTool`), `ui/righello_barra.py` |
| Coppie di riquadri che si toccano (velocità delle Forbici) | `core/pairs.py` |
| Incastri, deformazione, nesting | `core/slots.py`, `core/warp.py`, `core/nesting.py` + `ui/dialogs_nest.py`, `ui/nest_manual.py` |
| Annulla/ripeti, selezione, appunti | `ui/editor.py` (la tela e i pannelli non toccano il documento direttamente) |
| Tela e strumenti di disegno | `ui/canvas.py`, `ui/tools.py`, `ui/nodi_barra.py`, `ui/tool_lock_tab.py` |
| Finestre di modifica (offset, serie, esito verifica, ripresa) | `ui/dialogs.py` |
| Pannelli di progettazione (misure, livelli, proprietà) | `ui/panels_design.py`, `ui/widgets.py` |
| Piani di lavoro (linguette, vista d'insieme, ordine), note del progetto | `ui/plates.py`, `ui/notes_tab.py` |

### File in entrata e in uscita
| Che cosa | Dove |
| --- | --- |
| SVG, DXF, immagini (importa ed esporta) | `core/io_formats.py`, `core/svg_gradient.py` |
| Progetti `.lbrn2`/`.lbrn`, Gerber/Excellon | `core/lbrn.py`, `core/gerber.py` + `ui/dialogs_gerber.py` |
| Incolla da fuori del programma | `ui/incolla.py` |
| Google Drive, Galleria condivisa | `gdrive.py` + `ui/dialogs_gdrive.py`, `galleria.py` + `ui/dialogs_galleria.py` |
| MakerHub | `makerhub.py`, `makerhub_link.py` |

### Foto e immagini
| Che cosa | Dove |
| --- | --- |
| Prepara foto, effetti, ritaglio con una forma | `core/photo.py`, `core/photo_fx.py`, `core/photo_clip.py`, `ui/dialogs_photo.py` |
| Campionamento raster, mezzetinte | `core/imaging.py`, `core/halftone.py` |
| Vettorizzazione, soggetto della foto | `core/trace.py` + `ui/dialogs_trace.py`, `core/subject.py` |

### Preparazione del lavoro
| Che cosa | Dove |
| --- | --- |
| Generatore di G-code (linea, riempimento, immagine) | `core/gcode.py` |
| Riuso del lavoro già preparato (Contorno → Avvio) | `core/riuso.py` |
| G-code «del piano» per programmi esterni (in prova) | `core/plane_gcode.py` |
| Zone vietate alla testa | `core/zona.py`, `ui/zone_ui.py` |
| Anteprima, tempo stimato, resa realistica e 3D | `gcode_preview.py`, `core/render.py`, `core/render3d.py`, `ui/viewer_gl.py`, `ui/fill_preview.py` |
| Verifica rapida, ripresa da una riga, lavoro salvato su disco | `core/verifica.py`, `core/resume.py`, `core/job_save.py` |
| Stampa e taglia, rilievo 3D, scultura 3D, Cook | `core/print_cut.py`, `core/relief.py`, `core/sculpt.py`, `core/cook.py` (con le loro `ui/dialogs_*.py`) |
| Costi e preventivo, ore e manutenzione, pause di raffreddamento | `costi.py`, `contaore.py`, `raffreddamento.py` (con `ui/*_ui.py`) |

### Materiali e tarature
| Che cosa | Dove |
| --- | --- |
| Libreria materiali, test materiale | `core/materials.py`, `core/material_test.py`, `ui/dialogs_materials.py` |
| Avvertenze da accettare al primo avvio, occhiali e raggio invisibile | `avvertenze.py` + `ui/dialogs_avvertenze.py`, `occhiali.py` |
| Test del kerf | `core/kerf_test.py`, `ui/dialogs_kerf.py` |
| Taratura da foto, materiali imparati | `core/test_photo.py`, `core/burn_curve.py`, `ui/dialogs_testphoto.py`, `ui/dialogs_curves.py` |
| Taratura in un colpo (camera), limiti di sicurezza | `core/taratura.py`, `core/taratura_limiti.py`, `ui/dialogs_taratura.py` |
| Correzione della scansione | `core/scan_test.py` + `ui/dialogs_scan.py` |
| Calibrazione degli assi: conti, segni da incidere, scrittura sulla scheda | `core/calibra_assi.py`, `core/calibra_assi_lavoro.py`, `calibra_assi_scrivi.py` |

### Macchina
| Che cosa | Dove |
| --- | --- |
| Scheda GRBL: invio, stato, allarmi | `grbl.py`, `grbl_codes.py` |
| Profilo macchina, più laser, condivisione dei profili | `profile.py`, `lasers.py` + `ui/laser_picker.py`, `profile_share.py` |
| Riconoscimento della macchina, catalogo dei modelli | `machines.py`, `ui/dialogs_machine.py`, `laser_request.py` |
| Configurazione guidata, copie della scheda, porta seriale | `ui/dialogs_setup.py`, `board_backup.py` + `ui/dialogs_backup.py`, `ui/dialogs_serial.py` |
| Wi-Fi e rete | `wifi_setup.py` + `ui/dialogs_wifi.py`, `netport.py` + `ui/dialogs_net.py` |
| K40 (M2 Nano), studio di schede K40 e Ruida | `k40/ponte.py`, `k40/scrittore.py`, `k40/da_gcode.py`, `k40/codici.py`, `studio/` |
| Movimento della testa, frenata delle frecce, joystick, macro | `ui/jogpad.py`, `frenata.py`, `gamepad.py` + `ui/joystick_fisico.py`, `macros.py` + `ui/macro_ui.py` |
| Movimenti automatici della testa (velocità, margini, posizione persa) | `giri.py`: la regola unica per tutte le procedure con le telecamere |
| Asse Z e autofocus, rotativo, motori fermi | `autofocus.py` + `ui/dialogs_autofocus.py`, `ui/dialogs_rotary.py`, `motori_fermi.py` + `ui/motori_ui.py` |
| Pannelli Laser e Movimento | `ui/panels_machine.py`, `app.py` (pannelli Macchina e Console, chiusura) |
| Piano di lavoro sullo schermo (griglia, testa in tempo reale) | `workspace.py` |
| Lavoro in corso: tempo che manca, livello in incisione | `job_clock.py`, `job_layers.py`, `ui/job_marks.py` |
| «Metti qui la testa» nelle finestre di prova | `ui/head_here.py` |
| Unità di misura della velocità | `units.py` |
| Simulatore (per le prove, senza macchina) | `sim.py` |

### Telecamere e sicurezza
| Che cosa | Dove |
| --- | --- |
| Camera del piano, calibrazione AutoCam | `camera.py`, `camera_calib.py`, `camera_panel.py`, `ui/dialogs_calibrazione.py`, `ui/dialogs_campoints.py` |
| Calibrazione della camera del piano: finestra unica; conferma dello 0 sulle macchine senza homing | `ui/calibra_piano.py`, `ui/zero_mano.py` |
| Autocalibrazione dai lavori: conti (testa, clic, a mano, figure, spessore, reticolato) e precisione | `core/autocal_testa.py`, `core/autocal_clic.py`, `core/autocal_mano.py`, `core/autocal_lavori.py`, `core/autocal_figure.py`, `core/autocal_spessore.py`, `core/autocal_reticolo.py`, `ui/autocal_precisione.py` |
| Risoluzione delle telecamere: confronto delle inquadrature, finestra con le foto | `camera_misure.py`, `ui/risoluzione_ui.py` |
| Camera della testa, mosaico | `head_camera.py`, `head_camera_ui.py`, `head_grid.py` |
| Autocalibrazione della camera della testa con l'ultimo lavoro: conti, procedura, finestra | `core/autocal_camera_testa.py`, `head_autocal.py`, `ui/autocal_testa_ui.py` |
| Puntatore rosso accanto al laser (in prova): misura, laser sulla croce, croce nel punto scelto | `ui/puntatore_ui.py`, `profile.py` (`pointer`) |
| Telecamere di rete, foto del piano dal telefono | `ui/dialogs_netcam.py`, `plate_photo.py`, `ui/dialogs_plate.py` |
| Guardia fiamme; controllo dell'area e del coperchio prima di Avvio, Contorno, parcheggio e calibrazioni | `fire_guard.py` + `ui/fire_ui.py`, `ui/area_gate.py` |
| Rilevatore in testa, registratore USB (in prova) | `rilevatore.py` + `ui/dialogs_rilevatore.py`, `usbrec.py` + `ui/dialogs_usbrec.py` |

### Programma, aiuto e servizi
| Che cosa | Dove |
| --- | --- |
| Avvio, guardia d'avvio, schermata, istanza unica | `__main__.py`, `startup_guard.py`, `splash.py`, `single.py`, `heartbeat.py` |
| Impostazioni e preferenze | `settings_store.py`, `impostazioni.py`, `ui/dialogs_prefs.py` |
| Lingue | `i18n.py`, `locale/*.json` |
| Tema, caratteri, icone | `theme.py`, `fontscale.py`, `ui/style.py` |
| Guida «?», scorciatoie, ricerca dei comandi, nomi sotto le icone | `ui/help_mode.py`, `ui/help_texts.py`, `ui/shortcuts.py`, `ui/cmd_box.py`, `ui/cmd_labels.py` |
| Lucio, l'assistente | `lucio/motore.py`, `lucio/schede_<lingua>.py` (le risposte), `lucio/reazioni.py`, `ui/lucio_ui.py` |
| Novità delle versioni, aggiornamenti, ringraziamenti | `novita.py`, `updater.py` + `ui/update_ui.py`, `thanks.py` |
| Rapporto all'assistenza, diagnostica, scatola nera | `support.py`, `diag.py`, `blackbox.py`, `ui/dialogs_report.py` |
| Controllo dal telefono | `phone.py`, `ui/phone_ui.py` |
| Comandi dall'esterno (server MCP) | `mcp_server.py`, `remote.py`, `ui/dialogs_claude.py` |
| Funzioni in prova (codice amministratore), moduli aggiuntivi | `admin.py`, `moduli.py` |
| Linux, macOS, barra di Windows | `linux.py`, `numba_cache.py`, `taskbar.py` |
| Scrittura sicura dei file | `safe_write.py` |
| Barra in basso, messaggi che scorrono | `ui/barra_stato.py` |
| Riordino della memoria (in prova) | `memoria.py` |
| Calcoli lunghi senza bloccare la finestra | `ui/busy.py`, `ui/bg.py` |
| Rotella del mouse che non cambia i menu per sbaglio | `ui/rotella.py` |
| «I miei siti» | `miei_siti.py`, `ui/miei_siti_ui.py` |
| Prova d'avvio, misure di fluidità, percorsi dei moduli | `selftest.py`, `perfstats.py`, `_percorsi.py` |
| Versione e indirizzi del progetto | `__init__.py` |

## Fuori dal programma
- `tests/`: prove automatiche (`tests/run_tests.py` le lancia tutte e rigenera `tests/INDICE.md`); macchine finte per
  le prove (`tests/k40_virtuale.py`, `tests/k40_scheda_finta.py`).
- `.github/workflows/`: `prove.yml` (tutte le prove: da solo su `main` e sulle proposte di modifica, a mano sugli altri rami), `installatore.yml` (Windows, Linux e Mac all'etichetta
  `vX.Y.Z`), `mac.yml`.
- `build/`: costruzione degli installatori e firma. `docs/`: il sito del programma (GitHub Pages).
- `tools/`: `tools/impatto.py` (chi usa che cosa; `--mappa` controlla che questa mappa sia aggiornata), `tools/makerhub/`,
  `tools/rapporti/` (ricevitore dei rapporti).
