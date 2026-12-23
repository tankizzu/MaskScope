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
   - Se viene preso qualcosa che non c'entra: spunta **Escludi zona 1** e metti quel mirino sopra.
6. Premi **1. Prova sul fotogramma**: dopo qualche secondo (la prima volta di più) nel visore la
   persona trovata diventa **rossa** con il contorno giallo. Se non va bene, sposta i mirini o usa
   Escludi zona e premi di nuovo **1. Prova**.
6b. Se la prova va bene, scegli **Qualità** e **Bordi** (Precisi = capelli e dettagli) e premi
   **2. Segui su tutta la clip**: la clip parte da sola dall'inizio (se non parte, premi Play) e
   MaskScope raccoglie i fotogrammi; poi calcola. Alla fine la persona è **rossa su tutta la clip**:
   premi Play e controlla.
6c. Se il controllo va bene premi **3. Ritaglia**: il ritaglio è immediato.
7. Durante il passo 2 la clip deve scorrere **fino alla fine** (se non è partita da sola premi **Play**,
   barra spaziatrice): MaskScope raccoglie
   i fotogrammi mentre scorrono. Nel riquadro **Stato** vedi il conteggio (es. "Raccolgo i fotogrammi: 40/120").
   Arrivato in fondo parte da solo, anche se DaVinci ha saltato qualche fotogramma.
   Se resta fermo, premi **Avvia con i fotogrammi raccolti**.
8. Quando li ha tutti si apre da sola la finestra **MaskScope** con l'avanzamento
   (se non la vedi, guarda nella barra delle applicazioni: può essere dietro DaVinci;
   se la finestra non riesce ad aprirsi, il calcolo parte lo stesso senza finestra).
   DaVinci resta fermo finché non finisce: è normale. Puoi fermare il Play.
9. Quando la finestra si chiude, nel visore vedi le persone scontornate.
   Se vedi ancora lo sfondo, premi **Aggiorna anteprima**.
10. Torna nella pagina **Edit**: mettila sulla traccia **V2** e lo sfondo che vuoi sulla **V1**.

Nel menu **Uscita** del nodo puoi scegliere anche:
- **Solo maschera** (bianco/nero), per usarla in altri nodi;
- **Sfondo senza le persone**, per lavorare solo sullo sfondo.

Per correggere: sposta i mirini (anche su un altro fotogramma) e premi di nuovo **1. Prova**, **2. Segui** e **3. Ritaglia**.
Per bordi più morbidi o più stretti cambia **Bordi** o **Allarga / restringi** e ricalcola.

## Aggiornare MaskScope

Nel nodo MaskScope premi **Aggiorna MaskScope**: si apre una finestra che scarica da GitHub
l'ultima versione (pochi secondi). Quando la finestra si chiude, DaVinci si chiude e si
riapre da solo; se il progetto non è salvato, DaVinci chiede se salvarlo: rispondi di sì. In alto nell'Inspector vedi
il numero di versione installato.

Il repository GitHub deve essere **Pubblico**, altrimenti il download non è permesso.

## Problemi

- **Non trovo MaskScope con Shift+Spazio**: riavvia DaVinci. Controlla che esista il file
  `%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Fuses\MaskScope.fuse`
  (se no, rilancia installa.bat).
- **"Non riesco a sapere quanto e' lunga la clip"**: nell'Inspector del nodo scrivi **Primo fotogramma** e
  **Ultimo fotogramma** (i numeri a sinistra e a destra della barra del tempo sotto il visore di Fusion).
- **La finestra nera mostra un errore**: fai una foto e mandala.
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
