# Ricevitore dei rapporti per l'assistenza

`Codice.gs` è un piccolo programma di Google Apps Script che gira sull'account Google del progetto
(freelasercut@gmail.com). Riceve i rapporti che le persone inviano da *Aiuto → Invia un rapporto all'assistenza*,
li salva nella cartella di Google Drive **FreeLaserCut - rapporti** e manda un'email di avviso con la descrizione e il
riassunto tecnico (lo .zip è anche allegato). I rapporti più vecchi di 12 mesi vanno da soli nel cestino.

Nel programma FreeLaserCut c'è solo l'indirizzo pubblico dell'app web (`SUPPORT_URL` in `freelasercut/support.py`):
nessuna password. Limiti: 10 MB per rapporto, 300 rapporti al giorno.

## Installazione (una volta sola)
1. Entra in Google con **freelasercut@gmail.com** e apri **script.google.com** → **Nuovo progetto**.
2. Cancella il testo che c'è, incolla tutto `Codice.gs`, dai al progetto il nome «FreeLaserCut rapporti» e salva.
3. Nella barra in alto scegli la funzione **installa** e premi **Esegui**. Google chiede l'autorizzazione:
   **Rivedi le autorizzazioni** → scegli l'account → **Avanzate** → **Vai a FreeLaserCut rapporti (non sicuro)** →
   **Consenti** (lo script è tuo: il messaggio «non sicuro» compare per tutti gli script non pubblicati).
4. **Esegui il deployment** → **Nuovo deployment** → ingranaggio → **App web**.
   *Esegui come:* **Me** · *Chi può accedere:* **Chiunque** → **Esegui il deployment**.
5. Copia l'**URL dell'app web** (finisce con `/exec`) e mettilo in `SUPPORT_URL`.
   Aprendolo nel browser deve comparire «FreeLaserCut: ricevitore dei rapporti attivo.»

Se cambi lo script: **Esegui il deployment** → **Gestisci i deployment** → matita → *Versione:* **Nuova versione**
→ **Esegui il deployment** (l'indirizzo resta lo stesso).

## Scrematura e lotti (versione 2 dello script)
Lo script scrive una riga per ogni rapporto nel foglio **Registro rapporti** (nella stessa cartella) e lo valuta da
solo, senza intelligenza artificiale:
- **scartato**: niente descrizione e nessun errore o allarme nei dati tecnici;
- **nuovo**, con la nota *versione vecchia* se non è l'ultima pubblicata su GitHub e la nota *possibile doppione
  di CODICE* se la stessa persona (stessa email) ha mandato un rapporto con la stessa firma negli ultimi 14 giorni.
  Un possibile doppione non si scarta: entra nel lotto e decide chi fa l'analisi (può essere il seguito del primo
  rapporto). L'email non va nel registro, lo script ne tiene solo un'impronta.

Il problema si riconosce dalla **firma**: l'ultimo errore del programma (dalla 0.17.8 nel riassunto), altrimenti
l'ultimo allarme della scheda, altrimenti l'oggetto. Ogni mattina alle 6, con almeno 5 rapporti nuovi (o il lunedì
con almeno uno), lo script crea il file **FLC lotto AAAA-MM-GG**: i rapporti raggruppati per problema, in poche righe.
Claude lo legge con un compito programmato, scrive **FLC analisi AAAA-MM-GG** nella cartella e manda una notifica;
le correzioni partono solo dopo l'ok. Per un lotto subito: esegui a mano la funzione **lottoAdesso**.

`RISPOSTA_AUTOMATICA = true` fa rispondere lo script da solo («rapporto ricevuto, codice FLC-…»; con una versione
vecchia invita ad aggiornare) a chi ha lasciato l'email.

## Dati della rete Wi-Fi
Il programma toglie dal rapporto i dati della rete (nome, indirizzi, impostazioni di rete della scheda) prima di
mandarlo; lo script rifà lo stesso controllo all'arrivo, sul testo, sui file di testo dentro lo .zip e sull'email di
avviso. Restano i numeri delle impostazioni (`$53=********`), non i valori. Prima di salvare uno .zip rifatto lo script
lo riapre e controlla che i file siano gli stessi e che quelli non toccati siano identici; se Google non riesce a
riaprirlo, il rapporto si tiene com'è e la colonna *Nota* del registro dice «dati di rete: zip non ricontrollato».

La scadenza dei 12 mesi si conta dalla data scritta nel nome del rapporto.

La cartella è condivisa (come *Editor*) con l'account Google collegato a Claude, che così legge i lotti e i testi
dei rapporti e scrive l'analisi.
