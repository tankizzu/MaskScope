#!/usr/bin/env python3
"""
maskscope.py - Rotoscoping automatico di una o piu persone, per DaVinci Resolve
(anche versione gratuita, dove la Magic Mask non c'e').

Usa SAM 2 (Segment Anything 2, Meta, gratuito e open source).

Flusso:
  1. impostazioni (qualita', tipo di bordo, allarga/restringi);
  2. clicchi sulle persone;
  3. SAM 2 le segue per tutta la clip;
  4. CONTROLLO: scorri il risultato, correggi con un click dove sbaglia, R per ricalcolare;
  5. esporta: video trasparente (ProRes 4444 + alpha) e matte bianco/nero.

Uso da riga di comando:
    python maskscope.py mio_video.mp4 [--inizio 12.5 --fine 20] [--modello large]
                        [--bordi precisi|morbidi|netti] [--allarga 2] [--separati]

Comandi nella finestra:
    click sinistro   = fa parte della persona
    click destro     = NON fa parte della persona
    N                = nuova persona        1..9 = scegli la persona da correggere
    Z                = annulla l'ultimo punto
    A / D            = fotogramma precedente / successivo (o la barra in alto)
    P                = play / pausa (nel controllo)
    INVIO            = avvia (prima)  /  esporta (nel controllo)
    R                = ricalcola con le correzioni (nel controllo)
    ESC              = esci
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

try:
    import torch
except ImportError:
    sys.exit("Manca PyTorch. Vedi LEGGIMI.md per l'installazione.")

try:
    from sam2.build_sam import build_sam2_video_predictor
except ImportError:
    sys.exit("Manca SAM 2. Installa con:\n  pip install git+https://github.com/facebookresearch/sam2.git")


MODELLI = {
    "tiny":  ("sam2.1_hiera_tiny.pt",      "configs/sam2.1/sam2.1_hiera_t.yaml"),
    "small": ("sam2.1_hiera_small.pt",     "configs/sam2.1/sam2.1_hiera_s.yaml"),
    "base":  ("sam2.1_hiera_base_plus.pt", "configs/sam2.1/sam2.1_hiera_b+.yaml"),
    "large": ("sam2.1_hiera_large.pt",     "configs/sam2.1/sam2.1_hiera_l.yaml"),
}
BORDI = ("precisi", "morbidi", "netti")
URL_BASE = "https://dl.fbaipublicfiles.com/segment_anything_2/092824/"
CARTELLA = Path(__file__).resolve().parent
CARTELLA_MODELLI = CARTELLA / "modelli"
FILE_IMPOSTAZIONI = CARTELLA / "impostazioni.json"

COLORI = [(0, 200, 255), (255, 100, 0), (0, 255, 0), (255, 0, 200),
          (0, 120, 255), (255, 255, 0), (150, 0, 255), (0, 255, 180)]

FFMPEG = "ffmpeg"


# --------------------------------------------------------------------------- utilita'

def esegui(cmd):
    if cmd[0] == "ffmpeg":
        cmd = [FFMPEG] + cmd[1:]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"Errore ffmpeg:\n{' '.join(cmd)}\n{r.stderr[-2000:]}")
    return r.stdout


def controlla_ffmpeg():
    global FFMPEG
    trovato = shutil.which("ffmpeg")
    if trovato is None:
        try:
            import imageio_ffmpeg
            trovato = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            sys.exit("ffmpeg non trovato. Installa con: pip install imageio-ffmpeg")
    FFMPEG = trovato


def info_video(path):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        sys.exit(f"Non riesco ad aprire il video: {path}")
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    cap.release()
    fr = Fraction(fps).limit_denominator(1001)  # es. 29.97 -> 30000/1001
    return w, h, f"{fr.numerator}/{fr.denominator}"


def scarica_modello(nome):
    file, cfg = MODELLI[nome]
    CARTELLA_MODELLI.mkdir(exist_ok=True)
    dest = CARTELLA_MODELLI / file
    if not dest.exists():
        print(f"Scarico il modello '{nome}' (solo la prima volta)...")
        tmp = dest.with_suffix(".part")
        urllib.request.urlretrieve(URL_BASE + file, tmp)
        tmp.rename(dest)
    return str(dest), cfg


def scegli_device():
    if torch.cuda.is_available():
        return torch.device("cuda")
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return torch.device("mps")
    print("ATTENZIONE: nessuna GPU trovata, uso la CPU (sara' lento).")
    return torch.device("cpu")


def args_taglio(inizio, fine):
    a = []
    if inizio is not None:
        a += ["-ss", str(inizio)]
    if fine is not None:
        a += ["-to", str(fine)]
    return a


# --------------------------------------------------------------------------- impostazioni

def carica_impostazioni():
    base = {"modello": "small", "bordi": "precisi", "allarga": 0, "pulizia": True, "separati": False}
    try:
        base.update(json.loads(FILE_IMPOSTAZIONI.read_text(encoding="utf-8")))
    except Exception:
        pass
    return base


def finestra_impostazioni(imp, intervallo=False):
    """Piccola finestra per scegliere le opzioni. Ritorna None se annullata.
    Con intervallo=True chiede anche da che secondo a che secondo lavorare."""
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        return imp  # niente tkinter: usa le impostazioni salvate

    qualita = [("Veloce", "tiny"), ("Buona", "small"), ("Ottima", "base"), ("Massima (lenta)", "large")]
    bordi = [("Precisi (capelli, dettagli)", "precisi"), ("Morbidi", "morbidi"), ("Netti", "netti")]
    esito = {}

    root = tk.Tk()
    root.title("MaskScope")
    root.attributes("-topmost", True)
    root.resizable(False, False)
    f = ttk.Frame(root, padding=16)
    f.grid()

    ttk.Label(f, text="Qualità").grid(row=0, column=0, sticky="w", pady=4)
    v_q = tk.StringVar(value=next(t for t, k in qualita if k == imp["modello"]))
    ttk.Combobox(f, textvariable=v_q, values=[t for t, _ in qualita], state="readonly",
                 width=28).grid(row=0, column=1, pady=4)

    ttk.Label(f, text="Bordi").grid(row=1, column=0, sticky="w", pady=4)
    v_b = tk.StringVar(value=next(t for t, k in bordi if k == imp["bordi"]))
    ttk.Combobox(f, textvariable=v_b, values=[t for t, _ in bordi], state="readonly",
                 width=28).grid(row=1, column=1, pady=4)

    ttk.Label(f, text="Allarga / restringi (pixel)").grid(row=2, column=0, sticky="w", pady=4)
    v_a = tk.IntVar(value=int(imp["allarga"]))
    ttk.Spinbox(f, from_=-20, to=20, textvariable=v_a, width=6).grid(row=2, column=1, sticky="w", pady=4)

    v_p = tk.BooleanVar(value=bool(imp["pulizia"]))
    ttk.Checkbutton(f, text="Pulizia (riempi buchi, togli macchioline)",
                    variable=v_p).grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
    if intervallo:
        ttk.Label(f, text="Da secondo (vuoto = inizio)").grid(row=6, column=0, sticky="w", pady=4)
        v_da = tk.StringVar()
        ttk.Entry(f, textvariable=v_da, width=8).grid(row=6, column=1, sticky="w", pady=4)
        ttk.Label(f, text="A secondo (vuoto = fine)").grid(row=7, column=0, sticky="w", pady=4)
        v_a2 = tk.StringVar()
        ttk.Entry(f, textvariable=v_a2, width=8).grid(row=7, column=1, sticky="w", pady=4)
        ttk.Label(f, text="Consiglio: provalo prima su 5-10 secondi.",
                  foreground="gray").grid(row=8, column=0, columnspan=2, sticky="w")

    def secondi(v):
        t = v.get().strip().replace(",", ".")
        return float(t) if t else None

    v_s = tk.BooleanVar(value=bool(imp["separati"]))
    ttk.Checkbutton(f, text="Una maschera separata per ogni persona",
                    variable=v_s).grid(row=4, column=0, columnspan=2, sticky="w", pady=4)

    def ok():
        if intervallo:
            try:
                esito["inizio"], esito["fine"] = secondi(v_da), secondi(v_a2)
            except ValueError:
                from tkinter import messagebox
                messagebox.showerror("Rotoscoping", "Scrivi i secondi come numero, es. 12 o 12,5")
                return
        esito.update(modello=dict(qualita)[v_q.get()], bordi=dict(bordi)[v_b.get()],
                     allarga=int(v_a.get()), pulizia=v_p.get(), separati=v_s.get())
        root.destroy()

    b = ttk.Frame(f)
    b.grid(row=9, column=0, columnspan=2, pady=(12, 0), sticky="e")
    ttk.Button(b, text="Annulla", command=root.destroy).grid(row=0, column=0, padx=4)
    ttk.Button(b, text="Scegli le persone", command=ok).grid(row=0, column=1, padx=4)
    root.bind("<Return>", lambda e: ok())
    root.bind("<Escape>", lambda e: root.destroy())
    root.mainloop()

    if not esito:
        return None
    try:
        da_salvare = {k: v for k, v in esito.items() if k not in ("inizio", "fine")}
        FILE_IMPOSTAZIONI.write_text(json.dumps(da_salvare), encoding="utf-8")
    except Exception:
        pass
    return esito


def scegli_video():
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return None
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    p = filedialog.askopenfilename(title="Scegli il video da scontornare", filetypes=[
        ("Video", "*.mp4 *.mov *.mkv *.avi *.m4v *.mxf *.webm"), ("Tutti i file", "*.*")])
    root.destroy()
    return p or None


def avviso_finale(uscita, nome):
    """Apre la cartella dei risultati e spiega cosa fare in DaVinci."""
    try:
        if sys.platform == "win32":
            os.startfile(str(uscita))
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        messagebox.showinfo("MaskScope - fatto!",
                            f"Ho aperto la cartella con i risultati.\n\n"
                            f"In DaVinci trascina {nome}_scontornato.mov nel Media Pool e poi "
                            f"sulla traccia V2, sopra lo sfondo che vuoi.\n\n"
                            f"{nome}_matte.mov e' la maschera bianco/nero, se ti serve.")
        root.destroy()
    except Exception:
        pass


# --------------------------------------------------------------------------- rifinitura maschera

def filtro_guidato(guida, p, r, eps):
    """Guided filter (He et al.): fa aderire il bordo della maschera ai dettagli dell'immagine."""
    k = (2 * r + 1, 2 * r + 1)
    m = lambda x: cv2.boxFilter(x, -1, k)
    mI, mp = m(guida), m(p)
    a = (m(guida * p) - mI * mp) / (m(guida * guida) - mI * mI + eps)
    b = mp - a * mI
    return m(a) * guida + m(b)


def pulisci(m, area_min):
    """Toglie macchioline staccate e riempie i buchi piccoli. I pezzetti vicini alla persona
    (punte delle dita, ciocche di capelli) restano: si tolgono solo quelli lontani."""
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    if n > 2:
        grande = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        H0, W0 = m.shape
        r = max(3, int(0.03 * max(H0, W0)))
        vicino = cv2.dilate((lab == grande).astype(np.uint8),
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)).astype(bool)
    else:
        vicino = None
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] < area_min:
            if vicino is not None and vicino[lab == i].any():
                continue
            m[lab == i] = 0
    inv = (m == 0).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(inv, connectivity=8)
    H, W = m.shape
    for i in range(1, n):
        x, y, w, h, a = st[i]
        tocca_bordo = x == 0 or y == 0 or x + w >= W or y + h >= H
        if not tocca_bordo and a < area_min * 4:
            m[lab == i] = 1
    return m


def rifinisci(maschera, img, imp):
    """maschera bool HxW -> alpha uint8 HxW con bordi rifiniti."""
    H, W = maschera.shape
    s = max(1.0, H / 1080.0)                 # scala dei parametri con la risoluzione
    m = maschera.astype(np.uint8)
    if not m.any():
        return np.zeros((H, W), np.uint8)
    if imp["pulizia"]:
        m = pulisci(m, area_min=int(H * W * 0.0005))
    px = int(imp["allarga"])
    if px:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * abs(px) + 1,) * 2)
        m = cv2.dilate(m, k) if px > 0 else cv2.erode(m, k)

    p = m.astype(np.float32)
    if imp["bordi"] == "precisi":
        guida = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
        r = int(round(6 * s))
        a = np.clip(filtro_guidato(guida, p, r, 1e-3), 0, 1)
        # applica solo in una fascia attorno al bordo: dentro pieno, fuori vuoto
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
        dentro = cv2.erode(m, k).astype(bool)
        fuori = ~cv2.dilate(m, k).astype(bool)
        a[dentro], a[fuori] = 1.0, 0.0
        # la rifinitura puo' solo ammorbidire il bordo verso l'esterno: non toglie mai quello che
        # l'IA ha selezionato (con colori simili, es. dita su uno sfondo rosa, le assottigliava)
        a = np.maximum(a, cv2.GaussianBlur(p, (0, 0), 0.7))
    elif imp["bordi"] == "morbidi":
        a = cv2.GaussianBlur(p, (0, 0), 2.5 * s)
    else:  # netti: solo un filo di antialias
        a = cv2.GaussianBlur(p, (0, 0), 0.7)
    return (a * 255 + 0.5).astype(np.uint8)


# --------------------------------------------------------------------------- interfaccia

class Selettore:
    """Finestra OpenCV per cliccare le persone, controllare e correggere il risultato."""

    def __init__(self, predictor, state, cartella_frame, n_frame, h, w):
        self.p = predictor
        self.state = state
        self.cartella = cartella_frame
        self.n = n_frame
        self.h, self.w = h, w
        self.frame_idx = 0
        self.persona = 1
        self.punti = []          # (frame_idx, obj_id, x, y, label)
        self.anteprima = {}      # obj_id -> bool HxW, maschera "fresca" del frame corrente
        self.risultato = None    # dict frame -> {obj: bit compressi}, dopo il tracciamento
        self.modificato = False
        self.play = False

    # -- dati
    def carica(self, i):
        return cv2.imread(os.path.join(self.cartella, f"{i:05d}.jpg"))

    def ricalcola(self):
        """Riapplica tutti i punti (su tutti i fotogrammi) e aggiorna l'anteprima."""
        self.p.reset_state(self.state)
        self.anteprima = {}
        gruppi = {}
        for f, o, x, y, l in self.punti:
            gruppi.setdefault((f, o), []).append((x, y, l))
        for (f, o), pts in sorted(gruppi.items()):
            _, ids, logits = self.p.add_new_points_or_box(
                inference_state=self.state, frame_idx=f, obj_id=o,
                points=np.array([[x, y] for x, y, _ in pts], dtype=np.float32),
                labels=np.array([l for _, _, l in pts], dtype=np.int32))
            if f == self.frame_idx:
                for k, oid in enumerate(ids):
                    self.anteprima[oid] = (logits[k] > 0).cpu().numpy().squeeze()

    def maschere_frame(self, f):
        if self.anteprima:
            return self.anteprima
        if self.risultato and f in self.risultato:
            return {o: np.unpackbits(b, count=self.h * self.w).reshape(self.h, self.w).astype(bool)
                    for o, b in self.risultato[f].items()}
        return {}

    # -- eventi
    def mouse(self, ev, x, y, flags, _):
        if ev in (cv2.EVENT_LBUTTONDOWN, cv2.EVENT_RBUTTONDOWN):
            self.play = False
            label = 1 if ev == cv2.EVENT_LBUTTONDOWN else 0
            self.punti.append((self.frame_idx, self.persona, x, y, label))
            self.modificato = True
            self.ricalcola()

    def cambia_frame(self, i):
        self.frame_idx = max(0, min(self.n - 1, i))
        self.anteprima = {}
        if self.risultato is None and any(f == self.frame_idx for f, *_ in self.punti):
            self.ricalcola()

    def disegna(self, controllo):
        img = self.carica(self.frame_idx).copy()
        for oid, m in self.maschere_frame(self.frame_idx).items():
            if m.shape != img.shape[:2]:
                continue
            col = np.array(COLORI[(oid - 1) % len(COLORI)], dtype=np.uint8)
            img[m] = (img[m] * 0.45 + col * 0.55).astype(np.uint8)
            cont, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(img, cont, -1, tuple(int(c) for c in col), 2)
        for f, o, x, y, l in self.punti:
            if f != self.frame_idx:
                continue
            col = COLORI[(o - 1) % len(COLORI)]
            cv2.circle(img, (x, y), 7, col, -1)
            cv2.circle(img, (x, y), 7, (255, 255, 255) if l else (0, 0, 0), 2)
            if not l:
                cv2.line(img, (x - 5, y), (x + 5, y), (0, 0, 0), 2)
        if controllo:
            extra = ("R=RICALCOLA le correzioni" if self.modificato else "INVIO=ESPORTA")
            testo = (f"CONTROLLO | persona {self.persona} | frame {self.frame_idx + 1}/{self.n} | "
                     f"P=play A/D=frame click=correggi 1-9=persona | {extra}")
        else:
            testo = (f"Persona {self.persona} | frame {self.frame_idx + 1}/{self.n} | "
                     "sx=aggiungi dx=escludi N=nuova persona Z=annulla INVIO=avvia")
        cv2.rectangle(img, (0, 0), (img.shape[1], 32), (0, 0, 0), -1)
        cv2.putText(img, testo, (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    COLORI[(self.persona - 1) % len(COLORI)], 2)
        return img

    def avvia(self, controllo=False):
        """Ritorna 'avvia', 'ricalcola', 'esporta' oppure 'esci'."""
        win = "MaskScope - controllo" if controllo else "MaskScope - clicca le persone"
        self.modificato = False
        self.anteprima = {}
        cv2.namedWindow(win, cv2.WINDOW_NORMAL)
        try:  # porta la finestra davanti a DaVinci
            cv2.setWindowProperty(win, cv2.WND_PROP_TOPMOST, 1)
        except Exception:
            pass
        cv2.setMouseCallback(win, self.mouse)
        cv2.createTrackbar("frame", win, self.frame_idx, max(1, self.n - 1),
                           lambda v: self.cambia_frame(v))
        if not controllo:
            self.cambia_frame(self.frame_idx)

        def chiudi(esito):
            cv2.destroyWindow(win)
            cv2.waitKey(1)
            return esito

        while True:
            cv2.imshow(win, self.disegna(controllo))
            k = cv2.waitKey(30) & 0xFF
            if self.play:
                if self.frame_idx >= self.n - 1:
                    self.play = False
                else:
                    cv2.setTrackbarPos("frame", win, self.frame_idx + 1)
            if k == 255:
                continue
            if k == 27:                                  # ESC
                return chiudi("esci")
            if k in (13, 10, 32):                         # INVIO / SPAZIO
                if not any(l for *_, l in self.punti):
                    print("Clicca almeno una persona.")
                    continue
                if controllo:
                    return chiudi("ricalcola" if self.modificato else "esporta")
                return chiudi("avvia")
            if k in (ord("r"), ord("R")) and controllo and self.modificato:
                return chiudi("ricalcola")
            if k in (ord("n"), ord("N")):
                self.persona = max(o for _, o, *_ in self.punti) + 1 if self.punti else self.persona + 1
            elif ord("1") <= k <= ord("9"):
                self.persona = k - ord("0")
            elif k in (ord("z"), ord("Z")) and self.punti:
                self.punti.pop()
                self.modificato = True
                self.ricalcola()
            elif k in (ord("p"), ord("P")) and controllo:
                self.play = not self.play
                self.anteprima = {}
            elif k in (ord("a"), ord("A")):
                cv2.setTrackbarPos("frame", win, self.frame_idx - 1)
            elif k in (ord("d"), ord("D")):
                cv2.setTrackbarPos("frame", win, self.frame_idx + 1)


def traccia(predictor, state, sel, n):
    """Propaga le persone su tutta la clip. Ritorna frame -> {obj: bit compressi}."""
    sel.ricalcola()  # carica tutti i punti nello stato
    primo = min(f for f, *_ in sel.punti)
    ris = {}

    def salva(f, oids, logits):
        ris[f] = {o: np.packbits((logits[k] > 0).cpu().numpy().squeeze())
                  for k, o in enumerate(oids)}

    print("Seguo le persone (avanti)...")
    for f, oids, logits in predictor.propagate_in_video(state, start_frame_idx=primo):
        salva(f, oids, logits)
        print(f"\r  {len(ris)}/{n}", end="", flush=True)
    if primo > 0:
        print("\nSeguo le persone (indietro)...")
        for f, oids, logits in predictor.propagate_in_video(state, start_frame_idx=primo, reverse=True):
            salva(f, oids, logits)
            print(f"\r  {len(ris)}/{n}", end="", flush=True)
    print()
    return ris


# --------------------------------------------------------------------------- principale

def main():
    ap = argparse.ArgumentParser(description="Rotoscoping automatico persone per DaVinci Resolve")
    ap.add_argument("video", nargs="?")
    ap.add_argument("--inizio", type=float, help="secondo di inizio (default: inizio video)")
    ap.add_argument("--fine", type=float, help="secondo di fine (default: fine video)")
    ap.add_argument("--modello", choices=MODELLI, help="tiny=veloce ... large=massima qualita'")
    ap.add_argument("--bordi", choices=BORDI, help="precisi (default), morbidi, netti")
    ap.add_argument("--allarga", type=int, help="pixel per allargare (+) o restringere (-) la maschera")
    ap.add_argument("--senza-pulizia", action="store_true", help="non togliere macchioline e buchi")
    ap.add_argument("--separati", action="store_true", help="un matte separato per ogni persona")
    ap.add_argument("--uscita", help="cartella di uscita (default: accanto al video)")
    ap.add_argument("--scarica-modello", metavar="NOME", choices=MODELLI,
                    help="scarica solo il modello e termina (usato dall'installazione)")
    ap.add_argument("--davinci", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--app", action="store_true", help=argparse.SUPPRESS)  # icona sul desktop
    a = ap.parse_args()

    if a.scarica_modello:
        scarica_modello(a.scarica_modello)
        print("Modello pronto.")
        return
    if a.app and not a.video:
        a.video = scegli_video()
        if not a.video:
            return
    if not a.video:
        ap.error("indica il video da scontornare")

    # impostazioni: dalla finestra (da DaVinci) o dagli argomenti
    imp = carica_impostazioni()
    if a.davinci or a.app:
        imp = finestra_impostazioni(imp, intervallo=a.app)
        if imp is None:
            print("Annullato.")
            return
        if a.app:
            a.inizio, a.fine = imp.get("inizio"), imp.get("fine")
    for chiave in ("modello", "bordi", "allarga"):
        if getattr(a, chiave) is not None:
            imp[chiave] = getattr(a, chiave)
    if a.senza_pulizia:
        imp["pulizia"] = False
    if a.separati:
        imp["separati"] = True

    controlla_ffmpeg()
    video = Path(a.video).resolve()
    if not video.exists():
        sys.exit(f"File non trovato: {video}")
    w, h, fps = info_video(video)
    uscita = Path(a.uscita) if a.uscita else video.parent / f"{video.stem}_scontorno"
    uscita.mkdir(parents=True, exist_ok=True)

    device = scegli_device()
    ckpt, cfg = scarica_modello(imp["modello"])

    tmp = tempfile.mkdtemp(prefix="scontorno_")
    cartella_frame = os.path.join(tmp, "frames")
    os.makedirs(cartella_frame)
    try:
        print("Estraggo i fotogrammi...")
        esegui(["ffmpeg", "-v", "error", *args_taglio(a.inizio, a.fine), "-i", str(video),
                "-q:v", "2", "-start_number", "0", os.path.join(cartella_frame, "%05d.jpg")])
        n = len(os.listdir(cartella_frame))
        if n == 0:
            sys.exit("Nessun fotogramma estratto: controlla --inizio/--fine.")
        h, w = cv2.imread(os.path.join(cartella_frame, "00000.jpg")).shape[:2]
        print(f"{n} fotogrammi ({w}x{h}). Carico SAM 2 ({imp['modello']}) su {device}...")

        autocast = (torch.autocast("cuda", dtype=torch.bfloat16)
                    if device.type == "cuda" else torch.autocast("cpu", enabled=False))
        with torch.inference_mode(), autocast:
            predictor = build_sam2_video_predictor(cfg, ckpt, device=device)
            state = predictor.init_state(video_path=cartella_frame,
                                         offload_video_to_cpu=True,
                                         offload_state_to_cpu=(device.type != "cuda"))

            sel = Selettore(predictor, state, cartella_frame, n, h, w)
            if sel.avvia() == "esci":
                print("Annullato.")
                return
            while True:
                sel.risultato = None
                sel.risultato = traccia(predictor, state, sel, n)
                print("Controlla il risultato: correggi dove serve, poi INVIO per esportare.")
                esito = sel.avvia(controllo=True)
                if esito == "esci":
                    print("Annullato.")
                    return
                if esito == "esporta":
                    break
            ris = sel.risultato
            ids = sorted({o for _, o, *_ in sel.punti if any(o in ris[f] for f in ris)})

        # rifinitura e salvataggio dei matte
        print("Rifinisco i bordi e salvo...")
        cart_matte = os.path.join(tmp, "matte")
        os.makedirs(cart_matte)
        cart_sep = {}
        if imp["separati"] and len(ids) > 1:
            for o in ids:
                cart_sep[o] = os.path.join(tmp, f"matte_p{o}")
                os.makedirs(cart_sep[o])
        for f in range(n):
            img = sel.carica(f)
            mf = {o: np.unpackbits(b, count=h * w).reshape(h, w).astype(bool)
                  for o, b in ris.get(f, {}).items()}
            tot = np.zeros((h, w), dtype=bool)
            for o in ids:
                if o in mf:
                    tot |= mf[o]
                if o in cart_sep:
                    m = mf.get(o, np.zeros((h, w), bool))
                    cv2.imwrite(os.path.join(cart_sep[o], f"{f:05d}.png"), rifinisci(m, img, imp))
            cv2.imwrite(os.path.join(cart_matte, f"{f:05d}.png"), rifinisci(tot, img, imp))
            print(f"\r  {f + 1}/{n}", end="", flush=True)
        print()

        print("Creo i video per DaVinci...")
        nome = video.stem

        def matte_mov(cartella, dest):
            esegui(["ffmpeg", "-y", "-v", "error", "-framerate", fps, "-i",
                    os.path.join(cartella, "%05d.png"), "-c:v", "prores_ks", "-profile:v", "3",
                    "-pix_fmt", "yuv422p10le", str(dest)])

        matte_mov(cart_matte, uscita / f"{nome}_matte.mov")
        for o, c in cart_sep.items():
            matte_mov(c, uscita / f"{nome}_matte_persona{o}.mov")

        # video scontornato con canale alpha (ProRes 4444)
        esegui(["ffmpeg", "-y", "-v", "error",
                *args_taglio(a.inizio, a.fine), "-i", str(video),
                "-framerate", fps, "-i", os.path.join(cart_matte, "%05d.png"),
                "-filter_complex",
                "[1:v]format=gray[a];[0:v]format=yuv444p10le[v];"
                "[v][a]alphamerge,format=yuva444p10le[out]",
                "-map", "[out]", "-map", "0:a?", "-frames:v", str(n),
                "-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le",
                "-c:a", "pcm_s16le", str(uscita / f"{nome}_scontornato.mov")])

        # elenco dei file prodotti, letto dallo script di DaVinci
        prodotti = [uscita / f"{nome}_scontornato.mov", uscita / f"{nome}_matte.mov"]
        prodotti += [uscita / f"{nome}_matte_persona{o}.mov" for o in cart_sep]
        (uscita / "risultato.txt").write_text("\n".join(str(p) for p in prodotti), encoding="utf-8")

        print(f"\nFatto! File in: {uscita}")
        if a.app:
            avviso_finale(uscita, nome)
        print(f"  {nome}_scontornato.mov  -> persone con sfondo trasparente")
        print(f"  {nome}_matte.mov        -> matte bianco/nero (per Color o Fusion)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    if "--davinci" in sys.argv or "--app" in sys.argv:
        # lanciato da DaVinci: in caso di errore la finestra resta aperta per leggerlo
        try:
            main()
        except BaseException as e:
            if isinstance(e, SystemExit) and e.code in (0, None):
                raise
            import traceback
            print("\n*** ERRORE ***")
            print(e if isinstance(e, SystemExit) else traceback.format_exc())
            input("\nPremi INVIO per chiudere...")
            sys.exit(1)
    else:
        main()
