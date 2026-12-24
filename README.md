# MaskScope: rotoscoping automatico di persone dentro DaVinci Resolve (gratis)

Nella versione gratuita di DaVinci la **Magic Mask** non c'è (è solo nella Studio).
MaskScope aggiunge alla **pagina Fusion** un nodo che fa la stessa cosa: metti un mirino sulle
persone, premi un pulsante e la clip in timeline diventa le persone su sfondo trasparente.
Niente esportazioni, niente programmi da aprire: lavori sempre dentro DaVinci.

Dietro le quinte usa **SAM 2** di Meta (gratuito e open source), che l'installatore scarica da solo.

## Installazione (Windows, una volta sola)

1. Scarica il pacchetto (su GitHub: pulsante verde **Code** > **Download ZIP**), estrailo
   (clic destro > **Estrai tutto**) e fai doppio clic su **installa.bat**.
   Se Windows mostra "Windows ha protetto il PC": **Ulteriori informazioni** > **Esegui comunque**.
2. Aspetta la scritta **INSTALLAZIONE COMPLETATA** (10-20 minuti la prima volta, circa 3 GB).
   Non serve installare Python o altro: scarica tutto da solo in `%APPDATA%\MaskScope`.
   Se avevi la versione precedente ("Scontorno persone"), viene aggiornata riusando quanto già scaricato.
3. Chiudi e riapri DaVinci Resolve.

## Uso in DaVinci

1. Pagina **Edit**: seleziona la clip con le persone (meglio provare prima con una clip di 5-10 secondi).
2. Vai nella pagina **Fusion** (icona in basso, oppure Shift+5).
3. Clicca sulla linea tra **MediaIn1** e **MediaOut1**, premi **Shift+Spazio**, scrivi **MaskScope**
   e premi Invio: il nodo viene inserito tra i due.
4. Clic sul nodo MaskScope: a destra (Inspector) vedi i comandi. Nel visore compare un **mirino**.
5. Vai su un fotogramma in cui le persone si vedono bene e **trascina il mirino sul busto della persona** (non sul viso, se no prende solo la testa).
   - Altre persone: spunta **Persona 2**, **Persona 3**, ... e trascina i loro mirini.
   - Se manca un pezzo (dita, capelli, una borsa): spunta **Aggiungi punto 1** (fino a 4) e metti quel
     mirino sul pezzo mancante; si unisce alla persona più vicina.
   - Se viene preso qualcosa che non c'entra: spunta **Escludi zona 1** e metti quel mirino sopra. (fino a 4 zone)
6. Premi **1. Prova sul fotogramma**: dopo qualche secondo (la prima volta di più) nel visore la
   persona trovata diventa **rossa** con il contorno giallo. Se non va bene, sposta i mirini o usa
   Escludi zona e premi di nuovo **1. Prova**.
6b. Se la prova va bene, scegli **Qualità** e **Bordi** (Precisi = capelli e dettagli) e premi
   **2. Segui su tutta la clip**: la clip parte da sola dall'inizio (se non parte, premi Play) e
   MaskScope raccoglie i fotogrammi; poi calcola. Alla fine la persona è **rossa su tutta la clip**:
   premi Play e controlla.
6c. Se il controllo va bene premi **3. Ritaglia**: il ritaglio è immediato.
7. Durante il passo 2 la clip deve scorrere **fino alla fine** (se non è partita da sola premi **Play**,
   barra spaziatrice): MaskScope raccoglie i fotogrammi (nello **Stato** vedi il conteggio).
8. Poi il calcolo va avanti **in sottofondo, senza finestre**: lascia scorrere la clip e nel visore vedi
   la **schermata di avanzamento** (persone in rosso, barra colorata e percentuale); nello Stato c'è la
   stessa barra. Quando finisce, la clip mostra la persona in rosso su tutti i fotogrammi.
   La prima volta il motore carica l'intelligenza artificiale (qualche secondo in più); poi resta
   pronto in sottofondo per 30 minuti, così le prove successive sono molto più veloci.

## Rilevamento (se mancano dei pezzi)

Nel menu **Rilevamento**:

- **Stretto**: tiene solo le parti di cui l'IA è sicura (taglio pulito, ma può perdere mani e dita);
- **Generoso** (consigliato): tiene anche mani mosse, dita e bordi sfocati;
- **Molto generoso**: se mancano ancora dei pezzi; può prendere un po' di sfondo attorno.

Con Generoso e Molto generoso, se un pezzo della persona sparisce per un solo fotogramma (per
esempio una mano mossa) viene rimesso prendendolo dal fotogramma prima e da quello dopo.

## Risoluzione del taglio

Nel menu **Risoluzione del taglio** scegli su quanti pixel lavora MaskScope:

- **Normale (1024 px)**: veloce, va bene per la maggior parte dei video;
- **Doppia (2048 px)**: bordi più precisi (dita, capelli); la raccolta dei fotogrammi è circa 3-4 volte più lenta;
- **Piena**: alla risoluzione del video, la più precisa e la più lenta (un video 4K richiede molto tempo e memoria).

L'IA riconosce la persona sempre a circa 1024 pixel; la risoluzione più alta serve per rifinire il
bordo sul dettaglio vero del video invece che su un'immagine rimpicciolita.

## Aggiornamenti automatici

Dalla versione 2.5 MaskScope controlla da solo se c'è una versione nuova (al massimo ogni 6 ore,
quando usi il nodo) e la scarica in sottofondo, senza interromperti. La versione nuova si attiva
al **prossimo avvio di DaVinci**. Il pulsante **Aggiorna MaskScope** resta per aggiornare subito.

## Usarlo nella pagina Edit (direttamente in timeline)

MaskScope c'è anche come **effetto della pagina Edit**:

1. Pagina **Edit** → **Effects** (Effetti, in alto a sinistra) → **Toolbox** → **Effects** (o cerca
   "MaskScope" nella casella di ricerca).
2. **Trascina MaskScope sulla clip** in timeline. I comandi compaiono nell'**Inspector** (a destra),
   nella scheda **Effects**.
3. Per vedere e spostare i **mirini** nel visore: in basso a sinistra del visore apri il menu delle
   sovrimpressioni e scegli **Fusion Overlay**.
4. Poi come sempre: **1. Prova**, **2. Segui** (lascia scorrere la clip fino alla fine), **3. Ritaglia**.
   Se MaskScope non sa quanto è lunga la clip, raccoglie i fotogrammi che passano: quando la clip è
   finita premi **Avvia con i fotogrammi raccolti**.

Nella pagina Edit non c'è l'ingresso "Maschera disegnata": per disegnare la persona usa la pagina Fusion.
Lo **zoom e le altre modifiche dell'Inspector** restano valide sulla clip.

## Selezione a mano (disegnare la persona)

Se i mirini non bastano, puoi **disegnare tu** la persona sul fotogramma di partenza, con gli
strumenti di Fusion: MaskScope usa il disegno come base e lo segue su tutta la clip.

1. Vai sul fotogramma in cui le persone si vedono bene.
2. Nella barra degli strumenti di Fusion (sopra l'area dei nodi) clicca **Polygon** (oppure
   Shift+Spazio e cerca "Polygon"). Con il nodo Polygon selezionato, nel visore **clicca pochi punti
   attorno alla persona** e chiudi la forma cliccando di nuovo sul primo punto.
   Va bene anche approssimativo. Per le curve morbide usa **B-Spline** al posto di Polygon.
3. **Collega** il disegno: trascina l'uscita del nodo Polygon (il quadratino a destra) sul secondo
   ingresso del nodo MaskScope, quello chiamato **Maschera disegnata**.
4. In MaskScope scegli come usarlo nel menu **Maschera disegnata**:
   - **Rifinita dall'IA**: l'intelligenza artificiale aggancia il disegno ai bordi veri (consigliato);
   - **Esattamente come disegnata**: usa la tua forma così com'è.
5. Premi **1. Prova sul fotogramma**, poi **2. Segui** e **3. Ritaglia** come sempre.

Più persone: disegna una forma per ognuna (un Polygon per persona, collegando il secondo Polygon
all'ingresso maschera del primo), oppure disegnane una e usa i mirini per le altre.
I mirini **Escludi zona** funzionano anche con il disegno: aiutano a togliere quello che non va.
Se la forma risulta deformata (video verticale), nel nodo Polygon, scheda **Image**, imposta la
stessa larghezza e altezza della clip.

Nel menu **Uscita** del nodo puoi scegliere anche:
- **Solo maschera** (bianco/nero), per usarla in altri nodi;
- **Sfondo senza le persone**, per lavorare solo sullo sfondo.

Per correggere: sposta i mirini (anche su un altro fotogramma) e premi di nuovo **1. Prova**, **2. Segui** e **3. Ritaglia**.
Per bordi più morbidi o più stretti cambia **Bordi** o **Allarga / restringi** e ricalcola.

## Aggiornare MaskScope

Nel nodo MaskScope premi **Aggiorna MaskScope**: in pochi secondi, senza finestre, scarica da
GitHub l'ultima versione (DaVinci resta fermo intanto). Se c'è una versione nuova DaVinci si
chiude e si riapre da solo; se il progetto non è salvato, DaVinci chiede se salvarlo: rispondi di sì. In alto nell'Inspector vedi
il numero di versione installato.

Il repository GitHub deve essere **Pubblico**, altrimenti il download non è permesso.

## Problemi

- **Non trovo MaskScope con Shift+Spazio**: riavvia DaVinci. Controlla che esista il file
  `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Fuses\MaskScope.fuse`
  (se no, rilancia installa.bat).
- **"Non riesco a sapere quanto e' lunga la clip"**: nell'Inspector del nodo scrivi **Primo fotogramma** e
  **Ultimo fotogramma** (i numeri a sinistra e a destra della barra del tempo sotto il visore di Fusion).
- **Lo Stato mostra un errore**: fai uno screenshot e mandalo. I dettagli del motore sono in
  `%APPDATA%\MaskScope\motore_log.txt`.
- **Registro dei passaggi**: Win+R, incolla `%APPDATA%\MaskScope\log.txt`, Invio.
- **È lento**: senza scheda video NVIDIA il calcolo usa il processore. Scegli Qualità "Veloce"
  e lavora su clip corte.

## Disinstallare

Cancella la cartella `%APPDATA%\MaskScope` e il file `MaskScope.fuse` nella cartella Fuses indicata sopra.

---

## Uso da riga di comando (facoltativo, anche su Mac)

Il motore si può usare anche senza DaVinci, con una finestra propria per cliccare e controllare il risultato:

```bash
python maskscope.py "C:\percorso\mio_video.mp4" --inizio 12.5 --fine 20
```

Produce `..._scontornato.mov` (ProRes 4444 con trasparenza) e `..._matte.mov` (maschera).
Opzioni: `--modello tiny|small|base|large`, `--bordi precisi|morbidi|netti`, `--allarga N`, `--separati`.

---

# SocialOverlay

Guide dei social sopra il video, per montare bene i video verticali: mostra dove finiranno
**pulsanti, nome, descrizione e menu** di TikTok, Instagram Reels, YouTube Shorts, Storie e
Facebook Reels, la **zona sicura** per i testi, la **regola dei terzi** e il **centro**.
Le interfacce sono disegnate in modo generico (niente loghi): servono a vedere gli ingombri.

Si installa e si aggiorna insieme a MaskScope.

## Come si usa (pagina Edit)

1. Consigliato: in **Effects → Toolbox → Effects** trascina un **Adjustment Clip** sulla traccia più in alto
   della timeline e allungalo su tutto il video.
2. Cerca **SocialOverlay** negli effetti e trascinalo sull'Adjustment Clip (o su una clip).
3. Nell'Inspector scegli il **Social** e cosa vedere: pulsanti e scritte, zona sicura, parte tagliata,
   regola dei terzi, centro, opacità.
4. **Prima di esportare spegni l'effetto** (l'interruttore accanto al nome nell'Inspector) o la traccia
   dell'Adjustment Clip: altrimenti le guide finiscono nel video.

Se la timeline è orizzontale (16:9) e scegli un social verticale, la parte che il social taglia
diventa scura: utile per reinquadrare.

La prima volta che scegli un social la guida si prepara in pochi secondi (DaVinci resta fermo un
momento), poi resta salvata in `%APPDATA%\MaskScope\social`.
