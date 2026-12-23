#!/usr/bin/env python3
"""
Motore del nodo Fusion "MaskScope" (MaskScope.fuse).
Il nodo salva i fotogrammi della clip e un file lavoro.json, poi lancia questo script,
che segue le persone con SAM 2 e scrive una maschera per fotogramma (m_00000.png, ...).

lavoro.json:
  {"cartella": ".../frames", "uscita": "...", "chiave": 12,
   "punti": [{"persona": 1, "x": 0.4, "y": 0.6, "label": 1}, ...],   # x,y normalizzati Fusion (y in alto)
   "modello": "small", "bordi": "precisi", "allarga": 0, "pulizia": true}
"""

import json
import os
import shutil
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def riempi_buchi(cartella, totale):
    """Se DaVinci ha saltato qualche fotogramma, lo sostituisce con il piu' vicino disponibile."""
    presenti = sorted(int(os.path.splitext(p)[0]) for p in os.listdir(cartella) if p.lower().endswith(".jpg"))
    if not presenti or not totale:
        return 0
    mancanti = [i for i in range(totale) if i not in set(presenti)]
    for i in mancanti:
        vicino = min(presenti, key=lambda k: abs(k - i))
        shutil.copyfile(os.path.join(cartella, f"{vicino:05d}.jpg"), os.path.join(cartella, f"{i:05d}.jpg"))
    return len(mancanti)


def base_lavoro(percorso_lavoro):
    """.../MaskScope_<id>_lavoro.json -> .../MaskScope_<id> (DaVinci usa file piatti con questo prefisso)."""
    if percorso_lavoro.endswith("_lavoro.json"):
        return percorso_lavoro[:-len("_lavoro.json")]
    return os.path.join(os.path.dirname(percorso_lavoro), "")


def raccogli_fotogrammi(prefisso, cartella, totale, inizio=0):
    """Sposta i fotogrammi salvati da DaVinci (<prefisso><tempo>.jpg/.png/.tif) in una cartella
    tutta loro, numerati 00000.jpg, 00001.jpg, ... come vuole SAM 2."""
    import cv2
    os.makedirs(cartella, exist_ok=True)
    spostati = 0
    for k in range(totale):
        dest = os.path.join(cartella, f"{k:05d}.jpg")
        for est in (".jpg", ".png", ".tif", ".ppm"):
            sorgente = f"{prefisso}{inizio + k}{est}"
            if not os.path.exists(sorgente):
                continue
            if est == ".jpg":
                shutil.move(sorgente, dest)
            else:   # convertito in JPEG
                img = cv2.imread(sorgente, cv2.IMREAD_COLOR)
                if img is None:
                    continue
                cv2.imwrite(dest, img, [cv2.IMWRITE_JPEG_QUALITY, 95])
                os.remove(sorgente)
            spostati += 1
            break
    # tutti i fotogrammi devono avere la stessa misura (il salvataggio interno li rimpicciolisce)
    nomi = sorted(f for f in os.listdir(cartella) if f.endswith(".jpg"))
    misure = {}
    for f in nomi:
        img = cv2.imread(os.path.join(cartella, f))
        if img is not None:
            misure.setdefault(img.shape[:2], []).append(f)
    if len(misure) > 1:
        h, w = min(misure)          # la misura piu' piccola
        for (hh, ww), fs in misure.items():
            if (hh, ww) != (h, w):
                for f in fs:
                    pth = os.path.join(cartella, f)
                    cv2.imwrite(pth, cv2.resize(cv2.imread(pth), (w, h), interpolation=cv2.INTER_AREA),
                                [cv2.IMWRITE_JPEG_QUALITY, 95])
    return spostati


def nome_maschera(k):
    """Nome della maschera del fotogramma k SENZA cifre (00012 -> m_aaabc.png): se il nome finisce
    con un numero, DaVinci lo prende per una sequenza di immagini e carica sempre la prima."""
    return "m_" + "".join(chr(ord("a") + int(c)) for c in f"{k:05d}") + ".png"


def cancella_lavoro(base, tieni_maschere=False):
    """Cancella i file di un lavoro (MaskScope_<id>...). Con tieni_maschere lascia
    le maschere finite e i file di stato che servono al nodo."""
    import glob
    if not base or "MaskScope_" not in os.path.basename(base):
        return
    for p in glob.glob(glob.escape(base) + "*"):
        nome = p[len(base):]
        if tieni_maschere and (nome == "_matte" or nome.endswith(".txt") or nome.endswith(".json")):
            continue
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except OSError:
            pass


def pulisci_vecchi(base, vecchio, giorni=30):
    """Libera il disco: il calcolo precedente dello stesso nodo e i lavori di oltre 30 giorni."""
    import glob, time
    if vecchio and os.path.abspath(vecchio) != os.path.abspath(base):
        cancella_lavoro(vecchio)
    limite = time.time() - giorni * 86400
    tmp = os.path.dirname(base)
    mio = os.path.basename(base)
    vecchi = set()
    for p in glob.glob(os.path.join(glob.escape(tmp), "MaskScope_*")):
        nome = os.path.basename(p)
        radice = nome[:len("MaskScope_") + 20]          # MaskScope_AAAAMMGG_HHMMSS_NNNN
        if radice != mio[:len(radice)]:
            try:
                if os.path.getmtime(p) < limite:
                    vecchi.add(os.path.join(tmp, radice))
            except OSError:
                pass
    for v in vecchi:
        cancella_lavoro(v)


def scegli_maschera(ip, punti_np, etichette, h, w):
    """Tra le 3 proposte di SAM 2 sceglie la piu' grande che contiene tutti i mirini positivi
    e nessuno negativo, scartando quelle che prendono quasi tutto il fotogramma."""
    import numpy as np
    masks, scores, _ = ip.predict(point_coords=punti_np, point_labels=etichette, multimask_output=True)
    masks = np.asarray(masks) > 0
    if masks.ndim == 2:
        masks = masks[None]
    buone = []
    for k, m in enumerate(masks):
        def dentro(x, y):
            return m[min(h - 1, max(0, int(y))), min(w - 1, max(0, int(x)))]
        if not all(dentro(x, y) for (x, y), l in zip(punti_np, etichette) if l == 1):
            continue
        if any(dentro(x, y) for (x, y), l in zip(punti_np, etichette) if l == 0):
            continue
        area = m.mean()
        if area > 0.6:
            continue
        buone.append((area, float(scores[k]), k))
    if not buone:
        k = int(np.argmax(scores))
    else:
        k = max(buone)[2]
    print(f"  selezione scelta: {k + 1} di {len(masks)}, area {masks[k].mean() * 100:.1f}% del fotogramma")
    return masks[k]


def main(percorso_lavoro):
    base = base_lavoro(percorso_lavoro)
    # segnale per DaVinci: il motore e' partito
    with open(base + "_avviato.txt", "w") as f:
        f.write("1")
    with open(percorso_lavoro, encoding="utf-8") as f:
        job = json.load(f)

    import cv2
    import numpy as np
    import maskscope as s   # rifinitura bordi, modelli, scelta GPU
    import torch

    cartella, uscita = job["cartella"], job["uscita"]
    os.makedirs(uscita, exist_ok=True)
    if job.get("prefisso"):
        ricevuti = raccogli_fotogrammi(job["prefisso"], cartella, int(job.get("totale", 0)), int(job.get("inizio", 0)))
        print(f"Fotogrammi ricevuti da DaVinci: {ricevuti}")
    riempiti = riempi_buchi(cartella, int(job.get("totale", 0)))
    if riempiti:
        print(f"{riempiti} fotogrammi mancanti sostituiti con quelli vicini.")
    nomi = sorted((p for p in os.listdir(cartella) if p.lower().endswith(".jpg")),
                  key=lambda p: int(os.path.splitext(p)[0]))
    n = len(nomi)
    if n == 0:
        raise SystemExit("Nessun fotogramma ricevuto da DaVinci.")
    chiave = max(0, min(n - 1, int(job["chiave"])))
    h, w = cv2.imread(os.path.join(cartella, nomi[0])).shape[:2]
    imp = {"bordi": job.get("bordi", "precisi"), "allarga": int(job.get("allarga", 0)),
           "pulizia": bool(job.get("pulizia", True))}

    punti = {}
    for p in job["punti"]:
        px, py = float(p["x"]) * w, (1.0 - float(p["y"])) * h   # Fusion: origine in basso a sinistra
        punti.setdefault(int(p["persona"]), []).append((px, py, int(p["label"])))
    if not any(l == 1 for pts in punti.values() for *_, l in pts):
        raise SystemExit("Nessuna persona attiva: spunta almeno 'Persona 1' e mettila sopra una persona.")

    device = s.scegli_device()
    ckpt, cfg = s.scarica_modello(job.get("modello", "small"))
    print(f"{n} fotogrammi {w}x{h}, fotogramma chiave {chiave + 1}. Carico SAM 2 su {device}...")

    autocast = (torch.autocast("cuda", dtype=torch.bfloat16)
                if device.type == "cuda" else torch.autocast("cpu", enabled=False))
    maschere = {}
    with torch.inference_mode(), autocast:
        predictor = s.build_sam2_video_predictor(cfg, ckpt, device=device)
        state = predictor.init_state(video_path=cartella, offload_video_to_cpu=True,
                                     offload_state_to_cpu=(device.type != "cuda"))
        # con un mirino SAM 2 propone 3 selezioni (un pezzo, una parte, la persona intera):
        # tengo la piu' grande che contiene i mirini, cosi' prende tutta la persona
        immagine_chiave = None
        try:
            from sam2.sam2_image_predictor import SAM2ImagePredictor
            ip = SAM2ImagePredictor(predictor)
            immagine_chiave = cv2.cvtColor(cv2.imread(os.path.join(cartella, nomi[chiave])), cv2.COLOR_BGR2RGB)
            ip.set_image(immagine_chiave)
        except Exception as e:
            print("Selezione intera non disponibile, uso solo i mirini:", e)
            ip = None
        for obj, pts in sorted(punti.items()):
            punti_np = np.array([[x, y] for x, y, _ in pts], dtype=np.float32)
            etichette = np.array([l for *_, l in pts], dtype=np.int32)
            scelta = None
            if ip is not None and (etichette == 1).any():
                try:
                    scelta = scegli_maschera(ip, punti_np, etichette, h, w)
                except Exception as e:
                    print(f"Persona {obj}: selezione intera non riuscita ({e}), uso il mirino")
            if scelta is not None:
                predictor.add_new_mask(inference_state=state, frame_idx=chiave, obj_id=obj, mask=scelta)
            else:
                predictor.add_new_points_or_box(
                    inference_state=state, frame_idx=chiave, obj_id=obj,
                    points=punti_np, labels=etichette)

        def salva(f, logits):
            m = (logits > 0).any(dim=0).cpu().numpy().squeeze()   # unione di tutte le persone
            maschere[f] = np.packbits(m)

        print("Seguo le persone (avanti)...")
        for f, _, logits in predictor.propagate_in_video(state, start_frame_idx=chiave):
            salva(f, logits)
            print(f"\r  {len(maschere)}/{n}", end="", flush=True)
        if chiave > 0:
            print("\nSeguo le persone (indietro)...")
            for f, _, logits in predictor.propagate_in_video(state, start_frame_idx=chiave, reverse=True):
                salva(f, logits)
                print(f"\r  {len(maschere)}/{n}", end="", flush=True)
        print()

    # misura vera del video (i fotogrammi possono essere stati rimpiccioliti)
    W, H = int(job.get("larghezza") or w), int(job.get("altezza") or h)
    print(f"Punti (pixel): {[(o, [(round(x), round(y), l) for x, y, l in p]) for o, p in punti.items()]}")
    if (W, H) != (w, h):
        print(f"Maschere ingrandite da {w}x{h} a {W}x{H}")

    # immagine di controllo: fotogramma chiave, maschera in rosso, mirini
    try:
        img = cv2.imread(os.path.join(cartella, nomi[chiave]))
        if chiave in maschere:
            mk = np.unpackbits(maschere[chiave], count=h * w).reshape(h, w).astype(bool)
            img[mk] = (0.5 * img[mk] + 0.5 * np.array([0, 0, 255])).astype(np.uint8)
        for o, pts in punti.items():
            for x, y, l in pts:
                c = (0, 255, 0) if l == 1 else (255, 0, 0)
                cv2.drawMarker(img, (int(x), int(y)), c, cv2.MARKER_CROSS, max(20, w // 30), 3)
        cv2.imwrite(os.path.join(os.path.dirname(os.path.abspath(__file__)), "controllo.jpg"), img)
    except Exception as e:
        print("Immagine di controllo non creata:", e)

    print("Rifinisco i bordi...")
    vuota = np.zeros(h * w, np.uint8)
    for i, nome in enumerate(nomi):
        img = cv2.imread(os.path.join(cartella, nome))
        m = np.unpackbits(maschere[i], count=h * w) if i in maschere else vuota
        alpha = s.rifinisci(m.reshape(h, w).astype(bool), img, imp)
        if (W, H) != (w, h):
            alpha = cv2.resize(alpha, (W, H), interpolation=cv2.INTER_LINEAR)
        cv2.imwrite(os.path.join(uscita, nome_maschera(int(os.path.splitext(nome)[0]))), alpha)
        print(f"\r  {i + 1}/{n}", end="", flush=True)
    print()
    if job.get("anteprima"):
        # fase 1: immagine di prova, persona colorata di rosso con il contorno e i mirini
        img = cv2.imread(os.path.join(cartella, nomi[chiave]))
        if (W, H) != (w, h):
            img = cv2.resize(img, (W, H), interpolation=cv2.INTER_LINEAR)
        a = cv2.imread(os.path.join(uscita, nome_maschera(int(os.path.splitext(nomi[chiave])[0]))), 0)
        a = a.astype(np.float32)[..., None] / 255.0
        rosso = np.array([40, 40, 255], np.float32)
        prova = (img.astype(np.float32) * (1 - 0.55 * a) + rosso * 0.55 * a).clip(0, 255).astype(np.uint8)
        contorni, _ = cv2.findContours((a[..., 0] > 0.5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(prova, contorni, -1, (0, 255, 255), max(2, W // 640))
        sx, sy = W / w, H / h
        for o, pts in punti.items():
            for x, y, l in pts:
                cv2.drawMarker(prova, (int(x * sx), int(y * sy)), (0, 255, 0) if l == 1 else (255, 0, 0),
                               cv2.MARKER_CROSS, max(24, W // 25), max(2, W // 480))
        cv2.imwrite(os.path.join(uscita, "prova.png"), prova)
        if not contorni:
            print("ATTENZIONE: nessuna persona trovata sotto i mirini.")
    try:
        with open(os.path.join(uscita, "riepilogo.txt"), "w", encoding="utf-8") as f:
            f.write(f"{n} fotogrammi, {riempiti} mancanti copiati dai vicini")
    except Exception:
        pass
    with open(os.path.join(uscita, "fatto.txt"), "w") as f:
        f.write(str(n))
    # i fotogrammi non servono piu': restano solo le maschere (il risultato)
    cancella_lavoro(base, tieni_maschere=True)
    try:
        pulisci_vecchi(base, job.get("vecchio", ""))
    except Exception as e:
        print("Pulizia dei vecchi lavori non riuscita:", e)
    print("[COMPLETE] Fatto! Torna in DaVinci.")


if __name__ == "__main__":
    silenzioso = "--silenzioso" in sys.argv   # lanciato senza finestra: non aspettare INVIO
    try:
        main(sys.argv[1])
    except BaseException as e:
        msg = str(e) if isinstance(e, SystemExit) else traceback.format_exc()
        print("\n*** ERRORE ***")
        print(msg)
        try:   # DaVinci mostra questo testo nel riquadro Stato
            with open(base_lavoro(sys.argv[1]) + "_errore.txt", "w", encoding="utf-8") as f:
                f.write(msg.strip().splitlines()[-1] if msg.strip() else "errore sconosciuto")
        except Exception:
            pass
        if not silenzioso:
            # niente attesa di INVIO: DaVinci resta bloccato finche' questa finestra e' aperta.
            # L'errore compare comunque nel riquadro Stato del nodo.
            import time
            print("\nL'errore compare anche in DaVinci. Questa finestra si chiude tra 20 secondi.")
            time.sleep(20)
        sys.exit(1)
