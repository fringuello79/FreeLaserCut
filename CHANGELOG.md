# Novità di FreeLaserCut

## 1.0.0 — 31/12/2026
- **★ Buon anno da FreeLaserCut: questa è la 1.0.** È la prima versione stabile: il programma esce dalla fase «Verso la 1.0» e da oggi il numero **1.0** si legge in grande nella schermata d'avvio, accanto al nome. Grazie a chi in questi mesi ha provato il programma, ha segnalato i problemi e ha sostenuto il progetto: la 1.0 è anche vostra. Mette al primo posto la sicurezza e le misure giuste, e resta gratuita.
- **★ Calibra gli assi: la macchina fa le misure giuste.** (richiesta di Costanzo, Stefano D.T. e Gabriele) Se un pezzo da 100 mm esce da 99 o da 101, non devi più scrivere comandi nella console. In *Laser → Configurazione della macchina → Calibra gli assi…* FreeLaserCut incide quattro righe su un cartoncino, tu scrivi le due distanze misurate con il calibro o con il righello e lui corregge la scheda: prima fa una copia delle impostazioni, poi scrive, rilegge e rifà l'homing. Se la differenza è più piccola di quanto puoi misurare non cambia niente, e «Rimetti i valori di prima» torna indietro. Fra una riga e l'altra la testa si sposta piano, perché un passo perso falserebbe la misura. Per le macchine con scheda GRBL. Se hai un dubbio chiedi a Lucio: «come si tarano gli assi».
- **★ Camera in testa: si corregge con l'ultimo lavoro.** Se nella vista della testa il disegno non cade esattamente sull'incisione, finito un lavoro lascia il pezzo dov'è e premi **«Affina con l'ultimo lavoro…»** nel riquadro «Calibrazione». La testa fotografa l'incisione da più punti a laser spento, confronta le foto con il disegno e propone la correzione: decidi tu con «Usa questa», e «Torna alla precedente» la annulla. Funziona con telecamere molto diverse fra loro; serve averla calibrata una volta.
- **Avvertenze e responsabilità, da leggere e accettare.** Al primo avvio FreeLaserCut mostra le avvertenze di sicurezza e la limitazione di responsabilità, da confermare con due caselle. Le vede una volta anche chi usa già il programma. Si rileggono quando vuoi da *Aiuto → Avvertenze e responsabilità*; su Windows le mostra anche l'installatore.
- **Sicurezza: occhiali giusti per il tuo laser, niente puntino con il raggio invisibile.** Gli avvisi indicano gli occhiali per la lunghezza d'onda della tua macchina (diodo blu, infrarosso o CO2) e non più un numero fisso. Con i laser a infrarossi e CO2, il cui raggio non si vede, Puntino, Lucciola e il filo di laser del Contorno restano spenti: per vedere dove andrà il lavoro usa il Contorno a laser spento. Per lo stesso motivo la calibrazione della telecamera dall'alto passa subito ai dischi incisi, anche con la K40, dove la potenza la decide la manopola.
- **Sicurezza: potenza costante, un avviso prima di partire.** Se un livello usa la «Potenza costante», la finestra «Avvio del lavoro» ricorda che, se il cavo o il Wi-Fi si staccano a metà lavoro, il laser può restare acceso fermo in un punto: resta vicino alla macchina.
- **Quota: il righello con il lucchetto.** Il pulsante del righello ora ne contiene due: **Misura** (M) e **Quota** (D). Con la Quota clicchi l'oggetto che resta fermo, poi quello che si sposta, e scrivi i millimetri: il secondo va a quella distanza e la mantiene quando sposti o ingrandisci il primo. Conta dove clicchi: un lato, un angolo o il centro. Doppio clic sulla quota per cambiarla, tasto destro per aprire il lucchetto o toglierla. Prende il posto di «Distanza esatta»; le distanze fisse dei progetti già salvati diventano quote.
- **Test del kerf: pezzi a misura e incastri che entrano.** In *Laser → Materiali → Test del kerf…* FreeLaserCut taglia un quadrato, tu scrivi quattro misure prese con il calibro e il valore va nella «Compensazione kerf» del livello. Il valore vale per quel progetto: la finestra spiega come averlo sempre.
- **Calibrazione della telecamera più prudente.** (rapporti di Evoluzione2) Durante le calibrazioni la testa si muove piano, al massimo a 3000 mm/min (si abbassa alla voce «Movimenti» della scheda Camera), e resta lontana dai bordi quanto scegli tu alla voce «Bordi». Se perde la posizione FreeLaserCut se ne accorge dopo pochi dischi, si ferma e te lo dice, invece di arrivare contro un finecorsa. Funziona anche con il piano ruotato, sui piani piccoli e con una zona vietata in mezzo.
- **Telecamere: la risoluzione si sceglie guardando le foto.** (rapporti di Costanzo e di un Falcon A1) Sotto la telecamera, «Vedi solo una parte del piano, o poco nitido? Cambia risoluzione…» prova le misure della telecamera, mostra le foto una accanto all'altra e consiglia la migliore. La ricerca automatica non passa più da sola a un'immagine che inquadra meno piano. Se cambi misura, la calibrazione di prima resta salvata e torna buona rimettendo la sua misura.
- **Sensore di fiamma: l'allarme viene spiegato.** (rapporti di Leandro) Sulle Longer con il sensore di fiamma, quando la scheda si ferma per quel sensore FreeLaserCut lo dice e indica che cosa controllare, cominciando dal fuoco.
- **Spostamenti più dolci sulle macchine nuove.** (segnalato da Evoluzione2 e Alberto) Una macchina aggiunta adesso parte con l'«Avvicinamento lento» acceso, e un avviso lo dice al primo avvio; le macchine già configurate non cambiano. Con «Avvicinamento lento» o «Spostamenti a vuoto più lenti» accesi vanno alla velocità scelta anche la ripresa, «Parti da qui», il ritorno dopo una pausa e quello a fine lavoro.
- **Il tempo che manca resta giusto dopo una ripresa.** (segnalato da Schivo) Sulle schede con una coda lunga il tempo andava a 0:00 con il lavoro ancora in corso.
- **Nesting automatico: si riprova senza ricominciare.** (richiesta di Michele V.) La finestra ricorda il rettangolo su misura e il centro, «Disegna il bordo del rettangolo sul piano» lo lascia sul disegno senza inciderlo, e «Disponi di nuovo» riparte dai pezzi originali senza chiudere la finestra.
- **«Riconosci la macchina» non cancella più le tue scelte.** Rifare il profilo tiene zone vietate, parcheggio, pause di raffreddamento e spostamenti scelti.
- **Nodi: dopo Annulla e Ripeti si continua subito.** (rapporto di Matteo C.) I nodi si ridisegnano, la scelta resta e le frecce funzionano senza dover cliccare di nuovo.
- **Sul Mac la ricerca dei comandi indica ⌘F.** (segnalato da rinosp) Nel Banco i testi dicevano Ctrl+F anche sul Mac.
- **Galleria: regole e segnalazioni.** Sul sito c'è la pagina con le regole della Galleria e con il modo per segnalare un lavoro.
- **Per i tester: studio della Ruida.** Con le funzioni in prova sbloccate, la lettura della memoria parte solo dopo una risposta sicura della scheda.
- **Correzioni minori di stabilità.**
- **Grazie** a sylunderwood.com e Nico B., ora nei ringraziamenti.

## 0.25.1 — 28/12/2026
- **★ Telecamere alla risoluzione piena.** (rapporti di Nicoletta) Alcune telecamere, fra cui la Sculpfun iCAM e quella dei Creality Falcon, venivano lette a 640 × 480 anche se danno di più. Ora FreeLaserCut prova i modi della telecamera e tiene il più grande, di solito 1920 × 1080: la vista del piano è più nitida e la calibrazione trova meglio i punti. Se la tua telecamera è già calibrata non cambia niente finché non rifai la calibrazione: a quel punto la finestra **«Immagine più nitida»** ti chiede se cercare una risoluzione più alta. Se poi non finisci la calibrazione, alla riapertura del programma torna quella di prima.
- **La telecamera che si ferma riparte da sola.** (rapporto di leone2805) Se una telecamera USB smette di mandare immagini, su Windows e Linux FreeLaserCut la chiude e la riapre da solo; nella vista della testa un avviso lo dice e c'è il pulsante **«Riapri la telecamera»**. Senza immagini la foto a mosaico non parte, e se si interrompono a metà la testa si ferma e un messaggio spiega che cosa fare.
- **Foto grandi: il programma non si blocca più.** Con le foto grandi la preparazione del lavoro dura in genere un quarto in meno, spesso di più, e intanto la finestra resta viva. L'incisione è identica a prima.
- **Forme doppie: un avviso prima di partire.** (rapporto di Salvatore) Se due forme identiche dello stesso livello stanno una sopra l'altra, il laser le incide due volte e a occhio non si vede. Ora, prima dell'avvio, FreeLaserCut dice quante sono; si tolgono con *Modifica → Elimina duplicati* (Alt+D).
- **Forbici: un tratto può passare su un altro livello.** (richiesta di un utente) Con lo strumento Forbici, **Ctrl+clic** non toglie il tratto fra due incroci: lo mette sul livello attivo. Scegli prima il livello, poi fai Ctrl+clic sul tratto.
- **Banco: la barra delle misure si sposta e si allarga.** (richiesta di rinosp) Trascina il bordo sinistro, o uno spazio vuoto della barra, per spostarla; trascina il bordo destro per allargarla. Posizione e larghezza si ricordano; un doppio clic sul bordo le rimette automatiche. I pulsanti di «Dal disegno al pezzo» non toccano più la barra di scorrimento.
- **Allarmi ed errori giusti anche su grblHAL e FluidNC.** Su queste schede alcuni numeri di allarme e di errore hanno un significato diverso dal GRBL normale: ora il messaggio spiega quello giusto e che cosa fare.
- **Collegamento con Claude: i piani si riordinano, il disegno resta fermo durante la domanda.** I comandi possono spostare un piano di lavoro prima o dopo un altro. Mentre sullo schermo è aperta la domanda del Contorno il disegno non si può cambiare dai comandi: quello che confermi è quello che vedi.
- **Laser nuovi: Sculpfun S6 Pro, NEJE Max 4 E80, Artilume T1, Laser Tree K1 Mini Plus.** Con i dati dei produttori: si scelgono dall'elenco delle macchine. In «Il tuo laser non c'è?», chi scrive Lihuiyu o M2 Nano trova subito dov'è il comando per collegare una K40.
- **Novità delle versioni anche in polacco.** I titoli dalla 0.23.14 in poi sono tradotti.
- **Lucio: risposte nuove.** Il segno della compensazione kerf, il laser che ripassa due volte, la vista della testa ferma, la risoluzione della telecamera e come togliere il programma dal computer.
- **Per i tester: camera della testa e puntatore rosso.** (richiesta di leone2805) Con le funzioni in prova sbloccate ci sono la correzione della camera della testa con l'ultimo lavoro e il puntatore rosso a croce.
- **Correzioni minori di stabilità.**
- **Grazie** a Nicoletta, ora nei ringraziamenti.

## 0.25.0 — 25/12/2026
- **Buon Natale da FreeLaserCut!** Questa versione esce il 25 dicembre: grazie a chi la prova, segnala i problemi e sostiene il progetto. Buone feste e buoni lavori!
- **★ Piani di lavoro: l'ordine si cambia trascinandoli.** (richiesta anche da Matteo C.) Se il progetto ha più piani, trascina una linguetta prima o dopo un'altra, come in uno schedario; oppure apri la **Vista d'insieme** (Ctrl+Maiusc+O) e trascina un piano nel posto che vuoi: gli altri si stringono e il contorno tratteggiato mostra dove andrà. Trascinando il vuoto si sposta la vista, un clic apre il piano come prima. L'ordine è lo stesso nei due posti, ogni piano porta con sé il suo nome e si torna indietro con Annulla. Anche dal tasto destro sulla linguetta: «Sposta il piano prima» e «Sposta il piano dopo».
- **Le frecce non si bloccano più.** (rapporto di MicheleM) Con clic veloci sulle frecce alcune schede smettevano di rispondere e la testa non si muoveva più. Ora la frenata parte una volta sola per ogni movimento, e solo dopo la risposta della scheda. Se la scheda resta comunque muta, sotto le frecce compare **«Sblocca»**: la riavvia senza muovere la testa.
- **Sicurezza: area del profilo più grande di quella della scheda.** (rapporti di Roberto C., Falcon A1) Se la scheda dichiara una corsa più corta dell'area del profilo, prima di Contorno, Avvio, ripresa, parcheggio e calibrazioni una finestra mostra le due misure: «Usa …» mette quella della scheda, «Tengo la mia area» lascia la tua e non lo richiede più. Finché non scegli, le frecce restano nell'area più piccola.
- **Sicurezza: riavvio della scheda riconosciuto su più macchine.** (rapporto di una Acmer S2 PRO) Alcune schede si presentano con un nome diverso da «Grbl», oppure vanno in errore e ripartono dopo uno Stop: prima il riavvio passava inosservato e il lavoro poteva risultare «completato». Ora il lavoro è segnato come interrotto e, prima di Contorno, Avvio e Riprendi, viene chiesto l'homing.
- **Coperchio aperto: il programma lo dice prima di partire.** (rapporto di Roberto C.) Sulle macchine chiuse che segnalano il coperchio o il cassetto aperto, Contorno e Avvio aspettano che lo chiudi invece di finire in un riavvio della scheda.
- **Lavoro fermato a metà: Riprendi o Da capo.** (rapporto di Deborah) Dopo uno Stop l'avviso con **«Riprendi»** compare subito in alto (se serve, prima l'homing). Se premi Avvia sullo stesso disegno, FreeLaserCut dice a che punto si era fermato e chiede se riprendere da lì o ricominciare da capo. La ripresa riparte dal tratto che la testa stava facendo, anche sulle schede che tengono molti movimenti in memoria, e la barra di avanzamento continua dal punto dello Stop. Il materiale non deve essersi mosso.
- **Errori dal cavo USB spiegati meglio.** (rapporto di Deborah) Se una riga giusta arriva rovinata alla scheda, il messaggio dice che il problema è il cavo e che cosa controllare.
- **Foto girate negli SVG.** (segnalato da Evoluzione2) Una foto ruotata, anche di 90°, si salva in SVG e si riapre nel verso giusto e senza deformarsi, anche se il file arriva da un altro programma. Gli SVG con una foto girata salvati con le versioni precedenti vanno salvati di nuovo dal progetto.
- **Galleria: le anteprime già viste non si riscaricano.** Riaprendo la Galleria le anteprime già viste compaiono subito, prese dal computer, e si scaricano solo quelle dei lavori nuovi. Occupano al massimo 30 MB e le più vecchie si tolgono da sole.
- **Foto vicine incise insieme.** (richiesta di Evoluzione2) Con più foto una accanto all'altra sullo stesso livello, apri le impostazioni del livello → *Immagine* → **Raggruppamento** e scegli **«Righe in comune»**: il laser le incide riga per riga in una passata sola, spento fra una e l'altra, con meno inversioni. «Automatico» sceglie il modo più veloce. Di serie resta una foto per volta, come prima.
- **Nodi: si spostano con le frecce e scrivendo X e Y.** (richiesta di Evoluzione2) Con lo strumento Nodi scegli uno o più nodi: le frecce li spostano di 1 mm (Maiusc 10, Ctrl 0,1) e le caselle X e Y della barra mostrano la loro posizione. Scrivendo un numero si muovono solo loro.
- **Macchine con un asse in positivo e l'altro in negativo.** (segnalato da bullestock) Alcune schede grblHAL contano X da 0 in su e Y da 0 in giù: FreeLaserCut lo riconosce al primo homing, e piano, frecce e lavori vanno al posto giusto.
- **Calibrazione della telecamera anche senza homing.** (segnalato da JP) Se la macchina non ha i finecorsa, la calibrazione non si ferma più: spiega come mettere la testa nello 0, mostra l'area che userà e fa un giro di prova piano, a laser spento.
- **Collegamento con Claude: muovere la macchina è un permesso a parte.** In *Aiuto → Collega a Claude (MCP)* c'è una seconda casella, spenta di serie. Quando è accesa, prima di ogni movimento compare una domanda sullo schermo. Pausa e Stop funzionano sempre; il lavoro lo avvii sempre tu.
- **Piccole migliorie nel disegno.** Freccette dell'1 % sulla casella della percentuale, che mostra di quanto hai ingrandito o ridotto finché l'oggetto resta selezionato; la linea con Maiusc si ferma sul nodo senza superarlo; il Test materiale si vede sul piano dove verrà inciso (richiesta di Roberto C.); le proprietà non escono più dal pannello (segnalato da Rino).
- **Laser nuovi: Acmer S2 Pro, AlgoLaser Pixi.** Acmer S2 Pro 36 W e 48 W, AlgoLaser Pixi da 3, 5 e 10 W, con i dati dei produttori: si scelgono dall'elenco delle macchine.
- **Lucio: risposte nuove.** Le frecce bloccate, l'area della scheda, il coperchio aperto, la ripresa dopo lo Stop e l'ordine dei piani.
- **Correzioni minori di stabilità.** Dopo lo Stop non parte più nessuna riga verso la scheda; dal telefono, una foto rifiutata dice sempre il motivo.

## 0.23.19 — 23/12/2026
- **★ Autocalibrazione della telecamera dall'alto.** Se hai una telecamera fissa che guarda il piano dall'alto, FreeLaserCut ora la tiene allineata da solo, con i lavori che fai. In *Laser → Telecamere → Autocalibrazione…* metti la spunta: a fine lavoro FreeLaserCut confronta l'incisione vista dalla camera con il disegno e, se non coincidono, la corregge da solo, **zona per zona**: un lavoro piccolo sistema la sua zona senza toccare quelle già precise, così a ogni lavoro la vista diventa più fedele. Se una zona già precisa risulta spostata di molto (telecamera o pezzo mossi) decidi tu con **«Usa questa»**. **«Torna alla calibrazione precedente»** rimette quella di prima e diventa **«Recupera la calibrazione successiva»** per tornare avanti; **«Scegli una calibrazione…»** elenca quelle salvate. Il disegno viene riconosciuto anche se la luce cambia, se il legno nella foto è bianchissimo, se un pezzo è rimasto fuori dal materiale o se la prima calibrazione era sbagliata di qualche centimetro; una barra in alto dice com'è andata. Serve una telecamera già calibrata una volta (*Laser → Telecamere → Calibrazione delle telecamere…*). Per il primo lavoro meglio più figure sparse sul piano; nei primi lavori meglio un materiale chiaro, su cui le incisioni si vedono bene. Puoi lasciarla **sempre accesa**: se è tutto a posto dice solo una riga in basso, e la finestra si apre quando c'è da decidere. **«Precisione e ultime misure…»** mostra quanto è precisa ogni zona del piano. Se cambi lo **spessore** del pezzo te ne accorgi subito: FreeLaserCut chiede quanto è alto e da lì in poi adatta la foto da solo.
- **FreeLaserCut parla russo.** (traduzione di Halantar-git) *Impostazioni → Lingua* → Русский. Lucio, per ora, risponde in inglese.
- **Collegamento con Claude spento finché non lo accendi tu.** In *Aiuto → Collega a Claude (MCP)* c'è la casella «Permetti a Claude di comandare FreeLaserCut da questo PC»: di serie è spenta e nessuna porta resta aperta. Chi usava già il collegamento trova una domanda, una volta sola.
- **Rotazione di un gruppo: l'angolo non si applica più due volte.** (rapporto di un utente) Dopo Invio, trascinando o uscendo dal campo l'angolo scritto non viene aggiunto di nuovo. Vale per tutti i campi numerici della barra in alto.
- **Dopo il Contorno il disegno torna dei suoi colori.** (rapporto di un utente) L'anteprima arancione accesa dal Contorno sparisce quando il giro finisce.
- **Durante una calibrazione delle telecamere i lavori non partono.** Avvio, Contorno, ripresa di un lavoro, «Parti da qui» e file G-code aspettano che la calibrazione finisca, e un messaggio in basso lo dice. Una calibrazione di precisione ora lascia da parte quella di prima, come gli altri modi.
- **Calibrazione del piano: avviso sulla webcam del portatile.** (rapporto di Nicoletta) Se la camera scelta sembra quella integrata del portatile e ce n'è un'altra, FreeLaserCut chiede quale usare.
- **Disegni con tanti testi e toni di grigio più svelti.** (rapporto di un utente) Con un centinaio di nomi trasformati in tracciato e la potenza dal grigio, spostare o ruotare non blocca più il programma per 15–20 secondi.
- **La dima può stare su un altro piano di lavoro.** (segnalato da Daniel Z.) Con la spunta «Il punto vale per tutto il disegno» il punto dei 9 pallini si prende anche sulle forme degli altri piani: sposta la dima già tagliata su un piano a parte e il pezzo resta dove deve stare rispetto a lei.
- **Contorno e Avvio senza niente selezionato.** (segnalato da Daniel Z.) Con «Solo gli oggetti selezionati» spuntato e nessun oggetto selezionato, ora un messaggio lo dice invece di non fare niente.
- **Barra in basso più ordinata.** Velocità e potenza, posizione della testa e del lavoro, posizione del mouse stanno su due righe, ognuna con il suo nome: occupano poco più di metà dello spazio e si leggono intere anche sulle finestre strette. I messaggi lunghi non si tagliano più: vanno a capo e, se serve, scorrono.
- **«Sposta su un piano nuovo» dal tasto destro.** Clic destro su una figura: la porti su un piano di lavoro nuovo anche quando di piani ce n'è uno solo.
- **Icona dei costi con il simbolo della valuta.** In basso a sinistra e nel menu c'è il simbolo della valuta scelta nella finestra dei costi (€ di serie).
- **Livelli a riempimento più svelti.** (rapporto di Evoluzione2) Cambiare velocità, potenza o passate non ricalcola più la zona riempita; si rifà solo quando cambia il disegno. Anche i disegni con molte forme sovrapposte e la potenza dal grigio sono più leggeri.
- **Test materiale: quante passate servono per tagliare.** (richiesta di Michele D.) In *Laser → Materiali → Test materiale…* la spunta «Prova più passate» dà a ogni riga un numero di passate diverso, per esempio da 1 a 10, con la potenza e la velocità che scegli tu. Con più colonne provi insieme anche più velocità.
- **Wi-Fi sulle schede MKS: rete salvata e modalità giusta.** (rapporto di un utente, Mecpow X5) Impostando la rete di casa FreeLaserCut mette la scheda in modalità «collegata a una rete», così al riavvio si collega da sola.
- **Catalogo: sei laser nuovi.** Atomstack Swift Mini 3,5 W, iKier K1 Pro 24 W, Acmer P1 S Pro 6 W, Two Trees TS2 20 W, Creality Falcon A1C (5 W / 10 W) e VEVOR A7 10 W, chiesti con «Il tuo laser non c'è?».
- **Lucio: risposte nuove.** L'Autocalibrazione, il collegamento con Claude, lo strumento Misura, come aprire un file che ti hanno mandato, la risoluzione della telecamera, la velocità in mm/s, il salvataggio del progetto e l'antivirus che segnala l'installatore.
- **Per i tester: prima calibrazione della telecamera dall'alto.** Con le funzioni in prova sbloccate, *Laser → Telecamere → Calibra la telecamera del piano…* raccoglie tutti i modi: da sola, con cinque clic, a mano (trascini la foto finché combacia con il piano) e di precisione.
- **Per i tester: Calibra gli assi.** Con le funzioni in prova sbloccate, in *Laser → Configurazione della macchina*: incide alcune righe, tu le misuri e FreeLaserCut corregge i passi per mm di X e Y; «Rimetti i valori di prima» torna indietro.
- **Correzioni minori di stabilità.**
- **Grazie** a Halantar-git, Brian T. e Aniello B., ora nei ringraziamenti.

## 0.23.18 — 17/12/2026
- **Sicurezza: dopo l'homing le frecce non portano la testa oltre i bordi.** (rapporto di Roberto C., Falcon A1) Con la testa vicina a un bordo, il passo della freccia si accorcia e la testa si ferma a mezzo millimetro dal bordo; se è già lì non parte niente e sotto le frecce lo dice. Vale per le frecce sullo schermo e sulla tastiera, per Stampa e taglia e per il telefono. Senza homing le frecce fanno come prima, perché non si sa dove sia la testa.
- **Sicurezza: dopo un riavvio da sola della scheda si rifà l'homing.** (rapporto di Roberto C.) Se la scheda si riavvia senza che tu l'abbia chiesto, con la partenza dalle coordinate della macchina Contorno e Avvio non partono finché non rifai l'homing: la finestra ha il pulsante «Homing». Dopo uno Stop si riparte come prima.
- **Il punto di partenza su tutto il disegno.** (segnalato da Daniel Z.) In *Laser → Posizionamento*, con la partenza dalla testa o dall'origine utente, la spunta «Il punto vale per tutto il disegno, anche i livelli spenti» prende il punto dei 9 pallini su tutto quello che vedi sul piano: spegnendo il livello di una dima già tagliata, la scritta resta al suo posto rispetto alla dima. Senza la spunta tutto come prima.
- **Libreria materiali: esporta e importa.** (richiesta di un utente) *Laser → Materiali → Esporta la libreria dei materiali…* salva le tue voci (e, se vuoi, i materiali imparati dalle foto) in un file .flcmateriali; *Importa una libreria di materiali…* le aggiunge su un altro computer o sostituisce la libreria. Le voci sbagliate si scartano e il programma dice quali; per quelle che hai già scegli se tenere le tue o quelle del file; prima di scrivere si salva da sola una copia della libreria di prima. I due comandi sono anche nella finestra «Libreria materiali».
- **Libreria materiali: la modalità distingue le voci.** (segnalato da Michele D.) Sullo stesso materiale e spessore puoi avere l'incisione a linea, a riempimento e a immagine: prima la seconda sostituiva la prima. Nell'elenco si distinguono con la modalità scritta accanto.
- **I miei siti.** (proposta di universalecinema-boop) *Strumenti → I miei siti → Aggiungi o modifica…*: i siti che usi per preparare i lavori (generatori di scatole, immagini, caratteri), solo indirizzi https://. Aprendo un sito dal menu, per qualche minuto FreeLaserCut guarda la cartella dei download: se scarichi un file che sa leggere, in alto compare «Importa». Niente entra da solo. L'elenco si esporta e si importa.
- **Contorno e Avvio più svelti.** (segnalato da Deborah) Se dopo il Contorno non hai cambiato niente, l'Avvio usa il lavoro già preparato invece di rifarlo. Si spegne in *Preferenze → Lavoro*.
- **Barretta dei comandi dei nodi.** Passando sul pulsante Nodi compare una barretta con tutti i comandi; con la puntina resta aperta. Comandi nuovi: «Togli le maniglie», «Maniglie simmetriche», «Rendi curvo il tratto» e «Seleziona tutti i nodi»; quelli dei tratti valgono per ogni tratto con i due nodi selezionati. «Nodo ad angolo» su un nodo morbido ora funziona.
- **FreeLaserCut parla polacco.** *Impostazioni → Lingua* → Polski. Traduzione di pawliklk-cmyk.
- **Dove si trova la testa, nei lavori di prova.** (rapporto di Roberto C.) Test materiale, Correzione della scansione, Rilievo e Cucina hanno il pulsante che mette nella finestra la posizione attuale della testa. I lavori di prova finiscono al parcheggio della macchina (o vicino a casa, a 10 mm dai bordi) e non più nell'angolo davanti a sinistra.
- **A fine lavoro la testa va al parcheggio.** (rapporto di Roberto C.) Nel pannello Laser e in *Preferenze → Lavoro*: a fine lavoro la testa va dove l'hai scelto in *Macchina → Dopo l'homing*. Con il rotativo e sul galvo non si muove.
- **Il comando Contorno fa come il pulsante.** (rapporto di Matteo C.) Dal menu, con la scorciatoia o dalla barra personalizzata, il Contorno usa il puntino laser se nel menu del pulsante Contorno è spuntato «Il pulsante Contorno usa sempre il puntino» (spuntato di serie), come il pulsante; prima era sempre a laser spento. Sulla K40 resta sempre a laser spento.
- **«Separa» spiega quando serve «Scomponi».** (segnalato da mdani76) Su un tracciato con un contorno e i pezzi dentro, il messaggio dice di usare *Scomponi* (Alt+B) invece di «Niente da separare».
- **Vettorizza immagine: la rotella non si blocca più.** (segnalato da Gregurio) Sui disegni con migliaia di contorni ingrandire costava fino a un secondo a scatto; ora pochi millesimi. Anche l'anteprima del lavoro disegna le linee sottili come il piano, più svelta sulle curve.
- **Camera piccola: si cerca un modo migliore.** (rapporto di Gino) Se una camera dà un'immagine sotto 320 × 240, FreeLaserCut prova gli altri modi della stessa camera prima di arrendersi.
- **Banco che non si apre: tre tentativi prima della Classica.** (rapporti di Salvatore) Se il Banco si chiude all'avvio, la volta dopo riparte senza la disposizione salvata, poi senza il secondo schermo, e solo dopo apre la Classica. La fascia in alto dice che cosa è successo.
- **Calibrazioni della camera più sicure.** La foto a mosaico, la partenza della calibrazione completa e il parcheggio restano dentro la zona sicura della macchina; se la testa tocca un finecorsa mentre incide un disco il messaggio lo spiega. Per i **Creality Falcon A1 e A1 Pro** la calibrazione dall'alto ricorda coperchio chiuso, cartone sotto, niente luci forti e l'area giusta del modello.
- **Il livello ricorda il materiale.** Applicato un materiale dalla libreria, il livello se lo ricorda e il preventivo lo propone con il prezzo già usato.
- **Collegamento: consiglio sugli spostamenti troppo veloci.** (rapporto di un utente) Se la scheda dichiara spostamenti a vuoto molto più veloci di quelli del modello, al collegamento un consiglio propone di rallentarli con un clic.
- **«Il tuo laser non c'è?» più attento.** Avvisa se nel modulo si copia la scritta di sicurezza dell'etichetta, riconosce i modelli dall'area letta dalla scheda e, se il laser forse c'è già, chiede prima di mandare.
- **K40 anche dal tasto destro.** «Collega una K40 (scheda M2 Nano)…» è anche nel tasto destro su «Connetti»: nel Banco si trova nell'Officina, linguetta Laser.
- **Catalogo: due laser nuovi.** LUNYEE 4040 (5,5 W / 10 W) e Genmitsu Kortek (2,5–10 W), chiesti con «Il tuo laser non c'è?».
- **Costi e Banco.** Con la finestra dei costi aperta in due finestre del programma non si perdono più i dati; nel Banco «finisce verso le…» conta anche la pausa di raffreddamento in corso.
- **Lucio: risposte nuove.** Esporta e importa dei materiali, «I miei siti», la calibrazione del piano con il puntino, il disegno che si sposta spegnendo un livello e la freccia che si ferma al bordo.
- **Correzioni minori di stabilità.**
- **Grazie** a Dario Paolo P., Gino, pawliklk-cmyk, Michele D. e Matteo C., ora nei ringraziamenti.

## 0.23.17 — 14/12/2026
- **Calibrazioni della camera: la testa non va più a sbattere ai bordi.** (segnalato da Stefano Modena) Se l'area di lavoro del profilo è più grande di quella del modello di oltre 5 mm, prima di ogni calibrazione che muove la testa una finestra mostra le due misure: «Usa …» mette l'area del modello e la scelta resta anche se la scheda continua a dichiararne una più grande; «Tengo la mia area» lascia la tua (macchina modificata) e non lo richiede più. Vale anche per «Allinea con la camera della testa». Se durante una calibrazione la testa tocca un finecorsa (allarme 1), il messaggio spiega la causa e porta alla scheda Macchina. Quando la scheda non dice la sua area, «Riconosci la macchina» propone quella del modello riconosciuto e non più quella del profilo aperto.
- **Verifica in Wi-Fi: una riga arrivata rovinata non blocca più il lavoro.** (rapporto di un utente) Se durante la verifica la scheda rifiuta una riga che le è arrivata rovinata, la verifica si rifà da sola una riga per volta: se passa, il lavoro parte (più lento, una riga per volta); se sbaglia ancora la stessa riga è un errore vero, come prima; se sbaglia righe diverse il collegamento non è affidabile e il lavoro non parte. Con il cavo USB non cambia niente.
- **Costi e preventivo: pezzi e consumi presi dal disegno.** (Ale) I pezzi in un lavoro si contano da soli dai contorni chiusi da tagliare, senza fori e scritte; per i laser a diodo i watt alla presa si stimano dalla potenza del laser. I campi automatici portano «auto» o «stimato»: scrivici sopra per metterli a mano, ↺ li riporta al valore calcolato. In alto la riga «Letto dal disegno» con i pezzi, la superficie occupata e quanta parte usano i pezzi; «Mostra i pezzi» li accende sul piano per qualche secondo. La finestra si apre anche dalla **monetina** in basso a sinistra.
- **Macro: esporta e importa.** (JP) Nella finestra delle macro, «Esporta…» le salva in un file .flcmacros e «Importa…» le aggiunge su un altro computer: si salvano quando premi OK, quelle sbagliate si scartano e il programma dice quali, i nomi doppi prendono (2), al massimo 12.
- **Vettorizza immagine: contorni molto più fedeli.** (Ale) Il contorno segue il bordo vero del disegno invece dei pixel: niente più scalini, gli spigoli restano a punta, i tratti sottili non spariscono e il tracciato non si incrocia più con sé stesso, con meno nodi di prima. Le regolazioni sono le stesse; con le stesse regolazioni il risultato è diverso (migliore) da quello delle versioni precedenti.
- **Doppio clic sulla foto: si apre «Prepara foto».** (Ale) Vale anche per le foto ritagliate con una forma. Testi e forme fanno come prima.
- **Strumento in serie più visibile.** Con due clic rapidi su uno strumento di disegno (rettangolo, ellisse, linee…) lo strumento resta attivo per disegnare più forme di fila: ora sul suo pulsante compare una linguetta verde. Esc o un altro strumento per finire.
- **Scultura 3D: fette staccate.** (JP) A strati c'è «Una fetta ogni … mm»: lasciala uguale allo spessore per le fette da incollare, come prima; mettila più grande per avere fette separate, per esempio le centine di un'ala ogni 50 mm da montare su un longherone. In «Verticale» scegli l'asse lungo cui affettare.
- **K40: avviso per le linee veloci.** (Luca) Sopra i 50 mm/s la scheda M2 Nano può non far partire la testa, che resta ferma con il laser acceso: prima dell'avvio un avviso consiglia di abbassare la velocità delle linee.
- **Banco: la finestra non esce più dallo schermo.** (rapporti da un portatile 1366 × 768) Il riquadro in alto con il nome della macchina, lo stato e la posizione della testa allargava la finestra a ogni spostamento. Ora la finestra resta della misura che scegli anche sugli schermi piccoli; quello che non ci sta finisce con «…» e lo leggi intero passandoci sopra con il mouse.
- **«Il tuo laser non c'è?» riconosce i modelli che ci sono già.** La riga «Forse c'è già» guarda marca e modello insieme e capisce anche la marca scritta nel modello, la potenza staccata («20 w») o il codice spezzato («tts 55»): ora ritrova tutti i modelli del catalogo.
- **Catalogo: sette laser nuovi.** Elegoo Phecda 10W e 20W, AlgoLaser DIY KIT 5W e 10W, BlazeX M3, iKier K1 Pro Max 48W e Atomstack A12 Pro 12W, chiesti con «Il tuo laser non c'è?»; si scelgono dall'elenco dei modelli. ATEZR P20 Plus 20W: velocità massima portata a 24.500 mm/min, il valore letto sulla scheda di una macchina vera.
- **Linux: l'AppImage torna nella Release.** Nella 0.23.16 mancava per un guasto di rete durante la prova; ora la prova riprova da sola.
- **Schermata d'avvio natalizia** fino al 6 gennaio; dal 7 torna quella di sempre.
- **Lucio: sei risposte nuove.** Doppio clic sulla foto, fette staccate della Scultura 3D, K40 con le linee veloci, macro su un altro computer, costi presi dal disegno, calibrazione che va contro il finecorsa.
- **Correzioni minori di stabilità.**
- **Grazie** a Salvatore e Mauro Q., ora nei ringraziamenti.

## 0.23.16 — 11/12/2026
- **Sicurezza: la pausa prima di un livello non riparte più da sola.** Durante una pausa fra i livelli, un comando mandato alla macchina (Z su o giù, Imposta origine, console, macro) faceva ripartire il livello dopo senza che nessuno premesse Riprendi. Ora il comando parte subito e il lavoro resta fermo; alla ripresa, se la testa è stata spostata, torna dov'era a laser spento. Il difetto c'era dalla 0.20.2: se usi le pause fra i livelli, aggiorna.
- **Contorno: ora lo fermi quando vuoi.** (segnalato da Stefano Modena) Nella Classica lo Stop è attivo mentre la testa percorre il contorno; nel Banco il pulsante «Contorno» diventa «■ Ferma». A laser spento la testa frena e resta pronta, senza allarme; con il puntino acceso il programma aspetta che la testa abbia finito di frenare prima di dare lo Stop: la posizione resta giusta.
- **Pause di raffreddamento nei lavori lunghi.** (richiesta di un utente su YouTube) *Laser → Sicurezza → Pause di raffreddamento…* (anche in *Preferenze → Macchina*): scegli ogni quanti minuti di lavoro fermarsi e per quanto, di serie 30 e 10. La macchina si ferma solo fra un tratto e l'altro, spegne il laser e riprende dallo stesso punto, da sola o con «Riprendi adesso»; se mancano meno di 2 minuti alla fine la pausa si salta. A scelta spegne l'aria e porta la testa da parte. Durante la pausa c'è il conto alla rovescia, con un avviso sonoro negli ultimi 10 secondi; se intanto mandi un comando alla macchina, la ripresa diventa manuale. Il tempo che manca dice quante pause restano. Vale per i lavori mandati da FreeLaserCut, non per il G-code salvato su file o su scheda SD.
- **Costi e preventivo del lavoro.** (richiesta di universalecinema-boop) *Laser → Ore, costi e manutenzione → Costi e preventivo del lavoro…*: il tempo della macchina è quello dell'anteprima, con il tempo a laser acceso a parte. Scrivi quantità, pezzi in un lavoro, materiale e prezzo (al m² o al foglio), sfrido, preparazione, rifinitura ed extra: a destra compaiono il prezzo per pezzo, il totale dell'ordine, il guadagno e quanto pesa ogni voce. In «Più dettagli» metti il costo orario della macchina, i watt alla presa e il prezzo dell'energia, il prezzo e le ore di vita del tubo o del modulo, l'IVA e l'arrotondamento, e trovi i prezzi per 1, 5, 10, 25 e 50 pezzi. Il preventivo si salva nel progetto e, se vuoi, nelle note, si copia o si salva in CSV. I costi della macchina e i prezzi dei materiali restano solo sul tuo computer, mai nei rapporti né nei profili esportati.
- **Menu Laser più corto, con i sottomenu.** I comandi di ogni lavoro restano in vista; Materiali, Livelli, Sicurezza, Telecamere, «Ore, costi e manutenzione» e «Configurazione della macchina» sono sottomenu. Nomi, scorciatoie e funzioni dei comandi non cambiano.
- **Negativo dopo «Prepara foto»: lo sfondo tolto non si incide più.** (segnalato da Giuseppe) Con lo sfondo tolto in «Prepara foto» e il negativo acceso, la parte tolta veniva incisa tutta. Ora resta trasparente e non si incide mai. Sul bordo sfumato di una forma il tono resta lo stesso, ma con un retino a diffusione alcuni punti cadono in posti un po' diversi da prima: vale solo per le foto ripassate da «Prepara foto» con questa versione.
- **«Testo variabile» si apre anche con un QR variabile che ha la scritta sotto.** (rapporto di Stefano Modena) La finestra dava un errore e non si apriva.
- **Barra in alto: i tuoi comandi non spariscono più con la finestra stretta.** I comandi aggiunti con «Personalizza la barra» che non ci stanno vanno in una riga loro sotto la barra, «I tuoi comandi»; allargando la finestra tornano su.
- **Camera del piano: calibrazione spiegata meglio.** (rapporti di Nicoletta e Francesco) La calibrazione non parte con una camera che dà un'immagine nera o più piccola di 320 × 240, e il messaggio dice di sceglierne un'altra. Accanto a «✓ Calibrata» c'è quale parte del piano copre la foto e perché il resto è scuro.
- **Vettorizza immagine: zoom e solo una zona.** La rotella ingrandisce dove c'è il mouse e trascinando sposti la vista. Con «Solo una zona» trascini un rettangolo e si vettorizza solo quella parte, con più dettaglio; «Tutta l'immagine» torna alla foto intera.
- **Catalogo: sei laser nuovi.** TOOCAA L2 10W e 20W, Longer Ray5 MiniS 10W e 5,5W, Laservii M1s 12W e 24W, chiesti con «Il tuo laser non c'è?». Si scelgono dall'elenco dei modelli.
- **Il sito ha un indirizzo suo: www.freelasercut.it.** Il vecchio indirizzo porta lì.
- **Lucio: quattro risposte nuove.** Costi e preventivo, pause di raffreddamento, i comandi della barra su una riga sotto, vettorizzare solo una parte dell'immagine.
- **Correzioni minori di stabilità.**

## 0.23.15 — 10/12/2026
- **Ore di lavoro del laser e promemoria di manutenzione.** (richiesta di Costanzo) *Laser → Ore di lavoro e manutenzione…* conta da solo, macchina per macchina, le ore a laser acceso, divise fra incisione e taglio, e il tempo dei lavori senza le pause. Con «Aggiungi…» crei un promemoria con il nome e le ore che scegli tu, per esempio la pulizia della lente: quando è ora lo dice a fine lavoro e prima del lavoro successivo, mai durante, e non blocca mai l'avvio; «Fatto» fa ripartire il conto. In «Avanzate»: il parziale che puoi azzerare, le ore già fatte prima di FreeLaserCut, «Ho cambiato il laser…» e l'esportazione in CSV. Il conto parte da questa versione; il simulatore non conta.
- **Ripassa il contorno dopo il riempimento: ora per tutti.** (richiesta di MicheleM) Nelle impostazioni di un livello in Riempimento, «Ripassa il contorno dopo il riempimento»: finito il riempimento il laser ripassa il bordo delle stesse forme, con la sua velocità, la sua potenza e le sue passate. Serve per un bordo netto, o per incidere e tagliare una forma senza duplicarla su due livelli. Era fra le funzioni in prova.
- **Ripresa di un lavoro: il tempo che manca è giusto anche dopo un riavvio.** (rapporto di Thor) Riprendendo un lavoro dopo aver chiuso il programma o riavviato il computer, il tempo che manca poteva segnare più di cento ore. Ora alla ripresa la stima si ricalcola riga per riga, come in un lavoro appena avviato, e le ore di lavoro contano anche la parte ripresa.
- **Strumento Linea: guida con Maiusc e aggancio ai bordi delle forme.** (richieste di Jonny) Con Maiusc premuto la linea è orizzontale, verticale o a 45° e una guida tratteggiata mostra la direzione. I nodi si attaccano anche al bordo delle forme, pure ad angolo retto; con Maiusc la linea si ferma dove la guida incontra il bordo. Con Alt non si attacca.
- **Camera della testa: calibrazione sui piani piccoli.** (segnalato da leone2805) I movimenti che le calibrazioni e «Controlla» fanno da soli restano a distanza dai bordi del piano. La griglia della calibrazione completa si sposta, e se serve si restringe, per stare dentro il piano e sul cartone. La parte dell'immagine coperta dal modulo laser viene riconosciuta anche dai puntini che mancano in tutte le foto. «Controlla» dice quale delle sue due prove non torna, ognuna con il suo numero. Dopo l'aggiornamento conviene rifare una volta la calibrazione completa.
- **Collegamento con Claude: piani di lavoro e note del progetto.** Chi usa *Aiuto → Collega a Claude (MCP)…* può chiedere in chat di creare, scegliere, rinominare e duplicare i piani di lavoro, di disegnare su un piano preciso e di scrivere le note del progetto. Per eliminare un piano che ha delle forme serve la tua conferma. Chi ha già fatto il collegamento non deve rifarlo.
- **Catalogo: sei laser nuovi.** Artilume T1-P 7W (riconosciuta dalla scheda) e U1, Enjoywood CEL-E10 Pro 10W, Creality Falcon2 12W, AlgoLaser DIY KIT MK3 15W e Acmer K1, chiesti con «Il tuo laser non c'è?». Dove c'è solo la pagina del produttore, il modello si sceglie dall'elenco.
- **Lucio: quattro risposte nuove.** Come spostare il test materiali sul piano, riempimento e contorno sullo stesso livello, la linea dritta e quella che parte dal bordo di una forma, le ore di lavoro e i promemoria.
- **In prova: foto in scala di grigi più fluide sui laser a diodo.** (rapporto di Evoluzione2) Fra le funzioni in prova, una prova del buffer della scheda per le schede che non dichiarano il loro firmware.
- **Grazie** a Stefano C. e Jonny, ora nei ringraziamenti.

## 0.23.14 — 8/12/2026
- **Forbici: svelte anche sui disegni con migliaia di tratti.** (rapporto di Jonny) Su un disegno vettorizzato da una foto lo strumento *Forbici* fermava il programma per secondi a ogni movimento del mouse e a ogni clic. Ora risponde subito: su un disegno di 2.700 tratti il clic passa da 1,9 a 0,2 secondi e il movimento del mouse da 78 a 1,4 millesimi di secondo. Quello che taglia è identico a prima.
- **Testo su tracciato: spostarlo torna immediato.** Dalla 0.23.13 un testo su tracciato rifaceva il controllo delle lettere a ogni spostamento, e con i testi lunghi il trascinamento andava a scatti. Ora il controllo è 7 volte più svelto e si rifà solo quando cambiano il testo o la curva. La finestra *Testo su tracciato* avvisa delle lettere allontanate solo quando lo spostamento si vede.
- **Telecamera del piano: se smette di mandare immagini lo dice, e ⟳ la riapre.** Quando una telecamera USB smetteva di mandare immagini, sotto il piano restava l'ultima foto, «Scatta ora» non faceva niente e bisognava riavviare il programma. Ora il pannello Camera lo scrive e ⟳ riapre la telecamera; se non basta, il messaggio dice di staccare e riattaccare il cavo.
- **Scheda Laser: i nove punti di «Porta la testa qui» si vedono meglio.** (segnalato da MicheleVilla ed Evoluzione2) Il quadratino con cui scegli quale punto del disegno va sotto la testa (un angolo, il centro di un lato o il centro) è più grande e ha i bordi chiari: nel tema scuro quasi non si vedeva. Il punto sotto il mouse si illumina e un clic prende sempre il punto più vicino.
- **Rapporti all'assistenza: l'ultimo errore ha data e versione.** (rapporto di leone2805) Nel riassunto del rapporto, sotto l'ultimo errore del programma c'è scritto quando è successo e con quale versione: un errore vecchio non sembra più un difetto della versione appena installata.
- **Lucio: foto del piano ferma e oggetti dimenticati.** Due risposte nuove: che cosa fare se la foto del piano non si aggiorna, e come incidere gli oggetti dimenticati quando il lavoro è già partito.
- **In prova: ripassa il contorno dopo il riempimento.** (richiesta di MicheleM) Fra le funzioni in prova, nelle impostazioni di un livello di riempimento: il contorno si ripassa con la sua velocità, la sua potenza e le sue passate.

## 0.23.13 — 7/12/2026
- **Sicurezza: zone vietate, dopo un giro intorno a una zona il disegno non si sposta più.** Con due oggetti allineati (stessa X o stessa Y), dopo il giro intorno alla zona la testa restava, sull'asse che non cambiava, all'ultimo punto del giro: quello che seguiva veniva inciso spostato di qualche millimetro. Ora l'arrivo del giro si scrive sempre con tutti e due gli assi. Se usi le zone vietate, aggiorna.
- **Zone vietate: anteprima giusta anche con assi invertiti o piano ruotato.** Il giro intorno alla zona veniva disegnato specchiato, dentro la zona, oppure mancava. Il controllo alla partenza del lavoro era già giusto.
- **Collegamento: «Pronta» solo quando la scheda risponde davvero.** (rapporto da un iKier X5 Pro) Aperta la porta, finché la scheda non manda niente la macchina risulta «In attesa», e «Non risponde» insieme all'avviso; prima la finestra diceva «Pronta» e insieme «Laser non connesso». Il registro della comunicazione, che va nei rapporti, ora scrive anche il reset e il riavvio dalla porta USB che il programma prova da solo.
- **Testo su tracciato: le lettere non si toccano più.** Su una curva stretta o a uno spigolo le lettere si chiudevano una sull'altra. Ora quelle che si toccherebbero si allontanano lungo la curva del minimo indispensabile; dove non si toccavano non cambia niente. La finestra *Testo su tracciato* dice di quanto le ha allontanate, o che sulla curva chiusa il testo non ci sta.
- **Banco: i livelli a portata di mano.** (chiesto da due persone alle prime armi) Il livello della selezione è il primo pulsante della barra sotto di lei, sempre in vista. La stessa scelta dei colori si apre anche dal colore accanto al nome di ogni strato, da «+ Nuovo strato…» in fondo alla colonna Strati, dal centro del menu del tasto destro e da *Modifica → Cambia livello (colore)…*. Il titolo della finestrella dice a che cosa si applica: agli oggetti selezionati, a tutto lo strato (che tiene le sue impostazioni) o ai prossimi disegni. Uno strato nuovo creato senza selezione compare subito nella colonna, vuoto, e si può regolare prima di disegnare.
- **Banco: la freccetta delle misure ora allarga la barra.** Con la finestra stretta o l'Officina aperta, la «›» della barra delle misure non faceva niente e le caselle che non entravano restavano irraggiungibili. Ora la barra si allarga quanto serve a mostrare tutte le misure; «‹» la riduce.
- **Test materiali: scritte, note e cornice su misura.** (richieste di MicheleM) Nella finestra *Laser → Test materiale…*: «Altezza delle scritte» rimpicciolisce numeri, titolo e spazi (con quadrati piccoli il test occupa meno materiale; con 2,6 mm è come prima); «Note» incide una riga sotto il titolo; con la cornice si scelgono potenza, velocità e passate del taglio. Un titolo lungo non esce più dalla cornice.
- **Rapporti all'assistenza: le foto arrivano intere, solo se scegli di allegarle.** Le foto della camera salvate dal programma (guardia fiamme, calibrazioni) entrano solo spuntando la loro casella, e ora arrivano intatte. Con «Aggiungi foto…» puoi allegare fino a 3 foto tue, rimpicciolite e senza i dati della fotocamera. Il rapporto contiene l'elenco dei suoi file, per controllare che siano arrivati interi ([informativa sulla privacy](https://fringuello79.github.io/FreeLaserCut/privacy.html#rapporto)).
- **Calibrazione della camera del piano: niente più calibrazioni sbagliate di molto.** Con il metodo del puntino laser scelto a mano si teneva qualunque errore. Ora oltre 5 mm la calibrazione non si salva e il messaggio propone il bersaglio inciso; una già salvata con un errore così non compare più come «Calibrata» e il pannello chiede di rifarla.
- **Camera della testa: se la camera non si muove con la testa, il messaggio lo dice.** (rapporto da un Creality Falcon A1) Chi sceglieva come camera della testa quella del coperchio vedeva solo la calibrazione fallire. Ora il messaggio spiega che va scelta come «Telecamera del piano». In più una calibrazione che si ferma presto lascia le sue misure, utili all'assistenza.
- **La camera non ferma più la finestra mentre si apre.** Alcune camere impiegano 10–15 secondi ad aprirsi: intanto il programma restava fermo. Ora la finestra continua a ridisegnarsi e scrive «Apro la telecamera…».
- **Aggiornamenti: il messaggio dice perché non arrivano.** *Cerca aggiornamenti* riprova gli errori passeggeri e, se non riesce, distingue antivirus o data e ora sbagliate, indirizzo non trovato, tempo scaduto e collegamento rifiutato, ognuno con che cosa fare. L'esito dell'ultimo controllo entra nel rapporto all'assistenza.
- **Guardia fiamme: il messaggio dell'allarme si legge anche nel tema chiaro.** (rapporto di Francesco) Nel tema chiaro il testo dell'allarme restava rosa chiaro su fondo rosa e non si leggeva. Ora il contrasto è buono in tutti e due i temi.
- **Lucio: quale telecamera comprare e altre risposte nuove.** Lucio consiglia che telecamera prendere per vedere il piano, spiega come usare più livelli, le opzioni nuove del test materiali, la camera del coperchio e gli aggiornamenti che non arrivano.
- **Catalogo: ATEZR P20 Plus 20W.** Area di lavoro e punto del laser presi dal comunicato del produttore; la marca è riconosciuta se la scheda la dichiara.
- **Tradotte le ultime frasi rimaste in italiano.** La prima riga della finestra *Avvio del lavoro* (tempo, misure, righe) e i nomi dei materiali della resa realistica nell'*Anteprima…*.
- **Grazie** a MicheleM e Francesco B., ora nei ringraziamenti.

## 0.23.12 — 5/12/2026
- **Sicurezza: Stop e subito Avvia.** Dopo uno Stop la scheda si riavvia. Un lavoro avviato in quell'attimo poteva essere abbandonato a metà senza spegnere il laser. Ora il lavoro nuovo aspetta che la scheda sia pronta (al più due secondi) e un lavoro abbandonato per un riavvio finisce sempre con lo spegnimento del laser.
- **Novità delle versioni.** *Aiuto → Novità delle versioni*: che cosa è cambiato, versione per versione, con una riga per novità (un clic apre la spiegazione), la casella «Cerca» e «Solo le principali». Dopo un aggiornamento che salta più versioni una striscia in alto le propone; la voce c'è anche nella finestra Informazioni e in quella dell'aggiornamento.
- **Vedi quale livello sta incidendo.** (un'idea di Schivo) Durante il lavoro, nel pannello Livelli un piccolo laser arancione segna il livello in incisione e una spunta quelli già finiti; la barra di stato dice «In incisione: … · livello 2 di 3». Nel Banco si legge nella riga in alto del quadro.
- **Importa un progetto dentro un altro.** (chiesto da Francesco) *File → Importa…*, o il trascinamento sul piano, accetta anche i progetti `.flcut`: su un disegno già aperto le forme del file si aggiungono con i loro livelli e parametri, e un solo Annulla le toglie. Se un livello qui ha impostazioni diverse, le forme importate vanno su un livello libero con le loro. A progetto vuoto il file si apre come prima.
- **Calibrazioni con la telecamera: motori alimentati anche da fermi.** (rapporti di Jens) Su alcune macchine, mentre la testa aspetta ferma la foto, la scheda toglie corrente ai motori e cavi o tubo dell'aria la spostano: quello che si incide dopo finisce fuori posto. Se la tua scheda lo fa, nelle calibrazioni compare la casella «Tieni alimentati i motori durante la calibrazione», già spuntata: alla fine la scheda torna com'era, anche dopo uno Stop. «Riconosci la macchina» lo segnala con una riga.
- **La scheda Laser vede anche le macchine collegate dopo l'avvio.** (segnalato da Francesco) La tendina delle porte rilegge l'elenco ogni volta che la apri e quando chiudi «Riconosci la macchina».
- **Foto molto grandi: meno memoria e un avviso chiaro.** (rapporto di marcello) Preparare una foto molto più grande del piano poteva finire la memoria del computer con un errore che non diceva che cosa fare. Ora serve molta meno memoria e, se non basta lo stesso, un avviso dice quanti milioni di punti sono e come ridurli.
- **Livelli nascosti: quello che non si vede non si seleziona.** Rettangolo di selezione, «Seleziona tutto» e clic non prendono più le forme di un livello nascosto. Spostando una forma su un livello nascosto, il livello torna visibile.
- **A lavoro finito il piano si libera da solo.** (rapporto da un Creality Falcon A1) Anteprima e scia arancioni non restano più sopra l'incisione appena fatta. Dopo uno Stop restano, per mostrare fin dove è arrivato il lavoro.
- **«Linea centrale dei tratti» non blocca più il programma.** (segnalato da Stefano) In *Vettorizza immagine*, con disegni ricchi di tratti il calcolo poteva durare ore: ora bastano pochi secondi e il risultato è lo stesso.
- **File rovinati: il programma parte e dice che cosa è successo.** Impostazioni salvate rovinate non impediscono più l'avvio (c'è anche «Avvia con le impostazioni predefinite»); un profilo della macchina illeggibile è segnalato da un avviso invece di essere sostituito in silenzio; un salvataggio automatico rovinato dà una frase chiara e viene messo da parte; un progetto con un livello non valido si riapre.
- **Materiali: taglio del compensato di betulla.** Sei tagli da 4 a 20 mm, presi dalla tabella ufficiale di un produttore e adattati ai watt del tuo laser.
- **Lo Stop non è un pulsante di emergenza.** L'aiuto dello Stop e Lucio ricordano che lo Stop del programma non sostituisce il pulsante di emergenza della macchina.
- **Lucio per tutti.** L'assistente Lucio non è più fra le funzioni in prova, dice chiaramente di essere un assistente automatico e risponde anche sulle novità di questa versione.
- **Catalogo: Mecpow X5 22W e iKier X5 Pro 5W.** Una scheda da 410 × 380 mm che non dichiara la marca ora fa scegliere il modello invece di sceglierlo da sola.
- **Sicurezza: «Tara il materiale…» (in prova) dosa l'energia.** La prova non supera più l'energia adatta al laser, al materiale e allo spessore, propone la velocità giusta e scrive la durata vera.
- **Grazie** a Jens e Francesco, ora nei ringraziamenti.

## 0.23.11 — 2/12/2026
- **Google Drive per tutti.** *File → Apri da Google Drive…* e *Salva su Google Drive…* non sono più fra le funzioni in prova. La prima volta si apre il browser: scegli il tuo account e accetta. FreeLaserCut vede solo i file che ha salvato lui o che gli indichi tu, non il resto del Drive, e non passa da nessun server nostro ([informativa sulla privacy](https://fringuello79.github.io/FreeLaserCut/privacy.html#google-drive-it)).
- **Anteprima uguale al percorso vero, anche con le zone vietate.** La finestra *Anteprima…* (Alt+P) e il piano mostrano i giri intorno alle zone e i passaggi con la testa alzata che la testa farà davvero, con tempi e lunghezze rifatti. Cambiando una zona l'anteprima si aggiorna subito. Se con le zone di adesso il lavoro non partirebbe, l'anteprima lo scrive in rosso con il motivo.
- **Collegati al simulatore te ne accorgi** (rapporto da una Sculpfun S30). Lo stato dice «Pronta · simulatore: il laser vero non si muove», in arancione, e se al PC c'è un laser un avviso propone di collegarlo. La porta proposta all'avvio non è più il simulatore quando c'è una porta con un laser.
- **Testo su tracciato senza lettere deformate** (segnalato da Evoluzione2). Su una curva disegnata a mano le lettere tonde uscivano seghettate: ora ogni lettera si sposta e ruota tutta intera, con i suoi buchi e accenti. I progetti salvati si riaprono già corretti.
- **Misura che si attacca al bordo e a squadra.** Con lo strumento Misura e «Aggancia agli oggetti» (F9) acceso, il capo della misura si attacca anche a un punto qualsiasi del contorno («sul bordo») e, trascinando, al punto ad angolo retto con il lato («a squadra»): è la distanza più corta, per esempio lo spessore di una parete. Nodi, angoli e centri hanno sempre la precedenza; Alt lascia il punto libero.
- **Incastri: la fessura si allarga fino all'imbocco** (segnalato da Schivo). Con «Adatta gli incastri allo spessore» e «Cambia la larghezza delle fessure», nei pezzi con le pareti fatte di tanti punti o che finiscono su un arco la fessura restava stretta all'imbocco: ora è larga uguale dal fondo all'uscita, senza dentini.
- **Dove va la testa dopo l'homing** (chiesto da Roberto C.). Scheda Macchina → «Dopo l'homing»: uno dei quattro angoli, il centro, oppure la testa resta dov'è (vale per l'homing fatto con il pulsante). Utile con la camera sul coperchio: la testa non copre il piano. Per il Creality Falcon A1 10W il modello pronto mette «dietro a sinistra»; chi ha già il profilo lo sceglie qui.
- **Ortur R2** (rapporti di Jens). Riconosciuta dalla scheda. Nella calibrazione della camera le foto si fanno con la testa fuori dall'inquadratura e un disco di controllo finale scopre se durante l'incisione la macchina ha perso la posizione: in quel caso la calibrazione non si chiude e il messaggio dice di controllare le cinghie.
- **Lucio** risponde a molte domande in più (porta che non si vede, ruotare, recupero dopo una chiusura, allarmi, materiali da non incidere, bordi bruciati, fumo, Google Drive, testa dopo l'homing e altre), in italiano, inglese e tedesco. In italiano capisce anche chi gli scrive una parolaccia, e risponde a tono.
- **Rapporti più riservati.** Nome della rete Wi-Fi, indirizzi e password che alcune schede scrivono nelle loro informazioni non finiscono più nel rapporto per l'assistenza.
- **K40: foto e riempimenti di nuovo morbidi anche con «Spostamenti a vuoto più lenti»** (rapporti di Evoluzione2). Con quell'opzione accesa la K40 incideva foto e riempimenti senza frenare alle inversioni: colpi, passi persi e disegno spostato. Ora le righe vanno nel modo della scheda che frena da sola, e gli spostamenti fra un disegno e l'altro restano lenti come scelto.
- **Niente più forme che spariscono su un livello nascosto.** Se il livello su cui disegni, incolli o importi era nascosto, la forma nuova si vedeva solo finché era selezionata e poi spariva dal piano. Ora il livello torna visibile da solo e la barra di stato lo dice; con Annulla torna tutto com'era.
- **Doppio clic sui progetti più sicuro** (segnalato da un utente). Se nella cartella del progetto c'erano file di programmazione con certi nomi (per esempio `serial.py`), il doppio clic non apriva FreeLaserCut. Ora il programma parte comunque e non carica mai file estranei che stanno accanto al progetto. Con l'installatore si aprono con il doppio clic anche i vecchi progetti `.fbrn`.
- **Schermata d'avvio: un clic per andare avanti.** Quando il programma è pronto, un clic sulla schermata (oppure Esc o Invio) apre subito la finestra, senza aspettare la fine dell'animazione: lo ricorda la scritta «Clic per continuare» in basso a destra. Accanto al numero di versione compare «Verso la 1.0»: FreeLaserCut sta completando le funzioni principali prima della versione 1.0.
- **Catalogo:** Carverall K15 Pro 7 W / 12 W, Atomstack Maker A10 V2 e Maker A5 V2.
- Fra le funzioni in prova: «Tara il materiale…» nel menu Laser e un primo profilo per un incisore galvo.
- **Grazie** a Sergio P. e Mamdoh, ora nei ringraziamenti.

## 0.23.10 — 30/11/2026
- **Calibrazione della camera: potenza e velocità dei bersagli si scelgono prima** (chiesto da Mauro). Nella calibrazione delle telecamere, prima di incidere i bersagli, scegli potenza e velocità: si parte da valori bassi adatti ai watt del tuo laser e restano ricordati per la macchina. Con «Prova un disco qui» incidi un solo bersaglio di prova per controllare che si veda bene senza bruciare il materiale. Sotto il cartone metti qualcosa che si può segnare.
- **Coperchio aperto spiegato** (rapporto da un Atomstack Hurricane). Con il coperchio aperto la scheda dà un allarme che prima compariva come «Allarme sconosciuto»: ora il messaggio dice di chiudere il coperchio. La calibrazione e il disco di prova non partono con il coperchio aperto.
- **Zone vietate alla testa, l'anteprima mostra il percorso vero.** I giri intorno a una zona (viola, con le frecce) e i passaggi sopra con la testa alzata (azzurro a puntini) si vedono sul piano prima di partire, gli stessi che la testa farà davvero.
- **Zone vietate: si spostano con il mouse.** Con lo strumento Selezione una zona si trascina sul piano da dentro e si allarga o si stringe dalle maniglie agli angoli; «Annulla» la rimette com'era. Una forma del disegno sopra la zona resta tua: il clic è suo. Durante un lavoro le zone non si spostano.
- **Zone vietate: domande solo quando servono.** Con le zone attive l'homing chiede conferma (va dritto verso l'angolo e non le evita). Prima dell'homing le frecce chiedono una volta sola per collegamento; dopo l'homing la protezione è automatica, senza domande. Sulle macchine senza finecorsa si chiede a ogni collegamento se la testa è nello 0, con «Non chiedere più». Con il rotativo sul Y le zone si spengono (con un avviso); sulla Z restano attive per X e Y. Se un lavoro non parte per una zona del progetto, dal messaggio puoi spegnere quella zona (con conferma); le zone della macchina no. Un progetto fatto con un'altra macchina chiede se le sue zone valgono anche qui, e con la partenza dalla testa un avviso ricorda che le zone restano ferme sul piano.
- **Galleria più ordinata** (chiesto da Ale). Le caselle sono quadrate e tutte uguali, senza il bianco intorno; il titolo sta su una riga. Fermandoti con il mouse su una casella, o cliccandola, vedi l'anteprima intera con materiale e misure. In basso il cursore «Caselle» cambia la grandezza, ricordata la volta dopo. Chi condivide vede come sarà la sua casella, e le linee dell'anteprima sono più spesse.
- **Coperchio aperto durante il lavoro sul Creality Falcon A1** (prova di Roberto C.). Quando la macchina si mette in pausa da sola perché hai aperto il coperchio o il cassetto, un avviso spiega che cosa è successo e ha il pulsante «Riprendi»; il pulsante Pausa diventa subito «Riprendi», così basta un clic. Se riprendi dal pulsante della macchina, FreeLaserCut se ne accorge.
- **Lucchetto delle proporzioni** accanto a L e A un po' più grande e tutto verde quando è aperto: si vede subito se larghezza e altezza cambiano insieme.
- **Lucio** sa rispondere a chi vuole incidere solo una linea o una parte del disegno e a chi chiede come creare una macro (in italiano, inglese e tedesco).
- **Incolla un'immagine copiata nel browser** (chiesto da Valerio). Nel browser, tasto destro sull'immagine → «Copia immagine», poi in FreeLaserCut *Modifica → Incolla* (Ctrl+V): la foto arriva sul piano dove sta il mouse, con le stesse misure di un file scaricato. Allo stesso modo si incollano un disegno SVG copiato da un programma di disegno e i file copiati in una cartella. Le forme copiate dentro FreeLaserCut si incollano come prima.
- **Misura: la lunghezza di un lato passandoci sopra.** Con lo strumento Misura (M), passa con il mouse sopra un lato di una forma, per esempio il lato di una linguetta: il lato si colora e accanto compare la sua lunghezza. Su una curva è la lunghezza lungo la curva, su un cerchio la circonferenza. La misura trascinata resta com'era.
- **La rotella non cambia più i menu a scelta per sbaglio** (segnalato da Francesco). Scorrendo un pannello lungo, come la scheda Laser, la rotella sopra un menu a scelta (per esempio «Partenza») o sopra una casella con le frecce fa scorrere il pannello invece di cambiare la voce. Per cambiarla con la rotella prima ci clicchi sopra, come già per le caselle con i numeri.
- **Catalogo:** Ortur R2 Smart (10 W con 1,3 W infrarosso, e 20 W).

## 0.23.9 — 30/11/2026
- **Zone vietate alla testa.** *Impostazioni → Zone vietate alla testa…*: disegni sul piano le zone dove la testa non deve passare (un morsetto, una vite, il rotativo). A laser spento la testa gira intorno; se un tratto da incidere ci finisce dentro, il lavoro non parte e te lo dice. Vale per lavori, Contorno, frecce e «Vai a». Una zona può valere per la macchina (in ogni progetto) o solo per il progetto aperto.
- **Passare sopra una zona alzando la testa (asse Z).** Solo per le macchine con la Z motorizzata: su una zona con la spunta «La testa può passarci sopra alzandosi» la testa sale, passa e riscende, sempre a laser spento. Prima va fatta la prova dell'alzata nella stessa finestra: la testa sale di 1 mm, rispondi se è salita, poi di tutta l'alzata. Nel dubbio la testa non si alza e gira intorno. Se un lavoro si ferma con la testa alzata, nessun lavoro parte finché la Z non torna dov'era. Mai provata su una macchina vera: la prima volta a vuoto, con la mano sull'arresto.
- **Verifica prima di partire molto più veloce** (chiesto da Evoluzione2). La scheda controlla solo le righe che possono dare un errore diverso; il risultato è lo stesso. Una foto grande passa da minuti a pochi secondi, e le foto con più di 40 000 righe, che prima non venivano verificate, ora lo sono. Chi vuole la verifica di prima, riga per riga, spunta «Verifica completa, riga per riga (più lenta)» sotto «Verifica il G-code con la scheda prima di partire».
- **Avvicinamento lento al disegno** (chiesto da Evoluzione2). Nella scheda Laser, sotto «Spostamenti a vuoto più lenti»: all'avvio del lavoro e del Contorno la testa va fino all'inizio del disegno alla velocità scelta invece che alla velocità massima; dentro il lavoro gli spostamenti restano veloci. Spenta di serie, vale anche sulla K40.
- **Zoom più pronto durante il lavoro** (segnalato da Evoluzione2). Con un lavoro grande ogni scatto della rotella poteva fermare la finestra per uno o due secondi; ora è immediato. La scia della bruciatura sul piano è più sottile.
- **Lavoro fermo a metà senza allarmi** (rapporto da una Creality Falcon2). Se la scheda perde qualche risposta, FreeLaserCut controlla dalla posizione della testa che le righe siano state fatte e il lavoro prosegue, invece di restare fermo per sempre. Se la testa non è dove dovrebbe, nessun recupero: un messaggio dice di premere Stop e riprendere.
- **Oggetti «doppi» dopo il Contorno** (rapporti da Atomstack A5 Pro). Il «doppio» era l'anteprima arancione del lavoro, che con la partenza dalla posizione della testa sta dove il laser inciderà, non sul disegno. Ora ha il cartellino «qui verrà inciso» e sparisce appena sposti le forme.
- **Foto a mosaico della camera della testa più omogenea.** Le differenze di luce fra una foto e l'altra (bordi più scuri, esposizione e bianco che cambiano) vengono pareggiate: niente più riquadri. I dettagli e le differenze vere del materiale restano.
- **Calibrazione delle telecamere in una finestra sola.** *Impostazioni → Calibrazione delle telecamere…*: la camera della testa a sinistra, quella dall'alto a destra, i passi in fila.
- **SVG:** i fori delle figure con la regola «nonzero» non si riempiono più, i contorni con una sfumatura diventano fasce sfumate invece di riempire la figura di nero, e un grigio trasparente sopra un grigio pieno dà il grigio che si vede nel disegno. Un contorno sfumato troppo sottile per inciderlo come foto diventa una linea, con un avviso. (Evoluzione2)
- **Lucio parla anche tedesco (in prova).** Con il programma in tedesco il pulsante di Lucio c'è e risponde in tedesco, con i nomi dei comandi della traduzione di PeterZ.
- **Catalogo:** OMTech K40+ 40W CO2 e SWIITOL E18 PRO 18W (chiesti con «Il tuo laser non c'è?»).

## 0.23.8 — 29/11/2026
- **SVG con riempimenti sfumati.** Le figure con una sfumatura lineare o radiale (anche verso il trasparente) si importano come foto ritagliate sulla loro forma, su un livello Immagine in Scala di grigi con velocità e potenze del livello dei riempimenti: il laser cambia potenza punto per punto. Prima arrivavano come nero pieno. Lucio lo sa spiegare. (Evoluzione2)
- **Le foto lunghe non vanno più a scatti mentre il piano si ridisegna.** Durante un lavoro con molte righe il disegno del piano non rallenta più l'invio delle righe alla macchina: niente pause e niente segni sulla foto. Provato da Evoluzione2 su diodo e K40. (foto «Stella»)
- **Creality Falcon A1 10W:** il catalogo non mette più lo 0 dietro a sinistra (con l'homing la testa va davanti a sinistra; grazie a Roberto C. per la foto). Se avevi già scelto questo modello, rifai la configurazione guidata (*Impostazioni → Configurazione guidata della macchina…*): controlla l'angolo dello 0 e il verso delle frecce.
- **Google Drive (in prova, fra le funzioni in prova).** *File → Apri da Google Drive…* e *Salva su Google Drive…*: colleghi il tuo account dal browser e apri o salvi i progetti, i disegni e le foto direttamente sul tuo Drive, nella cartella «FreeLaserCut», in sue sottocartelle o in cartelle tue che colleghi una volta. Un progetto aperto dal Drive si aggiorna lì con *Salva* (Ctrl+S). FreeLaserCut vede solo i file che ha salvato lui o che gli indichi tu, non il resto del Drive, e non passa da nessun server nostro. Vedi l'[informativa sulla privacy](https://fringuello79.github.io/FreeLaserCut/privacy.html#google-drive-it).
- **Lucio parla anche inglese (in prova).** Con il programma in inglese (*Impostazioni → Lingua → English*) il pulsante di Lucio c'è e risponde in inglese: le stesse risposte dell'italiano, riscritte con i nomi che i comandi hanno in inglese, e *Show me* che apre il menu e indica il comando. Capisce sia la grafia britannica sia quella americana. Nelle altre lingue arriverà più avanti.
- **Lucio, «La mia macchina non è nell'elenco»:** la risposta ora indica *Aiuto → Chiedi di aggiungere il tuo laser…*.

## 0.23.7 — 29/11/2026
- **Lucio, l'assistente (in prova, per ora solo in italiano).** C'è dalla 0.23.6: in basso, accanto a «Cerca un comando», il pulsante con la sua faccia (o Ctrl+F1). Scrivi una domanda con parole tue («come metto il taglio per ultimo?», «perché non incide?»): Lucio cerca fra le risposte già scritte e controllate e con *Mostrami* apre il menu giusto e vola a indicarti il comando. Non usa Internet e non inventa; si spegne da *Impostazioni → Assistente Lucio*. In questa versione: con *Mostrami* esce dalla sua immagine nel pannello (che resta vuota finché è in giro) e alla fine ci ritorna; a chi chiede del cerchio indica lo strumento «Ellisse e cerchio» (prima rispondeva con la Serie circolare) e sa anche di ovali e linee; nel Banco *Mostrami* indica anche i pulsanti degli strumenti di disegno.
- **Un lavoro che esce dall'area di lavoro non si avvia, in tutte le lingue.** Prima il blocco funzionava solo con il programma in italiano.
- **Salvare non può più rovinare il progetto.** Se il salvataggio si interrompe (disco pieno, chiavetta tolta), sul disco resta il progetto di prima, intero. Lo stesso per la libreria dei materiali, la calibrazione della camera e il profilo della macchina.
- **Allarme durante un lavoro:** il lavoro si chiude subito e *Sblocca* e *Homing* funzionano senza dover premere Stop.
- **Ripresa di un lavoro interrotto e «Parti da qui» più precise**, anche con G-code scritto da altri programmi e ripartendo dalle prime righe.
- **Progetti con valori impossibili nei livelli** (intervallo zero, velocità zero…): si aprono con valori validi invece di bloccare il programma. Un disegno molto più grande del piano non tiene più fermo il programma.
- **Sculpfun S30 Ultra** (chiesta da Michele V.). Nell'elenco dei modelli ci sono le tre versioni da 11, 22 e 33 W: area vera 590 × 595 mm, aria assistita comandata dalla scheda, velocità e accelerazione di fabbrica della scheda. Quando la colleghi FreeLaserCut la riconosce dall'area di lavoro (la sua scheda non scrive la marca) e ti avvisa se la scheda dichiara 600 × 600 mm, più dell'area vera. Non ancora provata su una S30 Ultra vera: alla prima connessione fai la configurazione guidata.
- **«Il tuo laser non c'è? Chiedi di aggiungerlo…»** (idea di Michele V.). Sotto l'elenco dei modelli, dovunque si sceglie il laser, e in *Aiuto → Chiedi di aggiungere il tuo laser…*: scrivi marca e modello e la richiesta arriva al progetto. Se il laser è collegato puoi aggiungere quello che dice la sua scheda (versione del firmware e impostazioni), che è quello che serve di più per inserirlo bene. Prima di mandare leggi tutto quello che parte.
- **Sculpfun S30, S30 Pro e S30 Pro Max:** la velocità massima del modello pronto passa da 25.000 a 6000 mm/min, che è il limite con cui la scheda esce di fabbrica. Chi ha già il profilo non cambia niente: collegando la macchina la velocità si legge dalla scheda.
- **Rapporti e ringraziamenti:** nel rapporto per l'assistenza il campo si chiama ora «Nome per un eventuale ringraziamento» e dice con chiarezza chi entra nell'elenco: chi aiuta più volte, su qualsiasi canale, o con una donazione. Scrivere un nome non basta.
- Nuovo strumento per i collaudatori.

## 0.23.6 — 28/11/2026
- **Lucio, l'assistente (in prova, per ora solo in italiano).** In basso, accanto a «Cerca un comando», c'è un pulsante nuovo con la sua faccia: scrivi una domanda con parole tue («come metto il taglio per ultimo?», «perché non incide?») e Lucio cerca fra le risposte già scritte e controllate. Con *Mostrami* apre il menu giusto e vola a indicarti il comando; se non è sicuro ti propone due o tre risposte, se non la sa lo dice. Non usa Internet e non inventa. Una domanda rimasta senza risposta puoi mandarla, anonima e solo se vuoi, per insegnargliela nella versione dopo: prima vedi il testo esatto che parte. Si apre anche con Ctrl+F1 e si spegne da *Impostazioni → Assistente Lucio* (Acceso, Senza voli, Spento).
- **Allinea e Centra: la prima forma selezionata resta ferma** (chiesto da Schivo). Clic sulla forma di riferimento, Maiusc+clic sulle altre, poi *Disponi → Allinea*: la prima non si muove e le altre si allineano a lei. Una forma bloccata fa da riferimento comunque (prima, con una bloccata e una libera, non succedeva niente). Se le prendi tutte insieme con un riquadro si allineano all'ingombro della selezione, come sempre. Vale anche per *Stessa larghezza* e *Stessa altezza*: la misura la dà la prima forma selezionata (prima era l'ultima).
- **Tutte le passate su una forma, poi la successiva** (chiesto da Costanzo). Nelle impostazioni del livello, scheda Linea, c'è una spunta nuova: con più passate il laser finisce una forma prima di andare alla prossima, senza giri a vuoto, e si vede subito dalla prima forma se il taglio passa. I fori restano prima del loro contorno. Senza la spunta è come prima: un giro di tutte le forme per ogni passata.
- **Libreria materiali tradotta** (grazie a PeterZ). I nomi e le note dei materiali delle tabelle si vedono nella lingua del programma, tedesco compreso; prima erano sempre in italiano. Le voci salvate da te non cambiano.
- **Installazione nuova: nessuna telecamera di partenza.** Su un PC dove FreeLaserCut non è mai stato usato la webcam non si accende più all'avvio: chi ha una telecamera sul piano o sulla testa la sceglie nel pannello Camera con ⟳. Per chi lo usava già non cambia niente.
- **Prepara foto non cambia più le misure della foto** (segnalato da Evoluzione2, con un video). Se cambiavi solo contrasto, gamma o un'altra regolazione e premevi *Applica*, una foto stirata a mano o arrivata stirata da un SVG tornava alle proporzioni dei suoi pixel: più bassa di qualche millimetro, fuori dal suo contorno di taglio. Ora resta grande com'è e dov'è. Le misure cambiano solo se scrivi un'altra larghezza, cambi il ritaglio o la giri.
- **Wi-Fi guidato con la Longer Ray5 Mini** (segnalato da dBM). Questa scheda tiene accese insieme la sua rete e quella di casa: la procedura diceva «La scheda non ha provato a collegarsi» anche quando il collegamento era riuscito. Ora aspetta la risposta giusta, legge l'indirizzo vero e cerca il laser anche sulla porta 8847.
- **Rapporto di assistenza più completo.** Durante un lavoro FreeLaserCut annota i tempi dell'invio alla macchina (mai il contenuto del lavoro) e li mette nel rapporto: serve a capire i lavori che vanno a scatti o si fermano.
- Nuovo strumento di diagnosi per i collaudatori.

## 0.23.5 — 27/11/2026
- **Tedesco** (traduzione di PeterZ). *Impostazioni → Lingua → Deutsch*; tradotti anche i nomi corti sotto le icone.
- **Guida «?» in tutte le lingue.** Le schede che spiegano comandi e campi (Maiusc+F1) erano solo in italiano: ora sono tradotte in inglese, spagnolo, francese, portoghese e tedesco.
- **Note del progetto** (chiesto da Costanzo). In basso a destra del piano c'è la linguetta «Note»: un clic apre un foglietto per gli appunti sul progetto (materiale, impostazioni, per chi è), anche lunghi, con la barra di scorrimento; un altro clic o Esc lo richiude. Le note si salvano con il progetto, non vengono mai incise e non si pubblicano nella Galleria. Con del testo la linguetta mostra «Note ●» e, passandoci sopra, le prime righe.
- **Macro nella scheda Movimento** (idea di maurodani76). Con «Macro…» scrivi un nome e poche righe di G-code o di comandi GRBL: diventano un pulsante che le manda alla macchina, come la Console. Per esempio l'autofocus della propria macchina, l'aria o la testa al parcheggio. Le macro partono solo con la macchina ferma e pronta; se una macro accende il laser o cambia le impostazioni della scheda, FreeLaserCut chiede conferma ogni volta e, se il laser resterebbe acceso, aggiunge lo spegnimento alla fine. Non disponibili sulla K40.
- **Esporta DXF** (chiesto da Modesto). Nel menu File, sotto «Esporta SVG…», c'è «Esporta DXF…»: il disegno (o le forme selezionate) si salva in DXF, in millimetri e con le coordinate del piano, da aprire nei programmi CAD. Ogni livello diventa un layer con il suo nome e il suo colore; le curve restano curve. Le foto nel DXF non ci vanno: per quelle c'è l'SVG.
- **Foto ritagliata con una forma** (rapporto di Daniel Z.). Una foto già ritagliata, per esempio da «Prepara foto» con una forma, si ritaglia di nuovo con una forma diversa: seleziona la foto e la forma nuova e usa «Ritaglia la foto con la forma». Prima la foto restava com'era. In più «Ritaglia con la forma», con una foto e una forma sola, ritaglia la foto: prima non faceva niente.
- **Tempo rimanente più stabile** (segnalato da Deborah). Durante il lavoro il tempo che manca non salta più su e giù: ogni riga conta per il tempo che richiede, le pause non contano e il numero scende con regolarità. Vale nella finestra classica, nel Banco e sulla pagina del telefono.
- **Creality Falcon A1, configurazione guidata** (rapporto di Roberto C.). Dopo un riavvio della scheda la freccia verso il finecorsa resta bloccata; un allarme appena la testa parte dal bordo viene spiegato come finecorsa, non come asse invertito.
- **Creality Falcon A1 Pro riconosciuto dalla scheda** (rapporto di lucatambu). In Wi-Fi questa macchina (come A1C e T1) usa un sistema di Creality che FreeLaserCut non può comandare: il Wi-Fi guidato lo dice subito e indica il cavo USB, con cui funziona tutto, telecamera compresa.

## 0.23.4 — 26/11/2026
- **Livelli dei progetti nuovi** (chiesto da Richmond). *Laser → Usa questi livelli per i progetti nuovi* (anche con il tasto destro sulla tabella dei livelli): le impostazioni dei livelli di questo progetto diventano quelle di partenza di ogni progetto nuovo e di ogni file importato, anche dopo aver chiuso il programma. Esempio: blu = contorno, rosso = taglio, impostati una volta sola. I progetti già salvati tengono i loro livelli. *Laser → Livelli dei progetti nuovi come di fabbrica* torna ai valori di sempre.
- **K40 (M2 Nano): niente più scatto a ogni riga** (grazie a Evoluzione2 per le prove e le foto). Le righe incise in un verso solo (riempimenti e foto con Bidirezionale spento, file di prova degli impulsi) vanno ora in un solo lavoro nel modo raster della scheda, con i comandi che la scheda prevede per il raster in un verso: la testa non fa più il piccolo giro in X e in Y alla fine di ogni riga e le righe restano dritte anche a velocità alte. Per tornare a prima: variabile d'ambiente `FLC_K40_RASTER=0`. Per le prove, `FLC_K40_SENZA_GIRI=1` toglie il giro anche all'inizio e alla fine dei contorni.
- **Lucciola dal telefono:** in *Laser → Controllo dal telefono*, con «Permetti di accendere la Lucciola dal telefono» spuntato, sulla pagina del telefono compare il pulsante per accendere e spegnere la Lucciola, con la potenza scelta sul PC. La casella si spunta solo se sono permessi anche i movimenti e vale fino alla chiusura del programma. La prima volta in ogni sessione la Lucciola si accende dal PC, per leggere l'avviso. Accesa dal telefono, la testa si può muovere con le frecce e il joystick del telefono per vedere dove punta. Si spegne da sola dopo 5 minuti senza movimenti, se il telefono perde la rete o si chiude la pagina, con «■», quando parte un lavoro e in caso di allarme. Sulla K40 non c'è.

## 0.23.3 — 26/11/2026
- **K40, joystick:** movimento continuo finché il joystick è tenuto, arresto al rilascio; con un cambio di direzione oltre i 60° il movimento riparte. Velocità massima 50 mm/s. Per tornare al comportamento precedente: variabile d'ambiente `FLC_K40_JOY=0`. Segnalazione: Evoluzione2.
- **K40, fine lavoro:** la testa torna al punto di partenza quando l'opzione è attiva. Segnalazione: Evoluzione2.
- **K40, scala di grigi:** la foto si incide con il retino Stucki, con un avviso (prima il lavoro non partiva).
- **K40, prova degli impulsi:** `tools/k40/k40_prova_impulsi.py` crea un file di prova per misurare l'impulso più breve che il tubo riesce a seguire.
- **Scala in percentuale:** nella barra delle misure, subito dopo L e A, una casella **%**: scrivi per esempio 150 (una volta e mezza) o 50 (metà) e premi Invio. La selezione si scala in proporzione attorno al punto scelto nel quadratino a 9 punti, con un solo Annulla; poi la casella torna a 100. Per scalare tutto il piano, prima Ctrl+A. Anche nei campi L e A si può scrivere una percentuale (`150%`).
- **Rotativo:** nuova opzione «Inverti il senso di rotazione», per i motori montati al contrario. Agisce solo sull'asse del rotativo (lavoro, contorno, frecce, joystick, «Prova: un giro») e resta memorizzata.
- **Interno:** corretto un errore alla chiusura del processo dopo «Copia», visto nelle prove automatiche; più stabile il controllo automatico della calibrazione della camera.

## 0.23.2 — 25/11/2026
- **K40, foto e riempimenti:** incisi nel modo raster della scheda. A fine riga la testa non sbatte più e non ci sono più spostamenti a «L» fra righe di lunghezza diversa. Le righe a meno di 5 mm dai bordi laterali e le foto incise in un solo verso restano come prima. Segnalazione: Evoluzione2.
- **K40, velocità:** massimo 250 mm/s (prima 100); nel modo a linee al massimo 240 mm/s.
- **Verifica prima dell'avvio:** con le foto grandi la finestra non si blocca più. Segnalazione: Evoluzione2.

## 0.23.1 — 25/11/2026
- **«Adatta gli incastri allo spessore»:** funziona con i file di Boxes.py (angoli arrotondati, occhielli negli angoli interni) e con i pezzi disegnati a mano; cambia la profondità delle tacche e la lunghezza delle linguette. Segnalazione: Stefano Modena.
- **Punto di partenza:** il clic sui 9 pallini è immediato anche con una foto nel disegno. Segnalazione: Evoluzione2.
- **K40, scala di grigi:** il lavoro non parte; va scelto un retino o una soglia. Segnalazione: Evoluzione2.

## 0.23.0 — 25/11/2026
**Configurazione guidata: l'angolo dello 0 che scegli non si perde più** (rapporto di Roberto, Falcon A1). Nella prova delle frecce, dopo ogni freccia si risponde «Sì, è andata lì» o «No, è andata al contrario»: prima bastava premerla perché l'asse risultasse provato, anche senza guardare o se la scheda si fermava a metà. Se la scheda va in allarme o si riavvia durante lo spostamento, la freccia non vale. Se alla fine l'angolo scelto e la prova delle frecce non vanno d'accordo, il programma chiede quale è giusto (prima vinceva in silenzio la prova delle frecce e lo 0 tornava davanti a sinistra).

**Il pulsante Aria funziona anche durante il lavoro** (rapporto di Marcello, Sculpfun S9). Con un lavoro in corso o in pausa, spegnere l'aria dal pulsante la spegneva solo a fine lavoro. Ora si spegne e si riaccende subito, e il pulsante mostra l'aria come la vede la scheda (per esempio si spegne da solo dopo uno Stop). A macchina ferma non cambia niente.

**Per chi prova le funzioni in prova: distanze fisse.** Due oggetti possono restare a una distanza che non cambia mentre si spostano o si modificano: *Disponi → Distanza esatta…* con «Mantieni questa distanza», oppure lo strumento Misura da un angolo, un centro o un bordo di un oggetto a quello di un altro e poi «Fissa questa distanza». Sul piano compare la quota: doppio clic per cambiarla, tasto destro per spegnerla o toglierla. Le quote non si incidono. Per chi non usa le funzioni in prova non cambia niente.

**Interfaccia Banco: la scheda di uno strato non si allarga più** (segnalato da Rino). Togliendo la spunta «Incidi», la scritta «non inciso» allargava la scheda dello strato e faceva uscire dal bordo la modalità (LINEA), Velocità e Potenza. Ora «non inciso» compare sulla riga del nome, accanto a C01, e se i valori non stanno sulla riga sotto finiscono con «…»: passandoci sopra con il mouse si leggono per intero.

## 0.22.9 — 25/11/2026
**Free K40 laser software with native M2 Nano controller support. No hardware upgrade required.**

**K40 con la scheda originale M2 Nano.** FreeLaserCut ora guida le K40 con la loro scheda originale, attraverso il cavo USB: non serve cambiare la scheda. È per tutti, senza codici.
- Accesa e collegata, la K40 compare da sola nell'elenco delle porte; poi *Connetti* e *Homing*, come con gli altri laser. *Laser → Collega una K40 (scheda M2 Nano)…* la cerca subito e, se non la trova, dice che cosa controllare. Il profilo diventa «K40 (scheda M2 Nano)», 300 × 200 mm; per tornare a un altro laser c'è *Laser in uso*.
- Funzionano frecce, contorno (a laser spento, tutto di fila), lavori con pausa e stop, verifica.
- La potenza si regola dalla manopola della macchina: il programma accende e spegne il laser. Ogni livello da incidere accende il laser, qualunque potenza abbia (anche 0 %): per questo i campi della potenza dei livelli sono spenti. Le foto si incidono con un retino e non in scala di grigi, e il Puntino e la Lucciola non ci sono.
- La pausa ferma il lavoro nel primo punto in cui il laser è spento. Dopo uno Stop serve l'homing. A fine lavoro la testa resta dov'è.
- Su Windows serve il driver della scheda: quello del programma originale della macchina oppure libusb-win32.
- Provata su una K40 vera: le prime volte resta vicino alla macchina, pronto a premere Stop. Chi non ha una K40 non deve fare niente: per lui non cambia nulla.

**Atomstack Hurricane (CO2 da 55 W) nel catalogo** (chiesta da Ale): area 500 × 300 mm, 600 mm/s, cavo USB a 460800 baud già impostati, dalle fonti ufficiali Atomstack. Non è ancora stata provata su una macchina vera: con il laser collegato usa «Leggi dalla macchina» e fai la prova delle frecce prima di incidere.

**Schermata d'avvio più fluida.** I nomi incisi dal laser all'avvio non vanno più a scatti mentre si caricano le librerie più pesanti: ora si caricano a parte, e intanto la schermata si ridisegna di continuo.

**Apri un'altra finestra** (richiesta di Ale). *File → Apri un'altra finestra* apre un altro FreeLaserCut accanto a quello aperto, per lavorare su due progetti insieme; *File → Apri in un'altra finestra…* sceglie subito il progetto. Ogni finestra ha il suo salvataggio automatico; se una finestra si chiude male, al prossimo avvio il programma propone di riaprire il suo progetto. Le impostazioni sono in comune e il laser si collega a una finestra alla volta: la finestra nuova non si collega da sola.

**Ringraziamenti:** a Evoluzione2 (Francesco), co-sviluppatore: la K40 funziona grazie alle sue prove sulla macchina vera, una sera intera di misure, rapporti e pazienza.

## 0.22.8 — 24/11/2026
**Per chi prova le funzioni in prova:** altre correzioni alla K40 collegata con la scheda M2 Nano: i lavori ora arrivano interi alla scheda. La pausa ferma il lavoro dove il laser è spento. Per chi non usa le funzioni in prova non cambia niente.

## 0.22.7 — 24/11/2026
**Per chi prova le funzioni in prova:** correzioni alla K40 collegata con la scheda M2 Nano, dopo la prima prova sulla macchina vera: lavori, frecce, contorno e joystick. Con la K40, a fine lavoro la testa resta dov'è. Per chi non usa le funzioni in prova non cambia niente.

**Ringraziamenti:** a Evoluzione2, che ha provato la K40 per ore.

## 0.22.6 — 24/11/2026
**Nuova veste grafica.** Logo e icona nuovi nel programma, negli installatori e sul sito. La schermata di avvio ha i colori del logo nuovo e il motto nella lingua del programma; finita l'incisione, i nomi dei ringraziamenti scorrono piano, una riga verso destra e una verso sinistra. La schermata resta almeno 4 secondi. L'incisione dei nomi ora resta fluida anche mentre il programma si carica: prima, quando si costruiva la finestra, il raggio si fermava un attimo e poi saltava avanti.

**Rotativo sul motore della Z** (richiesta di Giuseppe). Per le macchine con l'interruttore che passa il motore del piano al rotativo: in *Laser → Rotativo* c'è *Collegato al posto di*: Y (come prima) o Z (solo se la Z è motorizzata). Con il rotativo sulla Z:
- si parte solo dalla *Posizione attuale della testa*; l'asse Y resta libero per centrare la testa sull'oggetto;
- prima di incidere serve *Prova: un giro*, a ogni collegamento: fa prima un passo piccolo e lento e chiede se si è mosso il rotativo; se si è mosso il piano ci si ferma (l'interruttore è ancora sul piano);
- se le impostazioni della scheda cambiano dopo la prova (i passi della Z, `$102`) il lavoro non parte e chiede di rifarla;
- a ogni partenza la finestra di avvio chiede se l'interruttore è su «Rotary»; prima dell'homing chiede conferma, perché il mandrino potrebbe girare;
- autofocus, frecce della Z e «Abbassa Z a ogni passata» sono spenti, e lo dicono; il contorno gira l'oggetto come farà il lavoro;
- spegnendolo, il programma ricorda di rimettere l'interruttore sul piano.
Con il rotativo sulla Y o spento il G-code è quello di prima.

**Strumento Nodi: comandi con il tasto destro.** Clic destro su un nodo: *Spezza qui*, *Elimina nodo*, *Nodo ad angolo*, *Nodo morbido*, *Raccorda l'angolo…*; su un tratto: *Inserisci un nodo qui*, *Nodo a metà del tratto*, *Raddrizza il tratto*, *Togli il tratto*. Nella Classica è il menu di sempre, con la lettera accanto a ogni voce; nel Banco è il menu radiale. Corretto un difetto: *Spezza* (B) su una forma chiusa veniva annullato subito («non taglia»). Ora due *Spezza* su due nodi dividono la forma in due pezzi, che *Separa* divide in oggetti.

**Correzioni dai rapporti:**
- **Verifica del G-code con le schede GrblHAL** (Ortur e simili): finita la verifica la scheda si riavvia per un paio di secondi; il programma partiva troppo presto, la credeva ancora in prova e il lavoro non partiva mai. Ora aspetta che sia ripartita.
- **Cambia la larghezza delle fessure**: ogni clic sulle frecce apriva un errore. Corretto.
- **Anteprima dei lavori molto grandi** (oltre 60.000 movimenti, dove l'anteprima diventa un'immagine): *Mostra trasferimenti* non si spegne più; di partenza è tolta e accanto c'è un avviso discreto, perché con lavori così grandi può rallentare.

**Per chi prova le funzioni in prova:** «Studia la macchina» legge tutte le impostazioni note delle schede Ruida; la K40 con la scheda M2 Nano si può collegare per le prove. Il programma la mostra solo con le funzioni in prova sbloccate.

**Ringraziamenti:** si aggiunge pier.

## 0.22.5 — 24/11/2026
**Test materiale con la tua forma o con un pezzo della tua foto** (richiesta di Stefano Modena). Nella finestra del test c'è la voce *Nei quadrati*:
- *Quadrati pieni*: come prima;
- *Forma selezionata sul piano*: in ogni quadrato la forma rimpicciolita, riempita o seguita;
- *Pezzo della foto selezionata*: in ogni quadrato lo stesso pezzo della foto, con risoluzione, retino e regolazioni del suo livello; cambiano solo potenza e velocità. Il pezzo si sceglie cliccando sulla miniatura, oppure con *Zona con più grigi* lo trova il programma: è il punto della foto dove si vede meglio quali valori rendono.

**Telefono: muovere la testa e pagina nuova.** La pagina del *Controllo dal telefono* ha un aspetto nuovo, sempre leggero, con i comandi in rilievo e una luce di stato. C'è la sezione *Muovi la testa*: frecce (un passo per tocco: 0,1, 1, 10 o 50 mm) e joystick (la testa si muove finché lo tieni).
- Di partenza è **spenta**: si accende sul PC, nella finestra *Controllo dal telefono*, con *Permetti di muovere la testa dal telefono*.
- Funziona solo con la macchina ferma e senza lavori, e con il laser spento: se sul PC è acceso il Puntino o la Lucciola, dal telefono la testa non si muove. Le frecce si fermano al bordo del piano.
- La testa si ferma da sola quando lasci il joystick, con ■, se chiudi la pagina e se il telefono perde la rete (in meno di un secondo).
- Dal telefono resta impossibile avviare o riprendere un lavoro.

**Mac Intel con macOS 13 Ventura** (contributo di istevenep). Da qui si può costruire un'edizione di FreeLaserCut per i Mac Intel con macOS 13, che non aprono la versione normale. Provando tutto con le sue librerie sono venuti fuori tre difetti, corretti:
- nell'interfaccia Classica alcuni menu sparivano;
- ogni tanto il programma si chiudeva da solo (guida «Che cos'è?», nesting manuale);
- **sui Mac Intel la linea centrale di *Vettorizza* restava vuota**, anche con la versione normale: ora funziona.

L'edizione per Ventura sarà pubblicata dopo la prova su un Mac vero. Per Windows, Linux e i Mac recenti non cambia niente.

**Per chi prova le funzioni in prova:** «Studia la macchina» per la K40 ora si collega anche con il driver libusb-win32 e ha un pulsante che fa tutte le prove in una volta e riassume i risultati. Il laser resta sempre spento.

**Ringraziamenti:** si aggiungono andreacanti e istevenep.

## 0.22.4 — 23/11/2026
**Grandezza dei caratteri.** Due cose, nate dalla stessa segnalazione («sul portatile le scritte sono molto piccole»):
- **Sul Mac le scritte erano più piccole che su Windows**, di un quarto: il Mac conta le grandezze dei caratteri in un altro modo e FreeLaserCut non ne teneva conto. Ora menu, pannelli e finestre hanno le scritte alte uguali su Mac, Windows e Linux. Chi usa il Mac le vedrà più grandi già al primo avvio, in tutte e due le interfacce.
- **Si può scegliere la grandezza**: *Impostazioni → Grandezza dei caratteri* (c'è anche nelle *Preferenze*, sezione Interfaccia): Piccoli (85%), Normali, Grandi (115%), Molto grandi (130%), Grandissimi (150%). Vale dal riavvio, che il programma propone subito. Con i caratteri più grandi qualche scritta può restare tagliata, soprattutto con «Grandissimi» su uno schermo piccolo: in quel caso si sceglie una misura in meno.

Su Windows e Linux, lasciando «Normali», non cambia niente. La correzione per il Mac è stata provata simulando il suo schermo, non su un Mac vero.

**Atomstack X30 Pro, S30 Pro e A30 Pro.** Ora sono fra i modelli pronti (33 W, 400 × 400 mm) e, collegando la macchina, FreeLaserCut li riconosce da solo: prima la chiamava «Laser GRBL 400×400», perché la scheda di questi modelli non scrive la marca. Il riconoscimento usa la versione del firmware e l'area di lavoro lette su due macchine vere; propone l'X30 Pro e lascia a portata X20 Pro e X40 Pro, che hanno la stessa area. Chi l'aveva già collegata la ritrova scegliendola nell'elenco dei modelli o rifacendo la configurazione guidata.

## 0.22.3 — 23/11/2026
**Immagini con lo sfondo trasparente.** Un PNG con lo sfondo trasparente (un logo, un disegno scontornato) sul piano si vedeva dentro un riquadro bianco, che copriva quello che c'era sotto e si prendeva con un clic in qualunque punto. Ora:
- sul piano si vede solo la parte piena dell'immagine; quello che c'è sotto resta visibile;
- un clic sulla parte trasparente prende quello che c'è sotto; l'immagine si prende cliccando sulla parte che si vede. Se è già selezionata si trascina da qualunque punto del suo riquadro, come prima;
- **la parte trasparente non si incide mai.** Prima, con *Negativo* acceso sul livello, lo sfondo trasparente diventava nero e si incideva a piena potenza; succedeva qualcosa di simile abbassando luminosità o contrasto. Ora le regolazioni cambiano solo la parte piena, e i bordi sfumati restano sfumati. Vale anche per l'anteprima dei punti in *Prepara foto* e per *Vettorizza*.

Le immagini senza parti trasparenti, e quelle trasparenti senza regolazioni, danno esattamente lo stesso lavoro di prima.

**DXF.** Provato su un file vero arrivato da un utente (scritto da un programma che ripete la tabella dei layer per ogni linea): dalla 0.22.2 il taglio rosso resta sul livello rosso come nell'SVG. Aggiunta una prova con un file fatto allo stesso modo.

**Per chi prova le funzioni in prova: «Studia la macchina».** Prove guidate per raccogliere i dati delle K40 con la scheda M2 Nano e dei laser con la scheda Ruida, che FreeLaserCut ancora non sa guidare. Il laser non si accende mai; nel rapporto all'assistenza finiscono solo dati della macchina. Per chi non usa le funzioni in prova non cambia niente.

## 0.22.2 — 22/11/2026
Correzioni e ritocchi arrivati in giornata da chi sta provando la 0.22, più due miglioramenti nell'importazione di DXF e SVG. (La 0.22.1 non è uscita.)

**Foto: niente più scatti nelle zone chiare.** Con alcune foto (per esempio con l'effetto *Matita*, che lascia molto bianco con tanti puntini sparsi) la testa andava a scatti: nei tratti bianchi lunghi più di 8 mm saltava veloce, ma con la rincorsa prima e dopo il salto veloce durava pochi millimetri, e con una rincorsa lunga tornava perfino indietro. Ora salta veloce solo se il salto resta lungo almeno 8 mm anche tolte le due rincorse; gli altri tratti bianchi li fa a laser spento alla velocità del livello. Le parti incise sono identiche a prima, il lavoro dura qualche punto percentuale in più. Vale anche per i riempimenti.

**Adatta gli incastri allo spessore.**
- Le frecce della **Tolleranza** vanno di 0,1 mm (prima di 1 mm).
- L'anteprima si ricalcola una volta sola, quando smetti di cliccare: da 3 a 5 mm non fa più il conto anche per il 4. Nel frattempo c'è scritto «Calcolo l'anteprima…».
- La misura del disegno è molte volte più veloce, con gli stessi risultati. Se all'apertura serve più di mezzo secondo compare una barra: «Misuro gli incastri del disegno…».

**Nome del progetto.** Un lavoro aperto dalla Galleria, svuotato del tutto e riempito importando un altro file teneva il titolo della scheda della Galleria. Ora un progetto svuotato del tutto prende sempre il nome del primo file importato, da dovunque arrivasse.

**Contorno con la partenza dalla posizione della testa.** Con *Partenza: Posizione attuale della testa* e un pallino diverso da quello in alto a sinistra, dopo il Contorno la testa restava sull'angolo del giro e il lavoro, che segue la testa, si spostava di mezzo ingombro a ogni contorno. Ora, finito il giro, la testa torna da dove è partita, a laser spento: il lavoro resta dov'è e si può rifare il contorno quante volte si vuole. Con le altre partenze non cambia niente.

**Se l'interfaccia Banco non riesce ad aprirsi.** Su un Mac, dopo il passaggio al Banco, il programma si chiudeva a ogni avvio e non c'era più modo di entrare, nemmeno per mandare un rapporto. La causa è ancora da trovare; intanto non può più lasciare fuori nessuno:
- se il Banco non si apre, all'avvio dopo FreeLaserCut parte con l'interfaccia Classica e lo dice in una fascia, con i pulsanti **Manda un rapporto**, **Riprova il Banco** e **Resta in Classica**. Se succede due volte di seguito, la scelta salvata diventa Classica (il Banco si rimette quando si vuole da *Impostazioni → Interfaccia*);
- sul Mac **Officina sul secondo monitor** parte spenta: con due schermi era la prima cosa che il Banco faceva dopo l'avvio, e su un Mac non è mai stata provata. Chi la vuole la accende da *Impostazioni*;
- le prove automatiche che aprono il programma con la finestra vera ora aprono anche il Banco, su Mac e su Linux.

**Ringraziamenti.** Entrano nell'elenco universalecinema-boop e Paul H. E da questa versione ci sono i **co-sviluppatori: Evoluzione2 e Stefano Modena**, in *Aiuto → Informazioni*, in *Aiuto → Ringraziamenti*, nel README e nel sito.

**DXF: i colori diventano livelli.** Un disegno DXF finiva tutto nel primo livello, mentre lo stesso disegno in SVG teneva il suo livello di taglio. Del DXF si leggeva solo il colore scritto per esteso sulla linea; quasi tutti i programmi usano invece i colori numerati (1 rosso, 5 blu…) o il colore del layer DXF. Ora si leggono tutti: rosso va nel livello rosso, blu nel blu, e il nero (o bianco) resta nel primo.

**SVG senza unità di misura.** Gli SVG con le misure in pixel non dicono quanto è grande un pixel: Illustrator ne conta 72 per pollice, le vecchie versioni di Inkscape 90, tutti gli altri 96. Prima si leggevano sempre a 96, e un disegno di Illustrator veniva più piccolo di un quarto (con gli incastri che non tornavano). Ora FreeLaserCut riconosce da solo i file di Illustrator e del vecchio Inkscape, e dopo l'importazione lo dice nella barra in basso. Per i casi particolari, in *Preferenze → File importati* c'è **Risoluzione degli SVG senza unità di misura**: da solo, 96, 90 o 72 dpi. Gli SVG in mm restano sempre giusti.

## 0.22.0 — 22/11/2026
La **Galleria FreeLaserCut**: i lavori fatti con FreeLaserCut si condividono e si scaricano direttamente dal programma, con l'anteprima, i materiali e i parametri di chi li ha fatti. In più gli incastri che si adattano a un materiale di spessore diverso, la configurazione guidata della macchina che controlla l'aria, e sul Mac la versione minima giusta.

**Galleria FreeLaserCut.** Due comandi nuovi nel menu *File*, subito sotto *Salva con nome*:
- **Condividi nella Galleria…** manda il progetto aperto. Si compila un modulo breve: titolo, categoria, materiale e spessore, lavorazione, due righe di descrizione, licenza (CC BY 4.0, CC BY-NC 4.0 o CC0) e, se vuoi, un nome pubblico. L'anteprima, le misure e il tempo li aggiunge il programma; si possono aggiungere fino a 3 foto del pezzo finito. Bisogna spuntare due caselle: «è opera mia, oppure ho il diritto di condividerla» e «ho letto e accetto le regole della Galleria».
- **Galleria FreeLaserCut…** apre l'elenco dei lavori di tutti, con le miniature. Si cercano per parola, categoria e lavorazione, in ordine di voto, di quante persone li hanno fatti o di data. Ogni lavoro ha la sua scheda: chi l'ha fatto, materiale e spessore, laser e potenza dell'autore, misure, tempo, licenza.
- **Apri come progetto nuovo** porta il lavoro sul piano con i livelli e i parametri dell'autore, senza file: per tenerlo si salva con nome. Una fascia avvisa che potenza e velocità sono quelle del laser di chi l'ha condiviso, da controllare sul tuo prima di incidere.
- Si danno da 1 a 5 stelle (un voto per installazione, che si può cambiare), si segna **L'ho fatto anch'io** e si **segnala** un lavoro che non funziona, è copiato, è pubblicità o non è adatto.
- In **I miei lavori** ci sono i lavori condivisi da questo computer, con lo stato («in attesa del controllo», «non accettato»…), l'anteprima e il pulsante **Togli dalla Galleria**.

Come funziona dietro, senza lavoro a mano:
- **niente account e niente email**: un numero a caso, salvato solo sul tuo computer, distingue l'installazione per i voti e i limiti; per togliere un tuo lavoro serve una chiave che resta anch'essa sul tuo computer;
- **parte solo quello che vedi**: il progetto ripulito (il nome diventa il titolo del modulo, niente percorsi né nomi dei file), l'anteprima, le foto scelte, girate nel verso giusto e senza i dati EXIF (posizione, telefono), e i dati del modulo. Mai il nome del computer, dell'utente o della porta;
- **controlli automatici**: il programma e il servizio controllano il file (solo il progetto e le sue immagini, niente file gonfiati), i testi (niente link, email, telefoni, parolacce, contenuti espliciti, tutto maiuscolo) e i doppioni; poi un modello di intelligenza artificiale guarda l'anteprima e le foto. Un lavoro dubbio resta in attesa e viene ricontrollato ogni ora: diventa pubblico solo con due risposte positive di fila;
- **la community fa il resto**: un lavoro segnalato da tre installazioni diverse, o una volta come «non adatto» se è nuovo, si nasconde da solo;
- al massimo 5 condivisioni al giorno per installazione, progetti fino a 10 MB;
- i file che arrivano dalla Galleria vengono controllati prima di aprirli (solo `project.json` e immagini PNG, niente file cifrati, gonfiati o con immagini enormi) e i testi degli altri si mostrano sempre come testo semplice.

Il servizio gira su Cloudflare (piano gratuito); il suo codice è pubblico nel repository `FreeLaserCut-galleria`. Le regole sono nella finestra della condivisione (*Leggi le regole*) e l'informativa sulla privacy è aggiornata.

**Configurazione guidata: l'aria.** Un passo nuovo, il quinto di sei: con il laser collegato, «Prova 1» e «Prova 2» accendono l'aria per 2 secondi a laser spento, e si segna con quale è partita. Non serve sapere se la scheda usa M8 o M7. La scelta finisce nel profilo, come quella fatta a mano nel pannello Macchina. L'aria si spegne sempre, anche cambiando passo o chiudendo la finestra; se la scheda non conosce uno dei due comandi lo dice senza allarmare. Chi non ha l'aria va avanti e resta tutto com'è.

**Adatta gli incastri allo spessore** (Stefano Modena ed Evoluzione2, con i loro file). Nuovo comando nel menu delle forme, subito dopo «Cambia la larghezza delle fessure…»: si selezionano i pezzi di una scatola, di una casetta o di un gioco a incastro, FreeLaserCut trova da solo lo spessore per cui sono disegnati («il disegno sembra fatto per un materiale da 4 mm: 22 fessure e fori, 32 tacche, 42 linguette») e tu scrivi quello nuovo. Cambiano insieme la larghezza di fessure e fori, la profondità delle tacche sul bordo e la lunghezza delle linguette; il gioco del disegno resta (un foro da 3,9 per 4 mm diventa da 5,9 per 6 mm). Nei bordi a dita le punte restano dove sono, quindi le misure esterne non cambiano; quando un bordo a dita finisce contro un angolo del pezzo, anche obliquo come un tetto, l'angolo si sposta con lui. Prima di confermare vedi il risultato sul piano; un incastro che non si può cambiare (troppo vicino a un altro o al bordo) resta com'è e lo dice. Un solo Annulla torna indietro. Provato con i file della casetta per uccelli (4 → 6 mm) e della scatola del vino (2,25 → 3 mm): tutte le misure cambiate, nessuna saltata.

**Il nome del progetto** (Evoluzione2). Se apri un progetto .flcut, cancelli tutto e importi un altro file, il progetto prende il nome del file importato e non è più legato al vecchio file: «Salva» chiede dove salvare proponendo il nome nuovo, così il progetto di prima non si sovrascrive per sbaglio.

**Mac: serve macOS 14.4 o più recente** (mail di Michele). Le librerie grafiche di questa versione (Qt 6.12) sono costruite per macOS 14.4: su macOS 13 il programma si apriva e si chiudeva subito. Ora il .dmg dichiara il minimo vero e macOS lo dice da solo. Stiamo provando una versione per i Mac più vecchi.

## 0.21.2 — 21/11/2026
Correzioni dai vostri rapporti: la Lucciola senza finestre d'errore, la freccia «Continuo» che arriva al bordo vero della macchina, la calibrazione della camera che si ferma se la scheda si riavvia da sola, il primo avvio sul Mac. In più due macchine nuove nel catalogo, i moduli aggiuntivi, la Lucciola dalla tastiera, gli spostamenti a vuoto più lenti e il joystick fisico (in prova).

**Lucciola senza errori** (rapporti di leone2805 e Daniel Z.). Dopo aver aperto e chiuso *Stampa e taglia*, ogni clic sulla Lucciola faceva comparire «Internal C++ object … already deleted», finché non si riavviava il programma (il laser comunque si accendeva e si spegneva). La croce delle frecce di quella finestra restava attaccata al pulsante della scheda Laser anche dopo la chiusura. Ora si stacca da sola. Corretto lo stesso difetto nella finestra delle copie delle impostazioni della scheda, che dava un errore al primo cambio di collegamento dopo averla chiusa.

**«Continuo» e joystick fino al bordo vero** (rapporto di Giuseppe, il vero motivo del «tasto di sinistra che non funziona»). Con un profilo più grande della corsa della macchina (per esempio un profilo generico di 600 × 400 mm su una macchina da 450 × 440 con i limiti software accesi), «Continuo» puntava al bordo del profilo e la scheda rifiutava il movimento (error:15) a ogni clic, senza che comparisse niente. Ora:
- frecce con «Continuo» e joystick si fermano al bordo che la scheda accetta davvero, con le coordinate positive e negative, gli assi invertiti e il piano ruotato;
- se la scheda rifiuta comunque uno spostamento, sotto le frecce compare il motivo, con le due misure e il pulsante **Usa le misure della macchina**;
- al collegamento, se il piano del profilo è più grande della corsa della scheda, un avviso lo dice una volta sola e propone la stessa correzione;
- il simulatore ha la corsa del profilo attivo, invece di 450 × 440 per tutti.

**Calibrazione della camera e scheda che si riavvia da sola** (rapporti di Giovanni sul Falcon 2 Pro). A metà del primo spostamento la scheda si riavviava da sola, la testa si fermava a metà strada e la calibrazione andava avanti come se fosse arrivata. Ora FreeLaserCut distingue i riavvii chiesti da lui da quelli improvvisi: la calibrazione si ferma subito, senza altri movimenti, e dice di controllare il cavo USB (meglio senza hub), l'alimentazione e di rifare l'homing. Vale anche per la camera della testa. Inizio e fine di ogni calibrazione, con il motivo, finiscono nel registro dei rapporti. Quando il puntino non basta e si passa al bersaglio inciso, la richiesta del cartone spiega che i lampi erano il primo metodo.

**Primo avvio sul Mac** (rapporto di solboricua, MacBook Pro M1). Subito dopo la scelta dell'interfaccia il programma si chiudeva di colpo, una volta sola. La finestra della scelta ora viene chiusa del tutto prima di costruire la finestra principale, e mentre questa nasce la pulizia automatica della memoria resta ferma. Sul Mac le porte del sistema (Bluetooth, cuffie, console di debug) stanno in fondo all'elenco, segnate «non è un laser».

**Lucciola dalla tastiera.** **Alt+Maiusc+L** accende e spegne la Lucciola, come il pulsante della scheda Laser: stessa potenza, con il tetto del laser. Non si accende senza macchina, durante un lavoro, in allarme o con lo sportello aperto. Si spegne anche con **Stop** (Maiusc+Esc). Il tasto è Alt+Maiusc+L e non Alt+L, perché Alt+L apre già il menu *Laser*. Sistemato anche un difetto trovato strada facendo: dopo uno Stop, per il programma la Lucciola restava «accesa» anche se il laser era spento, e il clic successivo la spegneva invece di accenderla.

**Velocità costante a laser spento** (richiesta di Giuseppe). Due caselle, tutte e due spente di serie: con le caselle spente il G-code è identico a quello della 0.21.1.
- Nelle impostazioni del livello, schede **Riempimento** e **Immagine**: **Velocità costante anche a laser spento**. Dentro il riempimento i vuoti e il passaggio da una riga all'altra si fanno alla velocità del livello invece che veloci. Ci sono meno vibrazioni e il pezzo non si sposta. I salti da una forma all'altra e da un livello all'altro restano veloci.
- Nella scheda Laser, **Spostamenti a vuoto più lenti** con la velocità da usare (3000 mm/min di serie, mai oltre la velocità massima della scheda). Vale per tutti gli spostamenti a laser spento del lavoro e del Contorno; jog e homing non cambiano. Si salva nel profilo della macchina.
- La stima del tempo tiene conto delle due caselle.

**Joystick fisico (in prova).** Nella scheda Movimento, sotto «Togli origine», si può scegliere un controller vero per muovere la testa: il Logitech G13 in modalità joystick, un pad Xbox o PlayStation, un joystick USB. La levetta muove la testa come il joystick sullo schermo. I pulsanti si possono assegnare a Stop, Homing e Vai a X0 Y0 (questi due tenendo premuto 1 secondo), passo più grande e più piccolo, «piano» (metà velocità finché lo tieni premuto), Z su e giù a passi, Contorno a laser spento. Le regole di sicurezza:
- va acceso a mano con la casella **Attivo** a ogni avvio del programma;
- sulle macchine con l'homing funziona solo dopo l'homing;
- nessun pulsante accende il laser, e di serie nessun pulsante ha un comando;
- la testa va al massimo alla «Velocità jog», e mai oltre 6000 mm/min;
- non si accende se la levetta non è al centro, e la zona morta si regola per i controller vecchi;
- la levetta è ignorata se FreeLaserCut non è in primo piano, se è aperta una finestra, durante un lavoro, in allarme e mentre usi le frecce, la tastiera o il joystick sullo schermo;
- se il controller si scollega o smette di rispondere, la testa si ferma entro un attimo.

Il controller si legge con la libreria pygame-ce (LGPL 2.1), che si carica solo quando apri l'elenco dei controller: per questo gli installatori crescono di 10–17 MB. Le prove automatiche usano un controller finto: sui controller veri va ancora provato, a partire dal G13.

**Catalogo dei laser**:
- **VEVOR A7 5W**: è la Atomstack A5 Pro venduta da VEVOR (410 × 400 mm, 10.000 mm/min). La nota spiega che con lo stesso nome ci sono anche versioni da 380 × 400 e 400 × 400;
- **Sculpfun iCube Ultra Dual**, con le due voci **12W** e **1.2W IR** (infrarosso a 1064 nm, punto 0,03 mm). Area 135 × 135 per prudenza, finché «Leggi dalla macchina» non dice quale lato della 150 × 135 è il corto. Riconosciuta dalla scheda collegata. La nota dell'infrarosso ricorda che il raggio non si vede e che servono occhiali per 1064 nm. Con le tabelle dei materiali Sculpfun per i due moduli, anche per la iCube Ultra normale.

**Moduli aggiuntivi.** FreeLaserCut può caricare dei moduli aggiuntivi, messi a mano nella cartella «moduli» dei suoi dati: servono a provare funzioni nuove con pochi tester senza metterle nel programma di tutti. Non se ne scarica nessuno da solo; nella versione del Microsoft Store sono spenti; un modulo che sbaglia si ferma da solo e il programma continua. Nei rapporti compare quali moduli sono caricati.

**Macchine non GRBL.** Tolte dal menu *File* le voci per una macchina chiusa non GRBL, che erano in prova: FreeLaserCut resta un programma per i laser GRBL.

**Prove su GitHub.** Il limite di tempo del giro di prove passa da 60 a 90 minuti, e in fondo al registro compaiono le prove riprovate da sole e le dieci più lente.

Nuove prove automatiche: `tests/test_v212_lucciola.py` (10 controlli), `tests/test_v212_lucciola_tasto.py` (13), `tests/test_v212_continuo.py` (33), `tests/test_v212_calibrazione.py` (14), `tests/test_v212_primo_avvio.py` (13, ripetuta 20 volte sul Mac), `tests/test_v212_catalogo.py` (24), `tests/test_v212_moduli.py` (23), `tests/test_v212_velocita.py` (38) e `tests/test_v212_joystick_fisico.py` (54), Classica e Banco; 98 guasti messi apposta, 97 presi. Quello che sfugge non si vede da fuori: è una copia della velocità a vuoto in un calcolo di prova che non cambia il G-code.

**Ringraziamenti.** Grazie a Daniel Z., che ci segue e ci spinge sui social, e a solboricua per il primo rapporto dal Mac.

## 0.21.1 — 20/11/2026
L'angolo dello 0 che non si perde più (Creality Falcon A1 e tutte le macchine con l'homing in un angolo diverso da davanti a sinistra), il joystick che segue la mano senza ritardo, il grigio delle forme scelto dentro FreeLaserCut, *Prepara foto* anche sulla foto ritagliata, la freccia «Continuo» che non resta più muta al bordo.

**Angolo dello 0 e assi sempre d'accordo** (rapporti di Sengir sul Falcon A1). Nella configurazione guidata si sceglie l'angolo dove va la testa con l'homing; poi la prova delle frecce dice il verso degli assi. Se le due cose non andavano d'accordo vinceva in silenzio la prova delle frecce: lo 0, il pallino verde e il ritorno a fine lavoro finivano nell'angolo sbagliato, e sul Falcon A1 la freccia «su» mandava la testa verso il davanti. Ora:
- **se il profilo dice due cose diverse**, al collegamento (e dopo l'homing) compare un avviso, una volta sola, che chiede dove va la testa quando fai l'homing: un clic sulla risposta sistema gli assi e il profilo;
- **la configurazione guidata** si apre sull'angolo che hai scelto e, se gli assi provati lo contraddicono, prima di andare avanti chiede quale dei due è giusto; se alla fine la prova delle frecce dice un altro angolo, il riepilogo lo dice e il profilo resta coerente;
- **la prova delle frecce dall'angolo dell'homing**: subito dopo l'homing la testa è già nell'angolo, e una freccia verso quell'angolo la spingerebbe contro il finecorsa. La finestra dice da quali frecce cominciare e non manda quella verso il finecorsa (prima la testa non si muoveva, o scattava l'allarme, ed era facile «correggere» un asse giusto);
- **il Creality Falcon A1** nel catalogo parte già con lo 0 dietro a sinistra, dove fa l'homing: anche riconosciuto dalla scheda collegata. Chi ha già il profilo vecchio riceve l'avviso;
- **con il simulatore** e il profilo di un laser vero la prova delle frecce non si fa più: le frecce del simulatore non dicono niente degli assi della macchina vera.

**Joystick pronto e fedele** (leone2805 su GitHub e Ale: «il cambio di direzione non è immediato, anche qualche secondo»). La scheda risponde «ok» a un movimento appena lo mette in coda, non quando l'ha fatto: il joystick ne mandava più di quanti la testa riuscisse a percorrere, la coda della scheda si riempiva e la testa restava indietro di tutta la coda (circa 1 secondo sui Longer e sugli Sculpfun, quasi 4 sulle schede MKS DLC32, fino a 7 sul Falcon A1). Ora i movimenti partono al ritmo del tempo vero: davanti alla testa resta solo un decimo di secondo di movimento (un po' di più sulle macchine con l'accelerazione bassa, per arrivare comunque alla velocità chiesta), e il programma controlla dove si trova davvero la testa. Cambiando direzione la testa gira in circa un decimo di secondo, con qualsiasi scheda; al rilascio si ferma subito come prima.

**Freccia «Continuo» al bordo** (Giuseppe su GitHub: «se imposto continuo il tasto di sinistra non funziona»). Con «Continuo» la testa va fino al bordo del piano; se era già sul bordo, la freccia non faceva niente e non lo diceva. Ora lo dice sotto le frecce («Già al bordo sinistro…»), e in diagonale lungo un bordo si muove l'altro asse invece di restare ferma.

**Prepara foto anche sulla foto ritagliata con una forma** (France_o: «quando ritagli una foto, poi non si può più entrare nel menù prepara foto»). La foto ritagliata con *Ritaglia la foto con la forma* è un gruppo (la foto e la sua sagoma): *Prepara foto* la riconosceva solo dal menu in alto. Ora c'è anche nel menu del tasto destro e, con un pulsante, nel pannello *Proprietà*, senza doverla prima separare.

**Il grigio delle forme si sceglie dentro FreeLaserCut** (domanda di France_o). Dalla 0.20.7 i riempimenti grigi degli SVG si incidono con la potenza del loro grigio (nero = Potenza massima, il bianco non si incide), ma il grigio arrivava solo dal file. Ora nel pannello *Proprietà* di una forma su un livello in Riempimento c'è la riga **Grigio**: da 0% (nero) a 100% (bianco), con il tono accanto e la potenza che ne viene; «nessuno» = Potenza massima. Vale anche per più forme selezionate insieme (se hanno grigi diversi dice «diversi») e per le forme dentro i gruppi. Il primo grigio dato accende da solo «Potenza dal grigio» nelle impostazioni del livello. Più scatti di fila sono un solo passo di Annulla.

**Prove su Windows di nuovo verdi.** Dalla 0.20.9 sei controlli sulle porte di Linux scritte a mano (/dev/ttyCH341USB0) giravano anche sui server Windows di GitHub, dove /dev non c'è, e le davano rosse: ora su Windows si prova la porta COM.

Nuove prove automatiche: `tests/test_v211_grigio.py` (24 controlli), `tests/test_v211_foto.py` (10 controlli), `tests/test_v211_falcon.py` (61 controlli) e `tests/test_v211_joystick.py` (37 controlli, con una scheda finta a tempo finto con code da 15, 63 e 127 posti e con il simulatore che ora può mettere i jog in coda come le schede vere), Classica e Banco; 23 guasti messi apposta, tutti presi.

**Ringraziamenti.** Grazie a Sengir, che con i suoi rapporti sul Falcon A1 ci ha aiutato a trovare il problema dell'homing.

## 0.21.0 — 19/11/2026
Le cinque richieste di un utente che lavora con FreeLaserCut su Linux: la testa mossa con la tastiera, la linea tratteggiata, la ripresa del lavoro anche dopo che è mancata la corrente e il nuovo «Parti da qui», il ritaglio dei vettori, la rampa per i timbri in gomma. In più lo Z che scende a ogni passata e Separa che separa anche i tracciati.

**La testa con la tastiera** (per usare anche un tastierino senza fili). *Laser → Muovi la testa con la tastiera*:
- **Alt+Maiusc+frecce**: la testa si sposta del passo scelto, anche con degli oggetti selezionati (le frecce da sole spostano gli oggetti) e con la finestra *Stampa e taglia* davanti;
- **Alt+1 … Alt+5**: passo di 0,1 · 1 · 10 · 50 · 100 mm (lo stesso della scheda Movimento, ricordato);
- **Alt+Maiusc+PagSu / PagGiù**: asse Z su e giù, sui laser con lo Z motorizzato;
- **Alt+Home**: all'origine di lavoro; restano **Ctrl+H** (homing) e **Ctrl+Maiusc+F** (contorno);
- in *Stampa e taglia* **Ctrl+1** e **Ctrl+2** prendono le due crocette nel punto della testa (senza crocette sul disegno o con la testa in movimento non prendono niente e lo dicono).
- Durante il lavoro la tastiera non muove la testa. Tenendo premuto un tasto la testa fa un passo solo. Tutto nell'elenco delle scorciatoie (F1).

**Linea tratteggiata (perforazione)**. Nelle impostazioni dei livelli Linea: *Linea tratteggiata*, con la lunghezza del **tratto acceso** e del **tratto spento**. Il laser taglia a tratti lungo tutta la linea, angoli compresi: pieghe del cartone, talloncini da staccare, linee da rompere a mano. Va insieme ai ponticelli. I progetti senza restano identici.

**Ripresa del lavoro, anche se manca la corrente al PC**. Il lavoro che parte viene salvato sul disco, nella cartella delle impostazioni, e ogni 2 secondi si annota a che riga è arrivata la macchina. Se il PC si spegne di colpo o il programma si chiude a metà, alla riapertura FreeLaserCut lo dice («L'ultimo lavoro non è finito…»); collegato il laser e fatto l'homing, *Riprendi* riparte poco prima del punto in cui si era fermato, come già succedeva staccando il cavo. *Scarta* lo cancella. Finito bene, il file si cancella da solo. Un file cambiato o rovinato non si riprende. Resta tutto sul PC.

**Parti da qui** (nell'anteprima). Porta il cursore del tempo sul punto da cui ripartire (la testa bianca) e premi *Parti da qui…*: dopo la conferma il lavoro parte da lì, con la testa portata sul punto a laser spento e potenza, velocità e aria del momento. Serve dopo un'interruzione, o per rifare solo una parte. Non parte con i lavori che usano la «posizione attuale» (G92) o le coordinate relative, come la ripresa di sempre.

**Ritaglio dei vettori**. Nel menu *Disponi* (nel Banco in *Combina*):
- **Ritaglia con la forma**: selezioni i disegni e, sopra a tutti, una forma chiusa; resta solo quello che le sta dentro e la forma sparisce. Per adattare un SVG più grande del materiale senza le Forbici.
- **Ritaglia al piano**: toglie quello che esce dal piano di lavoro (i selezionati, o tutto se non c'è niente selezionato).
- Sui livelli Linea restano solo i tratti dentro, senza un bordo in più; sui riempimenti le forme restano chiuse e il bordo del ritaglio diventa un loro lato; i buchi restano buchi. Quello che è già tutto dentro resta identico, curve comprese. Le foto non si toccano (per quelle c'è *Ritaglia la foto con la forma*). Un solo Ctrl+Z rimette tutto.

**Rampa nei riempimenti (timbri in gomma)**. Nei livelli Riempimento: *Rampa*, con la **lunghezza della rampa**. Sul bordo della zona incisa la potenza è la Potenza minima e sale fino alla massima a quella distanza dal bordo: intorno alle lettere, che restano in rilievo, il fondo scende a scivolo e le sostiene, come nei timbri veri. Funziona con le righe inclinate e con il tratteggio incrociato. Senza rampa il G-code è identico a prima.

**Z che scende a ogni passata** (rapporto di H, Sculpfun iCube Ultra). Nei livelli Linea: *Abbassa lo Z a ogni passata*, da 0 a 5 mm. Con più passate, dopo ognuna lo Z scende di tanto, a laser spento, così il fuoco segue il taglio dentro il materiale; finito il livello torna dov'era. Solo sui laser con l'asse Z motorizzato: sugli altri non si muove e lo dice. Un lavoro interrotto dopo che lo Z si è abbassato non si riprende a metà (l'altezza non si sa più): si rifà dall'inizio.

**Separa e Scomponi** (segnalazione di Ale). **Separa** (Ctrl+U) ora funziona anche su un tracciato fatto di più figure staccate (risultato di Salda, delle booleane, di Ricalca immagine, un testo, un SVG): una forma per figura, e ogni buco resta con il suo contorno (una «O» resta una «O»). Su una forma bloccata dice che è bloccata. **Scomponi** su un gruppo lascia ogni forma sul suo livello e le foto restano foto (prima finivano tutte sul livello del gruppo e una foto diventava un rettangolo). Tutti e due ci sono anche nel tasto destro, quando servono.

**Prove automatiche nuove**: `tests/test_v210_tastiera.py` (23 controlli), `tests/test_v210_disegno.py` (52), `tests/test_v210_ripresa.py` (29), Classica e Banco. Guasti messi apposta: 11, tutti presi.

## 0.20.9 «0.20.VI» — 19/11/2026
Più laser configurati, ognuno con il suo nome, scelti da una tendina; guide tirate fuori dai righelli; deformazione a 4 e a 16 punti; larghezza delle fessure degli incastri; Prepara foto che ritaglia davvero con la forma; Wi-Fi con i router recenti, porte CH341 su Linux e la testa che non va più a sbattere senza homing.

**Ringraziamenti.** Grazie a Mauro C., che entra nell'elenco con una donazione, e a Gianni e marcello, che ci hanno aiutato con i loro rapporti.

**Più laser, scelti da una tendina** (richiesta di Ale e di Enrico). In cima al pannello *Laser* (anche nell'Officina del Banco) c'è la tendina **Laser**: ogni laser configurato ha il suo nome, la sua area, le sue impostazioni e la porta con cui si collega. Scegliendone un altro, piano e impostazioni cambiano subito e la porta torna quella usata l'ultima volta da quel laser; la scelta resta al prossimo avvio.
- Con il pulsante **⋯** accanto: *Dai un nome a questo laser…* (per esempio «B1 del garage»), *Aggiungi un laser…* (copia di quello in uso, per un secondo laser uguale, oppure un modello pronto) e *Togli questo laser dall'elenco…* (con conferma; l'ultimo non si toglie).
- Due laser non possono avere lo stesso nome (nemmeno a meno di maiuscole e simboli, che su Windows finirebbero nello stesso file). Cambiando nome il file nuovo si scrive prima di togliere il vecchio: un errore lascia il laser com'era.
- Con un laser collegato non si cambia laser (prima si disconnette); il nome sì.
- Nota: le tarature del rilievo su tavola (funzione in prova) sono legate al nome del laser: cambiandolo vanno rifatte.
- Nuova prova automatica: `tests/test_v209_laser.py` (48 controlli, Classica e Banco; 4 guasti messi apposta, tutti presi).

**Guide** (richiesta di universalcinema-boop su GitHub). Trascinando dal righello in alto nasce una guida orizzontale, da quello a sinistra una verticale, al decimo di millimetro (alla griglia, con l'aggancio alla griglia acceso). Con lo strumento Selezione una guida si prende e si sposta (fuori dalle forme: su una forma il clic resta della Selezione); riportata su un righello si toglie.
- Disegnando e spostando, punti, bordi e centri si attaccano alle guide vicine; *Visualizza → Aggancia alle guide* lo spegne. *Visualizza → Guide* le nasconde, *Guida a misura…* ne mette una nel punto esatto, *Togli tutte le guide* le cancella.
- Le guide si salvano nel progetto (anche con il piano ruotato tornano dove erano) e non si incidono. I progetti senza guide restano identici a prima e si aprono anche con le versioni precedenti.

**Deforma: 4 punti e 16 punti** (stessa richiesta). *Modifica → Deforma*:
- **in prospettiva (4 punti)**: si trascinano i quattro angoli e il disegno segue; le rette restano rette. Per adattare un disegno a un pezzo storto o visto di sbieco;
- **con la griglia (16 punti)**: una griglia di 4 × 4 punti sopra il disegno; trascinandoli il disegno si piega in modo morbido (bandiere, onde, scritte curve).
- Mentre si trascina si vede il risultato; Invio o doppio clic applica (un solo Annulla), Esc lascia tutto com'era. Punti che incrociano i lati o schiacciano il contorno: non si applica e lo dice. Il risultato è un tracciato sullo stesso livello; i gruppi restano gruppi. Le foto non si deformano.

**Larghezza delle fessure** (stessa richiesta). *Modifica → Cambia la larghezza delle fessure…*: per esempio da 3 a 4 mm, quando un incastro passa a un compensato più spesso. Cambia solo le fessure di quella misura, entro la tolleranza: tacche sul bordo e fori rettangolari (anche disegnati come forme a sé). Il centro resta dov'è, la profondità non cambia, le linguette della stessa misura non si toccano; due fessure troppo vicine per allargarsi restano come sono e lo dice. Anteprima sul piano prima di confermare.
- Nuova prova automatica (guide, deformazione, fessure): `tests/test_v209_disegno.py` (69 controlli, Classica e Banco).

**Wi-Fi con i router recenti** (rapporto di Mauro C., MKS DLC32 e Iliadbox). Le reti con sicurezza WPA2 e WPA3 insieme (tipiche dei router Wi-Fi 6 e 7) ora si riconoscono e prima di scrivere c'è un avviso. Se il laser «non trova la rete», fra le cause c'è anche il router recente, con il consiglio di provare l'hotspot del telefono (2,4 GHz, WPA2) e di fare nel router una rete a 2,4 GHz separata solo WPA2. Nuovo pulsante **Usa la rete del laser**: spiega come collegare il PC alla rete propria del laser e lo trova a 192.168.4.1, per lavorare anche senza router.

**Porte CH341 su Linux** (rapporto di Gianni, MecPow X3 Pro su Linux Mint). Con il driver del produttore del chip la porta si chiama `/dev/ttyCH341USB0` e FreeLaserCut non la vedeva: ora compare nell'elenco, nel riconoscimento della macchina e nel rapporto per l'assistenza. In fondo alla tendina delle porte c'è anche **Scrivi la porta a mano…**, per le porte che il sistema non elenca: si controlla, si ricorda e resta nell'elenco.

**Prepara foto con una forma: sul piano c'è la forma, non il rettangolo** (prova di Evoluzione2). Scegliendo una forma in *Prepara foto* (cuore, stella, nuvola, cerchio, esagono, ovale, arrotondata), la foto veniva imbiancata fuori dalla forma ma sul piano restava un rettangolo: misure, nesting e aggancio usavano il rettangolo e col tasto destro non c'era *Contorno da tagliare*. Ora fa come *Ritaglia la foto con la forma* della pagina principale: la sagoma della forma ritaglia la foto (un solo Annulla), l'ingombro è la forma e il contorno da tagliare segue la forma. Riaprendo *Prepara foto* e cambiando forma la sagoma cambia; con «nessuna» il ritaglio si toglie e la foto torna intera. Una sagoma disegnata a mano e usata dalla pagina principale non si tocca.

**Camera della testa: niente movimenti senza homing** (rapporto di marcello, Sculpfun S9). *Controlla con un puntino*, *Laser qui*, *Camera qui* e gli altri comandi che portano la testa su un punto preciso non partono se la macchina ha l'homing ma non è stato fatto: senza, le coordinate non sono quelle del piano e la testa poteva andare a sbattere (allarme 1). Lo dicono, con il pulsante Home da premere. Le macchine senza homing restano come prima.
- Nuova prova automatica (Wi-Fi, porte, homing, Prepara foto con una forma): `tests/test_v209_rapporti.py` (50 controlli, Classica e Banco).

## 0.20.8 «0.20.VI» — 19/11/2026
Piccolo aggiornamento della 0.20.7.
- **«0.20.VI» sulla schermata di avvio e nella barra del titolo** (richiesta di Ale): il nome della versione si vede dove prima c'era il numero. Il numero (0.20.8) resta quello degli aggiornamenti automatici, dei file da scaricare e dei rapporti all'assistenza, e si legge in *Aiuto → Informazioni*.
- **Mac Intel**: nella 0.20.7 il .dmg per i Mac Intel non era uscito, perché sui server di GitHub il programma che crea l'immagine disco ha risposto «occupato». Ora riprova da solo fino a cinque volte.

## 0.20.7 «0.20.VI» — 19/11/2026
La prima versione per Mac (anteprima, cerchiamo collaudatori); disegni SVG con contorno e riempimento separati da soli e riempimenti in toni di grigio che cambiano la potenza; la barra in alto con i comandi che usi di più; la scia dell'incisione che si spegne; ringraziamenti iniziali più fitti. Il nome «0.20.VI» è in onore di GTA VI; il numero della versione resta 0.20.7.

**FreeLaserCut per Mac (anteprima).** Nella stessa pagina delle Release, insieme a Windows e Linux, ci sono due file .dmg: uno per i Mac con Apple Silicon (M1, M2, M3, M4…) e uno per i Mac Intel, da macOS 13 in poi. Si apre il .dmg e si trascina FreeLaserCut in Applicazioni. Il programma non è firmato da Apple: al primo avvio macOS lo blocca, e si sblocca da *Impostazioni di Sistema → Privacy e sicurezza → Apri comunque* (lo spiega il LEGGIMI nel .dmg).
- È lo stesso programma, con le stesse prove automatiche, fatte anche sui Mac di GitHub; **nessuno l'ha ancora provato con un laser vero**: chi ha un Mac ci aiuta molto provandolo e mandando un rapporto da *Aiuto → Invia un rapporto all'assistenza*.
- La camera chiede il permesso la prima volta (FreeLaserCut aspetta la risposta e poi riparte da solo); i nomi delle camere si leggono dalla finestra (da un altro filo macOS chiudeva il programma).
- Con la finestra coperta o ridotta a icona macOS rallenta i programmi «in pausa» (App Nap): per FreeLaserCut è spento, così durante un lavoro i comandi al laser arrivano in tempo.
- Sui Mac Intel alcune funzioni su foto grandi e vettorizzazione sono più lente (manca una libreria che lì non esiste più).
- Il primo passaggio del Wi-Fi senza cavo sul Mac non c'è ancora: lo dice la finestra, con il cavo USB o «Trova il laser in rete» per i laser già nella rete di casa.
- Sul Mac l'aggiornamento si fa a mano: *Aiuto → Cerca aggiornamenti…* dice che c'è una versione nuova e apre il sito, da dove si scarica il .dmg.
- Nuova prova automatica: `tests/test_v208_mac.py` (Mac simulato dove serve, su qualsiasi sistema).

**Barra in alto personalizzabile** (richiesta di Ale). *Visualizza → Personalizza la barra…*, oppure il tasto destro su una barra: a sinistra cerchi i comandi, con *Aggiungi* o un doppio clic li metti nella barra in alto, dopo quelli di sempre, e con *Su* e *Giù* scegli l'ordine (al massimo 24). La scelta resta ai prossimi avvii. Solo nell'interfaccia classica (il Banco ha le sue isole). Nuova prova automatica: `tests/test_v207_barra.py` (26 controlli; 4 guasti messi apposta, tutti presi).

**Ringraziamenti iniziali più fitti** (richiesta di Ale). Sulla schermata di avvio i nomi sono un po' più piccoli (da 12 a 22 pixel invece che da 15 a 30), sempre di grandezze diverse, e più fitti: 12 righe piene, senza grandi spazi fra un nome e l'altro, come una trama; l'elenco si ripete. L'incisione dura sempre circa 3 secondi. Con caratteri molto larghi o strani la trama si allenta da sola invece di rompersi.

**SVG con contorno e riempimento, riempimenti grigi** (richiesta di France_o). In Inkscape ogni figura può avere un contorno colorato e un riempimento grigio: FreeLaserCut prendeva solo il colore del contorno e ignorava il riempimento. Ora, aprendo o importando un SVG:
- una figura chiusa con un **riempimento grigio o nero** diventa **due forme**: il contorno resta una linea sul livello del suo colore (un contorno nero va su C01), il riempimento va su **C00** (Riempimento) con il suo grigio. La trasparenza schiarisce il grigio, come su un foglio bianco;
- su C00 si accende da sola la nuova opzione **«Potenza dal grigio delle forme»** (impostazioni del livello, scheda *Riempimento*): ogni forma si incide con la potenza del suo grigio, **nero = Potenza massima**, grigi in proporzione fino alla **Potenza minima**, il **bianco non si incide**. Dove due forme si coprono conta quella sopra, come nel disegno; i fori restano vuoti;
- con la *vista riempita* il piano mostra ogni forma con il suo grigio;
- restano **come prima**: i loghi tutti neri (contorno e riempimento neri: una forma sola su C00), i riempimenti colorati, le linee aperte, i colori uguali a quelli dei livelli (SVG esportati da FreeLaserCut o da altri programmi laser). Senza l'opzione, o senza forme grigie, il G-code è identico a prima. Se C00 non è in Riempimento l'opzione non si accende da sola.
- Nuova prova automatica: `tests/test_v207_svg_grigi.py` (43 controlli, Classica e Banco; 6 guasti messi apposta, tutti presi).
- **Da provare sul programma vero:** il file di Inkscape di France_o (contorni blu e riempimenti grigi), inciso su legno.

**G-code «del piano» (fra le funzioni in prova).** *File → Esegui un file G-code* riconosce un G-code scritto da un programma esterno sul piano di FreeLaserCut (riga `; FreeLaserCut-piano`, coordinate in mm con l'origine in basso a sinistra, potenza da 0 a 1000) e lo adatta al laser del profilo: assi, origine e sistema assoluto come i lavori di FreeLaserCut; potenza riportata ai watt del laser se il file dice per quanti watt è pensata (40 % di 10 W = 10 % di 40 W, mai oltre il 100 %); sopra la velocità massima della macchina rallenta e abbassa la potenza nella stessa proporzione; spostamenti a laser spento fuori dal piano portati sul bordo; una parte da incidere fuori dal piano ferma tutto. Quello che ha fatto è scritto nella richiesta di conferma.
- Prova automatica: `tests/test_v207_piano.py` (19 controlli, Classica e Banco).

**Scia dell'incisione: si può spegnere** (richiesta di Ale). Durante il lavoro il piano mostra in arancione quello che il laser ha già inciso. Su lavori lunghi (foto, riempimenti grandi) quel disegno che cresce di continuo appesantiva il programma, e si vedeva anche lavorando su un altro piano.
- *Visualizza → Scia dell'incisione sul piano*: spenta, la scia non si disegna e non si raccoglie (la testa del laser si vede e si muove come sempre); la scelta resta anche al riavvio. Il lavoro non cambia.
- Accesa, si ridisegna al massimo 4 volte al secondo invece che a ogni aggiornamento della macchina.
- Mentre il laser incide un piano e tu ne guardi un altro con *Mostra gli altri piani* spento, l'anteprima e la scia del lavoro in corso non si vedono; tornando sul piano del lavoro, o con *Mostra gli altri piani* acceso, si rivedono (con tutto quello inciso nel frattempo).
- Nuova prova automatica: `tests/test_v207_scia.py` (24 controlli, Classica e Banco; 7 guasti messi apposta, tutti presi).

**Barra in basso ferma anche su Windows.** Le scritte della posizione della testa e di velocità e potenza tengono una larghezza fissa, così i numeri che cambiano non spostano il resto della barra. La larghezza era misurata con un carattere diverso da quello con cui la scritta si disegna: su alcuni Windows, con numeri più corti, la scritta si stringeva e il resto della barra saltava di lato. Ora si misura con il carattere vero.
- Le prove automatiche su Windows erano rosse da prima della 0.20.0 per un motivo del server di GitHub (nessun carattere installato nella modalità senza schermo): corretto, e ora sono verdi.

**SVG con tracciati vuoti** (file di un altro programma, segnalato da un utente). Alcuni programmi scrivono nell'SVG dei tracciati senza disegno: FreeLaserCut si fermava con «object of type 'NoneType' has no len()» e non importava niente del file. Ora quei tracciati vuoti si saltano e il resto del disegno si importa; gli SVG normali si leggono esattamente come prima. Nello stesso file c'era un secondo difetto: rettangoli e cerchi disegnati con una trasformazione speculare (comune nei file di xTool) finivano nel posto e nella misura sbagliati (un cerchio di 175 mm diventava di 46 mm, nell'angolo); ora sono dove devono essere, come nei programmi di disegno. Nuova prova automatica: `tests/test_v207_svg_vuoti.py` (27 controlli; 7 guasti messi apposta, tutti presi).

**Creality Falcon A1 Pro 20W** nell'elenco dei modelli (domanda arrivata su YouTube): area 358 × 268 mm, 600 mm/s; collegando la macchina la scheda si riconosce e l'area vera si legge dalla scheda. Il modulo a infrarosso da 2 W non è ancora provato.

## 0.20.6 — 18/11/2026
La foto ritagliata con una forma si comporta come la sola parte che si vede, e si ritaglia anche con il laser in un comando; in Prepara foto la forma si vede sull'originale e il riquadro del ritaglio si sposta e si allarga; ingranaggi con i denti veri.

**Foto ritagliata con una forma: conta solo quello che si vede** (segnalazione di Evoluzione2). Dopo *Disponi → Ritaglia la foto con la forma* le misure, le maniglie e il riquadro restavano quelli della foto intera, e non si capiva se il materiale bastava. Ora per tutto il programma la foto è la sola parte ritagliata: misure L e A, maniglie, *Allinea*, *Ottimizza lo spazio*, la stampa di *Stampa e taglia*. La foto intera resta salvata nel progetto: *Togli il ritaglio* la rimette com'era, anche dopo un mese. Il G-code della foto non cambia di un punto.
- **Corretto:** con la partenza da *Posizione attuale* o da *Origine utente* il punto di aggancio (centro, angoli) era calcolato sulla foto intera: il cuore finiva qualche millimetro più in là rispetto alla testa. Ora è calcolato sul cuore. Con la partenza assoluta non cambiava niente.

**Contorno da tagliare** (*Disponi*, tasto destro, nel Banco in *Combina*). Seleziona la foto ritagliata e il comando crea la linea da tagliare sul contorno di quello che si vede, sul livello attivo, anche un po' più larga (per esempio 0,1 mm) o più stretta. La linea va nel gruppo con la foto e si sposta con lei. I livelli si fanno nell'ordine dell'elenco: se il taglio verrebbe prima dell'incisione, il programma lo dice. Prima bisognava duplicare la forma e cambiarle livello a mano.

**Prepara foto: la forma si vede sulla foto originale** (segnalazione di Evoluzione2). Scegliendo cuore, stella, nuvola, cerchio, esagono, ovale o angoli arrotondati, sulla foto a sinistra compare la forma dentro il riquadro del ritaglio, con schiarito quello che resterà fuori: così si vede subito se il soggetto ci sta. Il riquadro ora **si sposta** trascinandolo da dentro e **si allarga** tirando gli angoli e i lati (con Maiusc sugli angoli tiene le proporzioni); resta sempre dentro la foto. Trascinando fuori dal riquadro se ne disegna uno nuovo, come prima.

**Ingranaggi con i denti veri.** La forma *Ingranaggio* aveva solo il numero dei denti. Ora i denti hanno il profilo a evolvente, quello delle ruote vere, e nel pannello *Proprietà* ci sono:
- **denti** (fino a 200) e **modulo**, cioè la grandezza del dente: diametro esterno = modulo × (denti + 2); il pannello mostra anche diametro primitivo, di piede e passo. Due ruote con lo stesso modulo ingranano alla distanza modulo × (denti della prima + denti della seconda) / 2;
- **angolo di pressione** (20°, lo standard; 14,5° o 25°), **gioco** fra i denti e **raccordo al piede**;
- **foro** per l'albero, anche **a D** o con la **cava per la linguetta**, che resta della stessa misura anche quando ingrandisci la ruota;
- **alleggerimenti**: da 3 a 8 finestre fra mozzo e corona.
Gli ingranaggi dei progetti salvati prima restano identici; con il pulsante *Usa i denti veri* passano al profilo nuovo.

**Camera della testa: «Rifai la calibrazione completa» dice sempre perché non parte.** Premendo il pulsante nella vista della testa, se la calibrazione non poteva partire (laser non connesso, macchina in allarme, un lavoro in corso, cartone che non entrerebbe nell'inquadratura) sembrava non succedere nulla: il motivo finiva in una riga che, con la camera già calibrata, veniva riscritta subito dalle coordinate. Ora compare un avviso sopra la vista, e i messaggi in quella riga restano leggibili per qualche secondo.

**Il punto di riferimento resta quello scelto.** Il quadratino della barra delle misure (punto di riferimento per posizione, scala e rotazione) ora resta l'ultimo scelto anche dopo aver chiuso e riaperto il programma.

**Test materiali: scritte leggibili.**
- Potenza e velocità delle scritte (numeri di potenza e velocità) si scelgono nella finestra e si ricordano. Prima erano fisse e su un laser poco potente o un materiale scuro venivano troppo leggere.
- Numeri arrotondati: niente più «33.3333%» o «41.7». Se una colonna è stretta i numeri si rimpiccioliscono o vanno una sì e una no su due righe, invece di sovrapporsi.

**Wi-Fi: invio più prudente.** Con il laser collegato in Wi-Fi, FreeLaserCut manda le righe a pacchetti più piccoli: su alcune macchine (per esempio Atomstack) nei tratti veloci delle righe arrivavano rovinate alla scheda e il lavoro si fermava con «comando non riconosciuto». Se succede comunque, da quel momento manda una riga per volta e l'avviso spiega la causa probabile (Wi-Fi disturbato o disturbi elettrici di pompa e compressore) e cosa provare. Con il cavo USB e con le schede FluidNC e grblHAL non cambia niente.

**Schede che interrompono le risposte lunghe.** Alcune schede (per esempio Creality con firmware «CV50-Pro») interrompono a metà l'elenco delle impostazioni e non mandano la conferma finale. FreeLaserCut credeva la scheda sempre occupata: la calibrazione della camera portava la testa al primo punto e lì si fermava. Ora le letture delle impostazioni viaggiano da sole, se restano senza risposta si chiudono dopo 2 secondi e si rileggono una volta; se la scheda le manda incomplete, il programma lo dice.

**Camera della testa: calibrazione completa con le lenti molto grandangolari.** Con una lente molto grandangolare la calibrazione completa finiva con «errore massimo … troppo per questa camera» e il disegno sul video restava spostato di qualche millimetro. Era un errore di calcolo: negli angoli dell'immagine il conto dal piano ai pixel non tornava, e il modello giusto della lente veniva scartato. Ora torna, e la calibrazione riesce.
- Se una calibrazione non raggiunge comunque la precisione ma è migliore di quella che c'è, si tiene come «poco precisa», con l'errore misurato; oltre 2 mm non si tiene.
- La vista della testa dice sempre quale calibrazione è in uso e con che errore.
- Le misure dell'ultima calibrazione entrano nel rapporto per l'assistenza.

**Nodi: unire e dividere le linee come ci si aspetta.**
- Con lo strumento Nodi, trascinando l'estremo di una linea sopra l'estremo di un'altra linea le due diventano una linea sola (anche se l'altra non era selezionata). Prima si univano solo due estremi della stessa forma, oppure con il tasto J.
- Togliendo con **D** un tratto in mezzo a una linea restano due linee separate, non una forma sola in due pezzi che si evidenziava tutta insieme.

**Tasto destro su una foto.** Nel menu del tasto destro, su una foto, ci sono subito *Prepara foto…* e *Vettorizza immagine…*.

**Ringraziamenti.** Grazie a Paolo1968 e DolomiticHunter, che entrano nell'elenco. Fino a questa versione l'elenco ringrazia tutti quelli che ci hanno lasciato il proprio nome in un rapporto all'assistenza. Da qui in poi raccoglie chi aiuta FreeLaserCut in modo attivo e con regolarità (prove ripetute, idee, codice, traduzioni) o con una donazione: scrivere il nome nel rapporto è una richiesta, non un'iscrizione automatica. Lo spiegano il rapporto, la targa di *Aiuto → Ringraziamenti*, il sito e l'informativa sulla privacy.

## 0.20.5 — 17/11/2026
Niente più scatti quando si selezionano e si spostano tanti tracciati su un PC lento; il Wi-Fi delle schede Makerbase dice la cosa giusta quando il laser non trova la rete; angoli dei rettangoli raccordati verso l'interno, anteprima dell'offset sul piano, finestra della camera della testa che sta in ogni schermo, sfondo del piano che si cambia con un clic, la versione per Linux parte anche su openSUSE, e un grazie a chi ci ha aiutato.

**Selezionare e spostare con i progetti pesanti, anche su un PC di qualche anno fa** (dai rapporti del 16/11: «continua a scattare nello spostare oggetti», progetto importato da un altro programma con più di 400 tracciati, computer del 2012). La 0.20.4 aveva reso veloce il disegno del piano; restavano tre conti che fermavano la finestra:
- **le misure della selezione** (perimetro, area e nodi, nel pannello Proprietà e nella barra dello strumento Misura) appiattivano le curve punto per punto: con tutti gli addobbi selezionati quasi un secondo. Ora si calcolano tutte insieme: su un disegno di prova come quello del rapporto (432 tracciati, 186.000 punti) da 0,8 secondi a 0,08. Il perimetro ora è la lunghezza vera delle curve (prima quella di una spezzata, un po' più corta: su curve piccole e mosse anche lo 0,4%); corretti due casi rari: un tratto che va e torna si conta due volte (il laser lo percorre due volte) e una curva sola che si chiude su sé stessa ha la sua lunghezza (prima 0);
- **la copia per Annulla** all'inizio e alla fine di ogni trascinamento rileggeva tutti i tracciati del disegno: ora quelli che non sono cambiati non si rileggono (da 0,18 a 0,02 secondi);
- **l'aggancio agli oggetti** raccoglieva i punti di tutte le forme al primo movimento di ogni trascinamento, un punto alla volta (0,3 secondi): ora in blocco, stessi punti. Se i punti da confrontare sono troppi (disegni molto fitti) si agganciano gli angoli, le mezzerie e il centro dell'oggetto, non ogni suo nodo.

**Il rapporto per l'assistenza vede anche gli scatti brevi.** Finora contava solo le fermate della finestra oltre 0,7 secondi; gli scatti mentre si trascina sono tanti e corti, e non si vedevano. Ora dice quanti movimenti con il tasto del mouse premuto ci sono stati, quanti oltre un decimo di secondo, il più lento e quanto ci ha messo l'aggancio, e quanto costano i disegni del piano mentre ci si muove.

**Wi-Fi delle schede Makerbase MKS DLC32 (anche dentro Acmer, Mecpow e altri): «Il laser non trova la rete».** Su queste schede, dopo aver scritto la rete, il riavvio prova la rete di casa senza scrivere niente e, se non la trova, riaccende subito la sua: FreeLaserCut diceva «La scheda non ha provato a collegarsi», che faceva cercare un problema che non c'era (due rapporti del 16/11). Ora, quando la rete propria riparte subito, FreeLaserCut chiede alla scheda in che modalità è rimasta: se è ancora sulla rete di casa vuol dire che ci ha provato e non l'ha trovata, e la pagina finale lo dice con le cause in ordine (rete a 5 GHz, nome scritto diverso, segnale debole, rete per gli ospiti). Se la scheda è tornata alla sua rete il messaggio resta quello di prima. Il Mecpow con l'interruttore «$wifi» e le Longer non cambiano.

**Grazie a chi ci ha aiutato.** FreeLaserCut migliora perché qualcuno lo prova, lo racconta e ci dice che cosa non va. Da questa versione i loro nomi sono sulla schermata di avvio: dietro al logo, incisi riga per riga da un puntino di luce come fa il laser, preceduti da «Grazie a».
- I nomi sono sempre nell'ordine dell'elenco e le righe hanno grandezze diverse, alternate: lo stesso nome, quando ricompare, ha un'altra grandezza. L'incisione dura circa tre secondi e va avanti mentre il programma si carica; su un computer veloce la schermata resta finché l'incisione è finita (circa tre secondi), su uno lento resta com'è con i nomi già incisi. Non rallenta i messaggi d'errore dell'avvio né la scelta dell'interfaccia al primo avvio.
- ***Aiuto → Ringraziamenti***: la targa con tutti i nomi, da leggere con calma.
- **Vuoi esserci anche tu?** In *Aiuto → Invia un rapporto all'assistenza* c'è il campo facoltativo **«Nome per i ringraziamenti»**: se scrivi un nome o uno pseudonimo, comparirà nell'elenco (nel programma, sul sito e su GitHub). È l'unica cosa di un rapporto che può diventare pubblica, solo se la scrivi tu, e si toglie quando vuoi: l'informativa sulla privacy lo spiega. Se lo lasci vuoto non cambia niente.
- Grazie a: Stefano Modena, MakerHub, leone2805, Evoluzione2, rinosp, Brenda-IT, giorgiobattisti56-wq, giuseppegrassano77-coder, OrsoLaser, Roberto C., SpikeTheDragon40k, Deborah.

**Rettangoli con gli angoli raccordati verso l'interno** (richiesta di Stefano Modena). Il raggio degli angoli ora può essere **negativo**: invece di arrotondare lo spigolo lo scava con un quarto di cerchio, come nelle targhette e nei biglietti. Vale per il raggio unico e per ogni angolo a parte (uno tondo, uno scavato, uno vivo), nella casella **R** della barra, nel riquadro dei quattro angoli, nel pannello *Proprietà* e nelle opzioni dello strumento Rettangolo. Il limite è lo stesso di prima, metà del lato più corto, in millimetri veri anche dopo aver ridimensionato la forma. I poligoni e le stelle restano solo arrotondati. *Nota:* un progetto con angoli scavati, aperto con una versione precedente, si apre lo stesso ma mostra quegli angoli come spigoli vivi.

**Offset: si vede prima di crearlo** (richiesta di Stefano Modena). Nella finestra *Offset forme* il nuovo contorno compare tratteggiato sul piano e si aggiorna mentre cambi distanza, direzione e tipo di angoli. È solo un'anteprima: il disegno cambia quando premi *Crea offset*, e con *Annulla* non resta niente. Se con quei valori non esce nessuna forma, la finestra lo dice.

**Elenco dei livelli: la riga evidenziata segue il livello che hai appena dato** (segnalazione di Stefano Modena: «l'ho messo verde, perché resta attivo il rosso?»). Assegnando un livello alla selezione, dalla tavolozza dei colori o dalla tendina *Livello*, nel pannello *Livelli* viene evidenziata la riga di quel livello, con le sue impostazioni rapide sotto. Prima restava quella di prima.

**Strumento Forme: la galleria compare subito** (segnalazione di Stefano Modena). Scegliendo *Forme* con qualcosa ancora selezionato, il pannello *Proprietà* restava sulle proprietà della selezione e la galleria si vedeva solo dopo aver disegnato una forma. Ora, appena scegli lo strumento, vedi la galleria e scegli la forma da disegnare; lo stesso per le opzioni di Rettangolo, Poligono e Stella (raggio, lati, punte). Appena selezioni un'altra cosa tornano le sue proprietà.

**Finestra «Camera della testa»: sta in ogni schermo.** Aveva il video e quattro riquadri uno sotto l'altro, quasi 900 pixel di altezza: su un monitor non abbastanza alto la parte in basso non si raggiungeva. Ora il video è a sinistra e i comandi a destra, in una colonna che scorre; la finestra si ridimensiona (anche a tutto schermo), il video si può rimpicciolire, non nasce mai più grande dello schermo e ricorda la misura che le dai.

**Sfondo del piano con un clic.** Accanto alle schede dei piani, prima di «+», c'è un piccolo pulsante che cambia quello che si vede sotto il disegno: foto della camera del piano → foto a mosaico della camera della testa → piano bianco. Gli sfondi che non ci sono si saltano, e il pulsante compare solo se c'è almeno una foto da mostrare; passandoci sopra dice che cosa c'è adesso e che cosa farà il clic. La foto a mosaico non si perde più quando accendi la foto dal vivo: resta pronta finché non la togli con *Togli la foto dal piano*.

**Linux: la versione AppImage parte anche su openSUSE** (dal rapporto di un utente con openSUSE Leap 16: il programma non si apriva). Qt chiede al sistema una piccola libreria, `libgthread-2.0.so.0`, che Ubuntu, Debian, Fedora e Arch installano sempre e openSUSE no.
- Ora la libreria è dentro l'AppImage.
- Quando si costruisce l'AppImage un controllo nuovo elenca tutte le librerie che Qt va a prendere dal sistema e si ferma se ne compare una non prevista: il prossimo caso lo vediamo noi, non chi installa. Fra le prove automatiche della versione per Linux c'è anche un avvio dentro openSUSE.
- Se manca comunque una libreria di sistema, il messaggio d'avvio (e il file `flc.log`) dice **quale** e **con che comando installarla** (zypper, apt, dnf, pacman); se il sistema ha `kdialog`, `zenity` o `xmessage` il messaggio compare in una finestra, non solo nel terminale.

- La finestra del rapporto per l'assistenza prende l'altezza che le serve (su uno schermo basso i riquadri si schiacciavano).
- Nuove prove automatiche: `tests/test_v205_scatti_wifi.py` (misure confrontate con il metodo di prima e con il valore vero, copie per Annulla, punti dell'aggancio uguali a prima, movimenti misurati, quattro comportamenti delle schede Makerbase) e `tests/test_v205_richieste.py` (angoli verso l'interno con aree e perimetri veri, livelli, anteprima dell'offset, opzioni degli strumenti, finestra della camera della testa, sfondo del piano, librerie di sistema su Linux, ringraziamenti; Classica e Banco).
- **Da provare sul programma vero:** con il progetto pesante, selezionare tutto e trascinare su un PC lento; il Wi-Fi su una MKS DLC32 con una rete che il laser non vede (per esempio solo a 5 GHz); la schermata di avvio con i nomi (le prove automatiche girano senza schermo: lì non c'è attesa né animazione); la finestra *Camera della testa* su uno schermo basso; il pulsante dello sfondo con la camera e con il mosaico veri; l'AppImage su openSUSE.

## 0.20.4 — 16/11/2026
Il piano non «scatta» più con i disegni complessi.

**Disegni complessi (SVG con migliaia di tracciati, foto vettorializzate): il programma resta fluido** (dai rapporti del 15/11: «scatta mentre lavoro», su un computer potente con uno schermo grande). A ogni movimento del mouse FreeLaserCut ridisegnava da capo tutte le forme, le zone riempite e il contorno della selezione; lo fa il processore, un pixel alla volta, e su uno schermo grande con un disegno ricco ogni movimento diventava uno scatto. Un computer potente non bastava.
- **Le forme si disegnano una volta sola.** Forme, zone riempite e contorno della selezione ora stanno in un'immagine già pronta, che si rifà solo quando cambia davvero qualcosa (il disegno, i livelli, la selezione, lo zoom). Passare con il mouse, disegnare il rettangolo di selezione, usare uno strumento, la foto della telecamera che si aggiorna, la testa del laser che si muove durante un lavoro: niente di tutto questo ridisegna più le forme.
- **Trascinare, spostare la vista e usare la rotella con un disegno pesante:** mentre ti muovi vedi subito il contorno della selezione che segue il mouse (o il disegno di prima spostato e ingrandito); il disegno preciso arriva appena ti fermi, e sempre al rilascio. Con i disegni normali non cambia niente: tutto si aggiorna a ogni movimento, come prima.
- **Gruppi grandi selezionati:** il contorno di un gruppo si disegna forma per forma (in un colpo solo era molto più lento) e l'alone attorno alla selezione resta uniforme anche dove due contorni sono vicini.
- **Disegni con più di 20.000 punti:** i contorni sono larghi 1 pixel invece di 1,25, le zone riempite hanno i bordi non smussati (stanno sotto il contorno) e la selezione è una linea piena senza alone. La differenza quasi non si vede, il lavoro per il computer è circa dieci volte meno.
- **Passare con il mouse sopra un gruppo di migliaia di forme** non ripassa più tutto il gruppo a ogni movimento: si guardano solo le forme vicine al puntatore. Il clic prende le stesse forme di prima.
- **Inizio e fine di un trascinamento più pronti** con tanti tracciati: la copia per *Annulla* legge i tracciati in blocco invece che un punto alla volta, e la barra delle misure non descrive più ogni forma selezionata quando deve solo scrivere quante sono.
- Misurato su un disegno di prova di 1500 tracciati curvi in una finestra larga come quella dei rapporti (2752 × 1014 al 125%), stesso computer: passare con il mouse da circa 1,6 secondi a movimento a meno di 20 millesimi; con il gruppo selezionato da oltre 10 secondi a meno di 20 millesimi; trascinare il gruppo da oltre 10 secondi a meno di 60 millesimi a movimento; ridisegnare tutto da fermi da 10 secondi a circa 0,2.
- **Da provare sul programma vero:** le prove automatiche girano senza schermo, dove il disegno provvisorio durante i movimenti è spento. Su uno schermo vero va guardato che trascinando un disegno pesante il contorno segua bene e che al rilascio tutto torni nitido. Se qualcosa non va, avviando FreeLaserCut con la variabile `FLC_NO_PLANE_CACHE=1` il piano torna a disegnarsi come nella 0.20.3 (e con `FLC_NO_PLANE_PREVIEW=1` resta veloce ma senza disegno provvisorio).
- Nuova prova automatica `tests/test_v204_piano_veloce.py` (120 controlli; Classica, Banco e schermo al 125%): l'immagine pronta è confrontata pixel per pixel con il disegno di prima dopo ogni tipo di modifica.

## 0.20.3 — 15/11/2026
Telecamera della testa e del piano che si scelgono sempre, calibrazione sempre rifacibile, schizzo del soggetto che parte da vuoto, foto ritagliate a forma (anche con una forma del disegno), anteprima del carattere sul testo vero, spaziatura delle lettere corretta.

**Telecamere: decidi tu quale è della testa e quale guarda il piano.** Nella 0.20.2, con una telecamera sola, FreeLaserCut la prendeva da solo come camera del piano e nell'elenco della camera della testa restava bloccata: non si poteva scegliere, e senza camera della testa aperta «Calibra» restava spento. Ora:
- in *Impostazioni → Camera della testa…* e nella scheda *Camera* **si possono scegliere tutte le telecamere collegate**. Se scegli per la testa quella che ora è la camera del piano, passa alla testa (e viceversa): negli elenchi è segnata «ora camera del piano» / «ora camera della testa»;
- la telecamera scelta per la testa **non viene più presa da sola per il piano**, e si riapre all'avvio anche se sul piano hai scelto «Nessuna telecamera» (prima il suo elenco restava vuoto finché non premevi ⟳ nella scheda Camera);
- nel riquadro della camera della testa c'è anche **⟳** per cercare di nuovo le telecamere, e una riga dice qual è la camera del piano; nella scheda Camera una riga dice qual è la camera della testa, con il collegamento per sceglierla o calibrarla;
- **«Calibra» si può sempre premere**, anche con una calibrazione già fatta (il pulsante diventa «Calibra di nuovo…»): se manca qualcosa (telecamera non scelta, laser non connesso) lo dice, invece di restare spento. Lo stesso per la calibrazione della camera del piano, e la vista della testa dice perché i suoi comandi sono spenti;
- una **calibrazione nuova non viene più scartata da sola**: se risulta meno precisa di quella di prima FreeLaserCut lo dice e chiede quale tenere (chi la rifà di solito ha spostato o rimesso a fuoco la camera).

**Testo: il carattere si prova prima di sceglierlo.** Con un testo selezionato apri l'elenco dei caratteri e passa con il mouse sui nomi (o scorri con le frecce): **il tuo testo, sul piano, si vede con il carattere su cui sei**. Cambia davvero solo quando fai clic su un nome, con un passo solo di Annulla; se chiudi l'elenco senza scegliere (Esc, clic fuori) il testo torna com'era.

**Spaziatura delle lettere e delle righe.** Sono nel pannello del testo, sotto il carattere: *Spaziatura lettere* (orizzontale, in mm, anche negativa) e *Spaziatura righe* (verticale; prima si chiamava «Interlinea», come la distanza fra le righe del laser). Corretta quella delle lettere:
- con i caratteri a linea singola, appena si usciva da 0 il testo **saltava** di qualche mm (su «Ciao mondo» alto 10 mm fino a 7 mm): ora ogni lettera avanza della sua larghezza vera più la spaziatura, e la riga si allunga esattamente di spaziatura × (lettere − 1);
- i testi **centrati o allineati a destra** si spostavano di mezza o di una spaziatura: ora il centro, o il lato destro, resta fermo;
- i testi salvati prima con una spaziatura diversa da zero **restano identici** a com'erano; prendono la spaziatura corretta se la riporti a 0 e la rimetti.

**Schizzo del soggetto: si può partire da vuoto** (richiesta di Evoluzione2). In *Prepara foto*, casella nuova **«Trova il soggetto da solo»** (accesa di partenza: tutto come prima). Spenta, il soggetto parte vuoto e resta **solo quello che dipingi con Tieni**, anche solo una parte di quello che la ricerca avrebbe trovato; Togli cancella, il Riquadro limita la zona, «Segui i bordi» allarga la pennellata alla parte attaccata, vicino al pennello. «Togli gli aiuti» torna alla partenza della casella scelta. Con la casella spenta e niente dipinto l'anteprima lo dice («Dipingi con Tieni il soggetto…») invece di mostrare un foglio bianco. La scelta si salva con la foto.

**Foto ritagliata a forma** (richiesta di Evoluzione2):
- in *Prepara foto → Forma*, oltre a rettangolo, ovale e angoli arrotondati: **cerchio, cuore, stella, nuvola, esagono**. Sono le stesse forme che si disegnano sul piano, la più grande che sta nella foto, al centro, con le loro proporzioni (un cuore non si schiaccia in una foto larga); «Bordi sfumati» vale anche per loro;
- **Ritaglia la foto con la forma** (menu *Disponi*, tasto destro, nel Banco in *Combina* e nel menu radiale): selezioni una foto e una forma chiusa che le sta sopra (una forma della galleria, un testo, un tracciato disegnato a mano) e la foto **si vede e si incide solo dentro la forma**, anche in negativo, con i retini e con la foto ruotata o specchiata. La forma resta come contorno sul livello che non si incide (per tagliarla basta metterla su un livello che esce) e va in un gruppo con la foto, così si spostano insieme. Hai modificato la forma? Seleziona il gruppo e ripeti il comando. **Togli il ritaglio** rimette tutto com'era: foto intera, gruppo separato, forma sul suo livello. *Prepara foto* funziona anche sul gruppo ritagliato e la sagoma resta al suo posto.

**Corrette:**
- nelle caselle **X, Y, L, A** della barra delle misure, da quando ci sono le freccette, la **prima cifra di un numero a tre cifre usciva tagliata** a sinistra («310.33 mm»); lo stesso per il raggio a due cifre e per gli angoli negativi. Ora ogni casella è larga quanto serve al suo numero, con il carattere del tuo sistema: nell'interfaccia classica anche quattro cifre o tre con il segno (il posto lo cede la scritta del tipo di forma, in fondo alla barra); nel Banco tre cifre, con le lettere un po' più vicine alle caselle, così nella barra entra quello che entrava prima;
- una **foto ruotata** (non di 90°) incisa **in negativo**, o con la luminosità alzata o il contrasto abbassato, accendeva il laser anche negli angoli del riquadro che la contiene, fuori dalla foto. Ora fuori dalla foto il laser resta spento. Le foto dritte, e quelle ruotate senza negativo né regolazioni, danno lo stesso G-code di prima;
- lo **Schizzo del soggetto** su una foto girata di 90° o 270° poteva uscire tutto scuro (un valore sbagliato nei conti dei toni).

## 0.20.2 — 15/11/2026
Calibrazione completa della camera della testa, la camera della testa che aiuta quella del piano, pausa fra un livello e l'altro, linee piatte che non restano più fuori dalla selezione.

**Calibrazione completa della camera della testa, una volta per tutte** (*Vista della testa → Calibrazione completa…*). Prende il posto della calibrazione col puntino. Serve solo un cartone (o compensato sottile) chiaro e piatto di circa 15 × 10 cm, centrato sotto l'ugello. FreeLaserCut fa una sola domanda nuova, se la camera sale e scende con il laser quando lo metti a fuoco, poi:
- incide un puntino di prova, lo trova e lo segue spostando la testa, come prima;
- controlla la luce sul cartone (troppo buio, troppa luce, riflessi, immagine con molto rumore) e che il cartone copra la zona della griglia, **prima di inciderla**: se qualcosa non va lo dice e si spreca solo il puntino;
- dal puntino capisce quanto si vede sul tuo materiale e sceglie potenza, misura dei puntini e passo della griglia per **la tua camera** (anche camere diverse dalla mia, strette o grandangolari); se il puntino si vede poco ne incide uno più forte, se si allarga troppo incide la griglia più delicata; una camera con meno di 4 pixel per mm viene detta troppo grossolana;
- incide la griglia, righe sfalsate con tre puntini grandi in tre angoli (1–2 minuti, con il tempo che manca), arrivando su ogni puntino sempre dalla stessa parte;
- la fotografa con la griglia in punti diversi dell'immagine, sempre a macchina ferma, con il laser spento e arrivando dalla stessa parte (il gioco delle cinghie non entra nella calibrazione: lo misura e lo dice a parte);
- controlla che la camera tenga l'inquadratura (due foto a 10 secondi: la **messa a fuoco automatica** e l'inquadratura automatica delle webcam la rovinerebbero; FreeLaserCut prova anche a spegnerla) e, alla fine, che tornando al primo punto l'immagine sia la stessa (**passi persi** o camera mossa);
- riconosce i puntini dalla loro posizione nello schema, non dall'aspetto (macchie, venature e bruciature storte non si confondono), dal centro verso i bordi; scarta i fotogrammi rovinati (due camere sulla stessa USB) e le zone dell'immagine coperte da pezzi della macchina (ugello, tubo dell'aria), che poi la foto a mosaico non usa;
- calcola **lente con due coefficienti e il suo centro vero, inclinazione della camera**, scala, rotazione, specchio e distanza fra laser e camera, tenendo da parte un puntino su cinque solo per controllare il risultato; un modello più complicato si usa solo se sui punti di controllo va davvero meglio;
- dice quanto è precisa, in mm e in pixel per la tua camera («errore massimo 0,03 mm»), oppure **perché è da rifare** (poca luce, puntini mancanti, cartone non piatto, camera che si è mossa). Una calibrazione da rifare non sostituisce quella di prima; se quella di prima è migliore sugli stessi punti di controllo resta quella, se sono quasi uguali scegli tu.

Con la camera fissata al carrello o al telaio (risposta *No*), alla fine ti chiede di sollevare il cartone di uno spessore noto e di rimettere a fuoco: così misura l'altezza della camera e nella vista della testa compare lo **spessore del materiale**, che corregge tutte le posizioni. Con *Non so* lo capisce da sola. Le calibrazioni fatte con la 0.20.0 continuano a funzionare finché non rifai quella completa. Il file della calibrazione nuova contiene anche i dati che sa leggere una versione precedente.

**Controlla la calibrazione** (10 secondi, laser spento): la testa si sposta di misure note e l'immagine deve spostarsi come previsto; se la camera è stata girata o è cambiata la scala, lo dice. **Con un puntino** (circa 20 secondi, su uno scarto) controlla anche la distanza fra laser e camera: incide un puntino e guarda se la camera lo vede dove se lo aspetta. È il controllo giusto dopo un urto, che sposta la camera senza cambiarne la scala. La calibrazione salvata vale anche solo con lo stesso modo di lettura della camera: se Windows la apre in un altro modo (che può tagliare l'immagine diversamente) chiede di ricalibrare.

**Foto del piano a mosaico più precisa:** ogni punto viene dalla foto in cui è più vicino al centro dell'immagine, con una sfumatura stretta nelle giunte (niente più linee doppie), con la lente e l'inclinazione corrette. Dove c'è qualcosa da riconoscere le foto si aggiustano fra loro di al massimo 1 mm, solo se la posizione giusta è una sola (il nido d'ape e la carta a quadretti non ingannano). Se le giunte non combaciano lo dice. Le zone dove nessuna foto arriva si vedono a righe, mai nere come se fosse materiale. La foto è a 4 pixel per mm (prima 2).

**La camera della testa aiuta quella del piano** (*Vista della testa → Allinea la foto della camera del piano*): con il materiale sul piano, la camera della testa guarda alcuni punti, li ritrova nella foto della camera in alto e la corregge. Così si sistemano insieme il piccolo errore della lente fra i punti della calibrazione, **lo spessore del materiale** (con la camera in alto un pezzo più alto si vede spostato) e la camera montata sul coperchio, che si sposta ogni volta che lo apri. Mai in silenzio: servono almeno 4 punti coerenti, il risultato dice di quanto sbagliava prima e di quanto dopo, e un materiale non piano non si corregge. Nel pannello Camera *Correzione dalla camera della testa* si spegne e si riaccende per vedere prima e dopo. La correzione vale per il materiale che c'era durante l'allineamento e si cancella quando rifai la calibrazione della camera del piano.

**Vista della testa** (richieste di Leone):
- **si raddrizza da sola** dopo la calibrazione: in alto il fondo della macchina, a destra X+, come il piano e come le frecce (con la camera montata capovolta prima «giù» andava in alto). Si può anche capovolgere in orizzontale o in verticale e ruotare di 90° a mano;
- **zoom con la rotella** sul punto sotto il cursore, spostamento trascinando con il tasto centrale o destro, doppio clic per tornare a tutta l'immagine; il clic sul video e il disegno sovrapposto tengono conto di zoom e rotazione.

**Stampa e taglia: crocetta dal centro camera.** Con la camera della testa calibrata, accanto a «La testa è sulla crocetta» c'è **«◎ Dal centro camera»**: porti il mirino sul centro della crocetta e la prendi da lì, senza dover prima portare il laser sul centro della camera.

**Togli la foto a mosaico dal piano:** pulsante nella vista della testa e voce nel menu *Visualizza*. Si può rifare quando vuoi.

**Pausa prima di un livello** (impostazioni del livello: *Fermati prima di questo livello*, con un messaggio facoltativo come «Gira il pezzo» e, se vuoi, la testa portata da parte). Finito il livello prima, la macchina si ferma con laser e aria spenti e compare una finestra con il messaggio, *Riprendi* e *Annulla il lavoro*; il resto del programma resta usabile. Nell'invio diretto la pausa la gestisce FreeLaserCut, uguale su tutte le schede; nei file G-code salvati (anche per la scheda SD) la pausa è `M0`, che si riprende con il pulsante di avvio della macchina: **provala prima a vuoto**, non tutte le schede la rispettano. Anche un G-code di un altro programma con `M0` si ferma e aspetta *Riprendi*. La stima del tempo non conta le pause e dice quante sono.

**Nome del file di nuovo leggibile nella barra in basso.** Nella 0.20.1 la scritta «File: …» si vedeva solo in parte, e per intero solo per qualche secondo dopo un messaggio. Ora, con il laser scollegato, la posizione della testa e la velocità (vuote) non tengono più spazio, e la scritta si legge intera; con il laser collegato tutte le scritte stanno al loro posto e, se lo schermo è stretto, si accorciano con «…» invece di allargare la finestra.

**Linee piatte nella selezione.** Selezionando con il rettangolo, le linee perfettamente orizzontali o verticali (e i punti) restavano fuori: spostando il disegno alcune linee restavano ferme (su un progetto di 818 forme, 40 linee). Ora entrano come le altre, anche nell'ingombro del disegno (Stampa e taglia, esportazione SVG, posizione del lavoro).

Provato sul simulatore con camere della testa inclinate, con lenti forti e centro spostato, capovolte e specchiate, con pezzi della macchina davanti, fotogrammi rovinati, venatura, macchie e luce non uniforme, camera fissa al carrello, messa a fuoco automatica, passi persi, buio, cartone troppo piccolo: la camera vera ritrovata entro 0,1 mm su tutta l'immagine (0,01 mm con una camera come la U20CAM). **Da provare sul Longer B1 vero.**

## 0.20.1 — 15/11/2026
Correzioni dai rapporti arrivati il 15/11.

**La finestra non esce più dallo schermo.** Con la 0.20.0, importando un file o aprendo un progetto, la finestra poteva allargarsi da sola oltre il bordo destro dello schermo: i pannelli a destra e gli ultimi menu in alto non si vedevano più, fino a chiudere il programma. Succedeva quando nella barra in basso compariva la scritta «File: …» (il file da cui vengono le forme selezionate), che chiedeva più spazio di quello che c'era. Ora quella scritta usa solo lo spazio libero e, se non basta, si accorcia con «…» (il nome intero resta nel suggerimento, passandoci sopra con il mouse).

**Air assist sulle schede Makerbase MKS DLC32.** Su queste schede (montate anche su tanti laser fatti in casa) l'aria si accende con **M7**, non con M8: ora i profili nuovi delle DLC32, riconosciute dalla scheda o scelte dall'elenco dei modelli, partono con M7, e il riconoscimento della macchina lo ricorda fra le note. Se la tua pompa non parte, il comando si cambia in *Macchina → Air assist* (M8, M7 o nessuno) e si prova con il pulsante *Aria*. La tua scelta ora resta anche se rifai *Riconosci la macchina → Applica*: prima tornava sempre a M8. Le altre macchine non cambiano.

**Nome del progetto e file importati.** In un progetto nuovo il nome viene dal primo file importato (per esempio *Pippo*). Ora, se poi cancelli tutte le forme di Pippo, il progetto prende il nome del primo file importato dopo che è ancora sul piano (per esempio *Pluto*), oppure torna «Senza titolo»: *Salva*, *Esporta SVG* e *Salva G-code* non propongono più il nome di un file che non c'è più, che si rischiava di sovrascrivere. *Annulla* riporta anche il nome. Le forme spostate su un altro piano o messe in un gruppo contano ancora. Quando salvi il progetto, il nome resta quello che hai scelto.

**Carverall JL9 nei modelli pronti** (venduto anche come *X1 Pro*: diodo da 20 W, area 300 × 300 mm; 68 modelli pronti). Area, potenza e velocità vengono dalla pagina ufficiale Carverall, il chip USB (CH340) e l'origine davanti a sinistra dal manuale. Se colleghi una scheda che non dice il produttore e ha un'area di 300 × 300 mm, il riconoscimento della macchina propone la JL9 insieme agli Atomstack Swift e lascia scegliere a te. Non ancora provato su una JL9 vera.

**Meno lavoro per il computer con la telecamera aperta.** Una telecamera USB che nessuno sta guardando (pannello Camera chiuso, nessuna immagine sul piano, nessuna calibrazione o guardia fiamme in corso) dopo 3 secondi smette di essere letta di continuo e riparte da sola appena serve, con un'immagine presa in quel momento. Sui computer meno potenti, e con due telecamere (piano e testa), il programma resta più leggero.

**Rapporti per l'assistenza più utili quando il programma è lento:** il rapporto dice quanto processore usa FreeLaserCut, quante volte la finestra si è fermata per più di 0,7 secondi (e la volta più lunga), quante forme ci sono nel progetto e quante immagini al secondo legge la telecamera. Il registro del programma segna dove si è fermata la finestra le prime 20 volte.

## 0.20.0 — 15/11/2026
La camera della testa, tracciati più puliti, disegno a mano libera e varie comodità.

**Camera della testa** (*Impostazioni → Camera della testa…* per sceglierla e calibrarla, *Laser → Vista della testa…* per usarla). Si sceglie la telecamera fissata alla testa; la camera del piano resta quella di prima e si usano insieme o da sole. La stessa telecamera non si può scegliere per tutte e due (nell'elenco dell'altra c'è, ma spenta). La camera della testa si legge a 1280 × 720, di preferenza in MJPG: con due camere sulla stessa USB serve meno banda.
- **Calibrazione automatica.** Prima di iniziare FreeLaserCut chiede **dove hai montato la camera rispetto al laser**: una croce di frecce come il piano sullo schermo (a destra, in alto, in diagonale…, al centro «non lo so») e la distanza in cm. Da lì sceglie da solo **dove incidere il puntino**, in un punto da cui poi la camera riesce ad andarci sopra (con la camera 6 cm a destra, per esempio, mai nei primi 6 cm a sinistra del piano): se serve ci porta la testa e ti chiede di controllare che sotto ci sia il cartone. Poi guarda il materiale a laser spento, incide un puntino di circa 2 mm (20% di partenza) e lo cerca partendo dalla parte giusta. **Quando lo trova te lo mostra cerchiato e chiede se è lui**: se no, lo porti tu nel video con le frecce e ci fai clic. Poi lo segue spostando la testa, misura anche **la lente** (i grandangoli M12 stringono i bordi dell'immagine: FreeLaserCut lo corregge) e lo porta da solo sotto il mirino. Impara così scala, rotazione, specchio, lente e distanza fra il laser e il centro della camera. La calibrazione vale per la distanza fra camera e materiale con cui è fatta: se la camera è fissata alla parte che sale e scende per il fuoco resta valida con ogni spessore, altrimenti va rifatta quando lo spessore cambia molto.
- **Vista della testa:** video dal vivo con mirino, righello in mm e il disegno sovrapposto. Un clic sul video porta lì il mirino.
- **Comandi:** *Laser sul centro camera*, *Camera sul punto del laser*, *Origine qui (centro camera)* (per riprendere un lavoro dallo stesso punto). Sul piano un quadratino verde acqua segna il punto sotto il mirino; nel menu del tasto destro (Classica) *Porta il laser qui* e *Porta la camera della testa qui*. Vicino al bordo la testa si ferma e dice quanto manca. Durante un lavoro questi comandi non muovono la testa.
- **Tavola da due angoli:** il mirino su un angolo della tavola (A) e su un altro angolo dello stesso lato (B). Con *Cerca l'angolo vicino al mirino* FreeLaserCut trova da solo il punto in cui si incontrano i due bordi (anche sul nido d'ape); se non lo trova usa il mirino e lo dice. La tavola si vede sul piano e *Appoggia la selezione sulla tavola* ruota il disegno come la tavola e lo mette nell'angolo A più il margine scelto, con un solo Annulla.
- **Foto del piano a mosaico:** la testa passa sopra la zona scelta (tutto il piano, attorno alla selezione o la tavola) a laser spento, la camera fa una foto in ogni punto e le foto, unite in scala 1:1, vanno sotto il piano come la foto della camera del piano.

**Le forme selezionate si vedono meglio** (da un rapporto del 14/11: «il tratteggio si vede male»). Il contorno della selezione non è più una linea tratteggiata sottile: è una linea piena del colore d'accento con un alone chiaro attorno, che si nota anche sulle forme del livello blu (prima avevano lo stesso colore della selezione). Con più di 400 forme selezionate resta solo la linea piena, perché il piano non rallenti.

**Nome dei file:** importando un file in un progetto nuovo (per esempio *Pippo.svg*) il progetto prende il suo nome: si vede nel titolo e viene proposto da *Salva*, *Esporta SVG* e *Salva G-code*, invece di «Senza titolo» e «disegno». Ogni forma importata ricorda **il file da cui viene**: selezionandola, nella barra in basso compare «File: Pippo.svg» (con forme di più file, il primo e quanti altri; l'elenco completo passando sopra con il mouse). Vale anche dopo aver salvato e riaperto il progetto, per i duplicati e dentro i gruppi.

**Schermata d'avvio:** il numero di versione si legge meglio, in arancio.

**Telecamere:**
- una telecamera collegata (o tolta) mentre FreeLaserCut è aperto viene trovata da sola, senza riavviare;
- la scritta «Cerco le telecamere…» non resta più ferma: se la ricerca non risponde lo dice e ⟳ torna a funzionare;
- la ricerca si ferma prima, dopo le telecamere che il sistema conosce: meno attesa all'avvio.

Provato sul simulatore con una camera della testa simulata (dritta, ruotata, capovolta, specchiata, con lenti grandangolari e fotogrammi in ritardo): scostamento ritrovato entro 0,1 mm. **Provato sul Longer B1 con una U20CAM** (15/11, versione di prova): 0,079 mm per pixel, scostamento X +61,9 Y +2,8 mm, precisione ±0,22 mm.

**Semplifica tracciati** (*Modifica → Semplifica tracciati…*, Ctrl+Alt+S, anche nel menu del tasto destro): ricostruisce i tracciati scelti con meno nodi, curve lisce e tratti dritti, senza scostarsi dall'originale più della **tolleranza** che scegli (da 0,01 a 5 mm, di partenza 0,1). Serve soprattutto dopo *Vettorizza immagine* e sui DXF fatti di migliaia di segmenti piccoli: i contorni seghettati diventano curve morbide.
- Dove la linea cambia direzione più dell'angolo scelto (*Spigoli vivi sopra*, di partenza 40°) resta uno spigolo.
- *Solo tratti dritti*: niente curve, solo segmenti; il file per la macchina diventa più corto.
- Anteprima sul piano mentre cambi i valori, con i nodi e i tratti di G-code prima e dopo e lo scarto più grande misurato. OK = un solo Annulla; Annulla della finestra = tutto com'era.
- Le linee aperte restano aperte e le chiuse chiuse; gli estremi e il punto di partenza del laser non si spostano; i fori restano fori. Un tracciato che non migliorerebbe resta com'è. Funziona anche dentro i gruppi e sulle forme ruotate, stirate o specchiate. Rettangoli, ellissi e testi restano come sono (prima *Converti in tracciato*).
- Con tolleranze molto piccole le curve possono dare **più** righe di G-code dei segmenti di partenza: la finestra lo mostra, e *Solo tratti dritti* le riduce sempre.

**Allinea e Distribuisci sui nodi:** con lo strumento Nodi e dei nodi scelti, i comandi *Disponi → Allinea* e *Distribuisci* lavorano sui nodi invece che sulle forme (per esempio per mettere in fila dei punti o raddrizzare un lato). Allinea serve almeno due nodi, Distribuisci tre (il primo e l'ultimo restano fermi). Le maniglie delle curve seguono il loro nodo, un solo Annulla, la scelta dei nodi resta. Anche nel menu del tasto destro dello strumento Nodi. Senza nodi scelti tutto funziona sulle forme come prima. Due nodi uno dopo l'altro portati nello stesso punto diventano uno solo.

**Mano libera** (strumento nuovo, tasto **H**, dopo *Linee e curve*): premi e trascina, il tratto segue il mouse o la penna e al rilascio diventa un tracciato levigato sul livello corrente. Finisci sul punto di partenza per chiudere la forma. Esc o il tasto destro durante il tratto lo annullano; un clic senza trascinare non disegna niente. Il primo punto si aggancia come negli altri strumenti (Alt no). Doppio clic sull'icona per disegnare più tratti di fila. Un tratto che parte dall'estremo di una linea non la prolunga: si uniscono dopo con lo strumento Nodi (J).

**Freccette nei campi X, Y, L, A, R e rotazione** della barra in alto: due triangolini discreti dentro il bordo destro del campo. Un clic cambia di 0,1 (mm o gradi), con Maiusc di 1, tenendo premuto ripete. Il passo si cambia nelle *Preferenze*. Tastiera e rotella restano come prima.

**DXF scritti male** da alcuni programmi, con valori vuoti (l'errore «Invalid tag (code=62, value="")»): ora si importano lo stesso, con un avviso.

**Piani di lavoro:** ogni piano ricorda il suo zoom e la sua posizione. *Sposta la selezione su un altro piano* anche dal menu del tasto destro (interfaccia classica).

**G-code con il fine riga di Windows (CRLF)**, a scelta nelle *Preferenze* → *Lavoro*, per le schede e i programmi che lo chiedono.

**Guida:** corrette le schede di *Allinea*: il riferimento è il bordo della selezione (o la forma bloccata), non l'ultima forma selezionata.


## 0.19.5 — 14/11/2026
Nodi, movimento della testa con il joystick, Stampa e taglia per tutti.

**Strumento Nodi: più nodi insieme e unione di due nodi.**
- Si vedono i nodi di **tutte le forme selezionate**, non solo della prima.
- **Più nodi selezionati:** Ctrl+clic (o Maiusc+clic) aggiunge o toglie un nodo, un rettangolo trascinato sul vuoto prende i nodi dentro, Ctrl+A li prende tutti, Esc toglie la scelta (di nuovo Esc: torna a Selezione). Spostamento, elimina (D) e morbido/angolo (S, C) valgono per tutti i nodi selezionati, con un solo Annulla. Le maniglie si vedono quando il nodo selezionato è uno.
- **Unire due nodi:** selezionati due estremi di linee aperte, **J** li fonde in un punto solo a metà strada, **Maiusc+J** li collega con un tratto dritto lasciandoli dove sono. Se sono i due estremi della stessa linea, la chiude; se sono di due forme, diventano una forma sola sul livello del primo nodo selezionato. Anche nel menu del tasto destro (*Unisci nodi*, *Collega nodi*). Con nodi che non sono estremi aperti non fa niente e lo dice.
- Con una forma e un nodo solo tutto resta come prima (trascinare un estremo sull'altro li unisce ancora; *Unisci estremi*, Alt+J, invariato).

**Scheda Movimento: Puntino e Lucciola al centro delle frecce, e il joystick.**
- Al centro della croce delle frecce ci sono **Puntino** (tieni premuto) e **Lucciola** (resta accesa): sono gli stessi della scheda Laser, con la stessa potenza, gli stessi avvisi e lo stesso spegnimento automatico. *Vai a X0 Y0*, che stava al centro, è passato nella colonna di destra. Frecce e passi restano come prima. Anche nel Banco.
- **Joystick virtuale:** sotto le frecce l'interruttore *Frecce | Joystick*. Tieni premuta la manopola e trascinala: la testa va in quella direzione, più veloce più la allontani dal centro (fino alla *Velocità jog*), e si ferma quando la lasci. Al centro c'è una piccola zona morta. Sulla scheda sono tanti piccoli spostamenti (al massimo due in attesa), tagliati al bordo dell'area; la testa si ferma anche con Esc, se FreeLaserCut perde il primo piano o se la macchina non è più pronta. Provato sul simulatore, non ancora su un laser vero: via Wi-Fi può rispondere meno pronto che via USB.

**Stampa e taglia per tutti** (prima era fra le funzioni in prova, dietro il codice): nel menu *Strumenti*. Per portare la testa sulle crocette ora ha lo stesso sistema della scheda Movimento, con i passi fino a 50 mm, Puntino e Lucciola al centro e il joystick. Il Rilievo 3D resta in prova.

**Nesting manuale: la finestra si nota.** Si apre sopra i pannelli di destra ma ne sporge un po' a sinistra, sul piano, invece di stare tutta sopra i pannelli e confondersi con loro.

**Aiuto → Scorciatoie da tastiera rifatto:** una finestra con la ricerca, una scorciatoia per riga con il tasto in grassetto, sezioni con un titolo. Ci sono anche i tasti nuovi dei nodi e quelli per muovere la testa.

**Sculpfun E1:**
- riconosciuta dalla scritta che manda la scheda («Sculpfun E1», letta nel firmware ufficiale 1.0.5), anche se l'area di lavoro non torna (in quel caso avvisa di controllare $130 e $131);
- con una E1 la *Libreria materiali* usa la **tabella ufficiale Sculpfun** della E1 (incisioni e tagli per 12 W, Pro 21 W e infrarosso) al posto della stima dalla tabella Longer: valori di partenza, non provati con FreeLaserCut.

**Riconosci la macchina → Applica** non perde più le scelte fatte per la stessa macchina: angolo dello 0, assi provati con le frecce e piano ruotato restano com'erano.

## 0.19.4 — 14/11/2026
Un modello nuovo nel catalogo.

**Sculpfun E1 fra i modelli pronti (67 in tutto).** La serie E1 è un laser chiuso con struttura CoreXY, telecamera nel coperchio e homing. Tre voci, una per modulo laser: **Sculpfun E1 12W**, **Sculpfun E1 Pro 21W** e **Sculpfun E1 3W IR** (il modulo infrarosso IR3). Le versioni «Dual» sono la stessa macchina con il modulo infrarosso nella scatola: i moduli si montano uno alla volta, quindi si sceglie la voce del modulo montato.
- **Già impostati scegliendo il modello:** area 400 × 320 mm (X è il lato lungo), 36.000 mm/min (i 600 mm/s dichiarati), accelerazione 1000 mm/s², spot 0,04 × 0,06 mm (12 W), 0,06 × 0,08 mm (Pro) e 0,03 × 0,03 mm (infrarosso), 115200 baud. Collegando la macchina, area, velocità e buffer si rileggono dalla scheda come sempre.
- **Riconosciuto da solo.** *Riconosci la macchina* propone «Sculpfun E1 12W» quando la scheda dice un'area di 400 × 320 mm, anche se non dichiara la marca, e avvisa che il modulo montato non si legge dalla scheda: chi ha il Pro o il modulo infrarosso sceglie quella voce nell'elenco.
- **La nota del modello dice cosa serve per partire:** chiavetta USB di sicurezza inserita, fungo di emergenza sbloccato, coperchio chiuso, driver CH340; la telecamera ha un cavo USB suo e si sceglie nel pannello Camera; la luce interna si abbassa dalla console con `$light/duty=200` (da 0 a 1000) se abbaglia la calibrazione; i dati della rete Wi-Fi della macchina.
- **Wi-Fi:** la rete propria «Sculpfun E1» è riconosciuta dalla procedura *Collegamento Wi-Fi del laser* (stessa password e stesso indirizzo delle altre schede: 12345678 e 192.168.4.1).
- **Da sapere:** il rullo e il mandrino Sculpfun sull'E1 girano sull'asse A, mentre il rotativo di FreeLaserCut usa l'asse Y: non li comanda. Il passaggio da un modulo all'altro è una scelta del modello, non un comando.
- **Fonti:** pagine ufficiali Sculpfun (area, velocità, potenze, spot), guida ufficiale della serie E1 (moduli, telecamera, luce, rete), e per le impostazioni di fabbrica della scheda la tabella pubblicata da diode-laser-wiki.com, che non è una fonte Sculpfun.
- **Non provato su una E1 vera.** L'angolo dell'homing non è scritto in nessuna fonte: lo 0 resta davanti a sinistra finché la configurazione guidata non dice altro, ed è la prima cosa da fare alla prima connessione. Non provati nemmeno la telecamera e il Wi-Fi di questa macchina.

## 0.19.3 — 14/11/2026
Dai rapporti degli utenti: l'angolo dell'homing. Più quattro cose decise con chi usa il programma.

**L'angolo dell'homing non è sempre davanti a sinistra (rapporti del 13 e 14/11: OMTech K40 Plus e Creality Falcon A1).**
- **A fine lavoro la testa torna dove fa l'homing la tua macchina.** Con le coordinate assolute, finito il lavoro la testa andava sempre nell'angolo davanti a sinistra, anche sulle macchine che hanno lo 0 altrove: sul K40 del rapporto (homing dietro a sinistra) finiva nell'angolo opposto, con `G0 X10 Y190`. Ora va a 10 mm dall'angolo dell'homing: su quel K40 `G0 X10 Y10`. Sulle macchine con lo 0 davanti a sinistra (Longer B1 e la maggior parte dei laser a diodo) non cambia niente.
  - Con le schede che contano in negativo (GRBL classico) l'angolo giusto dipende dal verso dell'homing (`$23`): FreeLaserCut lo usa se l'ha letto dalla scheda; se non lo conosce resta davanti a sinistra, come prima.
- **Configurazione guidata: l'angolo che indichi adesso vale.** Se gli assi risultavano già «provati con le frecce», l'angolo scelto dopo veniva ignorato senza dirlo: sul Falcon A1 del rapporto lo 0 tornava sempre davanti a sinistra anche scegliendo «dietro a sinistra». Ora gli assi seguono l'angolo indicato, quelli che cambiano tornano «da provare» e la finestra lo dice; la prova delle frecce fatta dopo ha sempre l'ultima parola.
- **Il pallino verde dello 0 sul piano è nell'angolo dell'homing**, non più sempre in basso a sinistra.
- **Non provato su quelle due macchine**: le correzioni vengono dai dati dei rapporti (profilo e impostazioni della scheda).

**Piano mostrato ruotato di 90° (chiesto da un'utente con un laser 400 × 920 mm).** Chi ha una macchina con un lato molto più lungo dell'altro può vedere e disegnare il piano con il lato lungo in orizzontale, per esempio per le scritte.
- Si sceglie nella **Configurazione guidata della macchina**, in un passo nuovo dopo assi e punto zero: «Non ruotato (consigliato)», «Ruotato a sinistra», «Ruotato a destra», con un disegnino che mostra dove finiscono lo 0 e gli assi X e Y. Lo stesso passo dice che di norma non serve.
- **Cambia solo da dove guardi il piatto.** Assi, punto zero, frecce della prova e file restano quelli della macchina. È una rotazione vera, mai uno specchio: le scritte non escono rovesciate.
- **I progetti restano nelle coordinate della macchina**: un progetto fatto «in verticale» si apre già girato nel verso giusto, e salvandolo il file non cambia. Chi lo apre con il piano non ruotato (o con una versione precedente) lo vede com'era. Anche il file del profilo tiene l'area della macchina.
- I disegni importati (SVG, DXF, immagini) entrano dritti come li vedi; per quelli fatti nell'altro verso c'è **File → Importa ruotato di 90°**. L'SVG esportato esce come lo vedi.
- Sul piano due freccette dicono dove vanno gli assi X e Y della macchina. Le frecce del movimento seguono lo schermo. Nel pannello Macchina l'area resta quella della macchina.
- **Da sapere con il piano ruotato:** le righe di riempimenti e immagini seguono lo schermo, quindi corrono lungo l'asse lungo della macchina (per i riempimenti «Angolo di scansione» a 90° le rimette sull'altro); il rotativo non si può usare (il lavoro lo dice ed esce senza); la calibrazione della telecamera va rifatta dopo aver cambiato orientamento; cambiando orientamento la cronologia di Annulla del disegno aperto si azzera.
- **Non provato su un laser vero.** Sul simulatore un lavoro con il piano ruotato brucia nel punto giusto e torna vicino allo 0.

**Casella «Cerca un comando» nella barra in basso (interfaccia classica).** La ricerca dei comandi non è più una finestrella da aprire: è una casella sempre visibile accanto a «Griglia».
- Un clic, **Ctrl+F** o **F3** portano lì. Le proposte si aprono verso l'alto, la migliore in cima; frecce per scorrere, Invio esegue, Esc chiude. Con la casella vuota compaiono gli ultimi 6 comandi usati.
- Sulle finestre strette resta solo una lente, che si allarga mentre scrivi: i messaggi della barra non perdono spazio.
- Nel Banco la ricerca resta la finestrella di sempre.

**Windows 10 troppo vecchio: adesso viene detto.** FreeLaserCut funziona da Windows 10 versione 1809 in poi (o Windows 11). Su un Windows 10 mai aggiornato (visto: build 10240, del 2015) non partiva e l'unica traccia era un errore tecnico. Ora all'avvio una finestra dice che Windows va aggiornato e come farlo.

**Fissato sulla barra delle applicazioni di Windows tiene la sua icona.** Fissando FreeLaserCut aperto compariva l'icona di Python, e quell'icona poteva non riaprire il programma. Ora FreeLaserCut dice a Windows come rilanciarlo e con quale icona. Chi l'aveva già fissato deve togliere l'icona vecchia e fissarlo di nuovo.
- **Non provato su un Windows vero prima della pubblicazione**: lo controlla la prova di avvio su GitHub («barra di Windows: ok»).

Prove automatiche nuove: `tests/test_v193_piano.py` (90 controlli in Classica, 86 nel Banco), `tests/test_v193_avvio.py` (45), `tests/test_v193_cerca.py` (42 in Classica, 2 nel Banco).

## 0.19.2 — 13/11/2026
Correzione al Wi-Fi dopo la prova su un Longer B1 vero.
- **Laser Longer (firmware LGT): ora la procedura Wi-Fi li porta davvero in rete.** Sul B1 la procedura scriveva nome e password, riavviava la scheda e dopo 30 secondi diceva «Non so se si è collegata»: la scheda ripartiva con il Wi-Fi spento. Su quella scheda il Wi-Fi si accende con un'impostazione, `$50` (0 = spento, 2 = rete di casa), mentre il comando che FreeLaserCut mandava («rete di casa») riceve «ok» ma non accende niente. Adesso, quando dopo il riavvio la scheda dice «WiFi Off», la procedura manda anche `$50=2`: la scheda si collega subito e la procedura le chiede l'indirizzo. Una volta in rete ci resta: alla riaccensione si ricollega da sola.
  - Questo viene dalle risposte di **un solo** B1 (firmware LGT V1.2.3): il produttore non lo documenta. Gli altri valori di `$50` non sono noti e non vengono mai scritti.
- **Password o rete sbagliata sul Longer: adesso viene detto.** La scheda prova per 40 secondi e poi scrive «Wifi Connection failed»; la procedura aspettava 30 secondi e si fermava prima, con «Non so se si è collegata». Per le Longer ora aspetta 50 secondi e mostra «Il laser non è entrato nella rete» con le cause probabili, dicendo che la scheda ha lasciato il Wi-Fi spento (non torna a una «rete propria» come le altre).
- Riconosciuti i messaggi di queste schede: «Wifi Connecting...», «Wifi Connected» (senza indirizzo), «Wifi Connection failed», «WiFi Off».
- Se la scheda non scrive nessun messaggio e allo scadere dell'attesa non ha un indirizzo, sulle Longer la procedura prova `$50=2` prima di arrendersi. La frase «non ha detto niente in … secondi» ora dice i secondi veri.
- **Da sapere:** «Spegni il Wi-Fi della scheda» sul Longer non è ancora stato provato su una scheda vera.
- Nuova prova automatica `tests/test_v192_wifi.py` (42 controlli, Classica e Banco), con una scheda finta che si comporta come quel B1.

**Schede che non conoscono il comando G55 (visto su un OMTech K40): con le coordinate assolute il lavoro non resta più fermo.** Dal rapporto di un utente: partendo «dalla posizione attuale» tutto funzionava, con le coordinate assolute «nessun errore, ma il laser resta fermo».
- Su quella scheda il comando `G55`, che FreeLaserCut usa per le coordinate assolute, a volte viene rifiutato con un errore e a volte non riceve nessuna risposta: il lavoro restava in pausa, oppure fermo senza dire niente. La correzione della 0.18.15 se ne accorgeva solo se l'errore arrivava durante la verifica; su questa scheda in verifica arriva solo il silenzio.
- **Nella verifica**: se la scheda smette di rispondere proprio su `G55`, FreeLaserCut capisce che è quel comando, rifà il lavoro senza, lo verifica di nuovo e lo avvia.
- **Nel lavoro avviato senza verifica**: se la scheda rifiuta `G55`, o tace su quella riga per 4 secondi, il lavoro viene fermato subito (prima di incidere: `G55` sta nell'intestazione), il profilo della macchina viene segnato «senza G55» e una finestra lo dice. Premendo di nuovo Avvia il lavoro parte senza quel comando. Non riparte da solo.
- Un file G-code esterno che usa `G55` viene fermato allo stesso modo, con un messaggio suo.
- **Non provato su quella macchina**: non si sa ancora se, tolto `G55`, la scheda accetta tutto il resto.
- Nuova prova automatica `tests/test_v192_g55.py` (37 controlli, Classica e Banco).

**MakerHub per tutti, barra di sinistra con il pulsante «Strumenti».**
- **Gli strumenti di MakerHub non sono più fra le funzioni in prova**: si vedono e funzionano senza codice. MakerHub è un servizio esterno (maker-hub.it, serve un loro account): FreeLaserCut apre il loro sito nel browser e, se lo vuoi, riceve su questo computer i disegni mandati con il loro pulsante «Manda a FreeLaserCut». La ricezione si accende solo quando apri gli strumenti (o metti la spunta), ascolta solo questo computer e accetta disegni solo dal sito di MakerHub. Rilievo 3D su tavola e Stampa e taglia restano in prova.
- Nell'interfaccia classica, sotto «Posiziona laser» e un po' staccato, c'è un pulsante nuovo **Strumenti**: un clic apre l'elenco degli strumenti del menu Strumenti che non servono a disegnare a mano (forma con misure esatte, codice QR o a barre, testo su tracciato, puzzle, scultura, testo variabile, foto, vettorizzazione).
- **MakerHub con un comando solo**: le quattro voci Dima Lab, Forma Lab, Hinge Lab e Split Lab aprivano tutte la stessa pagina del loro sito, dove lo strumento si sceglie comunque dopo. Ora c'è un comando solo, **Strumenti MakerHub**, con il loro logo: nel menu Strumenti e, nella barra di sinistra, subito sotto il pulsante Strumenti. «MakerHub: ricevi qui i disegni» resta nel menu Strumenti.
- Nuova prova automatica `tests/test_v192_strumenti.py` (40 controlli in Classica, 31 nel Banco).

**Catalogo: Acmer P2 (10, 20 e 33 W)** fra i modelli pronti, chiesto da un utente: ora sono 64.
- Dal profilo ufficiale Acmer per il P2: area 420 × 400 mm (X il lato lungo), 115200 baud, accelerazione 3000 mm/s², **aria assistita comandata con M7** invece del solito M8 (già impostata scegliendo il modello). Dalla pagina ufficiale: fino a 30.000 mm/min, spot 0,06 × 0,08 mm per il 10 W e 0,08 × 0,10 mm per il 20 e il 33 W.
- Collegando una scheda Acmer con l'area 420 × 400, FreeLaserCut propone le tre P2 da scegliere (la potenza non si legge dalla scheda). Con il kit di estensione (420 × 800) l'area vera si legge dalla scheda con «Leggi dalla macchina».
- **Non provato su una P2 vera**: Acmer non dichiara se la scheda accetta tutti i comandi che FreeLaserCut usa; se ne rifiuta uno, il programma se ne accorge alla prima verifica.
- Nuova prova automatica `tests/test_v192_acmer_p2.py` (28 controlli).

**Dall'analisi critica di tutto il programma** (interfaccia, praticità d'uso, codice): difetti trovati provando FreeLaserCut nelle due interfacce e a varie misure di schermo, corretti insieme.
- **Corretto: lo Stop da tastiera non funzionava.** La scorciatoia era scritta con un nome di tasto che non esiste (la guida diceva «Ctrl+Pausa», ma il tasto non faceva niente). Ora **Ctrl+Pausa** ferma davvero il lavoro, e c'è anche **Maiusc+Esc**, per le tastiere senza il tasto Pausa (quasi tutti i portatili). Esc da solo continua a chiudere strumenti e finestre.
- **Banco sugli schermi piccoli** (1366 × 768, e i portatili Full HD con Windows al 150%, che ne hanno ancora meno). La colonna destra non ci stava: i pulsanti si accavallavano e quello arancione di avvio finiva fuori dallo schermo; l'isola degli strumenti andava sotto quella dello zoom. Ora le due spunte di sicurezza e il pulsante di avvio sono sempre in vista; se lo schermo è basso scorrono i quattro passi sopra. Le isole in basso non si sovrappongono più (su una finestra stretta sparisce prima la scritta con il nome dello strumento).
- **Banco: il pulsante di avvio non cambia più posto.** Selezionando una forma comparivano le Proprietà sopra il percorso «Dal disegno al pezzo», che scendeva di quasi 200 pixel e risaliva deselezionando. Ora il percorso è appoggiato in basso e resta fermo; le Proprietà compaiono nello spazio sopra. «Guardia fiamme…» e «Controllo dal telefono…» stanno dopo il quarto passo.
- **Banco: barra della selezione più piccola.** Non è mai più larga dello spazio fra gli strati e la colonna destra (sugli schermi piccoli copriva gli uni e l'altra): le misure che non entrano stanno dietro la freccetta «›». La riga dei comandi (Duplica, Allinea, Combina…) si richiude con la freccetta a destra, e sugli schermi bassi parte richiusa: resta una riga sola e il piano si vede meglio. La scelta viene ricordata; i comandi restano tutti nel menu radiale (tasto destro) e nella ricerca.
- **Lavori con migliaia di tracciati: preparazione molto più veloce, e «fori prima» vale sempre.** L'ordine dei tagli confrontava ogni tracciato con tutti gli altri ricalcolando ogni volta l'area: 2000 tracciati richiedevano una decina di secondi, ora due decimi. **Oltre i 3000 tracciati in un livello i fori non venivano più tagliati prima del loro contorno, senza avviso** (il pezzo poteva cadere prima dei tagli interni), e la compensazione del kerf trattava i fori come contorni esterni: i due limiti non ci sono più. Fino a 3000 tracciati l'ordine è identico a prima.
- **Preparando un lavoro lungo la finestra non si blocca più.** Con foto molto grandi o migliaia di forme Windows scriveva «non risponde». Ora, dopo un attimo, compare «Preparo il lavoro…» con **Annulla**: annullando resta il lavoro di prima. I lavori normali non la vedono mai.
- **Libreria materiali adattata alla potenza del tuo laser (stima).** La tabella è per il Longer B1 40W, ma i modelli pronti sono 64. Con un altro laser la libreria propone valori adattati alla sua potenza ottica (stessa energia per millimetro: più potenza in percentuale; arrivati al 100%, più lento; sotto i 100 mm/min, più passate) e lo dice in ogni voce. Se il profilo ha una forbice («20–40 W») chiede la potenza, una volta sola, e la ricorda per quella macchina. Le voci tue (★) non vengono toccate e con il B1 40W non cambia niente.
  - È una stima fatta sui numeri: **non è stata provata su laser diversi dal B1 40W**. Fuoco, punto e materiale contano quanto la potenza: prima del pezzo buono serve il test materiale.
- **Ricerca dei comandi anche nell'interfaccia classica**: **Ctrl+F** o F3 (anche *Aiuto → Cerca un comando…*), come nel Banco. In tutte e due, senza scrivere niente, in cima ci sono i comandi usati per ultimi.
- **Preferenze** (*Impostazioni → Preferenze…*, **Ctrl+,**; nel Banco dalla ⚙). Una finestra sola, con la ricerca, per le regolazioni che si fanno una volta e che erano sparse fra tre menu e il pannello Laser: macchina, lavoro, interfaccia, aggiornamenti. Non sposta e non duplica niente: ogni riga è lo specchio di una voce di menu o di una spunta di un pannello, e cambiando di qua cambia anche di là.
- **Menu Laser riordinato**: prima i comandi di tutti i giorni, in fondo, sotto il titolo *Configurazione della macchina*, le regolazioni da fare una volta (stesse voci, stesso menu). *Salva G-code* ed *Esegui un file G-code* restano solo nel menu File, e nella Classica le opzioni di vista non sono più ripetute sotto Impostazioni (nel Banco sì: lì il menu Visualizza non c'è).
- **Classica: il pannello Laser non viene più tagliato a destra.** La riga di connessione era più larga del pannello (su Windows i nomi delle porte sono lunghi) e con lei finiva tagliato tutto il pannello: lo stato si leggeva «Disconnes…» e il pulsante *Altro* restava fuori. Ora la casella della porta si stringe (il nome intero è nell'elenco) e, se proprio non c'è posto, lo stato scritto lascia il posto ai pulsanti. *Inverti l'asse X / Y* non sono più in mezzo alle opzioni del lavoro: stanno in fondo al pannello, sotto *Orientamento della macchina*.
- **Tema chiaro: la riga selezionata si legge.** Nella tabella dei livelli e negli elenchi il testo della riga selezionata usciva bianco su azzurro chiaro.
- **Versioni in anteprima, per chi le vuole** (*Aiuto → Ricevi anche le versioni in anteprima*, spenta di partenza). Chi la spunta riceve anche le versioni pubblicate come anteprima; tutti gli altri solo quelle stabili, come sempre. Serve a far uscire le correzioni rapide per chi collauda senza proporre un aggiornamento al giorno a tutti.
  - Per chi pubblica: il tag `vX.Y.Z` è una versione per tutti (come prima); il tag `vX.Y.Z-pre` la pubblica su GitHub come anteprima, una volta aggiornato il file `.github/workflows/installatore.yml` (quattro righe). **La parte su GitHub non è ancora stata eseguita**: la prima anteprima dirà se va.
- **Errori che prima sparivano.** In alcuni punti un errore veniva ignorato senza lasciare traccia (il salvataggio automatico che non riesce, lo Stop della guardia fiamme, lo spegnimento del laser alla chiusura della porta, le telecamere, gli appunti). Ora lasciano una riga in `flc_ignorati.log`, che entra nel rapporto per l'assistenza. Nessun messaggio in più a schermo.
- Pulizia: tolta dal programma la finestra della versione 0.1, che non era più usata (circa 600 righe).
- Prove automatiche: nuova `tests/test_v192_analisi.py` (oltre 370 controlli: Classica, Banco a quattro misure di schermo, tema chiaro), con quattordici guasti messi apposta per controllare che le prove se ne accorgano; `tests/INDICE.md` elenca tutte le suite per area e si rigenera da solo.
- **Non provato**: Windows vero e laser vero (tutto è stato provato senza schermo, con il simulatore, nelle due interfacce). Sul Banco conviene dare un'occhiata su un portatile.

## 0.19.1 — 12/11/2026
Correzioni al Wi-Fi dopo la prima prova su un laser vero (un Mecpow di un utente, che ha mandato i rapporti).
- **Corretto: il laser collegato via Wi-Fi cadeva dopo circa 5 secondi** («Connessione persa: la scheda ha chiuso il collegamento»). A ogni collegamento FreeLaserCut cerca le telecamere, e cercava anche una telecamera di rete all'indirizzo del laser sulla porta 8080 (quella dei Creality Falcon). Sulle schede Makerbase, Longer e Mecpow la 8080 è la porta dei comandi e accetta un collegamento solo: all'arrivo del secondo la scheda chiudeva il primo. Il difetto c'era dalla 0.18.1. Ora sull'indirizzo e la porta a cui è collegato il laser FreeLaserCut non manda più niente: né la ricerca, né una telecamera di rete scelta a mano (viene chiusa, e lo stato dice perché), né «Trova il laser in rete». Chi aveva rimediato scegliendo «Nessuna telecamera» può rimettere la sua.
- **Corretto: «È in rete, ma non accetta i comandi» era falso.** Il controllo finale della procedura Wi-Fi smetteva di ascoltare alla prima risposta della scheda, che su una scheda vera è un «ok» a vuoto, e non la riconosceva. Lo stesso controllo serve a «Trova il laser in rete» e a ritrovare il laser all'avvio quando ha cambiato indirizzo: su una scheda vera non funzionavano nemmeno quelli.
- **Laser Mecpow (scheda «THMG LS WIFI»): ora la procedura li porta nella rete di casa.** Questa scheda accetta nome e password, ma al riavvio torna alla sua rete propria finché una sua impostazione, `$wifi`, vale 0. La procedura ora la legge e scrive anche `$wifi=1`. In rete la scheda non scrive «Connected with…»: appena FreeLaserCut vede partire i servizi di rete le chiede l'indirizzo, senza aspettare 30 secondi, e usa la porta che la scheda dice di aver aperto.
  - Questo viene dalle risposte di **un solo** Mecpow (firmware del 30/01/2026): il produttore non lo documenta. Su altre schede Mecpow potrebbe andare diversamente; il valore di `$wifi` per «Wi-Fi spento» non è noto e non viene mai scritto.
- **Nuovo esito «La scheda non ha provato a collegarsi».** Quando la scheda accetta tutto ma al riavvio riaccende subito la sua rete, senza nemmeno un tentativo, la procedura non dà più la colpa a password, 5 GHz o segnale: dice che quella scheda attiva la rete di casa in un modo che FreeLaserCut non conosce, e di mandare un rapporto.
- La frase delle porte provate non le ripete più («né sulla porta 8080 né sulle porte 8080 e 23»).
- Nuova prova automatica `tests/test_v191_wifi.py` (54 controlli, Classica e Banco), con una scheda finta che si comporta come quel Mecpow e una porta dei comandi finta che, come quella vera, chiude il collegamento quando ne arriva un secondo.

## 0.19.0 — 12/11/2026
- **Doppio clic su uno strumento di disegno = strumento bloccato.** Con un doppio clic su *Linee e curve*, *Rettangolo*, *Ellisse*, *Poligono*, *Stella* o *Forme* (o premendo due volte di fila il suo tasto) lo strumento resta attivo dopo ogni forma: ne disegni quante vuoi senza ricliccarlo. Un cartellino accanto al cursore dice «bloccato · Esc per finire». Il blocco finisce con **Esc** o scegliendo un altro strumento. Con il clic singolo tutto resta com'era: disegnata una forma si torna a *Selezione*.
- **Linguette dei piani di lavoro più leggibili.** La scritta del piano attivo («Piano 1») sul piano chiaro usciva chiara su bianco: il colore deciso per le linguette veniva coperto da quello del tema. Ora il piano attivo è scritto scuro e in grassetto (bianco sul piano scuro) e gli altri piani in un grigio ben leggibile ma diverso.
- **Un tentativo per chi ha un PC con un processore di prima del 2011 circa** (due persone con Windows 10 a 64 bit hanno segnalato che il programma non parte; la causa non è ancora confermata, mancano i loro registri). Una delle librerie di FreeLaserCut, NumPy, nelle versioni recenti dà per scontate istruzioni del processore (SSSE3, SSE4.1, SSE4.2) che i processori più vecchi, come Intel Core 2 e AMD Phenom II / Athlon II, non hanno: lì il programma si chiuderebbe di colpo all'avvio. Ora all'avvio FreeLaserCut guarda il processore e, **solo su quei PC**, usa una versione precedente di NumPy che l'installatore per Windows porta in una cartella a parte. **Sui PC normali non cambia niente.** Le istruzioni del processore finiscono anche in testa ai registri d'avvio (`flc.log`, `flc_crash.log`) e nella prova di avvio, così il prossimo registro che arriva dice subito se è questo il caso.
  - Non provato su un processore davvero senza SSE4.2, né su Windows: sul PC di sviluppo si è solo verificato che FreeLaserCut funziona con quella NumPy e che lo scambio avviene. Su GitHub la prova dell'installatore forza le librerie compatibili e controlla che il programma si apra. Non è detto che basti: anche altre librerie potrebbero volere un processore più recente, e la causa dei due casi potrebbe essere un'altra.
  - La versione per Linux (AppImage) per ora non porta le librerie compatibili.
- **Nesting manuale in una finestra sola.** Prima erano due finestre, e la seconda («Ottimizza lo spazio») si apriva in mezzo al piano coprendo il lavoro. Ora c'è una sola finestra stretta, di lato, con due passi: **1 · Area** e **2 · Disponi i pezzi**.
  - **Meno scritte:** a vista resta una riga; il resto è dietro *Vedi istruzioni*. Al passo 2 restano in vista solo *Distanza tra i pezzi* e *Rotazioni*; margine, precisione e le altre spunte sono dietro *Altre opzioni*.
  - Chiusa l'area, il passo 1 diventa una riga («Area: 4 punti · 117 cm²») con *Ridisegna*. Dopo *Disponi* i pulsanti diventano *Disponi di nuovo* e *Fatto*.
  - **«L'area non basta»** non è più un avviso a parte: lo dice nella stessa finestra, con *Ridisegna l'area* (si torna al passo 1 con gli stessi pezzi) e *Cambia le opzioni* (per riprovare con meno distanza o più rotazioni). Come prima, se non entrano tutti non si sposta niente.
  - **La spunta del laser pensa all'homing.** *Porta il laser, acceso al minimo, su ogni punto*: se l'homing non è stato fatto compare un avviso («la testa va ai finecorsa, tieni libero il piano, occhiali indossati») con **OK** e *Annulla*; con OK FreeLaserCut fa l'homing e poi accende il laser al minimo. Se l'homing non riesce la spunta si spegne e dice perché. Sulle macchine senza finecorsa resta com'era. Se il laser non è collegato lo dice e offre *Collega il laser* (la porta usata l'ultima volta).
  - **Mentre la finestra è aperta il progetto si guarda ma non si tocca:** la vista si ingrandisce e si sposta e il laser si comanda (collegamento, homing, spostamenti), ma menu, strumenti, livelli e scorciatoie che cambiano i disegni restano fermi, con un avviso in basso.
  - Annullare il primo nesting manuale di un progetto non lascia più un passo vuoto nella cronologia.
- **Mezzetinte (retino): «Dimensione del punto»** (chiesta da un utente). Il retino aveva già la densità, cioè la *Cella* (distanza fra i punti), e l'*Angolo*, ma solo nelle impostazioni del livello.
  - Nuova voce **Retino: dimensione del punto**, dal 50% al 150%. 100% = come prima (il punto è grande quanto è scura la foto in quel posto); di più = punti più grossi e incisione più scura; di meno = punti più piccoli e staccati. La distanza fra i punti non cambia. Al 100% l'incisione è identica a prima, riga per riga.
  - **Le misure che ne dipendono sono scritte sotto e si aggiornano** a ogni ritocco di cella, dimensione o risoluzione: punto più grande (nero pieno), punto più piccolo (zone chiare), distanza fra le righe. Avvisa quando nelle zone chiare i punti sarebbero più fini di una riga (lì il laser fa puntini singoli e irregolari) e quando la cella è più stretta di due righe.
  - **Cella, angolo e dimensione si regolano anche in *Prepara foto***, guardando l'anteprima; compaiono solo con il metodo *Mezzetinte*. Con gli altri metodi il retino del livello non viene toccato.
  - Corretto: l'anteprima «come verrà incisa» sul piano non si aggiornava cambiando cella o angolo del retino.
- **Telecamera: «Mostra senza calibrazione».** Nella tendina della calibrazione, dopo *Automatico*, *Solo puntino* e *Solo bersaglio*: la telecamera si vede sotto il piano così com'è, intera e non deformata, senza calibrarla. Serve per guardare: **non è allineata al piano**, e lo stato lo dice. La scelta viene ricordata.
- **Telecamera: «Foto del piano dal telefono».** Nuova voce dove si sceglie la telecamera, per chi non ha una telecamera sul laser. Un collegamento discreto, *Apri il codice QR per il telefono*, apre il controllo dal telefono (che resta spento finché non lo accendi tu). Sulla pagina del telefono c'è la nuova casella **Foto del piano di lavoro**: fotografi il piano dall'alto e la mandi. Sul PC **clicchi i 4 angoli dell'area di lavoro**, in qualsiasi ordine, e la foto raddrizzata finisce sotto il piano. Se la foto è fatta da un lato della macchina, *Gira l'origine* sposta l'angolo X0 Y0.
  - La precisione è indicativa: dipende da quanto bene si indicano gli angoli, e la lente del telefono non viene corretta. Per la precisione serve la calibrazione AutoCam con una telecamera fissa.
  - Non provato con un telefono e un laser veri: solo con foto costruite al computer e la pagina aperta dal PC.
- **Collegamento Wi-Fi guidato: ora lascia le prove.** Ogni passo della procedura scrive una riga nel registro della comunicazione e, quando la procedura arriva in fondo (riuscita o no), il registro viene salvato nella cartella «diagnostica» (file `comunicazione-…-wifi.log`), sempre senza la password. La prima prova su un laser vero non è ancora stata conclusa.
- Nuove prove automatiche: `tests/test_v190_nesting_finestra.py` (92 controlli), `tests/test_v190_mezzetinte.py` (54), `tests/test_v190_telecamera.py` (66), `tests/test_v190_wifi_registro.py` (8), `tests/test_v190_interfaccia.py` (41) e `tests/test_v190_cpu.py` (28); Classica e Banco.

## 0.18.17 — 12/11/2026
- **Collegamento Wi-Fi del laser: procedura guidata** (*Impostazioni → Collegamento Wi-Fi del laser…*, sotto la configurazione guidata della macchina). Per mettere nella rete di casa un laser con la scheda Wi-Fi (ESP32: Makerbase MKS DLC32, Longer, schede con Grbl_ESP32 o FluidNC) senza programmi esterni. FreeLaserCut usa solo i comandi pubblici della scheda; non aggiorna il firmware.
  - **Guarda da solo che cosa c'è** e porta al caso giusto: già collegato via Wi-Fi (indirizzo, «stessa rete del PC: sì/no», *Cambia rete*, *Spegni il Wi-Fi della scheda*); cavo USB e scheda con il Wi-Fi; scheda senza Wi-Fi («si usa col cavo»); scheda che il Wi-Fi lo imposta dallo schermo o dall'app del produttore; laser scollegato. Con un lavoro in corso non manda niente alla scheda.
  - **Con il cavo USB**: trova da solo la porta del laser (o aspetta che colleghi il cavo), riconosce la scheda e legge se il suo Wi-Fi è spento, se sta facendo la sua rete propria (192.168.4.1) o se è già in una rete.
  - **Senza cavo**, se il laser acceso mostra una sua rete (per esempio «MKS_DLC»): per un minuto FreeLaserCut collega il PC alla rete del laser, gli dà la rete di casa e **riporta sempre il PC sulla rete di prima**, anche dopo un errore, se chiudi la finestra, o al prossimo avvio se il programma è stato chiuso a metà.
  - **Scelta della rete**: elenco delle reti viste dal PC con banda e segnale, già selezionata quella del PC; il nome si può scrivere a mano (reti nascoste). Prima di scrivere avvisa se la rete è a 5 GHz (la scheda vede solo i 2,4), per gli ospiti, diversa da quella del PC, solo WPA3, aperta, con caratteri particolari o segnale debole; blocca le reti aziendali con nome utente, i nomi oltre 32 caratteri e le password sotto 8 o oltre 63.
  - **Scrive, riavvia e controlla**: prima fa una copia delle impostazioni della scheda; se la scheda rifiuta un comando si ferma senza riavviarla; se al riavvio la porta USB cade la riapre; poi legge l'indirizzo, prova le porte (quella scelta, 8080, 23), controlla che laser e PC siano sulla stessa rete e salva l'indirizzo. *Usa il Wi-Fi adesso* passa dal cavo al Wi-Fi. Se il laser non entra nella rete dice le cause più probabili, in ordine.
  - **Trova il laser in rete**: cerca solo nella rete locale del PC, per una decina di secondi, e accetta solo chi risponde come un laser GRBL. **Se un giorno il router dà al laser un altro indirizzo**, all'avvio FreeLaserCut lo ritrova da solo e aggiorna l'indirizzo (se in rete ci sono due laser uguali non sceglie a caso). Gli indirizzi salvati portano il nome del profilo della macchina.
  - **La password della rete non viene salvata** e non compare mai in chiaro: è mascherata nella console (anche se la scrivi a mano, e non resta nella memoria dei comandi), nel registro della comunicazione, nelle copie delle impostazioni della scheda, nel rapporto per l'assistenza (anche se sta in una copia fatta con una versione precedente) e in quello che legge l'assistente. Le impostazioni del Wi-Fi non vengono mai ripristinate da una copia.
  - Nella finestra *Collegamento via Wi-Fi* di sempre c'è il pulsante *Configura il Wi-Fi della scheda…* e la porta proposta per le schede Makerbase e Longer è 8080.
  - **Provato con schede finte** (simulatore) di cinque tipi, reti finte e laser finti in rete. Sul Longer B1 vero sono state lette solo le risposte ai comandi di lettura (`[ESP110]`, `[ESP111]`): la scrittura della rete su un laser vero è ancora da provare; se la scheda rifiuta i comandi la procedura lo dice e non cambia niente. I comandi di Windows per le reti (`netsh`) non sono stati provati su un Windows vero.
- **Nesting manuale, tre correzioni:**
  - **dispone solo i pezzi selezionati** prima di scegliere il comando: una foto di riferimento o un altro disegno non selezionati restano dove sono. Senza niente di selezionato il comando non parte e dice di selezionare i pezzi.
  - **Le forme sotto l'area o a cavallo del tracciato non contano più**: i pezzi selezionati vanno nell'area disegnata lo stesso.
  - **Finito il nesting il contorno dell'area sparisce.** Per tenerlo sul livello T1 come riferimento c'è la spunta *Lascia sul piano l'area disegnata* in *Ottimizza lo spazio* (spenta di regola). Tutto il comando è un solo Ctrl+Z.
- Nuove prove automatiche `tests/test_v1817_wifi.py` (146 controlli) e `tests/test_v1817_nesting_manuale.py` (47 controlli), Classica e Banco.

## 0.18.16 — 12/11/2026
- **Nesting manuale: i pezzi dentro un'area disegnata da te**, per sfruttare un avanzo di forma qualsiasi (per esempio un trapezio di legno rimasto). *Disponi → Ottimizza lo spazio (nesting)* ora chiede per prima cosa **Nesting automatico** (com'era) oppure **Nesting manuale**.
  - Con il manuale compare una finestrella con le istruzioni: **clicchi sul piano lungo il bordo del pezzo di materiale**, un punto dopo l'altro, fino a tornare al primo. Un clic su un punto già messo **lo toglie**, così lo rimetti dove serve; Backspace toglie l'ultimo, Esc annulla; per finire: clic sul primo punto, Invio o *Chiudi l'area e continua*.
  - Con la spunta **Porta il laser, acceso al minimo, su ogni punto che metto** la testa va su ogni punto con il laser alla potenza della *Lucciola* (stesso limite, stessi avvisi, stesso spegnimento automatico): vedi sul materiale se il punto cade dentro o fuori dal pezzo. Servono il laser collegato e l'homing fatto; un punto fuori dall'area di lavoro si può mettere, ma la testa non ci va.
  - L'area chiusa diventa una forma sul livello T1 e si apre *Ottimizza lo spazio* già su quell'area. **I pezzi ci entrano tutti oppure non si sposta niente**: se l'area non basta, FreeLaserCut dice quanti pezzi restano fuori e chiede se disegnare una nuova area (con gli stessi pezzi) o annullare.
  - Un contorno che si incrocia da solo, o con meno di 3 punti, non viene accettato.
- **Corretto: il livello T1 «strumenti (mai inciso)» veniva inciso.** Le forme sul livello T1 (il contorno del materiale per il nesting, i contorni e i numeri dei pannelli in più) finivano nel lavoro come un livello qualsiasi, con il rischio di tagliare il contorno disegnato. Ora i livelli strumenti non entrano mai nel G-code.
- Nuova prova automatica `tests/test_v1816_nesting_manuale.py` (43 controlli, Classica e Banco).
- **Se FreeLaserCut non riesce ad avviarsi, ora lo dice e lascia scritto perché.** Due persone hanno segnalato che su Windows 10 il programma «non parte», senza nessun messaggio. La causa non è ancora nota, proprio perché un errore durante l'avvio non lasciava traccia: il programma parte senza finestra di testo e il registro degli errori si accendeva solo a finestra quasi pronta. Questa non è una correzione per Windows 10: serve a scoprire la causa. Da questa versione:
  - qualsiasi errore d'avvio (Qt o un'altra libreria che non si carica, la finestra principale che non si apre) viene **scritto in `flc.log`** nella cartella dei dati (`%APPDATA%\FreeLaserCut`; se lì non si può scrivere, nella cartella temporanea), con in testa la versione di FreeLaserCut, quella di Python, versione e numero di build di Windows, 32 o 64 bit e la fase dell'avvio in cui è successo. Niente dati personali: il nome utente viene tolto dai percorsi, come nel rapporto per l'assistenza.
  - Su Windows compare una **finestra di sistema**, che funziona anche quando Qt non parte: due righe in inglese e in italiano, il percorso del file e l'indirizzo freelasercut@gmail.com a cui mandarlo.
  - I **crash «secchi»** (una libreria che fa chiudere il programma di colpo, senza un errore di Python) vengono registrati fin dal primo istante in `flc_crash.log`. Se un avvio muore così, l'avvio successivo se ne accorge, lo scrive e lo dice, indicando i due file da mandare.
  - **FreeLaserCut già aperto ma bloccato**: se un FreeLaserCut era rimasto vivo senza finestra, il nuovo avvio gli passava la richiesta e usciva in silenzio, e il programma sembrava non partire più. Ora, se quello già aperto non risponde, compare un messaggio che lo dice e propone *Apri un altro FreeLaserCut*.
  - L'avvio normale resta com'era: stessa schermata d'avvio, stessi tempi (la guardia costa una ventina di millesimi di secondo) e `--self-test` invariato.
- Nuova prova automatica `tests/test_v1816_avvio.py` (82 controlli): avvii veri del programma con guasti messi apposta al caricamento di Qt, alla creazione dell'applicazione, al caricamento e all'apertura della finestra principale (errori di Python e crash secchi), più l'avvio normale e l'istanza unica. La prova dell'installatore su Windows ha un passo in più, che lancia il `pythonw.exe` installato con un guasto messo apposta e controlla che il file ci sia. **Non provato: un Windows 10 vero** (le macchine di GitHub sono Windows Server) e la finestra di sistema vista da una persona.
- **Atomstack Swift 7W e 12W** nel catalogo dei modelli pronti. Dalla pagina ufficiale Atomstack: area di lavoro 300 × 300 mm, spot 0,08 × 0,04 mm. Dal profilo ufficiale che Atomstack distribuisce per i programmi laser: scheda GRBL su cavo USB a **460800 baud**, una velocità diversa dalla solita (115200), che scegliendo il modello è già impostata. Atomstack non dichiara la velocità massima: nel profilo c'è il valore generico di 10.000 mm/min e una nota lo dice. Come per tutti i modelli, collegando la macchina area, velocità e scala di potenza si rileggono dalla scheda.
- **CNC 3018 con il laser al posto del mandrino**: nel catalogo c'è **Genmitsu CNC 3018-PRO con modulo laser** (61 modelli). Dalla pagina ufficiale SainSmart: area 300 × 180 mm, 1200 mm/min, niente finecorsa; dal manuale del loro kit laser: 5,5 W, fuoco regolabile a mano, modalità laser della scheda da accendere (`$32=1`). La nota del modello lo ricorda, insieme all'avviso del manuale: all'accensione il laser può accendersi per un attimo. Vale come partenza anche per le altre CNC 3018 con scheda GRBL: una scheda senza marca con l'area 300 × 180 viene proposta come questo modello, e collegandola area e velocità si leggono dalla scheda. (Le CNC con controller per Mach3, come molte 6040, non sono GRBL e non si possono comandare.)
- **460800 baud** è ora fra le velocità che *Laser → Riconosci la macchina…* prova da solo e fra quelle proposte in *Laser → Velocità della porta seriale…*: prima non c'era, e una scheda a quella velocità sembrava muta.
- Nuove prove automatiche `tests/test_v1816_swift.py` e `tests/test_v1816_cnc3018.py`.
- **Prove automatiche su GitHub più leggere** (nel programma non cambia niente). Girano **una volta sola per versione** invece di due: il push del tag non le fa più ripartire, perché è lo stesso codice già provato con il push. E girano **quattro suite insieme** invece di una alla volta; una suite che fallisce mentre gira insieme ad altre viene riprovata da sola, e conta la seconda volta, così il carico della macchina non fa diventare rossa una prova buona. La costruzione e la pubblicazione degli installatori non cambiano (e non hanno mai aspettato queste prove). Nuova prova `tests/test_v1816_prove.py`.

## 0.18.15 — 11/11/2026
Da un rapporto all'assistenza (OMTech K40: «all'avvio fa una verifica ma questa fallisce», sempre).
- **Schede che rifiutano G55 in un altro modo.** La scheda di quel K40, durante la verifica, risponde «errore 2» al comando `G55` e da lì smette di rispondere: la verifica falliva ogni volta e il lavoro non partiva mai. FreeLaserCut sapeva già lavorare senza `G55` (succede con gli Acmer), ma solo quando la scheda rispondeva «errore 20». Ora vale **qualsiasi errore su quella riga**, e il silenzio che segue non conta come un altro errore: il lavoro viene rifatto senza `G55`, verificato di nuovo e avviato da solo, e la scelta resta nel profilo della macchina.
  - Dopo un silenzio della scheda FreeLaserCut le lascia qualche secondo per uscire dalla modalità di prova, poi riprova da solo.
  - Un silenzio senza il rifiuto di `G55` resta un errore, come prima.
- Il simulatore sa comportarsi come quella scheda, per le prove.
- Nuova prova automatica `tests/test_v1815_g55.py` (10 controlli, Classica e Banco).
- Non ancora provato su un OMTech K40 vero.

## 0.18.14 — 11/11/2026
- **MakerHub: i loro quattro strumenti nel menu, e il disegno che arriva da solo (in prova, non ancora attivo per tutti).** MakerHub (maker-hub.it) è un servizio esterno. Con le funzioni in prova sbloccate, in *Strumenti* c'è la voce **MakerHub**, con il loro logo, e dentro i loro quattro programmi per il laser: **Dima Lab** (dime per posizionare gli oggetti), **Forma Lab** (scatole, espositori, organizer), **Hinge Lab** (fasce flessibili attorno a una sagoma) e **Split Lab** (progetti più grandi del piano, divisi in pezzi a incastro). Ogni voce apre nel browser il loro sito (serve un account lì): lo strumento si sceglie nel loro menu a sinistra. La voce «Scatola a incastri» della 0.18.11 non c'è più.
  - **«Manda a FreeLaserCut».** Nei quattro strumenti, accanto al pulsante che scarica il file, ci sarà il pulsante *Manda a FreeLaserCut* (lo aggiunge un piccolo file che MakerHub deve caricare sul proprio sito: finché non lo fanno il pulsante non c'è, e il disegno si scarica e si importa come prima). Premendolo, il disegno arriva sul piano di lavoro di FreeLaserCut aperto sullo stesso computer, a misura vera, senza scaricarlo e senza *File → Importa*.
  - **Che cosa arriva.** Un disegno solo va al centro del piano attivo. I progetti di più fogli (Split Lab, Forma Lab) mettono **ogni foglio su un piano di lavoro suo**, con il nome dello strumento e il numero del foglio; un piano che ha già un disegno non viene toccato. I pezzi sciolti di Hinge Lab arrivano affiancati, senza sovrapporsi. La mappa di montaggio non è da tagliare e resta sul sito. Ogni arrivo si toglie con Ctrl+Z; con una finestra di dialogo aperta il disegno aspetta che venga chiusa.
  - **Come funziona, e che cosa non fa.** Il pulsante apre una finestrella del browser su una pagina che sta dentro FreeLaserCut, sul tuo computer: la finestrella riceve il file dalla pagina di MakerHub, lo consegna al programma e si chiude. Se FreeLaserCut non è aperto, la pagina propone di riprovare o di scaricare il file. FreeLaserCut non chiama MakerHub e MakerHub non chiama FreeLaserCut: il file passa dal browser al programma, sullo stesso computer. Si è scelta la finestrella perché i browser recenti chiedono un permesso alle pagine che chiamano il computer locale, e così non serve.
  - **Riservatezza e sicurezza.** L'ascolto è spento finché non apri uno strumento da *Strumenti → MakerHub*; poi resta acceso (anche ai prossimi avvii) finché non togli la spunta a *Ricevi qui i disegni*. Si ascolta solo questo computer (127.0.0.1), mai la rete. Si accettano disegni solo dalle pagine di maker-hub.it: chi sta mandando lo dice il browser, e una pagina non può fingersi un'altra. Arriva solo un disegno: il laser non parte mai da solo. Dei file compressi si leggono solo i disegni, senza scrivere niente su disco, con limiti di numero e di peso.
- Lo script per le pagine (`tools/makerhub/freelasercut-link.js`, con licenza MIT perché possa stare su un sito di altri) e le sue istruzioni sono nel repository; i programmi di MakerHub no: sono loro.
- Nuova prova automatica `tests/test_v1814_makerhub.py` (al posto di `test_v1811_makerhub.py`). Fuori dalla suite, una prova con un browser vero (Chromium) e i quattro programmi veri, con il sito simulato come sito pubblico.

## 0.18.13 — 11/11/2026
- **Nemmeno la 0.18.12 è arrivata come aggiornamento**: l'11/11 le macchine che costruiscono gli installatori non raggiungevano più nessun archivio dei pacchetti di Ubuntu, e restavano ferme anche 40 minuti prima di fallire. Il programma è lo stesso della 0.18.12; cambia solo come viene costruito:
  - la costruzione controlla prima che gli archivi rispondano e, se non rispondono, rinuncia in un paio di minuti invece di restare appesa;
  - il programma che crea l'installatore per Windows (NSIS) ha una seconda strada: i suoi due pacchetti ufficiali vengono presi da altri specchi e usati solo se la loro impronta SHA-256 è quella di Ubuntu. Così **la versione per Windows esce anche quando gli archivi di Ubuntu sono irraggiungibili**; quella per Linux in quel caso salta, e torna con la versione successiva.
- Questa versione porta agli utenti le novità delle due precedenti: Longer Ray5 40W nel catalogo (0.18.12), aggancio oggetti rifatto e MakerHub nel menu Strumenti (0.18.11).

## 0.18.12 — 11/11/2026
- **Longer Ray5 40W** nel catalogo dei modelli pronti (58 modelli), da un commento sotto un video («ho il Longer Ray5 con laser da 40 W, ma non lo trovo nell'elenco»). È il Ray5 40W uscito nel 2025, diverso dai Ray5 da 5, 10 e 20 W: area di lavoro 385 × 385 mm, velocità fino a 24.000 mm/min, spot 0,10 × 0,15 mm. Dati dall'annuncio ufficiale Longer. Come per tutti i modelli, collegando la macchina area e velocità vere si rileggono dalla scheda.
- **La versione 0.18.11 non è mai arrivata come aggiornamento**: il programma era pronto e pubblicato su GitHub, ma le macchine che costruiscono gli installatori non riuscivano a scaricare i loro pacchetti di sistema (uno specchio dei pacchetti di Ubuntu era irraggiungibile) e la costruzione è fallita due volte. Ora, quando quello specchio non risponde, la costruzione usa gli archivi ufficiali di Ubuntu e riprova. Questa versione porta quindi anche le novità della 0.18.11 (aggancio oggetti, MakerHub).
- Nuove prove automatiche `tests/test_v1812_ray5_40w.py` e `tests/test_v1812_pacchetti.py`.

## 0.18.11 — 11/11/2026
- **Aggancio oggetti: ora si agganciano gli angoli dell'oggetto che sposti** (da una segnalazione su un forum: «l'aggancio non avviene fra angolo ed angolo, ma fra l'angolo dell'oggetto vicino e il punto in cui ho preso l'oggetto col mouse; manca l'effetto magnetico che affianca due elementi ai loro angoli e mezzerie»). Aveva ragione: spostando un oggetto si agganciava il punto del mouse, e l'angolo restava scostato di quanto il mouse distava da lui.
  - **Punto su punto.** Angoli, mezzerie dei lati, centro e nodi dell'oggetto (o di tutta la selezione) si agganciano ad angoli, mezzerie, centri e nodi delle altre forme: angolo su angolo, mezzeria su mezzeria, centro su centro. Non conta più in che punto prendi l'oggetto.
  - **Lato su lato.** Se nessun punto è a tiro, il bordo dell'oggetto si appoggia al bordo di una forma vicina e ci resta mentre lo fai scorrere: due pezzi si affiancano senza fessure anche se non sono allineati in altezza. Il segno giallo dice «lato».
  - **Griglia.** Con l'aggancio alla griglia va sulla griglia l'angolo dell'oggetto, non il punto del mouse: un oggetto che era sulla griglia ci resta.
  - Come prima: raggio di 9 pixel, *Alt* sospende l'aggancio, *Maiusc* tiene lo spostamento su un asse (ora l'aggancio lo rispetta). Disegnare, ridimensionare e spostare i nodi non cambiano.
- Nuova prova automatica `tests/test_v1811_aggancio.py` (40 controlli, Classica e Banco).
- **MakerHub: per ora resta il collegamento diretto (in prova, non ancora attivo per tutti).** Con le funzioni in prova sbloccate, nel menu *Strumenti* c'è **MakerHub – Scatola a incastri**, con il loro logo: un clic apre nel browser il generatore di scatole di MakerHub (maker-hub.it, un servizio esterno: serve un account lì). Il disegno si scarica dal loro sito e si porta in FreeLaserCut con *File → Importa*; i pezzi escono già compensati per il kerf, quindi qui non vanno compensati di nuovo (lo ricorda anche la barra in basso dopo il clic).
  - **Tolta la ricezione automatica dei disegni** preparata nella 0.18.10 (menu *MakerHub* in alto, finestra *Collega MakerHub*, codice di 6 caratteri, ascolto in secondo piano): sul sito di MakerHub quella parte non è ancora attiva. Tornerà quando lo sarà. Da questa versione FreeLaserCut non chiama più i loro server in nessun caso: apre soltanto la pagina nel browser.
- Prova automatica `tests/test_v1811_makerhub.py` al posto di quella della 0.18.10.

## 0.18.10 — 11/11/2026
- **MakerHub dentro FreeLaserCut (in prova, non ancora attivo per tutti).** MakerHub (maker-hub.it) è un servizio esterno, di persone che hanno creduto in FreeLaserCut fin dall'inizio: sul loro sito ci sono generatori di disegni pronti per il laser, per esempio la scatola a incastri. Con le funzioni in prova sbloccate compare il menu **MakerHub**, con il loro logo.
  - **I loro strumenti a un clic.** Ogni voce apre nel browser la pagina giusta del loro sito (serve un account lì). L'elenco si aggiorna dalla finestra *MakerHub*, solo quando lo chiedi.
  - **Il disegno arriva da solo sul piano.** Si collega FreeLaserCut una volta, con il codice di 6 caratteri che dà MakerHub; poi sul sito si preme «Manda a FreeLaserCut» e il disegno compare qui: FreeLaserCut chiede conferma e lo mette al centro del piano con le misure vere, il taglio e l'incisione su due livelli liberi (quelli già usati non vengono toccati), l'incisione prima del taglio, e i valori di partenza proposti da MakerHub. **Il laser non parte mai da solo.**
  - Se i pezzi sono già compensati per lo spessore del taglio, la compensazione di FreeLaserCut su quei livelli resta a zero, e lo dice.
  - **Riservatezza.** FreeLaserCut contatta MakerHub solo dopo che l'hai collegato tu. Manda la sua versione e l'esito di ogni disegno; non manda il nome del computer né quello del progetto, e il modello della macchina solo se lo spunti. *Scollega* ferma tutto. Un lavoro che chiedesse di avviare il laser, o con script, immagini o riferimenti a file esterni, viene scartato.
  - Il protocollo e il programma di esempio da cui parte il collegamento li ha scritti MakerHub. Resta da provare con il loro sito vero: le prove automatiche usano un MakerHub finto.
- Nuova prova automatica `tests/test_v1810_makerhub.py` (75 controlli, Classica e Banco).

## 0.18.9 — 11/11/2026
- **Finestra chiusa, programma chiuso.** Installando un aggiornamento l'installatore poteva fermarsi su «FreeLaserCut è aperto» anche con il programma chiuso: un processo di FreeLaserCut era rimasto vivo senza finestra, e andava chiuso da Gestione attività. Ora alla chiusura FreeLaserCut aspetta al massimo 3 secondi le operazioni ancora in corso e poi termina comunque; se qualcosa non finiva, lo scrive nel registro (che entra nel rapporto per l'assistenza), così la causa si può trovare.
  - I timer del collegamento con la scheda (spegnimento automatico del puntino e della Lucciola, risveglio della scheda) non possono più tenere aperto il programma dopo la chiusura della finestra.
- Nuova prova automatica `tests/test_v189_uscita.py` (8 controlli).

## 0.18.8 — 11/11/2026
Da due rapporti all'assistenza («chiusura improvvisa»).
- **Chiusura improvvisa dopo aver mandato un rapporto.** Chiudendo la finestra *Invia un rapporto all'assistenza* mentre l'invio era ancora in corso, pochi secondi dopo FreeLaserCut si chiudeva di colpo, senza messaggi (nel registro: «access violation»). L'invio in secondo piano, finendo, liberava la finestra già chiusa dal posto sbagliato. Ora la finestra resta in vita finché l'invio è finito e viene liberata dal programma principale. Il rapporto arrivava comunque, e arriva ancora.
  - La stessa protezione vale per le altre finestre che lavorano in secondo piano: *Riconosci la macchina*, la prova della velocità della porta, la prova del collegamento Wi-Fi e la ricerca delle telecamere di rete.
- **Quando il programma «si pianta» ora resta una traccia.** Se la finestra non risponde per più di 8 secondi, FreeLaserCut scrive nel suo registro che cosa stava facendo in quel momento, e quando ha ripreso. Il registro entra nel rapporto per l'assistenza: finora un blocco non lasciava niente da leggere, e non si poteva capire la causa.
- Strumento *Nodi*: dopo aver tolto dei nodi con la tastiera, il tratto evidenziato sotto il mouse poteva non esistere più e il piano non si ridisegnava bene finché non si muoveva il mouse.
- Nuova prova automatica `tests/test_v188_chiusure.py` (12 controlli, Classica e Banco), con la finestra del rapporto chiusa 8 volte durante l'invio.

## 0.18.7 — 11/11/2026
- **Lucciola: il laser resta acceso al minimo** (un'idea di Deborah). Nel pannello *Laser*, sotto *Puntino (tieni premuto)*, c'è il pulsante **Lucciola (resta accesa)**: accende il laser a potenza bassissima e lo lascia acceso, per vedere dove punta la testa mentre si sistema il pezzo, senza tenere premuto niente.
  - **Potenza limitata in base al laser**, letta dai watt del profilo della macchina: al massimo **2%** fino a 5 W, **1,5%** fino a 10 W, **1%** fino a 20 W, **0,5%** oltre (1% se la potenza non è scritta nel profilo). Il limite non si può superare, né dal campo accanto al pulsante né in altro modo; si parte più in basso e si sale solo finché il punto si vede.
  - Da acceso il pulsante diventa **rosso e lampeggia**, con scritto **LASER ACCESO** e il **conto alla rovescia**; sotto compare l'avviso di tenere gli occhiali e restare vicino alla macchina.
  - **Si spegne da solo dopo 5 minuti**; il tempo riparte quando la testa si muove. Si spegne anche quando parte un lavoro o una verifica, in allarme, scollegando la macchina e chiudendo il programma. Un clic sul pulsante lo spegne subito.
  - Alla prima accensione di ogni sessione un avviso chiede conferma: occhiali protettivi per tutti, restare a sorvegliare la macchina, niente di infiammabile sotto il raggio.
  - Anche al minimo è un laser vero: gli occhiali servono sempre.
- Il puntino o la Lucciola rimasti accesi si spengono prima che parta un lavoro o una verifica.
- Nuova prova automatica `tests/test_v187_lucciola.py` (38 controlli, Classica e Banco).

## 0.18.6 — 10/11/2026
- **Menu del tasto destro sul piano** (suggerimento di un utente), nell'interfaccia classica: un clic destro con lo strumento *Selezione* o *Nodi* apre il menu con i comandi più usati, gli stessi dei menu in alto e con le stesse scorciatoie.
  - **Su un oggetto**: *Taglia*, *Copia*, *Incolla*, *Duplica*, *Elimina*; *Raggruppa* o *Separa* (solo quando servono); *Rifletti* in orizzontale e in verticale, *Porta in primo piano* e *in fondo*; *Blocca* o *Sblocca*; *Converti in tracciato*, *Offset*; *Adatta alla selezione*. Se l'oggetto non era selezionato, il clic destro lo seleziona; se era uno di più oggetti selezionati, la selezione resta.
  - **Nel vuoto**: *Incolla* (gli oggetti arrivano dove hai fatto clic), *Incolla sul posto*, *Annulla*, *Ripeti*, *Seleziona tutto*, *Importa*, *Adatta al piano*.
  - Trascinando con il tasto destro non si apre niente, e con gli altri strumenti il tasto destro resta loro (la *Linea* ci chiude il tracciato).
  - Nel Banco non cambia niente: lì c'è già il menu radiale.
- Nuova prova automatica `tests/test_v186_menu.py` (13 controlli; 2 nel Banco).

## 0.18.5 — 10/11/2026
- **Comando dell'air assist a scelta: M8, M7 o nessuno** (richiesta su GitHub). Nel pannello *Macchina*, sotto l'area di lavoro, c'è la scelta **Air assist**: *M8 (il più comune)*, *M7* oppure *Nessun comando* (aria accesa a mano o sempre accesa). Si salva nel profilo della macchina e vale per i lavori, il test materiale, il test della scansione, la ripresa di un lavoro interrotto e il pulsante *Aria*.
  - Era anche un difetto: il profilo aveva già il comando dell'aria (e un profilo .lbdev con M7 lo impostava), ma i lavori e il pulsante usavano sempre M8 e M9. Con una scheda che vuole M7 l'aria non partiva.
  - Chi non tocca niente resta con M8 e M9, come prima.
- Nuova prova automatica `tests/test_v185_aria.py` (29 controlli, Classica e Banco).
- **Stampa e taglia (in prova, non ancora attivo per tutti)**, da una richiesta su GitHub («la funzione print and cut sarebbe il top»). Serve a tagliare con il laser attorno a qualcosa di già stampato con la stampante di casa: adesivi, etichette, sagome di cartoncino.
  - FreeLaserCut mette **due crocette** accanto al disegno (la 1 con un cerchio, la 2 con due) e salva il **PDF da stampare al 100%**, in A4, Letter o A3, con il disegno nelle misure vere. Si stampa quello che sta sui livelli con l'uscita spenta, crocette comprese; si taglia quello che ha l'uscita accesa.
  - Un'immagine si può aggiungere **a colori** per la stampa (l'importazione normale la porta in grigi, perché il laser incide solo quelli): va su un livello che il laser non tocca.
  - Il foglio stampato si fissa sul piano come capita, anche storto. Dopo l'homing si porta la testa, con le frecce e il puntino, sul centro delle due crocette: FreeLaserCut calcola dove sta il foglio, di quanto è ruotato e, se si vuole, di quanto la stampante ha sbagliato la scala, e **sposta il disegno sopra il foglio vero** (un solo passo, Ctrl+Z lo riporta com'era). Poi si avvia il lavoro come sempre.
  - Rifiuta, spiegando perché: crocette troppo vicine, stampa non al 100% (oltre il 3% di differenza), taglio che uscirebbe dall'area di lavoro, macchina senza homing fatto.
  - La funzione è nascosta finché non viene sbloccata in *Impostazioni → Funzioni in prova…*: per ora serve alle prove sulle macchine vere.
- I progetti salvano il compito delle forme speciali (le crocette); i progetti senza crocette restano identici.
- Nuova prova automatica `tests/test_v185_stampa_taglia.py` (63 controlli, 65 nel Banco): calcolo, PDF riletto e misurato, simulatore con un foglio storto di 3°, G-code sul foglio vero.

## 0.18.4 — 10/11/2026
Da un rapporto all'assistenza (Creality Falcon A1 10W: «la verifica dà sempre "la scheda ha smesso di rispondere"», e non si riusciva a incidere).
- **Risposte perse alla fine della verifica e del lavoro.** La scheda del Falcon A1 (ESP32-S3 con USB nativo) ogni tanto non manda la conferma «ok» di una riga: nel registro del rapporto ne mancava 1 su 13483 alla fine della verifica e 2 alla fine di un lavoro inciso per intero. FreeLaserCut aspettava conferme che non sarebbero mai arrivate:
  - la **verifica** si fermava con «la scheda ha smesso di rispondere», **sempre**, e il lavoro non partiva;
  - il **lavoro** veniva inciso tutto, ma non risultava mai finito («il lavoro non avanza»).
- Ora, se tutte le righe sono partite, ne mancano **al massimo 3** e la scheda è ferma e muta da qualche secondo, sono risposte perse: la verifica si chiude normalmente (dopo circa 2 secondi invece di 6) e il lavoro risulta completato, con un avviso che dice quante conferme sono mancate. Se mancano più risposte, oppure fra le ultime righe c'è una pausa G4, resta tutto come prima.
- Il messaggio «FreeLaserCut passa a una comunicazione più prudente: rifai la verifica» compare solo quando la comunicazione cambia davvero. Con le schede che la usano già (come il Falcon A1) rifare la verifica dava lo stesso risultato: ora il messaggio consiglia di scollegare e ricollegare il cavo USB e, se succede ancora, di togliere la spunta «Verifica il G-code con la scheda prima di partire» e mandare un rapporto.
- Il simulatore può perdere delle risposte scelte, per le prove.
- Nuova prova automatica `tests/test_v184_risposte.py` (23 controlli).

## 0.18.3 — 10/11/2026
- **Dopo il nesting i pezzi si scelgono di nuovo uno per uno** (da un commento sotto il video di presentazione: «dopo il nesting vedo gli oggetti come un oggetto solo e non riesco più a modificarli singolarmente»).
  - **Un clic su un oggetto di una selezione multipla seleziona solo quello.** Prima il clic non cambiava niente: con più oggetti selezionati si potevano solo spostare tutti insieme, e per sceglierne uno bisognava prima cliccare nel vuoto. Trascinando si spostano ancora tutti; Maiusc o Ctrl + clic aggiungono e tolgono come prima.
  - **A fine nesting non resta più selezionato tutto**: restano selezionati solo i pezzi che eventualmente non sono entrati.
  - **Linee di taglio comuni** (che unisce apposta i contorni in un tracciato unico): la spunta non viene più ricordata da un nesting all'altro, e il messaggio finale dice che con Ctrl+Z si riavranno i pezzi separati.
- Nuova prova automatica `tests/test_v183_selezione.py` (22 controlli, Classica e Banco).
- **Sito adattato a telefono e tablet**: nella pagina principale, sotto i 1080 px di larghezza, il menù si apre dal pulsante a tre lineette in alto a destra (prima le voci sparivano e basta); voci grandi da toccare, si chiude scegliendo una voce, toccando fuori o con Esc. Nella pagina della privacy gli indirizzi lunghi vanno a capo anche sui telefoni più stretti. Su computer le pagine sono identiche a prima.
- **Circuiti stampati: importazione diretta dei file Gerber** (da una domanda sotto un video: «può fare anche il Mirror per incidere un piccolo circuito stampato?»). *File → Importa*, o i file trascinati sul piano, apre i Gerber (RS-274X e X2) esportati da KiCad, EasyEDA, Eagle, Altium e simili, e i file dei fori Excellon. I file della stessa basetta (rame, contorno, fori) si scelgono insieme e restano a registro; decide il contenuto del file, non l'estensione.
  - Una finestra chiede **cosa incide il laser**: *lo spazio fra le piste* (metodo della vernice: il laser scopre il rame da togliere, l'acido fa il resto) oppure *le piste*; se **specchiare** (proposto da solo per il lato sotto, quello delle saldature); quanto **bordo** incidere attorno al disegno quando manca il contorno della basetta; come segnare i **fori** (diametro vero, solo un punto al centro per la punta, niente). L'**anteprima** mostra in scuro quello che verrà inciso, prima di importare.
  - La basetta arriva sul piano con le **misure vere** (non viene mai ridimensionata, e se è più grande del piano lo dice), come un oggetto solo, su livelli che il progetto non usa ancora: rame in *Riempimento*, contorno in *Linea*. I livelli già usati non vengono toccati.
  - Si leggono: aperture tonde, rettangolari, ad asola, poligonali e a **macro** (comprese quelle di KiCad per le piazzole con gli angoli tondi), tratti, archi, **regioni** (le zone di massa), oggetti scuri e chiari nell'ordine del file, specchio, rotazione e scala delle aperture, ripetizioni, millimetri e pollici. Per i fori: millimetri e pollici, asole e fresature; se il file dei fori non dice quante cifre sono decimali, si sceglie il formato che fa cadere i fori al centro delle piazzole.
  - **Due facce.** Scegliendo insieme il rame del lato sopra e quello del lato sotto, ogni faccia va su un suo **piano di lavoro** («Lato sopra» e «Lato sotto (specchiato)»), nella stessa posizione, con lo stesso bordo, gli stessi fori e le stesse impostazioni di incisione: incidi il primo piano, giri la basetta da sinistra a destra come la pagina di un libro, passi al secondo piano e incidi. Il lato sotto è specchiato attorno al centro dell'ingombro comune (il contorno della basetta, se c'è). Rimettere la basetta esattamente al suo posto dopo averla girata, con una dima o con riferimenti propri, resta compito di chi incide: FreeLaserCut tiene allineate fra loro le due facce, ma non può sapere dove viene appoggiata la basetta; lo dicono la finestra e un messaggio a fine importazione.
  - File vecchi o rovinati: quello che non si può leggere viene detto nella finestra (per esempio «apertura D11 non leggibile: gli oggetti disegnati con lei MANCANO»), mai taciuto. I Gerber vecchissimi senza l'elenco delle aperture (RS-274-D) non si aprono: vanno esportati di nuovo come RS-274X.
  - Dal collegamento con Claude: `flc_import_file` accetta `more_paths` (gli altri file della basetta), `mirror` e `negative`, e risponde con misure, scelte applicate e avvisi; da lì la finestra non si apre mai.
  - Il lettore è scritto da zero sul formato pubblico, senza librerie nuove. Controllato contro i disegni di riferimento di 68 file di prova e su 160 file veri di programmi diversi; resta da provare con il laser su una basetta vera.
- Nuova prova automatica `tests/test_v183_gerber.py` (167 controlli, Classica e Banco).

## 0.18.2 — 10/11/2026
- **Raggio degli angoli nella barra in alto**, subito dopo larghezza e altezza: campo **R** (mm) per rettangoli, poligoni e stelle, e accanto il pulsante dei **quattro angoli** del rettangolo (↖ ↗ ↘ ↙, «Ogni angolo a parte»). Con più forme selezionate il raggio vale per tutte, ognuna al massimo possibile, in un solo passo da annullare. Il raggio resta anche nel pannello *Proprietà*, e i due posti si aggiornano a vicenda.
- **Poligoni e stelle con gli angoli arrotondati** restando forme modificabili (lati, punte, rientranza): archi di cerchio tangenti ai lati, in mm veri anche dopo un ridimensionamento, anche negli angoli rientranti delle stelle; un raggio troppo grande si limita da solo senza che i raccordi si sovrappongano. I progetti senza raggio restano identici.
- Banco: le etichette X, Y, L, A della barra sotto la selezione ora si leggono (erano grigio scuro sul pannello scuro).
- Nuova prova automatica `tests/test_v182_raggio.py` (33 controlli, Classica e Banco).
- Sito: il **tutorial interattivo** (*Costrutto*) funziona anche con l'interfaccia **Banco**, scelta all'inizio della pagina, e ha tre missioni nuove di **Livello 2** (sottobicchiere con il punto di partenza, targhetta con la distanza esatta, inciso centrato sul pezzo); voce *Tutorial* in evidenza nel menu, logo e pulsante «Torna alla home» in cima al tutorial, pulsante *Sostieni* discreto con un piccolo cuore anche nelle altre pagine.

## 0.18.1 — 09/11/2026
- **Versione per Linux, prima uscita vera.** Con la 0.18.0 la prova automatica di GitHub su Ubuntu ha fermato l'AppImage: su un sistema senza alcune librerie di X11 (le estensioni di libxcb, per esempio libxcb-xkb) la finestra non si apriva. La prova ha fatto il suo lavoro: la Release 0.18.0 è uscita solo per Windows, come previsto. Ora quelle librerie sono dentro l'AppImage (licenza MIT) e la costruzione si ferma da sola se il plugin di Qt ne cerca ancora una nel sistema, tranne libxcb stessa.
- **Telecamere dei Creality Falcon** (segnalazione di un tester con Falcon A1 10W: «immagine tutta nera»).
  - Falcon A1 10W, telecamera USB nel coperchio: FreeLaserCut prova da solo più modi di lettura (DirectShow, Media Foundation, MJPG, risoluzione nativa), tiene il primo che non dà un'immagine nera e se lo ricorda; i nomi delle telecamere si leggono anche da Media Foundation e «Falcon»/«Creality» vengono scelte da sole.
  - Falcon A1 Pro, A1C e T1, telecamera di rete: nuova finestra 🌐 per collegarla (192.168.10.1 trovato da solo con il cavo USB, IP del laser in Wi-Fi, ricerca in rete); una richiesta alla volta, perché il server della macchina si blocca con richieste contemporanee.
  - Il pannello della camera spiega cosa fare se l'immagine è nera; il rapporto per l'assistenza contiene anche l'elenco delle telecamere e dei modi provati.
  - Catalogo: area del Falcon A1 10W corretta (381×305, prima era invertita), riconosciuto dal firmware CV40.
  - Non ancora provato su una macchina vera: lo proverà il tester con il rapporto da *Aiuto → Invia un rapporto all'assistenza*.
- **Autofocus: sonda letta al contrario.** Da un utente con laser CO2 e scheda MKS DLC32: con la sonda sull'ingresso «Probe» (IO22) l'autofocus funzionava solo cambiando a mano `$6` da 0 a 1, come succede con le sonde «normalmente chiuse». Ora la finestra *Laser → Asse Z e autofocus* ha il pulsante **Inverti il segnale della sonda ($6: 0 → 1)**: scrive il valore solo dopo la conferma, prima salva una copia delle impostazioni della scheda e poi rilegge `$$` per controllare; premendolo di nuovo si torna come prima. Se la sonda risulta «TOCCATA» per più di 3 secondi, la finestra spiega le due cause possibili (segnale al contrario o sonda non collegata). Con le schede senza `$6` (per esempio FluidNC) il pulsante resta spento e lo spiega. Anche il messaggio dell'allarme 4 rimanda al pulsante.
- Il simulatore tiene conto di `$6` e delle sonde normalmente chiuse.
- Nuova prova automatica `tests/test_v181_sonda.py` (36 controlli, Classica e Banco).
- **Anteprima del Riempimento corretta** (segnalazione di Stefano). Un quadrato con il suo offset sullo stesso livello in Riempimento mostrava l'interno più scuro, come se lì si incidesse di più, mentre il laser incide solo la fascia fra i due contorni (il G-code era giusto). Ora la zona colorata si calcola per livello intero, come il G-code: fascia piena e interno vuoto, sul piano e nelle miniature dei piani di lavoro. Con «Riempi forma per forma» le parti dove due forme si sovrappongono restano più scure, perché lì il laser passa davvero due volte; le linee aperte non si colorano, perché il G-code le ignora.
- Nuova prova automatica `tests/test_v181_anteprima.py` (24 controlli, Classica e Banco), che confronta l'anteprima con i tratti incisi del G-code vero.
- Per il resto non cambia niente rispetto alla 0.18.0.

## 0.18.0 — 09/11/2026
- **Versione per Linux.** FreeLaserCut esce anche per Linux, come **AppImage**: un solo file (`FreeLaserCut-<versione>-x86_64.AppImage`) con dentro lo stesso Python e le stesse librerie dell'installatore per Windows. Si scarica, si rende eseguibile e si apre: niente da installare, niente password. Serve un PC a 64 bit con Ubuntu 22.04, Debian 12, Fedora 35, Linux Mint 21 o più recenti.
- **Di pari passo con Windows.** Le due versioni vengono costruite dallo stesso codice e pubblicate insieme, nella stessa Release e con lo stesso numero: con il tag `vX.Y.Z` GitHub costruisce l'installatore e l'AppImage, li prova (Windows vero; Ubuntu con X11 vero, senza le librerie aggiunte; più Debian, Ubuntu 22.04, Fedora e Arch) e mette tutto in una Release con un solo `SHA256SUMS.txt`. Se la parte Linux non passa la prova, la Release esce lo stesso con la sola versione per Windows.
- **Chi collauda la versione per Linux.** Lo sviluppo e le prove con il laser e la camera veri si fanno su Windows e non si possono ripetere su Linux a ogni versione (troppe distribuzioni, desktop e configurazioni): **il collaudo su Linux lo fa chi lo installa**, sul proprio computer, e i problemi si segnalano da *Aiuto → Invia un rapporto all'assistenza*. Lo spiega una finestra al primo avvio su Linux (poi in *Aiuto → FreeLaserCut per Linux: collaudo e segnalazioni*), le *Informazioni*, il sito, il README e le note di ogni Release. Il rapporto ora contiene anche distribuzione, desktop (X11 o Wayland), piattaforma di Qt e stato delle porte USB; l'informativa parla di «sistema operativo» invece che di Windows.
- **Aggiornamento dal programma anche su Linux**: *Aiuto → Cerca aggiornamenti…* scarica la nuova AppImage della stessa Release, ne controlla l'impronta SHA-256 e, alla chiusura, la mette al posto di quella vecchia (stesso file, stessa cartella: menu e collegamenti restano validi), poi riapre FreeLaserCut. Se la cartella non è scrivibile lo dice prima di scaricare.
- **Porta USB su Linux**: i driver dei chip USB sono già nel sistema; serve il permesso del gruppo `dialout` (`uucp` su Arch). *Riconosci la macchina* ha il pulsante *Permesso della porta USB…* con i passi e il comando da copiare, dice se il tuo utente può già usare la porta e, se Connetti fallisce per i permessi, il messaggio spiega cosa fare.
- **Menu delle applicazioni**: al primo avvio (o da *Aiuto → Aggiungi FreeLaserCut al menu delle applicazioni*) FreeLaserCut si aggiunge al menu del desktop e apre i progetti `.flcut` con il doppio clic, solo per il tuo utente.
- Su Linux: riavvio (lingua, interfaccia) e apertura da Claude partono sempre dal file AppImage; su Wayland con XWayland si usa X11 per finestre e secondo monitor come su Windows (`FLC_WAYLAND=1` per restare su Wayland); certificati HTTPS presi dal sistema anche su Fedora e openSUSE. *Collega a Claude* mostra la riga per **Claude Code** (l'app Claude per desktop non c'è ufficialmente per Linux).
- Nell'AppImage le funzioni compilate con numba (foto, vettorizzazione) restano in cache fra un avvio e l'altro, anche se la cartella temporanea dell'AppImage cambia ogni volta; le cache delle versioni vecchie si tolgono da sole. Se esce una Release senza l'AppImage, la versione per Linux non propone l'aggiornamento e, cercandolo a mano, spiega che arriverà con la versione successiva.
- Nuovo `FreeLaserCut --self-test` (anche `…AppImage --self-test`): prova di avvio che non tocca le impostazioni e stampa le informazioni tecniche da allegare a una segnalazione.
- Nuovi `build/prepara_appimage.py` (costruzione dell'AppImage) e `freelasercut/linux.py`; workflow `installatore.yml` con le parti Linux; licenze delle librerie xcb aggiunte.
- Nuova prova automatica `tests/test_v180.py` (128 controlli, Classica e Banco, anche su Windows); `tests/test_v104_aggiorna.py` aggiornata alla nuova Release con Linux.

## 0.17.18 — 09/11/2026
Da un utente con uno Sculpfun C1.
- **Sculpfun C1 3W e 6W** nel catalogo dei modelli pronti (57 modelli): dati dalle pagine ufficiali Sculpfun, spot 0,04 mm (3W) e 0,06 mm (6W). Il produttore dà l'area 150 × 130 mm senza dire quale lato è X: il profilo parte da 130 × 130 per prudenza e, collegando la macchina, l'area vera si legge dalla scheda. Collegando un C1, *Laser → Riconosci la macchina* propone di scegliere fra 3W e 6W.
- Nuova prova automatica `tests/test_sculpfun_c1.py` (11 controlli).

## 0.17.17 — 09/11/2026
- **Forbici: i pezzi restano agganciati.** Prima, dopo i tagli, le parti rimaste erano forme separate: spostandone una si apriva il contorno e il riempimento non le vedeva come un pezzo unico. Ora, dopo ogni taglio, quello che resta si unisce alle forme **dello stesso livello** che tocca con gli estremi (anche a catena) e, quando il giro si chiude, diventa **un'unica forma chiusa**: si sposta tutta insieme e si riempie. Esempio: un rettangolo e un cerchio sovrapposti, tolte le due parti interne, diventano un solo contorno. Le forme su livelli diversi, bloccate o nascoste restano separate. Sempre un passo da annullare per ogni clic.
- Le forbici riconoscono meglio il contatto a T anche sulle curve: una linea che finisce esattamente su un cerchio ora lo divide sempre in quel punto.
- **Unisci estremi** (*Alt+J*, e lo strumento Nodi quando si trascina un estremo sull'altro) corretto: con due linee orientate al contrario (inizio con inizio, o inizio con fine) un pezzo poteva sparire o essere attaccato dalla parte sbagliata con un salto dritto. Ora le quattro combinazioni danno lo stesso risultato giusto.
- Nuova prova automatica `tests/test_v1717.py` (20 controlli); `tests/test_v1716.py` aggiornata alla nuova regola (pezzi agganciati).

## 0.17.16 — 09/11/2026
- **Forbici** (strumento nuovo, tasto **X**, icona delle cesoie): toglie le eccedenze dove le linee si incrociano, come il *Taglia* dei programmi CAD. Passando sopra una linea si colora di rosso il tratto fra i due incroci più vicini (o fino all'estremo): un clic e quel tratto sparisce. Gli incroci sono calcolati sulle curve vere, quindi i pezzi rimasti si toccano esattamente e le curve restano curve. Contano tutte le linee visibili del piano, anche la forma stessa, i lati in comune e i punti dove una linea tocca l'altra (a T). Con **Maiusc** ci si ferma anche agli angoli; una linea senza incroci si toglie tutta; ogni clic si annulla con Ctrl+Z. Le forme diventano tracciati (come con lo strumento Nodi); i gruppi vanno prima separati.
- **Distanza esatta fra due oggetti** (*Disponi → Distanza esatta…*, nel Banco nel menu *Allinea*), come nei programmi CAD: con due oggetti selezionati si scrive la distanza in mm e quello da spostare si mette lì, in orizzontale o in verticale. Si misura lo **spazio vuoto fra i due**, la distanza **fra i centri** oppure **fra due bordi scelti** (per esempio il bordo destro di uno e il centro dell'altro). Si vede subito sul piano; *Annulla* lascia tutto com'era, *OK* è un solo passo da annullare. Di solito resta fermo il primo selezionato (o quello bloccato), ma si può scegliere; *Dall'altra parte* lo porta sull'altro lato. Avviso se l'oggetto esce dall'area di lavoro. Le misure sono quelle di *Allinea* (l'ingombro dritto, anche per forme ruotate, testi e gruppi).
- **Rilievo 3D su tavola (in prova, non ancora attivo per tutti).** Scolpisce la tavola intera a strati con la testa a altezza fissa, da un'immagine in grigi o da un modello `.stl`/`.obj`: ogni strato è una passata sulle zone che devono scendere ancora, con righe alternate lungo X e lungo Y e i gradini sfumati. Profondità massima 5 mm e mai oltre lo spessore della tavola meno 2 mm.
- **Test di profondità obbligatorio**: una scala di gradini piccola (circa 25 × 4 mm, pochi minuti) da incidere su un ritaglio della stessa tavola; si misurano col calibro il primo e l'ultimo gradino e si dice com'è il fondo. Il rilievo parte solo se l'ultimo gradino è entro il 10% della profondità voluta, altrimenti FreeLaserCut ricalcola le passate (o la potenza, se ci sono fiamme o il fondo è annerito) e chiede un nuovo test. Il test si può saltare solo spuntando una casella con l'avviso dei rischi. Le tarature riuscite si ricordano per materiale e parametri.
- La funzione è nascosta finché non viene sbloccata in *Impostazioni → Funzioni in prova…*: per ora serve alle prove sulle macchine vere prima di aprirla a tutti.
- La ricerca dei comandi del Banco non mostra le funzioni nascoste.
- Nuova prova automatica `tests/test_v1716.py` (102 controlli, 105 nel Banco: rilievo, distanza esatta e forbici); `tests/test_v07.py` aggiornata.

## 0.17.15 — 08/11/2026
- **Raggio degli angoli corretto sui rettangoli ridimensionati.** Se il rettangolo era stato ingrandito o rimpicciolito dopo il disegno, il raggio usava le misure di allora: il massimo restava quello vecchio e, superato quello, i valori più bassi sembravano non cambiare niente. Ora il raggio è in mm veri sulle misure attuali, sotto il campo si vede il massimo (metà del lato più corto) e un valore più alto diventa il massimo.
- `tests/test_v1713.py` con 7 controlli in più (28).

## 0.17.14 — 08/11/2026
Da un utente con un Acmer P3.
- **Acmer P3** nel catalogo (24W, 48W, 2W IR, 2-in-1): area dai profili ufficiali Acmer della microSD (24W e 2W IR 400 × 400 mm, 48W e 2-in-1 400 × 390), velocità fino a 800 mm/s e spot dalla pagina ufficiale, **correzione della scansione avanti e indietro già impostata** con i valori di Acmer. 55 modelli pronti.
- **Laser → Importa un profilo macchina** apre anche il **profilo .lbdev** che molti produttori mettono sulla microSD o sul sito: se ne leggono nome, area di lavoro, velocità della porta, scala di potenza, origine, asse Z, aria e correzione della scansione. I comandi G-code del file non vengono presi. Le macchine non GRBL (per esempio con controller Ruida) vengono rifiutate con il motivo.
- Nuova prova automatica `tests/test_v1714.py` (18 controlli).

## 0.17.13 — 08/11/2026
- **Raccordo anche su un angolo solo.** Nelle *Proprietà* del rettangolo, con **Ogni angolo a parte**, ogni angolo ha il suo raggio (↖ ↗ ↘ ↙; 0 = spigolo vivo): si arrotonda uno solo, alcuni o tutti con raggi diversi. I progetti già salvati restano uguali.
- **Su qualsiasi forma**: con lo strumento *Nodi* (N), tasto **A** su un nodo = arrotonda quello spigolo con un arco del raggio scelto (si ricorda l'ultimo). Funziona tra due tratti dritti (poligoni, stelle, rettangoli, disegni importati); il raggio troppo grande si limita da solo a metà dei lati.
- Nuova prova automatica `tests/test_v1713.py` (21 controlli, Classica e Banco).

## 0.17.12 — 08/11/2026
Dalle prove di due utenti.
- **Schizzo del soggetto, pennello di nuovo veloce.** Più pennellate si davano, più il pennello rallentava: a ogni movimento del mouse si ridisegnavano tutte, pezzo per pezzo (con 40 pennellate 160 millesimi di secondo a movimento). Ora le pennellate finite si disegnano una volta sola e si ridisegna solo quella in corso: 6 millesimi anche con 100 pennellate. Una pennellata ha anche un colore uniforme, senza punti più scuri dove ripassa.
- **Zoom anche sulla foto originale** in *Prepara foto*: rotella o pulsanti *Zoom originale*, tasto destro (o centrale) trascinato per spostarsi, doppio clic col tasto destro per tornare a tutta la foto. Ritaglio, Riquadro e pennelli funzionano anche ingranditi.
- **Cerchio del pennello** sotto il mouse, grande come il pennello; pennello regolabile più fine (fino a metà di prima).
- **Asse Z e autofocus con sonda** (*Laser → Asse Z e autofocus…*), per le macchine con l'asse Z motorizzato: a laser spento la testa scende piano finché la sonda tocca il materiale (comando GRBL G38.2, corsa massima limitata), lo ritocca lentamente e si porta alla distanza di fuoco. Nella finestra si vede dal vivo se la scheda sente la sonda, e se la vede come *finecorsa Z* lo dice: la sonda va collegata all'ingresso «Probe» della scheda (sulla MKS DLC32 è IO22, dal firmware ufficiale MKS), non al finecorsa Z (IO34). Errori spiegati: sonda già toccata ($6), nessun tocco entro la corsa, finecorsa, firmware senza G38.2. Nel pannello *Movimento* compaiono i pulsanti Z ▲ ▼ e *Autofocus*.
- Il simulatore conosce la sonda (G38.2, ingresso Probe o finecorsa Z) per le prove.
- Nuova prova automatica `tests/test_v1712.py` (34 controlli, Classica e Banco); `tests/test_v102.py` aggiornata (la foto originale ora ha lo zoom).

## 0.17.11 — 08/11/2026
- **Aggiornamento dal programma**: se lo scaricamento non riusciva, la finestra compariva e spariva subito senza dire niente (l'errore veniva scambiato per un «Annulla»). Ora il motivo si vede e finisce nel registro, così entra anche nel rapporto per l'assistenza.
- Gli errori passeggeri di GitHub (server occupato, errore 502/503/504, collegamento caduto a metà) si riprovano da soli fino a 3 volte; se GitHub continua a non rispondere, il messaggio lo dice e propone il sito.
- Costruzione dell'installatore: lo scaricamento di Python per Windows riprova da solo se GitHub non risponde.
- Prove automatiche: le suite dalla 0.17.2 in poi non risultano più «interrotte» su Windows a prove superate (chiusura comune in `tests/_uscita.py`). Nuova prova `tests/test_v1711.py` (10 controlli, Classica e Banco).

## 0.17.10 — 08/11/2026
(Il tag v0.17.9 era stato creato con il programma ancora alla 0.17.8, quindi l'installatore non è stato costruito: questa versione la sostituisce.)
- Il riassunto del rapporto contiene anche l'ultimo errore del programma, così i rapporti con lo stesso problema si riconoscono e si raggruppano.
- Ricevitore (`tools/rapporti/Codice.gs`, versione 2): registro dei rapporti, scrematura automatica di rapporti vuoti, doppioni e versioni vecchie, e un riepilogo raggruppato per problema quando ce ne sono abbastanza.

## 0.17.8 — 08/11/2026
- **Invia** nella finestra *Aiuto → Invia un rapporto all'assistenza…* ora c'è: il ricevitore dei rapporti del progetto è attivo, e il rapporto arriva a freelasercut@gmail.com con un clic, senza programmi di posta. Resta anche *Invia per email…*.
- Nuova prova automatica `tests/test_v178.py`; `tests/test_v177.py` prova a parte il caso senza ricevitore.

## 0.17.7 — 08/11/2026
- **Aiuto → Invia un rapporto all'assistenza…** Si racconta cosa è successo (oggetto, cosa stavi facendo, cosa ti aspettavi, cosa è successo, se succede sempre), con l'email solo se si vuole una risposta. Il rapporto ha un codice (FLC-…) e si può vedere prima con *Mostra il contenuto* o salvare come file.
  - **Invia** lo manda al progetto via Internet, senza programmi di posta (al ricevitore del progetto: un'app web di Google Apps Script sull'account freelasercut@gmail.com, `tools/rapporti/`; nel programma c'è solo il suo indirizzo pubblico, nessuna password).
  - **Invia per email…** apre il programma di posta con il messaggio per freelasercut@gmail.com già scritto e la cartella con il rapporto, da trascinare nella mail.
  - Si invia **solo con il consenso** all'informativa privacy, che la finestra riassume; niente parte mai da solo.
- **Rapporto più completo**: oltre a sistema, profilo, $$ e $I, registro della comunicazione ed errori, ora contiene la descrizione, l'ultimo lavoro (impostazioni dei livelli, ingombro, partenza, prime e ultime righe di G-code e dove si è fermato, non il disegno), le porte USB con chip e driver, le ultime copie delle impostazioni della scheda, gli ultimi comandi usati nei menu, le impostazioni di Prepara foto della foto selezionata (senza la foto), la calibrazione della camera, lingua e separatore decimale di Windows, se si usava il simulatore, velocità della porta e ultimo allarme; l'immagine della finestra solo se la si sceglie. Il nome della cartella utente viene sempre tolto.
- **Informativa privacy** aggiornata (sito, `docs/privacy.html`) con il rapporto per l'assistenza: cosa contiene, perché, dove resta (12 mesi), analisi anche con strumenti di intelligenza artificiale, diritti e come chiedere la cancellazione con il codice.
- **Linguette dei piani** (*Piano 1*, *Piano 2*…) più leggibili: scritte più scure e più grandi, fondo meno trasparente.
- Nuova prova automatica `tests/test_v177.py` (24 controlli, Classica e Banco).

## 0.17.6 — 08/11/2026
Dalle prove di un utente.
- **Il simulatore non tocca più il profilo della macchina vera.** Collegandosi al simulatore, le sue impostazioni finte (area 450 × 440, scheda «LS_ESP32-SIM», accelerazioni) entravano nel profilo della macchina, e l'homing lo salvava. Ora con il simulatore la tabella delle impostazioni si vede ma il profilo non cambia, l'homing non lo salva, staccando il simulatore torna il profilo salvato e *Riconosci la macchina* chiama il profilo «Simulatore», così non finisce mai sopra quello della macchina vera.
- **Schizzo del soggetto, pennelli precisi.** *Togli* toglieva «molto più di quello selezionato» e *Tieni* sembrava non fare niente: i pennelli si allargavano da soli ai pezzi con colori simili. Ora di partenza **Tieni e Togli agiscono esattamente dove passa il pennello**, come una gomma, con bordi netti; dove due pennellate si sovrappongono vince l'ultima. Il comportamento di prima resta con la casella **Segui i bordi** (una pennellata e sparisce un oggetto intero), e vale per le pennellate date da quel momento.
- **Riquadro**: di partenza dentro resta tutto e fuori sparisce, niente viene tolto all'interno. Con la casella **Cerca il soggetto nel riquadro** FreeLaserCut cerca da solo il soggetto dentro il riquadro, come prima.
- **Velo rosso** sulla foto originale, a sinistra: si vede subito quali parti spariscono, senza guardare il risultato.
- Gli aiuti salvati nei progetti con le versioni precedenti funzionano come allora.
- Nuova prova automatica `tests/test_v176.py` (23 controlli, Classica e Banco); `tests/test_v05.py` aggiornata (il profilo del simulatore ora si chiama «Simulatore»).

## 0.17.5 — 07/11/2026
- **Calibrazione della camera con i punti messi a mano.** Con il bersaglio inciso (i dischi da 4 mm sul cartone) il riconoscimento automatico poteva prendere per dischi anche macchie fuori dal cartone, e la calibrazione veniva sbagliata. Ora i cerchietti si possono mettere a mano sulla foto:
  - **alla fine della calibrazione** con il bersaglio inciso c'è il pulsante *Controlla i punti a mano…* (e, se la calibrazione non è riuscita, FreeLaserCut chiede se vuoi mettere tu i punti);
  - **in qualunque momento**: pannello *Camera* → *Metti i punti a mano sui dischi incisi…*. Il cartone deve essere ancora dove è stato inciso: la testa si sposta fuori dall'inquadratura (laser spento) e la camera fa una foto. Il punto di parcheggio della testa si ricorda dalla calibrazione precedente.
  - **FreeLaserCut dice quale disco cercare**: numero (lo stesso ordine in cui sono stati incisi, a serpentina dallo zero), riga e colonna, posizione sul piano e uno schema del piano con il disco in rosso. Si comincia dai quattro angoli: il n° 1 è quello vicino allo zero, davanti a sinistra.
  - Il cerchietto si **aggancia da solo** al centro del disco scuro vicino al clic. Dopo i primi 4, FreeLaserCut **trova da solo gli altri** (arancioni, da controllare): si trascinano quelli fuori posto, tasto destro per toglierne uno, *Questo disco non si vede* per saltarne uno.
  - *Calcola e usa la calibrazione* (servono almeno 9 dischi): se un cerchietto è sul disco sbagliato la precisione è troppo bassa e il più sospetto viene indicato in rosso, invece di salvare una calibrazione sbagliata.
- Nuova prova automatica `tests/test_v175.py` (19 controlli, Classica e Banco): foto simulata con 36 dischi e 6 macchie estranee, riconoscimento automatico sbagliato apposta, 4 angoli messi a mano un po' storti, calibrazione precisa entro 0,6 mm.

## 0.17.4 — 07/11/2026
- **Profilo salvato con un'area di lavoro assurda.** Un utente vedeva il piano 365 × 32764 mm anche senza il laser collegato: le versioni precedenti avevano salvato nel profilo un valore letto male dalla scheda, e il profilo resta anche disinstallando (sta nella cartella nascosta `%APPDATA%\FreeLaserCut\profiles`). La 0.17.2 controllava solo le nuove letture. Ora, all'apertura, un profilo con un'area non credibile torna all'area dichiarata dal produttore del modello (o 400 mm per il laser generico; l'asse buono resta), si salva così e un avviso dice cosa è cambiato, con il pulsante *Area di lavoro*.
- **Area di lavoro a mano, anche senza laser collegato**: nel pannello *Macchina* (nel Banco dentro l'Officina) ci sono i due campi X × Y e *Usa questa area*, che salva il profilo e ridisegna il piano. Prima si poteva solo da *Riconosci la macchina*, con il laser collegato.
- **Controlli della macchina:** la riga dell'area si confrontava sempre con la targa del Longer B1 («targa 450×440»), anche con le altre macchine. Ora si confronta con l'area dichiarata dal produttore del modello scelto, se è nel catalogo; altrimenti dice solo l'area.
- `tests/test_v173.py`: 25 controlli (11 nuovi, con un profilo salvato da 365 × 32764 mm).

## 0.17.3 — 07/11/2026
- **Schede ESP32 che restano mute anche dopo il reset morbido.** Dalle immagini di un utente su GitHub (grblHAL su ESP32 con chip USB CH9102): all'apertura della porta l'ESP32 restava in **modalità di programmazione**, dove GRBL non gira, e ripartiva solo premendo il pulsante sulla scheda. Il Ctrl+X della 0.16.3 lì non arriva. Ora, se dopo il Ctrl+X la scheda è ancora muta, FreeLaserCut la **riavvia dalle linee DTR/RTS** della porta USB: è la stessa sequenza dello strumento ufficiale di programmazione delle ESP32 e fa come il pulsante, con la scheda che riparte normale. Poi le due linee restano spente. Una volta sola e solo se la scheda è muta: le schede che rispondono subito, il Wi-Fi e il simulatore non cambiano.
  - Lo stesso anche in **Riconosci la macchina**: se la scheda non risponde, la riavvia una volta dalla porta e riprova.
  - L'avviso «la scheda non risponde» arriva dopo 9 secondi invece di 6, per lasciare a FreeLaserCut il tempo di provare da solo.
  - Nella console il messaggio di avvio dell'ESP32, che a un'altra velocità è una riga di simboli illeggibili, diventa «(messaggio di avvio della scheda a un'altra velocità: illeggibile, è normale)».
- **Strumento Misura leggibile.** La linea gialla chiara e sottile sul piano chiaro si vedeva appena. Ora la linea è arancio scuro con un bordo scuro, i due punti sono pieni e la misura sta su un'etichetta scura con il testo bianco, accanto alla linea senza coprirla. Sotto la distanza si leggono anche ΔX, ΔY e l'angolo.
- Nuova prova automatica `tests/test_v173.py` (14 controlli, Classica e Banco), con una scheda simulata che resta in programmazione finché non viene riavviata dalle linee.

## 0.17.2 — 07/11/2026
Dalle prove di un utente.
- **Area di lavoro non credibile ignorata.** Collegando il laser, il piano era diventato 400 × 234500 mm: la scheda aveva risposto `$131=234500`, probabilmente «234.500» arrivato senza il punto. Ora un'area ($130/$131) sotto 10 mm o sopra 3000 mm non diventa il piano: FreeLaserCut lo dice e rilegge le impostazioni una volta. Se il valore resta, un avviso mostra il valore, il piano che resta in uso e i pulsanti *Impostazioni della scheda* e *Rileggi*. Lo zero (corsa non impostata) resta normale, come prima.
  - Non si usa nemmeno per riconoscere il modello (*Riconosci la macchina*), con una nota che spiega come correggerlo.
  - Il **ripristino di una copia** delle impostazioni non rimanda mai un'area non credibile, e lo dice.
  - Scrivendo un valore così nella tabella delle impostazioni, FreeLaserCut chiede di ricontrollare (con il «No» già scelto).
- **Foto troppo fitte per la porta seriale.** Con il dithering ogni punto è un comando: a velocità alte la porta non riesce a mandarli abbastanza in fretta e la testa va a scatti (segnalato oltre 10000 mm/min). FreeLaserCut ora stima, dalla velocità della porta e dai punti della foto, fin dove si può andare, e lo dice nel riepilogo del pannello Laser e all'avvio.
  - All'avvio si può scegliere **Compatta e avvia**: i punti vicini con la stessa potenza diventano tratti più lunghi, solo nei livelli dove serve. Stessi toni (stessa quantità di bruciato), meno comandi (circa la metà), dettagli più fini un po' meno netti lungo la riga. Con il dithering a diffusione dell'errore la foto si rifà su punti più lunghi; con toni di grigio, retino e soglia i punti vicini si uniscono.
  - Oppure **Avvia così**, con il consiglio di abbassare la risoluzione o la velocità del livello o di alzare la velocità della porta (*Laser → Velocità della porta seriale…*).
  - In Wi-Fi e con il simulatore la stima non si fa.
- **Override sopra il 100% spiegati.** Durante il lavoro velocità e potenza si abbassano sempre, ma sopra il 100% la scheda non supera la sua potenza massima ($30) né la velocità massima degli assi ($110/$111); sui tratti corti contano anche le accelerazioni. È il comportamento di GRBL: ora lo spiegano i suggerimenti dei cursori (e dei pulsanti +/− del Banco), e lasciando un valore sopra il 100% la barra di stato dice fin dove la scheda può davvero salire.
- **Mecpow X3S 7W e X3S 12W** nel catalogo: 360 × 360 mm, 10000 mm/min, spot 0,05 × 0,07 e 0,06 × 0,08 mm, dalle pagine ufficiali Mecpow. Nota sul kit di estensione dell'asse Y (360 × 730 mm). 51 modelli pronti.
- Nuova prova automatica `tests/test_v172.py` (44 controlli, Classica e Banco).

## 0.17.1 — 07/11/2026
- **Aiuti per il soggetto dello Schizzo più prevedibili**, dopo le prove di un utente su foto vere (un'auto, un coccodrillo):
  - **Riquadro**: quello che sta fuori è sempre sfondo. Prima, se dentro il riquadro non si trovava un soggetto, si disegnava tutta la foto; ora resta il riquadro.
  - **Togli** fa sparire la parte sotto il pennello e quello che le è attaccato con colori simili (il canestro intero, l'ombra), solo intorno al pennello. Prima, se lo sfondo non si era trovato da solo, *Togli* non faceva niente.
  - **Tieni** riporta la parte sotto il pennello e quello che le è attaccato, solo intorno al pennello: non aggiunge più pezzi lontani. Su una parte che c'è già (per esempio una ruota) non cambia nulla. Prima un *Tieni* su una foto difficile poteva lasciare solo il pezzo dipinto.
  - Quando lo sfondo non si trova da solo, il riquadro *Soggetto* lo dice e suggerisce il *Riquadro*.
- **Schizzo un po' più leggero**: meno grafite nei mezzi toni, più carta (era ancora un po' «coprente»).
- `tests/test_v170.py`: 30 controlli (6 nuovi sugli aiuti).

## 0.17.0 — 07/11/2026
- **«Schizzo del soggetto» rifatto**, dopo le prove di un utente: sui volti era poco riconoscibile, il tratto era troppo «riempitivo» e lo sfondo non sempre spariva (in una foto di un'auto restavano l'ombra sul ghiaino e il canestro dietro). Tutto dentro FreeLaserCut, senza intelligenza artificiale né file scaricati.
  - **Tratto a matita più realistico:** grafite sfumata a tratti nella direzione della mano (tratti lunghi e corti sovrapposti), un secondo strato incrociato solo nelle ombre più scure, la grana della carta, contorni puliti, occhi e ombre profonde pieni e tanta carta bianca. I volti restano riconoscibili. *Intensità* rende più scuro, *Dettaglio* fa i contorni più fini.
  - **Aiuti per il soggetto:** con l'effetto Schizzo in *Prepara foto* compare il riquadro *Soggetto*. **Riquadro**: trascina sulla foto a sinistra un rettangolo intorno al soggetto (quello che resta fuori è sfondo). **Tieni** e **Togli**: pennellate su quello che deve restare o sparire (ombre, oggetti dietro), con il pennello grande quanto vuoi. *Togli gli aiuti* li cancella. Gli aiuti girano con la foto, valgono anche con il ritaglio e si salvano nel progetto.
  - Senza aiuti il soggetto si cerca come prima, nel riquadro centrale della foto.
- Nuova prova automatica `tests/test_v170.py` (24 controlli, Classica e Banco): soggetto con riquadro, «togli» sull'ombra, «tieni» sul palo, tratto, finestra Prepara foto usata con il mouse.

## 0.16.3 — 07/11/2026
- **Schede ESP32 che restano mute dopo la connessione.** Con alcune schede ESP32, per esempio con il chip USB CH9102 e grblHAL, dopo l'apertura della porta la scheda non rispondeva finché non si premeva il pulsante di reset sulla scheda. Ora, se in 2,5 secondi dalla connessione la scheda non ha mai risposto, FreeLaserCut le manda da solo un reset morbido (Ctrl+X, lo stesso del pulsante) e poi richiede le sue informazioni. Succede una volta sola e solo se la scheda è muta: le schede che rispondono subito, il Wi-Fi e il simulatore non cambiano. Se nemmeno così risponde, resta l'avviso della 0.16.1 con *Riconosci la macchina* e *Velocità a mano…*. Segnalato e provato da un utente su GitHub con un laser CO2 (grblHAL a 250000 e 230400 baud).
- Nuova prova automatica `tests/test_v163.py` (10 controlli, anche con una scheda simulata che resta muta finché non riceve il reset).

## 0.16.2 — 07/11/2026
- **Corretto: homing non riuscito preso per buono.** Se l'homing veniva interrotto da un allarme (per esempio 6, «Homing interrotto da un reset») e la scheda si riavviava e si sbloccava da sola, come fa la scheda LGT del Longer B1, FreeLaserCut prendeva la posizione di quel momento per lo zero della macchina. Pensava di avere le coordinate «negative» e mandava contorno e lavoro fuori dall'area: la macchina rispondeva con l'errore 15 e l'allarme 2 e il lavoro si fermava subito in partenza. Ora un homing con un allarme (o con un riavvio della scheda a metà) non vale: resta l'avviso dell'allarme con *Homing* per rifarlo. Visto in un rapporto per l'assistenza.
- **Messaggio più chiaro:** se un lavoro si ferma per un allarme e subito dopo la scheda si riavvia, il messaggio dice l'allarme (per esempio «Comando oltre l'area di lavoro») invece di «La scheda si è riavviata durante il lavoro».
- **Foto del test dal telefono:** la finestra con il codice QR si apre davanti. Su Windows restava dietro la finestra del Test materiale e bisognava spostarla per vederla.
- Nuova prova automatica `tests/test_v162.py` (11 controlli, Classica e Banco), con la sequenza vera del rapporto.

## 0.16.1 — 07/11/2026
- **Velocità della porta seriale anche a mano.** Di partenza resta 115200 baud (quella standard di GRBL) e *Laser → Riconosci la macchina…* continua a provare da sola 115200, 250000, 230400, 57600, 38400 e 9600 e a salvare quella giusta. Per chi sa che la sua scheda usa un'altra velocità c'è ora *Laser → Velocità della porta seriale…* (anche con il **tasto destro su Connetti**): si sceglie dall'elenco o si scrive il valore (da 1200 a 2000000), si prova con **Prova questa velocità** (apre la porta e chiede alla scheda chi è, senza muovere niente e senza cambiare il profilo) e solo con **Salva nel profilo** diventa quella che usa Connetti. In Wi-Fi e con il simulatore la velocità non conta e la finestra lo dice.
- **Avviso se la scheda non risponde:** se dopo la connessione la scheda resta muta per qualche secondo (di solito velocità sbagliata), compare un avviso con *Riconosci la macchina* e *Velocità a mano…*. Prima sembrava collegata ma non succedeva niente.
- Nuova prova automatica `tests/test_v161.py` (17 controlli, Classica e Banco).

## 0.16.0 — 07/11/2026
- **Materiali imparati: FreeLaserCut impara il tuo legno.** Ogni materiale, e ogni tavola, risponde al laser a modo suo. Dalla foto di un test materiale FreeLaserCut misura come ha risposto il tuo materiale e se lo ricorda; poi lo usa per prevedere il risultato, scegliere la potenza e correggere le foto. Funziona con qualsiasi laser GRBL e non serve niente in più: bastano il test con i riferimenti e una foto (dal telefono, da un file o dalla camera).
  - **Impara:** nel risultato di *Leggi la foto del test* c'è il pulsante **Impara questo materiale…**: un nome nuovo (per esempio «Tiglio 3 mm») oppure **affina** un materiale già imparato. Da ogni quadrato FreeLaserCut ricava quanto diventa scuro il materiale con quella energia (potenza, velocità e interlinea insieme) e il suo colore vero. La curva è sempre crescente: più energia non dà mai un tono più chiaro.
  - **Si affina a ogni foto:** ogni nuovo test dello stesso materiale si aggiunge ai precedenti; le foto più recenti pesano di più, così se la tavola o il lotto cambiano la curva li segue. Si tengono le ultime 12 foto. Se la luce della foto non è uniforme lo dice.
  - **Laser → Materiali imparati…:** l'elenco dei materiali con la loro curva (quanto scurisce a ogni potenza, alla velocità scelta, con i punti misurati) e sotto i **colori che avrà il tuo legno**. Scegli un livello e un **tono** con il cursore: FreeLaserCut dice che potenza serve a quella velocità e, con *Applica al livello*, la imposta (si annulla con Ctrl+Z). Se al 100 % non ci arriva propone la velocità giusta. I valori fuori da quelli provati nei test sono segnati come stima.
  - **Foto con i toni giusti:** il legno non scurisce in proporzione alla potenza (i primi gradi scuriscono molto, poi satura) e nelle foto in scala di grigi i toni scuri si impastano. Scegliendo il materiale imparato nel livello (*Impostazioni del livello → Immagine → Materiale imparato*, oppure *Applica al livello* dalla finestra) i grigi della foto diventano toni **equidistanti sul tuo legno vero**, tra la potenza minima e la massima del livello. Per un livello Immagine *Applica* propone anche le potenze minima e massima adatte a quel materiale.
  - **Anteprima che prevede il risultato:** nell'anteprima del lavoro, in *Resa realistica*, i materiali imparati sono nell'elenco (parte da quello usato dal disegno) e mostrano scurezza e colori misurati sul tuo legno, per scritte, riempimenti e foto. In *Prepara foto* la nuova voce **Sul materiale** mostra in «Come verrà incisa» il risultato previsto su quel legno, con la potenza del livello; con *Usa la potenza consigliata* imposta le potenze adatte.
  - **Da dare a qualcuno:** *Esporta…* salva un materiale imparato in un file `.json`, *Importa…* lo aggiunge (anche da un amico con la stessa macchina). Nessun invio in rete. Se apri un progetto che usa un materiale imparato che non c'è su quel computer, il lavoro si fa lo stesso con i toni come prima e c'è un avviso.
  - **Attenzioni:** il nero pieno di una foto non prende di colpo tutta la potenza quando il legno è già saturo (si ferma dove il legno smette di scurirsi davvero); con il tratteggio incrociato la potenza tiene conto della seconda passata; le linee di taglio non sono nell'elenco dei livelli; se cambi l'interlinea nella finestra va anche sul livello; un materiale della libreria applicato a un livello toglie la curva imparata del precedente; un test senza titolo non viene mescolato con un materiale già imparato. Se l'archivio dei materiali imparati non si riesce a leggere (per esempio modificato a mano) non viene sovrascritto: resta da parte con un altro nome.
- **Taratura da foto sui materiali che il laser schiarisce** (ardesia, alluminio anodizzato nero): se la maggior parte dei quadrati è più chiara del materiale nudo, la misura va dal nudo al bianco pieno. Prima quasi tutti i quadrati risultavano «al massimo» e i valori proposti erano poco utili. Sul legno la lettura è identica a prima.
- Nuova prova automatica `tests/test_v160.py` (78 controlli, con l'interfaccia Classica e con Banco): curva da foto sintetiche di un legno con risposta nota, previsione di un test mai visto, toni equidistanti, ardesia, legno che cambia, file rovinati, G-code, anteprima e finestre. In più 6.000 curve casuali senza errori e una revisione indipendente del codice, con i punti importanti sistemati.

## 0.15.0 — 06/11/2026
- **Piani di lavoro: più lavori nello stesso progetto.** Mentre il laser incide un piano si prepara già il successivo, senza toccare il lavoro in corso.
  - **Linguette sul piatto:** in alto a sinistra, attaccate al bordo del piano disegnato, ci sono le linguette *Piano 1*, *Piano 2*… e il **+** per aggiungerne uno. Clic su una linguetta per passare a quel piano, oppure **Ctrl+PagSu / Ctrl+PagGiù**; doppio clic per rinominarlo (per esempio «Coperchio»); tasto destro per spostarci gli oggetti selezionati, duplicarlo o eliminarlo. Le linguette seguono zoom e spostamenti; se il bordo del piano esce dalla vista restano in alto. Le stesse voci sono in *Modifica → Piani di lavoro*.
  - **Stessa macchina, stessi livelli:** ogni piano ha solo i suoi oggetti; profilo della macchina, area di lavoro e impostazioni dei livelli sono in comune. Anteprima, tempo stimato, *Salva G-code*, contorno, nesting, Puzzle e Scultura lavorano sul piano attivo, e si incide sempre il piano attivo.
  - **Vista d'insieme:** il pulsante accanto al **+** (o **Ctrl+Maiusc+O**, o *Modifica → Piani di lavoro*) mostra tutti i piani affiancati e in ordine (1, 2, 3…, quattro per riga), ognuno con il suo piano, il nome e il numero di oggetti; il piano in incisione ha il bordo arancione, l'avanzamento e il punto dove passa il laser, che si aggiorna mentre incide. Rotella per lo zoom, trascina per spostare, doppio clic sul vuoto per rivederli tutti; un clic su un piano lo apre per modificarlo, Esc torna alla vista normale. Serve per guardare: lì non si modifica niente (i tasti che modificano i disegni non fanno nulla; Avvia, Pausa, Stop, Salva e il cambio di piano funzionano). Ogni piano viene disegnato una volta e riusato, così resta veloce anche durante l'incisione.
  - **Progetti grandi:** con foto vettorializzate o serie di migliaia di pezzi su un piano, il grigio sugli altri piani usa un contorno semplificato: spostare e ingrandire la vista resta veloce.
  - **Riferimenti visibili:** gli oggetti degli altri piani si vedono in grigio sotto il piano attivo (non si selezionano e non vengono incisi); l'icona a forma di strati accanto al **+** li nasconde. Durante l'incisione si vedono anche il percorso del lavoro, la testa e la traccia, da qualunque piano.
  - **Mentre incide:** la linguetta del piano in incisione ha ▶ e l'avanzamento in percentuale. Sugli altri piani si disegna liberamente; nell'interfaccia Banco la cabina di comando si fa da parte (restano la scritta *Incisione in corso* e i pulsanti Pausa e Stop) e torna completa riaprendo il piano in incisione. Il piano in incisione non si può eliminare.
  - **Annulla per piano:** ogni piano ha la sua cronologia; annullare su un piano non cambia gli altri, né i livelli modificati lavorando su un altro piano. *Sposta su un altro piano* si annulla dal piano di partenza (gli oggetti tornano e spariscono dall'altro; se nel frattempo là sono stati raggruppati o eliminati lo dice invece di duplicarli). Un livello non viene mai tolto da un annulla se un altro piano lo usa. Copia e incolla funzionano fra un piano e l'altro.
  - **Un solo file:** tutti i piani, con i nomi e il piano attivo, si salvano nello stesso progetto `.flcut`. I progetti di prima si aprono come *Piano 1*; un progetto con più piani aperto con una versione precedente mostra solo il primo piano (e, se lo si salva con quella versione, gli altri piani si perdono). Con un piano solo il file è identico a prima.
  - I livelli liberi scelti da Puzzle, Scultura, codici QR e a barre e strumenti tengono conto di tutti i piani; importando un `.lbrn2` un livello usato su un altro piano tiene le sue impostazioni; foto e disegni restano su livelli separati anche fra piani diversi.
  - Mentre il laser incide un piano: l'anteprima di un altro piano non copre sulla tela il percorso del lavoro in corso; i numeri di serie avanzano con i testi del piano inciso; se la scheda chiede di rifare la verifica (G55) dopo che sei passato a un altro piano, il lavoro non riparte da solo; la ripresa dopo un'interruzione resta del piano che si stava incidendo.
  - Scorciatoie: **Ctrl+Maiusc+N** nuovo piano, **Ctrl+PagSu / Ctrl+PagGiù** piano precedente / successivo (anche in *Aiuto → Scorciatoie da tastiera*). La rotella sopra le linguette fa lo zoom e non cambia piano; con molti piani compaiono le frecce; nel Banco le linguette non finiscono sotto i pannelli.
  - Collegamento con Claude (MCP): lo stato dice il piano attivo e l'elenco dei piani; *nuovo progetto* e *apri* non buttano via il lavoro non salvato degli altri piani.
- **Corretto (c'era anche prima):** copiando, duplicando o mettendo in serie un gruppo che contiene altri gruppi, i gruppi interni restavano con lo stesso codice dell'originale; separandoli si avevano due forme con lo stesso codice e annulla/selezione potevano confondersi. Ora ogni copia ha codici nuovi.
- Nuova prova automatica `tests/test_v150.py` (92 controlli con l'interfaccia Classica, 94 con Banco: anche un lavoro vero sul simulatore mentre si disegna sull'altro piano, un avvio con verifica, linguette e vista d'insieme usate con il mouse). In più, prima della pubblicazione: prove anche con la grafica vera (X11) oltre che senza schermo, avvio completo del programma, e 25.500 sequenze casuali di 120 operazioni (aggiungi, elimina, raggruppa, sposta fra piani, livelli, annulla/ripeti, duplica ed elimina piani, salva e riapri) senza forme doppie, perse o livelli senza impostazioni.

## 0.14.2 — 06/11/2026
- **Scultura 3D: niente più blocchi con i modelli scomodi.** Un portachiavi 3D (basso e largo) con l'altezza di partenza di 120 mm diventava una scultura larga più di 2 metri, di centinaia di pezzi più grandi del foglio: «Crea i pezzi» restava fermo per decine di minuti e, chiusa la finestra, il programma continuava a lavorare in sottofondo.
  - **Altezza giusta da subito:** aprendo un file `.stl` o `.obj` l'altezza è quella vera del modello (in mm), ridotta solo se la base non entrerebbe nel foglio. Lo stesso quando si cambia l'asse verticale. L'altezza minima ora è 5 mm, così un oggetto basso resta basso.
  - **Avvisi prima:** sotto le misure compare in rosso se ci sono pezzi più grandi del foglio (con le misure del più grande), se servono più di 10 fogli o se i pezzi sono più di 300. Premendo *Crea i pezzi* in questi casi il programma chiede conferma: *Crea comunque* oppure *Torna alle misure*.
  - **Sempre interrompibile:** i calcoli lunghi della scultura e la sistemazione dei pezzi sui fogli mostrano l'avanzamento con il pulsante *Annulla*. Annullando non viene aggiunto nulla al progetto e i livelli restano come prima.
  - **Molto più veloce:** i pezzi vengono preparati una volta sola, quelli più grandi del foglio si mettono subito da parte (a destra, come prima), su un foglio pieno non si provano i pezzi che non ci starebbero e i pezzi uguali (le fette di un oggetto estruso, come un portachiavi o una targa) si riconoscono. Il caso del portachiavi da 168 pezzi passa da oltre mezz'ora a circa 30 secondi; con l'altezza giusta, circa un secondo. Anche il calcolo delle fette è circa 7 volte più veloce.
- Nuova prova automatica `tests/test_v142.py` (21 controlli).

## 0.14.1 — 06/11/2026
- **Anteprima 3D della Scultura disegnata dalla scheda grafica** (*Strumenti → Scultura 3D da modello…*). Prima la disegnava il processore, punto per punto: era lenta (fino a qualche secondo a ogni movimento) e, mentre si girava, sgranata. Ora:
  - si gira e si avvicina in tempo reale, anche con centinaia di pezzi o modelli da milioni di triangoli (oltre i 900.000 l'anteprima usa una copia alleggerita; i pezzi si calcolano sempre sul modello vero);
  - bordi lisci, luce calcolata punto per punto che segue la vista (le facce verso di te sono sempre illuminate), venature del compensato, bordi bruciati dal laser e, negli strati, la riga fra una fetta e l'altra;
  - pavimento con la griglia, ombra morbida che cade dietro la scultura e ombra di contatto dove la scultura tocca terra;
  - le facce con i fori e le forme concave sono disegnate esatte;
  - *Monta* è più fluido: ogni pezzo scende con più passaggi.
- La scheda grafica si usa tramite OpenGL, già compreso in FreeLaserCut: niente da installare. Sotto l'anteprima c'è scritto quale si sta usando, con il nome della scheda grafica; se OpenGL è fatto dal processore (desktop remoto, macchine virtuali) lo dice, perché è più lento.
- **Anteprima semplice sempre di riserva**, quella di prima, che funziona su ogni PC:
  - si usa da sola se OpenGL manca o non va (PC vecchi, desktop remoto, macchine virtuali) o se la scheda grafica dà un errore, e lo dice;
  - si può scegliere a mano togliendo la spunta *Usa la scheda grafica*; la scelta si ricorda;
  - se il driver della scheda grafica chiudesse il programma, alla volta successiva la finestra riparte da sola con l'anteprima semplice e lo scrive; se l'anteprima non disegna nulla entro pochi secondi, si passa da soli a quella semplice;
  - la prova della scheda grafica si fa solo quando serve: con la spunta tolta OpenGL non viene nemmeno toccato.
- Nuova prova automatica `tests/test_v141.py` (33 controlli: anche il disegno vero con la scheda grafica, confrontato con l'anteprima semplice, i fori, le forme concave, il montaggio e i modelli enormi).

## 0.14.0 — 05/11/2026
- **Scultura 3D da modello** (*Strumenti → Scultura 3D da modello…*, nel Banco il pulsante *Scultura*): un modello 3D diventa una scultura di legno da tagliare al laser.
  - Si apre un file `.stl` (binario o di testo) o `.obj`, oppure si usa uno dei modelli inclusi per provare: cuore, stella, sfera, vaso, ciambella. Si scelgono l'asse verticale del modello, l'altezza finita e lo spessore del materiale.
  - **A strati (da incollare)**: il modello viene tagliato a fette dello spessore del legno. Su ogni fetta è inciso, leggero, il contorno della fetta sopra (così si sa dove appoggiarla) e il suo numero, scritto dove possibile nella parte che la fetta successiva coprirà. Le fette con più parti si chiamano 12A, 12B…
  - **A incastro (senza colla)**: sagome incrociate lungo X e lungo Y, con le fessure larghe quanto il legno (più il *Gioco delle fessure*, per legni più spessi o più sottili del previsto): le X hanno le fessure dall'alto, le Y dal basso. Il numero di sagome si sceglie o lo calcola *Automatico*. Le sagome che non si incastrerebbero vengono tolte con un avviso.
  - **Anteprima 3D** fatta da FreeLaserCut, senza bisogno di schede grafiche particolari: si gira trascinando, si avvicina con la rotellina, doppio clic per tornare alla vista iniziale. Tre viste: il modello, la scultura in legno con i bordi bruciati e il montaggio pezzo per pezzo, con il cursore o con ▶ *Monta*.
  - Anche i modelli scaricati meno curati si aprono: STL con qualche byte in più alla fine, modelli fatti di più corpi sovrapposti (restano pieni dove si toccano), triangoli girati al contrario, piccoli buchi nella superficie (i contorni si chiudono da soli, con un avviso). Con i modelli molto grandi (fino a 2 milioni di triangoli) l'anteprima usa una copia alleggerita, mentre i pezzi si calcolano sempre sul modello vero.
  - Gli incroci delle sagome sono controllati su tutto lo spessore del legno, non solo sulla linea di mezzo: anche dove due sagome si sfiorano c'è la fessura, e si montano sempre facendo scendere le Y sulle X.
  - *Crea i pezzi* li sistema sui fogli della misura scelta (di partenza quella del piano), con i fogli numerati. Due livelli nuovi in modalità *Linea*: «Scultura: segni» (leggero) e «Scultura: taglio», eseguiti per ultimi; prima di avviare vanno impostati per il materiale. Un pezzo più grande del foglio viene messo a destra, da sistemare a mano. Tutto si annulla con un solo *Annulla*.
- **Nuovo effetto «Schizzo del soggetto (sfondo tolto)»** in *Prepara foto* → *Effetto*, per chi trovava il ritratto a matita troppo scuro e voleva il primo piano in risalto.
  - Il programma trova da solo il soggetto in primo piano (persona, animale, oggetto) usando i colori della foto e toglie lo sfondo: resta carta bianca, niente da incidere.
  - Il soggetto è disegnato con toni chiari, tratti che seguono il verso del pelo e delle forme e scuri pieni solo dove servono (occhi, naso, ombre profonde).
  - *Intensità* scurisce la mano, *Dettaglio* aggiunge o toglie tratti. Il risultato è sempre lo stesso fra anteprima e incisione.
  - Tutti gli altri effetti restano com'erano, compresi «Matita» e «Ritratto a matita».
- Nuova prova automatica `tests/test_v140.py` (53 controlli).

## 0.13.6 — 05/11/2026
- **Puzzle da foto** (*Strumenti → Puzzle da foto…*, nel Banco il pulsante *Puzzle*): la foto selezionata, o una da scegliere, diventa un puzzle da incidere e tagliare.
  - Si scelgono misure, numero di pezzi (da 4 a 1000), grandezza degli incastri e forma: rettangolo, cuore, cerchio, ovale o una forma chiusa disegnata da te (selezionala insieme alla foto).
  - Gli incastri (testa e collo) sono disegnati da FreeLaserCut con piccole differenze di grandezza, posizione e inclinazione, e le linee sono leggermente mosse, come nei puzzle veri. *Rimescola* dà un altro puzzle; lo stesso puzzle si ritrova sempre uguale fra anteprima e lavoro.
  - Dentro una forma, gli incastri che uscirebbero dal bordo diventano lati dritti e i pezzetti troppo piccoli si uniscono al vicino. Nessun pezzo resta attaccato a un altro per un filo sottile.
  - La finestra mostra il collo più stretto degli incastri e avvisa se pezzi o colli sono troppo piccoli per il legno.
  - Due livelli: la foto in modalità *Immagine* (se era già su un livello Immagine resta lì, con il suo metodo) e i tagli in modalità *Linea* («Puzzle: taglio»), messi per ultimi. Il lavoro incide prima la foto, poi taglia i lati interni e per ultimo il contorno, così il foglio non si sposta. Fuori dalla forma la foto non si incide.
  - Con *Senza foto* si creano solo i tagli, per un puzzle da dipingere o da incidere dopo.
  - Una foto ruotata o dentro un gruppo non si usa: il programma dice come sistemarla. Una forma disegnata che si incrocia (una stella a cinque punte fatta con una linea sola) diventa il suo bordo esterno; le forme senza area vengono rifiutate con un messaggio chiaro. I pezzi hanno sempre almeno 3 mm di lato.
- **Aggiornamenti non più bloccati dal collegamento con Claude.** Chi usa FreeLaserCut con l'app Claude ha un piccolo programma (il server MCP) che usa il Python di FreeLaserCut: l'installatore lo vedeva occupato e chiedeva di chiudere FreeLaserCut anche se era già chiuso. Ora l'installatore chiude da solo solo quel processo, anche a ogni «Riprova»; il collegamento torna attivo riaprendo Claude (o da solo, se Claude lo riavvia). FreeLaserCut aperto non viene mai chiuso senza chiedere. Se l'avviso resta, il messaggio dice di chiudere anche Claude.
- Nuova prova automatica `tests/test_v136.py` (49 controlli).

## 0.13.5 — 05/11/2026
- **Nuovo effetto «Ritratto a matita»** in *Prepara foto* → *Effetto*, per chi voleva un vero disegno a matita come i ritratti fatti a mano. «Matita» resta com'era.
  - Contorni a tratti di matita che seguono le forme e sbordano un poco, come fa chi disegna.
  - Ombre a tratteggio diagonale, incrociato nelle zone più scure, e una leggera grana della carta.
  - I chiari restano carta bianca: lo sfondo non si incide, nemmeno quando è quasi bianco con il rumore della foto.
  - *Intensità* scurisce la mano, *Dettaglio* sceglie tratti più fini o più morbidi. Misure in millimetri, anche per tratteggio e grana: anteprima e incisione uguali.
- **Partenza delle immagini a scelta**: *Impostazioni di taglio* → scheda *Immagine* → *Partenza*.
  - Dall'alto (come sempre) o dal basso, con righe orizzontali.
  - Da sinistra o da destra, con righe verticali.
  - La foto incisa è la stessa: cambia solo il percorso della testa. Di solito le righe orizzontali sono più veloci, perché lungo X si muove solo la testa e lungo Y tutto il portale.
  - La correzione della scansione avanti e indietro (*Laser → Correzione della scansione…*) è misurata lungo X, quindi vale per le righe orizzontali; con le righe verticali non viene applicata.
- **Retino spiegato**: passando con il cursore su *Retino: cella* e *Retino: angolo* compare la spiegazione. I due campi sono attivi solo con il metodo *Mezzetinte (retino)*, l'unico che li usa.
- **Longer Ray5 10W e 20W separati** (49 modelli pronti), con i dati della pagina ufficiale Longer:
  - Ray5 10W: 400 × 400 mm, 10.000 mm/min, spot 0,06 mm;
  - Ray5 20W: dichiarati 400 × 365 mm, qui 365 × 365 per prudenza perché non è indicato quale lato è l'asse X; spot 0,08 × 0,10 mm. Collegandolo, il Ray5 20W viene riconosciuto dall'area letta dalla scheda.

  Chi aveva già scelto la vecchia voce «Longer Ray5 10W / 20W» tiene il suo profilo così com'è.
- **Testi più neutri**: il programma non cita più altri programmi in modo particolare. I progetti `.lbrn2` e `.lbrn` si aprono come prima (*File → Apri*, *Importa*).
- **Logo con il bordo bianco** intorno all'icona, ai suoi elementi e alla scritta: più definito sugli sfondi grigi e scuri. La firma nascosta nel logo è stata reinserita e controllata.
- Nuova prova automatica `tests/test_v135.py` (50 controlli).

## 0.13.4 — 05/11/2026
- **8 modelli pronti in più (48 in tutto)**, con i dati controllati due volte, in modo indipendente, sulle pagine ufficiali dei produttori:
  - Mecpow X3 5W, X3 Pro 10W, X4 22W / X4 Pro 22W, X4 Pro 40W, X5 Pro 33W;
  - Longer Ray5 Mini;
  - Creality CR-Laser Falcon 5W;
  - Atomstack A70 Max.

  Ogni modello ha il link alla sua pagina ufficiale. Quando il produttore dichiara due lati diversi senza dire quale è l'asse X, FreeLaserCut usa il più corto per tutti e due, così la testa non va mai contro il telaio. Collegando la macchina l'area vera si legge comunque dalla scheda, e la nota del modello lo spiega. Le schede Mecpow si riconoscono dal messaggio di avvio.
- **Esclusi per ora** perché le pagine ufficiali mancano o si contraddicono: Atomstack A24/X24 Ultra e X70 Max, Sculpfun S6 Pro, Ortur LM2 Pro S1, xTool D1, Two Trees TS3, NEJE Max 4, Wainlux. Restano da decidere, con dati parziali: Elegoo PhecdaLaser, Longer Ray5 20W (area diversa dal 10W), Sculpfun S30 Ultra.
- **Profili macchina da condividere** (*Laser → Esporta il profilo della macchina…* / *Importa un profilo macchina…*, file `.flcprofile`).
  - Chi ha regolato bene una macchina che non è in catalogo può passare il profilo ad altri.
  - All'importazione ogni valore viene controllato. Sono rifiutati:
    - aree o velocità fuori misura;
    - comandi dell'aria diversi da M7, M8, M9, M106 e M107 (un profilo non può accendere il laser);
    - file che non sono profili.
  - Il profilo importato è segnato «dalla comunità», separato dai modelli verificati, e non ne sovrascrive mai uno esistente.
  - Le prove fatte sulla macchina di chi l'ha esportato (assi provati, coordinate dopo l'homing) ripartono da zero, e il programma chiede la prova delle frecce.
  - Niente viene scritto nella scheda.
- **Canale YouTube**: *Aiuto → Video tutorial su YouTube* apre il canale [Free Laser Cut](https://www.youtube.com/@FreeLaserCut); il link è anche nel README e nella pagina web.
- La pagina web elenca tutti i 48 modelli pronti (prima ne mostrava solo una parte).
- Nuova prova automatica `tests/test_v134.py` (24 controlli).

## 0.13.3 — 05/11/2026
- **Effetti per le foto** in *Prepara foto* → *Effetto*: **Matita**, **Carboncino**, **China (contorni)**, **Fumetto**, **Incisione a linee** (come le banconote), **Linee ondulate**, **Puntinismo**, **Posterizza**, **Rilievo**.
  - Ogni effetto ha due cursori: *Intensità* e un secondo che cambia nome secondo l'effetto (finezza del tratto, dettaglio, righe fitte, punti piccoli, numero di toni). Per le righe si sceglie anche la direzione: orizzontali, verticali o diagonali.
  - Righe e punti hanno misure in millimetri sul materiale, quindi l'anteprima mostra quello che verrà inciso anche con foto molto grandi.
  - Le foto da molti megapixel si elaborano alla risoluzione che serve al laser (fino a 14 punti per mm), così anche gli effetti più pesanti restano veloci.
  - Il bianco resta bianco: sfondo tolto, forma ovale e bordi sfumati non si incidono con nessun effetto (nel fumetto, nella posterizzazione e nel rilievo il tono più chiaro è bianco pieno).
  - China e linee sono già in bianco e nero e si incidono veloci senza retinatura. Matita, carboncino e rilievo rendono meglio con i metodi a punti.
  - La foto originale resta nel progetto: riaprendo *Prepara foto* l'effetto si cambia o si toglie. Funziona anche con *Linee e riempimento* (per esempio China → vettoriale) e con la *Prova foto*.
- **Corretto (solo nelle prove automatiche):** la prova di «Porta la testa qui» con l'origine utente dipendeva dai tempi e su Windows falliva. Ora fissa l'origine sulla scheda simulata. Il programma era già corretto.
- Nuova prova automatica `tests/test_v133.py`.

## 0.13.2 — 04/11/2026
Versione di controllo: revisione completa delle parti delicate (comunicazione con la scheda, assi, configurazione guidata, foto) con una seconda lettura indipendente del codice. Ogni correzione ha la sua prova automatica (`tests/test_v132.py`, `tests/test_v130.py`).

**Sicurezza della macchina**
- **Corretto (grave): una verifica chiesta mentre la macchina non era ferma poteva eseguire davvero il lavoro, con il laser.** La verifica manda `$C` per entrare in modalità di prova. A testa in movimento la scheda lo rifiuta (error:8) e le righe accodate dietro partivano davvero, per esempio premendo *Verifica* durante un *Contorno*. Ora:
  - la verifica parte solo a macchina ferma;
  - `$C` viaggia da solo e le righe partono solo dopo il suo «ok»;
  - se la scheda lo rifiuta, la verifica si chiude senza inviare niente e lo spiega.
- Avvio e verifica bloccati con un messaggio chiaro anche quando la macchina sta ancora facendo un contorno, uno spostamento o è in pausa.
- **Corretto: se la scheda si riavvia a metà lavoro** (calo di tensione, watchdog) il lavoro risulta interrotto e si può riprendere. Prima il programma restava «in lavoro» per sempre.
- **Corretto: una riga di G-code più lunga del buffer della scheda** (file esterni) faceva restare fermo il lavoro senza spiegazioni. Ora il lavoro viene rifiutato subito, con il numero della riga.
- **Comunicazione più robusta:**
  - un errore imprevisto su una risposta della scheda non ferma più la lettura;
  - la verifica che si blocca non si può più chiudere due volte;
  - in Wi-Fi una scrittura lenta non fa più cadere il collegamento.
- **Puntino:** una potenza oltre il 5% salvata non viene più ripresa da sola alla riapertura; si riparte dal 5% e la conferma va data di nuovo.
- **Limiti software della scheda:** il controllo prima dell'avvio ora tiene conto degli assi invertiti.
- Un avviso d'allarme compare sempre, anche se in alto c'era un suggerimento.

**Configurazione guidata e assi**
- **Corretto: con un profilo fuori catalogo** (scheda riconosciuta, profilo rinominato) il primo passo proponeva il Longer B1 e *Avanti* fino in fondo sostituiva il profilo. Ora in cima c'è «Il profilo attuale: …». Probabilmente è il motivo per cui ad alcuni, dopo l'aggiornamento, il programma «tornava» al Longer B1.
- **Assi provati con le frecce:** il loro verso resta quello provato. Dopo l'homing si ricalcolano solo gli assi non provati. Prima, provando un solo asse, l'homing poteva rovesciare proprio quello.
- **«Non lo so» o *Avanti* senza scegliere l'angolo:** gli assi restano com'erano. Prima davano per vero «davanti a sinistra» e, sulle macchine con coordinate negative, il primo homing poteva capovolgere il lavoro.
- L'angolo dello 0 mostrato si ricava sempre da come si muove davvero la macchina, quindi non resta indietro dopo l'homing. Un angolo salvato in automatico dalla 0.13.0/0.13.1 senza prove non viene più dato per vero.
- Scegliendo nella configurazione un altro modello, il nuovo profilo non eredita gli assi della macchina di prima; un homing fatto durante la configurazione non viene annullato da *Fine*.
- **Prova delle frecce:**
  - se la scheda rifiuta lo spostamento perché la testa è sul bordo, ora lo spiega e non conta come prova (prima sembrava un asse al contrario);
  - con la macchina in allarme compare il pulsante *Homing*.
- **Porta la testa qui** con *Origine utente* va sull'origine, dove il lavoro inciderà davvero. Con *Posizione attuale della testa*, anteprima e rombo seguono la testa quando si sposta (senza ricalcolare il lavoro: resta tutto fluido). Con il rotativo e l'asse Y invertito anche contorno e anteprima grande sono al posto giusto.
- Al primo avvio su un PC nuovo non compare più la striscia «Novità» dietro la configurazione.

**Foto e disegni**
- **Corretto: foto e scritta sullo stesso livello** (per esempio un portachiavi): se ne incideva una sola, perché un livello in modalità Immagine incide solo le foto e gli altri solo i disegni. Ora foto e disegni restano su livelli separati:
  - importando una foto dove c'è già una scritta;
  - scrivendo sul livello di una foto;
  - spostando insieme foto e scritta su un livello.
  Quello che si sposta va sempre su un livello nuovo, con le impostazioni di base (mai su un livello già usato, che potrebbe essere un taglio), e la barra di stato dice dove è finito.
- Una foto rimasta su un livello che non è in modalità Immagine (progetti vecchi) ora dà un avviso prima dell'avvio; prima veniva saltata in silenzio.
- **Progetti .lbrn2:** se lo stesso colore ha sia foto sia disegni, la foto va su un livello suo con le impostazioni da immagine e i disegni restano con le loro. Prima i disegni di quel colore sparivano dal lavoro.
- **Formati delle immagini:**
  - le foto dei telefoni scattate in verticale arrivano dritte (rotazione EXIF);
  - le immagini a 16 bit non diventano più bianche;
  - i PNG con un colore trasparente restano trasparenti.
  Provati PNG, JPEG (anche CMYK), WEBP, GIF, TIFF e BMP a 1 bit.
- **Velocità in mm/s:** aprire e chiudere un campo non cambia più la velocità salvata (prima 1000 → 1002 mm/min, 50 → 48 mm/min).
- Una copia delle impostazioni della scheda modificata a mano con un'altra codifica non blocca più la connessione.

**Altro**
- Le prove automatiche su Windows misurano la barra dei nomi con lo stile del programma (prima con quello nativo di Windows 11, che FreeLaserCut non usa).
- Pubblicazione della Release più robusta: se GitHub dà un errore momentaneo, il passo riprova e completa la Release rimasta a metà.
- La 0.13.1 non è stata pubblicata come Release (errore temporaneo di GitHub): le sue novità arrivano con questa versione.

## 0.13.1 — 04/11/2026
- **Livello di aiuto** (*Impostazioni → Livello di aiuto*, e lo stesso sottomenu in *Aiuto*). Prende il posto di *Mostra i nomi sotto i comandi* e di *Modalità esperto*, che potevano sembrare in contrasto e lasciavano una voce grigia. Ora le voci sono tre, ne è attiva sempre una, e scegliendone una le altre si tolgono da sole.
  - **Principiante**: nomi sotto i comandi e accanto ai segni del piano, spiegazioni passando sui segni, suggerimenti.
  - **Normale** (di partenza): solo icone; spiegazioni e suggerimenti.
  - **Esperto**: niente nomi, spiegazioni e suggerimenti come «Fai l'homing».
  - Gli avvisi di sicurezza (puntino oltre il 5%, guardia fiamme, conferme prima di avviare) restano in tutti e tre.
  - Chi aveva i nomi accesi parte da *Principiante*, chi aveva la modalità esperto da *Esperto*.
- L'ultimo passo della configurazione guidata è la stessa scelta a tre.
- **Corretto: comunicazione con la scheda più sicura.** La finestra e il filo che legge le risposte della scheda potevano mandare righe nello stesso istante. In quel caso, raramente, due gruppi di righe partivano in ordine diverso da quello in cui FreeLaserCut aspettava le risposte: un errore della verifica poteva essere attribuito alla riga sbagliata. Ora le righe partono sempre una dopo l'altra nell'ordine giusto. Era emerso come errore saltuario di una prova automatica.
- `tests/test_v130.py` estesa (43 controlli), `tests/test_v111.py` aggiornata.

## 0.13.0 — 04/11/2026
- **Configurazione guidata della macchina** (*Impostazioni → Configurazione guidata della macchina*). Compare al primo avvio; chi aggiorna la trova proposta una volta in alto. Si può rifare quando si vuole. Quattro passi:
  1. **Quale laser hai**: il modello dal catalogo, oppure l'ultima voce se non c'è.
  2. **Dov'è lo 0 della macchina**: si clicca uno dei quattro angoli del piano. È dove va la testa con l'homing o, senza homing, l'angolo da cui parte. Da qui FreeLaserCut ricava il verso degli assi; con le coordinate negative del GRBL classico lo ricalcola da solo dopo il primo homing.
  3. **Prova delle frecce**, con il laser collegato: la testa si sposta di 10 mm a laser spento e deve andare dove indica la freccia. Se va al contrario si preme «correggi» per quell'asse. Le frecce hanno l'ultima parola.
  4. **Quante scritte d'aiuto**: nomi sotto i comandi oppure modalità esperto.
- **Segni del piano più chiari.**
  - Le scritte accanto al rombo del punto di partenza e la nuova scritta «testa del laser» sotto il cerchio compaiono solo con *Mostra i nomi sotto i comandi*.
  - Passando con il mouse su un segno compare una spiegazione su sfondo semitrasparente, come per i comandi. Non compare durante il lavoro.
- **Modalità esperto** (*Impostazioni*): toglie i nomi sotto i comandi, le scritte e le spiegazioni dei segni e i suggerimenti come «Fai l'homing». Gli avvisi di sicurezza (puntino oltre il 5%, guardia fiamme, conferme prima di avviare) restano sempre. Finché è attiva, *Mostra i nomi sotto i comandi* non si può accendere.
- **Macchine senza homing** ($22=0): alla connessione, al posto di «Fai l'homing», un promemoria. Ricorda che lo 0 è dove sta la testa all'accensione e indica l'angolo in cui portarla.
- Spuntando a mano *Inverti l'asse X/Y* l'angolo dello 0 si aggiorna di conseguenza.
- Nuova prova automatica `tests/test_v130.py` (38 controlli).

## 0.12.6 — 03/11/2026
- **Corretto: foto dei progetti .lbrn2 specchiate in *Prepara foto*.** Sul piano la foto era giusta, ma la finestra mostrava i pixel senza lo specchio contenuto nella posizione della foto, quindi la vedeva capovolta.
  - Ora lo specchio viene spostato nei pixel all'apertura del progetto: sul piano ogni pixel resta esattamente dov'era e *Prepara foto* la mostra uguale al piano.
  - Le foto già aperte con la 0.12.5 e salvate nel progetto si raddrizzano da sole quando si apre *Prepara foto* (si può annullare).
- **Corretto: alcuni progetti .lbrn2 non si aprivano** con l'errore «Impossibile aprire il file: 'c0x'». Erano tracciati con maniglie di curva incomplete (solo una delle due coordinate): ora quelle maniglie si ignorano e il tracciato si apre.
- Nuova prova automatica `tests/test_v125.py` (21 controlli); `tests/test_v108.py` aggiornata.

## 0.12.5 — 03/11/2026
- **Due segni diversi sul piano**, per non confondere la testa con il punto di partenza:
  - **cerchio con il mirino**, del colore principale: è la **testa del laser** e si muove solo quando si muove il laser;
  - **rombo magenta con la scritta**: è il **punto di partenza del lavoro**, cioè il punto scelto con i 9 pallini e il posto in cui finirà.
    - Con *Posizione attuale della testa* sta sulla testa, con *Origine utente* sull'origine. Il lavoro (anteprima arancione) si appende lì.
    - In *Coordinate assolute* sta sul punto scelto del disegno, dove andrà la testa con *Porta la testa qui*.
  - Il rombo compare insieme all'anteprima e si sposta subito quando si cambia pallino o partenza.
- `tests/test_v124.py` estesa (13 controlli).

## 0.12.4 — 03/11/2026
- **Porta la testa qui** (pannello Laser, sotto i 9 pallini): con un clic la testa va, a laser spento, sul punto del disegno indicato dal pallino, così com'è disegnato sul piano. Il punto può essere un angolo, il centro di un lato o il centro.
  - Serve per vedere sul materiale dove cadrà un angolo o il centro del lavoro.
  - Con *Solo gli oggetti selezionati* usa la selezione. Se il punto è fuori dal piano, la testa si ferma al bordo e la barra di stato lo dice.
  - I pallini restano attivi anche in coordinate assolute, dove servono solo a questo pulsante.
- Nuova prova automatica `tests/test_v124.py` (9 controlli).

## 0.12.3 — 03/11/2026
- **Corretto: cambiando il punto di riferimento** (i 9 pallini accanto a *Partenza*) o la partenza stessa, l'anteprima sul piano non si muoveva. Ora si sposta subito e la barra di stato dice quale punto del lavoro va sulla testa o sull'origine utente, per esempio «al centro». Con le foto molto grandi l'anteprima resta da chiedere con *Anteprima*.
- **Puntino fino al 20%** (prima al massimo 5%), sia dal pulsante *Puntino* sia da *Contorno → Regola il puntino…*.
  - Quando si supera il 5% compare un avviso: oltre quella soglia il raggio segna, brucia e può incendiare il materiale, e la luce riflessa è più pericolosa per gli occhi. L'avviso ricorda occhiali, spegnimento automatico dopo 20 s, uso su uno scarto e che anche il contorno con il puntino userà quella potenza.
  - Con «No» resta al 5%. Sopra il 5% il valore si vede in arancione.
- **Corretto (0.12.1):** quando FreeLaserCut faceva uscire la scheda dalla modalità di prova, mandava prima una riga vuota. GRBL risponde «ok» anche a quella, e le risposte successive potevano slittare di una: un errore veniva attribuito alla riga sbagliata.
- Nuova prova automatica `tests/test_v123.py` (14 controlli).

## 0.12.2 — 03/11/2026
Da chi usa una scheda **Makerbase MKS DLC32** («premo giù e la testa va su»):
- **Assi invertibili.** Nel pannello Laser, sotto *Posizionamento*, ci sono due spunte: **Inverti l'asse X (destra ↔ sinistra)** e **Inverti l'asse Y (avanti ↔ indietro)**.
  - Servono per le macchine con l'origine dall'altra parte o con un motore montato al contrario.
  - Valgono subito per le frecce di movimento, la posizione della testa sul piano, il contorno, il clic su «Vai qui» e le coordinate del lavoro (anche partendo dalla posizione della testa o dall'origine utente).
  - Il disegno, l'anteprima e il test materiale restano dove li vedi.
  - La scelta si salva nel profilo della macchina, non nella scheda: i parametri `$3`/`$23` non vengono toccati.
- **Unità di misura** (*Impostazioni → Unità di misura*): le velocità si possono vedere e scrivere in **mm/s** invece che in mm/min.
  - Vale per il livello, la tabella dei livelli, le impostazioni rapide, il Banco, la libreria e il test materiale (anche le etichette incise), la correzione della scansione, il jog e la barra di stato.
  - Dentro FreeLaserCut, nei progetti e nel G-code resta tutto in mm/min, come vuole GRBL: cambiare unità non cambia nessun lavoro. Si applica dal riavvio, che FreeLaserCut propone.
- **MKS DLC32 riconosciuta** (produttore «Makerbase»), con una nota: area di lavoro letta dalla scheda, spunte per gli assi e porta 8080 per il Wi-Fi.
  - Se il suo firmware non accetta `G55`, la 0.12.1 lo scopre da sola alla prima verifica.
- Nuova prova automatica `tests/test_v122.py` (29 controlli).

## 0.12.1 — 03/11/2026
Dal rapporto per l'assistenza di chi usa un **Acmer S1** (firmware 1.0.4 del 2025): verifica ferma, testa che si muove a laser spento.
- **Corretto: una scheda rimasta in modalità di prova («Check») si muoveva davvero a laser spento.**
  - Se una verifica restava a metà, la scheda rimaneva in modalità di prova. A una nuova verifica FreeLaserCut mandava di nuovo `$C`, che invece la faceva uscire: la scheda si riavviava, le prime righe (con l'accensione del laser) si perdevano e il resto veniva eseguito come spostamenti.
  - Ora FreeLaserCut riconosce dallo stato che la scheda è in prova e la fa uscire da solo, anche alla connessione. Finché non si è riavviata non manda né verifiche né lavori.
- **Corretto: la verifica restava ferma** (al 62% o al 74%) quando la scheda smetteva di rispondere.
  - Se per 6 secondi non arriva nessuna risposta, la verifica si chiude e spiega cosa è successo; la scheda esce dalla modalità di prova senza muoversi.
  - La comunicazione passa poi a un buffer prudente.
- **Comunicazione prudente con le schede non conosciute.**
  - Il buffer grande dichiarato dalla scheda (`[OPT]`) si usa solo con i firmware provati: Longer, grblHAL e FluidNC.
  - Con gli altri si mandano al massimo 127 caratteri alla volta, come nel GRBL classico. L'Acmer dichiara 511 caratteri ma perdeva risposte.
- **Schede senza G55.**
  - Alcuni firmware, come quello dell'Acmer, rispondono error:20 a `G55`, il sistema di coordinate che FreeLaserCut usa per la posizione «assoluta».
  - Alla prima verifica che lo rivela, FreeLaserCut se lo segna nel profilo, rifà il lavoro in `G54` togliendo l'offset della scheda (stesso punto sul piano), lo verifica di nuovo e lo avvia.
  - Il profilo pronto dell'Acmer S1 è già impostato così; vale anche per il test materiale e la prova della scansione.
- L'esito della verifica non dice più «valido per il tuo B1», ma «per la tua macchina».
- Nuova prova automatica `tests/test_v121.py` (20 controlli). Il simulatore ora sa anche fare la scheda «senza G55» e quella che perde risposte in verifica.

## 0.12.0 — 03/11/2026
- **Laser collegati via Wi-Fi.** Con il pulsante Wi-Fi accanto alla porta si scrive l'indirizzo della scheda (per esempio `192.168.1.50`, porta 23) e *Prova il collegamento* controlla che risponda. Poi tutto funziona come con il cavo USB: lavori, verifica, contorno, stato, *Riconosci la macchina*. Gli indirizzi usati restano nell'elenco delle porte e FreeLaserCut si ricollega da solo all'avvio.
  - Funziona con le schede che accettano il G-code dalla rete (telnet), come FluidNC, grblHAL ed ESP3D (porta 23 di serie) o l'AlgoLaser Delta. I laser che si comandano solo dall'app del produttore restano con il cavo USB.
- **Copie delle impostazioni della scheda** (*Laser → Copie delle impostazioni della scheda…*, anche dal pannello Macchina).
  - FreeLaserCut salva da solo tutti i parametri `$$` quando si collega, se sono cambiati dall'ultima copia, e prima di cambiarne uno: da Macchina, dalla console o da *Riconosci e adatta*.
  - Le copie sono file di testo leggibili, una riga `$numero=valore` ciascuna, e ne restano le ultime 40.
  - Con *Confronta e ripristina* si vede cosa cambierebbe e si rimandano alla scheda solo i valori diversi. Una copia si può anche salvare a mano, esportare o aggiungere da un file.
- **20 modelli pronti in più** (39 in tutto). Nell'elenco il B1 40W resta per primo e gli altri sono in ordine alfabetico.
  - I nuovi: Ortur Aufero Laser 1 e 2, Sculpfun SF-A9 40W, iCube Pro Max 10W, iCube Ultra 12W, Atomstack A5 Pro, Creality Falcon A1 10W, Falcon2 Pro 22/40W e 60W, Two Trees TTS-10 Pro e TTS-20 Pro, AlgoLaser Alpha 22W, Alpha MK2 20W e 40W, Delta 22W, Genmitsu Jinsoku LC-40, L8 20W e 40W, LE5040, Longer Ray5 5W.
  - Area di lavoro, potenza, velocità e dimensione del punto vengono **dalle pagine ufficiali dei produttori**, indicate nel codice.
  - Il riconoscimento usa anche l'area di lavoro letta dalla scheda: se è unica propone il modello da confermare, se più modelli hanno la stessa area li elenca invece di tirare a indovinare.
- Nuova prova automatica `tests/test_v120.py` (41 controlli): una scheda simulata collegata in rete per lavori, impostazioni e riconoscimento, poi copie, confronto, ripristino e catalogo.

## 0.11.2 — 03/11/2026
- **Controllo dal telefono:**
  - nuova sezione **Controllo attività**: la camera si accende da sola durante il lavoro, si aggiorna circa ogni secondo e mostra l'ora dell'ultima immagine. Un tocco la apre a schermo intero; se la camera smette di mandare immagini, la pagina lo dice. Con la guardia fiamme accesa, la pagina lo ricorda;
  - il **logo** di FreeLaserCut nell'intestazione e come icona, se aggiungi la pagina alla schermata Home.
- Prova automatica `tests/test_v111.py` estesa (25 controlli).

## 0.11.1 — 03/11/2026
Dalla prima prova della 0.11.0:
- **Guardia fiamme più attenta:** con un accendino davanti alla camera si vedeva solo il bordo rosso della fiamma, non il cuore chiaro. La camera, abbagliata, vede il cuore quasi bianco. Ora conta anche la zona chiara, purché sia attaccata al bordo caldo della fiamma; una lampada bianca o un foglio illuminato da soli non la fanno scattare.
  - Nuovo pulsante **Salva l'immagine di prova**: salva nella diagnostica la foto della camera e la stessa foto con le zone viste come fiamma, da allegare a una segnalazione.
- **Nomi sotto i comandi** (*Aiuto → Mostra i nomi sotto i comandi*, anche in *Impostazioni* per il Banco): sotto ogni icona delle barre compare un nome corto e piccolo (Apri, Salva, Rettangolo, Codici, Poligono…), nella lingua scelta. È spento di partenza e la scelta si ricorda.
  - A 1920 × 1080 la barra in alto della Classica ci sta tutta, in tutte le lingue. Se non ci sta, ad esempio con lo zoom di Windows al 125%, i comandi in più vanno nel pulsante » in fondo alla barra.
- Nuova prova automatica `tests/test_v111.py` (19 controlli).

## 0.11.0 — 03/11/2026
Tre funzioni nuove, tutte scritte da zero per FreeLaserCut.
- **Guardia fiamme** (*Laser → Guardia fiamme…*, anche nel Banco). È **spenta di partenza** e si attiva con una casella. Durante il lavoro FreeLaserCut guarda la camera scelta nel pannello Camera. Se vede una fiamma per circa un secondo:
  - ferma il lavoro e spegne laser e aria;
  - suona e mostra un avviso rosso;
  - salva una foto nella cartella della diagnostica e lo annota nel registro della comunicazione con la scheda.
  - **Cosa non la fa scattare:**
    - il puntino del laser, la brace normale e le scintille di un solo fotogramma;
    - le luci sempre presenti nell'inquadratura, perché nei primi istanti del lavoro FreeLaserCut impara com'è l'immagine «normale».
  - **Sensibilità** alta, media o bassa, con una prova dal vivo: le zone che verrebbero prese per fiamma si colorano di rosso.
  - È un aiuto in più, non una protezione certificata: la macchina non va mai lasciata da sola.
- **Taratura da foto del test materiale.** Nel *Test materiale* si spunta *Riferimenti per leggere la foto*: agli angoli del test vengono incisi quattro quadratini a scacchiera. Poi si fotografa il test e si preme *Leggi la foto del test…*. La foto può arrivare da un file, dalla camera del laser oppure **direttamente dal telefono**.
  - FreeLaserCut ritrova la griglia anche in una foto storta, in prospettiva o specchiata, e anche con un riferimento coperto.
  - Misura quanto è scuro ogni quadrato rispetto al materiale nudo e propone tre valori, ognuno da scegliere con *Usa questo* e salvare in libreria:
    - **incisione scura**: il quadrato più leggero che arriva quasi al nero;
    - **incisione leggera**: un tono a metà;
    - **foto**: potenza minima e massima per la scala di grigi.
  - **Mini guida** con il pulsante *Come si fa?*.
  - La griglia del test inciso si ricorda, così la foto si può leggere anche più tardi.
- **Controllo dal telefono** (*Laser → Controllo dal telefono…*). È **spento di partenza** e resta acceso solo fino alla chiusura di FreeLaserCut. Il telefono deve essere sullo stesso Wi-Fi del PC; inquadrando il codice QR apre una pagina da cui:
  - vede l'avanzamento con il tempo trascorso e quello che manca, e la camera;
  - può mettere in **Pausa** o fare **Stop**;
  - può inviare la **foto del test materiale**.
  - **Dal telefono non si può avviare né riprendere un lavoro:** per partire bisogna essere davanti alla macchina.
  - **Sicurezza:** l'indirizzo contiene un codice casuale, che si cambia con *Cambia codice*. La pagina risponde solo ai dispositivi della rete di casa e niente passa da internet.
  - **Mini guida** nella finestra, con la nota sul firewall di Windows («Reti private»).
- Nuova prova automatica `tests/test_v110.py` (63 controlli). Le incisioni e le foto delle prove sono simulate: la fiamma, il G-code del test con i riferimenti trasformato in una foto storta e specchiata, Pausa e Stop dal telefono su un lavoro vero del simulatore.

## 0.10.8 — 03/11/2026
Dalle segnalazioni di chi lo usa (issue #3):
- **Corretto: le foto dei progetti .lbrn2 si aprivano specchiate in verticale**, e bisognava rifletterle a mano (e poi ancora in *Prepara foto*). Nei progetti .lbrn2 la prima riga di pixel di una foto sta dalla parte opposta rispetto a FreeLaserCut: ora l'apertura ne tiene conto e la foto arriva dritta, al suo posto e con le sue misure, anche se nel progetto era ruotata.
- **Corretto: i testi dei progetti .lbrn2** con il tracciato di riserva finivano lontani dal loro posto (lo spostamento veniva applicato due volte). Ora restano esattamente dove erano nel progetto, con la stessa altezza.
- Nuova prova automatica `tests/test_v108.py` (7 controlli), più la verifica su progetti .lbrn2 veri confrontati con l'anteprima salvata nel file.

## 0.10.7 — 03/11/2026
Dalla segnalazione di chi lo usa:
- **La scelta della telecamera si ricorda.** Chi non ha una camera sull'incisore e sceglie *Nessuna telecamera* non vede più accendersi la webcam del PC a ogni avvio: FreeLaserCut non apre nessuna camera all'avvio né quando si collega la macchina. Per usarne una basta premere ⟳ e sceglierla; anche la camera scelta si ricorda e si riapre da sola. Con una sola camera e nessuna scelta fatta, FreeLaserCut la propone come prima.
- Nuova prova automatica `tests/test_v107.py` (8 controlli).

## 0.10.6 — 02/11/2026
- **Aspetto a scelta** (*Impostazioni → Aspetto*): **tema scuro** (come sempre, predefinito), **tema chiaro** oppure **come Windows** (segue la modalità chiara o scura di Windows). In più il **colore principale** di pulsanti, selezioni e linguette: blu, verde, viola, arancio o rosa. Vale per la finestra Classica e per il Banco; la scelta si applica dal riavvio, che FreeLaserCut propone subito.
  - Nel tema chiaro anche le parti con colori propri (avvisi in alto, console, pannelli e pulsanti del Banco, pastiglia di stato) diventano chiare: una prova automatica controlla che non resti nessun colore del tema scuro.
- **Corretto:** riavviando FreeLaserCut da una scelta del menu (lingua, interfaccia, aspetto) la nuova copia poteva trovare ancora «aperta» quella che si stava chiudendo e non partire; ora la vecchia smette subito di rispondere.
- Nuova prova automatica `tests/test_v106.py` (18 controlli).

## 0.10.5 — 02/11/2026
- **Correzione della scansione avanti e indietro** (*Laser → Correzione della scansione avanti e indietro…*): incidendo avanti e indietro, le righe di andata e quelle di ritorno possono non finire nello stesso punto (il laser si accende e si spegne con un piccolo ritardo), e i bordi verticali vengono «a pettine». Ora il profilo della macchina ha una tabella velocità → sfasamento e FreeLaserCut sposta ogni riga di metà dello sfasamento, nei riempimenti e nelle foto con la scansione bidirezionale.
  - **Prova da incidere:** righe di rettangoli, una per velocità, con correzioni da 0 a 0,30 mm (si cambia); sotto ogni colonna è inciso il valore. Si sceglie, per ogni velocità, il rettangolo con i bordi più dritti, *Usa questi valori* e *Salva nel profilo*.
  - Fra due velocità della tabella il valore si interpola; oltre cresce in proporzione alla velocità. Con la tabella vuota il G-code resta identico a prima.
- **Acmer S1** (2,5 W / 3,5 W / 6 W, piano 130 × 130 mm) fra i modelli pronti; una scheda che si presenta come ACMER viene riconosciuta.
- Le prove automatiche passano anche sul server Windows di GitHub (corrette alcune prove vecchie che lì non funzionavano).
- Nuova prova automatica `tests/test_v105.py` (29 controlli).

## 0.10.4 — 02/11/2026
- **Aggiornamento dal programma** (versione con l'installatore per Windows): *Aiuto → Cerca aggiornamenti…* legge l'ultima versione pubblicata su GitHub, mostra le novità e, se vuoi, scarica l'installatore, ne controlla l'impronta SHA-256 con `SHA256SUMS.txt` della stessa Release, chiude FreeLaserCut (chiedendo di salvare), installa nella stessa cartella mostrando solo l'avanzamento e lo riapre da solo. Progetti, profili e materiali restano.
  - Al primo avvio FreeLaserCut chiede se può controllare da solo, al massimo **una volta al giorno**; si cambia da *Aiuto → Controlla gli aggiornamenti ogni giorno*. Non invia nessun dato: una sola richiesta a GitHub per sapere qual è l'ultima versione. Una versione si può saltare.
  - La copia del Microsoft Store continua ad aggiornarsi dallo Store; chi usa il codice sorgente aggiorna con git.
  - Per chi pubblica: basta un tag `vX.Y.Z` su GitHub. Il server costruisce l'installatore, lo installa e lo apre su un Windows vero e, se va tutto bene, crea la Release con installatore e `SHA256SUMS.txt` (le note vengono da questo CHANGELOG).
- **Corretto (installatore):** provato su un PC Windows 11 vero, l'installatore non si accorgeva che FreeLaserCut era aperto e cominciava a togliere i file della versione precedente (il messaggio d'errore arrivava dopo, a installazione già a metà). Ora controlla prima che `pythonw.exe` e `python.exe` non siano in uso, sia quando installa sia quando disinstalla, e chiede di chiudere FreeLaserCut prima di toccare qualsiasi file.
- **Primo avvio più rapido:** l'installatore prepara subito i file di Python; prima il primo avvio dopo l'installazione durava circa 25 secondi.
- **Rapporto per l'assistenza** (*Aiuto → Crea rapporto per l'assistenza…*): un file .zip da allegare a una segnalazione, con versione, sistema, schermo, librerie, profilo della macchina, impostazioni `$$`/`$I` lette, registro degli errori e registro della comunicazione con la scheda. Niente progetti, immagini o dati personali: i percorsi della cartella utente diventano «~».
- **Registro della comunicazione con la scheda:** FreeLaserCut ricorda gli ultimi scambi con la macchina (comandi, risposte, cambi di stato, avanzamento) e li salva da solo quando arriva un allarme o un errore, quando il lavoro si interrompe o si perde la connessione, e quando un lavoro **non avanza da 20 secondi con la macchina ferma** (in quel caso lo dice anche nella barra di stato). Serve a capire problemi come il lavoro che non parte con *Stop* acceso.
- **Verifica del lavoro più sicura (`$C`):**
  - se la scheda va in **allarme durante la verifica** (per esempio allarme 2, limiti software superati), la verifica si chiude subito con l'allarme e la **riga colpevole**; FreeLaserCut fa il reset che la scheda aspetta e chiede di sbloccare. Prima la verifica restava «in corso» per sempre e il pulsante *Avvia* non tornava;
  - *Stop*, *Disconnetti* e un riavvio della scheda a metà verifica la chiudono sempre come «Verifica interrotta» (il lavoro non parte).
- **Controllo prima dell'avvio con la corsa vera della scheda:** quando la scheda ha i limiti software attivi (`$20=1`), FreeLaserCut controlla il lavoro anche con `$130`/`$131` letti dalla scheda, non solo con l'area del profilo, e blocca l'avvio se ne esce.
- Il simulatore applica i limiti software anche in modalità verifica, come GRBL; nuova prova automatica `tests/test_v104_verifica.py` (30 controlli).
- Sempre su Windows 11 vero: confermati istanza unica (un secondo avvio porta avanti la finestra già aperta), rifiuto della cartella «Programmi», suggerimenti immediati e *Ottimizza lo spazio* nella barra.

## 0.10.3 — 02/11/2026
Dalle note di chi lo usa:
- **Suggerimenti dei comandi senza scatti:** passando su un comando, il suggerimento compariva, spariva un attimo e ricompariva intero (era la dissolvenza di Windows, che sui PC lenti si vede bene). Ora compare subito intero, dopo 350 ms invece di 700; anche menu e tendine si aprono senza animazioni.
- **Ottimizza lo spazio (nesting)** nella barra principale della finestra classica, accanto ai comandi per allineare e distribuire.
- **Piano più reattivo**, soprattutto sui PC lenti, con lo stesso identico aspetto:
  - griglia e righelli non si ricalcolano più a ogni movimento del mouse, ma solo quando cambiano zoom, vista o dimensioni;
  - i contorni delle forme (in particolare dei testi) si calcolano una volta per modifica, non a ogni ridisegno;
  - passando col mouse con lo strumento Selezione si aggiornano solo i righelli: su un piano con una foto e dieci testi, da circa 18 ms a meno di 4 ms per movimento.
- Nuova prova automatica `tests/test_v103.py`: il piano deve restare identico, pixel per pixel, al disegno da zero in ogni situazione.

## 0.10.2 — 02/11/2026
Dalle segnalazioni di chi lo usa:
- **Corretto:** chiusa la finestra *Anteprima*, la foto restava coperta dall'arancione del percorso finché non la si spostava. Ora il percorso sparisce alla chiusura (resta solo durante un lavoro in corso).
- **Zoom in *Prepara foto***: sull'anteprima *Come verrà incisa* si ingrandisce con la rotella, con i pulsanti − / + / *Tutta la foto* o con un doppio clic, e ci si sposta trascinando.
  - Ingrandendo, la zona visibile si ricalcola con i **punti veri** alla risoluzione del livello, e i punti restano netti: così si confrontano bene i metodi di incisione (Jarvis, Floyd–Steinberg, Stucki, mezzetinte…).
  - Lo zoom resta cambiando metodo o regolazioni, e funziona anche nella scheda *Linee e riempimento*.
- Nuova prova automatica `tests/test_v102.py` (27 controlli).

## 0.10.1 — 01/11/2026
Avvio più robusto, dalle segnalazioni di chi lo ha provato:
- **Corretto:** se qualcosa andava storto all'avvio, il messaggio d'errore poteva restare nascosto dietro la schermata con il logo, che rimaneva sempre in primo piano. Ora la schermata d'avvio si chiude prima di ogni messaggio d'errore e non sta più sopra le altre finestre; se la finestra principale non si apre, FreeLaserCut mostra l'errore, lo scrive in `flc.log` ed esce in modo pulito.
- **Istanza unica:** aprire FreeLaserCut quando è già aperto porta in primo piano la finestra esistente (anche se era ridotta a icona) invece di aprirne un'altra copia. Un progetto aperto con doppio clic arriva nella finestra già aperta.
- **Scelta dell'interfaccia** al primo avvio: il doppio clic su una scheda vale come *Inizia*; il pulsante dice quale interfaccia parte (*Inizia con Banco* / *Inizia con Classica*) ed è più evidente.
- **Installatore:**
  - controlla se FreeLaserCut è aperto, sia quando installa sia quando disinstalla, e chiede di chiuderlo;
  - messaggi chiari se i file della versione precedente non si possono togliere o scrivere (programma aperto, antivirus);
  - la pagina della cartella spiega dove si installa e perché non va scelto «Programmi»; se la cartella scelta non è scrivibile lo dice subito.
- Nuovo collegamento **FreeLaserCut (diagnostica)** nel menu Start: avvia il programma con una console che resta aperta e mostra gli eventuali errori.
- Nuova prova automatica `tests/test_v101.py` (30 controlli).

## 0.10.0 — 01/11/2026
- **Prepara foto** (*Strumenti → Prepara foto…*, Ctrl+Alt+F, oppure il pulsante nel pannello Proprietà di un'immagine):
  - ritaglio trascinando sull'anteprima, rotazione e specchio;
  - **sfondo rimosso** in automatico (con tolleranza regolabile), riduzione del rumore, livelli automatici, contrasto locale, nitidezza;
  - maschera a ovale o a rettangolo arrotondato, con bordo sfumato;
  - **materiali pronti** (legno chiaro e scuro, ardesia, cuoio, carta, alluminio anodizzato, scala di grigi) che impostano retinatura, DPI, negativo, luminosità e contrasto;
  - anteprima di come verrà l'incisione, con i punti della retinatura;
  - **Prova foto**: 4 tasselli da 30 mm della parte centrale con retinature diverse, accanto alla foto, per scegliere sul materiale vero;
  - la foto originale resta nel progetto: si può riaprire *Prepara foto* e cambiare tutto.
- **Foto → linee e riempimento** (scheda *Linee e riempimento* di Prepara foto): la foto diventa vettoriale e si adatta da sola ai suoi toni:
  - da 1 a 4 fasce di tono in riempimento, ognuna su un livello con potenza crescente dalla più chiara alla più scura;
  - in più, a scelta, il contorno delle zone scure e le linee dei dettagli (bordi netti della foto);
  - dettaglio regolabile, anteprima prima di confermare.
- **Corretto (issue #2):** con una foto grande l'anteprima e la preparazione del lavoro duravano decine di secondi e FreeLaserCut sembrava bloccato. Ora:
  - il G-code si legge una volta sola e l'anteprima si prepara circa 4 volte più in fretta e si disegna sul piano oltre 20 volte più in fretta;
  - le anteprime con moltissimi punti si disegnano come immagine e il piano resta fluido;
  - una foto senza dimensioni reali si importa larga 100 mm invece che alla misura in pixel;
  - prima di preparare un lavoro con oltre 5 milioni di punti, FreeLaserCut chiede conferma e suggerisce di ridurre i DPI.
- Nuova prova automatica `tests/test_v10.py` (velocità, anteprime, Prepara foto, salvataggio, annulla); il G-code di linee e riempimenti è identico alla 0.9.

## 0.9.2 — 01/11/2026
- **Corretto (sicurezza):** il lavoro risultava finito appena la scheda aveva ricevuto l'ultima riga, mentre eseguiva ancora gli ultimi movimenti dal suo buffer: per qualche secondo il laser tagliava con *Stop* e *Pausa* già spenti. Ora il lavoro finisce solo quando la macchina è davvero ferma; se nel frattempo scatta un allarme, il lavoro risulta interrotto.
- **Corretto:** dopo un lavoro, eliminando le forme restava sul piano la traccia arancione del laser. Ora la traccia e l'anteprima si cancellano a ogni modifica del disegno.
- Nuova prova automatica del flusso completo sul simulatore (`tests/test_v091.py`): connessione, homing, verifica, lavoro, fine a testa ferma, eliminazione e annulla, in Classica e nel Banco.

## 0.9.1 — 01/11/2026
- **Corretto:** con la macchina connessa la pastiglia di stato accanto a *Connetti* si allargava a ogni aggiornamento (più volte al secondo) e trascinava con sé il pannello Laser: i pulsanti *Avvia*, *Contorno* e *Anteprima* finivano fuori dalla finestra.

## 0.9.0 — 31/10/2026
- **Codici QR e a barre** (*Strumenti → Codice QR o a barre…*, Ctrl+Alt+Q):
  - tipi: QR, Code 128, EAN-13, EAN-8, UPC-A e Code 39;
  - come forme vettoriali pulite da incidere in riempimento: FreeLaserCut sceglie da solo un livello in riempimento;
  - opzioni: zona di rispetto, correzione d'errore del QR, numero leggibile sotto le barre, versione **in negativo** per i materiali che il laser schiarisce;
  - con le variabili (`{n}`, `{data}`, colonne CSV) ogni copia di una serie ha il suo codice;
  - restano modificabili (pannello Proprietà → *Modifica codice…*).
- **Testo su tracciato** (*Strumenti → Testo su tracciato…*, Ctrl+Alt+T):
  - seleziona un testo e una linea o una forma: il testo ne segue la curva;
  - si regolano posizione, allineamento, distanza dalla curva e verso;
  - il testo resta modificabile.
- **Rotativo** (*Laser → Rotativo…*) per bicchieri, borracce e cilindri, a rulli o a mandrino:
  - FreeLaserCut scala l'asse Y e corregge la velocità sulla superficie;
  - c'è la prova "un giro" per la taratura;
  - il contorno segue il rotativo;
  - quando è attivo, un avviso resta nella barra di stato.
- **Nesting su più pannelli**: i pezzi che non entrano continuano su altri pannelli uguali, affiancati, ognuno col suo contorno e il suo numero sul livello T1.
- **Linee di taglio comuni**:
  - nel nesting i pezzi vengono accostati e i lati in comune si tagliano una volta sola;
  - il nuovo comando *Disponi → Unisci le linee di taglio comuni* fa lo stesso su qualsiasi selezione, per esempio una serie a griglia con distanza 0.
- **Firma dell'installatore e Microsoft Store** (preparazione):
  - firma facoltativa nell'installatore NSIS;
  - workflow GitHub Actions che costruisce l'installatore dal codice pubblico (richiesto da SignPath Foundation);
  - pacchetto MSIX per il Microsoft Store (`build/prepara_msix.py`);
  - guida in `build/FIRMA-E-STORE.md`.
- Pannello Laser: l'etichetta "Disconnesso" non si taglia più.

## 0.8.0 — 31/10/2026
- **Ottimizza lo spazio (nesting)** — *Disponi → Ottimizza lo spazio*, **Alt+N**, nel Banco anche dalla barra contestuale e dal menu radiale. Sistema pezzi e gruppi sul materiale sprecandone il meno possibile:
  - usa la **sagoma vera** di ogni pezzo, non il rettangolo che lo contiene, e lo ruota se lo permetti (nessuna rotazione, solo 180°, 90°, 45° o 15°);
  - il materiale può essere il piano intero, un rettangolo su misura o **qualsiasi contorno disegnato sul livello T1**, anche un avanzo irregolare;
  - si scelgono distanza tra i pezzi e margine dal bordo. Le forme ferme sul piano vengono evitate, e un'incisione resta dentro il suo contorno di taglio anche senza raggruppare;
  - alla fine mostra il materiale usato e la resa in %; i pezzi che non entrano restano al loro posto, selezionati. Si annulla con Ctrl+Z.
- **Modelli di laser pronti**: Longer, Ortur, xTool, Atomstack, Sculpfun, Creality Falcon, Two Trees, Comgrow e qualsiasi laser GRBL generico. Si sceglie al primo avvio o da *Laser → Riconosci la macchina*, anche senza la macchina collegata; collegandola, i valori veri si rileggono dalla scheda.
- Il riconoscimento automatico associa anche gli altri produttori al modello giusto, usando l'area di lavoro letta dalla scheda.
- Pagina web del progetto in `docs/index.html` (GitHub Pages), con download, guida rapida e macchine supportate.

## 0.7.0 — 31/10/2026
- **Nuova interfaccia «Banco»** (predefinita): il piano di lavoro occupa tutto lo schermo e i comandi stanno dove servono.
  - **Strati a sinistra** come schede, nell'ordine di lavoro: clic per aprirne una e regolare modalità, velocità, potenza, passate, incisione e aria senza aprire finestre (Ctrl+Z annulla).
  - **«Dal disegno al pezzo»** a destra: disegno → strati e materiale → controllo → posizionamento, con lo stato di ogni passo. L'avvio richiede le due conferme di sicurezza e si **tiene premuto** un secondo.
  - **Isola degli strumenti** in basso, **barra contestuale** (misure, allinea, combina, serie…) accanto alla selezione.
  - **Ricerca di tutti i comandi** (Ctrl+F o F3): scrivi una parola, anche senza accenti, e premi Invio.
  - **Menu radiale** col tasto destro sul piano: 8 comandi su ciò che hai sotto il cursore.
  - **Cabina** durante l'incisione: tempo rimanente, ora di fine, velocità/potenza ±10% al volo, aria, Pausa e Stop grandi e sempre nello stesso posto; il disegno è bloccato finché il laser lavora.
  - **Officina** (Ctrl+Shift+W): laser, movimento, camera, macchina, console e tabella dei livelli in un cassetto; **con un secondo monitor si sposta da sola sull'altro schermo** (disattivabile).
- L'interfaccia di prima resta disponibile come **Classica**. Al primo avvio si sceglie quale usare; si cambia quando vuoi da **Impostazioni → Interfaccia** (nel Banco: pulsante ⚙ in alto a destra).
- Nuovo menu **Impostazioni**: interfaccia, lingua, Officina sul secondo monitor, opzioni di vista.
- Corretto: in inglese, spagnolo, francese e portoghese il comando *Annulla* (Ctrl+Z) compariva come "Cancel / Cancelar / Annuler".

## 0.6.0 — 31/10/2026
- **Interfaccia in 5 lingue**: English, Italiano, Español, Français, Português. Al primo avvio si usa la lingua di Windows (inglese se non è tra queste); si cambia da **Visualizza → Lingua / Language** e vale dal riavvio, che il programma propone subito.
- Anche i pulsanti standard delle finestre (OK, Annulla, Salva…) seguono la lingua scelta.
- Donazioni tramite **GitHub Sponsors** o **PayPal** (collegamento PayPal.Me): nel programma e nel repository non compare più nessun indirizzo email.
- La guida "?" dei comandi per ora resta in italiano.

## 0.5.2 — 31/10/2026
- Schermata d'avvio con il logo mentre il programma si carica ("Avvio in corso…", "Preparo il motore delle immagini…", "Apro il piano di lavoro…").
- Pulsante **♥ Sostieni FreeLaserCut** in alto a destra, nella barra dei menu.

## 0.5.1 — 31/10/2026
- Nuovo nome: **FreeLaserCut (FLC)**, prima *Freeburn*. Nuovo logo.
- Al primo avvio profili, materiali, calibrazione della camera e preferenze di Freeburn vengono copiati in FreeLaserCut.
- I progetti si salvano come `.flcut`; i vecchi `.fbrn` si aprono ancora.
- Avviso di sicurezza al primo avvio su un PC nuovo.
- Aiuto → Sostieni FreeLaserCut: contributo volontario allo sviluppo.
- Installatore per Windows con tutto incluso, senza permessi da amministratore.
- Licenza GNU GPL 3.0 o successiva.

## 0.5.0
- Barra numerica compatta, livelli modificabili direttamente in tabella, guida "?" su ogni comando, riconoscimento automatico della macchina e del driver USB, anteprima adattiva.

## 0.4
- Apertura dei progetti `.lbrn2` e `.lbrn`, galleria di 22 forme parametriche, collegamento a Claude, calibrazione della camera con bersagli incisi.

## 0.3
- Libreria materiali per il Longer B1 40W, test materiale, vettorizzazione delle immagini, testo variabile (date, numerazione, CSV) e testo curvo.

## 0.2
- Editor completo, livelli Linea / Riempimento / Immagine, verifica del G-code, pausa su errore, ripresa del lavoro, regolazioni durante il lavoro, anteprima.

## 0.1
- Connessione e invio dei lavori ai controller GRBL, simulatore del B1, profilo macchina letto dalla scheda, calibrazione della camera.
