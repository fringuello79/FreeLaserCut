# FreeLaserCut — © 2026 fringuello79 — GPL-3.0-or-later
"""Archivio di Lucio in inglese (0.23.8, in prova): le stesse schede di schede_it, riscritte in inglese.

Regole di questo archivio:
- stessi id di schede_it, una scheda inglese per ogni scheda italiana; refs e «controlla» si prendono dalla scheda
  italiana (dicono su che cosa si appoggia la risposta nel programma: non dipendono dalla lingua);
- nelle risposte i nomi fra «…» sono i nomi veri dei comandi con il programma in inglese (i valori di locale/en.json):
  una prova lo controlla, così se una traduzione dell'interfaccia cambia la scheda va rivista;
- le domande non sono traduzioni parola per parola: sono i modi in cui chiede chi scrive in inglese;
- inglese britannico nelle risposte (colour, centre); le domande reggono anche la grafia americana (SINONIMI).
In più rispetto a schede_it, quello che al motore serve per una lingua nuova: radice(), SPLIT, SEGUITO, SFOGO, le
APERTURE, MODELLI e FRASI (le frasi di contorno di Lucio: frase italiana del programma → frase inglese).
"""
import re

from . import schede_it

LINGUA = "en"


def _s(ident, titolo, risposta, domande):
    return {"id": ident, "titolo": titolo, "risposta": risposta, "domande": domande}


SCHEDE = [
    _s("livello_spento", "Leaving a layer out of the job",
       "In the Layers table, untick the «Output» column: the layer stays in the project but is neither engraved nor "
       "shown in the preview. The «Visible» column, on the other hand, only hides the shapes on the canvas, without "
       "changing what gets engraved.",
       ["how do I turn off a layer", "exclude a layer from the job", "I don't want a layer to be engraved",
        "disable a layer without deleting it", "how do I skip a colour", "disable a single layer",
        "don't engrave the red layer", "remove a layer from the job", "leave one colour out of the engraving",
        "switch a layer off", "engrave only one layer", "hide a layer", "layer not to be engraved", "skip a layer"]),
    _s("ordine_livelli", "Layer order (cuts last)",
       "Layers are processed in table order, top to bottom. Select a layer and move it with «Move up» or «Move down». "
       "The cut normally goes last, otherwise the parts drop out before they are engraved: the «Cuts last» button does "
       "it for you. «Bring to front», by contrast, only changes the drawing on the canvas, not the cutting order.",
       ["how do I put the cut layer last", "layer order", "the laser cuts before engraving",
        "change the order of the layers", "engrave first then cut", "the piece falls before the engraving is finished",
        "move a layer up", "which layer runs first", "how do I decide what the laser does first",
        "change the processing sequence", "the cut must be the last thing", "cut after engraving"]),
    _s("fuori_piano", "Shapes outside the bed: the job won't start or the frame is as big as the bed",
       "The job includes everything on the layers set to output, shapes outside the bed included: that is why it won't "
       "start and the frame becomes as big as the bed. You can: tick «Selected objects only» in the Laser tab and "
       "select what you want to engrave; or move the test shapes to a layer with «Output» unticked; or use «Crop to "
       "bed» to remove the parts that stick out.",
       ["with shapes outside the work area the laser won't start", "the frame goes round the whole bed not the shape",
        "it tells me to change origin when I have objects outside", "engrave only part of the design",
        "I want to engrave only the selected object", "the frame is bigger than the design",
        "I have test pieces off the bed and it won't start", "the job goes outside the bed", "frame wrong, too big",
        "run only the selection", "how do I engrave just one shape", "the frame doesn't follow the shape",
        "engrave anyway with objects off the bed", "objects outside the bed", "it won't engrave if I have things outside",
        "job out of bounds"]),
    _s("solo_una_parte", "Engraving only one line or part of the design",
       "Select the line or part you want to engrave, then in the Laser tab tick «Selected objects only»: the rest "
       "stays on the canvas but is not engraved (the Frame also covers only that part). If the design is all one piece "
       "and you can't pick a single line, use «Ungroup» (Ctrl+U) first, or the Nodes tool to break it. If the lines "
       "to leave out are always the same, put them on another layer and untick «Output».",
       ["select only one line to engrave and leave out the rest of the design", "engrave only one line",
        "engrave only part of the design", "exclude some lines from the job", "I don't want to engrave the whole design",
        "burn just one part", "only engrave what I selected", "skip some lines", "cut only one outline of the design"]),
    _s("macro", "Creating a macro (a button with your own commands)",
       "Yes: in the Movement tab press «Macros…», then «New». Name the button and write the G-code or GRBL lines to "
       "send (for example M8 to switch the air on, or G90 and G0 X0 Y0 to park the head). The button appears in the "
       "Movement tab and sends those lines with one click. If a macro turns the laser on or changes the board "
       "settings, it asks for confirmation every time.",
       ["can I create macros?", "how do I make a macro", "macro", "custom button", "create a button with commands",
        "send commands with a button", "custom commands", "save g-code commands I use often",
        "a button to turn the air on", "a button to park the head", "write my own gcode commands"]),
    _s("partenza", "Starting from where I put the head",
       "In the Laser tab, under «Positioning» → «Start from»: «Absolute coords» (the default) puts the job where it sits "
       "on the bed on screen; «Current laser head position» starts it from where you moved the head, with the 9 dots to "
       "choose which point of the design goes under the head; with «User origin» you use a fixed point saved with the "
       "origin button («Clear origin» deletes it). Then «Frame» to check, and Start. The laser must be connected.",
       ["the job always starts from zero", "how do I start the laser from the head position", "start point of the job",
        "the head goes to the point but then starts from 0", "set the work origin", "user origin", "current position",
        "how do I set zero where I want", "engrave where I put the laser", "start from the corner of the piece",
        "how does user origin work", "the design doesn't go where I put the head", "centre the laser on a point",
        "engrave exactly on a spot on the piece", "start from where I say", "start from current position"]),
    _s("barra_strumenti", "The toolbar has disappeared",
       "If the toolbar beside the bed has been hidden: right-click a toolbar at the top and tick «Tools», or View → "
       "«Reset panel layout». After that it stays put.",
       ["I can't see the toolbar any more", "the bar on the left has gone", "how do I get the tools back",
        "I closed a panel and can't find it", "put the panels back as before", "the toolbar is missing",
        "the panels have disappeared", "reset the window", "lost toolbar", "restore the layout",
        "I can't see a command any more", "a button has gone, how do I get it back"]),
    _s("esporta", "Exporting to SVG or DXF",
       "File → «Export SVG…» or, from 0.23.5, «Export DXF…» (one DXF layer per layer, millimetres, exact curves). Not "
       "DWG: it is a closed format, but CAD programs open DXF. The whole project is saved with File → Save.",
       ["can I export to dxf", "save as svg", "export to dwg", "open the drawing in autocad",
        "pass the drawing to another program", "export the drawing", "save in a cad format", "export dxf",
        "export my design"]),
    _s("aria", "Air assist won't come on",
       "Air is switched on per layer («Air» column of the Layers table). The right command (M8, M7 or none) depends on "
       "the board: you try it and choose it in the guided machine setup (Settings). Makerbase DLC32 boards often need "
       "M7.",
       ["air assist doesn't come on", "the air doesn't start", "how do I turn on the compressor", "m7 or m8",
        "m7 m8 selector for the air", "the air only works by hand", "air assist not working",
        "the air pump doesn't run", "how do I switch the air on while cutting", "enable air assist"]),
    _s("direzione_scansione", "Engraving direction (angle, back and forth)",
       "In the layer editor («All settings»): «Scan angle» (0° horizontal, 90° vertical, 45° diagonal), "
       "«Bidirectional» to engrave in both directions, «Crosshatch (second pass at +90°)» for a second pass at right "
       "angles. If the edges come out like a comb when engraving back and forth, there is «Bidirectional scan "
       "correction».",
       ["engraving direction", "engrave vertically instead of horizontally", "scan angle", "engrave diagonally",
        "the laser engraves from right to left", "change the direction of the lines", "what does bidirectional mean",
        "engraving back and forth", "comb edges in the engraving", "staggered lines in the fill",
        "blurred text going back and forth", "jagged edges on fill"]),
    _s("mezzetinte", "Halftone and its cell",
       "With the «Halftone» method the photo becomes a grid of dots that grow with the dark areas, as in newspapers. "
       "«Halftone: cell» is the distance between the dots of the grid, in mm: smaller = more detail (on wood usually "
       "0.5–1 mm).",
       ["what does halftone cell mean", "how does halftone work", "newspaper effect on a photo",
        "what is the halftone cell", "photo with big and small dots"]),
    _s("altri_piani", "I can see the objects of the other plates",
       "The grey objects belong to the other work plates, shown for reference: they cannot be selected and are not "
       "engraved with this plate. Hide them by unticking «Show the other plates» (View menu, or the button next to the "
       "plate tabs).",
       ["I still see the drawings of the first plate", "shapes from the other plate are showing", "plate transparency",
        "grey objects under the drawing", "hide the other work plates", "the inactive plate is still visible",
        "grey shapes I can't select"]),
    _s("baud", "Port speed (baud)",
       "You don't usually need to touch it: GRBL boards use 115200 and «Detect machine» finds the right speed by "
       "itself. If needed, Laser → Machine setup → «Serial port speed». A USB port can be used by one program at a time: close the "
       "others.",
       ["where do I set the baud rate", "I can't find the baud settings", "serial speed",
        "I can't connect the machine", "the port is busy", "115200", "the laser won't connect over usb",
        "the laser doesn't connect", "com port in use"]),
    _s("unisci_nodi", "Joining two lines or two nodes",
       "«Edit nodes» tool (N): select the two endpoints and press J («Join nodes», merges them into one point) or "
       "Shift+J («Connect nodes», a straight segment between the two). For many segments that already touch there is "
       "Edit → «Join endpoints».",
       ["how do I join two lines", "join two nodes", "join nodes", "connect two ends", "close an open line",
        "the two lines stay separate", "merge two points", "join two paths", "join segments"]),
    _s("spezza", "Splitting or cutting a line at a point",
       "«Edit nodes» tool, right-click a node → «Split here» (B): a closed path opens there, an open one becomes two "
       "pieces. On a segment: «Remove the segment». Then «Ungroup» splits the pieces into objects.",
       ["how do I cut a line in two", "split a path", "break a closed path", "open a closed shape",
        "delete a piece of a line", "split a path into two pieces"]),
    _s("forbici", "Trim: removing the leftovers between crossings",
       "«Trim» tool (X): as you move over a line, the section between the two nearest crossings turns red; one click "
       "removes it.",
       ["scissors tool", "remove the bits of line between intersections", "trim lines", "cut off the excess",
        "delete the segments that stick out", "cut small segments at intersections", "trim"]),
    _s("fessure", "Slots of finger joints",
       "The notches are part of the outline of the piece: they are not separate objects, which is why «Ungroup» says "
       "there is nothing to separate. To change them: «Change slot width…» (only the slots of the size you give) or "
       "«Fit the joints to the thickness…» when you change material.",
       ["edit the joints", "change the slot width", "separate the slots of the joints", "joints for thicker plywood",
        "the tabs don't fit", "widen the slots", "fit the box to the thickness", "nothing to separate on the joints",
        "finger joints too tight"]),
    _s("distanza", "Keeping two objects at the same distance",
       "Use the Dimension tool (D), the ruler with the padlock: click the object that stays still, then the one that "
       "moves, and type the mm. The distance stays even when you move the first one. Double-click the dimension to "
       "change it, right-click to open the padlock or remove it. For equal gaps between several objects: «Distribute».",
       ["how do I keep two objects the same distance apart", "fixed distance between two shapes",
        "put two pieces 5 mm apart", "space objects by an exact amount", "equal gaps between objects",
        "dimension between two objects", "keep the distance when I move", "align at an exact distance",
        "distribute objects", "spacing between shapes"]),
    _s("allinea", "Aligning and centring",
       "Arrange → Align: «Align left», «Align right», «Align top», «Align bottom», «Center horizontally», «Center "
       "vertically», «Align centers». The shape you select first stays still and the others line up with it: click the "
       "first, Shift+click the others. If you take them all with a selection box they align to the bounding box of all "
       "of them. «Centre on the bed» (next to the X, Y numbers) takes the selection to the centre of the bed.",
       ["align two objects", "centre the design on the bed", "put it in the middle", "align left",
        "centre text on a circle", "centre one object on another", "centre two objects horizontally",
        "align vertically", "put one above the other centred", "centre in the middle",
        "which object stays still when I align", "centre an object on another without moving the first",
        "centring moves both objects", "align two shapes keeping one still", "align to the first selected shape",
        "how do I choose the reference shape for aligning", "align to a locked shape", "center objects"]),
    _s("foto_betulla", "A realistic photo on wood (birch)",
       "Use «Prepare photo…»: choose the image method (for wood usually a dither such as Jarvis or Stucki, or halftone), "
       "adjust contrast and brightness while looking at the real dots next to the original. Then run a «Material test» "
       "on your wood: with «Read the test photo…» FreeLaserCut learns how it responds (Learned materials). Line interval "
       "close to the spot size (0.08–0.1 mm on diodes), pale smooth wood.",
       ["how do I make a photo look realistic on birch", "engrave a photo on wood",
        "the photo comes out dark and muddy", "photo too burnt", "settings for a photo", "how do I engrave a portrait",
        "photo on plywood", "photo with little contrast", "which dithering for wood", "photo engraving"]),
    _s("taglio_spesso", "Cutting thicknesses that don't go through in one pass",
       "A 10 W diode often won't cut 3–4 mm plywood in one pass. Increase the layer's «Passes» (2–4) rather than "
       "slowing down too much, keep the air on, focus on the surface or just below it, and find the values with the "
       "«Material test» (in line mode too). The «Material library» gives a starting point based on your laser's optical "
       "power. To see straight away whether the cut goes through, the layer's Line tab has «All passes on one shape, "
       "then the next».",
       ["my 10 w laser can't do it in one pass", "it doesn't cut plywood", "how do I set the cutting depth",
        "how many passes to cut 4 mm", "the cut doesn't go through", "I can't cut 5 mm wood",
        "speed and power for cutting", "cutting parameters", "cut plywood", "incomplete cut",
        "not cutting all the way through"]),
    _s("png_trasparente", "PNG with a transparent background",
       "From 0.22.3 the transparent areas of a PNG are not engraved. If you see a white background, update "
       "FreeLaserCut (Help → «Check for updates…»).",
       ["png with white background", "the png isn't transparent", "it engraves the image background too",
        "remove the background", "transparent png"]),
    _s("sfumature_svg", "SVG with gradients",
       "From 0.23.8 an SVG shape filled with a gradient (linear or radial, also fading to transparent) is imported as a "
       "photo clipped to its shape, on an «Image» layer in «Grayscale»: the laser changes power point by point and the "
       "gradient shows. Speed and power are those of the fill layer: check them in the Layers table. Before, the shape "
       "came in solid black: if that still happens, update FreeLaserCut.",
       ["svg with gradients", "the gradient turns black", "I import an svg with a gradient and it is all black",
        "inkscape gradient", "engrave a gradient", "radial gradient", "gradient fill", "the gradient doesn't show",
        "how do I engrave a gradient", "gradient fading to transparent", "colour fade in an svg"]),
    _s("specchio", "Image the wrong way round / mirroring",
       "Arrange → «Mirror horizontally» or «Mirror vertically», or rotate it by 90°. It is also what you need to "
       "engrave the back of glass or acrylic. If an image comes in flipped on its own, update and send us a report.",
       ["the image is backwards", "mirror the design", "mirror", "flip", "it imported it upside down",
        "rotate by 90 degrees", "reverse the text", "flip horizontally"]),
    _s("pcb", "Printed circuit boards",
       "File → «Import…» reads Gerber files: you can choose the negative (to remove the paint where the copper is to "
       "be etched away) and the mirror for the bottom side. Typical method: painted board, the laser removes the "
       "paint, then ferric chloride.",
       ["make a printed circuit board", "engrave a pcb", "gerber", "pcb with the laser", "copper clad board",
        "pcb negative", "negative for a pcb", "gerber negative"]),
    _s("macchina_elenco", "My machine is not in the list",
       "Connect the laser and use Laser → Machine setup → «Detect machine…»: it reads the board and prepares the profile; then the "
       "guided setup asks for the corner of the 0 and runs the arrow test. If the model really is missing, tell us "
       "its name with Help → «Ask us to add your laser…»: we will add it.",
       ["my machine is not in the list", "I can't find my laser in the list", "my model is missing",
        "could you add my laser", "can I use another model's profile", "laser not recognised",
        "how do I set up a new machine", "laser profile", "is my machine supported", "is my model among the lasers"]),
    _s("sistema_proprio", "Machines with a system of their own (not GRBL)",
       "Some machines use a system of their own, different from GRBL commands, and for now FreeLaserCut does not "
       "drive them: they do not appear among the lasers to choose from. You can prepare the design in FreeLaserCut, "
       "save it as SVG and open it with the machine's own program.",
       ["my machine doesn't appear among the lasers", "my machine uses its own system",
        "does it work with a machine that isn't grbl", "my machine has its own software",
        "I can't find my machine in the list", "proprietary controller"]),
    _s("galvo", "Galvo, fibre or CO2 lasers with non-GRBL boards",
       "FreeLaserCut drives GRBL boards (diodes and many CO2 machines with GRBL boards), plus the K40 with the M2 "
       "Nano board. Galvo markers (fibre) and Ruida boards are not supported for running jobs yet.",
       ["does it work with a fibre laser", "galvo", "laser marker", "co2 laser ruida", "30w fiber laser",
        "smoothieware", "does it support co2 lasers"]),
    _s("calibra_camera", "Camera calibration can't see the dot",
       "It is nearly always the light: switch a light on over the bed, put down a pale, flat piece of cardboard and "
       "choose «Automatic» or «Engraved cardboard target only» rather than the dot alone. The dot must be inside the "
       "picture. If the image is skewed after calibration, do it again and send us a report straight afterwards.",
       ["I can't calibrate the camera", "the camera doesn't see the dot", "the dot is not accepted",
        "calibration succeeded but the image is oval", "camera calibration", "camera image distorted",
        "the camera won't calibrate", "I can't set up the camera"]),
    _s("wifi", "Connecting the laser over Wi-Fi",
       "Settings → «Laser Wi-Fi connection…». You need a board with built-in Wi-Fi (ESP32), a 2.4 GHz network and the "
       "PC on the same network. For long jobs the USB cable is safer: Wi-Fi can drop data. Some lasers (Falcon A1 Pro, "
       "A1C, T1) use a system of their own over Wi-Fi and need the cable.",
       ["connect the laser over wifi", "it won't connect to wifi", "the wifi drops during the job",
        "the board accepted the password but doesn't connect", "without a usb cable", "wireless",
        "the laser's network"]),
    _s("homing", "Homing to the wrong corner / axes reversed",
       "Settings → «Guided machine setup…»: choose the corner where your machine's 0 is (where the head goes when "
       "homing) and run the arrow test. Do not invert the axes if the head is already against the limit switch: "
       "homing first, then the opposite arrow.",
       ["homing to the wrong corner", "the head goes down instead of up", "it asks me to invert the axes",
        "the original homing is top left", "wrong homing", "set the homing corner", "inverted axes",
        "the arrows go the wrong way"]),
    _s("verifica", "The check before starting fails",
       "Untick «Check the G-code with the board before starting» in the Laser tab: some boards handle it badly. "
       "Update FreeLaserCut; if it carries on, send us a report.",
       ["the check fails", "the board stopped responding during the check", "check stuck",
        "the job doesn't start after the check", "the board's check mode", "verify and start stops",
        "verification failed"]),
    _s("lento", "The program is slow or jerky",
       "Update to the latest version. With big jobs switch off View → «Engraving trail on the bed»; close the camera "
       "view if you don't need it. If it stays slow, send us a report (Help → «Send a report to support…»): it "
       "contains the measurements we need.",
       ["the program is slow", "everything is sluggish", "it stutters while I work", "the program freezes",
        "it slows down while engraving", "freeze", "not responding", "laggy"]),
    _s("aggiornare", "Updating FreeLaserCut",
       "Help → «Check for updates…»: it downloads and installs the new version, then the program reopens by itself. "
       "You can also leave the once-a-day check on.",
       ["how do I update", "new version", "update", "download the latest version", "which version do I have"]),
    _s("rapporto", "Sending a report",
       "Help → «Send a report to support…»: you say what happened and FreeLaserCut adds the technical information (no "
       "projects). Photos go in only if you choose them: the ones saved by the camera with their box, up to 3 of your "
       "own with «Add photos…». You can read it before sending.",
       ["how do I report a problem", "send a report", "contact support", "there's an error, what do I do",
        "report a bug"]),
    _s("installazione", "It won't install on Windows",
       "On Windows 11, Smart App Control can block unsigned programs: install FreeLaserCut from the Microsoft Store. "
       "On a very old Windows 10 (never updated) the program won't start: update Windows.",
       ["it won't install", "windows blocks the installation", "it doesn't start on windows 10",
        "the installation fails", "smart app control"]),
    _s("rotativo", "Rotary for glasses and cylinders",
       "Laser → «Rotary (glasses, cylinders)…»: choose the type (rollers or chuck), the diameter and run «Test: one "
       "turn». It works either in place of the Y axis or on the Z axis.",
       ["how do I use the rotary", "engrave a glass", "rotary", "engrave a water bottle", "cylinder", "chuck",
        "tumbler"]),
    _s("autofocus", "Z axis and autofocus",
       "Laser → Machine setup → «Z axis and autofocus…», only with a motorised Z axis. With a probe wired to the board's Probe input, "
       "autofocus lowers the head until it touches.",
       ["autofocus", "z axis", "automatic focus", "touch probe", "autofocus doesn't work", "raise the head"]),
    _s("stampa_taglia", "Print and cut (stickers, labels)",
       "Tools → «Print and cut…»: FreeLaserCut adds two crosses and saves the PDF to print; then you take the head to "
       "the crosses (arrows and Firefly) and it cuts around. No camera needed.",
       ["print and cut", "cut around a sticker", "printed labels", "print and cut without a camera",
        "registration marks"]),
    _s("ritaglio_foto", "Clipping a photo with a shape",
       "Select the photo and a closed shape on top of it (heart, star, text…) → «Clip the photo with the shape». «Cut "
       "outline…» creates the cut along the edge; «Remove the clipping» brings the whole photo back.",
       ["crop a photo into a heart shape", "photo inside a star", "crop the photo", "mask on the photo",
        "round photo", "cut the photo with a shape", "clip a photo"]),
    _s("foto_negativo", "Photo as a negative (swapping lights and darks)",
       "Select the photo → «Prepare photo…» and tick «Negative»: lights and darks swap. It is for materials the laser "
       "lightens (slate, stone, anodised aluminium, dark paint): if you choose that material in the window, the "
       "negative switches on by itself. The same «Negative» box is also in the settings of the photo's layer.",
       ["how do I make a negative", "negative of a photo", "photo as a negative", "invert a photo",
        "invert the colours of a photo", "invert the image", "swap black and white", "invert light and dark",
        "photo on slate", "engrave a photo on stone", "photo on anodised aluminium",
        "the photo comes out reversed, light where it should be dark", "the laser lightens the material"]),
    _s("vettorizza", "Tracing an image",
       "Select the image → «Trace image…» (also from a right-click on the photo): it becomes paths to cut or fill. "
       "Afterwards, «Simplify paths…» removes the extra nodes.",
       ["vectorise an image", "turn a drawing into lines", "from photo to vector", "trace",
        "too many nodes after tracing", "edit the lines of a photo", "turn a photo into lines", "what is trace for",
        "vectorize"]),
    _s("salda", "Merging overlapping shapes (Weld)",
       "Select the shapes and use «Weld»: they become a single outline, with no inner lines burnt twice. For two "
       "shapes there are also Union, Difference, Intersection and Exclude.",
       ["merge two overlapping shapes", "remove the inner lines", "weld the letters", "fuse shapes",
        "subtract one shape from another", "difference between shapes", "punch a hole in a shape",
        "combine two paths", "merge two shapes into one", "boolean"]),
    _s("testo_curvo", "Curved text or text on a line",
       "Select the text and a line or shape → Tools → «Text on path…»: the text follows the curve and stays editable.",
       ["write in a circle", "curved text", "text on a path", "text in an arc", "text around a circle"]),
    _s("testo_variabile", "Serial numbers, dates and CSV",
       "In the text, write the placeholders in braces: {N} serial number, {N:3} with three digits, {DATA} the date, "
       "{ANNO} the year, {ORA} the time, or the name of a CSV column. Tools → «Variable text…» for the starting number "
       "and the file. They work in QR codes too.",
       ["automatic numbering", "variable text", "serial numbers", "names from an excel file", "csv",
        "engrave the date", "numbered tags"]),
    _s("qr", "QR codes and barcodes",
       "Tools → «QR code or barcode…»: QR, Code 128, EAN-13/8, UPC-A, Code 39, engraved as a fill.",
       ["qr code", "make a qr code", "barcode", "bar code"]),
    _s("nesting", "Arranging parts on the material (nesting)",
       "Arrange → «Optimize space (nesting)…»: it arranges the parts with the least waste on the bed, on a rectangle "
       "or on an offcut. «Merge common cut lines» cuts shared sides only once."
       " With «Custom rectangle» the window remembers the size and can draw the sheet border (on layer T1, "
       "never engraved). It stays open: change a value and press «Arrange again».",
       ["draw the nesting rectangle border",
        "nesting without typing the size again every time",
        "try nesting again with a different size",
        "nesting", "save material", "arrange the parts on the sheet", "use offcuts", "fit the parts on the panel",
        "waste less space", "arrange objects automatically", "make everything fit on a piece of wood",
        "I have a piece of wood left over", "organise the parts so they fit", "lay out the objects by itself"]),
    _s("linee_comuni", "A shared side cut only once",
       "Arrange → «Merge common cut lines»: when two parts touch along a side, that side is cut only once.",
       ["cut the shared line only once", "two rectangles touching, it goes over twice", "double line",
        "shared sides", "avoid burning the same line twice"]),
    _s("serie", "Copies in a grid or a circle",
       "Arrange → «Grid array…» (rows and columns, spacing, numbering) or «Circular array…»; «Copy along a path…» to "
       "repeat a shape along a line.",
       ["make lots of copies", "repeat an object in a grid", "copies in a circle", "array",
        "duplicate in rows and columns"]),
    _s("gcode", "Saving or sending a G-code",
       "File → «Save G-code…» writes the job to a file to use later or on another machine; «Run a G-code file…» sends "
       "a ready-made file to the machine, with a preview.",
       ["save the gcode", "export the g-code", "use a gcode file", "send an nc file to the machine", "usb stick"]),
    _s("lucciola", "A dot to see where the laser is (Firefly)",
       "The Firefly switches the laser on at very low power so you can see where it points: button in the Laser tab, "
       "or its keyboard shortcut. It switches off by itself.",
       ["laser dot for aiming", "turn the laser on at minimum", "see where the laser points", "firefly", "test fire",
        "turn on the laser's little light", "little light to see where it points", "laser pointer",
        "see if it is aiming right", "faint dot for aiming", "positioning light"]),
    _s("pausa_stop", "Pause, stop and resume",
       "«Pause / resume» stops the head and starts it again from the same point; «Stop» interrupts the job and "
       "switches the laser off. If a job was interrupted (power, cable), FreeLaserCut offers to resume it from where "
       "it stopped, after homing. The program's «Stop» goes through the computer and the cable: it does not replace "
       "the machine's emergency stop button.",
       ["pause the job", "stop the laser", "resume an interrupted job", "the power went off", "emergency stop"]),
    _s("anteprima", "Preview and estimated time",
       "Laser → «Preview…»: it simulates the job with the estimated time and the result on the material. With big "
       "jobs «Show travel moves» is switched on by hand.",
       ["how long does it take", "job preview", "simulation", "estimated time", "see how it will come out"]),
    _s("test_materiale", "Finding the right power and speed",
       "Laser → Materials → «Material test…» engraves a power × speed grid with labels; pick the best square. The «Material "
       "library…» gives starting values, adapted to your laser's optical power.",
       ["what power do I use", "which speed for wood", "material test", "settings for leather", "material library",
        "values for mdf", "settings for acrylic", "explain the material test", "understand the material test",
        "material thickness"]),
    _s("potenza_ottica", "Laser power (watts) and the machine's name",
       "The real watts go in «Your laser's optical power» (in the material library and in the profile): they are used "
       "to estimate the values. The profile name is the laser's name; with several lasers you choose from «Laser in "
       "use».",
       ["where do I put the laser's watts", "give the laser a name", "I have two lasers", "change laser",
        "power of my diode"]),
    _s("note", "Project notes",
       "From 0.23.5, the «Notes» tab at the bottom right of the bed opens a sheet for notes about the project. Before "
       "that: a text on a layer with «Output» unticked, or the layer's name.",
       ["add a note to the project", "notes on the project", "write a note", "reminder in the file", "insert notes",
        "where do I write notes"]),
    _s("lingua", "Changing language",
       "Settings → «Language»: Italian, English, Spanish, French, Portuguese, German. It takes effect at the next "
       "start.",
       ["change language", "switch to italian", "language", "program in spanish"]),
    _s("aiuto", "Finding out what a command does",
       "Help → «What's this?»: moving the mouse over a command you read what it does (clicks do nothing; Esc to "
       "leave). «Search a command» (Ctrl+F) finds a command when you type a word. The Help menu also has the video "
       "tutorials.",
       ["where do I find a command", "what does this button do", "tutorial", "program guide", "look for a feature",
        "clicks don't work"]),
    _s("k40", "K40 with the M2 Nano board",
       "Laser → Machine setup → «Connect a K40 (M2 Nano board)…», with the USB cable, without changing the board. On the K40 the "
       "power is set with the knob on the machine. It is still in testing: if something is wrong, send us a report.",
       ["k40", "m2 nano", "connect the k40", "constant power on the k40", "the k40 is jerky"]),
    _s("telefono", "Following the job from your phone",
       "Laser → «Phone control…»: with the phone on the same Wi-Fi you open the page (QR code) with progress, camera, "
       "pause and stop.",
       ["control from the phone", "see the job on my mobile", "smartphone app", "remote control from the phone",
        "control the laser from the phone with the webcam", "see the camera on my mobile", "connect the phone",
        "how do I connect my phone"]),
    _s("claude", "Connecting an AI (Claude)",
       "Help/Tools → «Connect to Claude (MCP)…»: tick «Allow Claude to control FreeLaserCut from this PC» (it is off "
       "by default), install the extension and you can ask in a chat to draw and prepare jobs, also on several "
       "plates, and to write the project notes. The laser is always started by a person.",
       ["artificial intelligence", "connect claude", "ask the ai to draw", "mcp"]),
    _s("converti", "Convert to path",
       "It turns texts, rectangles, ellipses and parametric shapes into paths you can edit node by node. The "
       "parameters are lost (text, radius, font): do it last.",
       ["convert to path", "edit the letters of a text", "turn text into curves", "what is convert for"]),
    _s("cerchio", "Drawing a circle or an ellipse",
       "«Ellipse and circle» tool in the toolbar (E key): drag on the bed and, holding Shift, you get a perfect "
       "circle; with Ctrl it starts from the centre. For a circle with an exact diameter, type the same width and "
       "height in the boxes at the top, or Tools → «Create shape with exact dimensions…».",
       ["circle", "how do I make a circle", "how do you draw a circle", "make a circle", "draw a circle",
        "where is the circle", "I need a circle", "perfect circle", "circle 50 mm in diameter", "make a round shape",
        "ellipse", "draw an oval", "oval"]),
    _s("misure", "Shapes with exact sizes",
       "Type width and height in the boxes at the top (they accept sums: 120/3, *2, 5cm) or Tools → «Create shape "
       "with exact dimensions…». The padlock keeps the proportions.",
       ["draw a rectangle 50 by 30", "exact sizes", "resize to an exact size", "change the size in mm",
        "keep the proportions", "scale something", "give a shape a size", "change the size", "enlarge to a size",
        "make it smaller", "if I change one size the other changes too", "unlock the proportions",
        "proportions padlock", "change only the width"]),
    _s("raggio", "Rounded corners",
       "Select a rectangle, polygon or star and type the «Corner radius» in the Properties; with «A radius for each "
       "corner» you round them one by one. On a path: «Edit nodes» tool → «Round the corner…».",
       ["round the corners", "corner radius", "round corners", "chamfer a corner",
        "curve the side of a rectangle", "make a curved side", "round off a side", "fillet"]),
    _s("blocca_gruppo", "Locking or grouping",
       "«Group» joins the selection into a single object («Ungroup» undoes it); «Lock» stops you moving or editing by "
       "mistake («Unlock» to go back).",
       ["group", "lock an object", "I don't want to move it by mistake", "split a group"]),
    _s("importa", "Importing files",
       "File → «Import…» (or drag onto the canvas): SVG, DXF, images, .lbrn2 projects. «Import rotated by 90°» for "
       "files drawn the other way round.",
       ["import an svg", "open a dxf", "open a file from another laser program", "load an image", "drag a file"]),
    _s("piano_ruotato", "A long bed shown horizontally",
       "In the guided machine setup you can turn the bed by 90° (for example a 400 × 920 bed seen horizontally). "
       "Files drawn the other way come in with «Import rotated by 90°».",
       ["rotate the work bed", "see the bed horizontally", "400 by 920 bed", "rotated bed"]),
    _s("schizzo", "Removing the background from a photo (subject)",
       "In «Prepare photo…» untick «Find the subject automatically» and choose what to keep yourself with the «Keep» "
       "brush.",
       ["the subject selection doesn't work", "remove the background from a photo", "cut out the subject",
        "keep only part of the photo"]),
    _s("guardia", "Safety: flames",
       "Laser → Safety → «Flame guard…» (off by default): with a camera looking at the bed, if it sees a flame it stops the "
       "job. It is an extra help: the laser must never be left alone.",
       ["if it catches fire", "flame while cutting", "fire safety", "fire alarm"]),
    _s("backup", "Board settings changed",
       "Laser → Machine setup → «Controller settings backups…»: FreeLaserCut saves the parameters ($$) by itself and from here you "
       "put them back as they were.",
       ["I messed up the board settings", "restore the grbl parameters", "backup of the $$",
        "I changed a $ and it doesn't work any more"]),
    _s("contorno", "Seeing where it will engrave (frame)",
       "«Frame»: the head runs round the perimeter of the job with the laser off (or with the Firefly) before "
       "starting.",
       ["frame", "see where it engraves", "outline of the job", "perimeter before starting", "framing"]),
    _s("homing_cosa", "Alarm or machine locked",
       "Run «Homing»: the head goes to the limit switches and zeroes the position. «Unlock machine ($X)» clears the "
       "alarm without homing, only if you know where the head is.",
       ["machine in alarm", "alarm", "unlock the laser", "the head doesn't move",
        "the arrows don't move the head"]),
    _s("non_incide", "I press Start but it doesn't engrave / the laser doesn't fire",
       "Check in this order: 1) the laser is connected (Laser tab, «Connect»); 2) the shapes are on a layer with "
       "«Output» ticked and power not at 0; 3) try the Firefly: if you can't see the dot, the problem is on the "
       "machine (laser module switched off, laser cable unplugged, protective cap on); 4) if the head moves but "
       "leaves no mark, raise the power or slow down and check the focus. If still nothing: Help → «Send a report to "
       "support…».",
       ["I press start and it doesn't engrave", "it doesn't engrave", "the laser doesn't turn on",
        "the head moves but doesn't burn", "the laser doesn't fire", "it doesn't mark the wood",
        "the laser follows the path but engraves nothing", "when I send the job nothing happens",
        "the laser is off during the job", "the beam doesn't start", "can you check why it doesn't engrave",
        "why isn't it working", "it runs the whole job with no burn", "the laser emits no light"]),
    _s("interfaccia", "Going back to the Classic screen (or to the Workbench)",
       "Settings → «Interface» → «Classic (menus and panels)» or «Workbench (full-screen bed)». It takes effect at "
       "the next start.",
       ["I want the classic screen", "go back to the old interface", "the screen has changed",
        "workbench interface", "remove the workbench", "put the menus back", "strange new screen",
        "change interface", "I can't see the menus at the top any more", "classic mode"]),
    _s("colori", "The colours at the bottom (layers)",
       "Each colour in the bar at the bottom is a layer, with its own settings (power, speed, fill or line). Click a "
       "colour: the selection moves to that layer, and so do new drawings. T1 is the guides layer, which is never "
       "engraved.",
       ["what are the colours at the bottom for", "what are the little coloured squares", "the colour bar",
        "change the colour of a shape", "put some text on another layer", "what does T1 mean", "assign a colour",
        "layer colours"]),
    _s("livello_nuovo", "Making a new layer or changing colour (in the Workbench too)",
       "In the Workbench, on the left in the layers column: «+ New layer…» and choose a colour; if a shape is selected "
       "it moves to that layer, otherwise the next drawings are made on it. To change the colour of a shape: select it "
       "and click the colour next to the layer's name, or the layer button in the selection bar, or right-click and "
       "«Layer» in the centre. In the Classic interface: select the shape and click a colour in the bar at the bottom. "
       "In both: Edit → «Change layer (colour)…».",
       ["how do I add a layer", "create a new layer", "I can't create new layers with different colours",
        "it only lets me work on the light blue layer", "add a layer", "new layer in the workbench",
        "change the colour of a layer", "where are the layer colours in the workbench",
        "I can't find the coloured layer squares", "put a shape on another layer"]),
    _s("movimento", "Moving the head: arrows, step and joystick",
       "«Movement» panel: the arrows move the head by the chosen step (0.1–100 mm); the «Joystick» moves it "
       "continuously while you hold and drag, further = faster. From the keyboard: the arrow keys, Alt+1…5 for the "
       "step. You also find «Go to» and the saved positions there. The laser must be connected.",
       ["how do I move the head", "where are the laser movements", "joystick", "how do I set up the joystick",
        "move the laser by hand", "arrows to move the head", "jog", "arrow step", "move by a tenth",
        "take the head to a point", "the head moves too far", "manual movement"]),
    _s("scatola", "Making a box",
       "FreeLaserCut has no box generator of its own. Tools → «MakerHub tools» opens Forma Lab (an outside service, "
       "an account is needed): you design the box and send it to FreeLaserCut from there, and it lands on the bed. Or "
       "you import a box as SVG or DXF. Then «Fit the joints to the thickness…» for your material.",
       ["create a box", "make a box with finger joints", "box", "box generator", "interlocking box", "make me a box",
        "jewellery box", "wooden crate"]),
    _s("galleria", "The Gallery",
       "File → «FreeLaserCut Gallery…» to see and download other people's projects; «Share to the Gallery» to publish "
       "yours (the project notes are not published).",
       ["where is the gallery", "project gallery", "share a project", "other users' projects", "publish my work",
        "download ready-made projects"]),
    _s("nomi_comandi", "Names under the icons",
       "Settings (or Help) → «Help level» → «Beginner: names under the commands and explanations».",
       ["put the names under the commands", "labels under the icons", "I don't understand what the icons are",
        "button names", "beginner mode", "command labels"]),
    _s("piani", "Adding a work plate",
       "Edit → «Work plates» → «New work plate» (or «Duplicate plate» to start from a copy). Each plate is a job of "
       "its own with the same machine and the same layers: while the laser engraves one, you prepare the next. The "
       "objects of the other plates show in grey («Show the other plates» to hide them).",
       ["how do I add a plate", "new work plate", "add another plate", "several work plates",
        "create a second plate", "prepare the next job while it engraves", "duplicate the plate", "work plates"]),
    _s("separa", "Ungroup and Break apart",
       "Arrange → «Ungroup»: it undoes a group, and on a path made of several figures it gives one shape per figure "
       "(holes stay with their outline). Edit → «Break apart»: it splits absolutely everything, holes included (a "
       "letter O becomes two circles).",
       ["where is the ungroup command", "separate", "split a group", "break a path apart", "separate the letters",
        "detach the shapes", "ungroup does nothing", "split a shape into pieces"]),
    _s("modo_linea", "Setting a layer to cut (or engrave) along the line",
       "In the layer settings choose the «Line» mode: the laser follows the outline (a cut or an engraved line). "
       "«Fill» instead fills the inside with lines, «Image» is for photos. To cut: high power, low speed and, if "
       "needed, more «Passes»; you find the right values with the «Material test».",
       ["how do I set it to cut a line", "cut along the outline", "line mode", "difference between line and fill",
        "the laser fills instead of cutting", "I want to cut not engrave", "engrave only the outline",
        "do just the edge", "layer mode", "set up the cut"]),
    _s("tratteggio", "Dashed line",
       "Yes, you can: in the layer settings («All settings»), Line tab, tick «Dashed line (perforation)» and choose "
       "«Stroke on» and «Stroke off» in mm. It is for cardboard folds and for lines to tear by hand. If you only want "
       "the part to stay attached to the sheet, right next to it there is «Tabs (the part stays attached to the "
       "sheet)».",
       ["dashed line", "make a broken line", "dotted line", "dashes", "cut in dashes", "leave some tabs",
        "the piece falls out, I want it to stay attached", "cut in dashes to fold cardboard", "tear-off line",
        "perforation"]),
    _s("deforma", "Warp",
       "Edit → «Warp»: «Perspective warp (4 points)» with four handles on the corners, to fit a design to a piece "
       "that is crooked or seen at an angle; «Grid warp (16 points)» to bend it softly (flags, waves, curved "
       "lettering). Enter or double-click applies, Esc cancels.",
       ["how does warp work", "distort a design", "bend some text", "perspective",
        "fit the design to a crooked piece", "flag effect", "distort", "skew an image", "when is warp useful"]),
    _s("puzzle", "Making a jigsaw puzzle",
       "Tools → «Photo puzzle…»: choose the photo (and, if you like, a closed shape as the outline), the size and the "
       "number of pieces. FreeLaserCut draws the interlocking pieces, different every time, and prepares two layers: "
       "the photo to engrave and the cuts in Line mode.",
       ["how do I make a puzzle", "puzzle from a photo", "create a jigsaw", "puzzle pieces",
        "heart-shaped puzzle"]),
    _s("scultura", "3D sculpture and relief",
       "Two ways, in Tools: «3D sculpture from a model…» takes an .stl or .obj file (or a built-in one) and slices it "
       "into layers to glue, or into interlocking profiles; «3D relief on board (in testing)…» carves the board in "
       "layers from a greyscale image or from a model seen from above, with a depth test first.",
       ["make a 3d sculpture", "stl 3d model", "object in slices", "3d relief", "carve wood", "bas-relief",
        "engrave deep in layers", "3d mode", "obj file"]),
    _s("fallo_tu", "I give you the sizes, will you draw it?",
       "For simple parts: Tools → «Create shape with exact dimensions…» (rectangle, circle, polygon or gallery "
       "shape, with exact width, height and centre). To describe more complicated parts in words: Help → «Connect to "
       "Claude (MCP)…» and ask in the chat; the laser is always started by a person.",
       ["if I give you the sizes will you make it", "draw me two parts", "make me a shape with these sizes",
        "can you draw it", "create a part for me", "make me a rectangle 10 by 20", "draw it for me"]),
    _s("webcam_pc", "The PC's webcam switches on by itself",
       "That is normal: at start-up and when you connect the laser FreeLaserCut looks for cameras (on the bed or on "
       "the head), and the search briefly switches on the PC's webcam too. If you don't use cameras, in the Camera "
       "panel choose «No camera»: it remembers and no longer switches it on. With ⟳ you look for it whenever you "
       "want.",
       ["the pc webcam turns on", "why does the webcam activate",
        "the webcam light comes on when I open the program", "the program uses my webcam",
        "turn off the computer's camera", "webcam privacy", "I don't want it to use the laptop camera"]),
    _s("passate_forma", "With several passes it goes back to each shape one pass at a time",
       "By default, with several passes, the laser goes round all the shapes of the layer for each pass. If you want "
       "it to finish one shape (all the passes) before going to the next: layer settings («All settings»), Line tab, "
       "tick «All passes on one shape, then the next». Holes still come before their outline.",
       ["it does one pass on all the holes and then starts again",
        "all the passes on one hole before moving to the next",
        "the laser makes pointless rounds with several passes", "finish one piece before moving to the next",
        "three passes in a row on the same hole", "order of the passes", "passes one shape at a time"]),
    _s("stessa_misura", "Giving several objects the same width or height",
       "Arrange → «Same width as the first selected» or «Same height as the first selected»: click the object with "
       "the right size, Shift+click the others, then the command. The first one does not change.",
       ["make two objects the same width", "same width", "same height", "same size as another object",
        "copy the size from one shape to another", "make two rectangles the same height"]),
]

# refs e «controlla» sono quelli della scheda italiana con lo stesso id
_IT = {s["id"]: s for s in schede_it.SCHEDE}
for _x in SCHEDE:
    _x["refs"] = list(_IT[_x["id"]]["refs"])
    if _IT[_x["id"]].get("controlla"):
        _x["controlla"] = True
del _x

DOMANDE_COMANDI = {
    "new": ["how do I start a new project", "blank page", "clear everything and start again", "new file",
            "open an empty project"],
    "open": ["open a saved project", "reopen yesterday's work", "where are my projects", "open an flc file",
             "load a project"],
    "new_window": ["two projects at once", "open another window", "work on two files at the same time"],
    "open_in_window": ["open a project in another window", "compare two projects side by side"],
    "save": ["how do I save", "save the project", "I don't want to lose my work", "saving",
             "I'm afraid of losing the drawing"],
    "save_as": ["save under another name", "make a copy of the project", "save a different version", "save as"],
    "gallery_share": ["publish my project", "share a job with others", "put my design in the gallery"],
    "gallery_open": ["ready-made projects to download", "ideas to engrave", "where do I find free designs", "gallery",
                     "other users' work"],
    "import": ["how do I put a photo in the program", "load an image", "open an svg", "insert a logo", "open a dxf",
               "add a drawing from a file", "open a pdf", "open a project made with another program", "add a jpg",
               "import"],
    "import_rot": ["the drawing comes in rotated", "import rotated", "the file is portrait but the bed is landscape"],
    "export": ["save as svg", "export for inkscape", "pass the drawing to another program", "export the drawing"],
    "export_dxf": ["save as dxf", "export for autocad", "dxf for cad", "export to dwg"],
    "save_gcode": ["save the gcode", "put the job on a usb stick", "nc file", "export the g-code",
                   "work without a pc"],
    "run_file": ["I already have a gcode file, how do I send it", "run a gcode made with another program",
                 "open an .nc file"],
    "quit": ["close the program", "exit"],
    "plate_new": ["add a plate", "second work sheet", "several jobs in the same project", "new plate"],
    "plate_next": ["go to the next plate", "switch to the other plate"],
    "plate_prev": ["go back to the previous plate"],
    "plate_dup": ["copy a whole plate", "duplicate the plate with everything on it"],
    "plate_rename": ["give the plate a name", "rename the plate"],
    "plate_overview": ["see all the plates together", "overview of the plates"],
    "plate_delete": ["delete a plate", "remove a plate I don't need"],
    "plate_ghosts": ["I see the other plate's drawings in grey", "remove the transparency of the other plates",
                     "grey shapes that can't be selected"],
    "undo": ["go back", "undo the last thing", "I made a mistake, how do I go back", "ctrl z"],
    "redo": ["redo what I undid", "repeat"],
    "cut": ["cut and paste", "move to another project"],
    "copy": ["copy a shape", "copy and paste"],
    "paste": ["paste", "where does what I paste end up"],
    "paste_in_place": ["paste in the same place", "paste without moving"],
    "duplicate": ["make a copy of an object", "duplicate", "clone a shape", "make another one the same"],
    "delete": ["delete an object", "remove a shape", "remove some text"],
    "select_all": ["select everything", "pick all the objects"],
    "invert_sel": ["select everything except this", "invert the selection"],
    "sel_open": ["find the open lines", "shapes that aren't closed", "why doesn't it fill the shape"],
    "sel_open_fill": ["the fill doesn't work on some shapes", "open shapes in the fill"],
    "sel_contained": ["select the shapes inside too", "pick the holes together with the outline"],
    "to_path": ["turn text into curves", "edit the letters one by one", "convert to path", "detach the letters"],
    "deform4": ["put in perspective", "fit the design to a crooked piece"],
    "deform16": ["bend some text", "flag effect", "soft warp"],
    "slots": ["widen the slots", "the notches are too tight", "change the size of the slots"],
    "slots_thick": ["fit the box to thicker wood", "I changed plywood thickness", "the joints don't fit"],
    "trace": ["turn a photo into lines", "vectorise", "from image to a drawing to cut", "trace over an image",
              "make the outline of a jpg logo"],
    "photo": ["fix a photo before engraving it", "better-looking photo on wood", "photo contrast",
              "prepare a portrait", "remove the background from the photo", "the photo comes out dark"],
    "close_paths": ["close an open shape", "the line doesn't close", "close the paths"],
    "join": ["join lots of segments", "the lines touch but are separate", "join the pieces of a dxf"],
    "node_join": ["join two points", "merge two nodes"],
    "node_break": ["split a line at a point", "open a closed shape", "cut the line here"],
    "node_delete": ["remove a point", "delete a node"],
    "node_corner": ["make a sharp corner", "corner point"],
    "node_smooth": ["soften a corner", "smooth curve at a point"],
    "node_fillet": ["round a corner of a path", "fillet two lines"],
    "node_symmetric": ["same handles on both sides", "make the handles of a node symmetric"],
    "node_nohandles": ["remove the handles from a node", "delete the handles of a curve", "node without handles"],
    "node_curve": ["make a straight segment curved", "give handles to a straight line"],
    "node_insert": ["add a point to the line", "insert a node"],
    "node_mid": ["point in the middle of the line", "find the middle of a side"],
    "node_straight": ["straighten a curve", "make a segment straight"],
    "node_cut_seg": ["remove a piece of line", "delete a segment"],
    "node_connect": ["connect two points with a line", "draw a line between two ends"],
    "break": ["split into pieces", "detach the holes from the shape", "break apart"],
    "reverse": ["change the cutting direction", "the laser cuts the wrong way round"],
    "duplicates": ["double lines", "the laser goes over the same line twice", "remove the duplicates",
                   "identical overlapping shapes"],
    "offset": ["bigger outline around the shape", "border around some text", "enlarge a shape by a few mm",
               "make a frame around it", "offset", "inner outline"],
    "laser_here": ["take the laser to that point on the canvas"],
    "simplify": ["too many nodes", "the drawing is heavy", "jagged lines", "simplify"],
    "lock": ["lock an object", "I don't want to move it by mistake", "pin the background photo"],
    "unlock": ["unlock an object", "I can't select a locked shape"],
    "group": ["group", "keep several objects together", "move several shapes together"],
    "ungroup": ["ungroup", "split a group", "separate the letters of some text"],
    "weld": ["join letters that touch", "remove the inner lines", "weld", "fuse overlapping shapes"],
    "union": ["unite two shapes", "sum of shapes"],
    "difference": ["punch a hole in a shape with another", "subtract", "make a heart-shaped hole"],
    "intersection": ["keep only the common part", "intersection"],
    "xor": ["remove the overlapping part", "exclude"],
    "crop_shape": ["cut a drawing with a shape", "keep only the part inside the circle"],
    "crop_bed": ["remove what sticks out of the bed", "cut off what is outside the area"],
    "photo_clip": ["heart-shaped photo", "crop a photo with a star", "round photo", "mask on the photo"],
    "photo_unclip": ["bring back the whole photo", "remove the photo clipping"],
    "photo_cut_outline": ["cut around the photo", "cut outline of the photo"],
    "flip_h": ["mirror", "turn it round left to right", "flip", "mirrored text for glass"],
    "flip_v": ["turn upside down", "mirror vertically"],
    "rot_cw": ["rotate by 90 degrees", "turn the image"],
    "rot_ccw": ["rotate the other way", "turn anticlockwise"],
    "align_left": ["align left", "put in a column on the left"],
    "align_right": ["align right"],
    "align_top": ["align top", "put them all on the same row at the top"],
    "align_bottom": ["align bottom", "rest everything on the same line"],
    "align_hcenter": ["centre left to right", "centre some text under a drawing", "centre horizontally"],
    "align_vcenter": ["centre top to bottom", "centre vertically"],
    "align_center": ["put an object in the centre of another", "centre the text in the circle", "same centres"],
    "dist_h": ["same distance between the objects horizontally", "space evenly", "distribute"],
    "dist_v": ["same distance vertically", "evenly spaced rows"],
    "same_w": ["same width", "make two shapes the same"],
    "same_h": ["same height"],
    "tool:quota": ["put two objects 5 mm apart", "exact distance between two shapes", "keep the distance fixed"],
    "ties_show": ["see the fixed distances", "dimensions between objects"],
    "ties_clear": ["remove the fixed distances", "free the linked objects"],
    "grid_array": ["lots of copies in rows and columns", "grid of key rings", "repeat 20 times", "array"],
    "circ_array": ["copies in a circle", "arrange around a centre", "petals in a circle", "arrange in a circle"],
    "along_path": ["repeat a shape along a line", "copies along a path"],
    "nest": ["waste less material", "arrange the parts on the sheet", "use an offcut of wood", "nesting",
             "make everything fit"],
    "common_lines": ["cut the shared side only once", "touching parts cut twice"],
    "front": ["bring on top", "put in front"],
    "back": ["send behind", "put under the other shapes"],
    "zoom_in": ["enlarge the view", "zoom"],
    "zoom_out": ["shrink the view", "see more of the bed"],
    "fit": ["see the whole bed", "I lost the drawing on the canvas", "back to the full view"],
    "fit_sel": ["zoom on the selected object"],
    "filled": ["see the shapes filled in", "filled preview"],
    "grid": ["show the grid", "hide the grid"],
    "snap_grid": ["snap to the grid", "the shape jumps in steps"],
    "snap_obj": ["snap to the other objects", "magnet", "stick the shapes to each other"],
    "light_bed": ["white bed", "light background"],
    "dither_prev": ["see the dots of the photo", "how the engraved photo will look"],
    "show_trail": ["see where it has already engraved", "laser trail"],
    "guides_show": ["guide lines", "ruler"],
    "guides_snap": ["snap to the guides"],
    "guides_add": ["put a guide at an exact measurement"],
    "guides_clear": ["remove the guides"],
    "fav_bar": ["customise the bar", "put my favourite commands there", "add a button to the bar"],
    "clear_mosaic": ["remove the camera photo from the bed", "remove the mosaic"],
    "connect": ["connect the laser", "the laser doesn't connect", "connect the machine", "disconnect"],
    "home": ["homing", "send the head home", "zero the position", "the head doesn't know where it is"],
    "unlock_m": ["the machine is in alarm", "unlock the machine", "alarm", "alarm error"],
    "kb_goto0": ["take the head back to the origin", "go back to zero"],
    "kb_glow": ["turn on the dot", "little light for aiming", "see where the laser points"],
    "kb_step_1": ["move by a tenth", "small arrow step"],
    "frame": ["see where it will engrave", "run the perimeter first", "outline", "frame"],
    "verify": ["check the job before starting", "verify the gcode"],
    "start": ["start the job", "start the engraving", "how do I begin engraving", "start"],
    "pause": ["pause", "stop for a moment and carry on"],
    "stop": ["stop everything", "emergency stop", "stop the laser at once"],
    "preview": ["preview", "how long does it take", "simulate the job", "estimated time",
                "see the laser's path"],
    "materials": ["values for wood", "what power do I use for plywood", "material library", "settings for leather",
                  "parameters for acrylic", "speed for mdf"],
    "material_test": ["test grid", "power and speed test", "find the right values", "material trial"],
    "layers_as_default": ["save my layers for the next projects", "default layers"],
    "layers_factory": ["put the factory layers back", "original layers"],
    "learned": ["learned materials", "values the program has learned"],
    "scan_offset": ["staggered edges in the engraving", "comb lines", "bidirectional correction"],
    "phone": ["control from the phone", "see the job on my mobile"],
    "board_backup": ["backup of the board", "restore the laser's settings"],
    "fire_guard": ["fire safety", "stop if it catches fire", "flame alarm"],
    "head_cam": ["see from the camera on the head", "camera on the laser head"],
    "head_cam_setup": ["calibrate the camera", "set up the webcam", "the camera is not aligned",
                       "install the camera"],
    "rotary": ["engrave a glass", "rotary", "cylinder", "water bottle"],
    "k40_connect": ["connect the k40", "m2 nano"],
    "identify": ["the program doesn't recognise my laser", "detect the machine", "my machine is not in the list"],
    "autofocus": ["automatic focus", "z axis", "autofocus"],
    "serial_speed": ["baud rate", "port speed"],
    "profile_export": ["save the machine profile", "pass the settings to a friend"],
    "profile_import": ["load a machine profile", "import the laser's settings"],
    "exact_shape": ["rectangle of an exact size", "50 mm circle", "shape with the right sizes"],
    "code": ["qr code", "barcode", "qr code with my website"],
    "relief": ["3d relief", "carve in layers", "bas-relief"],
    "cook": ["free laser cook", "engrave on food", "laser for food"],
    "study_machine": ["study the machine", "understand how my machine works"],
    "print_cut": ["print and cut", "printed stickers to cut", "cut around a print"],
    "makerhub_site": ["makerhub tools", "box generator", "forma lab"],
    "makerhub_receive": ["receive designs from makerhub"],
    "sculpt": ["3d sculpture", "stl file", "object in slices to glue"],
    "puzzle": ["make a puzzle", "puzzle with a photo"],
    "text_path": ["text in a circle", "curved text", "text on a line"],
    "variables": ["number the tags", "names from excel", "sequential numbers", "automatic date"],
    "youtube": ["video tutorial", "videos on youtube", "watch how it's done"],
    "help_mode": ["what does this button do", "explanation of the commands"],
    "shortcuts": ["keyboard shortcuts", "hot keys"],
    "about": ["which version do I have", "information about the program"],
    "whats_new": ["what's new", "what changed in this version", "list of updates", "release notes", "changelog"],
    "thanks": ["thanks", "who helped"],
    "kerf_test": ["measure the kerf", "how wide is the cut", "parts come out smaller than the drawing",
                  "cut parts to exact size"],
    "avvertenze": ["safety warnings", "limitation of liability", "who is liable for damage",
                   "read the accepted terms again"],
    "send_report": ["report a problem", "send an error", "contact support"],
    "rilevatore": ["calibrate the head detector", "the detector's red line", "head too high or too low"],
    "request_laser": ["my laser is not in the list", "my engraver is missing from the models",
                      "have a new laser added to the program"],
    "updates": ["update the program", "new version", "is there an update"],
    "help_beginner": ["beginner mode", "names under the icons"],
    "help_expert": ["remove the help labels", "expert mode"],
    "setup_wizard": ["set up the machine", "set up my laser the first time", "corner of the zero",
                     "inverted axes"],
    "wifi_wizard": ["connect the laser over wifi", "without a cable"],
    "support": ["make a donation", "support the project"],
    "claude": ["connect artificial intelligence", "claude"],
    "prefs": ["preferences", "general settings", "change the units", "inches or millimetres"],
    "tool:select": ["select an object", "move a shape", "the arrow for selecting"],
    "tool:nodes": ["edit the points of a shape", "move the nodes", "change the shape of a line"],
    "tool:trim": ["scissors", "remove the bits between the crossings", "cut off the overhanging lines"],
    "tool:line": ["draw a line", "straight line", "curve", "draw a path", "how do I make a line", "rule a line"],
    "tool:freehand": ["draw freehand", "scribble"],
    "tool:rect": ["draw a rectangle", "square"],
    "tool:ellipse": ["draw a circle", "ellipse", "round shape", "oval"],
    "tool:polygon": ["hexagon", "polygon", "triangle"],
    "tool:star": ["draw a star"],
    "tool:special": ["heart", "arrow", "gear", "shield", "medal", "ready-made shapes"],
    "tool:text": ["write some text", "add lettering", "change the typeface", "font", "write a name"],
    "tool:measure": ["measure a distance", "tape measure", "how long is it"],
    "tool:position": ["take the head where I click", "move the laser by clicking on the bed"],
    "project_notes": ["project notes", "write notes"],
    "laser_pick": ["I have two lasers", "change laser", "choose the machine"],
    "palette": ["search for a command", "I can't find a command"],
    "canvas": ["how do I move around the canvas", "zoom with the wheel", "move the view"],
    "num:anchor": ["reference point", "which corner does it measure from"],
    "num:x": ["x position", "move by 10 mm"],
    "num:w": ["change the width", "give an exact size", "scale to a size"],
    "num:lock": ["if I change the width the height changes too", "unlock the proportions", "padlock"],
    "num:scale": ["enlarge by 50 per cent", "scale as a percentage"],
    "num:radius": ["rounded corners", "corner radius"],
    "num:corners": ["round just one corner"],
    "num:rot": ["rotate by 45 degrees", "exact angle"],
    "num:layer": ["change the colour of a shape", "move to another layer"],
    "num:center": ["put in the centre of the bed", "centre on the bed"],
    "layers:table": ["what are layers for", "what are the colours", "the layers"],
    "layers:col:1": ["fill or line", "layer mode"],
    "layers:col:2": ["laser speed", "faster or slower"],
    "layers:col:3": ["laser power", "raise the power", "the laser is too weak"],
    "layers:col:4": ["passes", "repeat the cut several times"],
    "layers:col:5": ["don't engrave a layer", "switch a layer off"],
    "layers:col:6": ["hide a layer"],
    "layers:col:7": ["air assist", "turn the air on"],
    "layers:up": ["change the order of the layers"],
    "layers:select": ["select all the shapes of one colour"],
    "layers:settings": ["advanced layer settings", "kerf", "overscan", "tabs"],
    "layers:sort": ["cut last", "engrave first then cut"],
    "cs:power_min": ["minimum power", "the whites of the photo get burnt"],
    "cs:interval": ["line interval", "lines too far apart", "visible lines in the fill", "dpi"],
    "cs:dither": ["image method", "dithering", "jarvis", "stucki", "how the greys are rendered"],
}

# parole diverse, stessa cosa: grafia americana, sinonimi d'uso, sigle
SINONIMI = {
    "3d": "sculpture", "stl": "sculpture",
    "color": "colour", "colors": "colours", "colored": "coloured", "gray": "grey", "grayscale": "greyscale",
    "center": "centre", "centers": "centres", "centered": "centred", "centering": "centring",
    "fiber": "fibre", "millimeters": "millimetres", "organize": "organise", "customize": "customise",
    "recognize": "recognise", "recognized": "recognised", "vectorize": "vectorise", "vectorizing": "vectorise",
    "vectorising": "vectorise", "jewelry": "jewellery", "counterclockwise": "anticlockwise",
    "burn": "engrave", "burns": "engrave", "burning": "engrave", "etch": "engrave", "etching": "engrave",
    "etches": "engrave",
    "picture": "photo", "pictures": "photo", "pic": "photo", "pics": "photo", "image": "photo", "images": "photo",
    "jpg": "photo", "jpeg": "photo",
    "pcb": "circuit", "cad": "dxf", "dwg": "dxf",
    "cam": "camera", "webcam": "camera",
    "compressor": "air", "assist": "air", "pump": "air",
    "baud": "serial speed", "baudrate": "serial speed",
    "wi": "wifi", "fi": "wifi", "wireless": "wifi", "wlan": "wifi",
    "flc": "", "freelasercut": "", "laser": "", "program": "", "programme": "", "software": "", "app": "",
    "pointer": "firefly", "home": "homing", "homed": "homing",
    "flip": "mirror", "flipped": "mirror", "flipping": "mirror", "mirrored": "mirror",
    "scale": "resize", "scaling": "resize", "rescale": "resize",
    "distort": "warp", "distorted": "warp", "deform": "warp", "skew": "warp", "skewed": "warp",
    "leftover": "offcut", "leftovers": "offcut", "scrap": "offcut", "scraps": "offcut", "remnant": "offcut",
    "dotted": "dashed", "screen": "interface", "ui": "interface",
    "combine": "join", "tumbler": "glass", "mug": "glass", "worktable": "bed", "workspace": "bed",
}

PAROLE_VUOTE = [
    "a", "about", "add", "adding", "already", "also", "always", "am", "an", "and", "any", "are", "aren", "as",
    "at", "be", "been", "blasted", "bloody", "but", "by", "can", "command", "commands", "could", "couldn", "crap", "damn", "damned", "darn", "did", "didn", "do", "does",
    "doesn", "doing", "don", "done", "each", "every", "explain", "feature", "find", "finding", "for", "from",
    "function", "get", "gets", "getting", "go", "goes", "going", "good", "got", "had", "has", "have", "having", "he",
    "heck", "hell", "hello", "her", "here", "hey", "hi", "him", "his", "how", "i", "if", "in", "into", "is", "isn", "it", "its",
    "just", "like", "ll", "make", "makes", "making", "made", "may", "me", "might", "mine", "more", "morning", "must",
    "my", "need", "needs", "no", "not", "now", "of", "on", "one", "or", "our", "please", "possible", "put",
    "putting", "re", "set", "sets", "she", "should", "shouldn", "so", "some", "something", "still", "tell", "than",
    "thank", "thanks", "that", "the", "their", "them", "then", "there", "these", "they", "thing", "things", "this",
    "those", "to", "too", "understand", "us", "use", "used", "useful", "using", "ve", "very", "want", "wants", "was",
    "wasn", "way", "we", "were", "what", "when", "where", "which", "who", "why", "will", "with", "won", "work",
    "working", "works", "would", "wouldn", "you", "your", "yours",
]

_SUFFISSI = ("ations", "ation", "ments", "ment", "ings", "ing", "ies", "ed", "es", "ly", "s", "e")


def radice(w):
    """La parola ridotta alla radice, alla buona: engraving, engraved, engraves, engrave → engrav; cutting → cut."""
    for suf in _SUFFISSI:
        if len(w) > len(suf) + 2 and w.endswith(suf):
            if (suf == "s" and w.endswith(("ss", "us", "is"))) or (suf == "ed" and w.endswith("eed")):
                return w  # glass, focus, axis; speed
            w = w[: -len(suf)]
            if suf == "ies":
                return w + "y"  # copies → copy
            if suf in ("ing", "ings", "ed") and len(w) >= 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
                w = w[:-1]  # cutting → cut, stopped → stop
            elif suf not in ("e", "s", "ly") and len(w) > 3 and w.endswith("e"):
                w = w[:-1]
            return w
    return w


SPLIT = re.compile(r"\?|;|\. |\bfurthermore\b|\bthen\b|\balso\b(?= how)| and (?=(?:how|put|then|also|can i|why|where))")
# parole che rimandano alla domanda di prima («make it engrave anyway», «and for leather?»)
SEGUITO = re.compile(r"\b(the same|same thing|do it|that one|this one|this|that|also|instead|still|anyway|"
                     r"what about|and if|and for|and with|and how|and where)\b|^and\b", re.I)
SFOGO = re.compile(r"\b(damn\w*|bloody|hell|crap\w*|shit\w*|f+u+c+k+\w*|wtf|bugger|blast|darn\w*|rubbish|"
                   r"blasted|flipping)\b", re.I)

# tono: ironia all'inglese, mai contro la persona
APERTURE_SFOGO = (
    "Deep breath. The wood isn't going anywhere, and neither am I.",
    "I understand the frustration: I too would sometimes like to switch myself off and on again.",
    "I shall keep a stiff upper lip. Here is what to do.",
    "Rest assured, no lasers were harmed in the writing of this answer.",
    "I noted the tone. I shall pretend I didn't, like a true gentleman.",
    "The exclamation mark arrived loud and clear. To business.",
    "Tell you what: you have a cup of tea, and I'll sort the problem out.",
)
APERTURE = ("", "", "", "An excellent question, if I may say so.", "Simple enough, once you know.", "Ah, a classic.")
APERTURE_NON_SO = (
    "Here I must raise the white flag: I have no sure answer and I'd rather not invent one.",
    "I confess: I don't know this one. Better an honest \"I don't know\" than an invented menu.",
    "My monocle doesn't reach that far. I don't know, and I won't guess.",
)
APERTURE_FORSE = ("I'm not sure I understood. Perhaps you are after one of these:",
                  "I have a few ideas, but I'd rather ask. Did you mean:")

MODELLI = ("where is {0}", "how do I use {0}", "what is {0} for")

# le frasi di contorno: frase italiana del programma → frase inglese
FRASI = {
    # schede dei comandi (motore.schede_comandi, lucio_ui.catalogo)
    "Dove: {0}. ": "Where: {0}. ",
    " (tasto {0})": " (shortcut {0})",
    "barra degli strumenti da disegno → «{0}»": "drawing toolbar → «{0}»",
    "strumento «Modifica nodi», tasto destro su un nodo → «{0}»": "«Edit nodes» tool, right-click a node → «{0}»",
    # «guardo io» (motore.controlla)
    "il laser non è collegato. Scheda Laser → «Collega».": "the laser is not connected. Laser tab → «Connect».",
    "le forme stanno su {0}, che ha «Incidi» spento. Rimetti la spunta nella tabella dei Livelli.":
        "the shapes are on {0}, which has «Output» off. Tick it again in the Layers table.",
    "sul piano non c'è niente da incidere.": "there is nothing to engrave on the bed.",
    "la potenza di {0} è a 0 %. Un laser molto zen, ma così non incide: alza la potenza.":
        "the power of {0} is at 0 %. A very zen laser, but it won't engrave like that: raise the power.",
    "ci sono forme fuori dal piano: spostale dentro, oppure usa «Solo gli oggetti selezionati».":
        "there are shapes outside the bed: move them inside, or use «Selected objects only».",
    # pannello
    "Chiudi (Esc)": "Close (Esc)",
    "Scrivi la tua domanda, con parole tue…": "Type your question, in your own words…",
    "Chiedi": "Ask",
    "Lucio è un assistente automatico: risponde dalle schede di FreeLaserCut, non è una persona.":
        "Lucio is an automated assistant: it answers from FreeLaserCut's help cards, it is not a person.",
    "Buongiorno. Sono Lucio, testa laser a riposo e assistente di FreeLaserCut.<br>Chiedimi come si fa qualcosa, con parole "
    "tue: se la so te la mostro, se non la so te lo dico.":
        "Good day. I am Lucio, off-duty laser head and FreeLaserCut's assistant.<br>Ask me how to do something, in your own "
        "words: if I know it I'll show you, if I don't I'll say so.",
    "Allora questa mi manca. Riprova con altre parole, oppure usa «Cerca un comando» (Ctrl+F).":
        "Then this one escapes me. Try again in other words, or use «Search a command» (Ctrl+F).",
    "Mi spiace, non era quella. Riprova con altre parole, oppure usa «Cerca un comando» (Ctrl+F).":
        "Sorry, that wasn't it. Try again in other words, or use «Search a command» (Ctrl+F).",
    "Prova a dirlo con altre parole, oppure usa «Cerca un comando» (Ctrl+F).":
        "Try saying it in other words, or use «Search a command» (Ctrl+F).",
    "Nessuna di queste": "None of these",
    "Ti è stata utile?": "Was that useful?",
    "Sì": "Yes",
    "👉 Mostrami": "👉 Show me",
    "<br><br><i>Lieto di essere stato utile.</i>": "<br><br><i>Glad to have been of service.</i>",
    "<br><br><i>Mentre il laser lavora non apro menu e non svolazzo: te lo mostro appena ha finito.</i>":
        "<br><br><i>While the laser is working I don't open menus or flutter about: I'll show you as soon as it has "
        "finished.</i>",
    "<b>Ho dato un'occhiata io:</b> {0}<br><br><span style='color:gray'>Se non basta:</span> {1}":
        "<b>I had a look myself:</b> {0}<br><br><span style='color:gray'>If that isn't enough:</span> {1}",
    # domanda anonima
    "✉ Manda la domanda a chi sviluppa (anonima)…": "✉ Send the question to the developers (anonymous)…",
    "Mandare la domanda a chi sviluppa FreeLaserCut?": "Send the question to the FreeLaserCut developers?",
    "La domanda parte <b>anonima</b>: nessun nome, nessun indirizzo, nessun file. Serve a insegnare a Lucio le "
    "risposte che ancora non sa. Non potremo risponderti di persona.":
        "The question is sent <b>anonymously</b>: no name, no address, no file. It is used to teach Lucio the answers "
        "he doesn't know yet. We won't be able to reply to you personally.",
    "Questo è il testo che parte (lo puoi correggere):": "This is the text that is sent (you can edit it):",
    "Insieme partono solo: lingua (italiano), versione {0}, interfaccia {1}":
        "Sent with it, and nothing else: language (English), version {0}, interface {1}",
    ", le risposte che Lucio aveva proposto ({0})": ", the answers Lucio had offered ({0})",
    ", quella che hai scelto ({0})": ", the one you chose ({0})",
    ".<br>Non scrivere nomi di persone, indirizzi o numeri di telefono.":
        ".<br>Do not write people's names, addresses or phone numbers.",
    "<a href='{0}#lucio'>Informativa sulla privacy</a>": "<a href='{0}#lucio'>Privacy notice</a>",
    "Non propormelo più": "Don't offer this again",
    "Manda": "Send",
    "Non mandare": "Don't send",
    "Spedisco…": "Sending…",
    "Spedita, grazie. Alla prossima versione proverò a saperla.":
        "Sent, thank you. I shall try to know it by the next version.",
    "Non sono riuscito a spedirla ({0}). Nessun dato è partito.":
        "I couldn't send it ({0}). No data left your computer.",
}

# ---------------------------------------------------------------- 0.23.11: same cards as schede_it, same order
SCHEDE += [
 {'id': 'porta_non_vista',
  'titolo': "The PC can't find the laser (cable, USB driver)",
  'risposta': "1) Use a USB data cable: many cables only charge. 2) Close any other program that uses the laser: only "
              "one program at a time can use the port. 3) Laser → Machine setup → «Detect machine…»: it lists the ports with their chip "
              "and driver, and from there you can install a USB driver you have on the PC (many engravers use the CH340 "
              "chip). On Linux the user must be in the dialout group.",
  'refs': ['H:identify', 'H:connect'],
  'domande': ["the program can't see the com port", "the pc can't find the laser", "the usb port doesn't show up",
              'no com port', 'ch340 driver', 'the laser is not recognised', 'no ports in the list',
              "windows doesn't see the laser on usb", 'the connected laser is not detected']},
 {'id': 'ruotare',
  'titolo': 'Rotating an object',
  'risposta': "Select the object and type the degrees in the «Rotation (degrees)» box of the size bar (positive = "
              "counterclockwise), for example 45. For a quarter turn: Arrange → «Rotate 90° clockwise» or «Rotate 90° "
              "counterclockwise».",
  'refs': ['H:num:rot', 'A:rot_cw', 'A:rot_ccw'],
  'domande': ['how do I rotate an object', 'rotate the design', 'turn the text 45 degrees',
              'rotate the drawing by 90 degrees', 'turn an object', 'rotation of a shape', 'tilt the text',
              'turn the design on its side', 'put the text at an angle']},
 {'id': 'recupero',
  'titolo': 'Closed without saving: can it be recovered?',
  'risposta': "FreeLaserCut keeps a copy by itself while you work. If it closed badly (freeze, PC off, power cut), when "
              "you open it again it asks whether you want to recover the automatically saved project: answer yes, then "
              "save it with a name. If you closed it yourself and chose not to save, that copy is gone.",
  'refs': ['T:Vuoi recuperare il progetto salvato in automatico?'],
  'domande': ['I closed without saving', 'where are the autosaves', 'recover an unsaved project',
              'the computer switched off and I lost my work', 'the program crashed and my design is gone',
              'is there an autosave', 'restore the project', 'I lost the project']},
 {'id': 'area_lavoro',
  'titolo': 'Wrong work area (bed size)',
  'risposta': "Laser → Machine setup → «Detect machine…»: at the bottom there is «Work area», width × height in mm; with the laser "
              "connected FreeLaserCut also reads it from the board. If you pick your model in the guided setup "
              "(Settings → «Guided machine setup…») the area comes by itself.",
  'refs': ['H:identify', 'T:Area di lavoro', 'H:setup_wizard'],
  'domande': ['how do I set the work area', 'change the bed size', 'the bed on screen is smaller than my laser',
              'work area size', 'my laser is 400x400 but the program shows less', 'set the size of the machine',
              'the bed is too small', 'wrong engraving area', 'my machine is 300x200 but the bed is different']},
 {'id': 'senza_finecorsa',
  'titolo': 'Laser without limit switches (no homing)',
  'risposta': "Without limit switches there is no «Homing». The board takes as 0 the point where the head is when you "
              "switch it on: before switching on, move the head by hand to the 0 corner. Or, on the Laser tab, choose "
              "«Current laser head position» as the start and move the head where you want to begin. If an alarm "
              "appears, «Unlock machine ($X)».",
  'refs': ['H:home', 'T:Posizione attuale della testa', 'A:unlock_m'],
  'domande': ['my laser has no limit switches', "my laser can't home", 'machine without endstops',
              'no limit switches what do I do', 'set zero without homing', "my laser doesn't do homing"]},
 {'id': 'allarmi_errori',
  'titolo': 'ALARM and error with a number',
  'risposta': "FreeLaserCut writes next to it what the number means. The most common: ALARM:1 limit switch hit while "
              "moving (home again); ALARM:2 a command goes outside the work area (design off the bed or wrong start "
              "point); ALARM:8 and 9 homing failed (limit switch not released or not found: check the switch wires); "
              "error:9 machine locked by an alarm («Unlock machine ($X)» or «Homing»); error:15 arrow move beyond the "
              "work area.",
  'refs': ['H:home', 'A:unlock_m', 'T:Bloccato da allarme', 'T:Jog oltre l'],
  'domande': ['what does alarm 2 mean', 'what is error 9', 'I get error 15', 'alarm 1 appears', 'alarm 9 homing',
              'what does alarm mean', 'error 9', 'machine error code', 'alarm 8', 'soft limits',
              'board error with a number']},
 {'id': 'sistemi',
  'titolo': 'Windows, Mac and Linux',
  'risposta': "FreeLaserCut is available for Windows, for Linux (AppImage) and, as a preview, for Mac, both Apple "
              "Silicon and Intel: the Mac needs macOS 14.4 or newer. Download it from the project's Releases page. On "
              "Linux and Mac the tests with a real laser are done by the people who use it: report problems with Help "
              "→ «Send a report to support…».",
  'refs': ['H:linux_info', 'H:send_report'],
  'domande': ['does it work on mac', 'does it work on linux', 'is there a macbook version', 'does it run on ubuntu',
              'apple version', 'can I install it on a mac', 'does it work on raspberry', 'which operating systems']},
 {'id': 'gratis',
  'titolo': 'Is it free? Who made it?',
  'risposta': "Yes: FreeLaserCut is free and open source, complete, with no subscription. Anyone who wants to can "
              "donate (Help → «Support FreeLaserCut…»), which unlocks nothing. Version, author and licences: Help → "
              "«About FreeLaserCut»; people who helped are in Help → «Acknowledgements».",
  'refs': ['A:support', 'A:about', 'A:thanks'],
  'domande': ['is the program free', 'how much does it cost', 'is it paid', 'who made the program',
              'do I need a licence', 'is there a subscription', 'who is the author', 'do I have to pay anything']},
 {'id': 'tema',
  'titolo': 'Dark or light theme',
  'risposta': "Settings → «Appearance» → «Dark theme», «Light theme» or «Same as Windows (light or dark)»: it applies "
              "from the next start. Only the bed background changes with View → «Light bed».",
  'refs': ['T:Tema scuro', 'A:light_bed'],
  'domande': ['how do I set the dark theme', 'black background for the program', 'dark mode', 'light theme',
              'change the colours of the program', 'the program is too dark']},
 {'id': 'lavoro_lungo',
  'titolo': 'The job takes too long',
  'risposta': "1) Speed is in mm/min: 6000 mm/min is 100 mm/s; a low number by mistake slows everything down. 2) In "
              "fills a wider «Line interval» (for example 0.1 instead of 0.05 mm) halves the lines. 3) «Bidirectional» "
              "engraves on the way back too. You see the expected time in «Preview…» before starting.",
  'refs': ['H:cs:interval', 'T:Bidirezionale', 'A:preview'],
  'domande': ['the job is very slow', 'how do I speed up the job', 'it takes hours', 'the fill is too slow',
              'reduce the engraving time', 'it engraves too slowly', 'the job takes too long',
              'the photo takes forever']},
 {'id': 'misure_sbagliate',
  'titolo': "The engraved piece isn't the right size",
  'risposta': "First check on screen with the «Measure» tool. If it is already wrong there, it comes from the file (SVGs "
              "can arrive at another scale): fix it with width and height and the lock closed. If it is right on screen "
              "but wrong on the wood, the board has the wrong steps per mm ($100 for X, $101 for Y): "
              "correct them with Laser → Machine setup → «Calibrate the axes…». "
              "In cuts the beam takes away a few tenths of a millimetre: for precise joints «Offset shapes…» helps.",
  'refs': ['H:tool:measure', 'H:num:lock', 'A:axis_calib', 'A:offset'],
  'domande': ["the sizes don't match", 'the design comes out smaller than expected',
              'the engraved circle is 48 instead of 50', 'the cut piece is smaller', 'the sizes on the wood are wrong',
              'the design comes out bigger', 'steps per mm', 'imported svg is tiny',
              "the box doesn't fit together the pieces are smaller"]},
 {'id': 'materiali',
  'titolo': 'Which materials can be engraved or cut',
  'risposta': "Never PVC, vinyl, faux leather or synthetic rubber: when burnt they give off toxic, corrosive gas, bad for "
              "the machine too. With a diode laser: wood, plywood, cardboard, paper, cork, real leather and dark or "
              "coloured acrylic yes; clear acrylic no (the light goes through). A diode does not mark glass or bare "
              "metal: cover glass with paint or tape, steel with a marking spray; anodised or painted aluminium can be "
              "engraved. Slate and dark stone engrave well. Find the right values with the «Material test».",
  'refs': ['A:material_test'],
  'domande': ['can I cut pvc', 'can I engrave leather', 'can I cut plexiglass', 'can I engrave glass',
              'can I engrave metal', 'can it engrave steel', "clear acrylic won't cut", 'can I engrave faux leather',
              'which materials can I use', 'how do I engrave a glass bottle', 'dangerous materials', 'foam pvc',
              'can it engrave marble', 'cutting rubber', 'engraving stone']},
 {'id': 'bordi_bruciati',
  'titolo': 'Burnt or blackened edges',
  'risposta': "Switch on the air in the layer («Air» column): it puts out the flame and carries the smoke away. Then "
              "more speed and less power, even with more light passes; find the values with the «Material test». On "
              "wood, paper masking tape on top helps, to be removed afterwards. Check the focus too: out of focus the "
              "mark spreads and burns.",
  'refs': ['H:layers:col:7', 'A:material_test'],
  'domande': ['the wood burns too much at the edges', 'the cut edges are black', 'burnt edges',
              'the wood goes black around the letters', 'black halos around the engraving', 'the cut is all burnt']},
 {'id': 'fumo',
  'titolo': 'Too much smoke',
  'risposta': "Smoke must go outside: an extractor or an open window, never a closed room. Air on the head («Air» column "
              "of the layer) keeps the lens and the piece clean. A lot of black smoke usually means too much power or "
              "too low a speed. If the material gives off yellow smoke or a sharp smell, stop: it may be a plastic that "
              "must not be lasered.",
  'refs': ['H:layers:col:7'],
  'domande': ["there's too much smoke", 'it makes loads of smoke', 'smoke stains the wood', 'smoke extraction',
              'it smells of burning', 'black smoke comes out', 'the room fills with smoke']},
 {'id': 'scatti_lavoro',
  'titolo': 'The head stutters during the job',
  'risposta': "It happens more with fast photos and fills: lots of short commands reach the board faster than it can "
              "take them. Try a bit less speed or a wider «Line interval» and, if you are on Wi-Fi, the USB cable. Right "
              "after a stuttering job send a report (Help → «Send a report to support…»): it contains the recording of "
              "the sending that tells us where it jammed.",
  'refs': ['H:cs:interval', 'H:send_report'],
  'domande': ['the laser stutters', 'during the photo the head stops and starts', 'the job is jerky',
              'the head stops and starts again', 'it pauses every now and then', 'stuttering engraving',
              'the head stops at every line']},
 {'id': 'salva_materiale',
  'titolo': "Saving a material's values",
  'risposta': "From the «Material test», once you have picked the best square, «Save to library». Or Laser → Materials → «Material "
              "library…»: set the values and press «Save as my entry». Afterwards you pick the material and apply it to "
              "the layer with one click.",
  'refs': ['A:material_test', 'A:materials', 'T:Salva in libreria', 'T:Salva come voce mia'],
  'domande': ["how do I save a material's settings", 'how do I save the values found with the test',
              'how do I put my material in the library', 'where are the material settings',
              'remember power and speed for a material', 'add a material']},
]

# more ways of asking for existing cards (same as _PIU_DOMANDE_0_23_11 in schede_it)
_PIU_DOMANDE_0_23_11 = {
    'piani': ['split the project over several sheets', 'small work area the project does not fit',
              'do I have to make several files', 'project bigger than the bed', "the pieces don't all fit on the bed",
              'several sheets in the same project', 'split the job over several boards', 'several boards in one file',
              "the design doesn't fit in the work area", "the project doesn't fit in the laser how do I split it"],
    'contorno': ['how do I trace the outline of the design before engraving', 'run around the edge before engraving',
                 'see the limits of the job on the wood'],
    'testo_curvo': ['how do I curve some text', 'write on a circle', 'curved lettering', 'bend the text'],
    'homing': ['the head goes the opposite way', 'the head goes the wrong way'],
    'homing_cosa': ['how do I unlock the machine', 'the machine is locked'],
    'calibra_camera': ["the camera doesn't match the engraved spot", 'the camera picture is shifted'],
    'solo_una_parte': ['how do I engrave only part of the design'],
    'scultura': ['how do I engrave in 3d', '3d engraving'],
    'direzione_scansione': ['how do I do a crosshatch fill', 'crosshatch fill'],
    'modo_linea': ['how do I fill some text', 'fill a shape', 'fill the text'],
    'schizzo': ['how do I remove the background of a photo', 'delete the photo background'],
    'partenza': ['start the laser from where the head is'],
    'importa': ['how do I import an svg', 'import an svg'],
    'gcode': ['export the gcode file'],
    'specchio': ['engrave the back of an acrylic sheet'],
    'non_incide': ["the laser doesn't start", 'nothing starts'],
}
for _s in SCHEDE:
    if _s['id'] in _PIU_DOMANDE_0_23_11:
        _s['domande'] = list(_s['domande']) + _PIU_DOMANDE_0_23_11[_s['id']]

for _k, _q in {
    'difference': ['subtract one shape from another', 'make a hole in a shape', 'cut one shape out of another',
                   'hole in the middle of a circle'],
    'offset': ['outline around a design', 'border around the design at a set distance'],
    'fav_bar': ['add a command to the toolbar', 'customise the top bar'],
    'guides_show': ['put a guide line', 'reference lines'],
    'guides_add': ['guide at 50 mm', 'guide line at an exact position'],
    'layers:select': ['select the objects of a layer', 'select all shapes of one colour', 'select only the red text'],
    'select_all': ['how do I select everything'],
    'node_delete': ['delete a node', 'remove a node', 'delete a point of the curve'],
    'close_paths': ['close an open path', 'the shape is not closed'],
    'duplicates': ['remove double lines', 'overlapping lines'],
    'fire_guard': ['protect the laser from flames'],
    'num:x': ['move the design to an exact position'],
}.items():
    DOMANDE_COMANDI[_k] = list(DOMANDE_COMANDI.get(_k, [])) + _q

# 0.23.11: Google Drive for everyone and parking after homing (same order as schede_it)
SCHEDE += [
 {'id': 'google_drive',
  'titolo': 'Opening and saving on Google Drive',
  'risposta': "File → «Open from Google Drive…» or «Save to Google Drive…». The first time the browser opens: choose your "
              "account and accept. FreeLaserCut only sees the files it creates or that you point it to, not the rest of "
              "your Drive. Then choose the folder and the file in the Drive window.",
  'refs': ['A:drive_open', 'A:drive_save'],
  'domande': ['how do I save to google drive', 'open a file from google drive', 'save the project in the cloud',
              'connect google drive', 'my drive', 'save the project online', "google drive doesn't show up"]},
 {'id': 'parcheggio',
  'titolo': 'Where the head goes after homing',
  'risposta': "Machine tab → «After homing»: one of the four corners, the centre or «the head stays where it is». It "
              "applies to homing started with the button. Useful if the camera is on the lid, as on the Falcon A1: the "
              "head does not cover the bed.",
  'refs': ["T:Dopo l'homing", 'A:home'],
  'domande': ['after homing the head stays in front of the camera', 'park the head after homing',
              'the head covers the camera', 'move the head after homing', 'where does the head go after homing',
              'falcon a1 head back left']},
]

# 0.23.12: what is new in this version (same order as schede_it)
SCHEDE += [
 {'id': 'importa_progetto',
  'titolo': 'Putting a project inside another one',
  'risposta': "File → «Import…» (or drag the file onto the bed) also accepts .flcut projects. If you already have a "
              "drawing open, the shapes of the file are added with their layers and settings, and a single Undo removes "
              "them. If a layer here has different settings, the imported shapes go to a free layer with their own. "
              "With an empty project the file opens as a project.",
  'refs': ['A:import'],
  'domande': ['import a project into another one', 'merge two projects', 'add an flcut to the open drawing',
              'copy the shapes from another project', 'put two flcut files together',
              'open a project without losing what i have']},
 {'id': 'livello_in_incisione',
  'titolo': 'Which layer is being engraved',
  'risposta': "During the job, in the Layers panel a small orange laser marks the layer being engraved and a tick marks "
              "the finished ones. The status bar says «Engraving» with the layer name and how far you are (for example "
              "layer 2 of 3). When the job is done the ticks stay until you touch the drawing.",
  'refs': ['T:In incisione adesso', 'T:Già inciso in questo lavoro'],
  'domande': ['which layer is being engraved now', 'which layer has the job reached', 'what does the tick in the layers mean',
              'the orange symbol in the layers panel', 'how many layers are left']},
 {'id': 'motori_calibrazione',
  'titolo': 'Keeping the motors powered during calibration',
  'risposta': "On some machines, while the head waits still for the photo, the board cuts power to the motors and cables "
              "or the air hose can move it: what is engraved afterwards ends up out of place. If your board does this, "
              "the camera calibrations show the «Keep the motors powered during calibration» box, already ticked. At "
              "the end the board goes back to how it was, even after a Stop.",
  'refs': ['T:Tieni alimentati i motori durante la calibrazione'],
  'domande': ['the calibration discs are engraved shifted', 'the head moves while idle',
              'the motors switch off when idle', 'what is keep the motors powered for',
              'camera calibration with rows lower and lower', 'motors without power during calibration']},
]

# 0.23.13 (lotto del 7/12): questions to Lucio left without an answer (LUCIO-20261206-1518-DE1C, -1750-348A)
SCHEDE += [
 {'id': 'telecamera_da_comprare',
  'titolo': 'Which camera to buy to see the bed',
  'risposta': "Almost any USB webcam that works without installing software (the computer sees it as a normal "
              "webcam) will do; Full HD (1920 × 1080) and wide-angle is better, because it has to see the whole bed. "
              "There is no wiring diagram: the USB cable is all it needs. Fix it above the bed, still and straight, "
              "always at the same height. Then in the Camera panel choose it under «Bed camera (looks from above)» "
              "and press ◎ Calibrate automatically. To try without spending anything there is the phone: «📱 Photo "
              "of the bed from the phone».",
  'refs': ["T:Telecamera del piano (guarda dall'alto)", 'T:📱 Foto del piano dal telefono',
           'T:◎  Calibra automaticamente'],
  'domande': ['which camera do you recommend buying', 'which webcam to buy for the laser',
              'cheap camera to see the bed', 'how do i connect a camera to the laser',
              'camera wiring diagram', 'what camera do i need for FreeLaserCut',
              'recommend a cheap webcam']},
]
for _sc in SCHEDE:
    if _sc['id'] == 'colori':
        _sc['domande'] = _sc['domande'] + ['how to give different layers to a job', 'use several layers in the same job',
                                           'how do i assign a layer to a shape',
                                           'different powers for different parts of the drawing']

# 0.23.13: novità di questa versione (stesso ordine in schede_it e schede_de)
SCHEDE += [
 {'id': 'test_materiale_scritte',
  'titolo': 'Material test: smaller text, notes and frame',
  'risposta': "In Laser → Materials → «Material test…»: «Text height» makes numbers, title and spacing smaller (with small squares "
              "the test uses less material); «Notes» engraves a line under the title (material, date, settings). If "
              "you tick «Cut out the test with a frame», the «Frame» row sets power, speed and passes of the cut. "
              "Height and frame are kept for the next test.",
  'refs': ['H:material_test', 'T:Altezza delle scritte', 'T:Note', 'T:Ritaglia il test con una cornice', 'T:Cornice'],
  'domande': ['the text of the material test is too big', 'make the numbers of the test smaller',
              'smaller material test', 'write a note on the material test', "the test frame doesn't cut through",
              'passes of the test frame', 'power of the material test frame']},
 {'id': 'camera_coperchio',
  'titolo': 'The lid camera is not the head camera',
  'risposta': "A camera fixed to the lid or above the bed (like the one of the Creality Falcon A1) looks at the bed "
              "without moving: in the Camera panel choose it under «Bed camera (looks from above)» and press "
              "◎ Calibrate automatically. The head camera is only the one mounted on the laser head, which moves with "
              "it: if you calibrate a camera that stays still as a head camera, the calibration fails and the message "
              "says so.",
  'refs': ["T:Telecamera del piano (guarda dall'alto)", 'T:◎  Calibra automaticamente'],
  'domande': ['i have a camera in the lid, how do i calibrate it', 'the head camera calibration fails',
              'how do i calibrate the falcon a1 camera', 'head camera or bed camera',
              "the camera image didn't move", "the camera doesn't move with the head", 'camera on the laser lid']},
 {'id': 'aggiornamento_non_arriva',
  'titolo': "Check for updates says it can't connect",
  'risposta': "The message says why. If it cannot connect securely, usually the antivirus is inspecting HTTPS "
              "connections, or the computer's date and time are wrong. If it cannot find the address or the "
              "connection is refused, the network or a firewall is blocking GitHub. If GitHub does not answer in "
              "time, try again later. You can always download the "
              "installer from the website and install it over the old one. If it keeps happening, send a report to "
              "support: it contains the result of the last check.",
  'refs': ['H:updates', 'H:send_report'],
  'domande': ["updates don't arrive", 'check for updates says there is no connection', "i can't update",
              "the update doesn't work", 'error connecting to github', "it can't connect to github",
              "the automatic update doesn't start"]},
]

# 0.23.14: domande arrivate a Lucio il 7/12/2026 (stesso ordine in schede_it e schede_de)
SCHEDE += [
 {'id': 'aggiungere_a_lavoro_partito',
  'titolo': 'Adding objects to a job that has already started',
  'risposta': "You can't add objects to a job that has already started: the machine has already received its lines. "
              "Let it finish without moving the material. Then select the objects you forgot, tick «Selected objects "
              "only» in the Laser tab and press «Start» again: with «Start from» set to «Absolute coords» they are "
              "engraved exactly in their place. Untick it when you are done.",
  'refs': ['T:Solo gli oggetti selezionati', 'T:Avvia', 'T:Partenza', 'T:Coordinate assolute'],
  'domande': ['i forgot some objects and the cut has already started',
              'add objects to the job while the laser is cutting',
              'i selected only eight out of ten how do i add the other two',
              'make the laser continue on the forgotten objects without me', 'add parts to a running job',
              'queue another job', 'cut the objects i forgot afterwards']},
 {'id': 'foto_piano_ferma',
  'titolo': "The photo of the bed doesn't update",
  'risposta': "In the Camera panel, with «Show the photo under the work area (live)» ticked the photo updates by "
              "itself; without it you update it with «Capture now». If it still doesn't change, the camera has stopped "
              "sending images (it happens when the USB link drops for a moment) and the panel says so: press ⟳ next to "
              "the camera list and FreeLaserCut reopens it, without restarting the program. If that's not enough, "
              "disconnect its USB cable, connect it again and press ⟳ again.",
  'refs': ['T:Mostra la foto sotto il piano di lavoro (aggiornata dal vivo)', 'T:Scatta ora'],
  'domande': ['how do i update the photo of the work area from the camera', "the camera photo doesn't update",
              'capture now does nothing', 'the bed photo only updates when i restart the program',
              'the camera image is frozen', 'the camera is stuck on the old photo', 'refresh the photo under the bed',
              'i can only update the camera photo by restarting the program',
              'i clicked capture now several times but nothing happens']},
]

# 0.23.15: domanda a Lucio dell'8/12/2026 (spostare il test materiali) e «Ripassa il contorno», ora per tutti
SCHEDE += [
 {'id': 'sposta_test_materiale',
  'titolo': 'Moving the material test on the bed',
  'risposta': "In the Laser → Materials → «Material test…» window, on the «Bottom-left corner» row, type the X and Y of the "
              "point where you want the corner of the test. The button next to it places the test where the head "
              "is now: move the head over the material with the arrows and press it.",
  'refs': ['T:Test materiale…', 'T:Angolo in basso a sinistra', 'T:Metti il test dove si trova ora la testa'],
  'domande': ['how can i move the squares that the material test generates', 'move the material test',
              'move the material test squares', 'put the material test somewhere else on the bed',
              'change the position of the material test', 'the material test always starts from the same corner',
              'where is the material test engraved']},
 {'id': 'contorno_dopo_riempimento',
  'titolo': 'Fill and outline on the same layer',
  'risposta': "Right-click the layer → «All settings…» → «Fill» tab → tick «Go over the outline after the fill»: "
              "the speed, power and passes of the outline appear. After the fill the laser traces the edge of the "
              "same shapes, so you don't need to copy the shape onto another layer. It works for layers in «Fill» "
              "and «Offset fill».",
  'refs': ['T:Tutte le impostazioni…', 'T:Ripassa il contorno dopo il riempimento', 'T:Riempimento',
           'T:Riempimento offset'],
  'domande': ['fill and line on the same layer', 'go over the outline after the fill',
              'duplicate a layer with its content', 'fill and then cut the same shape',
              'sharper edges after the fill', 'fill and cut the same shape', 'outline and fill together',
              'mark the outlines after the fill']},
 {'id': 'linea_dritta_bordo',
  'titolo': 'Straight line, and line starting from the edge of a shape',
  'risposta': "With the «Lines and curves» tool (L key) hold Shift: the line only goes horizontal, vertical or at 45° "
              "and a dashed guide shows the direction. Nodes snap to nodes, corners and centres of the other shapes "
              "and, when none is near, to their edge: a yellow diamond shows where («on edge», or «perpendicular» "
              "when the line arrives at a right angle). With Shift the line stops where the guide meets the edge. "
              "«Snap to objects» must be on (F9); hold Alt to turn snapping off.",
  'refs': ['T:Linee e curve', 'T:Aggancia agli oggetti', 'T:sul bordo', 'T:a squadra'],
  'domande': ['how do I draw a straight line', 'perfectly horizontal line', 'exact vertical line',
              'line at 45 degrees', 'guide lines when holding shift', 'the line is not straight',
              'start the line from the edge of a shape', 'attach the line to the edge of the rectangle',
              'the line does not snap to the edge', 'line at a right angle to a side',
              'draw a line perpendicular to a side', 'stop the line on the edge of a circle']},
 {'id': 'ore_laser_manutenzione',
  'titolo': 'Laser work hours and maintenance reminders',
  'risposta': "Laser menu → Hours, costs and maintenance → «Work hours and maintenance…». The big number is the laser-on time, split into engraving "
              "(layers in Fill and Image) and cutting (layers in Line); below it is the job time, without pauses. "
              "FreeLaserCut counts by itself, one machine at a time, from version 0.23.15. With «Add…» you create a "
              "reminder, for example «Lens cleaning» every so many hours of engraving: it tells you at the end of a "
              "job and before the next one, never during a job, and it does not block the start. Under «Advanced» you "
              "can enter the hours already done, reset the trip counter and mark that you changed the laser.",
  'refs': ['T:Ore di lavoro e manutenzione…', 'T:Aggiungi…', 'T:Pulizia della lente', 'T:Avanzate'],
  'domande': ['how many hours has the laser worked', 'laser hour counter', 'engraving hours and cutting hours',
              'reminder to clean the lens', 'when should I clean the lens', 'laser maintenance after so many hours',
              'laser hour meter', 'total laser work hours', 'reset the laser hours',
              'I changed the laser module how do I reset the hours', 'statistics of the hours of the jobs done',
              'remind me of the lens maintenance']},
 {'id': 'costi_preventivo',
  'titolo': 'What a job costs and what price to sell it at',
  'risposta': "Laser menu → Hours, costs and maintenance → «Job costs and quote…». The time is the one of the "
              "preview; enter quantity, pieces per job, material with its price per m² or per sheet, waste, minutes "
              "of preparation and finishing and extras, and you see at once the price per piece, the total and the "
              "profit. Under «More details» you set the machine hourly cost, the watts at the socket and the energy "
              "price, the price and life hours of the laser, VAT and rounding, and you find the prices for 1, 5, 10, "
              "25 and 50 pieces. «Save in the project notes», «Copy» and «Save CSV…» to send it to the customer.",
  'refs': ['T:Costi e preventivo del lavoro…', 'T:Più dettagli', 'T:Salva nelle note del progetto', 'T:Salva CSV…'],
  'domande': ['how much does this job cost', 'calculate the selling price', 'make a quote', 'laser cost calculator',
              'machine hourly cost', 'how much to charge for a piece', 'price per piece and per quantity',
              'material cost per square meter', 'laser power consumption cost', 'laser tube wear in the price',
              'profit margin', 'quote for a customer']},
 {'id': 'pause_raffreddamento',
  'titolo': 'Cooling pauses in long jobs',
  'risposta': "Laser menu → Safety → «Cooling pauses…» (also in Preferences → Machine). Choose after how many minutes "
              "of work to stop and for how long: the machine stops only between one stroke and the next, turns the "
              "laser off and resumes from the same point, by itself or when you press «Resume now». If less than 2 "
              "minutes are left the pause is skipped. You can turn the air off and move the head aside. It applies to "
              "jobs sent by FreeLaserCut, not to G-code saved to a file or an SD card.",
  'refs': ['T:Pause di raffreddamento…', 'T:Riprendi adesso', "T:Spegni l'aria durante la pausa"],
  'domande': ['pauses during long jobs', 'let the laser cool down', 'stop 10 minutes every 30 minutes',
              'the laser gets hot in long jobs', 'automatic pause for the tube', 'laser module cooling',
              'stop the job every now and then', 'resume by itself after the pause', 'cooling pause']},
 {'id': 'barra_tuoi_comandi',
  'titolo': 'The commands added to the toolbar do not show',
  'risposta': "With «Customise the toolbar» (View, or right click on a toolbar) you add the commands you use most. If "
              "the window is narrow and they do not fit at the top, they go on a row of their own right below the "
              "toolbar, «Your commands»; widening the window brings them back up. Classic interface only.",
  'refs': ['T:Personalizza la barra…', 'H:fav_bar'],
  'domande': ['customize the toolbar does nothing', 'the commands I added do not appear',
              'I cannot see my commands in the toolbar', 'the toolbar is too short', 'favorite commands in the toolbar',
              'row of my commands below the toolbar']},
 {'id': 'vettorizza_zona',
  'titolo': 'Trace only part of an image',
  'risposta': "In «Trace image…» the wheel zooms where the mouse is, dragging moves the view and «Show all» shows it "
              "whole again. With «Only one area» you drag a rectangle: only that part is traced, with more detail and "
              "the threshold computed there. «Whole image» goes back to the whole photo.",
  'refs': ['T:Solo una zona', "T:Tutta l'immagine", 'T:Vedi tutto'],
  'domande': ['trace only part of the image', 'zoom in the tracing', 'zoom in trace image', 'more detail in tracing',
              'trace a piece of the photo', 'crop the area to trace']},
 {'id': 'foto_doppio_clic',
  'titolo': 'Open «Prepare photo» with a double-click',
  'risposta': "With the Select tool, double-click the photo: «Prepare photo» opens straight away, even if the photo is clipped with a shape. On a text the double-click lets you edit it, on other shapes it switches to «Edit nodes». A locked photo doesn't open: unlock it first.",
  'refs': ['T:Prepara foto'],
  'domande': ['how do I open prepare photo quickly', 'double click on the photo', 'edit the photo with a double click', 'open the photo settings', 'double click does not open the photo', 'prepare photo faster']},
 {'id': 'scultura_centine',
  'titolo': 'Wing ribs and separate slices from 3D Sculpture',
  'risposta': 'In «3D sculpture», with the layered style, there is «One slice every» (mm). Leave it equal to the material thickness for slices to glue on top of each other; make it larger for separate slices, for example the ribs of a wing every 50 mm to mount on a spar. In «Vertical» choose the axis to slice along.',
  'refs': ['T:Una fetta ogni'],
  'domande': ['wing ribs', 'separate slices from the 3d model', 'slice a wing for a model plane', 'one slice every 50 mm', 'fuselage sections', 'spaced slices in 3d sculpture']},
 {'id': 'k40_linee_veloci',
  'titolo': 'K40: the head stays still with the laser on',
  'risposta': 'On the K40 with the M2 Nano board, lines above 50 mm/s may not start: the head stays still with the laser on and then loses its position. Before the start FreeLaserCut warns you: lower the speed of the Line layers (to try, 20 mm/s = 1200 mm/min). Fill can take higher speeds. If it happens, press Stop at once.',
  'refs': [],
  'domande': ['the k40 does not move but the laser is on', 'k40 fast lines', 'the k40 head stays still', 'k40 burns in one spot', 'maximum line speed on the k40', 'm2 nano does not start']},
 {'id': 'macro_esporta',
  'titolo': 'Move macros to another computer',
  'risposta': 'In the macro window (Move tab) press «Export…»: the macros go into a .flcmacros file. On the other computer open the same window and press «Import…»: the macros arrive in the list and are saved when you press OK. Those with errors are discarded and the program says which; names already present get (2) at the end; at most 12 macros.',
  'refs': ['T:Esporta…', 'T:Importa…'],
  'domande': ['move the macros to another pc', 'export the macros', 'import the macros', 'save the macros to a file', 'copy the macros to the laptop', 'backup of the macros']},
 {'id': 'costi_dal_disegno',
  'titolo': 'Costs: pieces and consumption taken from the drawing',
  'risposta': 'In the cost window (also from the coin bottom left) the pieces in one job are counted from the closed outlines to cut, without holes and text, and for diode lasers the wall-socket watts are estimated from the laser power. Automatic fields have the «auto» or «estimated» mark: type over them to set them by hand, ↺ puts them back to the calculated value. «Show the pieces» lights up the counted outlines on the bed.',
  'refs': ['T:Mostra i pezzi'],
  'domande': ['the cost window counts the pieces', 'how many pieces come out of one job', 'coin bottom left', 'estimated wall socket watts', 'the piece count is wrong', 'show the counted pieces']},
 {'id': 'calibrazione_finecorsa',
  'titolo': 'Camera calibration: the head hits the edges (alarm 1)',
  'risposta': "It happens when the profile's work area is larger than the machine's real travel. Before every calibration that moves the head FreeLaserCut compares the area with the model's: if it is more than 5 mm larger it asks whether to use the model's area or «Keep my area» (modified machine). If alarm 1 comes, read the message: if it is about the area, correct it in the Machine tab; if it says the position was lost, check belts and pulleys and lower the speed next to «Movements:» in the Camera tab. Beside it there is also the distance from the edges: increase it if the limit switches are right next to the engraving area. Then unlock, home and redo the calibration from the start.",
  'refs': ['T:Tengo la mia area'],
  'domande': ['the head hits during calibration', 'alarm 1 during camera calibration', 'the camera calibration moves too fast', 'slow the head down during calibration', 'stay away from the edges during calibration', 'the calibration hits the limit switch', 'wrong work area', 'falcon hits the sides', 'keep my area']},
 {'id': 'calibra_piano_puntino',
  'titolo': "Calibrating the bed camera with the dot (and the machine's measurements)",
  'risposta': "The command is Laser → Cameras → «Camera calibration…»: in part 2 (the overhead camera) press «Calibrate». The head moves to several points and switches on a weak dot, which the camera finds by itself: you need a flat, light-coloured cardboard and some light. This calibration aligns the photo with the bed; it does not change the machine's measurements. If it is the engraved piece that has the wrong size, it depends on the board's steps per mm ($100 for X, $101 for Y): you correct them with Laser → Machine setup → «Calibrate the axes…».",
  'refs': ['A:camera_calib', 'A:axis_calib'],
  'domande': ['command to calibrate the bed measurements with the dot', 'calibrate the bed with the dot', 'calibrate the bed measurements', 'where is the dot calibration']},
 {'id': 'materiali_esporta',
  'titolo': 'Exporting or importing the material library',
  'risposta': "Laser → Materials → «Export the material library…» saves to a .flcmateriali file the entries you added (the manufacturers' tables are already in the program) and, if you want, the materials learned from photos. On the other computer, or for a friend, «Import a material library…»: choose whether to add the entries to yours or replace the whole library, and for duplicates whether to keep yours or the file's. Wrong entries are discarded and the program says which; before writing it makes a copy of your current library by itself. The same two commands are also in the «Material library» window.",
  'refs': ['T:Esporta la libreria dei materiali…', 'T:Importa una libreria di materiali…', 'T:Libreria materiali'],
  'domande': ['how do I export the material library', 'how do I import a material library', 'save my materials to a file', 'move my materials to another computer', 'share my material settings', 'backup of the material library', 'i changed computer and lost my materials', 'export material settings', "import a friend's materials"]},
 {'id': 'miei_siti',
  'titolo': 'My sites: opening the sites you use and importing the downloaded file',
  'risposta': "Tools → «My sites» → «Add or edit…»: type the name and address (https:// only) of the sites you use to prepare your jobs, for example box generators, images or fonts; the group is optional. Then open them from the same menu: the site opens in your browser and for a few minutes FreeLaserCut watches the downloads folder. If you download an SVG, a DXF, an image or a project, «Import» appears at the top: nothing comes in on its own. The list can be exported and imported; if your browser saves elsewhere, choose the folder in the same window.",
  'refs': ['T:I miei siti', 'T:Aggiungi o modifica…', 'T:Importa'],
  'domande': ['how do I add a favourite site', 'open a website from freelasercut', 'my favourite sites', 'import the file downloaded from the site', 'online box generator', 'import automatically from downloads', 'links to the sites i use', 'add a site to the menu', 'add a website i use often', 'websites i use often']},
 {'id': 'riferimento_tutto',
  'titolo': 'Turning a layer off moves the drawing (user origin or from the head)',
  'risposta': "When starting from the head or from the user origin, the point chosen with the 9 dots is usually taken on what gets engraved: if you turn output off on a layer, for example a jig already cut, the rest moves. In the Laser tab, under «Positioning», tick «The point applies to the whole drawing, including layers turned off»: the point is taken on everything you see on the bed, the other work plates included, and the text stays in place relative to the jig, even if you move the jig to a separate plate. Check with «Frame».",
  'refs': ['T:Il punto vale per tutto il disegno, anche i livelli spenti', 'H:frame'],
  'domande': ['if i turn off a layer the drawing moves', 'i turn off output on a layer and the job moves', 'with the jig turned off the text goes to zero', 'user origin and layer turned off', 'the text moves when i disable the jig', 'i turn off a layer and everything moves']},
 {'id': 'frecce_bordo',
  'titolo': 'The arrow does not go further: already at the edge',
  'risposta': "After homing, the arrows don't take the head past the edges of the profile's bed: near an edge the step gets shorter and the head stops half a millimetre away; if it is already there nothing moves and a line under the arrows says so. If the machine's bed is larger, fix the area in the Machine tab. If the board restarts by itself, when starting from machine coordinates Frame and Start ask you to home again.",
  'refs': ['H:home'],
  'domande': ['the arrow does not go further', 'already at the edge', 'the head does not reach the edge with the arrows', 'step shortened', 'after the restart it asks me to home']},
 {'id': 'autocalibrazione',
  'titolo': 'Auto-calibration: the overhead camera recalibrates itself from your jobs',
  'risposta': 'Laser → Cameras → «Auto-calibration…»: tick «Turn on auto-calibration». From then on, at the end of a '
              'job FreeLaserCut compares the engraving seen by the camera with the design and, if they do not match, '
              'corrects it by itself, area by area: a small job fixes its own area without touching the ones that are '
              'already accurate. If an accurate area turns out to have moved a lot (camera or piece moved) you decide '
              'with «Use this one». «Go back to the previous calibration» restores the earlier one (then the button '
              'becomes «Restore the later calibration») and «Choose a calibration…» lists the saved ones. You need a fixed overhead camera already calibrated once '
              '(Laser → Cameras → «Camera calibration…»), good light and the head not covering the design at the end of '
              'the job. For the first jobs use a light material: the engraving shows up better. It does not move the '
              'head and does not change the job. You can leave it on all the time: if everything is fine it only shows '
              'a line at the bottom. «Precision and latest measurements…» shows how precise each area is. If the camera '
              'has never been calibrated, press «Calibrate the camera…» in the same window.',
  'refs': ['A:autocal', 'A:camera_calib'],
  'domande': ['auto calibration',
              'autocalibration',
              'how do I turn on auto-calibration',
              'the camera calibrates itself',
              'calibrate the camera from my jobs',
              'the design does not match the camera photo',
              'go back to the previous camera calibration',
              'automatic camera calibration',
              'calibrate a camera I just mounted',
              'calibrate now']},
 {'id': 'test_passate',
  'titolo': 'Material test: how many passes to cut through',
  'risposta': 'Laser → Materials → «Material test…»: tick «Try several passes» and choose from how many to how many, for example 1 to 10. Set the power and speed you want and, under «Type», the cutting line: each row repeats the square with one more pass and the number is written next to it (x1, x2…). The first square that comes loose tells you how many you need. With more columns you try several speeds at once.',
  'refs': ['H:material_test', 'T:Prova più passate'],
  'domande': ['how many passes do I need to cut', 'test with several passes', 'try passes at the same power and speed', 'material test from 1 to 10 passes', 'find the number of passes']}
]

# 0.23.19 (lotti del 21 e 22/12): domande rimaste senza la risposta giusta
SCHEDE += [{'id': 'misura_strumento',
  'titolo': 'Measuring an object or a distance (dimensions)',
  'risposta': '«Measure» tool (M): move over a shape to read its width and height, over a side to read its length; '
              'drag from one point to another to measure a distance (the ends snap to nodes, corners and centres). '
              'The measurements are shown on screen and are not left written on the design. To keep two objects at a '
              'precise distance use the Dimension tool (D), the ruler with the padlock.',
  'refs': ['H:tool:measure', 'H:tool:quota'],
  'domande': ['can i dimension an object',
              'add dimensions to the drawing',
              'how do i measure an object',
              'measure a distance',
              'measure tool',
              'how long is a side',
              'ruler',
              'measure the distance between two points',
              'see the size of a part']},
 {'id': 'apri_ricevuto',
  'titolo': 'Opening a project or file someone sent me',
  'risposta': 'First save the file on the computer: in the chat or email choose Download or Save (it usually ends up '
              'in the Downloads folder). Then in FreeLaserCut: File → «Open…» (Ctrl+O) for a .flcut project; File → '
              '«Import…» for a drawing or an image (SVG, DXF, PNG, JPG). You can also drag the file onto the canvas. '
              'If it was sent to your phone, forward it to the computer (by email, for example) and download it '
              'there.',
  'refs': ['A:open', 'H:import'],
  'domande': ['open a project someone sent me on messenger',
              'open a file received on whatsapp',
              'how do i open a file i was sent',
              'open an attachment',
              'open a project received by email',
              'how do i open a project',
              'open a flcut file',
              'how do i open a downloaded file',
              'a friend gave me a project']},
 {'id': 'camera_risoluzione',
  'titolo': 'Camera resolution',
  'risposta': 'FreeLaserCut chooses the resolution, but you can change it: in the Camera panel, under the chosen '
              'camera, press «Seeing only part of the bed, or not sharp? Change resolution…». It tries the '
              'resolutions one at a time (about a minute) and shows the photos side by side: tap one that shows the'
              ' whole bed, the sharpest of those, then «Use this one». Some cameras at 1920 × 1080 cut a strip at '
              'the top and one at the bottom: it is written next to the photo. The head camera has the same command'
              ' in its own box, and there sharpness matters most. If you change the resolution the calibration must'
              ' be redone; the previous one stays saved and is valid again if you go back to its resolution.',
  'refs': ['T:Vedi solo una parte del piano, o poco nitido? Cambia risoluzione…', 'T:Usa questa'],
  'domande': ['the camera does not see the whole bed',
              'the camera cuts the bed at the top and bottom',
              'go back to the previous camera resolution',
              "i can't set the camera resolution",
              'set the camera resolution',
              'maximum camera resolution',
              'change the webcam resolution',
              'the camera has a low resolution',
              'the camera image is grainy',
              'the camera resolution has changed',
              'camera in full hd']},
 {'id': 'unita_velocita',
  'titolo': 'Speed in mm/s or mm/min',
  'risposta': 'Settings → «Units»: choose «Speed in mm/s (millimetres per second)» or «Speed in mm/min (millimetres '
              'per minute)». It only changes how speeds are written in the program: the job stays the same. 100 mm/s '
              'is 6000 mm/min.',
  'refs': ['T:Unità di misura', 'T:Velocità in mm/s (millimetri al secondo)'],
  'domande': ['can i use speed in mm/s',
              'speed in millimetres per second',
              'change the speed units',
              'mm per second instead of mm per minute',
              'convert mm/min to mm/s',
              'units',
              'speed is in mm/min i want mm/s']},
 {'id': 'salva_progetto',
  'titolo': 'Saving the project',
  'risposta': 'File → «Save» (Ctrl+S) saves the whole project in a .flcut file, with shapes, layers and settings; '
              '«Save as…» makes a copy under another name. The ● dot in the window title means there are unsaved '
              'changes. To give it to someone, just send them that file.',
  'refs': ['A:save', 'A:save_as'],
  'domande': ['how do i save the project',
              'save my work',
              'save as',
              'where are projects saved',
              'save a copy of the project',
              'what format does it save in',
              'send the project to a friend',
              'save the drawing']},
 {'id': 'antivirus',
  'titolo': 'The antivirus flags FreeLaserCut',
  'risposta': "Download FreeLaserCut only from the official website, the project's Releases page or the Microsoft "
              'Store. The Windows installer is not digitally signed yet, and some antivirus programs flag it for '
              'that reason even though it is clean. To be sure, compare the SHA-256 of the file you downloaded with '
              'the one in SHA256SUMS.txt published in the same Release: if they match, the file is the original. If '
              'you got it from another site, delete it and download it again from there.',
  'refs': ['H:updates'],
  'domande': ['the antivirus says there is a virus',
              'the antivirus blocks freelasercut',
              'is it safe to install',
              'windows defender flags it',
              'trojan',
              'does the program contain a virus',
              'malware',
              'the antivirus deleted the program',
              'antivirus false positive',
              'is the download safe']}]
_RISPOSTE_2212 = {'telefono': 'Laser → «Phone control…»: turn it on and point your phone at the QR code shown in the window. Do not '
             'open the FreeLaserCut website: the code leads to a page that lives on your computer, which is why '
             'phone and computer must be on the same Wi-Fi. There you find progress, camera, Pause and Stop.'}
_CODE_2212 = {'solo_una_parte': ' The tick is not remembered: every time the program starts it is off again, so you never engrave '
                   'only a part without noticing.'}
_IN_PIU_2212 = {'telefono': ['connect the phone',
              'how do i connect my mobile',
              'on the phone i see the website not the program',
              'use freelasercut from the phone',
              'phone qr code'],
 'forbici': ['eraser tool',
             'eraser',
             'erase only part of a curve',
             'erase a piece of a line',
             'remove a piece of a path'],
 'solo_una_parte': ['keep selected objects only always on', 'selected objects only turns off by itself'],
 'sistema_proprio': ['does it work with xtool',
                     'xtool m1',
                     'xtool s1',
                     '3d printer with a marlin laser module',
                     'ender 3 with a laser',
                     'marlin board',
                     'snapmaker',
                     'laserpecker'],
 'gratis': ['how can i donate',
            'i want to donate',
            'support the project',
            'buy you a coffee',
            'which version do i have installed',
            'where do i see the version number'],
 'recupero': ['i lost my work after a crash', 'the program crashed and i lost everything'],
 'wifi': ['the wifi gives an error at the end',
          'is my laser compatible with wifi',
          'wifi connection error',
          "the laser won't join my home network"],
 'rapporto': ['how do i send a file to support', 'my report arrived empty', 'what do i write in the report']}
for _sc in SCHEDE:
    if _sc['id'] in _RISPOSTE_2212:
        _sc['risposta'] = _RISPOSTE_2212[_sc['id']]
    if _sc['id'] in _CODE_2212:
        _sc['risposta'] = _sc['risposta'] + _CODE_2212[_sc['id']]
    if _sc['id'] in _IN_PIU_2212:
        _sc['domande'] = _sc['domande'] + [_d for _d in _IN_PIU_2212[_sc['id']] if _d not in _sc['domande']]

# 0.25.0: ripresa dopo lo Stop, frecce bloccate, area della scheda, coperchio, ordine dei piani
SCHEDE += [{'id': 'frecce_sblocca',
  'titolo': 'The arrows no longer move the head: «Unlock»',
  'risposta': 'If the board stops answering the arrows, a warning with the «Unlock» button appears under them: it '
              'restarts the board and discards the moves still waiting; the head does not move and the laser '
              'switches off. Then home the machine if it asks for it.',
  'refs': ['H:home'],
  'domande': ['the arrows are stuck',
              'the head no longer answers the arrows',
              'what is the unlock button under the arrows for',
              'the board is idle and does not answer the arrows',
              'after a few arrow clicks the head stops moving']},
 {'id': 'area_scheda',
  'titolo': "The profile is larger than the board's area",
  'risposta': "If the profile's area is larger than the one declared by the board, before Frame, Start, parking and "
              "calibrations a window shows both sizes: the first button sets the board's one, «Keep my area» keeps yours and "
              'does not ask again. Keep yours only if you are sure the head gets there: beyond the real travel it '
              'crashes. You can change it in the Machine tab.',
  'refs': ['H:home'],
  'domande': ['the profile says one size and the board another',
              'profile area larger than the board area',
              'what does keep my area mean',
              'the head crashes during the frame',
              'the board declares a smaller area']},
 {'id': 'coperchio_aperto',
  'titolo': '«Lid open»: the job does not start',
  'risposta': 'Some enclosed machines tell the program when the lid or the drawer is open: in that case Frame and '
              'Start wait. Close it, home again if the board restarted, and retry. If it is already closed and the '
              'message comes back, check the lid switch: «It is closed, continue» goes on anyway.',
  'refs': [],
  'domande': ['it says lid open but it is closed',
              'the job does not start because the lid is open',
              'drawer open',
              'lid sensor']}]
_RISPOSTE_240 = {'pausa_stop': '«Pause / resume» stops the head and starts it again from the same point; «Stop» interrupts the job '
               'and switches the laser off. After a Stop, or a power cut, «Resume» appears at the top (home the '
               'machine first if asked); if you press Start on the same design instead, FreeLaserCut asks whether to '
               'resume from where it stopped or start over. To resume, the material must not have moved. The '
               "program's «Stop» goes through the computer and the cable: it does not replace the machine's "
               'emergency stop button.'}
_CODE_240 = {'piani': " To change the order, drag a plate's tab, or the plate itself in the «Overview of the plates».",
 'frecce_bordo': ' The same happens if the profile is larger than the area declared by the board: the arrows stop '
                 'earlier.'}
_IN_PIU_240 = {'piani': ['change the order of the plates',
           'move a plate before another',
           'drag the plate tabs',
           'reorder the work plates'],
 'pausa_stop': ['after stop the job starts from the beginning',
                'i pressed stop how do i resume the job',
                'resume the engraving from where it stopped',
                'start asks whether to resume or start over']}
for _sc in SCHEDE:
    _sc['risposta'] = _RISPOSTE_240.get(_sc['id'], _sc['risposta']) + _CODE_240.get(_sc['id'], '')
    if _sc['id'] in _IN_PIU_240:
        _sc['domande'] = _sc['domande'] + _IN_PIU_240[_sc['id']]

# 0.25.0, seconda parte: foto insieme, nodi, telecamera senza homing, permesso per la macchina
SCHEDE += [{'id': 'foto_insieme',
  'titolo': 'Engraving several nearby photos together',
  'risposta': 'Put the photos on the same layer, open the layer settings (double click) → Image → «Grouping» and '
              'choose «Shared rows»: the laser engraves them row by row in a single pass, off between one and the '
              'next. The engraved dots are the same. It pays off with photos side by side; «Automatic» picks the '
              'faster way by itself.',
  'refs': [],
  'domande': ['engrave two photos together',
              'photos are engraved one at a time',
              'several photos side by side at the same time',
              'fewer reversals with many small photos',
              'shared rows']},
 {'id': 'nodi_posizione',
  'titolo': 'Moving a node by an exact amount',
  'risposta': 'With the Nodes tool click a node (Ctrl+click to add more): the arrow keys move it by 1 mm, with Shift '
              'by 10, with Ctrl by 0.1. The X and Y boxes in the bar show the position of the chosen nodes: type a '
              'number and Enter, and only they move.',
  'refs': [],
  'domande': ['move a node with the arrow keys',
              'type the coordinates of a node',
              'exact position of a node',
              'move a node by one millimetre']}]
_CODE_240B = {'claude': ' Moving the machine is a separate permission in the same window: «Also allow machine commands (homing, '
           'moves, frame, air)»; when it is on, a question appears on the screen before every move.',
 'senza_finecorsa': ' Camera calibration works too: it asks you to confirm the 0 and the area, then makes a slow '
                    'test run with the laser off.'}
_IN_PIU_240B = {'claude': ['can claude move the machine', 'permission for machine commands'],
 'senza_finecorsa': ['calibrate the camera without limit switches']}
for _sc in SCHEDE:
    _sc['risposta'] = _sc['risposta'] + _CODE_240B.get(_sc['id'], '')
    if _sc['id'] in _IN_PIU_240B:
        _sc['domande'] = _sc['domande'] + _IN_PIU_240B[_sc['id']]

# 0.25.1: questions asked to Lucio and reports, 24–27/12
SCHEDE += [{'id': 'kerf_segno',
  'titolo': 'Kerf offset: positive or negative',
  'risposta': 'Enter a positive number: it is the full width of the strip the laser removes, for example 0.15 mm. '
              'FreeLaserCut makes the pieces larger and the holes smaller by half of it, so both come out to size. If a '
              'hole is too wide, increase the number. A negative number does the opposite and is only useful if you want '
              'smaller pieces and wider holes. It works on closed outlines in Line mode. Try it on a scrap first.',
  'refs': ['T:Compensazione kerf', 'H:layers:settings'],
  'domande': ['kerf positive or negative',
              'kerf explained',
              'which sign for the kerf',
              'make a hole smaller with the kerf',
              'the holes come out too wide',
              'does positive kerf widen or tighten slots',
              'compensate the width of the cut']},
 {'id': 'disinstallare',
  'titolo': 'Remove FreeLaserCut from the computer',
  'risposta': 'On Windows: Windows Settings → Apps → Installed apps → FreeLaserCut → Uninstall. On Linux delete the '
              'AppImage file. On a Mac drag FreeLaserCut from the Applications folder to the Bin. The projects you saved '
              'stay where they are.',
  'refs': [],
  'domande': ['how to delete freelasercut',
              'uninstall freelasercut',
              'how do i uninstall the program',
              'remove freelasercut from my pc',
              'remove the program from the computer']},
 {'id': 'due_passate',
  'titolo': 'It makes two passes although I set one',
  'risposta': 'Usually there are two identical shapes on top of each other and the laser engraves both. Use Edit → Delete '
              'duplicates (Alt+D). If it still happens, check that the same shape is not on another layer too. Before '
              'starting, FreeLaserCut warns you when it finds duplicate shapes on the same layer.',
  'refs': ['A:duplicates'],
  'domande': ['i set one pass but it makes two',
              'the laser goes over the same line twice',
              'why does it cut the same outline twice',
              'passes set to one but it runs two',
              'everything is engraved twice']},
 {'id': 'testa_ferma',
  'titolo': 'The head view is frozen',
  'risposta': 'If the head camera stops sending pictures, FreeLaserCut says so in the view and, on Windows and Linux, tries '
              'to reopen it by itself. You can also do it with «Reopen the camera» in the same window. If it happens '
              'often, use another USB port for the camera, without a hub, and send us a report (Help → Send a report).',
  'refs': ['T:Riapri la telecamera', 'H:send_report'],
  'domande': ['the head camera is frozen',
              'the head view picture does not update',
              'the head camera stays on the first picture',
              'the mosaic comes out grey with stripes']},
 {'id': 'partenza_lenta',
  'titolo': 'The head travels slowly to the start of the design',
  'risposta': 'That is «Slow approach to the design»: the head travels to the start of the design at the chosen '
              'speed (3000 mm/min to begin with) instead of full speed, so it is less likely to lose steps. On '
              'machines added from 0.25.2 on it is already on, and the job start window tells you the first time. '
              'To turn it off: Laser tab, «Travel moves» section, untick it. If the head loses steps between one '
              'shape and the next, turn on «Slower travel moves» there instead.',
  'refs': ['T:Avvicinamento lento al disegno', 'T:Spostamenti a vuoto', 'T:Spostamenti a vuoto più lenti'],
  'domande': ['why does the head move slowly at the start of the job',
              'the head takes long to reach the design',
              'how do i turn off the slow approach',
              'disable the slow start of the head',
              'what is the slow approach to the design for',
              'the head starts at full speed and loses steps',
              'it loses steps when it starts from homing',
              'the laser loses steps during travel moves']}]
SCHEDE += [{'id': 'calibra_assi',  # 1.0
  'titolo': "Calibrating the axes: the machine doesn't make the right sizes",
  'risposta': 'Use it when a 100 mm design comes out at 99 or 101. It works with GRBL machines, connected and '
              'homed. 1) Place and secure a piece of card, or two strips 5 cm wide, along the two sides that start '
              'from the homing corner, and set the focus. 2) Open Laser → Machine setup → «Calibrate the axes…». 3)'
              ' Under «What do you measure with?» choose calliper or ruler: the longer the distance, the more '
              'precise the measurement. 4) Press «Frame» to check that the lines fall on the card, put your goggles'
              ' on and press «Start»: it engraves two lines for each axis. 5) Measure from centre to centre, or '
              'from the left edge of one line to the left edge of the other, and type the two numbers. 6) If it '
              'says it is right, you are done. If it suggests a correction, press «Apply and home again»: it copies'
              ' the settings, writes the new values to the board and reads them back. 7) Repeat the test to '
              'confirm. If the difference is over 2 % it asks for a second measurement before changing anything. '
              "«Put the previous values back» undoes it. It does not help with circles that don't close or zigzag "
              'lines (that is belts and screws), nor with the few tenths the beam removes when cutting: for those '
              'use the «Kerf test…».',
  'refs': ['A:axis_calib', "T:Applica e rifai l'homing", 'T:Rimetti i valori di prima', 'A:kerf_test'],
  'domande': ['how do I calibrate the axes',
              'calibrate the x and y axes',
              'a 100 mm square measures 99',
              'fix the steps per mm of the axes',
              'axis calibration',
              'how to calibrate the axes',
              'a 100 mm piece comes out 99',
              'the machine makes the wrong sizes',
              'correct the steps per millimetre',
              'change $100 and $101',
              'calibrate the machine measurements',
              'undo the axis calibration',
              'the engraved square is longer on one side']}]
SCHEDE += [{'id': 'affina_testa',  # 1.0
  'titolo': 'The design does not match the engraving in the head view',
  'risposta': 'Use «Refine with the last job…» in the head view, in the «Calibration» box. Engrave a design a few '
              'centimetres wide on a light material and do not move the workpiece: the head photographs it from '
              'several points with the laser off and, if the camera has shifted, suggests a correction. «Use this '
              'one» keeps it, «Back to the previous one» undoes it. The camera must already be calibrated once and '
              'must move up and down with the laser. It works within an hour of the end of the job.',
  'refs': ["T:Affina con l'ultimo lavoro…", 'T:Usa questa', 'T:Torna alla precedente'],
  'domande': ['the design on the video does not match the engraving',
              'the head camera has shifted',
              'correct the head camera with a job',
              'refine the head camera calibration',
              'the camera on the head is slightly off']}]
SCHEDE += [{'id': 'sensore_fiamma',  # 1.0
  'titolo': "Alarm 12: the machine's flame sensor",
  'risposta': 'Some machines, for example Longer ones, have a flame sensor: when it trips they stop the job and '
              'send alarm 3 and right after it alarm 12. 1) Check right away whether there is a real fire and put '
              "it out. 2) If there isn't, the sensor may have been fooled by strong light (sun, spotlight, a lamp "
              'nearby) or by dirt: remove the light and clean it with the machine off. 3) If it trips while '
              'cutting, the small flame under the beam is too big: more air, more speed or less power. 4) Then '
              'unlock the machine ($X) and home again, because the position is lost. Do not remove it: it protects '
              'you.',
  'refs': ['A:unlock_m', 'H:home', 'H:fire_guard'],
  'domande': ['alarm 12',
              'the machine stops with flame sensor',
              'the flame sensor trips by itself',
              'alarm 3 and then alarm 12',
              'the longer stops and says flame sensor']}]
