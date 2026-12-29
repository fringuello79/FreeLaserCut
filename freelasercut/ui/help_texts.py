# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Testi della guida contestuale (pulsante "?" / Maiusc+F1).

Ogni voce: chiave -> (titolo, descrizione, [(opzione, spiegazione), ...]).
Le chiavi sono le stesse delle azioni della finestra principale (es. "frame", "offset"), "tool:<nome>"
per gli strumenti, e prefissi per i controlli dei pannelli ("num:", "layers:", "cs:", "mode:" ...).
Un controllo senza voce qui viene descritto lo stesso, partendo dal suo suggerimento e dalle sue opzioni.
Nessuna dipendenza da Qt: il modulo si può verificare anche senza interfaccia.
"""
from freelasercut.i18n import tr  # noqa: E402

MODE_HELP = [
    (tr("Linea"), tr("il laser segue il contorno delle forme: tagli e incisioni a filo")),
    (tr("Riempimento"), tr("righe parallele riempiono l'interno delle forme chiuse: scritte e loghi pieni")),
    (tr("Riempimento offset"), tr("riempie con contorni concentrici che seguono la forma: bordi più puliti, meno salti")),
    (tr("Immagine"), tr("incisione di foto e bitmap pixel per pixel, con il metodo di retinatura scelto")),
]

DITHER_HELP = [
    (tr("Scala di grigi"), tr("la potenza varia per ogni pixel fra minima e massima: ottima sui laser a diodo")),
    (tr("Soglia"), tr("solo bianco o nero: per loghi e disegni al tratto")),
    ("Floyd–Steinberg", tr("diffusione dell'errore, morbida e senza trame")),
    (tr("Jarvis"), tr("diffusione su un'area più ampia: di solito la migliore per le foto")),
    (tr("Stucki"), tr("simile a Jarvis, un po' più nitida")),
    (tr("Atkinson"), tr("mantiene i dettagli, schiarisce le ombre")),
    (tr("Ordinato (Bayer)"), tr("trama regolare: utile per tarare la correzione del punto")),
    (tr("Mezzetinte (retino)"), tr("punti che crescono con lo scuro, effetto giornale")),
]

_NODES = tr("Con lo strumento Nodi e dei nodi scelti vale per i nodi (servono almeno due).")
_FIRST = tr("La forma che selezioni per prima resta ferma e le altre si allineano a lei (clic sulla prima, Maiusc+clic "
            "sulle altre). Una forma bloccata resta ferma comunque. Se le prendi tutte insieme con un riquadro, si "
            "allineano all'ingombro di tutta la selezione.")
_AL = " " + _FIRST + " " + _NODES  # 0.23.6: in coda alle schede di Allinea
_NODES_D = tr("Con lo strumento Nodi e almeno tre nodi scelti: distanze uguali fra il primo e l'ultimo, che restano "
              "fermi.")

HELP = {
    # ------------------------------------------------------------------ file
    "new": (tr("Nuovo progetto"), tr("Chiude il progetto aperto (chiede se salvarlo) e ne apre uno vuoto."), None),
    "new_window": (tr("Apri un'altra finestra"), tr(
        "Apre un altro FreeLaserCut accanto a questo, per lavorare su due progetti insieme. Ogni finestra ha il suo "
        "progetto e il suo salvataggio automatico; le impostazioni sono in comune. Il laser si collega a una "
        "finestra alla volta: la finestra nuova non si collega da sola."), None),
    "open_in_window": (tr("Apri in un'altra finestra"), tr(
        "Sceglie un progetto e lo apre in un'altra finestra di FreeLaserCut. Il progetto di questa finestra resta "
        "aperto com'è."), None),
    "open": (tr("Apri"), tr("Apre un progetto FreeLaserCut (.flcut, anche i vecchi .fbrn di Freeburn) o .lbrn2/.lbrn con forme, livelli e impostazioni."), None),
    "save": (tr("Salva"), tr("Salva il progetto. La prima volta chiede nome e cartella."), None),
    "save_as": (tr("Salva con nome"), tr("Salva una copia del progetto con un altro nome."), None),
    "gallery_share": (tr("Condividi nella Galleria"), tr(
        "Manda il progetto aperto alla Galleria di FreeLaserCut, dove gli altri lo possono vedere, scaricare e votare. "
        "Compili un modulo breve: titolo, categoria, materiale e spessore, due righe di descrizione, licenza. "
        "L'anteprima, le misure e il tempo li aggiunge il programma; se vuoi aggiungi fino a 3 foto del pezzo finito. "
        "Parte solo quello che vedi nella finestra: il progetto ripulito, l'anteprima, le foto scelte e i dati del "
        "modulo; mai percorsi, nomi dei file, nome del computer o della porta. Non serve un account. I controlli "
        "sono automatici; i tuoi lavori li ritrovi e li togli da «I miei lavori» nella Galleria."), None),
    "gallery_open": (tr("Galleria FreeLaserCut"), tr(
        "Sfoglia i lavori condivisi dagli altri: li cerchi per parola, categoria e tipo di lavorazione, in ordine di "
        "voto, di quante persone li hanno fatti o di data. Un lavoro si apre come progetto nuovo, con i livelli e i "
        "parametri di chi lo ha fatto: potenza e velocità sono quelle del suo laser, quindi controllale sul tuo "
        "prima di incidere. Puoi dare da 1 a 5 stelle, segnare «L'ho fatto anch'io» e segnalare un lavoro finto, "
        "copiato o non adatto: con più segnalazioni il lavoro si nasconde da solo."), None),
    "drive_open": (tr("Apri da Google Drive"), tr(
        "Apre un file dal tuo Google Drive senza passare dal disco: un progetto si apre, un disegno o una foto "
        "(SVG, DXF, PNG, JPG…) entra nel progetto aperto. A sinistra ci sono le tue cartelle: quella di FreeLaserCut "
        "e quelle che hai collegato con «Collega una cartella del Drive…»; a destra il contenuto della cartella, con "
        "le sottocartelle. Si vedono i file che FreeLaserCut ha salvato, da qualsiasi computer; per un file messo sul "
        "Drive in un altro modo usa «Scegli altri file sul Drive…», che apre nel browser la finestra di Google. La "
        "prima volta colleghi il Drive dal browser: FreeLaserCut non vede mai la tua password e non vede il resto "
        "del Drive. Il collegamento resta su questo computer e si toglie con «Scollega»."), None),
    "drive_save": (tr("Salva su Google Drive"), tr(
        "Salva il progetto nel tuo Google Drive, nella cartella che scegli: quella di FreeLaserCut, una sua "
        "sottocartella («Nuova cartella…») o una cartella del tuo Drive collegata una volta con «Collega una cartella "
        "del Drive…». Se in quella cartella c'è già un file con lo stesso nome chiede prima di sostituirlo. Un "
        "progetto aperto dal Drive, o salvato lì, che non ha un file sul disco si aggiorna poi con «Salva» (Ctrl+S), "
        "direttamente sul Drive. Il file sul disco, se c'è, non viene toccato."), None),
    "import": (tr("Importa"), tr("Aggiunge al progetto aperto disegni e immagini: SVG, DXF, PNG, JPG, BMP e progetti .lbrn2. "
               "Puoi anche trascinare i file sulla tela. Circuiti stampati: scegli insieme i file Gerber della basetta "
               "(rame, contorno) e i fori Excellon; una finestra chiede se incidere lo spazio fra le piste o le piste, "
               "se specchiare il lato sotto e come segnare i fori, e mostra in anteprima quello che il laser inciderà. "
               "Due facce: scegliendo insieme il rame del lato sopra e del lato sotto, ogni faccia va su un suo piano "
               "di lavoro, nella stessa posizione (il lato sotto già specchiato); rimettere la basetta al suo posto "
               "dopo averla girata, con o senza dima, è compito tuo."), None),
    "import_rot": (tr("Importa ruotato di 90°"),
                   tr("Come «Importa», ma i disegni entrano girati di un quarto di giro. Serve per i file disegnati "
                      "nell'altro verso: per esempio un disegno fatto «in verticale» per una macchina lunga e stretta, "
                      "quando nella configurazione hai scelto di vedere il piano ruotato. I disegni importati con "
                      "«Importa» entrano sempre dritti come li vedi sullo schermo; i progetti di FreeLaserCut invece "
                      "sono legati al piatto e si aprono già nel verso giusto."), None),
    "kb_left": (tr("Testa a sinistra di un passo"), tr("Muove la testa del laser con la tastiera, del passo scelto nella scheda Movimento (Alt+1 … Alt+5). Funziona anche con oggetti selezionati e con la finestra Stampa e taglia davanti; non durante il lavoro."), None),
    "kb_right": (tr("Testa a destra di un passo"), tr("Muove la testa del laser con la tastiera, del passo scelto nella scheda Movimento (Alt+1 … Alt+5). Funziona anche con oggetti selezionati e con la finestra Stampa e taglia davanti; non durante il lavoro."), None),
    "kb_up": (tr("Testa in alto di un passo"), tr("Muove la testa del laser con la tastiera, del passo scelto nella scheda Movimento (Alt+1 … Alt+5). Funziona anche con oggetti selezionati e con la finestra Stampa e taglia davanti; non durante il lavoro."), None),
    "kb_down": (tr("Testa in basso di un passo"), tr("Muove la testa del laser con la tastiera, del passo scelto nella scheda Movimento (Alt+1 … Alt+5). Funziona anche con oggetti selezionati e con la finestra Stampa e taglia davanti; non durante il lavoro."), None),
    "kb_z_up": (tr("Asse Z su di un passo"), tr("Alza l'asse Z del passo scelto (al massimo 10 mm), solo sui laser con lo Z motorizzato."), None),
    "kb_z_down": (tr("Asse Z giù di un passo"), tr("Abbassa l'asse Z del passo scelto (al massimo 10 mm), solo sui laser con lo Z motorizzato."), None),
    "kb_goto0": (tr("Testa all'origine di lavoro (X0 Y0)"), tr("Porta la testa all'origine di lavoro, come «Vai a X0 Y0» nella scheda Movimento."), None),
    "kb_glow": (tr("Lucciola: accendi / spegni"), tr("Accende o spegne la Lucciola come il pulsante della scheda Laser: stessa potenza, con il tetto del laser, e stessi controlli. Si spegne anche con Stop (Maiusc+Esc), all'inizio di un lavoro e da sola dopo qualche minuto. Occhiali protettivi sempre."), None),
    "kb_step_1": (tr("Passo del jog: {0:g} mm", 0.1), tr("Sceglie il passo delle frecce e della tastiera, anche nella finestra Stampa e taglia."), None),
    "kb_step_2": (tr("Passo del jog: {0:g} mm", 1), tr("Sceglie il passo delle frecce e della tastiera, anche nella finestra Stampa e taglia."), None),
    "kb_step_3": (tr("Passo del jog: {0:g} mm", 10), tr("Sceglie il passo delle frecce e della tastiera, anche nella finestra Stampa e taglia."), None),
    "kb_step_4": (tr("Passo del jog: {0:g} mm", 50), tr("Sceglie il passo delle frecce e della tastiera, anche nella finestra Stampa e taglia."), None),
    "kb_step_5": (tr("Passo del jog: {0:g} mm", 100), tr("Sceglie il passo delle frecce e della tastiera, anche nella finestra Stampa e taglia."), None),
    "crop_shape": (tr("Ritaglia con la forma"), tr("Seleziona i disegni da ritagliare e, sopra a tutti, una forma chiusa: di ogni disegno resta solo la parte dentro la forma, e la forma sparisce. Sui livelli Linea restano solo i tratti dentro; sui riempimenti le forme restano chiuse e il bordo del ritaglio diventa un loro lato. Con una foto e una forma sola ritaglia la foto, come «Ritaglia la foto con la forma»; in mezzo ai disegni le foto non si toccano. Ctrl+Z rimette tutto com'era."), None),
    "crop_bed": (tr("Ritaglia al piano"), tr("Toglie le parti dei disegni che escono dal piano di lavoro: quelle selezionate, o tutte se non c'è niente selezionato. Quello che è già tutto dentro resta identico."), None),
    "export": (tr("Esporta SVG"), tr("Salva il disegno come SVG, da aprire in Inkscape o in altri programmi di disegno."), None),
    "export_dxf": (tr("Esporta DXF"), tr("Salva il disegno come DXF, in millimetri e con le coordinate del piano, da aprire "
                   "nei programmi CAD. Ogni livello diventa un layer del DXF con il suo colore; le curve restano curve "
                   "(spline), i tratti dritti diventano polilinee. Si esportano le forme selezionate, o tutte se non c'è "
                   "niente selezionato. Le foto nel DXF non ci vanno: per quelle usa «Esporta SVG». Il formato DWG non "
                   "c'è perché è chiuso, ma i programmi CAD aprono il DXF."), None),
    "save_gcode": (tr("Salva G-code"), tr("Scrive il lavoro in un file G-code (.gcode/.nc) da eseguire dopo o su un'altra macchina."), None),
    "run_file": (tr("Esegui un file G-code"), tr("Invia alla macchina un file G-code già pronto, con anteprima e verifica."), None),
    "quit": (tr("Esci"), tr("Chiude FreeLaserCut. Se c'è un lavoro in corso chiede conferma."), None),
    # ------------------------------------------------------------------ modifica
    "undo": (tr("Annulla"), tr("Torna indietro di un'azione. La cronologia è illimitata; il menu mostra il nome dell'azione."), None),
    "redo": (tr("Ripeti"), tr("Rifà l'azione appena annullata."), None),
    "cut": (tr("Taglia"), tr("Sposta la selezione negli appunti."), None),
    "copy": (tr("Copia"), tr("Copia la selezione negli appunti."), None),
    "paste": (tr("Incolla"), tr("Incolla gli appunti dove si trova il cursore sulla tela. Funziona anche con quello "
                                "copiato fuori da FreeLaserCut: un'immagine copiata nel browser (tasto destro → «Copia "
                                "immagine») arriva come foto, un disegno SVG copiato da un programma di disegno arriva "
                                "come disegno, i file copiati in una cartella si importano."), None),
    "paste_in_place": (tr("Incolla sul posto"), tr("Incolla gli appunti alle stesse coordinate dell'originale."), None),
    "duplicate": (tr("Duplica"), tr("Crea una copia della selezione sovrapposta all'originale."), None),
    "delete": (tr("Elimina"), tr("Cancella le forme selezionate (si annulla con Ctrl+Z)."), None),
    "select_all": (tr("Seleziona tutto"), tr("Seleziona tutte le forme non bloccate."), None),
    "invert_sel": (tr("Inverti selezione"), tr("Seleziona ciò che non era selezionato e viceversa."), None),
    "sel_open": (tr("Seleziona forme aperte"), tr("Trova i tracciati non chiusi."), None),
    "sel_open_fill": (tr("Forme aperte sui riempimenti"), tr("Trova i tracciati aperti sui livelli Riempimento: è il motivo più "
                      "comune di un riempimento che non incide nulla."), None),
    "sel_contained": (tr("Aggiungi le forme contenute"), tr("Aggiunge alla selezione le forme che stanno dentro quella selezionata."), None),
    "to_path": (tr("Converti in tracciato"), tr("Trasforma testi, rettangoli, ellissi e forme parametriche in tracciati liberi, "
                "modificabili nodo per nodo. I parametri (testo, raggio, lati) si perdono."), None),
    "trace": (tr("Vettorizza immagine"), tr("Trasforma una foto o un disegno in tracciati."),
              [(tr("Contorno"), tr("i bordi delle zone scure diventano forme chiuse")),
               (tr("Linea centrale"), tr("scritte a mano e disegni al tratto diventano una linea sola"))]),
    "photo": (tr("Prepara foto"), tr("Una finestra per preparare una foto all'incisione, con l'originale accanto ai punti veri che "
              "farà il laser. La foto originale resta nel progetto: riaprendo la finestra riparti da lì."),
              [(tr("Foto"), tr("ritaglio, rotazione, regolazioni, livelli automatici, nitidezza, rumore, sfondo, forma, "
                               "metodo e risoluzione; preset per materiale")),
               (tr("Effetto"), tr("matita, carboncino, china, fumetto, incisione a linee, linee ondulate, puntinismo, "
                                  "posterizza, rilievo; righe e punti hanno misure in mm sul materiale")),
               (tr("Linee e riempimento"), tr("la foto diventa vettoriale: fasce di tono come riempimenti, contorno e linee "
                                              "dei dettagli, ognuno sul suo livello")),
               (tr("Prova foto"), tr("4 quadrati della zona centrale con metodi diversi, per scegliere il migliore")),
               (tr("Doppio clic sulla foto"), tr("apre questa finestra (con lo strumento Selezione)"))]),
    "close_paths": (tr("Chiudi tracciati"), tr("Chiude i tracciati i cui estremi sono vicini, entro la tolleranza scelta."), None),
    "join": (tr("Unisci estremi"), tr("Unisce in un solo tracciato i segmenti che si toccano."), None),
    "break": (tr("Scomponi"), tr("Divide un tracciato in tutti i suoi pezzi, anche i buchi dal loro contorno (una «O» diventa due cerchi). Su un gruppo: ogni forma tiene il suo livello e le foto restano foto. Per tenere i buchi con il loro contorno usa Separa."), None),
    "reverse": (tr("Inverti direzione di taglio"), tr("Il laser percorrerà la forma nel verso opposto."), None),
    "duplicates": (tr("Elimina duplicati"), tr("Cancella le forme identiche sovrapposte, che il laser brucerebbe due volte."), None),
    "laser_here": (tr("Porta il laser qui"), tr("Tasto destro sul piano, con la macchina connessa: la testa va nel punto "
                   "dove hai fatto clic, a laser spento."), None),
    "gcode_crlf": (tr("G-code con il fine riga di Windows"), tr("Il file salvato con «Salva G-code» usa il fine riga di "
                   "Windows (CR LF) invece di quello di sempre. Serve solo con le schede e i programmi che lo chiedono."),
                   None),
    "miei_siti": (tr("I miei siti"), tr("Una rubrica dei siti che usi per preparare i lavori (generatori di scatole, "
                  "immagini, caratteri…). Si trova in Strumenti, sotto MakerHub. Il sito si apre nel tuo browser; per "
                  "qualche minuto FreeLaserCut guarda la cartella dei download e, se scarichi un file che sa leggere "
                  "(SVG, DXF, immagini, progetti), ti propone di importarlo con un clic. Niente viene importato da solo. "
                  "Si aprono solo indirizzi https://. L'elenco si può esportare e importare."), None),
    "materials_export": (tr("Esporta la libreria dei materiali"), tr("Salva in un file (.flcmateriali) le voci che hai "
                         "messo tu nella libreria dei materiali, ed eventualmente i materiali imparati dalle foto. Le "
                         "tabelle dei produttori non ci vanno: sono già nel programma. Serve per ritrovare tutto dopo un "
                         "cambio di computer o per dare i tuoi valori a qualcuno."), None),
    "materials_import": (tr("Importa una libreria di materiali"), tr("Legge un file .flcmateriali e controlla ogni voce "
                         "(le voci sbagliate si scartano e il programma dice quali). Scegli se aggiungerle alle tue o "
                         "sostituire tutta la libreria; per le voci che hai già decidi se tenere le tue o quelle del "
                         "file. Prima di scrivere FreeLaserCut salva da solo una copia della libreria di adesso, nella "
                         "cartella delle impostazioni."), None),
    "job_reuse": (tr("Riusa il lavoro già preparato"), tr("Contorno, Anteprima, Verifica e Avvio usano lo stesso lavoro "
                  "finché niente cambia: FreeLaserCut confronta disegno, livelli, foto, macchina e opzioni con quelli "
                  "dell'ultima preparazione, e al minimo cambiamento prepara tutto da capo. Se spegni la spunta il "
                  "lavoro si prepara ogni volta, come nelle versioni precedenti."), None),
    "simplify": (tr("Semplifica tracciati"), tr("Ricostruisce i tracciati scelti con meno nodi: curve lisce e tratti "
                 "dritti che non si scostano dall'originale più della tolleranza. Utile dopo Vettorizza e sui DXF con "
                 "migliaia di segmenti. Linee aperte e chiuse restano tali, gli estremi e il punto di partenza non si "
                 "spostano, un tracciato che non migliora resta com'era. Anche dentro i gruppi; rettangoli e testi "
                 "restano come sono (prima Converti in tracciato). L'anteprima mostra nodi e tratti di G-code prima e "
                 "dopo; un solo Annulla."),
                 [(tr("Tolleranza"), tr("quanto il risultato può scostarsi dall'originale, da 0,01 a 5 mm")),
                  (tr("Spigoli vivi sopra"), tr("dove la direzione cambia più di questo angolo resta un angolo")),
                  (tr("Solo tratti dritti"), tr("niente curve: il file per la macchina diventa più corto"))]),
    "offset": (tr("Offset forme"), tr("Crea un contorno parallelo a distanza fissa."),
               [(tr("Fuori / Dentro / Entrambi"), tr("da che lato nasce il nuovo contorno")),
                ("Angoli vivi, tondi o smussati", tr("come vengono raccordati gli spigoli")),
                (tr("Anteprima"), tr("mentre cambi i valori il nuovo contorno si vede tratteggiato sul piano; diventa "
                                     "una forma vera solo con «Crea offset»"))]),
    "lock": (tr("Blocca"), tr("Le forme bloccate non si spostano né si modificano per sbaglio."), None),
    "unlock": (tr("Sblocca"), tr("Rende di nuovo modificabili le forme bloccate."), None),
    # ------------------------------------------------------------------ disponi
    "group": (tr("Raggruppa"), tr("Unisce la selezione in un gruppo che si sposta come un oggetto solo."), None),
    "ungroup": (tr("Separa"), tr("Scioglie il gruppo selezionato (un livello di annidamento per volta). Su un tracciato fatto di più figure staccate (Salda, operazioni booleane, Ricalca immagine, testo, SVG) dà una forma per figura e ogni buco resta con il suo contorno: una «O» resta una «O»."), None),
    "photo_clip": (tr("Ritaglia la foto con la forma"), tr("Seleziona una foto e una forma chiusa che le sta sopra (cuore, "
                   "stella, testo, una forma disegnata a mano): la foto si vede e si incide solo dentro la forma, anche "
                   "con il negativo. La forma resta come contorno sul livello che non si incide e va in un gruppo con la "
                   "foto, così si spostano insieme. Hai modificato la forma? Seleziona il gruppo e ripeti il comando."),
                   [(tr("Tagliare il contorno"), tr("Disponi → Contorno da tagliare (anche dal tasto destro)")),
                    (tr("Togli il ritaglio"), tr("la foto torna intera e la forma torna sul suo livello"))]),
    "photo_cut_outline": (tr("Contorno da tagliare"), tr("Della foto ritagliata con una forma crea il tracciato da "
                          "tagliare sul contorno di quello che si vede, sul livello attivo (se è un livello di foto, "
                          "su un livello nuovo). Lo scostamento lo allarga (per esempio 0,1 mm) o, negativo, lo "
                          "stringe. Il contorno va nel gruppo con la foto e si sposta con lei. I livelli si fanno "
                          "nell'ordine dell'elenco: il taglio deve venire dopo la foto (se non è così, lo dice)."), None),
    "photo_unclip": (tr("Togli il ritaglio"), tr("La foto ritagliata con una forma torna intera; il gruppo si separa e la "
                     "forma torna sul livello che aveva prima del ritaglio."), None),
    "weld": (tr("Salda"), tr("Fonde forme sovrapposte in un unico contorno: niente linee interne bruciate due volte."), None),
    "union": (tr("Unione"), tr("Somma due forme chiuse in una."), None),
    "difference": (tr("Differenza"), tr("Toglie dalla prima forma selezionata la seconda."), None),
    "intersection": (tr("Intersezione"), tr("Tiene solo la parte comune alle due forme."), None),
    "xor": (tr("Esclusione"), tr("Tiene le parti non comuni alle due forme."), None),
    "flip_h": (tr("Rifletti orizzontalmente"), tr("Specchia la selezione destra-sinistra."), None),
    "flip_v": (tr("Rifletti verticalmente"), tr("Specchia la selezione sopra-sotto."), None),
    "rot_cw": ("Ruota 90° orario", tr("Ruota la selezione di 90° in senso orario."), None),
    "rot_ccw": ("Ruota 90° antiorario", tr("Ruota la selezione di 90° in senso antiorario."), None),
    "align_left": (tr("Allinea a sinistra"), tr("Porta i bordi sinistri sul bordo più a sinistra della selezione (o su "
                                                "quello della forma bloccata).") + _AL, None),
    "align_right": (tr("Allinea a destra"), tr("Porta i bordi destri sul bordo più a destra della selezione.") + _AL,
                    None),
    "align_top": (tr("Allinea in alto"), tr("Porta i bordi superiori sul bordo più alto della selezione.") + _AL, None),
    "align_bottom": (tr("Allinea in basso"), tr("Porta i bordi inferiori sul bordo più basso della selezione.") + _AL,
                     None),
    "align_hcenter": (tr("Centra in orizzontale"), tr("Allinea i centri sulla stessa verticale.") + _AL, None),
    "align_vcenter": (tr("Centra in verticale"), tr("Allinea i centri sulla stessa orizzontale.") + _AL, None),
    "align_center": (tr("Centra i centri"), tr("Sovrappone i centri delle forme selezionate.") + _AL, None),
    "dist_h": (tr("Distribuisci in orizzontale"), tr("Spazi uguali fra le forme, da sinistra a destra.") + " " + _NODES_D,
               None),
    "dist_v": (tr("Distribuisci in verticale"), tr("Spazi uguali fra le forme, dal basso in alto.") + " " + _NODES_D,
               None),
    "dist_hc": (tr("Distribuisci centri orizzontali"), tr("Centri a distanza uguale in orizzontale.") + " " + _NODES_D,
                None),
    "dist_vc": (tr("Distribuisci centri verticali"), tr("Centri a distanza uguale in verticale.") + " " + _NODES_D, None),
    "lucio": (tr("Chiedi a Lucio"), tr(
        "Lucio è l'assistente di FreeLaserCut: scrivi una domanda con parole tue («come metto il taglio "
        "per ultimo?») e lui cerca fra le risposte già scritte e controllate. Se la trova te la dice e, con «Mostrami», "
        "apre il menu giusto e ti indica il comando; se non è sicuro ti propone due o tre risposte; se non la sa lo dice, "
        "senza inventare. Mentre il laser lavora non apre menu. Una domanda rimasta senza risposta la puoi mandare, "
        "anonima e solo se vuoi, a chi sviluppa il programma: prima vedi il testo esatto che parte. Si spegne da "
        "Impostazioni → Assistente Lucio. Per ora c'è in italiano, in inglese e in tedesco."), None),
    "same_w": (tr("Stessa larghezza"), tr("Dà a tutte la larghezza della prima forma selezionata (clic sulla prima, Maiusc+clic sulle altre)."), None),
    "same_h": (tr("Stessa altezza"), tr("Dà a tutte l'altezza della prima forma selezionata (clic sulla prima, Maiusc+clic sulle altre)."), None),
    "ties_clear": (tr("Togli le quote"), tr(
        "Gli oggetti selezionati smettono di seguire il loro riferimento e restano dove sono. Una sola quota si "
        "toglie anche con il tasto destro sulla quota."), []),
    "ties_show": (tr("Quote"), tr(
        "Mostra o nasconde le quote sul piano. Le quote non si incidono e tengono la distanza anche se sono nascoste."), []),
    "nest": (tr("Ottimizza lo spazio (nesting)"), tr("Sistema i pezzi sul materiale con il minimo spreco, usando la loro sagoma "
             "vera. Materiale: piano intero, rettangolo su misura o un contorno disegnato sul livello T1 (anche un avanzo "
             "irregolare). Si scelgono distanza tra i pezzi, margine e rotazioni; le forme che si toccano restano unite."),
             [(tr("Distanza tra i pezzi"), tr("almeno lo spessore del taglio")), (tr("Rotazioni"), tr("nessuna con venature o foto"))]),
    "common_lines": (tr("Unisci le linee di taglio comuni"), tr("Quando due pezzi si toccano lungo un lato (serie a griglia "
                     "con distanza 0, nesting con linee comuni) il lato in comune si taglia una volta sola: meno tempo, "
                     "meno bruciature. Lavora sulle forme selezionate dei livelli in modalità Linea."),
                     [(tr("Kerf"), tr("non si applica ai lati condivisi"))]),
    "code": (tr("Codice QR o a barre"), tr("QR, Code 128, EAN-13, EAN-8, UPC-A e Code 39 come forme da incidere in "
             "riempimento. I dati possono contenere variabili ({n}, {data}, colonne CSV): nelle serie ogni copia ha il suo "
             "codice."), [(tr("In negativo"), tr("per i materiali in cui il laser schiarisce")),
                          (tr("Zona di rispetto"), tr("margine vuoto che serve ai lettori"))]),
    "sculpt": (tr("Scultura 3D da modello"), tr("Scegli un modello 3D (un file .stl o .obj, o uno di quelli inclusi), "
               "l'altezza e lo spessore del materiale: FreeLaserCut lo taglia a fette orizzontali da incollare, con inciso "
               "dove va la fetta sopra e il numero, oppure in sagome a incastro con le fessure. L'anteprima 3D mostra il "
               "modello, la scultura finita e il montaggio pezzo per pezzo; i pezzi vengono sistemati sui fogli."),
               [(tr("Spessore"), tr("misuralo con il calibro: fette e fessure dipendono da lui")),
                (tr("Una fetta ogni"), tr("a strati: uguale allo spessore per fette da incollare, più grande per fette "
                                          "staccate (per esempio le centine di un'ala)")),
                (tr("Gioco delle fessure"), tr("più largo se gli incastri sono duri, più stretto se ballano")),
                (tr("Usa la scheda grafica"), tr("anteprima fluida e definita; se si vede male, togli la spunta e si "
                                                 "usa l'anteprima semplice"))]),
    "puzzle": (tr("Puzzle da foto"), tr("Seleziona una foto (e, se vuoi, una forma chiusa che hai disegnato) e scegli "
               "misure e numero di pezzi: FreeLaserCut disegna gli incastri, sempre diversi, e prepara due livelli, la foto "
               "da incidere e i tagli in modalità Linea, con il taglio per ultimo. Nella forma i pezzetti troppo piccoli "
               "vicino al bordo si uniscono al vicino."),
               [(tr("Rimescola"), tr("un altro puzzle con le stesse misure")),
                (tr("Collo più stretto"), tr("sotto i 2 mm nel compensato si può spezzare: meno pezzi o puzzle più grande"))]),
    "text_path": (tr("Testo su tracciato"), tr("Seleziona un testo e una linea o forma: il testo ne segue la curva. Restano "
                  "modificabili testo, carattere, posizione sulla curva, distanza e verso."), None),
    "rotary": (tr("Rotativo"), tr("Accessorio a rulli o a mandrino collegato al posto dell'asse Y, per bicchieri, borracce e "
               "cilindri. FreeLaserCut scala l'asse Y e corregge la velocità: si disegna come su un foglio."),
               [(tr("Asse Y per un giro"), tr("si trova con la prova di un giro")),
                (tr("Sulla Z"), tr("per le macchine con l'interruttore che passa il motore del piano al rotativo: partenza "
                                   "dalla testa, prova del giro a ogni collegamento, autofocus e frecce della Z spenti")),
                (tr("Diametro"), tr("del rullo (rulli) o dell'oggetto (mandrino)")),
                (tr("Inverti il senso di rotazione"), tr("se l'incisione esce specchiata (motore montato al contrario)"))]),
    "grid_array": (tr("Serie a griglia"), tr("Copie in righe e colonne, con spaziatura, sfalsamento e numerazione automatica "
                   "dei testi variabili."), None),
    "circ_array": (tr("Serie circolare"), "Copie disposte in cerchio, ruotate o no.", None),
    "along_path": (tr("Copia lungo un tracciato"), tr("Ripete la forma lungo un tracciato (prima la forma, poi il tracciato)."), None),
    "front": (tr("Porta in primo piano"), tr("Cambia solo l'ordine di disegno sulla tela, non l'ordine di taglio."), None),
    "back": (tr("Porta in fondo"), tr("Cambia solo l'ordine di disegno sulla tela, non l'ordine di taglio."), None),
    # ------------------------------------------------------------------ vista
    "zoom_in": (tr("Ingrandisci"), tr("Ingrandisce la tela. Anche con la rotella del mouse, verso il cursore."), None),
    "zoom_out": (tr("Riduci"), tr("Rimpicciolisce la tela."), None),
    "fit": (tr("Adatta al piano"), tr("Mostra tutto il piano di lavoro."), None),
    "fit_sel": (tr("Adatta alla selezione"), tr("Ingrandisce sulla selezione."), None),
    "camera_calib": (tr("Calibrazione delle telecamere"), tr(
        "Le due telecamere in una finestra sola, ognuna nella sua colonna: a sinistra la telecamera fissata alla "
        "testa, a destra quella che guarda il piano dall'alto. Per ognuna i passi sono in ordine (quale camera, come "
        "calibrarla, controllo) e il passo dopo si apre quando quello prima è fatto; le regolazioni di fino restano "
        "chiuse finché non le apri. Conviene calibrare prima la camera della testa. I comandi delle schede Camera e "
        "Camera della testa restano dove sono."), None),
    "zones": (tr("Zone vietate alla testa"), tr(
        "Aree del piano dove la testa non deve passare, per esempio un perno alto che tiene il pezzo. Si disegnano sul "
        "piano (rettangolo o cerchio) o si mettono dove si trova la testa, e si misurano con i numeri. Una zona vale "
        "per la macchina (in ogni progetto) o solo per il progetto. L'ingombro della testa (quanto sporge dal punto "
        "del laser a sinistra, a destra, davanti e dietro) allarga la zona. Gli spostamenti a laser spento le girano "
        "intorno; se un tratto a laser acceso, o la corsa di lancio prima e dopo una riga incisa, entra in una zona, "
        "il lavoro non parte e la zona si accende sul piano. Vale per frecce, «Vai a», Contorno, ritorno a fine "
        "lavoro, ripresa ed «Esegui un file G-code». Con l'homing della macchina i lavori partono solo dopo averlo "
        "fatto; l'homing stesso va dritto verso l'angolo e non si può deviare. Sulle macchine con l'asse Z motorizzato "
        "la testa può anche passare sopra le zone basse alzandosi: scrivi di quanti mm, fai «Prova l'alzata…» (la "
        "testa sale di 1 mm e poi di tutta l'alzata, e ti chiedo che cosa hai visto) e metti la spunta sulle zone "
        "giuste. Senza la prova riuscita la testa non si alza mai da sola. Nei lavori l'alzata si fa solo a laser "
        "spento e fuori dalla zona; se un lavoro si interrompe con la testa alzata, il programma lo dice e non fa "
        "partire altro finché la Z non è tornata dov'era."), None),
    "head_cam_setup": (tr("Camera della testa"), tr("Scelta e calibrazione della telecamera fissata alla testa del "
                       "laser. Dopo la calibrazione la vista della testa è in Laser → Telecamere → Vista della testa…"), None),
    "head_cam": (tr("Vista della testa"), tr("Una telecamera fissata alla testa del laser che guarda il piano da "
                 "vicino. Dopo la calibrazione completa (una griglia di puntini incisa su un cartone di circa 15 × 10 "
                 "cm, una volta per tutte) un clic sul video porta lì il mirino; si porta il laser sul centro della "
                 "camera o la camera sul laser, si mette l'origine sotto il mirino, si prendono due angoli della tavola "
                 "per appoggiarci il disegno e si fa la foto del piano a mosaico. La vista si raddrizza da sola e si "
                 "ingrandisce con la rotella."),
                 [(tr("Calibrazione"), tr("vale finché non sposti la camera o il supporto; «Controlla» la verifica in "
                                          "10 secondi")),
                  (tr("Affina con l'ultimo lavoro"), tr("a fine lavoro, senza spostare il pezzo: la camera lo fotografa "
                                                        "a laser spento e propone la correzione se non combacia")),
                  (tr("Spessore"), tr("conta solo se la camera non sale e scende con il laser")),
                  (tr("Tavola"), tr("angoli A e B sullo stesso lato"))]),
    "clear_mosaic": (tr("Togli la foto a mosaico dal piano"), tr("Toglie da sotto il piano la foto fatta con la camera "
                     "della testa. Si può rifare quando vuoi dalla vista della testa."), None),
    "head_laser_here": (tr("Porta il laser qui"), tr("La testa va con il laser nel punto del clic (a laser spento)."),
                        None),
    "head_camera_here": (tr("Porta la camera della testa qui"), tr("La testa si sposta perché il mirino della camera "
                         "della testa guardi il punto del clic. Se il punto è vicino al bordo la testa si ferma prima."),
                         None),
    "plate_new": (tr("Nuovo piano di lavoro"), tr("Aggiunge un piano al progetto: un altro lavoro con la stessa macchina "
                  "e gli stessi livelli. Mentre il laser incide un piano puoi preparare il successivo, con gli oggetti "
                  "degli altri piani visibili in grigio. Si passa da un piano all'altro con le linguette in alto a sinistra "
                  "sul bordo del piano o con Ctrl+PagSu / Ctrl+PagGiù; si incide sempre il piano attivo. Tutti i piani si salvano nello "
                  "stesso progetto."), None),
    "plate_next": (tr("Piano successivo"), tr("Passa al piano di lavoro seguente (dall'ultimo torna al primo)."), None),
    "plate_prev": (tr("Piano precedente"), tr("Passa al piano di lavoro precedente."), None),
    "plate_dup": (tr("Duplica il piano"), tr("Un piano nuovo, in fondo, con una copia degli oggetti di questo nelle "
                  "stesse posizioni: comodo per rifare lo stesso lavoro cambiando solo qualcosa."), None),
    "plate_rename": (tr("Rinomina il piano"), tr("Dà un nome al piano di lavoro (per esempio «Coperchio»). Anche con "
                     "doppio clic sulla sua scheda."), None),
    "plate_delete": (tr("Elimina il piano"), tr("Toglie il piano attivo con i suoi oggetti (chiede conferma; non si "
                     "può annullare). Il piano che il laser sta incidendo non si elimina."), None),
    "project_notes": (tr("Note del progetto"), tr("La linguetta «Note» in basso a destra del piano apre un foglietto per "
                      "scrivere appunti su questo progetto (materiale, impostazioni, per chi è). Si salvano con il "
                      "progetto e non vengono mai incise. «Note ●» quando c'è scritto qualcosa; passando il mouse "
                      "sulla linguetta si leggono le prime righe."),
                      [(tr("Chiudere"), tr("di nuovo clic sulla linguetta, oppure Esc")),
                       (tr("Galleria"), tr("le note non vengono pubblicate"))]),
    "plate_overview": (tr("Vista d'insieme dei piani"), tr("Mostra tutti i piani di lavoro affiancati, nell'ordine "
                       "(Piano 1, Piano 2…), ognuno con il suo piano, il nome, il numero di oggetti e, se è in "
                       "incisione, l'avanzamento e il punto in cui passa il laser. Un clic su un piano lo apre per "
                       "modificarlo; trascinandolo cambi l'ordine dei piani, come trascinando le linguette (Esc mentre "
                       "trascini rinuncia, Ctrl+Z annulla). Rotella = zoom, trascina il vuoto = sposta la vista, doppio "
                       "clic sul vuoto = tutti in vista. Esc torna alla vista normale."), None),
    "plate_ghosts": (tr("Mostra gli altri piani"), tr("Gli oggetti degli altri piani di lavoro in grigio sotto il piano "
                     "attivo, come riferimento: non si selezionano e non vengono incisi con questo piano."), None),
    "filled": (tr("Vista riempita"), tr("Mostra i riempimenti pieni invece del solo contorno."), None),
    "grid": (tr("Griglia"), tr("Mostra o nasconde la griglia del piano."), None),
    "snap_grid": (tr("Aggancia alla griglia"), tr("Mentre disegni o sposti, i punti si attaccano alla griglia. Alt lo sospende."), None),
    "snap_obj": (tr("Aggancia agli oggetti"), tr("I punti si attaccano a nodi, centri e punti medi delle altre forme."), None),
    "light_bed": (tr("Piano chiaro"), tr("Sfondo del piano chiaro o scuro."), None),
    "dither_prev": (tr("Mostra il dithering"), tr("Sulla tela le immagini appaiono già retinate come verranno incise."), None),
    # ------------------------------------------------------------------ livelli dei progetti nuovi (0.23.4)
    "layers_as_default": (tr("Usa questi livelli per i progetti nuovi"), tr(
        "Le impostazioni dei livelli di questo progetto (velocità, potenza, modalità, passate, nome) diventano quelle "
        "di partenza: ogni progetto nuovo e ogni file importato le usa per i suoi colori. Esempio: blu = contorno "
        "leggero, rosso = taglio, salvati una volta sola. Si ricordano solo i livelli che hai cambiato; quelli già "
        "ricordati prima restano. I progetti già salvati non cambiano: ognuno tiene i suoi livelli."), None),
    "layers_factory": (tr("Livelli dei progetti nuovi come di fabbrica"), tr(
        "Dimentica i livelli scelti con «Usa questi livelli per i progetti nuovi»: i progetti nuovi tornano a partire "
        "dai valori di fabbrica. I progetti già salvati non cambiano."), None),
    "show_trail": (tr("Scia dell'incisione"), tr("Durante il lavoro il piano mostra in arancione quello che il laser ha "
                   "già inciso. Spegnila se il programma rallenta su lavori lunghi (foto, riempimenti grandi): il "
                   "lavoro non cambia. Mentre guardi un altro piano, con «Mostra gli altri piani» spento, l'anteprima "
                   "e la scia del lavoro in corso non si vedono."), None),
    # ------------------------------------------------------------------ guide, deforma, fessure (0.20.9)
    "guides_show": (tr("Guide"), tr("Rette di riferimento sul piano, che non si incidono. Trascina dal righello in alto per "
                    "una guida orizzontale, da quello a sinistra per una verticale. Con la Selezione prendi una guida "
                    "(fuori dalle forme) e la sposti; riportata sul righello si toglie. Questa voce le mostra o le "
                    "nasconde; si salvano nel progetto."), None),
    "guides_snap": (tr("Aggancia alle guide"), tr("Disegnando e spostando, punti, bordi e centri vicini a una guida ci si "
                    "attaccano. Alt lo sospende mentre trascini."), None),
    "guides_add": (tr("Guida a misura"), tr("Una guida orizzontale (a una Y) o verticale (a una X) nel punto esatto che "
                   "scrivi, in mm."), None),
    "guides_clear": (tr("Togli tutte le guide"), tr("Cancella tutte le guide del progetto. Le forme non cambiano."), None),
    "deform4": (tr("Deforma in prospettiva"), tr("Quattro maniglie gialle sugli angoli della selezione: trascinale e il "
                "disegno segue in prospettiva, con le rette che restano rette. Serve per adattare un disegno a un pezzo "
                "storto o visto di sbieco. Invio o doppio clic applica (un solo Annulla), Esc lascia tutto com'era. Il "
                "risultato è un tracciato sullo stesso livello; le foto non si deformano."), None),
    "deform16": (tr("Deforma con la griglia"), tr("Una griglia di 4 × 4 maniglie sopra la selezione: trascinandole il "
                 "disegno si piega in modo morbido (bandiere, onde, scritte curve). Invio o doppio clic applica, Esc "
                 "annulla. Il risultato è un tracciato sullo stesso livello; i gruppi restano gruppi."), None),
    "slots": (tr("Larghezza delle fessure"), tr("Allarga o stringe le fessure degli incastri della selezione, per esempio "
              "da 3 a 4 mm quando passi a un materiale più spesso. Cambia solo le fessure della misura scritta (entro la "
              "tolleranza): tacche sul bordo e fori rettangolari, anche disegnati a parte. Il centro resta fermo, la "
              "profondità non cambia, le linguette non si toccano. Prima di confermare vedi il risultato sul piano."),
              None),
    "slots_thick": (tr("Adatta gli incastri allo spessore"), tr("Per usare un disegno con incastri (scatole, casette, "
                    "giochi a incastro) con un materiale di spessore diverso. Seleziona i pezzi: FreeLaserCut trova da "
                    "solo lo spessore per cui sono disegnati e tu scrivi quello nuovo. Cambiano insieme la larghezza di "
                    "fessure e fori, la profondità delle tacche sul bordo e la lunghezza delle linguette; il gioco del "
                    "disegno resta. Nei bordi a dita le punte restano dove sono, così le misure esterne non cambiano. "
                    "Prima di confermare vedi il risultato sul piano; gli incastri che non si possono cambiare (troppo "
                    "vicini a un altro o al bordo) restano come sono e te lo dice. Per cambiare solo le fessure di una "
                    "misura c'è ancora «Cambia la larghezza delle fessure»."), None),
    # ------------------------------------------------------------------ laser
    "laser_pick": (tr("Laser in uso"), tr("Se hai più di un laser, ognuno ha il suo nome, la sua area, le sue impostazioni "
                   "e la porta con cui si collega. Scegli qui con quale lavori: piano e impostazioni cambiano subito e "
                   "la porta torna quella usata l'ultima volta da quel laser. Con ⋯ gli dai un nome, ne aggiungi uno "
                   "(copia di quello in uso o un modello pronto) o lo togli dall'elenco. Con un laser collegato, prima "
                   "si disconnette."), None),
    "connect": (tr("Connetti / disconnetti"), tr("Collega FreeLaserCut al laser sulla porta scelta. Una porta USB la può usare un "
                "solo programma per volta: chiudi gli altri programmi che la usano."), None),
    "home": (tr("Homing"), tr("La testa va ai finecorsa e azzera la posizione: piano, testa e camera usano le stesse coordinate."), None),
    "unlock_m": ("Sblocca macchina ($X)", tr("Toglie l'allarme senza homing. Usalo solo se sai dove si trova la testa."), None),
    "frame": (tr("Contorno"), tr("La testa percorre il perimetro del lavoro, per vedere dove inciderà."),
              [(tr("Con il puntino"), tr("laser a potenza minima: vedi la traccia sul materiale (predefinito)")),
               (tr("Stretto"), tr("segue la sagoma esterna invece del rettangolo")),
               (tr("A laser spento"), "solo movimento")]),
    "verify": (tr("Verifica il lavoro"), tr("Fa controllare il G-code alla scheda in modalità di prova ($C), senza muovere nulla."), None),
    "start": (tr("Avvia il lavoro"), tr("Controlli preliminari, riepilogo, verifica nella scheda e poi partenza."), None),
    "pause": (tr("Pausa / riprendi"), tr("Ferma la testa a metà lavoro e la fa ripartire dallo stesso punto."), None),
    "stop": (tr("Stop"), tr("Interrompe il lavoro e spegne il laser. Non si può riprendere (serve un nuovo avvio). Non sostituisce il "
                          "pulsante di emergenza della macchina."), None),
    "preview": (tr("Anteprima"), tr("Simulazione del lavoro con tempo stimato, percorsi colorati per potenza e resa realistica "
                "sul materiale. Rotella = zoom, trascina = sposta."), None),
    "exact_shape": (tr("Forma con misure esatte"), tr("Crea rettangolo, cerchio, poligono o forma della galleria con larghezza, "
                    "altezza e centro precisi."), None),
    "variables": (tr("Testo variabile"), tr("Numeri di serie, data e ora, campi da un file CSV dentro i testi."), None),
    "materials": (tr("Libreria materiali"), tr("Valori pronti per il Longer B1 40W (incisioni e tagli) più le tue voci: "
                  "scegli il materiale e applicalo al livello."), None),
    "material_test": (tr("Test materiale"), tr("Incide una griglia potenza × velocità con le etichette per trovare i valori giusti. Nei quadrati puoi "
                                                   "mettere anche la forma selezionata sul piano, o il pezzo di una foto con più grigi: "
                                                   "così vedi subito quali valori rendono meglio proprio quella foto."
                                                   " Con «Prova più passate» ogni riga ha un numero di passate diverso: vedi quante ne servono per tagliare."), None),
    "autocal": (tr("Autocalibrazione"), tr(
        "Tiene allineata la telecamera dall'alto usando i lavori che fai: a fine lavoro confronta l'incisione vista "
        "dalla camera con il disegno e, se non coincidono, prepara la calibrazione corretta. Si accende con la spunta "
        "«Attiva l'autocalibrazione». Serve una telecamera fissa già calibrata una volta e una buona luce. La "
        "correzione entra da sola, zona per zona, senza toccare le zone già precise; se una zona precisa risulta "
        "spostata di molto decidi tu con «Usa questa». «Torna alla calibrazione precedente» rimette quella di prima e "
        "«Scegli una calibrazione…» elenca quelle salvate.") + " " + tr(
        "Puoi lasciarla sempre accesa: se è tutto a posto dice solo una riga in basso. «Precisione e ultime misure…» fa "
        "vedere quanto è precisa ogni zona del piano. Telecamera mai calibrata? «Calibra la telecamera…»."), None),
    "plate_move_new": (tr("Sposta su un piano nuovo"), tr(
        "Porta le figure selezionate su un piano di lavoro nuovo, creato apposta, nello stesso punto. Si trova anche con il "
        "tasto destro sulla figura."), None),
    "calibra_piano": (tr("Calibra la telecamera del piano"), tr(
        "Tutti i modi in una finestra. Da sola: la testa si muove a laser spento e la telecamera la segue. Con cinque clic: "
        "indichi tu la testa nella foto. A mano: trascini quattro punti finché la foto combacia con il piano, anche a "
        "macchina spenta. Questi tre sono approssimati e li perfeziona l'Autocalibrazione dal primo lavoro. Di precisione: "
        "puntino laser, dischi incisi o punti messi a mano."), None),
    "kerf_test": (tr("Test del kerf"), tr(
        "Misura quanto è larga la striscia tolta dal taglio: un quadrato, quattro misure con il calibro, e il valore va "
        "nella «Compensazione kerf» del livello. Così i pezzi escono a misura e gli incastri entrano."), None),
    "pointer": (tr("Puntatore rosso (in prova)"), tr(
        "Per i laser con una croce rossa montata di fianco. Fai un segno con il laser, porta la croce sul segno: "
        "FreeLaserCut ricava di quanto è spostata. Poi «Porta il laser sulla croce rossa» mette il laser dove vedi la "
        "croce, anche in Stampa e taglia."), None),
    "laser_on_cross": (tr("Porta il laser sulla croce rossa"), tr(
        "Con il puntatore rosso misurato e la macchina ferma: la testa si sposta, a laser spento, e mette il laser dove "
        "adesso vedi la croce rossa. Se quel punto è fuori dal piano la testa resta dov'è."), None),
    "cross_here": (tr("Porta la croce rossa qui"), tr(
        "Tasto destro sul piano, con la macchina connessa e il puntatore rosso misurato: la croce rossa va nel punto dove "
        "hai fatto clic, per controllare con gli occhi se il pezzo è al posto giusto."), None),
    "axis_calib": (tr("Calibra gli assi (in prova)"), tr(
        "Per quando un pezzo da 100 mm esce da 99 o da 101. Incidi quattro righe su un cartoncino, misura la distanza "
        "fra le righe di ogni asse e FreeLaserCut corregge i passi per millimetro della scheda ($100 e $101): prima fa "
        "una copia delle impostazioni, poi scrive, rilegge e rifà l'homing. Se la correzione è più piccola di quanto "
        "puoi misurare non cambia niente; «Rimetti i valori di prima» torna indietro."), None),
    "taratura": (tr("Tara il materiale (in prova)"), tr(
        "Trova la potenza giusta del livello sul tuo pezzo. Vale per l'incisione: il livello deve essere in Riempimento "
        "o Immagine (si cambia nel pannello Livelli, «Impostazioni rapide» → Modalità). «In un colpo»: scegli il "
        "livello e il materiale, FreeLaserCut "
        "incide una piccola tessera (celle a potenze diverse, alla velocità e interlinea del livello) e la legge con la "
        "camera del piano calibrata prima e dopo ogni giro; due o tre giri, poi «Applica al livello». Serve l'homing; "
        "non spostare il pezzo e non aprire il coperchio fra le foto. Senza camera: «Con il telefono», «A occhio» o "
        "«Dalla tabella»."), None),
    "relief": (tr("Rilievo 3D su tavola (in prova)"), tr(
        "Scolpisce la tavola intera a strati, a testa ferma: da un'immagine in grigi (bianco o nero in alto) o da un "
        "modello .stl/.obj visto dall'alto. Prima del lavoro c'è il test di profondità obbligatorio: una piccola scala "
        "di gradini da misurare col calibro. Profondità al massimo 5 mm e sempre 2 mm sotto lo spessore della tavola."),
               None),
    "fav_bar": (tr("Personalizza la barra"), tr(
        "Aggiunge alla barra in alto, dopo i comandi di sempre, quelli che usi di più: a sinistra li cerchi, con "
        "«Aggiungi» o un doppio clic li metti nella barra, con «Su» e «Giù» scegli l'ordine. La scelta resta anche ai "
        "prossimi avvii. Se la finestra è stretta e non ci stanno, vanno in una riga loro sotto la barra («I tuoi "
        "comandi»). Si apre da Visualizza o con il tasto destro su una barra. Solo nell'interfaccia classica."),
                None),
    "cook": (tr("Free Laser Cook (in prova)"), tr(
        "Cuoce una fettina o una verdura con il laser, per gioco e con le dovute accortezze: il laser non è un "
        "fornello. Scegli la ricetta e la cottura; il programma calcola le passate a testa alzata (fuori fuoco, "
        "veloci e ripetute), la pausa per girare il cibo, le righe della griglia, la firma e, con il cibo su una "
        "tavoletta di legno massello, il giro che lo profuma di fumo. Le ricette si salvano, si esportano e si "
        "importano. Prima di accendere si spuntano le accortezze; quando è cotto lo dice il termometro a sonda."),
             None),
    # 0.23.6: stesso testo della finestra (già tradotto)
    "rilevatore": (tr("Rilevatore in testa: prova e taratura (in prova)"), tr(
        "Per chi ha montato il rilevatore sulla testa (scheda, luce, camera e laser a linea rossa). La finestra trova "
        "da sola la scheda e la camera, accende la linea rossa e mostra dove cade nella foto. La linea serve a "
        "misurare la distanza fra la lente e quello che c'è sotto: così FreeLaserCut dice se la testa è troppo alta o "
        "troppo bassa (fuoco) e quanto è spesso il materiale. Taratura in due passi, una volta per ogni altezza di "
        "montaggio: 1) testa alla distanza di lavoro, scrivi la distanza lente–piano e premi Zero; 2) appoggia sotto "
        "la linea uno spessore noto, scrivilo e premi il passo 2. La linea deve attraversare la foto da sinistra a "
        "destra: se è girata, ruota il laser a linea o la sua ghiera. Mentre la finestra è aperta le telecamere di "
        "FreeLaserCut restano chiuse. Non comanda l'incisore e non accende il suo laser."), None),
    "usb_recorder": (tr("Registratore USB dell'incisore (in prova)"), tr(
        "Registra che cosa passa sul cavo USB fra il PC e l'incisore, con i tempi, mentre lavora un programma "
        "qualsiasi. Per confrontare due programmi: registra lo stesso lavoro una volta con ognuno, con due nomi "
        "diversi. Se il lavoro lo manda un altro programma, prima scollega l'incisore da FreeLaserCut.\n\n"
        "Durante la registrazione Windows chiede il permesso una volta per ogni radice USB. Alla fine si tengono "
        "solo i pacchetti dell'incisore: quelli di tastiera, mouse e altri apparecchi vengono buttati subito e i "
        "file di lavoro cancellati."), None),
    "study_machine": (tr("Studia la macchina (in prova)"), tr(
        "Prove guidate su una K40 con la scheda M2 Nano o su un laser con la scheda Ruida, per insegnare a "
        "FreeLaserCut a usarle. Il laser non si accende mai: le prove leggono lo stato e la memoria della scheda e, "
        "solo se dai il consenso, spostano la testa di pochi centimetri a laser spento. Si fanno in qualsiasi ordine, "
        "anche solo alcune; ogni risultato si salva subito ed entra da solo in «Invia un rapporto all'assistenza». "
        "Nel rapporto ci sono solo dati della macchina; l'indirizzo di rete è nascosto."),
                      None),
    "makerhub_site": (tr("Strumenti MakerHub"), tr(
        "Apre nel browser il sito di MakerHub, un servizio esterno (maker-hub.it, serve un account), dove scegli uno "
        "dei loro strumenti per il laser: Dima Lab (dime per posizionare gli oggetti), Forma Lab (scatole, espositori, "
        "organizer), Hinge Lab (fasce flessibili attorno a una sagoma), Split Lab (progetti più grandi del piano, a "
        "incastro). Finito il disegno, sul sito premi «Manda a FreeLaserCut»: arriva qui sul piano di lavoro, senza "
        "scaricarlo; se i fogli sono più di uno, ognuno va su un piano di lavoro suo. FreeLaserCut non manda niente a "
        "MakerHub: apre la pagina e aspetta il disegno su questo computer."), None),
    "makerhub_receive": (tr("MakerHub – Ricevi qui i disegni"), tr(
        "Con la spunta FreeLaserCut aspetta i disegni mandati dal pulsante «Manda a FreeLaserCut» degli strumenti di "
        "MakerHub. Si accende da sola la prima volta che apri gli strumenti di MakerHub. Ascolta solo questo "
        "computer, mai la rete, e accetta disegni solo dal sito di MakerHub; il laser non parte mai da solo e ogni "
        "disegno arrivato si toglie con Ctrl+Z. Senza la spunta i disegni si scaricano dal sito e si portano qui "
        "con File → Importa."), None),
    "print_cut": (tr("Stampa e taglia"), tr(
        "Per tagliare attorno a qualcosa di già stampato, come adesivi ed etichette. FreeLaserCut mette due crocette "
        "accanto al disegno e salva il PDF da stampare al 100%. Poi fissi il foglio sul piano, porti la testa sul "
        "centro delle due crocette con le frecce o il joystick e il Puntino o la Lucciola (come nella scheda "
        "Movimento), e il disegno si sposta sopra il foglio vero, anche se è storto. Si stampa quello che sta sui "
        "livelli con l'uscita spenta; si taglia quello che ha l'uscita accesa. Mai su vinile o PVC."), None),
    "admin_code": (tr("Funzioni in prova"), tr("Sblocca con il codice amministratore le funzioni ancora in prova, "
                                               "oppure le nasconde di nuovo."), None),
    "autofocus": (tr("Asse Z e autofocus"), tr("Per le macchine con l'asse Z motorizzato. Con una sonda collegata "
                                               "all'ingresso «Probe» della scheda, l'autofocus fa scendere piano la "
                                               "testa a laser spento finché tocca il materiale e poi la porta alla "
                                               "distanza di fuoco. Qui si vede anche se la scheda sente la sonda."),
                  None),
    "serial_speed": (tr("Velocità della porta seriale"), tr("Di solito non serve: le schede GRBL usano 115200 baud e "
                                                             "«Riconosci la macchina» trova da solo la velocità giusta. "
                                                             "Qui la scegli o la scrivi a mano, la provi sulla porta "
                                                             "senza cambiare niente e la salvi nel profilo della macchina. "
                                                             "Si apre anche con il tasto destro su Connetti."), None),
    "learned": (tr("Materiali imparati"), tr("FreeLaserCut impara come risponde il tuo materiale dalle foto dei test "
                                             "(Leggi la foto del test → Impara questo materiale) e ogni foto lo affina. "
                                             "Poi prevede il risultato nell'anteprima realistica, ti dice che potenza "
                                             "serve per il tono che vuoi e corregge i toni delle foto in scala di grigi."),
                None),
    "scan_offset": (tr("Correzione della scansione avanti e indietro"), tr(
        "Incidendo avanti e indietro, le righe di andata e quelle di ritorno possono non finire nello stesso punto: bordi "
        "a pettine e scritte sfocate. Qui si incide una prova (righe = velocità, colonne = correzioni), si sceglie il "
        "rettangolo con i bordi più dritti e il valore si salva nel profilo della macchina."), None),
    "hours": (tr("Ore di lavoro e manutenzione"), tr(
        "Conta da solo le ore di lavoro del laser, macchina per macchina: il numero grande è il tempo a laser acceso "
        "(quello che consuma il laser e sporca la lente), diviso fra incisione (livelli in Riempimento e Immagine) e "
        "taglio (livelli in Linea); sotto c'è il tempo dei lavori, senza le pause. Con «Aggiungi…» crei un promemoria, "
        "per esempio «Pulizia della lente» ogni tot ore di incisione: quando è ora lo dice a fine lavoro e prima del "
        "lavoro successivo, mai durante, e non blocca mai l'avvio; «Fatto» fa ripartire il conto. In «Avanzate»: il "
        "parziale che puoi azzerare, le ore già fatte prima di FreeLaserCut, «Ho cambiato il laser» e l'esportazione "
        "in CSV. Il simulatore non conta."), None),
    "costs": (tr("Costi e preventivo del lavoro"), tr(
        "Dice quanto costa un lavoro e a che prezzo venderlo. Il tempo è quello dell'anteprima, con il laser acceso a "
        "parte; scrivi quantità, pezzi in un lavoro, materiale e prezzo, sfrido, preparazione, rifinitura ed extra: a "
        "destra compaiono il prezzo per pezzo, il totale dell'ordine, il guadagno e quanto pesa ogni voce. In «Più "
        "dettagli»: costo orario della macchina, watt alla presa e prezzo dell'energia (stima per eccesso), prezzo e "
        "ore di vita della sorgente laser, IVA, arrotondamento, valuta e i prezzi per 1, 5, 10, 25 e 50 pezzi. Le pause "
        "di raffreddamento contano nel tempo della macchina. Il preventivo si salva nel progetto (chi riceve il file lo "
        "vede); costi della macchina e prezzi dei materiali restano solo su questo computer, mai nei rapporti né nei "
        "profili esportati. IVA e prezzi li decide chi vende: è solo una stima."),
        # 0.23.17 (proposta E): i campi che il programma riempie da solo
        [(tr("auto, stimato"), tr("pezzi in un lavoro contati dal disegno (i contorni chiusi da tagliare, senza fori "
                                  "e scritte), watt alla presa stimati per i laser a diodo: scrivici sopra per "
                                  "metterli a mano")),
         (tr("↺"), tr("riporta il campo al valore calcolato dal programma")),
         (tr("Mostra i pezzi"), tr("accende per qualche secondo sul piano i contorni contati: controlli con "
                                   "un'occhiata")),
         (tr("Monetina"), tr("in basso a sinistra apre questa finestra"))]),
    "cool": (tr("Pause di raffreddamento"), tr(
        "Nei lavori lunghi la macchina si ferma ogni tanto (di serie ogni 30 minuti di lavoro per 10 minuti) per far "
        "raffreddare il laser, poi riprende dallo stesso punto, da sola o quando premi «Riprendi adesso». Si ferma solo "
        "fra un tratto e l'altro, mai a metà di una riga incisa; se al lavoro mancano meno di 2 minuti la pausa si "
        "salta. A scelta: spegnere l'aria durante la pausa (alla ripresa torna come la vuole il G-code) e portare la "
        "testa da parte. Se durante la pausa mandi un comando alla macchina, la ripresa diventa manuale. Le regolazioni "
        "sono della macchina; quando sono accese lo dice una riga sopra i comandi del lavoro. Valgono per i lavori "
        "mandati da FreeLaserCut, non per il G-code salvato su file o su scheda SD."), None),
    "fire_guard": (tr("Guardia fiamme"), tr(
        "Spenta di partenza. Se la attivi, durante il lavoro FreeLaserCut guarda la camera scelta nel pannello Camera: "
        "se vede una fiamma per circa un secondo ferma il lavoro, spegne il laser, suona e salva una foto. "
        "È un aiuto in più: non lasciare mai la macchina accesa da sola."), None),
    "board_backup": (tr("Copie delle impostazioni della scheda"), tr(
        "FreeLaserCut salva da solo i parametri della scheda ($$) quando si collega e prima di cambiarne uno. Da qui "
        "si vede l'elenco delle copie, se ne fa una a mano, si confronta una copia con la scheda e si ripristinano "
        "solo i valori diversi."), None),
    "help_beginner": (tr("Livello di aiuto: principiante"), tr(
        "Sotto ogni icona delle barre compare un nome corto e piccolo (Apri, Salva, Rettangolo…), accanto ai segni del "
        "piano una scritta («testa del laser», punto di partenza); passando sui segni compare la spiegazione. Le tre "
        "voci Principiante, Normale ed Esperto si escludono: ne è attiva sempre una."), None),
    "help_normal": (tr("Livello di aiuto: normale"), tr(
        "Solo icone, senza nomi. Passando con il mouse sui segni del piano compare la spiegazione e restano i "
        "suggerimenti come «Fai l'homing». È il livello di partenza."), None),
    "help_expert": (tr("Livello di aiuto: esperto"), tr(
        "Per chi conosce già il programma: niente nomi, scritte e spiegazioni dei segni, niente suggerimenti. Gli "
        "avvisi di sicurezza (puntino oltre il 5%, guardia fiamme, conferme prima di avviare) restano sempre."), None),
    "setup_wizard": (tr("Configurazione guidata della macchina"), tr(
        "Poche domande: il modello del laser, l'angolo in cui sta lo 0 della macchina e, con il laser collegato, la "
        "prova delle frecce. Da qui FreeLaserCut ricava il verso degli assi, così la testa e il lavoro compaiono nel "
        "punto giusto del piano. Compare al primo avvio e si può rifare quando vuoi. L'angolo che indichi vale più di "
        "una prova delle frecce fatta prima: gli assi lo seguono e la prova, rifatta, lo conferma. Un passo chiede anche "
        "come vuoi vedere il piano: di norma non ruotato; ruotato di 90° a sinistra o a destra solo se la macchina ha un "
        "lato molto più lungo dell'altro e vuoi disegnare con il lato lungo in orizzontale. Cambia solo come si vede: "
        "assi, punto zero e file dei progetti restano quelli della macchina. Un altro passo riguarda l'aria (air "
        "assist): con il laser collegato, due prove di due secondi a laser spento fanno capire con quale comando la "
        "scheda la accende, senza doverlo sapere; chi non ha l'aria va avanti e basta."), None),
    "wifi_wizard": (tr("Collegamento Wi-Fi del laser"), tr(
        "Procedura guidata per usare il laser senza cavo. Serve una scheda con il Wi-Fi integrato (ESP32: Makerbase "
        "MKS DLC32, Longer, Sculpfun, Atomstack…). Con il cavo USB (oppure senza cavo, se il laser acceso mostra una "
        "sua rete propria) scegli la rete di casa, la stessa del PC e a 2,4 GHz, e scrivi la password: FreeLaserCut "
        "la manda alla scheda, trova l'indirizzo del laser, lo prova e lo salva. La password non viene salvata e non "
        "compare nei registri. Conviene poi prenotare l'indirizzo nel router. Se la scheda torna a 192.168.4.1 non è "
        "entrata nella rete: rete a 5 GHz, password sbagliata o con caratteri particolari, oppure solo WPA3. Le "
        "schede con lo schermo touch si impostano dallo schermo."), None),
    "profile_export": (tr("Esporta il profilo della macchina"), tr(
        "Salva il profilo attivo (area di lavoro, velocità, potenza, assi, correzione della scansione) in un file "
        ".flcprofile, da condividere con chi ha la stessa macchina. Le prove fatte sulla tua macchina (assi provati, "
        "coordinate dopo l'homing) non vengono esportate."), None),
    "profile_import": (tr("Importa un profilo macchina"), tr(
        "Apre un profilo .flcprofile condiviso da un altro utente, oppure il profilo .lbdev che il produttore della "
        "macchina mette sulla microSD o sul sito (se ne leggono area, velocità della porta, potenza, origine e "
        "correzione della scansione; niente comandi). Ogni valore viene controllato e niente viene scritto nella "
        "scheda. Prima di incidere fai la prova delle frecce."), None),
    "youtube": (tr("Video tutorial su YouTube"), tr("Apre nel browser il canale YouTube di FreeLaserCut, con i video "
                                                   "tutorial."), None),
    "phone": (tr("Controllo dal telefono"), tr(
        "Spento di partenza. Se lo accendi, il telefono collegato allo stesso Wi-Fi apre una pagina (codice QR) con "
        "l'avanzamento del lavoro, la camera, Pausa e Stop, e può inviare la foto del test materiale. Dal telefono "
        "non si può avviare né riprendere un lavoro."), None),
    "k40_connect": (tr("Collega una K40 (scheda M2 Nano)"), tr(
        "Per le K40 con la scheda originale M2 Nano, collegate con il cavo USB: non serve cambiare la scheda. La K40 "
        "accesa e collegata compare da sola nell'elenco delle porte; questa voce la cerca subito e, se non la trova, "
        "dice che cosa controllare. Poi Connetti e Homing, come con gli altri laser. La potenza si regola dalla "
        "manopola della macchina: il programma accende e spegne il laser (la potenza dei livelli non conta), quindi "
        "le foto si incidono con un retino, non in scala di grigi. Il Puntino e la Lucciola non ci sono. Su Windows "
        "serve il driver della scheda (quello del programma originale oppure libusb-win32)."),
        None),
    "identify": (tr("Riconosci la macchina"), tr("Elenca le porte USB con il chip e il driver, interroga la scheda ($I, $$), "
                 "riconosce firmware, area di lavoro e buffer e prepara il profilo giusto. Da qui puoi anche installare "
                 "un driver USB che hai sul PC."), None),
    "help_mode": (tr("Che cos'è?"), tr("Attiva la guida: passa il mouse su un comando, un campo o un menu per leggerne la "
                  "descrizione e le opzioni. I clic non eseguono nulla. Esc o di nuovo \"?\" per uscire."), None),
    "shortcuts": (tr("Scorciatoie da tastiera"), tr("Elenco completo dei tasti rapidi."), None),
    "about": (tr("Informazioni"), tr("Versione di FreeLaserCut, autore e licenze."), None),
    "whats_new": (tr("Novità delle versioni"), tr(
        "L'elenco breve di che cosa è cambiato, versione per versione, dalla più recente: una riga per novità, con "
        "il nome di chi l'ha segnalata. Un clic sulla riga (o Invio) apre la spiegazione completa. «Cerca» trova "
        "una parola, una macchina o un nome in tutte le versioni; «Solo le principali» lascia le prime due voci di "
        "ogni versione e le correzioni di sicurezza. Le versioni uscite dopo l'ultima che avevi sono segnate "
        "«nuova per te»."), None),
    "thanks": (tr("Ringraziamenti"), tr("I nomi di chi ha aiutato FreeLaserCut a migliorare con prove, segnalazioni e "
               "consigli: gli stessi che compaiono sulla schermata di avvio. Ci entra chi aiuta in modo attivo e con "
               "regolarità, o con una donazione: quando mandi un rapporto all'assistenza puoi scrivere il nome da "
               "usare per un eventuale ringraziamento."), None),
    "avvertenze": (tr("Avvertenze e responsabilità"), tr("Le avvertenze di sicurezza e la limitazione di "
                   "responsabilità accettate al primo avvio, da rileggere quando vuoi. Tornano da accettare solo se il "
                   "testo cambia."), None),
    "updates": (tr("Cerca aggiornamenti…"), tr("Controlla su GitHub se c'è una versione più nuova di FreeLaserCut e, se vuoi, la scarica "
                "e la installa: FreeLaserCut si chiude e si riapre da solo."), None),
    "update_auto": (tr("Controlla gli aggiornamenti ogni giorno"), tr("All'avvio, al massimo una volta al giorno, FreeLaserCut chiede "
                    "a GitHub qual è l'ultima versione. Non invia dati tuoi e non scarica niente senza chiedere."), None),
    "update_preview": (tr("Ricevi anche le versioni in anteprima"), tr(
        "Le versioni in anteprima escono prima e più spesso delle stabili, per chi vuole provarle e segnalare i "
        "difetti. Senza questa spunta (è così di partenza) FreeLaserCut ti propone solo le versioni stabili. Si può "
        "togliere quando vuoi: resti con la versione che hai, fino alla prossima stabile."), None),
    "prefs": (tr("Preferenze"), tr(
        "Tutte le regolazioni che si fanno una volta, in una finestra sola con la ricerca: macchina (configurazione "
        "guidata, Wi-Fi, porta, assi, profili), lavoro, interfaccia (Banco o Classica, aspetto, lingua, unità, livello "
        "di aiuto) e aggiornamenti. Sono le stesse dei menu e dei pannelli: cambiando di qua cambia anche di là."), None),
    "palette": (tr("Cerca un comando"), tr(
        "Scrivi una parola (offset, testo, contorno, homing…) e FreeLaserCut trova il comando, in qualsiasi menu sia: "
        "Invio lo esegue. Senza scrivere niente, in cima ci sono i comandi che hai usato per ultimi. Nell'interfaccia "
        "classica è la casella con la lente nella barra in basso, accanto a «Griglia»: ci arrivi con un clic, con "
        "Ctrl+F o con F3; le proposte si aprono verso l'alto, la migliore in cima; le frecce scorrono, Esc chiude. Se "
        "la finestra è stretta resta solo la lente, che si allarga mentre scrivi."), None),
    "send_report": (tr("Invia un rapporto all'assistenza"), tr("Racconti cosa è successo e FreeLaserCut prepara il rapporto "
                    "con le informazioni tecniche (niente progetti né foto). Lo puoi vedere prima, salvarlo, mandarlo "
                    "con la mail già scritta oppure, se c'è il collegamento, con Invia. Parte solo con il tuo consenso."),
                    None),
    "request_laser": (tr("Chiedi di aggiungere il tuo laser"), tr(
        "Il tuo laser non è nell'elenco dei modelli? Scrivi marca e modello e, se li sai, potenza, area di lavoro e "
        "pagina del produttore: lo aggiungiamo in una delle prossime versioni. Se il laser è collegato puoi aggiungere "
        "quello che dice la sua scheda (versione del firmware e impostazioni), che è quello che ci aiuta di più. In "
        "basso leggi tutto quello che parte, prima di premere Manda: niente nome del computer, porte, rete, file o "
        "disegni. Lo stesso collegamento sta sotto l'elenco dei modelli, dovunque si sceglie il laser. Intanto il "
        "tuo laser lo usi lo stesso con «Altro laser GRBL (si legge dalla macchina)»."), None),
    "report": (tr("Crea rapporto per l'assistenza"), tr("Un file .zip con versione, sistema, profilo della macchina, registro errori "
               "e registro della comunicazione con la scheda, da allegare a una segnalazione. Niente progetti né dati personali."), None),
    "linux_info": (tr("FreeLaserCut per Linux: collaudo e segnalazioni"), tr("Spiega come funziona la versione per Linux: "
                   "stesso programma e stesse prove automatiche della versione per Windows, ma il collaudo con laser e "
                   "camera veri lo fa chi la usa, segnalando i problemi con Invia un rapporto all'assistenza."), None),
    "linux_desktop": (tr("Aggiungi al menu delle applicazioni"), tr("Mette FreeLaserCut nel menu delle applicazioni del tuo "
                      "desktop e gli fa aprire i progetti .flcut con il doppio clic. Solo per il tuo utente, senza "
                      "password; si può rifare se sposti il file AppImage."), None),
    "support": (tr("Sostieni FreeLaserCut"), tr("Mostra come contribuire allo sviluppo con una donazione volontaria "
                "tramite GitHub Sponsors o PayPal. Il programma resta completo e gratuito: la donazione non sblocca niente."), None),
    "claude": (tr("Collega a Claude"), tr("Accendi il collegamento e installa l'estensione per Claude: potrai chiedere in chat "
               "di disegnare, impostare livelli e preparare lavori. Di serie il collegamento è spento.") + " " + tr("Muovere la macchina è un permesso a parte."), None),
    # ------------------------------------------------------------------ strumenti
    "tool:select": (tr("Selezione (V)"), tr("Clic per scegliere una forma, trascina per selezionare un'area."),
                    [(tr("Da sinistra a destra"), tr("prende solo ciò che è tutto dentro")),
                     (tr("Da destra a sinistra"), tr("prende anche ciò che tocca")),
                     (tr("Maiusc / Ctrl"), "aggiunge / alterna"),
                     (tr("Doppio clic"), tr("su una foto apre «Prepara foto», su un testo lo fa modificare, su un'altra "
                                            "forma passa a «Modifica nodi»"))]),
    "tool:nodes": (tr("Modifica nodi (N)"), tr("Sposta nodi e maniglie delle curve. Si vedono i nodi di tutte le forme "
                   "selezionate; le maniglie compaiono quando il nodo selezionato è uno solo."),
                   [(tr("Ctrl+clic / Maiusc+clic"), tr("aggiunge o toglie un nodo dalla selezione")),
                    (tr("trascina sul vuoto"), tr("seleziona i nodi dentro il rettangolo")),
                    ("Ctrl+A", tr("tutti i nodi")), ("Esc", tr("toglie la selezione dei nodi (di nuovo: torna a Selezione)")),
                    ("D", tr("elimina i nodi selezionati")),
                    (tr("D su un tratto"), tr("toglie il tratto: in mezzo a una linea restano due linee separate")),
                    (tr("trascina un estremo su un altro estremo"), tr("unisce: chiude la linea, o fa una linea sola "
                                                                       "di due linee diverse")),
                    ("C / S", tr("angolo / morbido")), ("B", tr("spezza")),
                    ("L", tr("raddrizza")), ("M", tr("nodo nel punto medio")), ("A", tr("arrotonda lo spigolo (raccordo)")),
                    ("J", tr("unisce due estremi selezionati in un punto solo, a metà strada")),
                    (tr("Maiusc+J"), tr("collega due estremi selezionati con un tratto dritto")),
                    (tr("Ctrl+clic su un'altra forma"), tr("la aggiunge: si possono collegare due tracciati")),
                    (tr("Disponi → Allinea / Distribuisci"), tr("con dei nodi scelti, agiscono sui nodi")),
                    (tr("mouse sul pulsante Nodi"), tr("la barretta con tutti i comandi dei nodi; la puntina la tiene "
                                                       "aperta"))]),
    # 0.22.6 (rapporto 0573): i comandi dei nodi, anche nel menu del tasto destro dello strumento Nodi
    "node_break": (tr("Spezza qui"), tr("Strumento Nodi, clic destro su un nodo: un tracciato chiuso si apre lì, uno aperto "
                   "diventa due pezzi. Poi «Separa» li divide in oggetti. Da tastiera: B."), None),
    "node_delete": (tr("Elimina nodo"), tr("Toglie i nodi scelti; il tracciato passa dai nodi vicini. Da tastiera: D."), None),
    "node_corner": (tr("Nodo ad angolo"), tr("Il nodo diventa uno spigolo: le due maniglie si muovono ognuna per conto suo. "
                    "Da tastiera: C."), None),
    "node_smooth": (tr("Nodo morbido"), tr("Il nodo diventa una curva senza spigolo: le maniglie restano in linea. Da "
                    "tastiera: S."), None),
    "node_fillet": (tr("Raccorda l'angolo…"), tr("Arrotonda lo spigolo del nodo con il raggio che scrivi. Da tastiera: A."),
                    None),
    "node_symmetric": (tr("Maniglie simmetriche"), tr("Le due maniglie del nodo si mettono in linea e alla stessa lunghezza: "
                       "la curva passa dal nodo in modo uguale dalle due parti. Dalla barretta dei nodi o dal clic destro "
                       "sul nodo."), None),
    "node_nohandles": (tr("Togli le maniglie"), tr("Toglie le due maniglie del nodo: diventa uno spigolo vivo e i tratti "
                       "accanto partono dritti da lì. Per riaverle: «Nodo morbido». Dalla barretta dei nodi o dal clic "
                       "destro sul nodo."), None),
    "node_curve": (tr("Rendi curvo il tratto"), tr("Dà le maniglie a un tratto dritto, senza cambiarne la forma: poi lo "
                   "pieghi trascinando le maniglie o il tratto. Dalla barretta dei nodi (con i due nodi del tratto "
                   "selezionati) o dal clic destro sul tratto."), None),
    "node_insert": (tr("Inserisci un nodo qui"), tr("Strumento Nodi, clic destro su un tratto: aggiunge un nodo nel punto del "
                    "clic, senza cambiare la forma. Da tastiera: I."), None),
    "node_mid": (tr("Nodo a metà del tratto"), tr("Aggiunge un nodo a metà del tratto, senza cambiare la forma. Da tastiera: "
                 "M."), None),
    "node_straight": (tr("Raddrizza il tratto"), tr("Il tratto curvo diventa una retta fra i suoi due nodi. Da tastiera: L."),
                      None),
    "node_cut_seg": (tr("Togli il tratto"), tr("Toglie il tratto fra due nodi: un tracciato chiuso si apre lì, uno aperto "
                     "diventa due pezzi. Da tastiera: D su un tratto."), None),
    "node_join": (tr("Unisci nodi"), tr("Con lo strumento Nodi e due estremi di linee aperte selezionati: li fonde in un "
                  "punto solo a metà strada (tasto J). Se sono i due estremi della stessa linea, la chiude; se sono di due "
                  "forme, diventano una forma sola sul livello del primo nodo selezionato."), None),
    "node_connect": (tr("Collega nodi"), tr("Con lo strumento Nodi e due estremi di linee aperte selezionati: li collega "
                     "con un tratto dritto e li lascia dove sono (Maiusc+J). Due forme diverse diventano una sola, sul "
                     "livello del primo nodo selezionato."), None),
    "tool:trim": (tr("Forbici (X)"), tr("Toglie le eccedenze dove le linee si incrociano: passando sopra una linea si colora "
                  "di rosso il tratto fra i due incroci più vicini (o fino all'estremo), clic = lo togli. Le curve restano "
                  "curve. Una linea senza incroci si toglie tutta. Ogni clic si annulla con Ctrl+Z."),
                  [(tr("Maiusc"), tr("si ferma anche agli angoli")),
                   (tr("Ctrl+clic"), tr("il tratto non si toglie: passa sul livello attivo")), (tr("Gruppi"), tr("prima Disponi → Separa"))]),
    "tool:line": (tr("Linee e curve (L)"), tr("Ogni clic aggiunge un nodo; clic e trascina crea una curva. Clic sul primo "
                  "nodo per chiudere, tasto destro o Esc per finire. Tieni premuto Maiusc per una linea orizzontale, "
                  "verticale o a 45°: una guida tratteggiata mostra la direzione. I nodi si attaccano a nodi, angoli e "
                  "centri e, se non ce ne sono vicini, al bordo delle forme (anche ad angolo retto, «a squadra»); con "
                  "Maiusc la linea si ferma dove la guida incontra il bordo. Con Alt premuto non si attacca."), None),
    "tool:freehand": (tr("Mano libera (H)"), tr("Premi e trascina: il tratto segue il mouse (o la penna) e al rilascio "
                      "diventa un tracciato levigato sul livello corrente. Finisci sul punto di partenza per chiudere la "
                      "forma. Esc o tasto destro durante il tratto lo annullano. Doppio clic sull'icona: lo strumento "
                      "resta attivo per più tratti."), None),
    "tool:rect": (tr("Rettangolo (R)"), tr("Trascina per disegnare. Maiusc = quadrato, Ctrl = dal centro. Raggio degli angoli "
                  "nelle Proprietà."), None),
    "tool:ellipse": (tr("Ellisse e cerchio (E)"), tr("Maiusc = cerchio, Ctrl = dal centro."), None),
    "tool:polygon": (tr("Poligono (P)"), tr("Poligono regolare; il numero di lati si cambia nelle Proprietà."), None),
    "tool:star": (tr("Stella (S)"), tr("Punte, rapporto fra i raggi e curvatura nelle Proprietà."), None),
    "tool:special": (tr("Galleria forme (F)"), tr("22 forme parametriche: frecce, cuore, scudo, medaglia, ingranaggio, "
                     "targa, etichetta e altre, modificabili anche dopo."), None),
    "tool:text": (tr("Testo (T)"), tr("Clic sulla tela e scrivi. Font di Windows e font a linea singola, testo curvo e variabili."), None),
    "tool:measure": (tr("Misura (M)"), tr("Passa sopra una forma per leggerne le misure; passa sopra un lato per leggerne la lunghezza (il lato si "
                                                "colora, una curva o un cerchio danno la lunghezza lungo la curva). Trascina per "
                                                "misurare una distanza: i capi si attaccano a nodi, angoli e centri e, se non ce "
                                                "ne sono vicini, a un punto del bordo. Arrivando su un lato, la misura si attacca "
                                                "anche dove lo incontra ad angolo retto («a squadra»): è la distanza più corta. "
                                                "Con Alt premuto non si attacca."), None),
    "tool:quota": (tr("Quota (D)"), tr(
        "Il righello con il lucchetto. Clicca l'oggetto che resta fermo, poi quello che si sposta, e scrivi i millimetri: "
        "il secondo va a quella distanza e da lì segue il primo quando lo sposti o lo ingrandisci. Conta dove clicchi: "
        "un lato, un angolo o il centro; se clicchi in mezzo si misura lo spazio vuoto fra i due."),
                   [(tr("Doppio clic sulla quota"), tr("cambia la distanza")),
                    (tr("Tasto destro sulla quota"), tr("apri il lucchetto o togli la quota")),
                    (tr("Oggetto bloccato"), tr("resta fermo lui, in qualunque ordine clicchi"))]),
    "tool:position": (tr("Posiziona laser (Q)"), tr("Clic sulla tela: la testa va in quel punto. Serve l'homing."), None),
    "tools_menu": (tr("Strumenti"), tr("Raccoglie gli strumenti del menu Strumenti che non servono a disegnare a mano: "
                   "forma con misure esatte, codice QR o a barre, testo su tracciato, puzzle, scultura a strati, testo "
                   "variabile, preparazione delle foto, vettorizzazione. Un clic apre l'elenco."), None),
    "canvas": (tr("Tela"), tr("Il piano di lavoro in scala reale. Rotella = zoom verso il cursore, tasto centrale o barra "
               "spaziatrice + trascina = sposta la vista. Il comportamento del clic dipende dallo strumento attivo."), None),
    # ------------------------------------------------------------------ barra numerica
    "num:anchor": (tr("Punto di riferimento"), tr("Quale punto della selezione usano X, Y, la scala e la rotazione: "
                   "uno dei 4 angoli, il centro di un lato o il centro."), None),
    "num:x": (tr("X (mm)"), tr("Posizione orizzontale del punto di riferimento. Accetta calcoli e unità: 120/3, 2in, 5cm, +10.") + " " + tr("Con lo strumento Nodi, se hai scelto dei nodi, vale per loro."), None),
    "num:y": (tr("Y (mm)"), tr("Posizione verticale del punto di riferimento. Accetta calcoli e unità.") + " " + tr("Con lo strumento Nodi, se hai scelto dei nodi, vale per loro."), None),
    "num:w": (tr("Larghezza (mm)"), tr("Larghezza della selezione. Con il lucchetto chiuso anche l'altezza cambia in proporzione. "
              "Accetta calcoli: *2 raddoppia, /3 divide."), None),
    "num:h": (tr("Altezza (mm)"), tr("Altezza della selezione. Con il lucchetto chiuso anche la larghezza cambia in proporzione."), None),
    "num:lock": (tr("Blocca proporzioni"), tr("Chiuso: larghezza e altezza cambiano insieme. Aperto: si cambiano separatamente."), None),
    "num:scale": (tr("Scala (%)"), tr("Ingrandisce o riduce la selezione in proporzione, attorno al punto di riferimento: "
                  "150 = una volta e mezza, 50 = metà, +10% = un decimo in più. Dopo Invio torna a 100. Ctrl+A prima, per "
                  "scalare tutto il piano. Anche in L e A si può scrivere una percentuale (150%).") + " " + tr("Freccette: 1 % a clic (Maiusc: 10 %)"), None),
    "num:radius": (tr("Raggio degli angoli (mm)"), tr("Arrotonda gli angoli di rettangoli, poligoni e stelle selezionati, "
                   "in mm veri anche dopo averli ridimensionati. Un valore oltre il massimo diventa il massimo; 0 = "
                   "spigoli vivi. Con più forme vale per tutte. Lo stesso raggio è anche nel pannello Proprietà."),
                   [(tr("Valore negativo"), tr("solo per i rettangoli: l'angolo viene raccordato verso l'interno, come "
                                               "scavato da un quarto di cerchio (targhette, biglietti)"))]),
    "num:corners": (tr("Un raggio per ogni angolo"), tr("Apre i quattro angoli del rettangolo (↖ ↗ ↘ ↙): con «Ogni angolo "
                    "a parte» si arrotonda solo uno o alcuni, con raggi diversi (0 = spigolo vivo)."),
                    [(tr("Valore negativo"), tr("quell'angolo viene raccordato verso l'interno invece che arrotondato"))]),
    "num:rot": (tr("Rotazione (gradi)"), tr("Angolo della forma intorno al punto di riferimento. Positivo = antiorario."), None),
    "num:layer": (tr("Livello della selezione"), tr("Sposta le forme selezionate su un altro livello colore (e quindi su altre "
                  "impostazioni di taglio). Senza selezione sceglie il livello dei nuovi disegni."),
                  [("C00…C29", tr("livelli incisi, ognuno con le sue impostazioni")),
                   ("T1", "livello strumenti: guide e contorni mai incisi")]),
    "num:center": (tr("Centra sul piano"), tr("Porta la selezione al centro del piano di lavoro."), None),
    # ------------------------------------------------------------------ livelli
    "layers:table": (tr("Livelli"), tr("Un livello per ogni colore usato nel disegno, nell'ordine in cui vengono lavorati "
                     "(dall'alto in basso). Doppio clic su una cella per modificarla, tasto destro per il menu."),
                     [(tr("Livello"), tr("nome (doppio clic per rinominare)")),
                      (tr("Modalità"), "Linea, Riempimento, Riempimento offset, Immagine"),
                      ("mm/min", "velocità"), (tr("Pot. %"), "potenza massima"), ("×", "passate"),
                      (tr("Inc."), tr("se tolto il livello non viene inciso")), (tr("Vis."), tr("visibile sulla tela")),
                      (tr("Aria"), "air assist acceso")]),
    "layers:col:0": (tr("Nome del livello"), tr("Doppio clic per rinominare. Vuoto = nome automatico C00…C29."), None),
    "layers:col:1": (tr("Modalità"), tr("Come il laser lavora le forme del livello."), MODE_HELP),
    "layers:col:2": (tr("Velocità (mm/min)"), tr("Avanzamento della testa mentre il laser è acceso. 6000 mm/min = 100 mm/s."), None),
    "layers:col:3": (tr("Potenza massima (%)"), tr("Percentuale della potenza del laser. Con M4 (predefinito) si riduce da sola "
                     "in curva e in accelerazione."), None),
    "layers:col:4": (tr("Passate"), tr("Quante volte il livello viene ripetuto: per tagliare spessori maggiori."), None),
    "layers:col:5": (tr("Incidi"), tr("Spunta tolta = il livello resta nel progetto ma non viene inciso né mostrato in anteprima."), None),
    "layers:col:6": (tr("Visibile"), tr("Mostra o nasconde le forme del livello sulla tela. Non cambia cosa viene inciso."), None),
    "layers:col:7": (tr("Aria"), tr("Accende l'air assist durante questo livello (consigliato per i tagli)."), None),
    "layers:up": (tr("Sposta su"), tr("Il livello viene lavorato prima."), None),
    "layers:down": (tr("Sposta giù"), tr("Il livello viene lavorato dopo."), None),
    "layers:select": (tr("Seleziona le forme"), tr("Seleziona sulla tela tutte le forme del livello."), None),
    # 0.23.13 (Ale, 6/12): nel Banco il colore accanto al nome dello strato è un pulsante
    "banco:strato_colore": (tr("Colore dello strato"),
                            tr("Clic sul colore per sceglierne un altro. Con degli oggetti selezionati sposta solo quelli "
                               "sul livello di quel colore: se il colore non era ancora usato nasce uno strato nuovo, con "
                               "le sue impostazioni. Senza selezione cambia colore a tutto lo strato, che tiene velocità e "
                               "potenza; se il colore scelto è già usato i due strati si uniscono. T1 è il livello "
                               "strumenti, mai inciso. Annulla rimette tutto com'era."), None),
    "banco:strato_nuovo": (tr("Nuovo strato"),
                           tr("Scegli un colore: se hai degli oggetti selezionati passano su quello strato; se non hai "
                              "selezionato niente, i prossimi disegni nascono lì e lo strato compare subito nella colonna, "
                              "ancora vuoto, pronto da regolare."), None),
    "change_layer": (tr("Cambia livello (colore)"),
                     tr("Apre la scelta dei colori vicino al puntatore. Con degli oggetti selezionati li sposta sul livello "
                        "di quel colore; senza selezione sceglie il livello dei prossimi disegni. Nel Banco lo trovi anche "
                        "sul colore di ogni strato, nel pulsante del livello della barra della selezione e al centro del "
                        "menu del tasto destro."), None),
    "layers:settings": (tr("Tutte le impostazioni"), tr("Apre l'editor completo del livello: kerf, ponticelli, interlinea, "
                        "angolo, overscan, metodo immagine e altro."), None),
    "layers:sort": (tr("Tagli per ultimi"), tr("Ordina i livelli: prima incisioni e riempimenti, per ultime le linee di taglio, "
                    "così i pezzi non cadono prima di essere incisi."), None),
    # ------------------------------------------------------------------ impostazioni di taglio
    "cs:mode": (tr("Modalità"), tr("Come il laser lavora le forme del livello."), MODE_HELP),
    "cs:speed": (tr("Velocità"), tr("In mm/min (accanto vedi l'equivalente in mm/s). Più veloce = più chiaro."), None),
    "cs:power_max": (tr("Potenza massima"), tr("Percentuale della potenza del laser usata per le parti più scure o per il taglio."), None),
    "cs:power_min": (tr("Potenza minima"), tr("Nelle immagini in scala di grigi è la potenza dei bianchi; altrimenti di solito 0."), None),
    "cs:passes": (tr("Passate"), tr("Quante volte ripetere il livello."), None),
    "cs:interval": (tr("Interlinea"), tr("Distanza fra le righe di un riempimento o di un'immagine. Ideale: righe che si "
                    "toccano appena (circa lo spot del laser, 0,08–0,1 mm sul B1 40W)."), None),
    "cs:dither": (tr("Metodo immagine"), tr("Come i grigi della foto diventano punti incisi."), DITHER_HELP),
}


def lookup(key):
    """(titolo, descrizione, opzioni) oppure None."""
    return HELP.get(key) if key else None
