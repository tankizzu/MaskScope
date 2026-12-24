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


_BASE_CORRENTE = [None]
_PREDITTORI = {}


_SCHERMATA = {}   # misura finale (W, H) e ultima immagine mostrata


def lettere(n, cifre=3):
    """Numero scritto con lettere (045 -> aef): i nomi di file senza cifre finali li legge bene DaVinci."""
    return "".join(chr(ord("a") + int(c)) for c in f"{n:0{cifre}d}")


def disegna_schermata(base, perc, testo, img=None, maschera=None):
    """Immagine di avanzamento per il visore di DaVinci: il fotogramma in lavorazione con le persone
    in rosso, una barra colorata e la scritta. Nome: <base>_schermata_<perc in lettere>.jpg"""
    import cv2
    import numpy as np
    if img is not None:
        _SCHERMATA["img"], _SCHERMATA["maschera"] = img, maschera
    img, maschera = _SCHERMATA.get("img"), _SCHERMATA.get("maschera")
    W, H = _SCHERMATA.get("misura", (None, None))
    if img is None or not W:
        return
    v = cv2.resize(img, (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32) * 0.55
    if maschera is not None:
        m = cv2.resize(maschera.astype(np.uint8), (W, H), interpolation=cv2.INTER_NEAREST).astype(bool)
        v[m] = v[m] * 0.5 / 0.55 + np.array([40, 40, 255], np.float32) * 0.5
    v = v.clip(0, 255).astype(np.uint8)
    # barra: sfondo grigio, riempimento dal blu al verde, su una fascia scura con le scritte
    corto = min(W, H)
    bh, margine = max(16, corto // 18), max(12, corto // 16)
    y1, y2 = H - margine - bh, H - margine
    x1, x2 = margine, W - margine
    fascia_y = max(0, y1 - int(bh * 3.6))
    v[fascia_y:] = (v[fascia_y:].astype(np.float32) * 0.35).astype(np.uint8)
    cv2.rectangle(v, (x1, y1), (x2, y2), (70, 70, 70), -1)
    xf = x1 + int((x2 - x1) * max(0, min(100, perc)) / 100)
    colore = (int(255 * (1 - perc / 100)), int(200 * perc / 100 + 55), 40)
    cv2.rectangle(v, (x1, y1), (xf, y2), colore, -1)
    cv2.rectangle(v, (x1, y1), (x2, y2), (255, 255, 255), max(1, bh // 8))
    scala = max(0.6, corto / 420)
    cv2.putText(v, f"MaskScope  {perc}%", (x1, y1 - int(bh * 1.9)), cv2.FONT_HERSHEY_SIMPLEX, scala,
                (255, 255, 255), max(2, int(scala * 2.2)), cv2.LINE_AA)
    cv2.putText(v, testo, (x1, y1 - int(bh * 0.5)), cv2.FONT_HERSHEY_SIMPLEX, scala * 0.6,
                (225, 225, 225), max(1, int(scala * 1.4)), cv2.LINE_AA)
    nome = f"{base}_schermata_{lettere(perc)}.jpg"
    tmp = f"{base}_schermata_tmp.jpg"
    cv2.imwrite(tmp, v, [cv2.IMWRITE_JPEG_QUALITY, 85])
    os.replace(tmp, nome)
    vecchia = _SCHERMATA.get("file")
    if vecchia and vecchia != nome:
        try:
            os.remove(vecchia)
        except OSError:
            pass
    _SCHERMATA["file"] = nome


def progresso(perc, testo, img=None, maschera=None):
    """Avanzamento per DaVinci: <base>_progresso.txt = 'percentuale|testo|ora' (+ schermata)."""
    base = _BASE_CORRENTE[0]
    print(f"[{perc:3d}%] {testo}", flush=True)
    if not base:
        return
    try:
        disegna_schermata(base, perc, testo, img, maschera)
    except Exception as e:
        print("Schermata non disegnata:", e)
    import time
    try:
        tmp = base + "_progresso.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(f"{int(perc)}|{testo}|{int(time.time())}")
        os.replace(tmp, base + "_progresso.txt")
    except OSError:
        pass


def prendi_predittore(s, cfg, ckpt, device):
    """Il modello si carica una volta sola e resta in memoria (servizio)."""
    chiave = (cfg, ckpt, str(device))
    if chiave not in _PREDITTORI:
        _PREDITTORI.clear()           # un modello alla volta, per non riempire la memoria
        _PREDITTORI[chiave] = s.build_sam2_video_predictor(cfg, ckpt, device=device)
    return _PREDITTORI[chiave]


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
    """Selezione della persona sul fotogramma chiave, in tre passi:
    1. tra le 3 proposte di SAM 2 la piu' grande che contiene i mirini positivi e nessun negativo;
    2. con piu' mirini, una seconda passata che parte dalla prima selezione (piu' precisa);
    3. ogni mirino positivo rimasto fuori (dita, capelli...) aggiunge il suo pezzo."""
    import numpy as np
    pos = [(x, y) for (x, y), l in zip(punti_np, etichette) if l == 1]
    neg = [(x, y) for (x, y), l in zip(punti_np, etichette) if l == 0]

    def dentro(m, x, y):
        return bool(m[min(h - 1, max(0, int(y))), min(w - 1, max(0, int(x)))])

    def proposte(pc, pl, mask_input=None, multi=True):
        kw = dict(point_coords=pc, point_labels=pl, multimask_output=multi)
        if mask_input is not None:
            kw["mask_input"] = mask_input
        masks, scores, logits = ip.predict(**kw)
        masks = np.asarray(masks) > 0
        if masks.ndim == 2:
            masks = masks[None]
        return masks, np.atleast_1d(np.asarray(scores)), logits

    def migliore(masks, scores, richiesti):
        buone = []
        for k, m in enumerate(masks):
            if not all(dentro(m, x, y) for x, y in richiesti) or any(dentro(m, x, y) for x, y in neg):
                continue
            area = m.mean()
            if area <= 0.6:
                buone.append((area, float(scores[k]), k))
        return max(buone)[2] if buone else None

    masks, scores, logits = proposte(punti_np, etichette)
    k = migliore(masks, scores, pos)
    if k is None:   # nessuna proposta contiene tutti i mirini: prendo quella che ne contiene di piu'
        k = max(range(len(masks)), key=lambda q: (sum(dentro(masks[q], x, y) for x, y in pos), float(scores[q])))
    scelta = masks[k].copy()

    # 2. seconda passata guidata dalla prima selezione
    if len(pos) > 1 and logits is not None:
        try:
            m2, s2, _ = proposte(punti_np, etichette, mask_input=np.asarray(logits)[k][None], multi=False)
            m2 = m2[0]
            if (sum(dentro(m2, x, y) for x, y in pos) >= sum(dentro(scelta, x, y) for x, y in pos)
                    and not any(dentro(m2, x, y) for x, y in neg) and 0 < m2.mean() <= 0.6):
                scelta = m2
        except Exception as e:
            print("  seconda passata non riuscita:", e)

    # 3. pezzi mancanti: ogni mirino positivo fuori dalla selezione aggiunge la sua parte
    for x, y in pos:
        if dentro(scelta, x, y):
            continue
        pc = np.array([[x, y]] + [list(q) for q in neg], dtype=np.float32)
        pl = np.array([1] + [0] * len(neg), dtype=np.int32)
        mm, sc, _ = proposte(pc, pl)
        q = migliore(mm, sc, [(x, y)])
        if q is not None and mm[q].mean() < 0.15:
            scelta = scelta | mm[q]
            print(f"  aggiunto il pezzo sotto il mirino ({int(x)}, {int(y)}): {mm[q].mean() * 100:.2f}% del fotogramma")
    print(f"  selezione scelta: area {scelta.mean() * 100:.1f}% del fotogramma, "
          f"mirini dentro {sum(dentro(scelta, x, y) for x, y in pos)}/{len(pos)}")
    return scelta


def leggi_guida(percorso, h, w):
    """Maschera disegnata in DaVinci (Polygon, B-Spline, Paint...) salvata dal nodo come PPM:
    rosso = canale alfa, verde = luminosita'. Restituisce una maschera booleana h x w o None."""
    import cv2
    import numpy as np
    if not percorso or not os.path.exists(percorso):
        return None
    img = cv2.imread(percorso, cv2.IMREAD_COLOR)
    if img is None:
        return None
    img = cv2.resize(img, (w, h), interpolation=cv2.INTER_LINEAR)
    alfa, luce = img[..., 2], img[..., 1]
    canale = alfa if (alfa.min() < 128 <= alfa.max()) else luce
    m = canale >= 128
    if m.mean() < 0.0005 or m.mean() > 0.97:     # vuota o tutta piena: non e' un disegno
        return None
    return m


def maschere_da_guida(ip, guida, negativi, modo, h, w):
    """Una maschera per ogni zona disegnata. Con modo 'ia' l'intelligenza artificiale aggancia
    il disegno (anche approssimativo) ai bordi veri; con 'esatta' resta come disegnato."""
    import cv2
    import numpy as np
    n, etichette, stat, _ = cv2.connectedComponentsWithStats(guida.astype(np.uint8), connectivity=8)
    risultato = []
    for k in range(1, n):
        if stat[k, cv2.CC_STAT_AREA] < 0.002 * h * w:
            continue                                   # puntini dimenticati
        zona = etichette == k
        if modo == "esatta" or ip is None:
            risultato.append(zona)
            continue
        x, y, bw, bh = stat[k, :4]
        box = np.array([x, y, x + bw, y + bh], dtype=np.float32)
        # punti dentro la zona: il piu' interno e altri due ben dentro
        dist = cv2.distanceTransform(zona.astype(np.uint8), cv2.DIST_L2, 5)
        pts = []
        d = dist.copy()
        for _ in range(3):
            yy, xx = np.unravel_index(np.argmax(d), d.shape)
            if d[yy, xx] <= 2:
                break
            pts.append((xx, yy))
            cv2.circle(d, (int(xx), int(yy)), int(max(10, dist[yy, xx])), 0, -1)
        coord = [[px, py] for px, py in pts] + [[px, py] for px, py in negativi]
        lab = [1] * len(pts) + [0] * len(negativi)
        try:
            masks, scores, _ = ip.predict(point_coords=np.array(coord, np.float32) if coord else None,
                                          point_labels=np.array(lab, np.int32) if coord else None,
                                          box=box, multimask_output=True)
            masks = np.asarray(masks) > 0
            if masks.ndim == 2:
                masks = masks[None]
            iou = [float((m & zona).sum()) / max(1.0, float((m | zona).sum())) for m in masks]
            migliore = int(np.argmax(iou))
            if iou[migliore] >= 0.4:
                print(f"  zona disegnata {k}: rifinita dall'IA (somiglianza {iou[migliore]:.2f})")
                risultato.append(masks[migliore])
            else:
                print(f"  zona disegnata {k}: l'IA non ci somiglia ({iou[migliore]:.2f}), uso il disegno")
                risultato.append(zona)
        except Exception as e:
            print(f"  zona disegnata {k}: rifinitura non riuscita ({e}), uso il disegno")
            risultato.append(zona)
    return risultato


def main(percorso_lavoro):
    base = base_lavoro(percorso_lavoro)
    _BASE_CORRENTE[0] = base
    _SCHERMATA.clear()
    progresso(1, "Avvio")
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
    progresso(3, "Preparo i fotogrammi")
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
    _SCHERMATA["misura"] = (int(job.get("larghezza") or w), int(job.get("altezza") or h))
    rilev = int(job.get("rilevamento", 1))
    soglia = {0: 0.0, 1: -1.0, 2: -2.5}.get(rilev, -1.0)
    print(f"Rilevamento: {['stretto', 'generoso', 'molto generoso'][max(0, min(2, rilev))]} (soglia {soglia})")
    imp = {"bordi": job.get("bordi", "precisi"), "allarga": int(job.get("allarga", 0)),
           "pulizia": bool(job.get("pulizia", True))}

    punti = {}
    for p in job["punti"]:
        px, py = float(p["x"]) * w, (1.0 - float(p["y"])) * h   # Fusion: origine in basso a sinistra
        punti.setdefault(int(p["persona"]), []).append((px, py, int(p["label"])))
    guida = leggi_guida(job.get("guida", ""), h, w)
    if guida is not None:
        print(f"Maschera disegnata ricevuta ({guida.mean() * 100:.1f}% del fotogramma)")
        # i mirini che cadono dentro il disegno non servono: il disegno comanda
        for o in list(punti):
            pos = [(x, y) for x, y, l in punti[o] if l == 1]
            if pos and all(guida[min(h - 1, int(y)), min(w - 1, int(x))] for x, y in pos):
                del punti[o]
    elif not any(l == 1 for pts in punti.values() for *_, l in pts):
        raise SystemExit("Nessuna persona attiva: spunta almeno 'Persona 1' e mettila sopra una persona, "
                         "oppure collega una maschera disegnata.")

    device = s.scegli_device()
    ckpt, cfg = s.scarica_modello(job.get("modello", "small"))
    print(f"{n} fotogrammi {w}x{h}, fotogramma chiave {chiave + 1}. Carico SAM 2 su {device}...")
    gia_caricato = any(k[0] == cfg and k[1] == ckpt for k in _PREDITTORI)
    progresso(6, "Leggo i fotogrammi" if gia_caricato else "Carico l'intelligenza artificiale (solo la prima volta)")

    autocast = (torch.autocast("cuda", dtype=torch.bfloat16)
                if device.type == "cuda" else torch.autocast("cpu", enabled=False))
    maschere = {}
    with torch.inference_mode(), autocast:
        predictor = prendi_predittore(s, cfg, ckpt, device)
        progresso(10, "Leggo i fotogrammi", cv2.imread(os.path.join(cartella, nomi[chiave])))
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
        if guida is not None:
            negativi = [(x, y) for pts in punti.values() for x, y, l in pts if l == 0]
            zone = maschere_da_guida(ip, guida, negativi, job.get("guida_modo", "ia"), h, w)
            for k, m in enumerate(zone):
                predictor.add_new_mask(inference_state=state, frame_idx=chiave, obj_id=100 + k, mask=m)
            punti = {o: p for o, p in punti.items() if any(l == 1 for *_, l in p)}
            if not zone and not punti:
                raise SystemExit("La maschera disegnata e' troppo piccola: disegna attorno a tutta la persona.")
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
            # soglia piu' bassa = l'IA tiene anche le parti di cui e' meno sicura (mani mosse, dita)
            m = (logits > soglia).any(dim=0).cpu().numpy().squeeze()   # unione di tutte le persone
            maschere[f] = np.packbits(m)

        def avanza(f):
            if 0 <= f < n and (len(maschere) % 5 == 0 or len(maschere) == n):
                fot = cv2.imread(os.path.join(cartella, nomi[f]))
                mk = np.unpackbits(maschere[f], count=h * w).reshape(h, w)
                progresso(15 + int(60 * len(maschere) / max(1, n)), f"Seguo le persone: {len(maschere)}/{n}", fot, mk)

        progresso(15, "Seguo le persone")
        for f, _, logits in predictor.propagate_in_video(state, start_frame_idx=chiave):
            salva(f, logits)
            avanza(f)
        if chiave > 0:
            for f, _, logits in predictor.propagate_in_video(state, start_frame_idx=chiave, reverse=True):
                salva(f, logits)
                avanza(f)
        del state
        if device.type == "cuda":
            torch.cuda.empty_cache()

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

    # pezzi che spariscono per un fotogramma (mano mossa, sfocatura): se ci sono nel fotogramma
    # prima e in quello dopo, e sono attaccati alla persona, li rimetto
    if rilev >= 1 and n >= 3:
        r = max(3, int(0.02 * max(h, w)))
        k_vic = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1,) * 2)
        apri = lambda f: (np.unpackbits(maschere[f], count=h * w).reshape(h, w).astype(bool)
                          if f in maschere else None)
        recuperati = 0
        prima, cur = apri(0), apri(1)            # tre fotogrammi alla volta: poca memoria
        for f in range(1, n - 1):
            dopo = apri(f + 1)
            if prima is not None and cur is not None and dopo is not None and cur.any():
                vicino = cv2.dilate(cur.astype(np.uint8), k_vic).astype(bool)
                # pezzi presenti prima e dopo ma non ora: rimetto quelli interi che toccano la persona
                cand = (prima & dopo & ~cur).astype(np.uint8)
                nc, lab = cv2.connectedComponents(cand, connectivity=8)
                tocca = np.unique(lab[vicino & (cand > 0)])
                manca = np.isin(lab, tocca[tocca > 0])
                if manca.sum() > 0.0002 * h * w:
                    maschere[f] = np.packbits(cur | manca)
                    recuperati += 1
            prima, cur = cur, dopo               # il confronto usa sempre le maschere originali
        if recuperati:
            print(f"Pezzi recuperati dai fotogrammi vicini in {recuperati} fotogrammi")

    progresso(76, "Rifinisco i bordi")
    vuota = np.zeros(h * w, np.uint8)
    for i, nome in enumerate(nomi):
        img = cv2.imread(os.path.join(cartella, nome))
        m = np.unpackbits(maschere[i], count=h * w) if i in maschere else vuota
        alpha = s.rifinisci(m.reshape(h, w).astype(bool), img, imp)
        if (W, H) != (w, h):
            alpha = cv2.resize(alpha, (W, H), interpolation=cv2.INTER_LINEAR)
        cv2.imwrite(os.path.join(uscita, nome_maschera(int(os.path.splitext(nome)[0]))), alpha)
        if (i + 1) % 5 == 0 or i + 1 == n:
            mk = alpha if alpha.shape[:2] == (h, w) else cv2.resize(alpha, (w, h))
            progresso(76 + int(22 * (i + 1) / n), f"Rifinisco i bordi: {i + 1}/{n}", img, mk > 127)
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
    progresso(100, "Fatto")
    # i fotogrammi non servono piu': restano solo le maschere (il risultato)
    cancella_lavoro(base, tieni_maschere=True)
    try:
        pulisci_vecchi(base, job.get("vecchio", ""))
    except Exception as e:
        print("Pulizia dei vecchi lavori non riuscita:", e)
    print("[COMPLETE] Fatto! Torna in DaVinci.")


def esegui_lavoro(percorso_lavoro):
    """Esegue un lavoro; in caso di errore scrive <base>_errore.txt (DaVinci lo mostra nello Stato)."""
    try:
        main(percorso_lavoro)
        return True
    except BaseException as e:
        if isinstance(e, KeyboardInterrupt):
            raise
        msg = str(e) if isinstance(e, SystemExit) else traceback.format_exc()
        print("\n*** ERRORE ***")
        print(msg, flush=True)
        try:
            with open(base_lavoro(percorso_lavoro) + "_errore.txt", "w", encoding="utf-8") as f:
                f.write(msg.strip().splitlines()[-1] if msg.strip() else "errore sconosciuto")
        except Exception:
            pass
        return False
    finally:
        _BASE_CORRENTE[0] = None


def servizio(minuti_attesa=30):
    """Resta acceso senza finestre, con il modello gia' caricato: DaVinci mette i lavori in coda
    (file coda_*.txt con il percorso del lavoro) e il servizio li esegue uno alla volta."""
    import glob, threading, time
    cartella = os.path.dirname(os.path.abspath(__file__))
    vivo = os.path.join(cartella, "servizio_vivo.txt")
    try:   # gia' acceso un altro servizio?
        if time.time() - float(open(vivo).read().split()[0]) < 6:
            return
    except Exception:
        pass
    # pythonw non ha una console: l'uscita va in un file
    try:
        sys.stdout = sys.stderr = open(os.path.join(cartella, "motore_log.txt"), "w", encoding="utf-8", buffering=1)
    except OSError:
        pass
    acceso = [True]

    def battito():
        while acceso[0]:
            try:
                with open(vivo, "w") as f:
                    f.write(f"{int(time.time())} {os.getpid()}")
            except OSError:
                pass
            time.sleep(2)
    threading.Thread(target=battito, daemon=True).start()
    print("Servizio MaskScope acceso", flush=True)
    ultimo = time.time()
    attivita = [time.time()]

    def guide_social():
        """SocialOverlay: le guide si preparano a parte, anche mentre un calcolo e' in corso."""
        while acceso[0]:
            lavori = sorted(glob.glob(os.path.join(glob.escape(cartella), "sociale_*.json")), key=os.path.getmtime)
            if not lavori:
                time.sleep(0.2)
                continue
            preso = lavori[0] + ".preso"
            try:
                os.replace(lavori[0], preso)
            except OSError:
                continue
            try:
                sys.path.insert(0, cartella)
                import socialoverlay
                socialoverlay.esegui(preso)
                print(f"Guida social pronta: {os.path.basename(lavori[0])}", flush=True)
            except Exception as e:
                print(f"Guida social non riuscita: {e}", flush=True)
            attivita[0] = time.time()
    threading.Thread(target=guide_social, daemon=True).start()
    try:
        while time.time() - max(ultimo, attivita[0]) < minuti_attesa * 60:
            lavori = sorted(glob.glob(os.path.join(glob.escape(cartella), "coda_*.txt")), key=os.path.getmtime)
            if not lavori:
                time.sleep(0.3)
                continue
            preso = lavori[0] + ".preso"
            try:
                os.replace(lavori[0], preso)    # se un altro servizio l'ha gia' preso, salto
            except OSError:
                continue
            try:
                percorso = open(preso, encoding="utf-8").read().strip()
            finally:
                try:
                    os.remove(preso)
                except OSError:
                    pass
            if percorso and os.path.exists(percorso):
                print(f"Lavoro: {percorso}", flush=True)
                esegui_lavoro(percorso)
            ultimo = time.time()
    finally:
        acceso[0] = False
        try:
            os.remove(vivo)
        except OSError:
            pass


if __name__ == "__main__":
    if "--servizio" in sys.argv:
        servizio()
        sys.exit(0)
    silenzioso = "--silenzioso" in sys.argv   # lanciato senza finestra: non aspettare
    if not esegui_lavoro(sys.argv[1]):
        if not silenzioso:
            import time
            print("\nL'errore compare anche in DaVinci. Questa finestra si chiude tra 20 secondi.")
            time.sleep(20)
        sys.exit(1)
