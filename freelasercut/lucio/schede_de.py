# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Archivio di Lucio in tedesco (0.23.9, in prova): le stesse schede di schede_it, riscritte in tedesco («du»).

Stesse regole di schede_en:
- stessi id di schede_it, una scheda tedesca per ogni scheda italiana; refs e «controlla» si prendono dalla scheda
  italiana;
- nelle risposte i nomi fra «…» sono i nomi veri dei comandi con il programma in tedesco (i valori di
  locale/de.json, la traduzione di PeterZ): una prova lo controlla;
- le domande sono i modi in cui chiede chi scrive in tedesco, con e senza dieresi (ä/ae, ö/oe, ü/ue, ß/ss).
Da far rileggere a chi parla tedesco (Ale: «dico poi a Peter di controllare», 30/11/2026).
"""
import re

from . import schede_it

LINGUA = "de"


def _s(ident, titolo, risposta, domande):
    return {"id": ident, "titolo": titolo, "risposta": risposta, "domande": domande}


SCHEDE = [
    _s("livello_spento", "Eine Ebene vom Auftrag ausnehmen",
       "Entferne in der Ebenentabelle das Häkchen in der Spalte «Ausgabe»: Die Ebene bleibt im Projekt, wird aber "
       "weder graviert noch in der Vorschau gezeigt. Die Spalte «Sichtbar» blendet die Formen dagegen nur im "
       "Arbeitsbereich aus und ändert nichts an dem, was graviert wird.",
       ["wie schalte ich eine ebene aus", "ebene vom auftrag ausschliessen", "eine ebene soll nicht graviert werden",
        "ebene deaktivieren ohne sie zu loeschen", "eine farbe ueberspringen", "nur eine ebene abschalten",
        "die rote ebene nicht gravieren", "ebene aus dem auftrag nehmen", "eine farbe beim gravieren weglassen",
        "nur eine ebene gravieren", "ebene ausblenden", "ebene ueberspringen"]),
    _s("ordine_livelli", "Reihenfolge der Ebenen (Schnitte zuletzt)",
       "Die Ebenen werden in der Reihenfolge der Tabelle abgearbeitet, von oben nach unten. Wähle eine Ebene und "
       "verschiebe sie mit «Nach oben» oder «Nach unten verschieben». Der Schnitt kommt normalerweise zuletzt, sonst "
       "fallen die Teile heraus, bevor sie graviert sind: Der Knopf «Schnitte zuletzt» erledigt das für dich. «Ganz "
       "nach vorne» ändert dagegen nur die Zeichnung im Arbeitsbereich, nicht die Reihenfolge beim Schneiden.",
       ["wie lege ich die schnittebene ans ende", "reihenfolge der ebenen", "der laser schneidet vor dem gravieren",
        "reihenfolge der ebenen aendern", "erst gravieren dann schneiden",
        "das teil faellt heraus bevor die gravur fertig ist", "ebene nach oben schieben", "welche ebene kommt zuerst",
        "wie bestimme ich was der laser zuerst macht", "der schnitt muss zuletzt kommen", "schneiden nach dem gravieren",
        "bearbeitungsreihenfolge aendern"]),
    _s("fuori_piano", "Formen außerhalb des Arbeitsbereichs: der Auftrag startet nicht oder der Rahmen ist so groß wie das Bett",
       "Zum Auftrag gehört alles, was auf Ebenen mit Ausgabe liegt, auch Formen außerhalb des Arbeitsbereichs: Darum "
       "startet er nicht und der Rahmen wird so groß wie das Bett. Du kannst: im Laser-Reiter «Nur ausgewählte "
       "Objekte» ankreuzen und auswählen, was graviert werden soll; die Probeformen auf eine Ebene ohne «Ausgabe» "
       "legen; oder mit «Auf Arbeitsbereich zuschneiden» die überstehenden Teile entfernen.",
       ["mit formen ausserhalb startet der laser nicht", "der rahmen geht um das ganze bett statt um die form",
        "er will dass ich den ursprung aendere weil objekte ausserhalb sind", "nur einen teil der zeichnung gravieren",
        "ich will nur das ausgewaehlte objekt gravieren", "der rahmen ist groesser als die zeichnung",
        "probestuecke neben dem bett und es startet nicht", "der auftrag geht ueber das bett hinaus",
        "rahmen falsch zu gross", "nur die auswahl ausfuehren", "wie graviere ich nur eine form",
        "objekte ausserhalb des arbeitsbereichs", "trotz objekten ausserhalb gravieren", "auftrag ausserhalb der grenzen"]),
    _s("solo_una_parte", "Nur eine Linie oder einen Teil der Zeichnung gravieren",
       "Wähle die Linie oder den Teil aus, den du gravieren willst, und setze dann im Laser-Tab das Häkchen bei «Nur "
       "ausgewählte Objekte»: Der Rest bleibt auf der Arbeitsfläche, wird aber nicht graviert (auch der Rahmen umfasst "
       "nur diesen Teil). Ist die Zeichnung ein einziges Stück und lässt sich keine einzelne Linie wählen, nutze zuerst "
       "«Gruppierung aufheben» (Strg+U) oder das Knoten-Werkzeug, um sie zu trennen. Sind es immer dieselben Linien, "
       "lege sie auf eine andere Ebene und entferne das Häkchen bei «Ausgabe».",
       ["nur eine Linie gravieren und den Rest der Zeichnung weglassen", "nur eine Linie gravieren",
        "nur einen Teil der Zeichnung gravieren", "einige Linien vom Auftrag ausschließen",
        "ich will nicht die ganze Zeichnung gravieren", "nur das Ausgewählte gravieren", "einige Linien überspringen",
        "nur eine Kontur der Zeichnung schneiden"]),
    _s("macro", "Ein Makro anlegen (eine Schaltfläche mit eigenen Befehlen)",
       "Ja: im Reiter Bewegung «Makros…» drücken, dann «Neu». Gib der Schaltfläche einen Namen und schreib die "
       "G-Code- oder GRBL-Zeilen, die gesendet werden sollen (zum Beispiel M8 für die Luftunterstützung, oder G90 und "
       "G0 X0 Y0, um den Kopf zu parken). Die Schaltfläche erscheint im Reiter Bewegung und sendet die Zeilen mit "
       "einem Klick. Wenn ein Makro den Laser einschaltet oder Einstellungen der Steuerung ändert, fragt es jedes Mal "
       "nach.",
       ["kann man Makros anlegen?", "wie erstelle ich ein Makro", "Makro", "eigene Schaltfläche",
        "Schaltfläche mit Befehlen erstellen", "Befehle mit einer Schaltfläche senden", "eigene Befehle",
        "oft benutzte G-Code-Befehle speichern", "eine Taste für die Luftunterstützung",
        "eine Schaltfläche zum Parken des Kopfes", "eigene gcode Befehle schreiben"]),
    _s("partenza", "Dort starten, wo der Kopf steht",
       "Im Laser-Reiter unter «Positionierung» → «Starten ab»: «Absolute Koordinaten» (Standard) setzt den Auftrag "
       "dorthin, wo er im Arbeitsbereich auf dem Bildschirm liegt; «Aktuelle Position des Laserkopfs» startet ihn "
       "dort, wohin du den Kopf gefahren hast, und mit den 9 Punkten wählst du, welcher Punkt der Zeichnung unter "
       "dem Kopf liegt; mit «Benutzerursprung» nutzt du einen festen Punkt, gespeichert mit dem Ursprungsknopf "
       "(«Ursprung löschen» entfernt ihn). Dann «Rahmen» zur Kontrolle und Start. Der Laser muss verbunden sein.",
       ["der auftrag startet immer bei null", "wie starte ich den laser an der kopfposition", "startpunkt des auftrags",
        "der kopf faehrt zum punkt und startet dann bei 0", "arbeitsursprung setzen", "benutzerursprung",
        "aktuelle position", "wie setze ich die null wo ich will", "dort gravieren wo der laser steht",
        "an der ecke des werkstuecks starten", "wie funktioniert der benutzerursprung",
        "die zeichnung kommt nicht dorthin wo der kopf steht", "laser auf einen punkt zentrieren",
        "genau an einer stelle des werkstuecks gravieren", "ab der aktuellen position starten"]),
    _s("barra_strumenti", "Die Werkzeugleiste ist verschwunden",
       "Wenn die Leiste neben dem Arbeitsbereich ausgeblendet wurde: Rechtsklick auf eine Leiste oben und «Werkzeuge» "
       "ankreuzen, oder Ansicht → «Anordnung der Bedienfelder zurücksetzen». Danach bleibt sie an ihrem Platz.",
       ["ich sehe die werkzeugleiste nicht mehr", "die leiste links ist weg", "wie bekomme ich die werkzeuge zurueck",
        "ich habe ein bedienfeld geschlossen und finde es nicht", "bedienfelder wieder wie vorher",
        "die werkzeugleiste fehlt", "die bedienfelder sind verschwunden", "fenster zuruecksetzen",
        "anordnung wiederherstellen", "ein knopf ist weg wie hole ich ihn zurueck"]),
    _s("esporta", "Als SVG oder DXF exportieren",
       "Datei → «SVG exportieren» oder, ab 0.23.5, «DXF exportieren» (eine DXF-Ebene pro Ebene, Millimeter, genaue "
       "Kurven). Kein DWG: Das ist ein geschlossenes Format, aber CAD-Programme öffnen DXF. Das ganze Projekt "
       "speicherst du mit Datei → Speichern.",
       ["kann ich als dxf exportieren", "als svg speichern", "nach dwg exportieren", "zeichnung in autocad oeffnen",
        "zeichnung an ein anderes programm geben", "zeichnung exportieren", "in einem cad format speichern",
        "dxf exportieren"]),
    _s("aria", "Die Luftunterstützung geht nicht an",
       "Die Luft wird pro Ebene eingeschaltet (Spalte «Luft» der Ebenentabelle). Der richtige Befehl (M8, M7 oder "
       "keiner) hängt von der Steuerung ab: Du probierst ihn in der «Geführte Maschineneinrichtung» (Einstellungen) "
       "aus und wählst ihn dort. Makerbase-DLC32-Steuerungen brauchen oft M7.",
       ["air assist geht nicht an", "die luft startet nicht", "wie schalte ich den kompressor ein", "m7 oder m8",
        "luft nur von hand", "luftunterstuetzung funktioniert nicht", "die luftpumpe laeuft nicht",
        "luft beim schneiden einschalten", "air assist aktivieren"]),
    _s("direzione_scansione", "Gravierrichtung (Winkel, hin und zurück)",
       "Im Ebenen-Editor («Alle Einstellungen»): «Scanwinkel» (0° waagerecht, 90° senkrecht, 45° diagonal), "
       "«Bidirektional» zum Gravieren in beide Richtungen, «Kreuzschraffur (zweiter Durchgang um +90°)» für einen "
       "zweiten Durchgang im rechten Winkel. Wenn die Kanten beim Hin-und-zurück-Gravieren wie ein Kamm aussehen, "
       "gibt es die «Bidirektionale Scankorrektur».",
       ["gravierrichtung", "senkrecht statt waagerecht gravieren", "scanwinkel", "diagonal gravieren",
        "der laser graviert von rechts nach links", "richtung der linien aendern", "was heisst bidirektional",
        "hin und zurueck gravieren", "kammartige kanten bei der gravur", "versetzte linien in der fuellung",
        "unscharfe schrift beim hin und her"]),
    _s("mezzetinte", "Halbton und seine Zelle",
       "Mit der Methode «Halbton (Raster)» wird das Foto zu einem Raster aus Punkten, die in den dunklen Bereichen "
       "größer werden, wie in der Zeitung. «Halbton: Zelle» ist der Abstand der Rasterpunkte in mm: kleiner = mehr "
       "Details (auf Holz meist 0,5–1 mm).",
       ["was ist die halbtonzelle", "wie funktioniert halbton", "zeitungseffekt auf einem foto",
        "foto mit grossen und kleinen punkten", "halbton raster einstellen"]),
    _s("altri_piani", "Ich sehe die Objekte der anderen Platten",
       "Die grauen Objekte gehören zu den anderen Arbeitsplatten und werden zur Orientierung gezeigt: Man kann sie "
       "nicht auswählen und sie werden mit dieser Platte nicht graviert. Ausblenden mit «Andere Platten anzeigen» "
       "(Menü Ansicht oder Knopf neben den Plattenreitern).",
       ["ich sehe noch die zeichnungen der ersten platte", "formen der anderen platte werden angezeigt",
        "graue objekte unter der zeichnung", "andere arbeitsplatten ausblenden",
        "graue formen die ich nicht auswaehlen kann", "die inaktive platte ist noch sichtbar"]),
    _s("baud", "Geschwindigkeit der Schnittstelle (Baud)",
       "Normalerweise musst du sie nicht anfassen: GRBL-Steuerungen nutzen 115200 und «Maschine erkennen» findet "
       "die richtige Geschwindigkeit selbst. Falls nötig: Laser → Maschinenkonfiguration → «Baudrate der seriellen Schnittstelle». Ein "
       "USB-Anschluss kann nur von einem Programm zugleich benutzt werden: Schließe die anderen.",
       ["wo stelle ich die baudrate ein", "ich finde die baud einstellung nicht", "serielle geschwindigkeit",
        "ich kann die maschine nicht verbinden", "der anschluss ist belegt", "115200",
        "der laser verbindet sich nicht ueber usb", "com port belegt"]),
    _s("unisci_nodi", "Zwei Linien oder zwei Knoten verbinden",
       "Werkzeug «Knoten bearbeiten» (N): Wähle die beiden Endpunkte und drücke J («Knoten verbinden», macht einen "
       "Punkt daraus) oder Umschalt+J («Knoten verknüpfen», eine gerade Strecke zwischen beiden). Für viele "
       "Abschnitte, die sich schon berühren, gibt es Bearbeiten → «Endpunkte verbinden».",
       ["wie verbinde ich zwei linien", "zwei knoten verbinden", "knoten verbinden", "zwei enden verbinden",
        "eine offene linie schliessen", "die zwei linien bleiben getrennt", "zwei punkte zusammenfuehren",
        "zwei pfade verbinden", "abschnitte verbinden"]),
    _s("spezza", "Eine Linie an einem Punkt trennen",
       "Werkzeug «Knoten bearbeiten», Rechtsklick auf einen Knoten → «Hier auftrennen» (B): Ein geschlossener Pfad "
       "öffnet sich dort, ein offener wird zu zwei Stücken. Auf einem Abschnitt: «Abschnitt entfernen». Danach "
       "teilt «Gruppierung aufheben» die Stücke in Objekte.",
       ["wie teile ich eine linie in zwei", "einen pfad trennen", "geschlossenen pfad aufbrechen",
        "geschlossene form oeffnen", "ein stueck einer linie loeschen", "pfad in zwei teile teilen"]),
    _s("forbici", "Zuschneiden: Reste zwischen Kreuzungen entfernen",
       "Werkzeug «Zuschneiden» (X): Wenn du über eine Linie fährst, wird der Abschnitt zwischen den zwei nächsten "
       "Kreuzungen rot; ein Klick entfernt ihn.",
       ["scherenwerkzeug", "linienstuecke zwischen schnittpunkten entfernen", "linien zuschneiden",
        "ueberstand abschneiden", "ueberstehende abschnitte loeschen", "kleine abschnitte an kreuzungen schneiden"]),
    _s("fessure", "Schlitze von Fingerzinken",
       "Die Aussparungen gehören zum Umriss des Teils: Sie sind keine eigenen Objekte, darum sagt «Gruppierung "
       "aufheben», dass es nichts zu trennen gibt. Zum Ändern: «Schlitzbreite ändern» (nur die Schlitze der "
       "angegebenen Größe) oder «Verzahnungen an Materialstärke anpassen», wenn du das Material wechselst.",
       ["verzahnungen bearbeiten", "schlitzbreite aendern", "schlitze der verzahnung trennen",
        "verzahnung fuer dickeres sperrholz", "die zinken passen nicht", "schlitze breiter machen",
        "box an die materialstaerke anpassen", "fingerzinken zu eng"]),
    _s("distanza", "Zwei Objekte im gleichen Abstand halten",
       "Nimm das Werkzeug «Bemaßung» (D), das Lineal mit dem Schloss: Klicke auf das Objekt, das stehen bleibt, dann auf "
       "das, das sich bewegt, und gib die mm ein. Der Abstand bleibt, auch wenn du das erste verschiebst. "
       "Doppelklick auf die Bemaßung ändert sie, Rechtsklick öffnet das Schloss oder entfernt sie. Für gleiche Lücken "
       "zwischen mehreren Objekten: «Verteilen».",
       ["wie halte ich zwei objekte im gleichen abstand", "fester abstand zwischen zwei formen",
        "zwei teile 5 mm auseinander", "objekte mit genauem abstand", "gleiche abstaende zwischen objekten",
        "mass zwischen zwei objekten", "abstand beim verschieben behalten", "objekte verteilen",
        "abstand zwischen formen"]),
    _s("allinea", "Ausrichten und zentrieren",
       "Anordnen → Ausrichten: «Linksbündig ausrichten», «Rechtsbündig ausrichten», «Oben ausrichten», «Unten "
       "ausrichten», «Horizontal zentrieren», «Vertikal zentrieren», «Mittelpunkte ausrichten». Die zuerst "
       "ausgewählte Form bleibt stehen und die anderen richten sich nach ihr: Klick auf die erste, Umschalt+Klick "
       "auf die anderen. Wählst du alle mit einem Rahmen aus, richten sie sich nach dem Umriss aller. «Im "
       "Arbeitsbereich zentrieren» (neben den Zahlen X, Y) bringt die Auswahl in die Mitte des Betts.",
       ["zwei objekte ausrichten", "zeichnung im arbeitsbereich zentrieren", "in die mitte setzen", "linksbuendig",
        "text auf einem kreis zentrieren", "ein objekt auf einem anderen zentrieren",
        "zwei objekte horizontal zentrieren", "vertikal ausrichten", "uebereinander zentriert",
        "welches objekt bleibt beim ausrichten stehen", "zentrieren ohne das erste objekt zu verschieben",
        "beim zentrieren bewegen sich beide objekte", "zwei formen ausrichten und eine bleibt stehen",
        "nach der zuerst ausgewaehlten form ausrichten", "bezugsform zum ausrichten waehlen"]),
    _s("foto_betulla", "Ein realistisches Foto auf Holz (Birke)",
       "Nimm «Foto vorbereiten»: Wähle die Bildmethode (für Holz meist ein Dithering wie Jarvis oder Stucki, oder "
       "Halbton) und regle Kontrast und Helligkeit, während du die echten Punkte neben dem Original siehst. Dann "
       "einen «Materialtest» auf deinem Holz: Mit «Testfoto auslesen» lernt FreeLaserCut, wie es reagiert "
       "(gelernte Materialien). Zeilenabstand nahe an der Punktgröße (0,08–0,1 mm bei Dioden), helles glattes Holz.",
       ["wie wird ein foto auf birke realistisch", "foto auf holz gravieren", "das foto wird dunkel und matschig",
        "foto zu verbrannt", "einstellungen fuer ein foto", "wie graviere ich ein portraet",
        "foto auf sperrholz", "foto mit wenig kontrast", "welches dithering fuer holz", "fotogravur"]),
    _s("taglio_spesso", "Stärken schneiden, die nicht in einem Durchgang durchgehen",
       "Eine 10-W-Diode schneidet 3–4 mm Sperrholz oft nicht in einem Durchgang. Erhöhe die «Durchgänge» der Ebene "
       "(2–4), statt zu sehr zu verlangsamen, lass die Luft an, fokussiere auf die Oberfläche oder knapp darunter und "
       "finde die Werte mit dem «Materialtest» (auch im Linienmodus). Die «Materialbibliothek» gibt einen "
       "Startwert nach der optischen Leistung deines Lasers. Um sofort zu sehen, ob der Schnitt durchgeht, gibt es "
       "im Reiter Linie der Ebene «Alle Durchgänge auf einer Form, dann die nächste».",
       ["mein 10 w laser schafft es nicht in einem durchgang", "er schneidet kein sperrholz",
        "wie stelle ich die schnitttiefe ein", "wie viele durchgaenge fuer 4 mm", "der schnitt geht nicht durch",
        "ich kann 5 mm holz nicht schneiden", "geschwindigkeit und leistung zum schneiden", "schneidparameter",
        "sperrholz schneiden", "unvollstaendiger schnitt"]),
    _s("png_trasparente", "PNG mit transparentem Hintergrund",
       "Ab 0.22.3 werden die transparenten Bereiche eines PNG nicht graviert. Siehst du einen weißen Hintergrund, "
       "aktualisiere FreeLaserCut (Hilfe → «Nach Updates suchen»).",
       ["png mit weissem hintergrund", "das png ist nicht transparent", "er graviert auch den bildhintergrund",
        "hintergrund entfernen", "transparentes png"]),
    _s("sfumature_svg", "SVG mit Verläufen",
       "Ab 0.23.8 wird eine SVG-Form mit Verlaufsfüllung (linear oder radial, auch ins Transparente) als Foto "
       "importiert, das auf ihre Form zugeschnitten ist, auf einer Ebene «Bild» in «Graustufen»: Der Laser ändert "
       "die Leistung Punkt für Punkt und der Verlauf ist zu sehen. Geschwindigkeit und Leistung sind die der "
       "Füllungsebene: Prüfe sie in der Ebenentabelle. Vorher kam die Form schwarz gefüllt an: Passiert das noch, "
       "aktualisiere FreeLaserCut.",
       ["svg mit verlaeufen", "der verlauf wird schwarz", "ich importiere ein svg mit verlauf und alles ist schwarz",
        "inkscape verlauf", "einen verlauf gravieren", "radialer verlauf", "verlaufsfuellung",
        "der verlauf ist nicht zu sehen", "wie graviere ich einen farbverlauf", "verlauf ins transparente"]),
    _s("specchio", "Bild verkehrt herum / spiegeln",
       "Anordnen → «Horizontal spiegeln» oder «Vertikal spiegeln», oder um 90° drehen. Das brauchst du auch, um die "
       "Rückseite von Glas oder Acryl zu gravieren. Kommt ein Bild von selbst gespiegelt herein, aktualisiere und "
       "schick uns einen Bericht.",
       ["das bild ist spiegelverkehrt", "zeichnung spiegeln", "spiegeln", "umdrehen", "er hat es kopfueber importiert",
        "um 90 grad drehen", "text spiegeln", "horizontal spiegeln"]),
    _s("pcb", "Leiterplatten",
       "Datei → «Importieren» liest Gerber-Dateien: Du kannst das Negativ wählen (um den Lack dort zu entfernen, wo "
       "das Kupfer weggeätzt wird) und die Spiegelung für die Unterseite. Übliche Methode: lackierte Platte, der "
       "Laser entfernt den Lack, dann Eisen(III)-chlorid.",
       ["leiterplatte herstellen", "platine gravieren", "gerber", "pcb mit dem laser", "kupferkaschierte platte",
        "platine negativ", "gerber negativ", "leiterplatte als negativ"]),
    _s("macchina_elenco", "Meine Maschine ist nicht in der Liste",
       "Verbinde den Laser und nimm Laser → Maschinenkonfiguration → «Maschine erkennen»: Es liest die Steuerung und bereitet das Profil vor; "
       "dann fragt die geführte Einrichtung nach der Ecke der 0 und macht den Pfeiltest. Fehlt das Modell wirklich, "
       "nenn uns den Namen mit Hilfe → «Deinen Laser aufnehmen lassen»: Wir fügen es hinzu.",
       ["meine maschine ist nicht in der liste", "ich finde meinen laser nicht in der liste", "mein modell fehlt",
        "koennt ihr meinen laser hinzufuegen", "kann ich das profil eines anderen modells nehmen",
        "laser nicht erkannt", "wie richte ich eine neue maschine ein", "laserprofil",
        "wird meine maschine unterstuetzt"]),
    _s("sistema_proprio", "Maschinen mit eigenem System (kein GRBL)",
       "Manche Maschinen nutzen ein eigenes System statt GRBL-Befehlen, und FreeLaserCut steuert sie vorerst nicht: "
       "Sie erscheinen nicht unter den Lasern zur Auswahl. Du kannst die Zeichnung in FreeLaserCut vorbereiten, als "
       "SVG speichern und mit dem Programm der Maschine öffnen.",
       ["meine maschine erscheint nicht unter den lasern", "meine maschine hat ein eigenes system",
        "geht es mit einer maschine ohne grbl", "meine maschine hat eigene software",
        "proprietaere steuerung"]),
    _s("galvo", "Galvo-, Faser- oder CO2-Laser ohne GRBL-Steuerung",
       "FreeLaserCut steuert GRBL-Steuerungen (Dioden und viele CO2-Maschinen mit GRBL-Steuerung) und die K40 mit "
       "M2-Nano-Steuerung. Galvo-Markierer (Faser) und Ruida-Steuerungen werden für Aufträge noch nicht unterstützt.",
       ["geht es mit einem faserlaser", "galvo", "lasermarkierer", "co2 laser ruida", "30w faserlaser",
        "smoothieware", "werden co2 laser unterstuetzt"]),
    _s("calibra_camera", "Die Kamerakalibrierung sieht den Punkt nicht",
       "Fast immer liegt es am Licht: Schalte ein Licht über dem Bett ein, leg ein helles, flaches Stück Karton hin "
       "und wähle «Automatisch» oder «Nur graviertes Ziel auf Karton» statt nur den Punkt. Der Punkt muss im Bild "
       "sein. Ist das Bild nach der Kalibrierung schief, mach sie noch einmal und schick uns gleich danach einen "
       "Bericht.",
       ["ich kann die kamera nicht kalibrieren", "die kamera sieht den punkt nicht", "der punkt wird nicht erkannt",
        "kalibrierung geklappt aber das bild ist oval", "kamerakalibrierung", "kamerabild verzerrt",
        "die kamera laesst sich nicht kalibrieren", "ich bekomme die kamera nicht eingerichtet"]),
    _s("wifi", "Den Laser über WLAN verbinden",
       "Einstellungen → «WLAN-Verbindung des Lasers». Du brauchst eine Steuerung mit eingebautem WLAN (ESP32), ein "
       "2,4-GHz-Netz und den PC im selben Netz. Für lange Aufträge ist das USB-Kabel sicherer: WLAN kann Daten "
       "verlieren. Manche Laser (Falcon A1 Pro, A1C, T1) nutzen über WLAN ein eigenes System und brauchen das Kabel.",
       ["laser ueber wlan verbinden", "er verbindet sich nicht mit dem wlan", "das wlan bricht beim auftrag ab",
        "die steuerung hat das passwort angenommen verbindet aber nicht", "ohne usb kabel", "kabellos",
        "das netz des lasers", "wifi"]),
    _s("homing", "Referenzfahrt in die falsche Ecke / Achsen vertauscht",
       "Einstellungen → «Geführte Maschineneinrichtung»: Wähle die Ecke, in der die 0 deiner Maschine liegt (wohin "
       "der Kopf bei der Referenzfahrt fährt), und mach den Pfeiltest. Kehre die Achsen nicht um, wenn der Kopf "
       "schon am Endschalter steht: erst Referenzfahrt, dann der Gegenpfeil.",
       ["referenzfahrt in die falsche ecke", "der kopf faehrt runter statt hoch", "er will dass ich die achsen umkehre",
        "die originale referenzfahrt ist oben links", "falsche referenzfahrt", "ecke der referenzfahrt einstellen",
        "achsen umgekehrt", "die pfeile fahren falsch herum", "homing falsch"]),
    _s("verifica", "Die Prüfung vor dem Start schlägt fehl",
       "Nimm im Laser-Reiter das Häkchen bei «G-Code vor dem Start mit der Steuerung prüfen» weg: Manche Steuerungen "
       "kommen damit schlecht zurecht. Aktualisiere FreeLaserCut; geht es weiter so, schick uns einen Bericht.",
       ["die pruefung schlaegt fehl", "die steuerung antwortet bei der pruefung nicht mehr", "pruefung haengt",
        "nach der pruefung startet der auftrag nicht", "pruefmodus der steuerung", "pruefen und starten bleibt stehen"]),
    _s("lento", "Das Programm ist langsam oder ruckelt",
       "Aktualisiere auf die neueste Version. Bei großen Aufträgen schalte Ansicht → «Gravurspur im Arbeitsbereich» "
       "aus; schließe die Kameraansicht, wenn du sie nicht brauchst. Bleibt es langsam, schick uns einen Bericht "
       "(Hilfe → «Supportbericht senden»): Er enthält die Messwerte, die wir brauchen.",
       ["das programm ist langsam", "alles ist traege", "es ruckelt beim arbeiten", "das programm friert ein",
        "beim gravieren wird es langsam", "reagiert nicht", "es hakt"]),
    _s("aggiornare", "FreeLaserCut aktualisieren",
       "Hilfe → «Nach Updates suchen»: Es lädt die neue Version herunter und installiert sie, dann öffnet sich das "
       "Programm von selbst. Du kannst auch die tägliche Prüfung eingeschaltet lassen.",
       ["wie aktualisiere ich", "neue version", "aktualisieren", "die neueste version herunterladen",
        "welche version habe ich", "update"]),
    _s("rapporto", "Einen Bericht senden",
       "Hilfe → «Supportbericht senden»: Du sagst, was passiert ist, und FreeLaserCut fügt die technischen Angaben "
       "hinzu (keine Projekte). Fotos kommen nur hinein, wenn du sie auswählst: die von der Kamera gespeicherten mit "
       "ihrem Kästchen, bis zu 3 eigene mit «Fotos hinzufügen…». Du kannst alles vor dem Senden lesen.",
       ["wie melde ich ein problem", "bericht senden", "support kontaktieren", "es gibt einen fehler was tun",
        "fehler melden"]),
    _s("installazione", "Lässt sich unter Windows nicht installieren",
       "Unter Windows 11 kann die intelligente App-Steuerung unsignierte Programme blockieren: Installiere "
       "FreeLaserCut aus dem Microsoft Store. Auf einem sehr alten Windows 10 (nie aktualisiert) startet das "
       "Programm nicht: Aktualisiere Windows.",
       ["es laesst sich nicht installieren", "windows blockiert die installation", "startet nicht unter windows 10",
        "die installation schlaegt fehl", "intelligente app steuerung"]),
    _s("rotativo", "Rotationsachse für Gläser und Zylinder",
       "Laser → «Rotationsachse (Gläser, Zylinder)»: Wähle die Art (Rollen oder Futter), den Durchmesser und mach "
       "«Test: eine Umdrehung». Sie arbeitet entweder anstelle der Y-Achse oder an der Z-Achse.",
       ["wie nutze ich die rotationsachse", "ein glas gravieren", "rotationsachse", "eine trinkflasche gravieren",
        "zylinder", "futter", "becher gravieren"]),
    _s("autofocus", "Z-Achse und Autofokus",
       "Laser → Maschinenkonfiguration → «Z-Achse und Autofokus», nur mit motorisierter Z-Achse. Mit einem Taster am Probe-Eingang der "
       "Steuerung senkt der Autofokus den Kopf ab, bis er berührt.",
       ["autofokus", "z achse", "automatischer fokus", "taster", "autofokus geht nicht", "kopf anheben"]),
    _s("stampa_taglia", "Drucken und Schneiden (Aufkleber, Etiketten)",
       "Werkzeuge → «Drucken und Schneiden»: FreeLaserCut fügt zwei Kreuze hinzu und speichert das PDF zum Drucken; "
       "dann fährst du den Kopf auf die Kreuze (Pfeile und Glühwürmchen) und es schneidet rundherum. Keine Kamera "
       "nötig.",
       ["drucken und schneiden", "um einen aufkleber schneiden", "gedruckte etiketten",
        "drucken und schneiden ohne kamera", "passermarken"]),
    _s("ritaglio_foto", "Ein Foto mit einer Form zuschneiden",
       "Wähle das Foto und eine geschlossene Form darüber (Herz, Stern, Text…) → «Foto mit Form zuschneiden». "
       "«Schnittkontur erstellen» legt den Schnitt entlang des Randes an; «Zuschnitt entfernen» holt das ganze Foto "
       "zurück.",
       ["foto in herzform zuschneiden", "foto in einem stern", "foto zuschneiden", "maske auf dem foto",
        "rundes foto", "foto mit einer form schneiden"]),
    _s("foto_negativo", "Foto als Negativ (Hell und Dunkel tauschen)",
       "Wähle das Foto → «Foto vorbereiten…» und setze den Haken bei «Negativ»: Hell und Dunkel werden getauscht. Das "
       "brauchst du bei Materialien, die der Laser aufhellt (Schiefer, Stein, eloxiertes Aluminium, dunkler Lack): "
       "Wählst du dieses Material im Fenster, schaltet sich das Negativ von selbst ein. Dasselbe Kästchen «Negativ» "
       "gibt es auch in den Einstellungen der Ebene des Fotos.",
       ["wie mache ich ein negativ", "negativ von einem foto", "foto negativ", "foto als negativ",
        "foto invertieren", "bild invertieren", "farben eines fotos umkehren", "hell und dunkel tauschen",
        "schwarz und weiss tauschen", "foto auf schiefer", "foto auf stein gravieren",
        "foto auf eloxiertem aluminium", "das foto kommt verkehrt heraus, hell wo es dunkel sein soll",
        "der laser hellt das material auf"]),
    _s("vettorizza", "Ein Bild vektorisieren",
       "Wähle das Bild → «Bild vektorisieren» (auch per Rechtsklick auf das Foto): Es wird zu Pfaden zum Schneiden "
       "oder Füllen. Danach entfernt «Pfade vereinfachen» die überflüssigen Knoten.",
       ["ein bild vektorisieren", "eine zeichnung in linien umwandeln", "vom foto zum vektor", "nachzeichnen",
        "zu viele knoten nach dem vektorisieren", "linien eines fotos bearbeiten", "foto in linien umwandeln",
        "wozu ist vektorisieren"]),
    _s("salda", "Überlappende Formen verschmelzen",
       "Wähle die Formen und nimm «Verschmelzen»: Sie werden zu einem einzigen Umriss, ohne innere Linien, die "
       "doppelt gebrannt werden. Für zwei Formen gibt es auch Vereinigung, Differenz, Schnittmenge und Ausschluss.",
       ["zwei ueberlappende formen verbinden", "die inneren linien entfernen", "buchstaben verschmelzen",
        "formen verschmelzen", "eine form von einer anderen abziehen", "differenz zwischen formen",
        "ein loch in eine form machen", "zwei pfade kombinieren", "zwei formen zu einer machen", "boolesche operation"]),
    _s("testo_curvo", "Gebogener Text oder Text auf einer Linie",
       "Wähle den Text und eine Linie oder Form → Werkzeuge → «Text auf Pfad»: Der Text folgt der Kurve und bleibt "
       "bearbeitbar.",
       ["im kreis schreiben", "gebogener text", "text auf einem pfad", "text im bogen", "text um einen kreis"]),
    _s("testo_variabile", "Seriennummern, Datum und CSV",
       "Schreib im Text die Platzhalter in geschweiften Klammern: {N} Seriennummer, {N:3} mit drei Stellen, {DATA} "
       "das Datum, {ANNO} das Jahr, {ORA} die Uhrzeit, oder den Namen einer CSV-Spalte. Werkzeuge → «Variabler "
       "Text» für die Startnummer und die Datei. Sie funktionieren auch in QR-Codes.",
       ["automatische nummerierung", "variabler text", "seriennummern", "namen aus einer excel datei", "csv",
        "das datum gravieren", "nummerierte schilder"]),
    _s("qr", "QR-Codes und Barcodes",
       "Werkzeuge → «QR-Code oder Barcode»: QR, Code 128, EAN-13/8, UPC-A, Code 39, als Füllung graviert.",
       ["qr code", "einen qr code machen", "barcode", "strichcode"]),
    _s("nesting", "Teile auf dem Material anordnen (Nesting)",
       "Anordnen → «Platz optimieren (Nesting)»: Es ordnet die Teile mit möglichst wenig Abfall im Arbeitsbereich, "
       "auf einem Rechteck oder einem Reststück an. «Gemeinsame Schnittlinien verbinden» schneidet gemeinsame Seiten "
       "nur einmal."
       " Mit «Benutzerdefiniertes Rechteck» merkt sich das Fenster die Maße und kann den Rand der Platte "
       "zeichnen (auf Ebene T1, wird nie graviert). Es bleibt offen: Wert ändern und «Neu anordnen» drücken.",
       ["den rand des nesting-rechtecks zeichnen",
        "nesting ohne die maße jedes mal neu einzugeben",
        "nesting mit anderen maßen erneut versuchen",
        "nesting", "material sparen", "teile auf der platte anordnen", "reststuecke nutzen",
        "teile auf die platte bringen", "weniger platz verschwenden", "objekte automatisch anordnen",
        "alles auf ein stueck holz bringen", "ich habe ein reststueck holz", "teile so ordnen dass sie passen"]),
    _s("linee_comuni", "Eine gemeinsame Seite nur einmal schneiden",
       "Anordnen → «Gemeinsame Schnittlinien verbinden»: Wenn sich zwei Teile an einer Seite berühren, wird diese "
       "Seite nur einmal geschnitten.",
       ["gemeinsame linie nur einmal schneiden", "zwei rechtecke beruehren sich und er faehrt zweimal",
        "doppelte linie", "gemeinsame seiten", "dieselbe linie nicht zweimal brennen"]),
    _s("serie", "Kopien in einem Raster oder Kreis",
       "Anordnen → «Rasterreihe» (Zeilen und Spalten, Abstand, Nummerierung) oder «Kreisreihe»; «Entlang eines "
       "Pfads kopieren», um eine Form entlang einer Linie zu wiederholen.",
       ["viele kopien machen", "ein objekt im raster wiederholen", "kopien im kreis", "reihe",
        "in zeilen und spalten duplizieren"]),
    _s("gcode", "Einen G-Code speichern oder senden",
       "Datei → «G-Code speichern» schreibt den Auftrag in eine Datei für später oder eine andere Maschine; "
       "«G-Code-Datei ausführen» schickt eine fertige Datei an die Maschine, mit Vorschau.",
       ["gcode speichern", "g code exportieren", "eine gcode datei nutzen", "eine nc datei an die maschine senden",
        "usb stick"]),
    _s("lucciola", "Ein Punkt, um zu sehen, wo der Laser ist (Glühwürmchen)",
       "Das Glühwürmchen schaltet den Laser mit sehr wenig Leistung ein, damit du siehst, wohin er zeigt: Knopf im "
       "Laser-Reiter oder seine Tastenkombination. Es schaltet sich von selbst aus.",
       ["laserpunkt zum zielen", "laser mit minimaler leistung einschalten", "sehen wohin der laser zeigt",
        "gluehwuermchen", "testfeuer", "kleines licht um zu sehen wohin er zeigt", "laserpointer",
        "sehen ob er richtig zielt", "schwacher punkt zum zielen", "positionierlicht"]),
    _s("pausa_stop", "Pause, Stopp und Fortsetzen",
       "«Pause / Fortsetzen» hält den Kopf an und lässt ihn an derselben Stelle weiterlaufen; «Stopp» bricht den "
       "Auftrag ab und schaltet den Laser aus. Wurde ein Auftrag unterbrochen (Strom, Kabel), bietet FreeLaserCut "
       "an, ihn nach einer Referenzfahrt an der Stelle fortzusetzen, an der er aufgehört hat. Der «Stopp» des "
       "Programms läuft über Computer und Kabel: Er ersetzt nicht den Not-Aus-Taster der Maschine.",
       ["auftrag pausieren", "laser anhalten", "unterbrochenen auftrag fortsetzen", "der strom ist ausgefallen",
        "nothalt"]),
    _s("anteprima", "Vorschau und geschätzte Zeit",
       "Laser → «Vorschau»: Sie simuliert den Auftrag mit der geschätzten Zeit und dem Ergebnis auf dem Material. "
       "Bei großen Aufträgen schaltest du «Leerfahrten anzeigen» von Hand ein.",
       ["wie lange dauert es", "vorschau des auftrags", "simulation", "geschaetzte zeit",
        "sehen wie es aussehen wird"]),
    _s("test_materiale", "Die richtige Leistung und Geschwindigkeit finden",
       "Laser → Materialien → «Materialtest» graviert ein Raster aus Leistung × Geschwindigkeit mit Beschriftung; wähle das beste "
       "Feld. Die «Materialbibliothek» gibt Startwerte, angepasst an die optische Leistung deines Lasers.",
       ["welche leistung nehme ich", "welche geschwindigkeit fuer holz", "materialtest", "einstellungen fuer leder",
        "materialbibliothek", "werte fuer mdf", "einstellungen fuer acryl", "materialtest erklaeren",
        "materialstaerke"]),
    _s("potenza_ottica", "Leistung des Lasers (Watt) und Name der Maschine",
       "Die echten Watt kommen in «Optische Leistung deines Lasers» (in der Materialbibliothek und im Profil): Damit "
       "werden die Werte geschätzt. Der Profilname ist der Name des Lasers; bei mehreren Lasern wählst du unter "
       "«Verwendeter Laser».",
       ["wo gebe ich die watt des lasers ein", "dem laser einen namen geben", "ich habe zwei laser",
        "laser wechseln", "leistung meiner diode"]),
    _s("note", "Projektnotizen",
       "Ab 0.23.5 öffnet der Reiter «Notizen» unten rechts am Arbeitsbereich ein Blatt für Notizen zum Projekt. "
       "Vorher: ein Text auf einer Ebene ohne «Ausgabe», oder der Name der Ebene.",
       ["eine notiz zum projekt", "notizen im projekt", "eine notiz schreiben", "erinnerung in der datei",
        "notizen einfuegen", "wo schreibe ich notizen"]),
    _s("lingua", "Sprache wechseln",
       "Einstellungen → «Sprache»: Italienisch, Englisch, Spanisch, Französisch, Portugiesisch, Deutsch. Gilt ab dem "
       "nächsten Start.",
       ["sprache wechseln", "auf italienisch umstellen", "sprache", "programm auf englisch"]),
    _s("aiuto", "Herausfinden, was ein Befehl macht",
       "Hilfe → «Was ist das?»: Wenn du mit der Maus über einen Befehl fährst, liest du, was er macht (Klicks bewirken "
       "nichts; Esc zum Verlassen). «Befehl suchen» (Strg+F) findet einen Befehl, wenn du ein Wort eintippst. Im "
       "Hilfe-Menü gibt es auch die Video-Tutorials.",
       ["wo finde ich einen befehl", "was macht dieser knopf", "tutorial", "anleitung zum programm",
        "eine funktion suchen", "klicks funktionieren nicht"]),
    _s("k40", "K40 mit M2-Nano-Steuerung",
       "Laser → Maschinenkonfiguration → «K40 verbinden (M2 Nano Board)», mit dem USB-Kabel, ohne die Steuerung zu tauschen. Bei der K40 "
       "stellst du die Leistung mit dem Drehknopf an der Maschine ein. Sie ist noch im Test: Stimmt etwas nicht, "
       "schick uns einen Bericht.",
       ["k40", "m2 nano", "die k40 verbinden", "konstante leistung bei der k40", "die k40 ruckelt"]),
    _s("telefono", "Den Auftrag vom Handy aus verfolgen",
       "Laser → «Smartphone-Steuerung»: Mit dem Handy im selben WLAN öffnest du die Seite (QR-Code) mit "
       "Fortschritt, Kamera, Pause und Stopp.",
       ["vom handy steuern", "den auftrag auf dem handy sehen", "smartphone app", "fernsteuerung mit dem handy",
        "die kamera auf dem handy sehen", "das handy verbinden", "wie verbinde ich mein handy"]),
    _s("claude", "Eine KI verbinden (Claude)",
       "Hilfe/Werkzeuge → «Mit Claude verbinden (MCP)»: Hake «Claude erlauben, FreeLaserCut von diesem PC aus zu "
       "steuern» an (ab Werk ist es aus), installiere die Erweiterung, dann kannst du in einem Chat "
       "zeichnen und Aufträge vorbereiten lassen, auch auf mehreren Platten, und die Projektnotizen schreiben "
       "lassen. Den Laser startet immer ein Mensch.",
       ["kuenstliche intelligenz", "claude verbinden", "die ki zeichnen lassen", "mcp"]),
    _s("converti", "In Pfad umwandeln",
       "Macht aus Texten, Rechtecken, Ellipsen und parametrischen Formen Pfade, die du Knoten für Knoten bearbeiten "
       "kannst. Die Parameter gehen verloren (Text, Radius, Schrift): mach es zuletzt.",
       ["in pfad umwandeln", "buchstaben eines textes bearbeiten", "text in kurven umwandeln",
        "wozu ist in pfad umwandeln"]),
    _s("cerchio", "Einen Kreis oder eine Ellipse zeichnen",
       "Werkzeug «Ellipse und Kreis» in der Werkzeugleiste (Taste E): Zieh im Arbeitsbereich und halte Umschalt für "
       "einen perfekten Kreis; mit Strg beginnt er in der Mitte. Für einen Kreis mit genauem Durchmesser gib oben "
       "dieselbe Breite und Höhe ein, oder Werkzeuge → «Form mit exakten Maßen erstellen».",
       ["kreis", "wie mache ich einen kreis", "wie zeichnet man einen kreis", "einen kreis machen",
        "einen kreis zeichnen", "wo ist der kreis", "ich brauche einen kreis", "perfekter kreis",
        "kreis mit 50 mm durchmesser", "eine runde form", "ellipse", "ein oval zeichnen", "oval"]),
    _s("misure", "Formen mit genauen Maßen",
       "Gib Breite und Höhe in die Felder oben ein (sie rechnen: 120/3, *2, 5cm) oder Werkzeuge → «Form mit exakten "
       "Maßen erstellen». Das Schloss hält die Proportionen.",
       ["ein rechteck 50 mal 30 zeichnen", "genaue masse", "auf eine genaue groesse bringen",
        "groesse in mm aendern", "proportionen beibehalten", "etwas skalieren", "einer form eine groesse geben",
        "groesse aendern", "auf ein mass vergroessern", "kleiner machen",
        "wenn ich ein mass aendere aendert sich das andere", "proportionen entsperren", "schloss der proportionen",
        "nur die breite aendern", "masse eines rechtecks aendern"]),
    _s("raggio", "Abgerundete Ecken",
       "Wähle ein Rechteck, Polygon oder einen Stern und gib in den Eigenschaften den «Eckenradius» ein; mit «Ein "
       "Radius für jede Ecke» rundest du sie einzeln ab. Bei einem Pfad: Werkzeug «Knoten bearbeiten» → «Ecke "
       "abrunden».",
       ["ecken abrunden", "eckenradius", "runde ecken", "eine ecke abschraegen", "eine seite eines rechtecks biegen",
        "eine gebogene seite machen", "verrunden"]),
    _s("blocca_gruppo", "Sperren oder gruppieren",
       "«Gruppieren» fasst die Auswahl zu einem Objekt zusammen («Gruppierung aufheben» macht es rückgängig); "
       "«Sperren» verhindert versehentliches Verschieben oder Bearbeiten («Entsperren» zum Zurückkehren).",
       ["gruppieren", "ein objekt sperren", "ich will es nicht versehentlich verschieben", "eine gruppe aufteilen"]),
    _s("importa", "Dateien importieren",
       "Datei → «Importieren» (oder in den Arbeitsbereich ziehen): SVG, DXF, Bilder, .lbrn2-Projekte. «Um 90° gedreht "
       "importieren» für Dateien, die andersherum gezeichnet sind.",
       ["ein svg importieren", "eine dxf oeffnen", "datei aus einem anderen laserprogramm oeffnen", "ein bild laden",
        "eine datei hineinziehen"]),
    _s("piano_ruotato", "Ein langes Bett waagerecht anzeigen",
       "In der geführten Maschineneinrichtung kannst du das Bett um 90° drehen (zum Beispiel ein Bett von "
       "400 × 920 waagerecht gesehen). Andersherum gezeichnete Dateien kommen mit «Um 90° gedreht importieren».",
       ["arbeitsbereich drehen", "das bett waagerecht sehen", "bett 400 mal 920", "gedrehtes bett"]),
    _s("schizzo", "Den Hintergrund aus einem Foto entfernen (Motiv)",
       "Nimm in «Foto vorbereiten» das Häkchen bei «Motiv automatisch finden» weg und wähle selbst mit dem Pinsel "
       "«Behalten», was bleiben soll.",
       ["die motivauswahl funktioniert nicht", "hintergrund aus einem foto entfernen", "das motiv freistellen",
        "nur einen teil des fotos behalten"]),
    _s("guardia", "Sicherheit: Flammen",
       "Laser → Sicherheit → «Flammenwächter» (standardmäßig aus): Mit einer Kamera, die auf das Bett schaut, hält es den Auftrag "
       "an, wenn es eine Flamme sieht. Das ist eine zusätzliche Hilfe: Lass den Laser nie allein.",
       ["wenn es brennt", "flamme beim schneiden", "brandschutz", "feueralarm"]),
    _s("backup", "Einstellungen der Steuerung verändert",
       "Laser → Maschinenkonfiguration → «Sicherungen der Steuerungseinstellungen»: FreeLaserCut speichert die Parameter ($$) selbst, und "
       "hier stellst du sie wieder her, wie sie waren.",
       ["ich habe die einstellungen der steuerung verstellt", "grbl parameter wiederherstellen",
        "sicherung der $$", "ich habe ein $ geaendert und es geht nicht mehr"]),
    _s("contorno", "Sehen, wo graviert wird (Rahmen)",
       "«Rahmen»: Der Kopf fährt vor dem Start mit ausgeschaltetem Laser (oder mit dem Glühwürmchen) den Umfang des "
       "Auftrags ab.",
       ["rahmen", "sehen wo er graviert", "umriss des auftrags", "umfang vor dem start", "rahmen abfahren"]),
    _s("homing_cosa", "Alarm oder Maschine gesperrt",
       "Mach eine «Referenzfahrt»: Der Kopf fährt zu den Endschaltern und setzt die Position auf null. «Maschine "
       "entsperren ($X)» löscht den Alarm ohne Referenzfahrt, nur wenn du weißt, wo der Kopf steht.",
       ["maschine im alarm", "alarm", "den laser entsperren", "der kopf bewegt sich nicht",
        "die pfeile bewegen den kopf nicht"]),
    _s("non_incide", "Ich drücke Start, aber er graviert nicht / der Laser feuert nicht",
       "Prüfe in dieser Reihenfolge: 1) der Laser ist verbunden (Laser-Reiter, «Verbinden»); 2) die Formen liegen auf "
       "einer Ebene mit Häkchen bei «Ausgabe» und Leistung nicht auf 0; 3) probier das Glühwürmchen: Siehst du den "
       "Punkt nicht, liegt das Problem an der Maschine (Lasermodul ausgeschaltet, Laserkabel abgezogen, Schutzkappe "
       "drauf); 4) bewegt sich der Kopf, hinterlässt aber keine Spur, erhöhe die Leistung oder fahr langsamer und "
       "prüfe den Fokus. Hilft das nicht: Hilfe → «Supportbericht senden».",
       ["ich druecke start und er graviert nicht", "er graviert nicht", "der laser geht nicht an",
        "der kopf bewegt sich brennt aber nicht", "der laser feuert nicht", "er markiert das holz nicht",
        "der laser faehrt den weg ab graviert aber nichts", "wenn ich den auftrag sende passiert nichts",
        "der laser ist beim auftrag aus", "der strahl startet nicht", "kannst du schauen warum er nicht graviert",
        "warum geht es nicht", "er faehrt den ganzen auftrag ohne zu brennen", "der laser gibt kein licht"]),
    _s("interfaccia", "Zurück zur klassischen Ansicht (oder zur Werkbank)",
       "Einstellungen → «Oberfläche» → «Klassisch (Menüs und Bedienfelder)» oder «Werkbank "
       "(Vollbild-Arbeitsbereich)». Gilt ab dem nächsten Start.",
       ["ich will die klassische ansicht", "zurueck zur alten oberflaeche", "der bildschirm hat sich geaendert",
        "werkbank oberflaeche", "werkbank entfernen", "menues wieder herstellen", "seltsamer neuer bildschirm",
        "oberflaeche wechseln", "ich sehe die menues oben nicht mehr", "klassischer modus"]),
    _s("colori", "Die Farben unten (Ebenen)",
       "Jede Farbe in der Leiste unten ist eine Ebene mit eigenen Einstellungen (Leistung, Geschwindigkeit, Füllung "
       "oder Linie). Klick auf eine Farbe: Die Auswahl geht auf diese Ebene, und neue Zeichnungen auch. T1 ist die "
       "Ebene der Hilfslinien, die nie graviert wird.",
       ["wozu sind die farben unten", "was sind die kleinen farbigen quadrate", "die farbleiste",
        "die farbe einer form aendern", "einen text auf eine andere ebene legen", "was bedeutet t1",
        "eine farbe zuweisen", "farben der ebenen"]),
    _s("livello_nuovo", "Eine neue Ebene anlegen oder die Farbe ändern (auch in der Werkbank)",
       "In der Werkbank, links in der Ebenenspalte: «+ Neue Ebene…» und eine Farbe wählen; ist eine Form ausgewählt, "
       "kommt sie auf diese Ebene, sonst entstehen die nächsten Zeichnungen dort. Die Farbe einer Form ändern: Form "
       "auswählen und auf die Farbe neben dem Namen der Ebene klicken, oder auf den Ebenen-Knopf in der Auswahlleiste, "
       "oder Rechtsklick und «Ebene» in der Mitte. In der klassischen Oberfläche: Form auswählen und unten in der "
       "Leiste auf eine Farbe klicken. In beiden: Bearbeiten → «Ebene wechseln (Farbe)…».",
       ["wie fuege ich eine ebene hinzu", "eine neue ebene anlegen",
        "ich kann keine neuen ebenen mit anderen farben anlegen", "ich kann nur auf der hellblauen ebene arbeiten",
        "ebene hinzufuegen", "neue ebene in der werkbank", "die farbe einer ebene aendern",
        "wo sind die farben der ebenen in der werkbank", "ich finde die farbigen ebenen quadrate nicht",
        "eine form auf eine andere ebene legen"]),
    _s("movimento", "Den Kopf bewegen: Pfeile, Schritt und Joystick",
       "Bedienfeld «Bewegung»: Die Pfeile bewegen den Kopf um den gewählten Schritt (0,1–100 mm); der «Joystick» "
       "bewegt ihn fortlaufend, solange du hältst und ziehst, weiter = schneller. Mit der Tastatur: die Pfeiltasten, "
       "Alt+1…5 für den Schritt. Dort findest du auch «Gehe zu» und die gespeicherten Positionen. Der Laser muss "
       "verbunden sein.",
       ["wie bewege ich den kopf", "wo sind die laserbewegungen", "joystick", "wie richte ich den joystick ein",
        "den laser von hand bewegen", "pfeile zum bewegen des kopfes", "jog", "pfeilschritt",
        "um ein zehntel bewegen", "den kopf an einen punkt fahren", "der kopf faehrt zu weit", "manuelle bewegung"]),
    _s("scatola", "Eine Box bauen",
       "FreeLaserCut hat keinen eigenen Box-Generator. Werkzeuge → «MakerHub-Werkzeuge» öffnet Forma Lab (ein "
       "externer Dienst, ein Konto ist nötig): Dort entwirfst du die Box und schickst sie an FreeLaserCut, und sie "
       "landet im Arbeitsbereich. Oder du importierst eine Box als SVG oder DXF. Dann «Verzahnungen an "
       "Materialstärke anpassen» für dein Material.",
       ["eine box erstellen", "box mit fingerzinken", "box", "box generator", "steckbox", "mach mir eine box",
        "schmuckkaestchen", "holzkiste"]),
    _s("galleria", "Die Galerie",
       "Datei → «FreeLaserCut-Galerie», um Projekte anderer zu sehen und herunterzuladen; «In der Galerie teilen», "
       "um deine zu veröffentlichen (die Projektnotizen werden nicht veröffentlicht).",
       ["wo ist die galerie", "projektgalerie", "ein projekt teilen", "projekte anderer nutzer",
        "meine arbeit veroeffentlichen", "fertige projekte herunterladen"]),
    _s("nomi_comandi", "Namen unter den Symbolen",
       "Einstellungen (oder Hilfe) → «Hilfestufe» → «Anfänger: Namen unter den Befehlen und Erklärungen».",
       ["namen unter die befehle", "beschriftung unter den symbolen", "ich verstehe die symbole nicht",
        "namen der knoepfe", "anfaengermodus", "befehlsbeschriftungen"]),
    _s("piani", "Eine Arbeitsplatte hinzufügen",
       "Bearbeiten → «Arbeitsplatten» → «Neue Arbeitsplatte» (oder «Platte duplizieren», um mit einer Kopie zu "
       "beginnen). Jede Platte ist ein eigener Auftrag mit derselben Maschine und denselben Ebenen: Während der "
       "Laser eine graviert, bereitest du die nächste vor. Die Objekte der anderen Platten erscheinen grau («Andere "
       "Platten anzeigen» zum Ausblenden).",
       ["wie fuege ich eine platte hinzu", "neue arbeitsplatte", "noch eine platte", "mehrere arbeitsplatten",
        "eine zweite platte erstellen", "den naechsten auftrag vorbereiten waehrend er graviert",
        "die platte duplizieren", "arbeitsplatten"]),
    _s("separa", "Gruppierung aufheben und Zerlegen",
       "Anordnen → «Gruppierung aufheben»: löst eine Gruppe auf, und bei einem Pfad aus mehreren Figuren gibt es eine "
       "Form pro Figur (Löcher bleiben bei ihrem Umriss). Bearbeiten → «Zerlegen»: trennt wirklich alles, auch die "
       "Löcher (ein O wird zu zwei Kreisen).",
       ["wo ist gruppierung aufheben", "trennen", "eine gruppe aufteilen", "einen pfad zerlegen",
        "buchstaben trennen", "formen loesen", "gruppierung aufheben macht nichts", "eine form in stuecke teilen"]),
    _s("modo_linea", "Eine Ebene auf Schneiden (oder Gravieren) entlang der Linie stellen",
       "Wähle in den Ebeneneinstellungen den Modus «Linie»: Der Laser folgt dem Umriss (ein Schnitt oder eine "
       "gravierte Linie). «Füllung» füllt dagegen das Innere mit Linien, «Bild» ist für Fotos. Zum Schneiden: hohe "
       "Leistung, niedrige Geschwindigkeit und bei Bedarf mehr «Durchgänge»; die richtigen Werte findest du mit dem "
       "«Materialtest».",
       ["wie stelle ich es auf eine schnittlinie", "entlang des umrisses schneiden", "linienmodus",
        "unterschied zwischen linie und fuellung", "der laser fuellt statt zu schneiden",
        "ich will schneiden nicht gravieren", "nur den umriss gravieren", "nur den rand machen", "modus der ebene",
        "schnitt einstellen"]),
    _s("tratteggio", "Gestrichelte Linie",
       "Ja, das geht: in den Ebeneneinstellungen («Alle Einstellungen»), Reiter Linie, «Gestrichelte Linie "
       "(Perforation)» ankreuzen und «Stück an» und «Stück aus» in mm wählen. Das ist für Faltlinien in Karton und für "
       "Linien zum Abreißen. Willst du nur, dass das Teil an der Platte hängen bleibt, gibt es gleich daneben "
       "«Haltestege (das Teil bleibt mit der Platte verbunden)».",
       ["gestrichelte linie", "eine unterbrochene linie machen", "gepunktete linie", "striche",
        "in strichen schneiden", "haltestege lassen", "das teil faellt heraus ich will dass es haengen bleibt",
        "karton zum falten perforieren", "abreisslinie", "perforation"]),
    _s("deforma", "Verzerren",
       "Bearbeiten → «Verzerren»: «Perspektivisch verzerren (4 Punkte)» mit vier Griffen an den Ecken, um eine "
       "Zeichnung an ein schiefes oder schräg gesehenes Teil anzupassen; «Mit Raster verzerren (16 Punkte)», um sie "
       "weich zu biegen (Fahnen, Wellen, gebogene Schrift). Eingabe oder Doppelklick wendet an, Esc bricht ab.",
       ["wie funktioniert verzerren", "eine zeichnung verzerren", "einen text biegen", "perspektive",
        "die zeichnung an ein schiefes teil anpassen", "fahneneffekt", "verformen", "ein bild schraegstellen",
        "wann ist verzerren nuetzlich"]),
    _s("puzzle", "Ein Puzzle machen",
       "Werkzeuge → «Fotopuzzle»: Wähle das Foto (und wenn du willst eine geschlossene Form als Umriss), die Größe "
       "und die Anzahl der Teile. FreeLaserCut zeichnet die ineinandergreifenden Teile, jedes Mal anders, und legt "
       "zwei Ebenen an: das Foto zum Gravieren und die Schnitte im Modus Linie.",
       ["wie mache ich ein puzzle", "puzzle aus einem foto", "ein puzzle erstellen", "puzzleteile",
        "puzzle in herzform"]),
    _s("scultura", "3D-Skulptur und Relief",
       "Zwei Wege, in Werkzeuge: «3D-Skulptur aus Modell» nimmt eine .stl- oder .obj-Datei (oder eine eingebaute) "
       "und schneidet sie in Schichten zum Kleben oder in Steckprofile; «3D-Relief auf Brett (im Test)» trägt das "
       "Brett schichtweise ab, aus einem Graustufenbild oder einem von oben gesehenen Modell, vorher mit einem "
       "Tiefentest.",
       ["eine 3d skulptur machen", "stl 3d modell", "objekt in scheiben", "3d relief", "holz schnitzen",
        "flachrelief", "tief in schichten gravieren", "3d modus", "obj datei"]),
    _s("fallo_tu", "Ich gebe dir die Maße, zeichnest du es?",
       "Für einfache Teile: Werkzeuge → «Form mit exakten Maßen erstellen» (Rechteck, Kreis, Polygon oder Form aus "
       "der Galerie, mit genauer Breite, Höhe und Mitte). Um kompliziertere Teile mit Worten zu beschreiben: Hilfe → "
       "«Mit Claude verbinden (MCP)» und im Chat fragen; den Laser startet immer ein Mensch.",
       ["wenn ich dir die masse gebe machst du es", "zeichne mir zwei teile", "mach mir eine form mit diesen massen",
        "kannst du es zeichnen", "erstell mir ein teil", "mach mir ein rechteck 10 mal 20", "zeichne es fuer mich"]),
    _s("webcam_pc", "Die Webcam des PCs geht von selbst an",
       "Das ist normal: Beim Start und beim Verbinden des Lasers sucht FreeLaserCut nach Kameras (am Bett oder am "
       "Kopf), und die Suche schaltet kurz auch die Webcam des PCs ein. Wenn du keine Kameras benutzt, wähle im "
       "Bedienfeld Kamera «Keine Kamera»: Das wird gespeichert und sie geht nicht mehr an. Mit ⟳ suchst du, wann "
       "immer du willst.",
       ["die webcam des pc geht an", "warum geht die webcam an", "das licht der webcam geht an wenn ich das programm oeffne",
        "das programm benutzt meine webcam", "die kamera des computers ausschalten", "webcam privatsphaere",
        "es soll die laptopkamera nicht benutzen"]),
    _s("passate_forma", "Bei mehreren Durchgängen geht er jeden Durchgang einzeln über alle Formen",
       "Standardmäßig fährt der Laser bei mehreren Durchgängen für jeden Durchgang alle Formen der Ebene ab. Soll er "
       "eine Form fertig machen (alle Durchgänge), bevor er zur nächsten geht: Ebeneneinstellungen («Alle "
       "Einstellungen»), Reiter Linie, «Alle Durchgänge auf einer Form, dann die nächste» ankreuzen. Löcher kommen "
       "weiterhin vor ihrem Umriss.",
       ["er macht einen durchgang auf allen loechern und faengt dann neu an",
        "alle durchgaenge auf einem loch bevor er zum naechsten geht",
        "der laser macht unnoetige runden bei mehreren durchgaengen",
        "ein teil fertig machen bevor er zum naechsten geht", "drei durchgaenge hintereinander auf demselben loch",
        "reihenfolge der durchgaenge", "durchgaenge form fuer form"]),
    _s("stessa_misura", "Mehreren Objekten dieselbe Breite oder Höhe geben",
       "Anordnen → «Gleiche Breite wie zuerst ausgewähltes Objekt» oder «Gleiche Höhe wie zuerst ausgewähltes "
       "Objekt»: Klick auf das Objekt mit der richtigen Größe, Umschalt+Klick auf die anderen, dann der Befehl. Das "
       "erste ändert sich nicht.",
       ["zwei objekte gleich breit machen", "gleiche breite", "gleiche hoehe",
        "gleiche groesse wie ein anderes objekt", "die groesse von einer form auf eine andere uebertragen",
        "zwei rechtecke gleich hoch machen"]),
]

# refs e «controlla» sono quelli della scheda italiana con lo stesso id
_IT = {s["id"]: s for s in schede_it.SCHEDE}
for _x in SCHEDE:
    _x["refs"] = list(_IT[_x["id"]]["refs"])
    if _IT[_x["id"]].get("controlla"):
        _x["controlla"] = True
del _x

DOMANDE_COMANDI = {
    "new": ["wie starte ich ein neues projekt", "leere seite", "alles loeschen und neu anfangen", "neue datei"],
    "open": ["ein gespeichertes projekt oeffnen", "die arbeit von gestern wieder oeffnen", "wo sind meine projekte",
             "projekt laden"],
    "new_window": ["zwei projekte gleichzeitig", "ein weiteres fenster oeffnen"],
    "open_in_window": ["ein projekt in einem anderen fenster oeffnen", "zwei projekte nebeneinander vergleichen"],
    "save": ["wie speichere ich", "das projekt speichern", "ich will meine arbeit nicht verlieren", "speichern"],
    "save_as": ["unter anderem namen speichern", "eine kopie des projekts machen", "speichern unter"],
    "gallery_share": ["mein projekt veroeffentlichen", "eine arbeit mit anderen teilen",
                      "meine zeichnung in die galerie stellen"],
    "gallery_open": ["fertige projekte zum herunterladen", "ideen zum gravieren", "wo finde ich kostenlose vorlagen",
                     "galerie"],
    "import": ["wie bringe ich ein foto ins programm", "ein bild laden", "ein svg oeffnen", "ein logo einfuegen",
               "eine dxf oeffnen", "eine zeichnung aus einer datei hinzufuegen", "ein pdf oeffnen", "importieren"],
    "import_rot": ["die zeichnung kommt gedreht herein", "gedreht importieren"],
    "export": ["als svg speichern", "fuer inkscape exportieren", "zeichnung exportieren"],
    "export_dxf": ["als dxf speichern", "fuer autocad exportieren", "nach dwg exportieren"],
    "save_gcode": ["den gcode speichern", "den auftrag auf einen usb stick", "nc datei", "ohne pc arbeiten"],
    "run_file": ["ich habe schon eine gcode datei wie sende ich sie", "einen gcode aus einem anderen programm ausfuehren"],
    "quit": ["das programm schliessen", "beenden"],
    "plate_new": ["eine platte hinzufuegen", "zweites arbeitsblatt", "mehrere auftraege im selben projekt"],
    "plate_next": ["zur naechsten platte", "zur anderen platte wechseln"],
    "plate_prev": ["zur vorherigen platte zurueck"],
    "plate_dup": ["eine ganze platte kopieren", "die platte mit allem duplizieren"],
    "plate_rename": ["der platte einen namen geben", "platte umbenennen"],
    "plate_overview": ["alle platten zusammen sehen", "uebersicht der platten"],
    "plate_delete": ["eine platte loeschen", "eine platte entfernen die ich nicht brauche"],
    "plate_ghosts": ["ich sehe die zeichnungen der anderen platte grau", "graue formen die man nicht auswaehlen kann"],
    "undo": ["zurueck", "das letzte rueckgaengig machen", "ich habe mich vertan wie gehe ich zurueck", "strg z"],
    "redo": ["wiederherstellen was ich rueckgaengig gemacht habe", "wiederholen"],
    "cut": ["ausschneiden und einfuegen", "in ein anderes projekt verschieben"],
    "copy": ["eine form kopieren", "kopieren und einfuegen"],
    "paste": ["einfuegen", "wo landet was ich einfuege"],
    "paste_in_place": ["an derselben stelle einfuegen", "einfuegen ohne zu verschieben"],
    "duplicate": ["eine kopie eines objekts machen", "duplizieren", "noch eins genauso machen"],
    "delete": ["ein objekt loeschen", "eine form entfernen", "einen text entfernen"],
    "select_all": ["alles auswaehlen", "alle objekte nehmen"],
    "invert_sel": ["alles ausser diesem auswaehlen", "auswahl umkehren"],
    "sel_open": ["die offenen linien finden", "formen die nicht geschlossen sind", "warum fuellt er die form nicht"],
    "sel_open_fill": ["die fuellung geht bei manchen formen nicht", "offene formen in der fuellung"],
    "sel_contained": ["auch die formen innen auswaehlen", "die loecher mit dem umriss nehmen"],
    "to_path": ["text in kurven umwandeln", "die buchstaben einzeln bearbeiten", "in pfad umwandeln"],
    "deform4": ["perspektivisch anpassen", "die zeichnung an ein schiefes teil anpassen"],
    "deform16": ["einen text biegen", "fahneneffekt", "weich verzerren"],
    "slots": ["die schlitze breiter machen", "die aussparungen sind zu eng"],
    "slots_thick": ["die box an dickeres holz anpassen", "ich habe die sperrholzstaerke gewechselt",
                    "die verzahnungen passen nicht"],
    "trace": ["ein foto in linien umwandeln", "vektorisieren", "vom bild zur schnittzeichnung",
              "den umriss eines jpg logos machen"],
    "photo": ["ein foto vor dem gravieren verbessern", "schoeneres foto auf holz", "fotokontrast",
              "ein portraet vorbereiten", "das foto wird dunkel"],
    "close_paths": ["eine offene form schliessen", "die linie schliesst nicht", "pfade schliessen"],
    "join": ["viele abschnitte verbinden", "die linien beruehren sich sind aber getrennt",
             "die teile einer dxf verbinden"],
    "node_join": ["zwei punkte verbinden", "zwei knoten zusammenfuehren"],
    "node_break": ["eine linie an einem punkt trennen", "eine geschlossene form oeffnen", "die linie hier schneiden"],
    "node_delete": ["einen punkt entfernen", "einen knoten loeschen"],
    "node_corner": ["eine spitze ecke machen", "eckpunkt"],
    "node_smooth": ["eine ecke glaetten", "glatte kurve an einem punkt"],
    "node_fillet": ["eine ecke eines pfads abrunden", "zwei linien verrunden"],
    "node_symmetric": ["gleiche griffe auf beiden seiten", "die griffe eines knotens symmetrisch machen"],
    "node_nohandles": ["die griffe eines knotens entfernen", "griffe einer kurve loeschen", "knoten ohne griffe"],
    "node_curve": ["einen geraden abschnitt kruemmen", "einer geraden linie griffe geben"],
    "node_insert": ["einen punkt zur linie hinzufuegen", "einen knoten einfuegen"],
    "node_mid": ["punkt in der mitte der linie", "die mitte einer seite finden"],
    "node_straight": ["eine kurve begradigen", "einen abschnitt gerade machen"],
    "node_cut_seg": ["ein stueck linie entfernen", "einen abschnitt loeschen"],
    "node_connect": ["zwei punkte mit einer linie verbinden", "eine linie zwischen zwei enden ziehen"],
    "break": ["in stuecke teilen", "die loecher von der form loesen", "zerlegen"],
    "reverse": ["die schnittrichtung aendern", "der laser schneidet falsch herum"],
    "duplicates": ["doppelte linien", "der laser faehrt zweimal dieselbe linie", "doppelte entfernen"],
    "offset": ["groesserer umriss um die form", "rand um einen text", "eine form um ein paar mm vergroessern",
               "einen rahmen darum machen", "versatz", "innerer umriss"],
    "laser_here": ["den laser an diesen punkt im arbeitsbereich fahren"],
    "simplify": ["zu viele knoten", "die zeichnung ist schwer", "zackige linien", "vereinfachen"],
    "lock": ["ein objekt sperren", "ich will es nicht versehentlich verschieben", "das hintergrundfoto festmachen"],
    "unlock": ["ein objekt entsperren", "ich kann eine gesperrte form nicht auswaehlen"],
    "group": ["gruppieren", "mehrere objekte zusammenhalten", "mehrere formen zusammen bewegen"],
    "ungroup": ["gruppierung aufheben", "eine gruppe aufteilen", "die buchstaben eines textes trennen"],
    "weld": ["buchstaben verbinden die sich beruehren", "die inneren linien entfernen", "verschmelzen"],
    "union": ["zwei formen vereinigen", "summe der formen"],
    "difference": ["mit einer form ein loch in eine andere machen", "abziehen", "ein herzfoermiges loch machen"],
    "intersection": ["nur den gemeinsamen teil behalten", "schnittmenge"],
    "xor": ["den ueberlappenden teil entfernen", "ausschliessen"],
    "crop_shape": ["eine zeichnung mit einer form schneiden", "nur den teil im kreis behalten"],
    "crop_bed": ["entfernen was ueber das bett hinausragt", "abschneiden was ausserhalb liegt"],
    "photo_clip": ["herzfoermiges foto", "ein foto mit einem stern zuschneiden", "rundes foto"],
    "photo_unclip": ["das ganze foto zurueckholen", "den fotozuschnitt entfernen"],
    "photo_cut_outline": ["um das foto schneiden", "schnittkontur des fotos"],
    "flip_h": ["spiegeln", "links und rechts tauschen", "gespiegelter text fuer glas"],
    "flip_v": ["auf den kopf stellen", "vertikal spiegeln"],
    "rot_cw": ["um 90 grad drehen", "das bild drehen"],
    "rot_ccw": ["andersherum drehen", "gegen den uhrzeigersinn drehen"],
    "align_left": ["linksbuendig ausrichten", "links in einer spalte"],
    "align_right": ["rechtsbuendig ausrichten"],
    "align_top": ["oben ausrichten", "alle oben in eine reihe"],
    "align_bottom": ["unten ausrichten", "alles auf dieselbe linie stellen"],
    "align_hcenter": ["von links nach rechts zentrieren", "einen text unter einer zeichnung zentrieren",
                      "horizontal zentrieren"],
    "align_vcenter": ["von oben nach unten zentrieren", "vertikal zentrieren"],
    "align_center": ["ein objekt in die mitte eines anderen", "den text im kreis zentrieren", "gleiche mittelpunkte"],
    "dist_h": ["gleicher abstand zwischen den objekten waagerecht", "gleichmaessig verteilen", "verteilen"],
    "dist_v": ["gleicher abstand senkrecht", "gleichmaessige reihen"],
    "same_w": ["gleiche breite", "zwei formen gleich machen"],
    "same_h": ["gleiche hoehe"],
    "tool:quota": ["zwei objekte 5 mm auseinander", "genauer abstand zwischen zwei formen", "abstand fest halten"],
    "ties_show": ["die festen abstaende sehen", "masse zwischen objekten"],
    "ties_clear": ["die festen abstaende entfernen", "verknuepfte objekte freigeben"],
    "grid_array": ["viele kopien in zeilen und spalten", "raster aus schluesselanhaengern", "20 mal wiederholen"],
    "circ_array": ["kopien im kreis", "um eine mitte anordnen", "blueten im kreis"],
    "along_path": ["eine form entlang einer linie wiederholen", "kopien entlang eines pfads"],
    "nest": ["weniger material verschwenden", "die teile auf der platte anordnen", "ein reststueck holz nutzen",
             "nesting"],
    "common_lines": ["die gemeinsame seite nur einmal schneiden", "beruehrende teile werden zweimal geschnitten"],
    "front": ["nach vorne bringen", "nach oben legen"],
    "back": ["nach hinten schicken", "unter die anderen formen legen"],
    "zoom_in": ["ansicht vergroessern", "zoomen"],
    "zoom_out": ["ansicht verkleinern", "mehr vom bett sehen"],
    "fit": ["das ganze bett sehen", "ich habe die zeichnung im arbeitsbereich verloren", "zurueck zur ganzen ansicht"],
    "fit_sel": ["auf das ausgewaehlte objekt zoomen"],
    "filled": ["die formen gefuellt sehen", "gefuellte vorschau"],
    "grid": ["das raster zeigen", "das raster ausblenden"],
    "snap_grid": ["am raster einrasten", "die form springt in schritten"],
    "snap_obj": ["an den anderen objekten einrasten", "magnet", "formen aneinander haften lassen"],
    "light_bed": ["weisses bett", "heller hintergrund"],
    "dither_prev": ["die punkte des fotos sehen", "wie das gravierte foto aussieht"],
    "show_trail": ["sehen wo er schon graviert hat", "laserspur"],
    "guides_show": ["hilfslinien", "lineal"],
    "guides_snap": ["an den hilfslinien einrasten"],
    "guides_add": ["eine hilfslinie auf ein genaues mass setzen"],
    "guides_clear": ["die hilfslinien entfernen"],
    "fav_bar": ["die leiste anpassen", "meine lieblingsbefehle dort ablegen", "einen knopf zur leiste hinzufuegen"],
    "clear_mosaic": ["das kamerafoto vom bett entfernen", "das mosaik entfernen"],
    "connect": ["den laser verbinden", "der laser verbindet sich nicht", "die maschine verbinden", "trennen"],
    "home": ["referenzfahrt", "den kopf nach hause schicken", "position nullen",
             "der kopf weiss nicht wo er ist", "homing"],
    "unlock_m": ["die maschine ist im alarm", "die maschine entsperren", "alarm", "alarmfehler"],
    "kb_goto0": ["den kopf zum ursprung zurueck", "zurueck auf null"],
    "kb_glow": ["den punkt einschalten", "kleines licht zum zielen", "sehen wohin der laser zeigt"],
    "kb_step_1": ["um ein zehntel bewegen", "kleiner pfeilschritt"],
    "frame": ["sehen wo er gravieren wird", "erst den umfang abfahren", "umriss", "rahmen"],
    "verify": ["den auftrag vor dem start pruefen", "den gcode pruefen"],
    "start": ["den auftrag starten", "die gravur starten", "wie fange ich mit dem gravieren an", "start"],
    "pause": ["pause", "kurz anhalten und weitermachen"],
    "stop": ["alles anhalten", "nothalt", "den laser sofort stoppen"],
    "preview": ["vorschau", "wie lange dauert es", "den auftrag simulieren", "geschaetzte zeit",
                "den weg des lasers sehen"],
    "materials": ["werte fuer holz", "welche leistung fuer sperrholz", "materialbibliothek",
                  "einstellungen fuer leder", "parameter fuer acryl", "geschwindigkeit fuer mdf"],
    "material_test": ["testraster", "leistungs und geschwindigkeitstest", "die richtigen werte finden"],
    "layers_as_default": ["meine ebenen fuer die naechsten projekte speichern", "standardebenen"],
    "layers_factory": ["die werksebenen zurueck", "originale ebenen"],
    "learned": ["gelernte materialien", "werte die das programm gelernt hat"],
    "scan_offset": ["versetzte kanten bei der gravur", "kammlinien", "bidirektionale korrektur"],
    "phone": ["vom handy steuern", "den auftrag auf dem handy sehen"],
    "board_backup": ["sicherung der steuerung", "die einstellungen des lasers wiederherstellen"],
    "fire_guard": ["brandschutz", "anhalten wenn es brennt", "flammenalarm"],
    "head_cam": ["von der kamera am kopf sehen", "kamera am laserkopf"],
    "head_cam_setup": ["die kamera kalibrieren", "die webcam einrichten", "die kamera ist nicht ausgerichtet",
                       "die kamera installieren"],
    "rotary": ["ein glas gravieren", "rotationsachse", "zylinder", "trinkflasche"],
    "k40_connect": ["die k40 verbinden", "m2 nano"],
    "identify": ["das programm erkennt meinen laser nicht", "die maschine erkennen",
                 "meine maschine ist nicht in der liste"],
    "autofocus": ["automatischer fokus", "z achse", "autofokus"],
    "serial_speed": ["baudrate", "geschwindigkeit der schnittstelle"],
    "profile_export": ["das maschinenprofil speichern", "die einstellungen einem freund geben"],
    "profile_import": ["ein maschinenprofil laden", "die einstellungen des lasers importieren"],
    "exact_shape": ["rechteck mit genauer groesse", "kreis 50 mm", "form mit den richtigen massen"],
    "code": ["qr code", "barcode", "qr code mit meiner webseite"],
    "relief": ["3d relief", "in schichten abtragen", "flachrelief"],
    "cook": ["free laser cook", "auf essen gravieren", "laser fuer essen"],
    "study_machine": ["die maschine studieren", "verstehen wie meine maschine funktioniert"],
    "print_cut": ["drucken und schneiden", "gedruckte aufkleber zum schneiden", "um einen druck schneiden"],
    "makerhub_site": ["makerhub werkzeuge", "box generator", "forma lab"],
    "makerhub_receive": ["zeichnungen von makerhub empfangen"],
    "sculpt": ["3d skulptur", "stl datei", "objekt in scheiben zum kleben"],
    "puzzle": ["ein puzzle machen", "puzzle mit einem foto"],
    "text_path": ["text im kreis", "gebogener text", "text auf einer linie"],
    "variables": ["die schilder nummerieren", "namen aus excel", "fortlaufende nummern", "automatisches datum"],
    "youtube": ["video tutorial", "videos auf youtube", "anschauen wie es geht"],
    "help_mode": ["was macht dieser knopf", "erklaerung der befehle"],
    "shortcuts": ["tastenkombinationen", "tastenkuerzel"],
    "about": ["welche version habe ich", "informationen zum programm"],
    "whats_new": ["was ist neu", "was hat sich in dieser version geaendert", "liste der aktualisierungen",
                  "versionshinweise", "changelog"],
    "thanks": ["danksagungen", "wer hat geholfen"],
    "kerf_test": ["schnittspalt messen", "wie breit ist der schnitt", "teile werden kleiner als die zeichnung",
                  "teile massgenau schneiden"],
    "avvertenze": ["sicherheitshinweise", "haftungsbeschränkung", "wer haftet für schäden",
                   "die akzeptierten bedingungen nochmals lesen"],
    "send_report": ["ein problem melden", "einen fehler senden", "support kontaktieren"],
    "rilevatore": ["den kopfsensor kalibrieren", "die rote linie des sensors", "kopf zu hoch oder zu tief"],
    "request_laser": ["mein laser ist nicht in der liste", "mein graviergeraet fehlt bei den modellen",
                      "einen neuen laser ins programm aufnehmen lassen"],
    "updates": ["das programm aktualisieren", "neue version", "gibt es ein update"],
    "help_beginner": ["anfaengermodus", "namen unter den symbolen"],
    "help_expert": ["die hilfebeschriftungen entfernen", "expertenmodus"],
    "setup_wizard": ["die maschine einrichten", "meinen laser das erste mal einrichten", "ecke der null",
                     "achsen umgekehrt"],
    "wifi_wizard": ["den laser ueber wlan verbinden", "ohne kabel"],
    "support": ["spenden", "das projekt unterstuetzen"],
    "claude": ["kuenstliche intelligenz verbinden", "claude"],
    "prefs": ["einstellungen", "allgemeine einstellungen", "die einheiten aendern", "zoll oder millimeter"],
    "tool:select": ["ein objekt auswaehlen", "eine form verschieben", "der pfeil zum auswaehlen"],
    "tool:nodes": ["die punkte einer form bearbeiten", "die knoten verschieben", "die form einer linie aendern"],
    "tool:trim": ["schere", "die stuecke zwischen den kreuzungen entfernen", "ueberstehende linien abschneiden"],
    "tool:line": ["eine linie zeichnen", "gerade linie", "kurve", "einen pfad zeichnen", "wie mache ich eine linie"],
    "tool:freehand": ["freihand zeichnen", "kritzeln"],
    "tool:rect": ["ein rechteck zeichnen", "quadrat"],
    "tool:ellipse": ["einen kreis zeichnen", "ellipse", "runde form", "oval"],
    "tool:polygon": ["sechseck", "polygon", "dreieck"],
    "tool:star": ["einen stern zeichnen"],
    "tool:special": ["herz", "pfeil", "zahnrad", "schild", "medaille", "fertige formen"],
    "tool:text": ["einen text schreiben", "eine schrift hinzufuegen", "die schriftart aendern", "schrift",
                  "einen namen schreiben"],
    "tool:measure": ["einen abstand messen", "massband", "wie lang ist es"],
    "tool:position": ["den kopf dorthin fahren wo ich klicke", "den laser mit einem klick auf das bett bewegen"],
    "project_notes": ["projektnotizen", "notizen schreiben"],
    "laser_pick": ["ich habe zwei laser", "laser wechseln", "die maschine waehlen"],
    "palette": ["einen befehl suchen", "ich finde einen befehl nicht"],
    "canvas": ["wie bewege ich mich im arbeitsbereich", "mit dem mausrad zoomen", "die ansicht verschieben"],
    "num:anchor": ["bezugspunkt", "von welcher ecke misst er"],
    "num:x": ["x position", "um 10 mm verschieben"],
    "num:w": ["die breite aendern", "eine genaue groesse geben", "auf ein mass skalieren"],
    "num:lock": ["wenn ich die breite aendere aendert sich die hoehe", "proportionen entsperren", "schloss"],
    "num:scale": ["um 50 prozent vergroessern", "in prozent skalieren"],
    "num:radius": ["abgerundete ecken", "eckenradius"],
    "num:corners": ["nur eine ecke abrunden"],
    "num:rot": ["um 45 grad drehen", "genauer winkel"],
    "num:layer": ["die farbe einer form aendern", "auf eine andere ebene verschieben"],
    "num:center": ["in die mitte des bettes setzen", "im arbeitsbereich zentrieren"],
    "layers:table": ["wozu sind ebenen", "was sind die farben", "die ebenen"],
    "layers:col:1": ["fuellung oder linie", "modus der ebene"],
    "layers:col:2": ["lasergeschwindigkeit", "schneller oder langsamer"],
    "layers:col:3": ["laserleistung", "die leistung erhoehen", "der laser ist zu schwach"],
    "layers:col:4": ["durchgaenge", "den schnitt mehrmals wiederholen"],
    "layers:col:5": ["eine ebene nicht gravieren", "eine ebene abschalten"],
    "layers:col:6": ["eine ebene ausblenden"],
    "layers:col:7": ["luftunterstuetzung", "die luft einschalten"],
    "layers:up": ["die reihenfolge der ebenen aendern"],
    "layers:select": ["alle formen einer farbe auswaehlen"],
    "layers:settings": ["erweiterte ebeneneinstellungen", "kerf", "overscan", "haltestege"],
    "layers:sort": ["schnitte zuletzt", "erst gravieren dann schneiden"],
    "cs:power_min": ["mindestleistung", "die weissen stellen des fotos werden verbrannt"],
    "cs:interval": ["zeilenabstand", "linien zu weit auseinander", "sichtbare linien in der fuellung", "dpi"],
    "cs:dither": ["bildmethode", "dithering", "jarvis", "stucki", "wie die grautoene dargestellt werden"],
}

# andere Wörter, dieselbe Sache (in der normalisierten Form: Kleinbuchstaben, ohne Umlaute, ß → ss)
SINONIMI = {
    "3d": "skulptur", "stl": "skulptur",
    "brennen": "gravieren", "brennt": "gravieren", "lasern": "gravieren", "lasert": "gravieren",
    "einbrennen": "gravieren", "markieren": "gravieren", "aetzen": "gravieren",
    "bild": "foto", "bilder": "foto", "fotos": "foto", "jpg": "foto", "jpeg": "foto", "png": "foto",
    "pcb": "platine", "leiterplatte": "platine", "cad": "dxf", "dwg": "dxf",
    "cam": "kamera", "webcam": "kamera", "camera": "kamera",
    "kompressor": "luft", "airassist": "luft", "pumpe": "luft",
    "baud": "schnittstelle", "baudrate": "schnittstelle",
    "wlan": "wifi", "wi": "wifi", "fi": "wifi", "kabellos": "wifi",
    "flc": "", "freelasercut": "", "laser": "", "programm": "", "software": "", "app": "",
    "pointer": "gluhwurmchen", "laserpointer": "gluhwurmchen", "homing": "referenzfahrt",
    "spiegelverkehrt": "spiegeln", "gespiegelt": "spiegeln",
    "skalieren": "grosse", "skalierung": "grosse", "masse": "grosse", "mass": "grosse",
    "verformen": "verzerren", "verzerrt": "verzerren", "schief": "verzerren",
    "rest": "reststuck", "reste": "reststuck", "abfall": "reststuck",
    "gepunktet": "gestrichelt", "bildschirm": "oberflache", "ui": "oberflache",
    "becher": "glas", "tasse": "glas", "arbeitsflache": "bett", "werkstuck": "teil",
}

PAROLE_VUOTE = [
    "a", "aber", "alle", "alles", "als", "also", "am", "an", "auch", "auf", "aus", "bei", "bin", "bis", "bitte",
    "da", "dabei", "damit", "dann", "das", "dass", "dein", "deine", "dem", "den", "der", "des", "die", "dies",
    "diese", "diesem", "diesen", "dieser", "dieses", "doch", "dort", "du", "durch", "ein", "eine", "einem", "einen",
    "einer", "eines", "er", "es", "etwas", "fur", "gibt", "habe", "haben", "hallo", "hat", "hier", "hilfe", "ich",
    "ihr", "im", "in", "ist", "ja", "jetzt", "kann", "kannst", "kein", "keine", "man", "mein", "meine", "meinem",
    "meinen", "meiner", "mich", "mir", "mit", "moglich", "muss", "nach", "nicht", "noch", "nur", "ob", "oder",
    "schon", "sein", "sich", "sie", "sind", "so", "soll", "sollte", "um", "und", "uns", "unter", "verdammt",
    "verflixt", "viel", "vom", "von", "vor", "war", "warum", "was", "weil", "welche", "welcher", "welches", "wenn",
    "wer", "werden", "wie", "will", "wir", "wird", "wo", "wurde", "zu", "zum", "zur", "danke", "befehl",
    "befehle", "funktion", "mach", "machen", "macht", "geht", "gehen", "bekomme", "bekommen", "finde", "finden",
    "brauche", "brauchen", "gut", "morgen", "fuer", "moeglich", "muesste",
]

_SUFFISSI = ("ungen", "ung", "ern", "en", "er", "es", "em", "e", "n", "s")


def radice(w):
    """La parola ridotta alla radice, alla buona: gravieren, graviere, graviert → gravier; Ebenen, Ebene → eben."""
    w = w.replace("ae", "a").replace("oe", "o").replace("ue", "u")  # «fuer» come «für» (già senza dieresi)
    if len(w) > 6 and w.endswith("iert"):
        return w[:-1]  # graviert → gravier(t) e gravieren → gravier: si incontrano qui sotto
    for suf in _SUFFISSI:
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


SPLIT = re.compile(r"\?|;|\. |\bausserdem\b|\bdann\b|\bauch\b(?= wie)| und (?=(?:wie|dann|auch|kann ich|warum|wo))")
# Wörter, die auf die Frage davor verweisen («und für Leder?», «trotzdem gravieren»)
SEGUITO = re.compile(r"\b(dasselbe|das gleiche|genauso|das hier|diese[sn]?|auch|stattdessen|trotzdem|immer noch|"
                     r"und wenn|und fur|und mit|und wie|und wo)\b|^und\b", re.I)
SFOGO = re.compile(r"\b(schei(ss|ß)\w*|mist\w*|verdammt\w*|verflixt\w*|kack\w*|mistding|blod\w*|blöd\w*|"
                   r"zum teufel|himmel|herrgott)\b", re.I)

# Ton: englische Ironie, nie gegen die Person
APERTURE_SFOGO = (
    "Tief durchatmen. Das Holz läuft nicht weg, und ich auch nicht.",
    "Ich verstehe den Frust: Manchmal würde ich mich auch gern aus- und wieder einschalten.",
    "Ich bewahre britische Haltung. Hier ist, was zu tun ist.",
    "Keine Sorge, beim Schreiben dieser Antwort kam kein Laser zu Schaden.",
    "Ich habe den Ton bemerkt. Ich tue so, als hätte ich ihn überhört, ganz Gentleman.",
    "Das Ausrufezeichen ist laut und deutlich angekommen. Zur Sache.",
    "Machen wir es so: Du holst dir einen Tee, und ich löse das Problem.",
)
APERTURE = ("", "", "", "Eine ausgezeichnete Frage, wenn ich das sagen darf.", "Ganz einfach, wenn man es weiß.",
            "Ah, ein Klassiker.")
APERTURE_NON_SO = (
    "Hier muss ich die weiße Fahne hissen: Ich habe keine sichere Antwort und erfinde lieber keine.",
    "Ich gestehe: Das weiß ich nicht. Lieber ein ehrliches «weiß ich nicht» als ein erfundenes Menü.",
    "So weit reicht mein Monokel nicht. Ich weiß es nicht, und ich rate nicht.",
)
APERTURE_FORSE = ("Ich bin nicht sicher, ob ich dich verstanden habe. Suchst du vielleicht eines davon:",
                  "Ich habe ein paar Ideen, frage aber lieber nach. Meintest du:")

MODELLI = ("wo ist {0}", "wie benutze ich {0}", "wozu ist {0}")

# die Rahmensätze: italienischer Satz des Programms → deutscher Satz
FRASI = {
    # schede dei comandi (motore.schede_comandi, lucio_ui.catalogo)
    "Dove: {0}. ": "Wo: {0}. ",
    " (tasto {0})": " (Taste {0})",
    "barra degli strumenti da disegno → «{0}»": "Zeichenwerkzeugleiste → «{0}»",
    "strumento «Modifica nodi», tasto destro su un nodo → «{0}»":
        "Werkzeug «Knoten bearbeiten», Rechtsklick auf einen Knoten → «{0}»",
    # «guardo io» (motore.controlla)
    "il laser non è collegato. Scheda Laser → «Collega».": "der Laser ist nicht verbunden. Laser-Reiter → «Verbinden».",
    "le forme stanno su {0}, che ha «Incidi» spento. Rimetti la spunta nella tabella dei Livelli.":
        "die Formen liegen auf {0}, wo «Ausgabe» aus ist. Setz das Häkchen in der Ebenentabelle wieder.",
    "sul piano non c'è niente da incidere.": "im Arbeitsbereich gibt es nichts zu gravieren.",
    "la potenza di {0} è a 0 %. Un laser molto zen, ma così non incide: alza la potenza.":
        "die Leistung von {0} steht auf 0 %. Ein sehr gelassener Laser, aber so graviert er nicht: Erhöhe die "
        "Leistung.",
    "ci sono forme fuori dal piano: spostale dentro, oppure usa «Solo gli oggetti selezionati».":
        "es gibt Formen außerhalb des Arbeitsbereichs: Schieb sie hinein oder nimm «Nur ausgewählte Objekte».",
    # pannello
    "Chiudi (Esc)": "Schließen (Esc)",
    "Scrivi la tua domanda, con parole tue…": "Schreib deine Frage, mit deinen eigenen Worten…",
    "Chiedi": "Fragen",
    "Lucio è un assistente automatico: risponde dalle schede di FreeLaserCut, non è una persona.":
        "Lucio ist ein automatischer Assistent: Er antwortet aus den Hilfekarten von FreeLaserCut, er ist kein Mensch.",
    "Buongiorno. Sono Lucio, testa laser a riposo e assistente di FreeLaserCut.<br>Chiedimi come si fa qualcosa, con parole "
    "tue: se la so te la mostro, se non la so te lo dico.":
        "Guten Tag. Ich bin Lucio, Laserkopf im Ruhestand und Assistent von FreeLaserCut.<br>Frag mich mit deinen eigenen "
        "Worten, wie etwas geht: Wenn ich es weiß, zeige ich es dir, wenn nicht, sage ich es dir.",
    "Allora questa mi manca. Riprova con altre parole, oppure usa «Cerca un comando» (Ctrl+F).":
        "Dann fehlt mir diese. Versuch es mit anderen Worten oder nimm «Befehl suchen» (Strg+F).",
    "Mi spiace, non era quella. Riprova con altre parole, oppure usa «Cerca un comando» (Ctrl+F).":
        "Tut mir leid, das war es nicht. Versuch es mit anderen Worten oder nimm «Befehl suchen» (Strg+F).",
    "Prova a dirlo con altre parole, oppure usa «Cerca un comando» (Ctrl+F).":
        "Versuch es mit anderen Worten oder nimm «Befehl suchen» (Strg+F).",
    "Nessuna di queste": "Keine davon",
    "Ti è stata utile?": "Hat es geholfen?",
    "Sì": "Ja",
    "👉 Mostrami": "👉 Zeig es mir",
    "<br><br><i>Lieto di essere stato utile.</i>": "<br><br><i>Freut mich, dass ich helfen konnte.</i>",
    "<br><br><i>Mentre il laser lavora non apro menu e non svolazzo: te lo mostro appena ha finito.</i>":
        "<br><br><i>Während der Laser arbeitet, öffne ich keine Menüs und fliege nicht herum: Ich zeige es dir, "
        "sobald er fertig ist.</i>",
    "<b>Ho dato un'occhiata io:</b> {0}<br><br><span style='color:gray'>Se non basta:</span> {1}":
        "<b>Ich habe selbst nachgesehen:</b> {0}<br><br><span style='color:gray'>Falls das nicht reicht:</span> {1}",
    # domanda anonima
    "✉ Manda la domanda a chi sviluppa (anonima)…": "✉ Frage an die Entwickler senden (anonym)…",
    "Mandare la domanda a chi sviluppa FreeLaserCut?": "Die Frage an die Entwickler von FreeLaserCut senden?",
    "La domanda parte <b>anonima</b>: nessun nome, nessun indirizzo, nessun file. Serve a insegnare a Lucio le "
    "risposte che ancora non sa. Non potremo risponderti di persona.":
        "Die Frage wird <b>anonym</b> gesendet: kein Name, keine Adresse, keine Datei. Sie hilft, Lucio die "
        "Antworten beizubringen, die er noch nicht kennt. Wir können dir nicht persönlich antworten.",
    "Questo è il testo che parte (lo puoi correggere):": "Das ist der Text, der gesendet wird (du kannst ihn ändern):",
    "Insieme partono solo: lingua (italiano), versione {0}, interfaccia {1}":
        "Mitgesendet wird nur: Sprache (Deutsch), Version {0}, Oberfläche {1}",
    ", le risposte che Lucio aveva proposto ({0})": ", die Antworten, die Lucio vorgeschlagen hatte ({0})",
    ", quella che hai scelto ({0})": ", die, die du gewählt hast ({0})",
    ".<br>Non scrivere nomi di persone, indirizzi o numeri di telefono.":
        ".<br>Schreib keine Namen von Personen, Adressen oder Telefonnummern.",
    "<a href='{0}#lucio'>Informativa sulla privacy</a>": "<a href='{0}#lucio'>Datenschutzhinweise</a>",
    "Non propormelo più": "Nicht mehr vorschlagen",
    "Manda": "Senden",
    "Non mandare": "Nicht senden",
    "Spedisco…": "Wird gesendet…",
    "Spedita, grazie. Alla prossima versione proverò a saperla.":
        "Gesendet, danke. Bis zur nächsten Version versuche ich, es zu wissen.",
    "Non sono riuscito a spedirla ({0}). Nessun dato è partito.":
        "Ich konnte sie nicht senden ({0}). Es wurden keine Daten gesendet.",
}

# ---------------------------------------------------------------- 0.23.11: dieselben Karten wie schede_it, gleiche Reihenfolge
SCHEDE += [
 {'id': 'porta_non_vista',
  'titolo': 'Der PC findet den Laser nicht (Kabel, USB-Treiber)',
  'risposta': "1) Nimm ein USB-Datenkabel: viele Kabel laden nur. 2) Schließ andere Programme, die den Laser benutzen: "
              "den Anschluss kann immer nur ein Programm belegen. 3) Laser → Maschinenkonfiguration → «Maschine erkennen…»: zeigt die Anschlüsse "
              "mit Chip und Treiber, und von dort installierst du einen USB-Treiber, den du auf dem PC hast (viele "
              "Gravierer haben den Chip CH340). Unter Linux muss der Benutzer in der Gruppe dialout sein.",
  'refs': ['H:identify', 'H:connect'],
  'domande': ['das programm sieht den com port nicht', 'der pc findet den laser nicht', 'der usb anschluss erscheint nicht',
              'kein com port', 'ch340 treiber', 'der laser wird nicht erkannt', 'keine anschluesse in der liste',
              'windows sieht den laser am usb nicht', 'der angeschlossene laser wird nicht gefunden']},
 {'id': 'ruotare',
  'titolo': 'Ein Objekt drehen',
  'risposta': "Wähl das Objekt aus und schreib die Grad in das Feld «Drehung (Grad)» der Maßleiste (positiv = gegen den "
              "Uhrzeigersinn), zum Beispiel 45. Für eine Vierteldrehung: Anordnen → «Um 90° im Uhrzeigersinn drehen» "
              "oder «Um 90° gegen den Uhrzeigersinn drehen».",
  'refs': ['H:num:rot', 'A:rot_cw', 'A:rot_ccw'],
  'domande': ['wie drehe ich ein objekt', 'die zeichnung drehen', 'den text um 45 grad drehen',
              'die zeichnung um 90 grad drehen', 'ein objekt drehen', 'drehung einer form', 'den text schraeg stellen',
              'die zeichnung auf die seite legen', 'schrift schief stellen']},
 {'id': 'recupero',
  'titolo': 'Ohne Speichern geschlossen: lässt es sich retten?',
  'risposta': "FreeLaserCut legt beim Arbeiten selbst eine Kopie an. Wenn es unsauber beendet wurde (Absturz, PC aus, "
              "Stromausfall), fragt es beim nächsten Start, ob du das automatisch gespeicherte Projekt wiederherstellen "
              "willst: antworte mit Ja und speichere es dann unter einem Namen. Hast du es selbst geschlossen und "
              "Nicht speichern gewählt, ist diese Kopie weg.",
  'refs': ['T:Vuoi recuperare il progetto salvato in automatico?'],
  'domande': ['ich habe ohne speichern geschlossen', 'wo sind die automatischen sicherungen',
              'ein nicht gespeichertes projekt wiederherstellen', 'der computer ist ausgegangen und die arbeit ist weg',
              'das programm ist abgestuerzt und die zeichnung ist weg', 'gibt es eine automatische speicherung',
              'projekt wiederherstellen', 'ich habe das projekt verloren']},
 {'id': 'area_lavoro',
  'titolo': 'Falscher Arbeitsbereich (Größe der Arbeitsfläche)',
  'risposta': "Laser → Maschinenkonfiguration → «Maschine erkennen…»: unten steht «Arbeitsbereich», Breite × Höhe in mm; mit verbundenem Laser "
              "liest FreeLaserCut ihn auch aus der Steuerung. Wählst du dein Modell in der geführten Einrichtung "
              "(Einstellungen → «Geführte Maschineneinrichtung…»), kommt der Bereich von selbst.",
  'refs': ['H:identify', 'T:Area di lavoro', 'H:setup_wizard'],
  'domande': ['wie stelle ich den arbeitsbereich ein', 'groesse der arbeitsflaeche aendern',
              'die flaeche am bildschirm ist kleiner als mein laser', 'groesse des arbeitsbereichs',
              'mein laser ist 400x400 aber das programm zeigt weniger', 'groesse der maschine einstellen',
              'die arbeitsflaeche ist zu klein', 'falscher gravierbereich', 'meine maschine ist 300x200 aber die flaeche ist anders']},
 {'id': 'senza_finecorsa',
  'titolo': 'Laser ohne Endschalter (keine Referenzfahrt)',
  'risposta': "Ohne Endschalter gibt es keine «Referenzfahrt». Die Steuerung nimmt als 0 den Punkt, an dem der Kopf "
              "beim Einschalten steht: schieb den Kopf vor dem Einschalten von Hand in die Ecke der 0. Oder wähl im "
              "Laser-Reiter als Start «Aktuelle Position des Laserkopfs» und fahr den Kopf dorthin, wo du anfangen "
              "willst. Kommt ein Alarm: «Maschine entsperren ($X)».",
  'refs': ['H:home', 'T:Posizione attuale della testa', 'A:unlock_m'],
  'domande': ['mein laser hat keine endschalter', 'mein laser kann keine referenzfahrt', 'maschine ohne endschalter',
              'keine endschalter was tun', 'nullpunkt ohne referenzfahrt setzen', 'mein laser macht kein homing']},
 {'id': 'allarmi_errori',
  'titolo': 'ALARM und error mit einer Nummer',
  'risposta': "FreeLaserCut schreibt daneben, was die Nummer bedeutet. Die häufigsten: ALARM:1 Endschalter während der "
              "Bewegung ausgelöst (neue Referenzfahrt); ALARM:2 ein Befehl geht über den Arbeitsbereich hinaus "
              "(Zeichnung außerhalb der Fläche oder falscher Startpunkt); ALARM:8 und 9 Referenzfahrt gescheitert "
              "(Endschalter nicht frei oder nicht gefunden: prüf die Kabel der Endschalter); error:9 Maschine durch "
              "einen Alarm gesperrt («Maschine entsperren ($X)» oder «Referenzfahrt»); error:15 Pfeilbewegung über den "
              "Arbeitsbereich hinaus.",
  'refs': ['H:home', 'A:unlock_m', 'T:Bloccato da allarme', 'T:Jog oltre l'],
  'domande': ['was bedeutet alarm 2', 'was ist fehler 9', 'ich bekomme error 15', 'alarm 1 erscheint',
              'alarm 9 referenzfahrt', 'was bedeutet alarm', 'error 9', 'fehlercode der maschine', 'alarm 8',
              'soft limits', 'fehler der steuerung mit nummer']},
 {'id': 'sistemi',
  'titolo': 'Windows, Mac und Linux',
  'risposta': "FreeLaserCut gibt es für Windows, für Linux (AppImage) und als Vorschau für den Mac, Apple Silicon und "
              "Intel: der Mac braucht macOS 14.4 oder neuer. Herunterladen auf der Releases-Seite des Projekts. Unter "
              "Linux und auf dem Mac machen die Tests mit einem echten Laser die Leute, die es benutzen: Probleme "
              "meldest du mit Hilfe → «Supportbericht senden…».",
  'refs': ['H:linux_info', 'H:send_report'],
  'domande': ['laeuft es auf dem mac', 'laeuft es unter linux', 'gibt es eine macbook version',
              'laeuft es unter ubuntu', 'version fuer apple', 'kann ich es auf dem mac installieren',
              'laeuft es auf dem raspberry', 'welche betriebssysteme']},
 {'id': 'gratis',
  'titolo': 'Ist es kostenlos? Wer hat es gemacht?',
  'risposta': "Ja: FreeLaserCut ist kostenlos und quelloffen, vollständig, ohne Abo. Wer möchte, kann spenden (Hilfe "
              "→ «FreeLaserCut unterstützen…»), das schaltet nichts frei. Version, Autor und Lizenzen: Hilfe → «Über "
              "FreeLaserCut»; wer geholfen hat, steht unter Hilfe → «Danksagungen».",
  'refs': ['A:support', 'A:about', 'A:thanks'],
  'domande': ['ist das programm kostenlos', 'was kostet das programm', 'ist es kostenpflichtig',
              'wer hat das programm gemacht', 'brauche ich eine lizenz', 'gibt es ein abo', 'wer ist der autor',
              'muss ich etwas bezahlen']},
 {'id': 'tema',
  'titolo': 'Dunkles oder helles Design',
  'risposta': "Einstellungen → «Erscheinungsbild» → «Dunkles Design», «Helles Design» oder «Wie Windows (hell oder "
              "dunkel)»: gilt ab dem nächsten Start. Nur den Hintergrund der Arbeitsfläche änderst du mit Ansicht → "
              "«Heller Arbeitsbereich».",
  'refs': ['T:Tema scuro', 'A:light_bed'],
  'domande': ['wie stelle ich das dunkle design ein', 'schwarzer hintergrund fuer das programm', 'dunkelmodus',
              'helles design', 'farben des programms aendern', 'das programm ist zu dunkel']},
 {'id': 'lavoro_lungo',
  'titolo': 'Der Auftrag dauert zu lange',
  'risposta': "1) Die Geschwindigkeit ist in mm/min: 6000 mm/min sind 100 mm/s; eine aus Versehen kleine Zahl bremst "
              "alles. 2) Bei Füllungen halbiert ein größerer «Zeilenabstand» (zum Beispiel 0,1 statt 0,05 mm) die "
              "Zeilen. 3) «Bidirektional» graviert auch auf dem Rückweg. Die erwartete Zeit siehst du vor dem Start in "
              "«Vorschau…».",
  'refs': ['H:cs:interval', 'T:Bidirezionale', 'A:preview'],
  'domande': ['der auftrag ist sehr langsam', 'wie mache ich den auftrag schneller', 'es dauert stunden',
              'die fuellung ist zu langsam', 'gravierzeit verkuerzen', 'er graviert zu langsam',
              'der auftrag dauert zu lange', 'das foto dauert ewig']},
 {'id': 'misure_sbagliate',
  'titolo': 'Das gravierte Teil hat nicht die richtigen Maße',
  'risposta': "Prüf es zuerst am Bildschirm mit dem Werkzeug «Messen». Ist es schon dort falsch, kommt es aus der Datei "
              "(SVGs können in einem anderen Maßstab ankommen): korrigier es mit Breite und Höhe und geschlossenem "
              "Schloss. Stimmt es am Bildschirm, aber nicht auf dem Holz, hat die Steuerung falsche Schritte pro mm "
              "($100 für X, $101 für Y): Das korrigierst du mit Laser → Maschinenkonfiguration → «Achsen kalibrieren…». Beim Schneiden nimmt der Strahl ein paar Zehntel "
              "Millimeter weg: für genaue Steckverbindungen hilft «Formen versetzen…».",
  'refs': ['H:tool:measure', 'H:num:lock', 'A:axis_calib', 'A:offset'],
  'domande': ['die masse stimmen nicht', 'die zeichnung wird kleiner als erwartet',
              'der gravierte kreis hat 48 statt 50', 'das geschnittene teil ist kleiner', 'die masse auf dem holz sind falsch',
              'die zeichnung wird groesser', 'schritte pro mm', 'importiertes svg ist winzig',
              'die box passt nicht zusammen die teile sind kleiner']},
 {'id': 'materiali',
  'titolo': 'Welche Materialien man gravieren oder schneiden kann',
  'risposta': "Nie PVC, Vinyl, Kunstleder oder synthetisches Gummi: beim Verbrennen entstehen giftige, ätzende Gase, "
              "auch schlecht für die Maschine. Mit einem Diodenlaser: Holz, Sperrholz, Karton, Papier, Kork, echtes "
              "Leder und dunkles oder farbiges Acryl ja; klares Acryl nein (das Licht geht hindurch). Glas und blankes "
              "Metall markiert eine Diode nicht: Glas deckst du mit Farbe oder Klebeband ab, Stahl mit einem "
              "Markierspray; eloxiertes oder lackiertes Aluminium lässt sich gravieren. Schiefer und dunkler Stein "
              "gravieren gut. Die richtigen Werte findest du mit dem «Materialtest».",
  'refs': ['A:material_test'],
  'domande': ['kann ich pvc schneiden', 'kann ich leder gravieren', 'kann ich plexiglas schneiden', 'kann ich glas gravieren',
              'kann ich metall gravieren', 'kann man stahl gravieren', 'klares acryl schneidet nicht',
              'kann ich kunstleder gravieren', 'welche materialien kann ich nehmen', 'wie graviere ich eine glasflasche',
              'gefaehrliche materialien', 'pvc hartschaum', 'kann man marmor gravieren', 'gummi schneiden',
              'stein gravieren']},
 {'id': 'bordi_bruciati',
  'titolo': 'Verbrannte oder schwarze Ränder',
  'risposta': "Schalte in der Ebene die Luft ein (Spalte «Luft»): sie löscht die Flamme und nimmt den Rauch mit. Dann "
              "mehr Geschwindigkeit und weniger Leistung, auch mit mehreren leichten Durchgängen; die Werte findest du "
              "mit dem «Materialtest». Auf Holz hilft Malerkrepp obendrauf, das du danach abziehst. Prüf auch den "
              "Fokus: unscharf wird die Spur breiter und brennt.",
  'refs': ['H:layers:col:7', 'A:material_test'],
  'domande': ['das holz verbrennt an den raendern', 'die schnittkanten sind schwarz', 'verbrannte raender',
              'das holz wird um die buchstaben schwarz', 'schwarze ringe um die gravur', 'der schnitt ist ganz verbrannt']},
 {'id': 'fumo',
  'titolo': 'Zu viel Rauch',
  'risposta': "Der Rauch muss nach draußen: eine Absaugung oder ein offenes Fenster, nie ein geschlossener Raum. Luft am "
              "Kopf (Spalte «Luft» der Ebene) hält Linse und Werkstück sauber. Viel schwarzer Rauch heißt meistens zu "
              "viel Leistung oder zu wenig Geschwindigkeit. Gibt das Material gelben Rauch oder stechenden Geruch ab, "
              "hör auf: es kann ein Kunststoff sein, der nicht gelasert werden darf.",
  'refs': ['H:layers:col:7'],
  'domande': ['es gibt zu viel rauch', 'es raucht sehr stark', 'der rauch verschmutzt das holz', 'rauchabsaugung',
              'es riecht verbrannt', 'schwarzer rauch kommt raus', 'der raum fuellt sich mit rauch']},
 {'id': 'scatti_lavoro',
  'titolo': 'Der Kopf ruckelt während des Auftrags',
  'risposta': "Das passiert öfter bei schnellen Fotos und Füllungen: viele kurze Befehle kommen schneller bei der "
              "Steuerung an, als sie sie aufnehmen kann. Versuch etwas weniger Geschwindigkeit oder einen größeren "
              "«Zeilenabstand» und, wenn du im WLAN bist, das USB-Kabel. Schick gleich nach einem ruckelnden Auftrag "
              "einen Bericht (Hilfe → «Supportbericht senden…»): darin steckt die Aufzeichnung des Sendens, die uns "
              "zeigt, wo es gehakt hat.",
  'refs': ['H:cs:interval', 'H:send_report'],
  'domande': ['der laser ruckelt', 'beim foto haelt der kopf an und faehrt wieder los', 'der auftrag ruckelt',
              'der kopf stoppt und faehrt wieder an', 'er haelt ab und zu kurz an', 'ruckelnde gravur',
              'der kopf haelt bei jeder zeile an']},
 {'id': 'salva_materiale',
  'titolo': 'Die Werte eines Materials speichern',
  'risposta': "Im «Materialtest» das beste Quadrat wählen, dann «In Bibliothek speichern». Oder Laser → "
              "Materialien → «Materialbibliothek…»: Werte einstellen und «Als eigenen Eintrag speichern» drücken. Danach wählst du "
              "das Material und wendest es mit einem Klick auf die Ebene an.",
  'refs': ['A:material_test', 'A:materials', 'T:Salva in libreria', 'T:Salva come voce mia'],
  'domande': ['wie speichere ich die einstellungen eines materials', 'wie speichere ich die werte aus dem test',
              'wie kommt mein material in die bibliothek', 'wo sind die materialeinstellungen',
              'leistung und geschwindigkeit eines materials merken', 'ein material hinzufuegen']},
]

# weitere Arten zu fragen für vorhandene Karten (wie _PIU_DOMANDE_0_23_11 in schede_it)
_PIU_DOMANDE_0_23_11 = {
    'piani': ['das projekt auf mehrere bogen aufteilen', 'kleiner arbeitsbereich das projekt passt nicht',
              'muss ich mehrere dateien machen', 'projekt groesser als die arbeitsflaeche',
              'die teile passen nicht alle auf die flaeche', 'mehrere bogen im selben projekt',
              'den auftrag auf mehrere brettchen aufteilen', 'mehrere platten in einer datei',
              'die zeichnung passt nicht in den arbeitsbereich', 'das projekt passt nicht in den laser wie teile ich es'],
    'contorno': ['wie fahre ich vor dem gravieren den umriss ab', 'vor dem gravieren den rand abfahren',
                 'die grenzen des auftrags auf dem holz sehen'],
    'testo_curvo': ['wie biege ich eine schrift', 'auf einen kreis schreiben', 'gebogene schrift', 'text krumm machen'],
    'homing': ['der kopf faehrt in die andere richtung', 'der kopf faehrt falsch herum'],
    'homing_cosa': ['wie entsperre ich die maschine', 'die maschine ist gesperrt'],
    'calibra_camera': ['die kamera stimmt nicht mit dem gravierten punkt ueberein', 'das kamerabild ist verschoben'],
    'solo_una_parte': ['wie graviere ich nur einen teil der zeichnung'],
    'scultura': ['wie graviere ich in 3d', '3d gravur'],
    'direzione_scansione': ['wie mache ich eine kreuzschraffur', 'kreuzschraffur fuellung'],
    'modo_linea': ['wie fuelle ich eine schrift', 'eine form fuellen', 'den text fuellen'],
    'schizzo': ['wie entferne ich den hintergrund eines fotos', 'fotohintergrund loeschen'],
    'partenza': ['den laser dort starten wo der kopf steht'],
    'importa': ['wie importiere ich ein svg', 'ein svg importieren'],
    'gcode': ['die gcode datei exportieren'],
    'specchio': ['die rueckseite von acryl gravieren'],
    'non_incide': ['der laser startet nicht', 'nichts startet'],
}
for _s in SCHEDE:
    if _s['id'] in _PIU_DOMANDE_0_23_11:
        _s['domande'] = list(_s['domande']) + _PIU_DOMANDE_0_23_11[_s['id']]

for _k, _q in {
    'difference': ['eine form von einer anderen abziehen', 'ein loch in eine form machen',
                   'eine form aus einer anderen ausschneiden', 'loch in der mitte eines kreises'],
    'offset': ['umriss um eine zeichnung', 'rand um die zeichnung in festem abstand'],
    'fav_bar': ['einen befehl zur leiste hinzufuegen', 'obere leiste anpassen'],
    'guides_show': ['eine hilfslinie setzen', 'bezugslinien'],
    'guides_add': ['hilfslinie bei 50 mm', 'hilfslinie an einer genauen stelle'],
    'layers:select': ['die objekte einer ebene auswaehlen', 'alle formen einer farbe auswaehlen',
                      'nur die roten schriften auswaehlen'],
    'select_all': ['wie waehle ich alles aus'],
    'node_delete': ['einen knoten loeschen', 'einen knoten entfernen', 'einen punkt der kurve loeschen'],
    'close_paths': ['einen offenen pfad schliessen', 'die form ist nicht geschlossen'],
    'duplicates': ['doppelte linien entfernen', 'uebereinanderliegende linien'],
    'fire_guard': ['den laser vor flammen schuetzen'],
    'num:x': ['die zeichnung an eine genaue stelle schieben'],
}.items():
    DOMANDE_COMANDI[_k] = list(DOMANDE_COMANDI.get(_k, [])) + _q

# 0.23.11: Google Drive für alle und Parkposition nach der Referenzfahrt (gleiche Reihenfolge wie schede_it)
SCHEDE += [
 {'id': 'google_drive',
  'titolo': 'Auf Google Drive öffnen und speichern',
  'risposta': "Datei → «Von Google Drive öffnen…» oder «Auf Google Drive speichern…». Beim ersten Mal öffnet sich der "
              "Browser: Wähl dein Konto und stimm zu. FreeLaserCut sieht nur die Dateien, die es selbst anlegt oder die "
              "du ihm zeigst, nicht den Rest deines Drive. Dann wählst du Ordner und Datei im Drive-Fenster.",
  'refs': ['A:drive_open', 'A:drive_save'],
  'domande': ['wie speichere ich auf google drive', 'eine datei von google drive oeffnen', 'projekt in der cloud speichern',
              'google drive verbinden', 'mein drive', 'projekt online speichern', 'google drive wird nicht angezeigt']},
 {'id': 'parcheggio',
  'titolo': 'Wohin der Kopf nach der Referenzfahrt fährt',
  'risposta': "Reiter Maschine → «Nach der Referenzfahrt»: eine der vier Ecken, die Mitte oder «der Kopf bleibt, "
              "wo er ist». Gilt für die Referenzfahrt über den Knopf. Nützlich, wenn die Kamera im Deckel sitzt wie beim "
              "Falcon A1: Der Kopf verdeckt die Fläche nicht.",
  'refs': ["T:Dopo l'homing", 'A:home'],
  'domande': ['nach der referenzfahrt steht der kopf vor der kamera', 'kopf nach der referenzfahrt parken',
              'der kopf verdeckt die kamera', 'kopf nach der referenzfahrt wegfahren', 'wohin faehrt der kopf nach dem homing',
              'falcon a1 kopf hinten links']},
]

# 0.23.12: Neues in dieser Version (gleiche Reihenfolge wie schede_it)
SCHEDE += [
 {'id': 'importa_progetto',
  'titolo': 'Ein Projekt in ein anderes einfügen',
  'risposta': "Datei → «Importieren…» (oder die Datei auf die Fläche ziehen) nimmt auch .flcut-Projekte an. Ist schon "
              "eine Zeichnung offen, kommen die Formen der Datei mit ihren Ebenen und Einstellungen dazu, und ein "
              "einziges Rückgängig entfernt sie. Hat eine Ebene hier andere Einstellungen, gehen die importierten "
              "Formen auf eine freie Ebene mit ihren eigenen. Bei leerem Projekt wird die Datei als Projekt geöffnet.",
  'refs': ['A:import'],
  'domande': ['ein projekt in ein anderes importieren', 'zwei projekte zusammenfuehren', 'eine flcut datei zur offenen zeichnung hinzufuegen',
              'formen aus einem anderen projekt kopieren', 'zwei flcut dateien zusammenlegen',
              'ein projekt oeffnen ohne das aktuelle zu verlieren']},
 {'id': 'livello_in_incisione',
  'titolo': 'Welche Ebene gerade graviert wird',
  'risposta': "Während des Auftrags markiert im Ebenen-Panel ein kleiner oranger Laser die Ebene, die gerade graviert "
              "wird, und ein Haken die fertigen. Die Statusleiste nennt die Ebene und wie weit du bist (zum Beispiel "
              "Ebene 2 von 3). Nach dem Auftrag bleiben die Haken, bis du die Zeichnung anfasst.",
  'refs': ['T:In incisione adesso', 'T:Già inciso in questo lavoro'],
  'domande': ['welche ebene wird gerade graviert', 'bei welcher ebene ist der auftrag', 'was bedeutet der haken bei den ebenen',
              'das orange symbol im ebenen panel', 'wie viele ebenen fehlen noch']},
 {'id': 'motori_calibrazione',
  'titolo': 'Motoren beim Kalibrieren bestromt lassen',
  'risposta': "Bei manchen Maschinen nimmt die Platine den Motoren den Strom, während der Kopf still auf das Foto wartet, "
              "und Kabel oder Luftschlauch können ihn verschieben: Was danach graviert wird, liegt falsch. Macht deine "
              "Platine das, zeigen die Kamerakalibrierungen das Kästchen «Motoren beim Kalibrieren bestromt lassen», "
              "schon angehakt. Am Ende ist die Platine wieder wie vorher, auch nach einem Stopp.",
  'refs': ['T:Tieni alimentati i motori durante la calibrazione'],
  'domande': ['die kalibrierscheiben werden verschoben graviert', 'der kopf verschiebt sich im stillstand',
              'die motoren schalten im stillstand ab', 'wozu dient motoren bestromt lassen',
              'kamerakalibrierung mit reihen immer weiter unten', 'motoren ohne strom bei der kalibrierung']},
]

# 0.23.13 (lotto del 7/12): Fragen an Lucio ohne Antwort (LUCIO-20261206-1518-DE1C, -1750-348A)
SCHEDE += [
 {'id': 'telecamera_da_comprare',
  'titolo': 'Welche Kamera kaufen, um den Arbeitsbereich zu sehen',
  'risposta': "Fast jede USB-Webcam, die ohne Zusatzsoftware funktioniert (der Computer erkennt sie als normale "
              "Webcam), ist geeignet; besser Full HD (1920 × 1080) und Weitwinkel, denn sie muss den ganzen "
              "Arbeitsbereich sehen. Es gibt keinen Schaltplan: Das USB-Kabel genügt. Befestige sie über dem "
              "Arbeitsbereich, fest und gerade, immer in derselben Höhe. Dann wähle sie im Kamera-Panel unter "
              "«Arbeitsbereichskamera (Blick von oben)» und drücke ◎ Automatisch kalibrieren. Zum Ausprobieren ohne "
              "Kosten gibt es das Smartphone: «📱 Foto des Arbeitsbereichs vom Smartphone».",
  'refs': ["T:Telecamera del piano (guarda dall'alto)", 'T:📱 Foto del piano dal telefono',
           'T:◎  Calibra automaticamente'],
  'domande': ['welche kamera empfiehlst du zum kaufen', 'welche webcam für den laser kaufen',
              'günstige kamera für den arbeitsbereich', 'wie schließe ich eine kamera an den laser an',
              'schaltplan für die kamera', 'welche kamera brauche ich für FreeLaserCut',
              'empfiehl mir eine günstige webcam']},
]
for _sc in SCHEDE:
    if _sc['id'] == 'colori':
        _sc['domande'] = _sc['domande'] + ['wie gebe ich einem auftrag verschiedene ebenen',
                                           'mehrere ebenen im selben auftrag verwenden',
                                           'wie weise ich einer form eine ebene zu',
                                           'verschiedene leistungen für verschiedene teile der zeichnung']

# 0.23.13: novità di questa versione (stesso ordine in schede_it e schede_en)
SCHEDE += [
 {'id': 'test_materiale_scritte',
  'titolo': 'Materialtest: kleinere Schrift, Notizen und Rahmen',
  'risposta': "Unter Laser → Materialien → «Materialtest…»: «Schrifthöhe» verkleinert Zahlen, Titel und Abstände (mit kleinen "
              "Quadraten braucht der Test weniger Material); «Notizen» graviert eine Zeile unter dem Titel (Material, "
              "Datum, Einstellungen). Wenn du «Test mit einem Rahmen ausschneiden» ankreuzt, stellst du in der Zeile "
              "«Rahmen» Leistung, Geschwindigkeit und Durchgänge des Schnitts ein. Höhe und Rahmen bleiben für den "
              "nächsten Test.",
  'refs': ['H:material_test', 'T:Altezza delle scritte', 'T:Note', 'T:Ritaglia il test con una cornice', 'T:Cornice'],
  'domande': ['die schrift des materialtests ist zu groß', 'die zahlen des tests verkleinern', 'kleinerer materialtest',
              'eine notiz auf den materialtest schreiben', 'der rahmen des tests schneidet nicht durch',
              'durchgänge des testrahmens', 'leistung des rahmens beim materialtest']},
 {'id': 'camera_coperchio',
  'titolo': 'Die Deckelkamera ist keine Kopfkamera',
  'risposta': "Eine Kamera am Deckel oder über dem Arbeitsbereich (wie die des Creality Falcon A1) sieht den "
              "Arbeitsbereich, ohne sich zu bewegen: Wähle sie im Kamera-Panel unter «Arbeitsbereichskamera (Blick von "
              "oben)» und drücke ◎ Automatisch kalibrieren. Die Kopfkamera ist nur die am Laserkopf montierte, die "
              "sich mit ihm bewegt: Kalibrierst du eine stillstehende Kamera als Kopfkamera, schlägt die Kalibrierung "
              "fehl und die Meldung sagt es.",
  'refs': ["T:Telecamera del piano (guarda dall'alto)", 'T:◎  Calibra automaticamente'],
  'domande': ['ich habe eine kamera im deckel wie kalibriere ich sie', 'die kalibrierung der kopfkamera klappt nicht',
              'wie kalibriere ich die kamera des falcon a1', 'kopfkamera oder kamera des arbeitsbereichs',
              'das kamerabild hat sich nicht bewegt', 'die kamera bewegt sich nicht mit dem kopf',
              'kamera im deckel des lasers']},
 {'id': 'aggiornamento_non_arriva',
  'titolo': 'Nach Updates suchen meldet, dass keine Verbindung möglich ist',
  'risposta': "Die Meldung nennt den Grund. Ist keine sichere Verbindung möglich, prüft meist das Antivirenprogramm "
              "die HTTPS-Verbindungen, oder Datum und Uhrzeit des Computers sind falsch. Wird die Adresse nicht "
              "gefunden oder die Verbindung abgelehnt, blockiert das Netzwerk oder eine Firewall GitHub. Antwortet "
              "GitHub nicht rechtzeitig, später noch einmal versuchen. Du "
              "kannst das Installationsprogramm immer von der Website laden und darüber installieren. Wenn es immer "
              "wieder passiert, sende einen Supportbericht: Er enthält das Ergebnis der letzten Prüfung.",
  'refs': ['H:updates', 'H:send_report'],
  'domande': ['die updates kommen nicht an', 'nach updates suchen meldet keine verbindung',
              'ich kann nicht aktualisieren', 'das update funktioniert nicht', 'fehler bei der verbindung zu github',
              'keine verbindung zu github', 'das automatische update startet nicht']},
]

# 0.23.14: domande arrivate a Lucio il 7/12/2026 (stesso ordine in schede_it e schede_en)
SCHEDE += [
 {'id': 'aggiungere_a_lavoro_partito',
  'titolo': 'Objekte zu einem schon gestarteten Auftrag hinzufügen',
  'risposta': "Zu einem schon gestarteten Auftrag lassen sich keine Objekte hinzufügen: Die Maschine hat seine Zeilen "
              "schon erhalten. Lass ihn fertig laufen, ohne das Material zu bewegen. Wähle dann die vergessenen "
              "Objekte aus, setze im Reiter Laser den Haken bei «Nur ausgewählte Objekte» und drücke noch einmal "
              "«Starten»: Mit «Startpunkt» auf «Absolute Koordinaten» werden sie genau an ihrem Platz graviert. "
              "Nimm den Haken danach wieder heraus.",
  'refs': ['T:Solo gli oggetti selezionati', 'T:Avvia', 'T:Partenza', 'T:Coordinate assolute'],
  'domande': ['ich habe objekte vergessen und der schnitt läuft schon',
              'objekte zum auftrag hinzufügen während der laser schneidet',
              'ich habe nur acht von zehn ausgewählt wie füge ich die anderen zwei hinzu',
              'der laser soll bei den vergessenen objekten ohne mich weitermachen',
              'teile zu einem laufenden auftrag hinzufügen', 'einen weiteren auftrag einreihen',
              'die vergessenen objekte danach schneiden']},
 {'id': 'foto_piano_ferma',
  'titolo': 'Das Foto der Arbeitsfläche aktualisiert sich nicht',
  'risposta': "Im Kamera-Panel aktualisiert sich das Foto von selbst, wenn «Foto unter dem Arbeitsbereich anzeigen "
              "(live aktualisiert)» angehakt ist; ohne Haken aktualisierst du es mit «Jetzt aufnehmen». Bleibt es "
              "trotzdem stehen, sendet die Kamera keine Bilder mehr (das passiert, wenn die USB-Verbindung kurz "
              "abbricht), und das Panel schreibt es: Drücke ⟳ neben der Kameraliste, dann öffnet FreeLaserCut sie neu, "
              "ohne das Programm neu zu starten. Reicht das nicht, zieh ihr USB-Kabel ab, steck es wieder ein und "
              "drücke noch einmal ⟳.",
  'refs': ['T:Mostra la foto sotto il piano di lavoro (aggiornata dal vivo)', 'T:Scatta ora'],
  'domande': ['wie aktualisiere ich das foto der arbeitsfläche von der kamera',
              'das kamerafoto aktualisiert sich nicht', 'jetzt aufnehmen macht nichts',
              'das foto aktualisiert sich nur wenn ich das programm neu starte', 'das kamerabild ist eingefroren',
              'die kamera hängt am alten foto', 'foto unter der arbeitsfläche aktualisieren',
              'ich kann das kamerafoto nur durch neustart des programms aktualisieren',
              'ich habe mehrmals auf jetzt aufnehmen geklickt aber nichts passiert']},
]

# 0.23.15: domanda a Lucio dell'8/12/2026 (spostare il test materiali) e «Ripassa il contorno», ora per tutti
SCHEDE += [
 {'id': 'sposta_test_materiale',
  'titolo': 'Den Materialtest auf der Arbeitsfläche verschieben',
  'risposta': "Im Fenster Laser → Materialien → «Materialtest…» trägst du in der Zeile «Untere linke Ecke» X und Y des Punktes "
              "ein, an dem die Ecke des Tests liegen soll. Die Schaltfläche daneben legt den Test dorthin, wo der "
              "Kopf gerade steht: Fahr den Kopf mit den Pfeilen über das Material und drück sie.",
  'refs': ['T:Test materiale…', 'T:Angolo in basso a sinistra', 'T:Metti il test dove si trova ora la testa'],
  'domande': ['wie kann ich die quadrate verschieben die der materialtest erzeugt', 'materialtest verschieben',
              'die quadrate des materialtests verschieben', 'den materialtest an eine andere stelle legen',
              'position des materialtests ändern', 'der materialtest beginnt immer in derselben ecke',
              'wo wird der materialtest graviert']},
 {'id': 'contorno_dopo_riempimento',
  'titolo': 'Füllung und Kontur auf derselben Ebene',
  'risposta': "Rechtsklick auf die Ebene → «Alle Einstellungen…» → Reiter «Füllung» → Haken bei «Kontur nach der "
              "Füllung nachfahren»: Es erscheinen Geschwindigkeit, Leistung und Durchgänge der Kontur. Nach der "
              "Füllung fährt der Laser den Rand derselben Formen nach, du musst die Form also nicht auf eine andere "
              "Ebene kopieren. Das gilt für Ebenen in «Füllung» und «Versatzfüllung».",
  'refs': ['T:Tutte le impostazioni…', 'T:Ripassa il contorno dopo il riempimento', 'T:Riempimento',
           'T:Riempimento offset'],
  'domande': ['füllung und linie auf derselben ebene', 'kontur nach der füllung nachfahren',
              'eine ebene mit ihrem inhalt duplizieren', 'dieselbe form füllen und dann schneiden',
              'schärfere kanten nach der füllung', 'füllen und schneiden derselben form',
              'kontur und füllung zusammen', 'konturen nach der füllung markieren']},
 {'id': 'linea_dritta_bordo',
  'titolo': 'Gerade Linie und Linie, die an der Kante einer Form beginnt',
  'risposta': "Halte mit dem Werkzeug «Linien und Kurven» (Taste L) Umschalt gedrückt: Die Linie läuft nur waagerecht, "
              "senkrecht oder unter 45°, und eine gestrichelte Hilfslinie zeigt die Richtung. Knoten rasten an Knoten, "
              "Ecken und Mittelpunkten der anderen Formen ein und, wenn keiner in der Nähe ist, an ihrer Kante: Eine "
              "gelbe Raute zeigt wo («auf der Kante» oder «senkrecht», wenn die Linie im rechten Winkel ankommt). Mit "
              "Umschalt endet die Linie dort, wo die Hilfslinie die Kante trifft. «An Objekten einrasten» muss an sein "
              "(F9); mit gedrückter Alt-Taste rastet nichts ein.",
  'refs': ['T:Linee e curve', 'T:Aggancia agli oggetti', 'T:sul bordo', 'T:a squadra'],
  'domande': ['wie zeichne ich eine gerade linie', 'genau waagerechte linie', 'genau senkrechte linie',
              'linie unter 45 grad', 'hilfslinien wenn ich umschalt gedrückt halte', 'die linie wird nicht gerade',
              'die linie an der kante einer form beginnen', 'die linie an die kante des rechtecks hängen',
              'die linie rastet nicht an der kante ein', 'linie im rechten winkel zu einer seite',
              'eine linie senkrecht zu einer seite zeichnen', 'die linie an der kante eines kreises beenden']},
 {'id': 'ore_laser_manutenzione',
  'titolo': 'Arbeitsstunden des Lasers und Wartungserinnerungen',
  'risposta': "Menü Laser → Stunden, Kosten und Wartung → «Arbeitsstunden und Wartung…». Die große Zahl ist die Laser-an-Zeit, aufgeteilt in Gravur "
              "(Ebenen in Füllung und Bild) und Schnitt (Ebenen in Linie); darunter steht die Auftragszeit, ohne "
              "Pausen. FreeLaserCut zählt von selbst, jede Maschine für sich, ab Version 0.23.15. Mit «Hinzufügen…» "
              "legst du eine Erinnerung an, zum Beispiel «Linse reinigen» alle soundso viele Gravurstunden: Sie meldet "
              "sich am Ende eines Auftrags und vor dem nächsten, nie währenddessen, und blockiert den Start nicht. "
              "Unter «Erweitert» kannst du die schon geleisteten Stunden eintragen, den Teilzähler zurücksetzen und "
              "angeben, dass du den Laser gewechselt hast.",
  'refs': ['T:Ore di lavoro e manutenzione…', 'T:Aggiungi…', 'T:Pulizia della lente', 'T:Avanzate'],
  'domande': ['wie viele stunden hat der laser gearbeitet', 'stundenzähler des lasers', 'gravurstunden und schnittstunden',
              'erinnerung zum reinigen der linse', 'wann muss ich die linse reinigen',
              'wartung des lasers nach soundso vielen stunden', 'betriebsstundenzähler laser',
              'gesamte arbeitsstunden des lasers', 'laserstunden zurücksetzen',
              'ich habe das lasermodul gewechselt wie setze ich die stunden zurück',
              'statistik der stunden der ausgeführten aufträge', 'erinnere mich an die wartung der linse']},
 {'id': 'costi_preventivo',
  'titolo': 'Was ein Auftrag kostet und zu welchem Preis man ihn verkauft',
  'risposta': "Menü Laser → Stunden, Kosten und Wartung → «Auftragskosten und Angebot…». Die Zeit ist die der "
              "Vorschau; gib Menge, Teile pro Auftrag, Material mit Preis pro m² oder pro Platte, Verschnitt, Minuten "
              "für Vorbereitung und Nacharbeit und Extras ein, und du siehst sofort den Stückpreis, die Summe und den "
              "Gewinn. Unter «Mehr Details» trägst du Stundenkosten der Maschine, Watt an der Steckdose und "
              "Strompreis, Preis und Lebensdauer des Lasers, MwSt. und Rundung ein und findest die Preise für 1, 5, "
              "10, 25 und 50 Stück. «In den Projektnotizen speichern», «Kopieren» und «CSV speichern…», um es dem "
              "Kunden zu schicken.",
  'refs': ['T:Costi e preventivo del lavoro…', 'T:Più dettagli', 'T:Salva nelle note del progetto', 'T:Salva CSV…'],
  'domande': ['was kostet dieser auftrag', 'verkaufspreis berechnen', 'ein angebot machen', 'laser kostenrechner',
              'stundenkosten der maschine', 'wie viel für ein teil verlangen', 'preis pro stück und pro menge',
              'materialkosten pro quadratmeter', 'stromverbrauch des lasers', 'verschleiß der laserröhre im preis',
              'gewinnspanne', 'angebot für einen kunden']},
 {'id': 'pause_raffreddamento',
  'titolo': 'Abkühlpausen bei langen Aufträgen',
  'risposta': "Menü Laser → Sicherheit → «Abkühlpausen…» (auch unter Einstellungen → Maschine). Wähle, nach wie vielen "
              "Minuten Arbeit angehalten wird und wie lange: Die Maschine hält nur zwischen zwei Strichen an, schaltet "
              "den Laser aus und macht an derselben Stelle weiter, von selbst oder wenn du «Jetzt weitermachen» "
              "drückst. Fehlen weniger als 2 Minuten bis zum Ende, entfällt die Pause. Du kannst die Luft ausschalten "
              "und den Kopf zur Seite fahren. Das gilt für Aufträge, die FreeLaserCut sendet, nicht für G-Code, der in "
              "einer Datei oder auf einer SD-Karte gespeichert ist.",
  'refs': ['T:Pause di raffreddamento…', 'T:Riprendi adesso', "T:Spegni l'aria durante la pausa"],
  'domande': ['pausen bei langen aufträgen', 'den laser abkühlen lassen', 'alle 30 minuten 10 minuten anhalten',
              'der laser wird bei langen aufträgen heiß', 'automatische pause für die röhre', 'lasermodul abkühlen',
              'den auftrag ab und zu anhalten', 'nach der pause von selbst weitermachen', 'abkühlpause']},
 {'id': 'barra_tuoi_comandi',
  'titolo': 'Die zur Leiste hinzugefügten Befehle sind nicht zu sehen',
  'risposta': "Mit «Leiste anpassen» (Ansicht oder Rechtsklick auf eine Leiste) fügst du die Befehle hinzu, die du am "
              "meisten brauchst. Ist das Fenster schmal und sie passen oben nicht hin, kommen sie in eine eigene Zeile "
              "direkt unter der Leiste, «Deine Befehle»; machst du das Fenster breiter, wandern sie zurück nach oben. "
              "Nur in der klassischen Oberfläche.",
  'refs': ['T:Personalizza la barra…', 'H:fav_bar'],
  'domande': ['leiste anpassen macht nichts', 'die hinzugefügten befehle erscheinen nicht',
              'ich sehe meine befehle nicht in der leiste', 'die leiste ist zu kurz', 'lieblingsbefehle in der leiste',
              'zeile mit meinen befehlen unter der leiste']},
 {'id': 'vettorizza_zona',
  'titolo': 'Nur einen Teil eines Bildes vektorisieren',
  'risposta': "In «Bild vektorisieren…» zoomt das Mausrad dort, wo die Maus steht, Ziehen verschiebt die Ansicht und "
              "«Alles zeigen» zeigt es wieder ganz. Mit «Nur ein Bereich» ziehst du ein Rechteck: nur dieser Teil wird "
              "vektorisiert, mit mehr Details und der dort berechneten Schwelle. «Ganzes Bild» geht zum ganzen Foto "
              "zurück.",
  'refs': ['T:Solo una zona', "T:Tutta l'immagine", 'T:Vedi tutto'],
  'domande': ['nur einen teil des bildes vektorisieren', 'zoomen beim vektorisieren', 'zoom in bild vektorisieren',
              'mehr details beim vektorisieren', 'ein stück des fotos vektorisieren', 'den bereich zum vektorisieren zuschneiden']},
 {'id': 'foto_doppio_clic',
  'titolo': '«Foto vorbereiten» mit Doppelklick öffnen',
  'risposta': 'Mit dem Werkzeug Auswahl doppelt auf das Foto klicken: «Foto vorbereiten» öffnet sich sofort, auch wenn das Foto mit einer Form zugeschnitten ist. Auf einem Text lässt der Doppelklick ihn bearbeiten, auf anderen Formen wechselt er zu «Knoten bearbeiten». Ein gesperrtes Foto öffnet sich nicht: erst entsperren.',
  'refs': ['T:Prepara foto'],
  'domande': ['wie öffne ich foto vorbereiten schnell', 'doppelklick auf das foto', 'foto mit doppelklick bearbeiten', 'fotoeinstellungen öffnen', 'doppelklick öffnet das foto nicht', 'foto vorbereiten schneller']},
 {'id': 'scultura_centine',
  'titolo': 'Flügelrippen und getrennte Scheiben aus der 3D-Skulptur',
  'risposta': 'In «3D-Skulptur» gibt es im geschichteten Stil «Eine Scheibe alle» (mm). Lass den Wert gleich der Materialstärke für Scheiben zum Aufeinanderkleben; mach ihn größer für getrennte Scheiben, zum Beispiel die Rippen eines Flügels alle 50 mm zum Aufsetzen auf einen Holm. Unter «Vertikal» wählst du die Achse.',
  'refs': ['T:Una fetta ogni'],
  'domande': ['flügelrippen', 'getrennte scheiben aus dem 3d modell', 'einen flügel für ein modellflugzeug schneiden', 'eine scheibe alle 50 mm', 'rumpfspanten', 'scheiben mit abstand in der 3d skulptur']},
 {'id': 'k40_linee_veloci',
  'titolo': 'K40: der Kopf bleibt mit eingeschaltetem Laser stehen',
  'risposta': 'Bei der K40 mit der Platine M2 Nano können Linien über 50 mm/s nicht anlaufen: Der Kopf bleibt mit eingeschaltetem Laser stehen und verliert dann die Position. Vor dem Start warnt FreeLaserCut: Senke die Geschwindigkeit der Linien-Ebenen (zum Testen 20 mm/s = 1200 mm/min). Füllen verträgt mehr. Wenn es passiert, sofort Stopp drücken.',
  'refs': [],
  'domande': ['die k40 bewegt sich nicht aber der laser ist an', 'k40 schnelle linien', 'der k40 kopf bleibt stehen', 'k40 brennt an einer stelle', 'maximale liniengeschwindigkeit k40', 'm2 nano startet nicht']},
 {'id': 'macro_esporta',
  'titolo': 'Makros auf einen anderen Computer bringen',
  'risposta': 'Im Makro-Fenster (Reiter Bewegen) «Exportieren…» drücken: Die Makros kommen in eine .flcmacros-Datei. Auf dem anderen Computer dasselbe Fenster öffnen und «Importieren…» drücken: Die Makros erscheinen in der Liste und werden mit OK gespeichert. Fehlerhafte werden verworfen und genannt; vorhandene Namen bekommen (2) am Ende; höchstens 12 Makros.',
  'refs': ['T:Esporta…', 'T:Importa…'],
  'domande': ['makros auf einen anderen pc bringen', 'makros exportieren', 'makros importieren', 'makros in einer datei speichern', 'makros auf den laptop kopieren', 'sicherung der makros']},
 {'id': 'costi_dal_disegno',
  'titolo': 'Kosten: Teile und Verbrauch aus der Zeichnung',
  'risposta': 'Im Kostenfenster (auch über die Münze unten links) werden die Teile pro Auftrag aus den geschlossenen Schnittkonturen gezählt, ohne Löcher und Texte, und bei Diodenlasern werden die Watt an der Steckdose aus der Laserleistung geschätzt. Automatische Felder tragen «auto» oder «geschätzt»: Überschreibe sie, um sie von Hand festzulegen, ↺ setzt sie zurück. «Teile zeigen» hebt die gezählten Konturen hervor.',
  'refs': ['T:Mostra i pezzi'],
  'domande': ['das kostenfenster zählt die teile', 'wie viele teile kommen aus einem auftrag', 'münze unten links', 'geschätzte watt an der steckdose', 'die teilezahl stimmt nicht', 'gezählte teile zeigen']},
 {'id': 'calibrazione_finecorsa',
  'titolo': 'Kamerakalibrierung: der Kopf stößt an die Ränder (Alarm 1)',
  'risposta': 'Das passiert, wenn der Arbeitsbereich des Profils größer ist als der echte Verfahrweg der Maschine. Vor jeder Kalibrierung, die den Kopf bewegt, vergleicht FreeLaserCut den Bereich mit dem des Modells: Ist er mehr als 5 mm größer, fragt es, ob der Bereich des Modells verwendet wird oder «Meinen Bereich behalten» (umgebaute Maschine). Bei Alarm 1 die Meldung lesen: Geht es um den Bereich, im Reiter Maschine korrigieren; geht es um eine verlorene Position, Riemen und Riemenscheiben prüfen und die Geschwindigkeit neben «Bewegungen:» im Reiter Kamera verringern. Daneben steht auch der Abstand zu den Rändern: erhöhen, wenn die Endschalter direkt am Gravurbereich liegen. Dann entsperren, Referenzfahrt, neu kalibrieren.',
  'refs': ['T:Tengo la mia area'],
  'domande': ['der kopf stößt bei der kalibrierung an', 'alarm 1 bei der kamerakalibrierung', 'die kamerakalibrierung fährt zu schnell', 'kopf beim kalibrieren langsamer fahren', 'beim kalibrieren weg von den rändern bleiben', 'die kalibrierung fährt gegen den endschalter', 'falscher arbeitsbereich', 'falcon stößt an die seiten', 'meinen bereich behalten']},
 {'id': 'calibra_piano_puntino',
  'titolo': 'Die Kamera der Arbeitsfläche mit dem Punkt kalibrieren (und die Maße der Maschine)',
  'risposta': 'Der Befehl ist Laser → Kameras → «Kamerakalibrierung…»: Drücke in Teil 2 (Kamera von oben) auf «Kalibrieren». Der Kopf fährt mehrere Punkte an und schaltet einen schwachen Punkt ein, den die Kamera selbst sucht: Du brauchst einen hellen, flachen Karton und etwas Licht. Diese Kalibrierung richtet das Foto an der Arbeitsfläche aus, sie ändert nicht die Maße der Maschine. Hat dagegen das gravierte Teil die falschen Maße, liegt es an den Schritten pro mm der Steuerung ($100 für X, $101 für Y): Das korrigierst du mit Laser → Maschinenkonfiguration → «Achsen kalibrieren…».',
  'refs': ['A:camera_calib', 'A:axis_calib'],
  'domande': ['befehl zum kalibrieren der maße der arbeitsfläche mit dem punkt', 'arbeitsfläche mit dem punkt kalibrieren', 'maße der arbeitsfläche kalibrieren', 'wo ist die kalibrierung mit dem punkt']},
 {'id': 'materiali_esporta',
  'titolo': 'Die Materialbibliothek exportieren oder importieren',
  'risposta': "Laser → Materialien → «Materialbibliothek exportieren…» speichert die Einträge, die du hinzugefügt hast (die Tabellen der Hersteller sind schon im Programm), und auf Wunsch die aus Fotos erlernten Materialien in einer .flcmateriali-Datei. Auf dem anderen Computer, oder für einen Freund, «Materialbibliothek importieren…»: Wähle, ob die Einträge zu deinen hinzukommen oder die ganze Bibliothek ersetzen, und bei doppelten, ob deine oder die der Datei bleiben. Fehlerhafte Einträge werden verworfen, und das Programm sagt, welche; vor dem Schreiben legt es selbst eine Kopie der aktuellen Bibliothek an. Dieselben zwei Befehle gibt es auch im Fenster «Materialbibliothek».",
  'refs': ['T:Esporta la libreria dei materiali…', 'T:Importa una libreria di materiali…', 'T:Libreria materiali'],
  'domande': ['wie exportiere ich die materialbibliothek', 'wie importiere ich eine materialbibliothek', 'meine materialien in einer datei speichern', 'materialien auf einen anderen computer übertragen', 'meine materialwerte teilen', 'sicherung der materialbibliothek', 'neuer computer und meine materialien sind weg', 'materialeinstellungen exportieren', 'materialien eines freundes importieren']},
 {'id': 'miei_siti',
  'titolo': 'Meine Websites: genutzte Websites öffnen und die heruntergeladene Datei importieren',
  'risposta': "Werkzeuge → «Meine Websites» → «Hinzufügen oder bearbeiten…»: Trage Name und Adresse (nur https://) der Websites ein, mit denen du deine Aufträge vorbereitest, zum Beispiel Schachtelgeneratoren, Bilder oder Schriften; die Gruppe ist freiwillig. Dann öffnest du sie aus demselben Menü: Die Website öffnet sich in deinem Browser, und einige Minuten lang beobachtet FreeLaserCut den Download-Ordner. Lädst du eine SVG, eine DXF, ein Bild oder ein Projekt herunter, erscheint oben «Importieren»: Nichts kommt von selbst herein. Die Liste lässt sich exportieren und importieren; speichert dein Browser woanders, wähle den Ordner im selben Fenster.",
  'refs': ['T:I miei siti', 'T:Aggiungi o modifica…', 'T:Importa'],
  'domande': ['wie füge ich eine lieblingswebsite hinzu', 'eine website aus freelasercut öffnen', 'meine lieblingswebsites', 'die von der website heruntergeladene datei importieren', 'online schachtelgenerator', 'automatisch aus den downloads importieren', 'links zu den websites die ich nutze', 'eine website zum menü hinzufügen', 'eine website hinzufügen die ich oft nutze', 'websites die ich oft nutze']},
 {'id': 'riferimento_tutto',
  'titolo': 'Beim Ausschalten einer Ebene verschiebt sich die Zeichnung (Benutzerursprung oder vom Kopf)',
  'risposta': "Beim Start am Kopf oder am Benutzerursprung wird der mit den 9 Punkten gewählte Punkt normalerweise auf dem genommen, was graviert wird: Schaltest du die Ausgabe einer Ebene aus, zum Beispiel einer schon geschnittenen Schablone, verschiebt sich der Rest. Im Reiter Laser unter «Positionierung» setzt du den Haken bei «Der Punkt gilt für die ganze Zeichnung, auch für ausgeschaltete Ebenen»: Der Punkt wird auf allem genommen, was du auf der Arbeitsfläche siehst, auch auf den anderen Arbeitsplatten, und der Text bleibt an seinem Platz zur Schablone, auch wenn du die Schablone auf eine eigene Platte verschiebst. Prüfe mit «Rahmen».",
  'refs': ['T:Il punto vale per tutto il disegno, anche i livelli spenti', 'H:frame'],
  'domande': ['wenn ich eine ebene ausschalte verschiebt sich die zeichnung', 'ausgabe einer ebene aus und der auftrag verschiebt sich', 'mit ausgeschalteter schablone geht der text auf null', 'benutzerursprung und ausgeschaltete ebene', 'der text verschiebt sich wenn ich die schablone deaktiviere', 'ich schalte eine ebene aus und alles verschiebt sich']},
 {'id': 'frecce_bordo',
  'titolo': 'Der Pfeil fährt nicht weiter: schon am Rand',
  'risposta': "Nach dem Homing fahren die Pfeile den Kopf nicht über die Ränder der Arbeitsfläche des Profils: In Randnähe wird der Schritt kürzer und der Kopf hält einen halben Millimeter davor; ist er schon dort, fährt nichts und eine Zeile unter den Pfeilen sagt es. Ist die Arbeitsfläche der Maschine größer, korrigiere die Fläche im Reiter Maschine. Startet die Steuerung von selbst neu, verlangen Rahmen und Start beim Start an den Maschinenkoordinaten ein neues Homing.",
  'refs': ['H:home'],
  'domande': ['der pfeil fährt nicht weiter', 'schon am rand', 'der kopf erreicht den rand mit den pfeilen nicht', 'schritt gekürzt', 'nach dem neustart verlangt es homing']},
 {'id': 'autocalibrazione',
  'titolo': 'Autokalibrierung: Die Kamera von oben kalibriert sich mit deinen Aufträgen neu',
  'risposta': 'Laser → Kameras → «Autokalibrierung…»: Setze das Häkchen «Autokalibrierung einschalten». Ab dann '
              'vergleicht FreeLaserCut am Ende eines Auftrags die von der Kamera gesehene Gravur mit der Zeichnung und '
              'korrigiert sie, wenn sie nicht übereinstimmen, von selbst, Bereich für Bereich: Ein kleiner Auftrag '
              'richtet seinen Bereich, ohne die schon genauen anzutasten. Hat sich ein genauer Bereich stark verschoben '
              '(Kamera oder Werkstück bewegt), entscheidest du mit «Diese verwenden». «Zur vorherigen Kalibrierung '
              'zurück» stellt die alte wieder her (danach heißt der Knopf «Spätere Kalibrierung wiederherstellen»), '
              '«Kalibrierung auswählen…» zeigt die gespeicherten. Nötig sind eine '
              'feste Kamera von oben, die schon einmal kalibriert wurde (Laser → Kameras → «Kamerakalibrierung…»), '
              'gutes Licht und ein Kopf, der am Ende des Auftrags die Zeichnung nicht verdeckt. Nimm für die ersten '
              'Aufträge helles Material: Die Gravur ist besser zu sehen. Der Kopf wird nicht bewegt und der Auftrag '
              'nicht verändert. Du kannst sie immer eingeschaltet lassen: Ist alles in Ordnung, erscheint nur eine '
              'Zeile unten. «Genauigkeit und letzte Messungen…» zeigt, wie genau jeder Bereich ist. Wurde die Kamera '
              'noch nie kalibriert, drücke im selben Fenster «Kamera kalibrieren…».',
  'refs': ['A:autocal', 'A:camera_calib'],
  'domande': ['autokalibrierung',
              'wie schalte ich die autokalibrierung ein',
              'die kamera kalibriert sich selbst',
              'kamera mit den aufträgen kalibrieren',
              'die zeichnung passt nicht zum kamerabild',
              'zur vorherigen kamerakalibrierung zurück',
              'automatische kamerakalibrierung',
              'gerade montierte kamera kalibrieren',
              'jetzt kalibrieren']},
 {'id': 'test_passate',
  'titolo': 'Materialtest: wie viele Durchgänge zum Schneiden',
  'risposta': 'Laser → Materialien → «Materialtest…»: Setze das Häkchen «Mehrere Durchgänge testen» und wähle von wie vielen bis zu wie vielen, zum Beispiel 1 bis 10. Stelle Leistung und Geschwindigkeit ein und unter «Typ» die Schnittlinie: Jede Zeile wiederholt das Quadrat mit einem Durchgang mehr, die Zahl steht daneben (x1, x2…). Das erste Quadrat, das sich löst, zeigt dir, wie viele nötig sind. Mit mehr Spalten testest du auch mehrere Geschwindigkeiten.',
  'refs': ['H:material_test', 'T:Prova più passate'],
  'domande': ['wie viele durchgänge brauche ich zum schneiden', 'test mit mehreren durchgängen', 'durchgänge bei gleicher leistung und geschwindigkeit testen', 'materialtest von 1 bis 10 durchgängen', 'anzahl der durchgänge finden']}
]

# 0.23.19 (lotti del 21 e 22/12): domande rimaste senza la risposta giusta
SCHEDE += [{'id': 'misura_strumento',
  'titolo': 'Ein Objekt oder einen Abstand messen (Maße)',
  'risposta': 'Werkzeug «Messen» (M): Fahre über eine Form, um Breite und Höhe abzulesen, über eine Seite für ihre '
              'Länge; ziehe von einem Punkt zum anderen, um einen Abstand zu messen (die Enden rasten an Knoten, '
              'Ecken und Mittelpunkten ein). Die Maße stehen auf dem Bildschirm und bleiben nicht in der Zeichnung. '
              'Um zwei Objekte auf genauem Abstand zu halten: Werkzeug «Bemaßung» (D), das Lineal mit dem Schloss.',
  'refs': ['H:tool:measure', 'H:tool:quota'],
  'domande': ['kann ich ein objekt bemaßen',
              'maße in die zeichnung setzen',
              'wie messe ich ein objekt',
              'einen abstand messen',
              'messwerkzeug',
              'wie lang ist eine seite',
              'lineal',
              'abstand zwischen zwei punkten messen',
              'größe eines teils sehen']},
 {'id': 'apri_ricevuto',
  'titolo': 'Ein Projekt oder eine Datei öffnen, die mir jemand geschickt hat',
  'risposta': 'Speichere die Datei zuerst auf dem Computer: Wähle im Chat oder in der E-Mail Herunterladen oder '
              'Speichern (meist landet sie im Ordner Downloads). Dann in FreeLaserCut: Datei → «Öffnen…» (Strg+O) '
              'für ein .flcut-Projekt; Datei → «Importieren…» für eine Zeichnung oder ein Bild (SVG, DXF, PNG, JPG). '
              'Du kannst die Datei auch auf die Arbeitsfläche ziehen. Kam sie aufs Handy, schicke sie an den '
              'Computer weiter (zum Beispiel per E-Mail) und lade sie dort herunter.',
  'refs': ['A:open', 'H:import'],
  'domande': ['ein projekt öffnen das mir jemand per messenger geschickt hat',
              'eine per whatsapp erhaltene datei öffnen',
              'wie öffne ich eine datei die mir geschickt wurde',
              'einen anhang öffnen',
              'ein per e-mail erhaltenes projekt öffnen',
              'wie öffne ich ein projekt',
              'eine flcut datei öffnen',
              'wie öffne ich eine heruntergeladene datei',
              'ein freund hat mir ein projekt gegeben']},
 {'id': 'camera_risoluzione',
  'titolo': 'Auflösung der Kamera',
  'risposta': 'Die Auflösung wählt FreeLaserCut, du kannst sie aber ändern: Drücke im Kamera-Panel unter der '
              'gewählten Kamera «Nur ein Teil der Arbeitsfläche oder unscharf? Auflösung ändern…». Die Auflösungen '
              'werden nacheinander ausprobiert (etwa eine Minute) und die Fotos nebeneinander gezeigt: Tippe eines '
              'an, das die ganze Arbeitsfläche zeigt, davon das schärfste, dann «Diese verwenden». Manche Kameras '
              'schneiden bei 1920 × 1080 oben und unten einen Streifen ab: Das steht neben dem Foto. Für die '
              'Kopfkamera gibt es denselben Befehl in ihrem Feld, dort zählt die Schärfe. Mit einer anderen '
              'Auflösung muss neu kalibriert werden; die vorherige Kalibrierung bleibt gespeichert und gilt wieder,'
              ' sobald du zu ihrer Auflösung zurückkehrst.',
  'refs': ['T:Vedi solo una parte del piano, o poco nitido? Cambia risoluzione…', 'T:Usa questa'],
  'domande': ['die kamera sieht nicht die ganze arbeitsfläche',
              'die kamera schneidet die arbeitsfläche oben und unten ab',
              'zur vorherigen kameraauflösung zurück',
              'ich kann die kameraauflösung nicht einstellen',
              'kameraauflösung einstellen',
              'maximale auflösung der kamera',
              'auflösung der webcam ändern',
              'die kamera hat eine niedrige auflösung',
              'das kamerabild ist körnig',
              'die kameraauflösung hat sich geändert',
              'kamera in full hd']},
 {'id': 'unita_velocita',
  'titolo': 'Geschwindigkeit in mm/s oder mm/min',
  'risposta': 'Einstellungen → «Maßeinheiten»: Wähle «Geschwindigkeit in mm/s (Millimeter pro Sekunde)» oder '
              '«Geschwindigkeit in mm/min (Millimeter pro Minute)». Das ändert nur, wie Geschwindigkeiten im '
              'Programm geschrieben werden: Der Auftrag bleibt gleich. 100 mm/s sind 6000 mm/min.',
  'refs': ['T:Unità di misura', 'T:Velocità in mm/s (millimetri al secondo)'],
  'domande': ['kann ich die geschwindigkeit in mm/s verwenden',
              'geschwindigkeit in millimeter pro sekunde',
              'einheit der geschwindigkeit ändern',
              'mm pro sekunde statt mm pro minute',
              'mm/min in mm/s umrechnen',
              'maßeinheiten',
              'die geschwindigkeit ist in mm/min ich will mm/s']},
 {'id': 'salva_progetto',
  'titolo': 'Das Projekt speichern',
  'risposta': 'Datei → «Speichern» (Strg+S) speichert das ganze Projekt in einer .flcut-Datei, mit Formen, Ebenen '
              'und Einstellungen; «Speichern unter…» legt eine Kopie unter anderem Namen an. Der Punkt ● im '
              'Fenstertitel zeigt ungespeicherte Änderungen. Um es weiterzugeben, schicke einfach diese Datei.',
  'refs': ['A:save', 'A:save_as'],
  'domande': ['wie speichere ich das projekt',
              'meine arbeit speichern',
              'speichern unter',
              'wo werden projekte gespeichert',
              'eine kopie des projekts speichern',
              'in welchem format speichert es',
              'das projekt an einen freund schicken',
              'die zeichnung speichern']},
 {'id': 'antivirus',
  'titolo': 'Der Virenscanner meldet FreeLaserCut',
  'risposta': 'Lade FreeLaserCut nur von der offiziellen Website, der Releases-Seite des Projekts oder aus dem '
              'Microsoft Store. Das Windows-Installationsprogramm ist noch nicht digital signiert, und manche '
              'Virenscanner melden es deshalb, obwohl es sauber ist. Zur Sicherheit vergleiche die SHA-256-Prüfsumme '
              'der geladenen Datei mit der in SHA256SUMS.txt aus demselben Release: Stimmen sie überein, ist die '
              'Datei das Original. Stammt sie von einer anderen Seite, lösche sie und lade sie von dort neu.',
  'refs': ['H:updates'],
  'domande': ['der virenscanner sagt es ist ein virus',
              'das antivirus blockiert freelasercut',
              'ist die installation sicher',
              'windows defender meldet es',
              'trojaner',
              'enthält das programm einen virus',
              'malware',
              'der virenscanner hat das programm gelöscht',
              'fehlalarm antivirus',
              'ist der download sicher']}]
_RISPOSTE_2212 = {'telefono': 'Laser → «Smartphone-Steuerung…»: Schalte sie ein und richte das Handy auf den QR-Code im Fenster. '
             'Öffne nicht die FreeLaserCut-Website: Der Code führt zu einer Seite, die auf deinem Computer liegt, '
             'deshalb müssen Handy und Computer im selben WLAN sein. Dort findest du Fortschritt, Kamera, Pause und '
             'Stopp.'}
_CODE_2212 = {'solo_una_parte': ' Das Häkchen wird nicht gemerkt: Bei jedem Programmstart ist es wieder aus, damit du nie '
                   'unbemerkt nur einen Teil gravierst.'}
_IN_PIU_2212 = {'telefono': ['das handy verbinden',
              'wie verbinde ich mein handy',
              'auf dem handy sehe ich die website nicht das programm',
              'freelasercut vom handy benutzen',
              'qr-code fürs handy'],
 'forbici': ['radiergummi',
             'radierer werkzeug',
             'nur einen teil einer kurve löschen',
             'ein stück einer linie löschen',
             'ein stück vom pfad entfernen'],
 'solo_una_parte': ['nur ausgewählte objekte immer aktiv lassen',
                    'nur ausgewählte objekte schaltet sich von selbst aus'],
 'sistema_proprio': ['geht es mit xtool',
                     'xtool m1',
                     'xtool s1',
                     '3d-drucker mit marlin lasermodul',
                     'ender 3 mit laser',
                     'marlin steuerung',
                     'snapmaker',
                     'laserpecker'],
 'gratis': ['wie kann ich spenden',
            'ich möchte spenden',
            'das projekt unterstützen',
            'welche version habe ich installiert',
            'wo sehe ich die versionsnummer'],
 'recupero': ['ich habe nach einem absturz meine arbeit verloren', 'das programm ist abgestürzt und alles ist weg'],
 'wifi': ['das wlan gibt am ende einen fehler',
          'ist mein laser wlan-fähig',
          'fehler bei der wlan-verbindung',
          'der laser geht nicht ins heimnetz'],
 'rapporto': ['wie schicke ich dem support eine datei',
              'mein bericht kam leer an',
              'was schreibe ich in den bericht']}
for _sc in SCHEDE:
    if _sc['id'] in _RISPOSTE_2212:
        _sc['risposta'] = _RISPOSTE_2212[_sc['id']]
    if _sc['id'] in _CODE_2212:
        _sc['risposta'] = _sc['risposta'] + _CODE_2212[_sc['id']]
    if _sc['id'] in _IN_PIU_2212:
        _sc['domande'] = _sc['domande'] + [_d for _d in _IN_PIU_2212[_sc['id']] if _d not in _sc['domande']]

# 0.25.0: ripresa dopo lo Stop, frecce bloccate, area della scheda, coperchio, ordine dei piani
SCHEDE += [{'id': 'frecce_sblocca',
  'titolo': 'Die Pfeile bewegen den Kopf nicht mehr: «Entsperren»',
  'risposta': 'Wenn die Steuerung nicht mehr auf die Pfeile reagiert, erscheint darunter ein Hinweis mit dem Knopf '
              '«Entsperren»: Er startet die Steuerung neu und verwirft die wartenden Bewegungen; der Kopf bewegt '
              'sich nicht und der Laser geht aus. Mache danach die Referenzfahrt, wenn die Maschine sie verlangt.',
  'refs': ['H:home'],
  'domande': ['die pfeile sind blockiert',
              'der kopf reagiert nicht mehr auf die pfeile',
              'wozu ist der knopf entsperren',
              'die steuerung steht und reagiert nicht auf die pfeile',
              'nach ein paar pfeilklicks bewegt sich der kopf nicht mehr']},
 {'id': 'area_scheda',
  'titolo': 'Das Profil ist größer als der Bereich der Steuerung',
  'risposta': 'Ist der Bereich des Profils größer als der von der Steuerung gemeldete, zeigt vor Rahmen, Start, '
              'Parken und Kalibrierungen ein Fenster beide Maße: der erste Knopf übernimmt das der Steuerung, «Meinen '
              'Bereich behalten» lässt deines und fragt nicht mehr. Behalte deines nur, wenn der Kopf sicher dorthin '
              'kommt: Jenseits des echten Verfahrwegs stößt er an. Ändern kannst du es im Reiter Maschine.',
  'refs': ['H:home'],
  'domande': ['das profil sagt ein maß und die steuerung ein anderes',
              'profilbereich größer als der bereich der steuerung',
              'was bedeutet meinen bereich behalten',
              'der kopf stößt beim rahmen an',
              'die steuerung meldet einen kleineren bereich']},
 {'id': 'coperchio_aperto',
  'titolo': '«Deckel offen»: Der Auftrag startet nicht',
  'risposta': 'Manche geschlossenen Maschinen melden dem Programm, wenn der Deckel oder die Schublade offen ist: '
              'Dann warten Rahmen und Start. Schließe sie, mache die Referenzfahrt neu, falls die Steuerung neu '
              'gestartet hat, und versuche es noch einmal. Ist alles zu und die Meldung kommt wieder, prüfe den '
              'Deckelschalter: «Er ist zu, weiter» macht trotzdem weiter.',
  'refs': [],
  'domande': ['es sagt deckel offen aber er ist zu',
              'der auftrag startet nicht weil der deckel offen ist',
              'schublade offen',
              'deckelsensor']}]
_RISPOSTE_240 = {'pausa_stop': '«Pause / Fortsetzen» hält den Kopf an und lässt ihn an derselben Stelle weiterlaufen; «Stopp» bricht '
               'den Auftrag ab und schaltet den Laser aus. Nach einem Stopp oder Stromausfall erscheint oben '
               '«Fortsetzen» (falls nötig, zuerst die Referenzfahrt); drückst du stattdessen Start bei derselben '
               'Zeichnung, fragt FreeLaserCut, ob es dort weitergehen oder von vorn beginnen soll. Zum Fortsetzen '
               'darf sich das Material nicht bewegt haben. Der «Stopp» des Programms läuft über Computer und Kabel: '
               'Er ersetzt nicht den Not-Aus-Taster der Maschine.'}
_CODE_240 = {'piani': ' Die Reihenfolge änderst du, indem du den Reiter einer Platte ziehst oder die Platte selbst in der '
          '«Gesamtübersicht der Platten».',
 'frecce_bordo': ' Dasselbe gilt, wenn das Profil größer ist als der von der Steuerung gemeldete Bereich: Die Pfeile '
                 'halten früher an.'}
_IN_PIU_240 = {'piani': ['die reihenfolge der platten ändern',
           'eine platte vor eine andere verschieben',
           'die plattenreiter ziehen',
           'arbeitsplatten umsortieren'],
 'pausa_stop': ['nach dem stopp beginnt der auftrag von vorn',
                'ich habe stopp gedrückt wie setze ich den auftrag fort',
                'die gravur dort fortsetzen wo sie aufgehört hat',
                'start fragt ob fortsetzen oder von vorn']}
for _sc in SCHEDE:
    _sc['risposta'] = _RISPOSTE_240.get(_sc['id'], _sc['risposta']) + _CODE_240.get(_sc['id'], '')
    if _sc['id'] in _IN_PIU_240:
        _sc['domande'] = _sc['domande'] + _IN_PIU_240[_sc['id']]

# 0.25.0, seconda parte: foto insieme, nodi, telecamera senza homing, permesso per la macchina
SCHEDE += [{'id': 'foto_insieme',
  'titolo': 'Mehrere nahe Fotos zusammen gravieren',
  'risposta': 'Lege die Fotos auf dieselbe Ebene, öffne die Einstellungen der Ebene (Doppelklick) → Bild → '
              '«Gruppierung» und wähle «Gemeinsame Zeilen»: Der Laser graviert sie Zeile für Zeile in einem '
              'Durchgang, dazwischen ist er aus. Die gravierten Punkte sind dieselben. Lohnt sich bei Fotos '
              'nebeneinander; «Automatisch» wählt selbst den schnelleren Weg.',
  'refs': [],
  'domande': ['zwei fotos zusammen gravieren',
              'die fotos werden nacheinander graviert',
              'mehrere fotos nebeneinander gleichzeitig',
              'weniger richtungswechsel bei vielen kleinen fotos',
              'gemeinsame zeilen']},
 {'id': 'nodi_posizione',
  'titolo': 'Einen Knoten um ein genaues Maß verschieben',
  'risposta': 'Klicke mit dem Knotenwerkzeug auf einen Knoten (Strg+Klick für weitere): Die Pfeiltasten verschieben '
              'ihn um 1 mm, mit Umschalt um 10, mit Strg um 0,1. Die Felder X und Y in der Leiste zeigen die '
              'Position der gewählten Knoten: Zahl eingeben und Enter, und nur sie bewegen sich.',
  'refs': [],
  'domande': ['einen knoten mit den pfeiltasten verschieben',
              'koordinaten eines knotens eingeben',
              'genaue position eines knotens',
              'einen knoten um einen millimeter bewegen']}]
_CODE_240B = {'claude': ' Das Bewegen der Maschine ist eine eigene Erlaubnis im selben Fenster: «Auch Maschinenbefehle erlauben '
           '(Referenzfahrt, Bewegungen, Rahmen, Luft)»; ist sie eingeschaltet, erscheint vor jeder Bewegung eine '
           'Frage auf dem Bildschirm.',
 'senza_finecorsa': ' Auch die Kamerakalibrierung geht: Du bestätigst Nullpunkt und Bereich, dann macht der Kopf '
                    'eine langsame Probefahrt mit ausgeschaltetem Laser.'}
_IN_PIU_240B = {'claude': ['kann claude die maschine bewegen', 'erlaubnis für maschinenbefehle'],
 'senza_finecorsa': ['kamera ohne endschalter kalibrieren']}
for _sc in SCHEDE:
    _sc['risposta'] = _sc['risposta'] + _CODE_240B.get(_sc['id'], '')
    if _sc['id'] in _IN_PIU_240B:
        _sc['domande'] = _sc['domande'] + _IN_PIU_240B[_sc['id']]

# 0.25.1: Fragen an Lucio und Berichte vom 24. bis 27.12.
SCHEDE += [{'id': 'kerf_segno',
  'titolo': 'Schnittfugen-Ausgleich: positiv oder negativ',
  'risposta': 'Gib eine positive Zahl ein: Sie ist die ganze Breite des Streifens, den der Laser wegnimmt, zum Beispiel '
              '0,15 mm. FreeLaserCut macht die Teile um die Hälfte größer und die Löcher um die Hälfte kleiner, so '
              'stimmen beide. Ist ein Loch zu weit, erhöhe die Zahl. Eine negative Zahl bewirkt das Gegenteil und hilft '
              'nur, wenn du kleinere Teile und weitere Löcher willst. Gilt für geschlossene Konturen im Modus Linie. '
              'Probiere es zuerst an einem Reststück.',
  'refs': ['T:Compensazione kerf', 'H:layers:settings'],
  'domande': ['kerf positiv oder negativ',
              'was bedeutet kerf',
              'welches vorzeichen hat die schnittfuge',
              'loch mit dem kerf kleiner machen',
              'die löcher werden zu groß',
              'macht positiver kerf die schlitze enger oder weiter',
              'schnittbreite ausgleichen']},
 {'id': 'disinstallare',
  'titolo': 'FreeLaserCut vom Computer entfernen',
  'risposta': 'Unter Windows: Windows-Einstellungen → Apps → Installierte Apps → FreeLaserCut → Deinstallieren. Unter '
              'Linux lösche die AppImage-Datei. Auf dem Mac ziehe FreeLaserCut aus dem Ordner Programme in den '
              'Papierkorb. Deine gespeicherten Projekte bleiben, wo sie sind.',
  'refs': [],
  'domande': ['wie lösche ich freelasercut',
              'freelasercut deinstallieren',
              'wie deinstalliere ich das programm',
              'freelasercut vom pc entfernen',
              'das programm vom computer löschen']},
 {'id': 'due_passate',
  'titolo': 'Er macht zwei Durchgänge, obwohl einer eingestellt ist',
  'risposta': 'Meist liegen zwei gleiche Formen übereinander, und der Laser graviert beide. Nimm Bearbeiten → Duplikate '
              'löschen (Alt+D). Bleibt es dabei, prüfe, ob dieselbe Form auch auf einer anderen Ebene liegt. Vor dem '
              'Start warnt FreeLaserCut, wenn es doppelte Formen auf derselben Ebene findet.',
  'refs': ['A:duplicates'],
  'domande': ['ein durchgang eingestellt aber er macht zwei',
              'der laser fährt zweimal über dieselbe linie',
              'warum schneidet er dieselbe kontur zweimal',
              'durchgänge auf eins aber er macht zwei',
              'alles wird doppelt graviert']},
 {'id': 'testa_ferma',
  'titolo': 'Die Kopfansicht bleibt stehen',
  'risposta': 'Sendet die Kopfkamera keine Bilder mehr, schreibt FreeLaserCut das in die Ansicht und versucht unter '
              'Windows und Linux, sie selbst neu zu öffnen. Du kannst es auch mit «Kamera neu öffnen» im selben Fenster '
              'tun. Passiert es oft, schließe die Kamera an einen anderen USB-Anschluss ohne Hub an und sende uns einen '
              'Bericht (Hilfe → Supportbericht senden).',
  'refs': ['T:Riapri la telecamera', 'H:send_report'],
  'domande': ['die kopfkamera ist eingefroren',
              'das bild der kopfansicht wird nicht aktualisiert',
              'die kopfkamera bleibt beim ersten bild stehen',
              'das mosaik ist ganz grau mit streifen']},
 {'id': 'partenza_lenta',
  'titolo': 'Der Kopf fährt langsam zum Anfang des Motivs',
  'risposta': 'Das ist die «Langsame Anfahrt zum Motiv»: Der Kopf fährt mit der gewählten Geschwindigkeit (anfangs '
              '3000 mm/min) statt mit Höchstgeschwindigkeit zum Anfang des Motivs und verliert so weniger leicht '
              'Schritte. Bei Maschinen, die ab 0.25.2 hinzugefügt werden, ist sie schon eingeschaltet, und das '
              'Startfenster des Auftrags sagt es beim ersten Mal. Ausschalten: Reiter Laser, Abschnitt '
              '«Leerfahrten», Häkchen entfernen. Verliert der Kopf zwischen zwei Formen Schritte, schalte dort '
              '«Langsamere Leerfahrten» ein.',
  'refs': ['T:Avvicinamento lento al disegno', 'T:Spostamenti a vuoto', 'T:Spostamenti a vuoto più lenti'],
  'domande': ['warum fährt der kopf am anfang des auftrags so langsam',
              'der kopf braucht lange bis zum motiv',
              'wie schalte ich die langsame anfahrt aus',
              'langsamen start des kopfes abschalten',
              'wozu dient die langsame anfahrt zum motiv',
              'der kopf startet mit höchstgeschwindigkeit und verliert schritte',
              'er verliert schritte wenn er von der referenzfahrt startet',
              'der laser verliert schritte bei leerfahrten']}]
SCHEDE += [{'id': 'calibra_assi',  # 1.0
  'titolo': 'Die Achsen kalibrieren: Die Maschine hält die Maße nicht ein',
  'risposta': 'Nötig, wenn ein Motiv von 100 mm mit 99 oder 101 herauskommt. Es geht mit GRBL-Maschinen, verbunden '
              'und referenziert. 1) Lege Karton oder zwei 5 cm breite Streifen entlang der beiden Seiten, die an '
              'der Referenzecke beginnen, befestige sie und stelle den Fokus ein. 2) Öffne Laser → '
              'Maschinenkonfiguration → «Achsen kalibrieren…». 3) Wähle bei «Womit misst du?» Messschieber oder '
              'Lineal: Je länger der Abstand, desto genauer die Messung. 4) Drücke «Rahmen», um zu prüfen, dass die'
              ' Linien auf den Karton fallen, setze die Schutzbrille auf und drücke «Starten»: Es graviert zwei '
              'Linien je Achse. 5) Miss von Mitte zu Mitte oder von der linken Kante der einen Linie zur linken '
              'Kante der anderen und trage die zwei Zahlen ein. 6) Meldet das Fenster, dass es stimmt, bist du '
              'fertig. Schlägt es eine Korrektur vor, drücke «Anwenden und neu referenzieren»: Es sichert die '
              'Einstellungen, schreibt die neuen Werte in die Steuerung und liest sie zurück. 7) Wiederhole den '
              'Test zur Bestätigung. Bei mehr als 2 % Unterschied verlangt es eine zweite Messung, bevor sich etwas'
              ' ändert. «Vorherige Werte zurücksetzen» macht es rückgängig. Es hilft nicht bei Kreisen, die sich '
              'nicht schließen, oder Zickzacklinien (das sind Riemen und Schrauben), und nicht bei den Zehnteln, '
              'die der Strahl beim Schneiden wegnimmt: Dafür gibt es den «Schnittspalt-Test…».',
  'refs': ['A:axis_calib', "T:Applica e rifai l'homing", 'T:Rimetti i valori di prima', 'A:kerf_test'],
  'domande': ['wie kalibriere ich die achsen',
              'ein quadrat von 100 mm misst 99',
              'achsen kalibrieren',
              'achskalibrierung',
              'ein teil von 100 mm kommt mit 99 heraus',
              'die maschine macht falsche maße',
              'schritte pro millimeter korrigieren',
              '$100 und $101 ändern',
              'maße der maschine kalibrieren',
              'achskalibrierung rückgängig machen',
              'das gravierte quadrat ist auf einer seite länger']}]
SCHEDE += [{'id': 'affina_testa',  # 1.0
  'titolo': 'Das Motiv passt in der Kopfansicht nicht zur Gravur',
  'risposta': 'Benutze «Mit dem letzten Auftrag verfeinern…» in der Kopfansicht, im Feld «Kalibrierung». Graviere '
              'ein Motiv von einigen Zentimetern auf hellem Material und bewege das Werkstück nicht: Der Kopf '
              'fotografiert es bei ausgeschaltetem Laser von mehreren Punkten und schlägt eine Korrektur vor, wenn '
              'sich die Kamera verschoben hat. «Diese verwenden» behält sie, «Zur vorherigen zurück» macht sie '
              'rückgängig. Die Kamera muss schon einmal kalibriert sein und mit dem Laser auf und ab fahren. Es '
              'geht bis eine Stunde nach dem Ende des Auftrags.',
  'refs': ["T:Affina con l'ultimo lavoro…", 'T:Usa questa', 'T:Torna alla precedente'],
  'domande': ['das motiv im video passt nicht zur gravur',
              'die kopfkamera hat sich verschoben',
              'kopfkamera mit einem auftrag korrigieren',
              'kalibrierung der kopfkamera verfeinern',
              'die kamera am kopf ist leicht daneben']}]
SCHEDE += [{'id': 'sensore_fiamma',  # 1.0
  'titolo': 'Alarm 12: der Flammensensor der Maschine',
  'risposta': 'Manche Maschinen, zum Beispiel von Longer, haben einen Flammensensor: Löst er aus, halten sie den '
              'Auftrag an und senden Alarm 3 und gleich danach Alarm 12. 1) Sieh sofort nach, ob es wirklich '
              'brennt, und lösche. 2) Wenn nicht, kann starkes Licht (Sonne, Strahler, eine Lampe in der Nähe) oder'
              ' Schmutz den Sensor getäuscht haben: Entferne das Licht und reinige ihn bei ausgeschalteter '
              'Maschine. 3) Löst er beim Schneiden aus, ist die kleine Flamme unter dem Strahl zu groß: mehr Luft, '
              'mehr Geschwindigkeit oder weniger Leistung. 4) Dann die Maschine entsperren ($X) und die '
              'Referenzfahrt wiederholen, denn die Position ist verloren. Baue ihn nicht aus: Er schützt dich.',
  'refs': ['A:unlock_m', 'H:home', 'H:fire_guard'],
  'domande': ['alarm 12',
              'die maschine stoppt mit flame sensor',
              'der flammensensor löst von selbst aus',
              'alarm 3 und dann alarm 12',
              'der longer hält an und meldet flame sensor']}]
