/**
 * FreeLaserCut — ricevitore dei rapporti per l'assistenza (Google Apps Script), versione 2.
 *
 * Gira sull'account Google del progetto (freelasercut@gmail.com). FreeLaserCut gli manda un rapporto
 * SOLO quando l'utente preme «Invia» nella finestra Aiuto → Invia un rapporto all'assistenza.
 *
 * Cosa fa:
 *  - salva il rapporto (.zip) e un testo leggibile (descrizione + riassunto tecnico) nella cartella
 *    di Google Drive «FreeLaserCut - rapporti» e manda un'email di avviso;
 *  - SCREMA da solo, senza intelligenza artificiale: scarta i rapporti vuoti, segna le versioni vecchie
 *    e i POSSIBILI doppioni della stessa persona (che restano nel lotto: decide chi analizza);
 *    scrive una riga per rapporto nel foglio «Registro rapporti»;
 *  - ogni mattina prepara un LOTTO («FLC lotto AAAA-MM-GG») quando ci sono almeno LOTTO_MIN rapporti
 *    utili nuovi, oppure il lunedì se ce n'è almeno uno: il lotto è un testo breve, raggruppato per
 *    problema, che Claude legge per l'analisi settimanale (pochi token).
 *
 *  - non tiene i dati della rete Wi-Fi (nome, indirizzi, impostazioni di rete della scheda): li toglie dal testo,
 *    dai file di testo dentro lo .zip e dall'email di avviso, con le stesse regole del programma.
 *
 * Nessuna password nel programma: FreeLaserCut conosce solo l'indirizzo pubblico di questa app web.
 * Rapporti, testi, lotti e righe del registro più vecchi di 12 mesi si cancellano da soli
 * (vedi l'informativa privacy).
 *
 * Installazione / aggiornamento: incolla tutto il file nel progetto su script.google.com, esegui una
 * volta la funzione «installa», poi Esegui il deployment → Gestisci deployment → matita → Versione:
 * Nuova versione → Esegui il deployment (l'indirizzo /exec resta lo stesso).
 */

const CARTELLA = 'FreeLaserCut - rapporti';
const REGISTRO = 'Registro rapporti';
const AVVISA = 'freelasercut@gmail.com';
const REPO = 'fringuello79/FreeLaserCut';
const MAX_BYTE = 10 * 1024 * 1024;   // rapporto più grande: 10 MB
const MAX_AL_GIORNO = 300;           // protezione contro gli abusi
const GIORNI_DA_TENERE = 365;        // poi tutto si cancella da solo
const LOTTO_MIN = 5;                 // rapporti utili nuovi che fanno partire un lotto
const GIORNO_LOTTO = 1;              // lunedì: lotto anche con un solo rapporto utile
const GIORNI_DOPPIONE = 14;          // stessa persona e stessa firma entro questi giorni = possibile doppione
const RISPOSTA_AUTOMATICA = false;   // true: risponde da solo «ricevuto» a chi ha lasciato l'email
const RETE_MASK = '********';        // lo stesso segno che usa il programma (freelasercut/diag.py)
const RETE_TESTI = /\.(txt|log|json|jsonl|csv|ini|conf|md|gcode|nc|flcprofile)$/i;  // file di testo dentro lo .zip
const INTESTAZIONE = ['Data', 'Codice', 'Versione', 'Oggetto', 'Descrizione (breve)', 'Contatto', 'Firma',
                      'Stato', 'Nota', 'Lotto', 'Testo', 'Zip'];

/** Da eseguire dall'editor (anche più volte): cartella, registro e operazioni automatiche. */
function installa() {
  cartella_();
  registro_();
  ScriptApp.getProjectTriggers()
    .filter(t => ['pulisci', 'preparaLotto'].indexOf(t.getHandlerFunction()) >= 0)
    .forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('pulisci').timeBased().everyDays(1).atHour(3).create();
  ScriptApp.newTrigger('preparaLotto').timeBased().everyDays(1).atHour(6).create();
  ultimaVersione_();  // chiede subito il permesso di leggere le versioni pubblicate su GitHub
  Logger.log('Pronto. Cartella: ' + cartella_().getUrl());
}

/** Aprendo l'indirizzo nel browser si vede se il ricevitore è attivo. */
function doGet() {
  return ContentService.createTextOutput('FreeLaserCut: ricevitore dei rapporti attivo.');
}

/** Rapporto inviato da FreeLaserCut (JSON con lo .zip in base64). */
function doPost(e) {
  try {
    const d = JSON.parse(e.postData.contents);
    if (d.app !== 'FreeLaserCut' || !d.zip) return risposta_({ ok: false, errore: 'formato non valido' });
    const byte = Utilities.base64Decode(d.zip);
    if (byte.length > MAX_BYTE) return risposta_({ ok: false, errore: 'rapporto troppo grande' });
    if (byte[0] !== 0x50 || byte[1] !== 0x4B) return risposta_({ ok: false, errore: 'non è un file zip' });
    if (!sottoIlLimite_()) return risposta_({ ok: false, errore: 'troppi rapporti oggi, riprova domani' });

    const codice = pulito_(d.codice, 40).replace(/[^A-Za-z0-9-]/g, '') || Utilities.getUuid().slice(0, 8);
    const versione = pulito_(d.versione, 40);
    const oggetto = pulito_(d.oggetto, 120);
    const descrizione = pulito_(d.descrizione, 6000);
    const contatto = pulito_(d.contatto, 200);
    // i dati della rete Wi-Fi non si tengono (vedi senzaRete_)
    const riassunto = senzaRete_(pulito_(d.riassunto, 30000));

    const dir = cartella_();
    let blob = Utilities.newBlob(byte, 'application/zip', 'rapporto-' + codice + '.zip');
    let notaRete = '';
    try {
      const z = zipSenzaRete_(blob);
      if (z) blob = z.blob;
    } catch (err) {
      // il rapporto non si perde: si tiene com'è e la nota lo dice, così si guarda a mano
      notaRete = 'dati di rete: zip non ricontrollato';
    }
    const zip = dir.createFile(blob);
    zip.setDescription('FreeLaserCut ' + versione + ' · ' + oggetto);
    const testo = [
      'Codice: ' + codice, 'Versione: ' + versione, 'Oggetto: ' + oggetto, '',
      '— DESCRIZIONE DELL\'UTENTE —', descrizione || '(vuota)', '',
      '— RIASSUNTO TECNICO —', riassunto,
    ].join('\n');
    const txt = dir.createFile('rapporto-' + codice + '.txt', testo, MimeType.PLAIN_TEXT);

    const v = valuta_(codice, versione, oggetto, descrizione, contatto, riassunto);
    // l'apostrofo tiene la versione come testo: senza, il foglio legge «0.23.12» come l'orario 00:23:12
    if (notaRete) v.nota = v.nota ? v.nota + ' · ' + notaRete : notaRete;
    registro_().appendRow([new Date(), codice, "'" + versione, oggetto, compatto_(descrizione, 300),
      contatto ? 'sì' : 'no', v.firma, v.stato, v.nota, '', txt.getUrl(), zip.getUrl()]);

    MailApp.sendEmail({
      to: AVVISA,
      subject: '[FLC rapporto' + (v.stato === 'nuovo' ? (v.doppio ? ' · possibile doppione' : '') : ' · ' + v.stato) + '] ' + versione + ' · ' + codice
        + (oggetto ? ' · ' + oggetto : ''),
      body: 'Contatto per la risposta: ' + (contatto || '(nessuno)') + '\nScrematura: ' + v.stato
        + (v.nota ? ' (' + v.nota + ')' : '') + '\nFile in Drive: ' + zip.getUrl() + '\n\n' + testo,
      attachments: [blob],
      replyTo: emailValida_(contatto) ? contatto : AVVISA,
    });
    if (RISPOSTA_AUTOMATICA && emailValida_(contatto) && !v.doppio) {
      rispondi_(contatto, codice, v.vecchia);
    }
    return risposta_({ ok: true, codice: codice });
  } catch (err) {
    return risposta_({ ok: false, errore: String(err).slice(0, 200) });
  }
}

/** Ogni mattina: se ci sono abbastanza rapporti utili nuovi (o è lunedì), prepara il lotto per Claude. */
function preparaLotto() {
  const oggi = new Date();
  const lunedi = Number(Utilities.formatDate(oggi, 'Europe/Rome', 'u')) === GIORNO_LOTTO;
  lotto_(lunedi ? 1 : LOTTO_MIN);
}

/** Da eseguire a mano dall'editor se si vuole subito un lotto con tutto quello che c'è di nuovo. */
function lottoAdesso() {
  lotto_(1);
}

function lotto_(minimo) {
  const sh = registro_();
  const righe = sh.getDataRange().getValues();
  const col = indici_(righe[0]);
  const nuove = [];
  let scartati = 0;
  for (let i = 1; i < righe.length; i++) {
    const r = righe[i];
    if (r[col.Lotto]) continue;
    if (r[col.Stato] === 'nuovo') nuove.push(i);
    else scartati++;
  }
  if (nuove.length < minimo) return;
  const nome = 'FLC lotto ' + Utilities.formatDate(new Date(), 'Europe/Rome', 'yyyy-MM-dd');

  // raggruppa per firma del problema
  const gruppi = {};
  nuove.forEach(i => {
    const r = righe[i];
    const f = r[col.Firma] || ('oggetto: ' + String(r[col.Oggetto]).toLowerCase());
    (gruppi[f] = gruppi[f] || []).push(r);
  });
  const ordine = Object.keys(gruppi).sort((a, b) => gruppi[b].length - gruppi[a].length);
  const out = [nome, 'Rapporti utili: ' + nuove.length + ' · scartati dalla scrematura: ' + scartati
    + ' · ultima versione pubblicata: ' + (ultimaVersione_() || '?'), ''];
  ordine.forEach((f, n) => {
    const g = gruppi[f];
    const versioni = Array.from(new Set(g.map(r => versioneTesto_(r[col.Versione])))).join(', ');
    out.push('## Problema ' + (n + 1) + ' — ' + g.length + (g.length === 1 ? ' rapporto' : ' rapporti') + ' · versioni ' + versioni);
    out.push('Firma: ' + f);
    g.forEach(r => {
      out.push('- ' + r[col.Codice] + ' · ' + versioneTesto_(r[col.Versione]) + ' · contatto ' + r[col.Contatto]
        + (r[col.Nota] ? ' · ' + r[col.Nota] : '') + ' · ' + r[col.Oggetto]);
      out.push('  ' + String(r[col.Descrizione]).replace(/\s+/g, ' '));
      out.push('  testo completo: ' + r[col.Testo]);
    });
    out.push('');
  });
  cartella_().createFile(nome + '.txt', out.join('\n'), MimeType.PLAIN_TEXT);
  for (let i = 1; i < righe.length; i++) {
    if (!righe[i][col.Lotto]) sh.getRange(i + 1, col.Lotto + 1).setValue(nome);
  }
}

/** Ogni notte: cestina rapporti, testi e lotti più vecchi di GIORNI_DA_TENERE e le loro righe nel registro. */
function pulisci() {
  const limite = new Date(Date.now() - GIORNI_DA_TENERE * 24 * 3600 * 1000);
  const reg = registro_();
  const files = cartella_().getFiles();
  while (files.hasNext()) {
    const f = files.next();
    // l'età di un rapporto è quella scritta nel suo nome (un file rifatto o copiato ha una data di creazione nuova)
    const quando = dataDelNome_(f.getName()) || f.getDateCreated();
    if (f.getId() !== reg.getParent().getId() && quando < limite) f.setTrashed(true);
  }
  const righe = reg.getDataRange().getValues();
  for (let i = righe.length - 1; i >= 1; i--) {
    if (righe[i][0] instanceof Date && righe[i][0] < limite) reg.deleteRow(i + 1);
  }
  const oggi = 'n-' + Utilities.formatDate(new Date(), 'Europe/Rome', 'yyyyMMdd');
  const props = PropertiesService.getScriptProperties();
  Object.keys(props.getProperties()).forEach(k => { if (k.indexOf('n-') === 0 && k !== oggi) props.deleteProperty(k); });
}

// ------------------------------------------------------------------ dati della rete Wi-Fi

/**
 * Toglie da un testo i dati della rete: le stesse regole, nello stesso ordine, di `sanitize` in
 * freelasercut/diag.py (alla scrittura i due risultati sono stati confrontati testo per testo).
 * Restano i numeri delle impostazioni, così si vede che c'erano; spariscono i valori.
 */
function senzaRete_(t) {
  t = String(t == null ? '' : t);
  const N = '(?:5\\d|7\\d|3\\d\\d)';
  t = t.replace(/(\bMAC\s*[=:]\s*)[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}/g, '$1***');
  t = t.replace(/(\b(?:SSID|SSDI|hostname)\s*[=:]\s*)[^:\]\r\n]+|(\bpassword\s*[=:]\s*)[^\]\r\n]+/gi,
    (m, a, b) => (a || b) + '***');
  t = t.replace(/(\b(?:IP|MAC|password)=)[^:\]\s]+/gi, '$1***');
  t = t.replace(/(\[MSG:(?:\s*INFO:)?\s*(?:Connecting(?: to)?|Connected(?: to| with)?|Cannot connect(?: to)?|Disconnected(?: from)?)\s+)(?!STA SSID)[^\]\r\n]+/gi, '$1***');
  t = t.replace(new RegExp('(\\$' + N + '=)[^\\r\\n]*', 'g'), (m, a) => a + RETE_MASK);
  t = t.replace(new RegExp('(([\'"])' + N + '\\2\\s*:\\s*)(?:([\'"]).*?\\3|[^,}\\s]+)', 'g'),
    (m, a, q) => a + q + RETE_MASK + q);
  return t;
}

/**
 * Lo .zip di un rapporto senza i dati della rete nei suoi file di testo.
 * -> null se non c'è niente da togliere, altrimenti { blob, cambiati: [nomi] }.
 * Prima di restituirlo lo riapre e controlla: stessi file, file non toccati identici byte per byte,
 * file toccati senza più niente da togliere. Se un controllo non torna lancia un errore e non si scrive niente.
 */
function zipSenzaRete_(blob) {
  const parti = Utilities.unzip(blob);
  const cambiati = [];
  const nuove = parti.map(p => {
    const nome = p.getName();
    if (!RETE_TESTI.test(nome) || /scatola-nera/.test(nome)) return p;   // la scatola nera ha solo numeri
    const prima = p.getDataAsString('UTF-8');
    const dopo = senzaRete_(prima);
    if (dopo === prima) return p;
    cambiati.push(nome);
    return Utilities.newBlob(dopo, 'text/plain', nome);
  });
  if (!cambiati.length) return null;
  const nuovo = Utilities.zip(nuove, blob.getName());
  const prima = {};
  parti.forEach(p => { prima[p.getName()] = p; });
  const dopo = Utilities.unzip(nuovo);
  if (dopo.length !== parti.length) throw new Error('lo zip rifatto ha ' + dopo.length + ' file invece di ' + parti.length);
  dopo.forEach(p => {
    const nome = p.getName();
    if (!prima[nome]) throw new Error('nello zip rifatto c\'è un file che prima non c\'era: ' + nome);
    if (cambiati.indexOf(nome) >= 0) {
      const t = p.getDataAsString('UTF-8');
      if (senzaRete_(t) !== t) throw new Error('nel file rifatto restano dati di rete: ' + nome);
    } else if (impronta_(p.getBytes()) !== impronta_(prima[nome].getBytes())) {
      throw new Error('un file non toccato è cambiato: ' + nome);
    }
  });
  return { blob: nuovo, cambiati: cambiati };
}

function impronta_(byte) {
  return Utilities.base64Encode(Utilities.computeDigest(Utilities.DigestAlgorithm.MD5, byte)) + ':' + byte.length;
}

/** La data scritta nel nome di un rapporto o di un lotto, oppure null. */
function dataDelNome_(nome) {
  const m = String(nome).match(/^rapporto-[A-Za-z]+-(\d{4})(\d{2})(\d{2})-/) || String(nome).match(/^FLC lotto (\d{4})-(\d{2})-(\d{2})/);
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return isNaN(d.getTime()) ? null : d;
}

// ------------------------------------------------------------------ scrematura
function valuta_(codice, versione, oggetto, descrizione, contatto, riassunto) {
  const errore = (riassunto.match(/Ultimo errore del programma: (.*)/) || [])[1] || '';
  const allarme = (riassunto.match(/Ultimo allarme: (\d+)/) || [])[1] || '';
  const firma = errore ? 'errore: ' + normalizza_(errore)
    : allarme ? 'allarme ' + allarme
    : 'oggetto: ' + normalizza_(oggetto);
  // testo scritto davvero dall'utente, senza le etichette della finestra
  const scritto = (oggetto + ' ' + descrizione)
    .replace(/Cosa stavi facendo:|Cosa ti aspettavi:|Cosa è successo:|Succede:.*$/gm, '')
    .replace(/[\s\W_]+/g, '');
  const ultima = ultimaVersione_();
  const vecchia = !!(ultima && versione && confronta_(versione, ultima) < 0);
  const nota = vecchia ? 'versione vecchia (ultima ' + ultima + ')' : '';

  if (scritto.length < 15 && !errore && !allarme) {
    return { stato: 'scartato', nota: 'senza descrizione né errori', firma: firma, vecchia: vecchia };
  }
  // Stessa persona e stessa firma di un rapporto recente: NON si scarta. La firma è spesso l'ultimo errore
  // del programma, che può essere vecchio e non c'entrare: il rapporto può essere il seguito del primo, con
  // una descrizione nuova. Resta «nuovo» con la nota, entra nel lotto e decide chi fa l'analisi.
  const doppio = contatto ? doppione_(contatto, firma, codice) : '';
  const note = [];
  if (doppio) note.push('possibile doppione di ' + doppio);
  if (nota) note.push(nota);
  if (scritto.length < 15) note.push('solo dati tecnici');
  return { stato: 'nuovo', nota: note.join(' · '), firma: firma, vecchia: vecchia, doppio: doppio };
}

function doppione_(contatto, firma, codice) {
  // l'email non va nel registro: si tiene solo un'impronta (hash) del contatto con le firme recenti
  const limite = new Date(Date.now() - GIORNI_DOPPIONE * 24 * 3600 * 1000);
  const chiave = 'c-' + Utilities.base64EncodeWebSafe(
    Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, contatto.trim().toLowerCase())).slice(0, 16);
  const props = PropertiesService.getScriptProperties();
  const visti = JSON.parse(props.getProperty(chiave) || '[]').filter(v => new Date(v[0]) >= limite);
  const uguale = visti.filter(v => v[1] === firma)[0];
  visti.push([new Date().toISOString(), firma, codice]);
  props.setProperty(chiave, JSON.stringify(visti.slice(-20)));
  return uguale ? uguale[2] : '';
}

function normalizza_(s) {
  return String(s || '').toLowerCase()
    .replace(/[a-z]:\\[^\s]*/g, '')        // percorsi di Windows
    .replace(/0x[0-9a-f]+/g, '#')          // indirizzi
    .replace(/\d+([.,]\d+)?/g, '#')        // numeri
    .replace(/\s+/g, ' ').trim().slice(0, 140);
}

function confronta_(a, b) {
  const x = String(a).replace(/^v/, '').split('.').map(Number);
  const y = String(b).replace(/^v/, '').split('.').map(Number);
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const d = (x[i] || 0) - (y[i] || 0);
    if (d) return d;
  }
  return 0;
}

/** Le righe già nel registro hanno la versione diventata un orario (0.23.12 → 00:23:12): la rimette a posto. */
function versioneTesto_(v) {
  if (v instanceof Date) {
    return [v.getHours(), v.getMinutes(), v.getSeconds()].join('.');
  }
  return String(v);
}

function ultimaVersione_() {
  const cache = CacheService.getScriptCache();
  const c = cache.get('ultima');
  if (c) return c;
  try {
    const r = UrlFetchApp.fetch('https://api.github.com/repos/' + REPO + '/releases/latest',
      { muteHttpExceptions: true, headers: { 'User-Agent': 'FreeLaserCut-rapporti' } });
    if (r.getResponseCode() !== 200) return '';
    const v = String(JSON.parse(r.getContentText()).tag_name || '').replace(/^v/, '');
    if (v) cache.put('ultima', v, 6 * 3600);
    return v;
  } catch (err) {
    return '';
  }
}

function rispondi_(a, codice, vecchia) {
  const righe = [
    'Ciao,',
    '',
    'il tuo rapporto è arrivato, grazie. Il codice è ' + codice + ': se vuoi aggiungere qualcosa, rispondi a questa mail.',
  ];
  if (vecchia) {
    righe.push('', 'Intanto, se puoi, aggiorna FreeLaserCut (Aiuto → Cerca aggiornamenti…): il problema potrebbe '
      + 'essere già risolto nella versione nuova.');
  }
  righe.push('', 'FreeLaserCut');
  MailApp.sendEmail({ to: a, subject: 'FreeLaserCut: rapporto ' + codice + ' ricevuto', body: righe.join('\n'),
    replyTo: AVVISA });
}

// ------------------------------------------------------------------ utilità
function cartella_() {
  const it = DriveApp.getFoldersByName(CARTELLA);
  return it.hasNext() ? it.next() : DriveApp.createFolder(CARTELLA);
}

/** Il foglio del registro (lo crea nella cartella la prima volta). */
function registro_() {
  const dir = cartella_();
  const it = dir.getFilesByName(REGISTRO);
  let ss;
  if (it.hasNext()) {
    ss = SpreadsheetApp.open(it.next());
  } else {
    ss = SpreadsheetApp.create(REGISTRO);
    DriveApp.getFileById(ss.getId()).moveTo(dir);
    const sh = ss.getSheets()[0];
    sh.appendRow(INTESTAZIONE);
    sh.setFrozenRows(1);
    sh.getRange(1, 1, 1, INTESTAZIONE.length).setFontWeight('bold');
  }
  return ss.getSheets()[0];
}

function indici_(intestazione) {
  const c = {};
  intestazione.forEach((h, i) => { c[String(h).split(' ')[0]] = i; });
  return c;
}

function sottoIlLimite_() {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const props = PropertiesService.getScriptProperties();
    const chiave = 'n-' + Utilities.formatDate(new Date(), 'Europe/Rome', 'yyyyMMdd');
    const n = Number(props.getProperty(chiave) || 0);
    if (n >= MAX_AL_GIORNO) return false;
    props.setProperty(chiave, String(n + 1));
    return true;
  } finally {
    lock.releaseLock();
  }
}

function emailValida_(s) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(s || '').trim());
}

/** La descrizione in una riga, con etichette corte (meno testo da leggere nel lotto). */
function compatto_(s, max) {
  return breve_(String(s || '')
    .replace(/Cosa stavi facendo:/g, 'facevo:')
    .replace(/Cosa ti aspettavi:/g, '· atteso:')
    .replace(/Cosa è successo:/g, '· successo:')
    .replace(/Succede:/g, '· succede:'), max);
}

function breve_(s, max) {
  return String(s || '').replace(/\s+/g, ' ').trim().slice(0, max);
}

function pulito_(v, max) {
  return String(v == null ? '' : v).replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, '').slice(0, max);
}

function risposta_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
