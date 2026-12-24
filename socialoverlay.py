"""SocialOverlay: disegna le guide dei social (zona sicura, pulsanti, scritte, griglia)
come due PNG della misura esatta del video: <base>_colore.png (colore premoltiplicato)
e <base>_alfa.png (trasparenza). Il nodo SocialOverlay in DaVinci li sovrappone al video.

Le interfacce sono disegnate in modo generico (cerchi, icone semplici, scritte di esempio),
senza loghi: servono solo a vedere dove finiranno pulsanti e testi.

Lavoro (JSON):
  {"tipo": "social", "larghezza": 1080, "altezza": 1920, "piattaforma": "tiktok",
   "interfaccia": true, "zona": true, "fuori": true, "terzi": false, "centro": false,
   "opacita": 0.8, "uscita": "C:/.../social/abcd"}
"""
import json
import os
import sys

# misure di riferimento su 1080 x 1920 (9:16) e zone non sicure: sinistra, alto, destra, basso
PIATTAFORME = {
    "tiktok":     {"nome": "TikTok",           "formato": (1080, 1920), "zona": (60, 160, 140, 480)},
    "reels":      {"nome": "Instagram Reels",  "formato": (1080, 1920), "zona": (60, 220, 150, 420)},
    "shorts":     {"nome": "YouTube Shorts",   "formato": (1080, 1920), "zona": (60, 200, 190, 480)},
    "storia":     {"nome": "Storia Instagram", "formato": (1080, 1920), "zona": (60, 250, 60, 250)},
    "fbreels":    {"nome": "Facebook Reels",   "formato": (1080, 1920), "zona": (60, 250, 160, 450)},
    "post45":     {"nome": "Post 4:5",         "formato": (1080, 1350), "zona": (0, 0, 0, 0)},
    "quadrato":   {"nome": "Post quadrato",    "formato": (1080, 1080), "zona": (0, 0, 0, 0)},
    "youtube":    {"nome": "YouTube 16:9",     "formato": (1920, 1080), "zona": (0, 0, 0, 0)},
}

BIANCO = (255, 255, 255)


def _font(dimensione, grassetto=False):
    from PIL import ImageFont
    nomi = (["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"] if grassetto
            else ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"])
    cartelle = [os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"),
                "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation"]
    for n in nomi:
        for c in cartelle:
            p = os.path.join(c, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, max(6, int(dimensione)))
    try:
        return ImageFont.load_default(max(6, int(dimensione)))
    except TypeError:
        return ImageFont.load_default()


class Disegno:
    """Disegna in coordinate di riferimento (es. 1080 x 1920) dentro il riquadro del formato."""

    def __init__(self, draw, ox, oy, scala):
        self.d, self.ox, self.oy, self.s = draw, ox, oy, scala

    def p(self, x, y):
        return (self.ox + x * self.s, self.oy + y * self.s)

    def box(self, x1, y1, x2, y2):
        return [*self.p(x1, y1), *self.p(x2, y2)]

    def ombra(self):
        return max(1, int(3 * self.s))

    # --- forme base, con un'ombra scura sotto per vederle anche sul bianco
    def cerchio(self, x, y, r, pieno=None, bordo=BIANCO, spessore=5):
        o = self.ombra()
        b = self.box(x - r, y - r, x + r, y + r)
        sp = max(1, int(spessore * self.s))
        if pieno is not None:
            self.d.ellipse([b[0] + o, b[1] + o, b[2] + o, b[3] + o], fill=(0, 0, 0, 110))
            self.d.ellipse(b, fill=pieno)
        if bordo is not None:
            if pieno is None:
                self.d.ellipse([b[0] + o, b[1] + o, b[2] + o, b[3] + o], outline=(0, 0, 0, 110), width=sp)
            self.d.ellipse(b, outline=bordo + (255,), width=sp)

    def rett(self, x1, y1, x2, y2, pieno=None, bordo=None, raggio=0, spessore=4):
        b = self.box(x1, y1, x2, y2)
        o = self.ombra()
        r = int(raggio * self.s)
        sp = max(1, int(spessore * self.s))
        if pieno is not None:
            self.d.rounded_rectangle([b[0] + o, b[1] + o, b[2] + o, b[3] + o], r, fill=(0, 0, 0, 90))
            self.d.rounded_rectangle(b, r, fill=pieno)
        if bordo is not None:
            self.d.rounded_rectangle(b, r, outline=bordo, width=sp)

    def poligono(self, punti, pieno=(255, 255, 255, 255)):
        o = self.ombra()
        pp = [self.p(x, y) for x, y in punti]
        self.d.polygon([(x + o, y + o) for x, y in pp], fill=(0, 0, 0, 110))
        self.d.polygon(pp, fill=pieno)

    def linea(self, punti, colore=(255, 255, 255, 255), spessore=5, ombra=True):
        pp = [self.p(x, y) for x, y in punti]
        sp = max(1, int(spessore * self.s))
        if ombra:
            o = self.ombra()
            self.d.line([(x + o, y + o) for x, y in pp], fill=(0, 0, 0, 110), width=sp, joint="curve")
        self.d.line(pp, fill=colore, width=sp, joint="curve")

    def testo(self, x, y, t, dim=34, grassetto=False, colore=(255, 255, 255, 255), ancora="la"):
        f = _font(dim * self.s, grassetto)
        o = self.ombra()
        px, py = self.p(x, y)
        self.d.text((px + o, py + o), t, font=f, fill=(0, 0, 0, 140), anchor=ancora)
        self.d.text((px, py), t, font=f, fill=colore, anchor=ancora)

    def lunghezza(self, t, dim=34, grassetto=False):
        """Lunghezza di un testo in unita' di riferimento."""
        return _font(dim * self.s, grassetto).getlength(t) / self.s

    # --- icone semplici e generiche
    def cuore(self, x, y, r=40, colore=(255, 255, 255, 255)):
        import math
        punti = []
        for k in range(60):
            t = 2 * math.pi * k / 60
            px = 16 * math.sin(t) ** 3
            py = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
            punti.append((x + px * r / 17, y + py * r / 17))
        self.poligono(punti, colore)

    def fumetto(self, x, y, r=38):
        self.cerchio(x, y - 4, r, pieno=(255, 255, 255, 255), bordo=None)
        self.poligono([(x - r * 0.6, y + r * 0.5), (x - r * 0.9, y + r * 1.1), (x - r * 0.05, y + r * 0.8)])
        for dx in (-0.45, 0, 0.45):
            self.cerchio(x + dx * r, y - 4, r * 0.11, pieno=(40, 40, 40, 255), bordo=None)

    def freccia(self, x, y, r=40):
        self.poligono([(x + r, y - r * 0.15), (x + r * 0.05, y - r * 0.95), (x + r * 0.05, y - r * 0.5),
                       (x - r, y - r * 0.4), (x - r * 0.75, y + r * 0.8), (x + r * 0.05, y + r * 0.25),
                       (x + r * 0.05, y + r * 0.7)])

    def aereo(self, x, y, r=38):
        self.poligono([(x - r, y - r * 0.25), (x + r, y - r * 0.9), (x + r * 0.35, y + r * 0.95),
                       (x - r * 0.05, y + r * 0.1)])

    def segnalibro(self, x, y, r=38):
        self.poligono([(x - r * 0.65, y - r), (x + r * 0.65, y - r), (x + r * 0.65, y + r),
                       (x, y + r * 0.5), (x - r * 0.65, y + r)])

    def pollice(self, x, y, r=40, giu=False):
        k = -1 if giu else 1
        pp = [(-0.95, 0.05), (-0.45, 0.05), (-0.45, 0.95), (-0.95, 0.95)]
        mano = [(-0.35, 0.05), (0.05, -0.45), (0.15, -0.95), (0.45, -0.9), (0.45, -0.25),
                (0.95, -0.25), (0.95, 0.15), (0.75, 0.95), (-0.35, 0.95)]
        for forma in (pp, mano):
            self.poligono([(x + px * r, y + py * r * k) for px, py in forma])

    def puntini(self, x, y, r=36, verticale=False):
        for k in (-1, 0, 1):
            dx, dy = (0, k * r * 0.55) if verticale else (k * r * 0.55, 0)
            self.cerchio(x + dx, y + dy, r * 0.13, pieno=(255, 255, 255, 255), bordo=None)

    def lente(self, x, y, r=30):
        self.cerchio(x - r * 0.2, y - r * 0.2, r * 0.6, bordo=BIANCO, spessore=6)
        self.linea([(x + r * 0.25, y + r * 0.25), (x + r * 0.85, y + r * 0.85)], spessore=7)

    def disco(self, x, y, r=42):
        self.cerchio(x, y, r, pieno=(50, 50, 50, 255), bordo=BIANCO, spessore=8)
        self.cerchio(x, y, r * 0.3, pieno=(200, 200, 200, 255), bordo=None)

    def avatar(self, x, y, r=50, piu=False):
        self.cerchio(x, y, r, pieno=(150, 150, 150, 255), bordo=BIANCO, spessore=4)
        self.cerchio(x, y - r * 0.22, r * 0.32, pieno=(230, 230, 230, 255), bordo=None)
        self.d.pieslice(self.box(x - r * 0.62, y + r * 0.12, x + r * 0.62, y + r * 1.25), 180, 360,
                        fill=(230, 230, 230, 255))
        if piu:
            self.cerchio(x, y + r, r * 0.3, pieno=(254, 44, 85, 255), bordo=None)
            self.testo(x, y + r, "+", r * 0.5, True, ancora="mm")

    def barra_menu(self, voci, y1=1800, y2=1920, scuro=True, centro_piu=True):
        if scuro:
            self.rett(0, y1, 1080, y2, pieno=(0, 0, 0, 235))
        n = len(voci)
        for k, v in enumerate(voci):
            cx = 1080 * (k + 0.5) / n
            a = (y2 - y1) / 120.0                  # le misure seguono l'altezza della barra
            if centro_piu and k == n // 2:
                self.rett(cx - 55, y1 + 20 * a, cx + 55, y1 + 84 * a, pieno=(255, 255, 255, 255), raggio=18)
                self.testo(cx, y1 + 52 * a, "+", 52 * a, True, (0, 0, 0, 255), "mm")
            else:
                self.rett(cx - 20, y1 + 18 * a, cx + 20, y1 + 56 * a, bordo=(255, 255, 255, 255), raggio=8, spessore=5)
                self.testo(cx, y1 + 86 * a, v, 23 * a, False, ancora="mm")

    def righe_testo(self, x, y, larghezze, alt=24, passo=50):
        for k, l in enumerate(larghezze):
            self.rett(x, y + k * passo, x + l, y + k * passo + alt, pieno=(255, 255, 255, 220), raggio=alt / 2)


# --------------------------------------------------------------------------- interfacce

def ui_tiktok(D):
    D.testo(540, 115, "Seguiti     Per te", 38, True, ancora="mm")
    D.linea([(640, 150), (720, 150)], spessore=6)
    D.lente(1000, 115)
    D.testo(70, 115, "LIVE", 30, True, ancora="lm")
    x = 1005
    D.avatar(x, 960, 52, piu=True)
    D.cuore(x, 1120, 46); D.testo(x, 1180, "123K", 26, True, ancora="mm")
    D.fumetto(x, 1275); D.testo(x, 1335, "1.234", 26, True, ancora="mm")
    D.segnalibro(x, 1425); D.testo(x, 1485, "5.678", 26, True, ancora="mm")
    D.freccia(x, 1575); D.testo(x, 1635, "Condividi", 24, True, ancora="mm")
    D.disco(x, 1725)
    D.testo(40, 1560, "@nomeutente", 36, True)
    D.righe_testo(40, 1620, [700, 520], 26, 50)
    D.testo(40, 1730, "♪  suono originale - nomeutente", 28)
    D.barra_menu(["Home", "Amici", "+", "Messaggi", "Profilo"])


def ui_reels(D):
    D.testo(45, 115, "Reels", 46, True, ancora="lm")
    D.rett(965, 85, 1030, 145, bordo=(255, 255, 255, 255), raggio=16, spessore=5)
    D.cerchio(997, 115, 14, bordo=BIANCO, spessore=5)
    x = 1010
    D.cuore(x, 1250, 44); D.testo(x, 1310, "12,3K", 26, True, ancora="mm")
    D.fumetto(x, 1405); D.testo(x, 1465, "345", 26, True, ancora="mm")
    D.aereo(x, 1555); D.testo(x, 1615, "678", 26, True, ancora="mm")
    D.puntini(x, 1690)
    D.rett(x - 32, 1735, x + 32, 1799, pieno=(120, 120, 120, 255), raggio=12)
    D.avatar(85, 1585, 38)
    D.testo(140, 1585, "nomeutente", 32, True, ancora="lm")
    bx = 140 + D.lunghezza("nomeutente", 32, True) + 24
    D.rett(bx, 1560, bx + 115, 1612, bordo=(255, 255, 255, 255), raggio=12, spessore=3)
    D.testo(bx + 57, 1586, "Segui", 26, True, ancora="mm")
    D.righe_testo(45, 1650, [640, 420], 24, 46)
    D.testo(45, 1765, "♪  nomeutente · audio originale", 26)
    D.barra_menu(["Home", "Cerca", "+", "Reels", "Profilo"], 1830, 1920)


def ui_shorts(D):
    D.lente(900, 105)
    D.puntini(1010, 105, verticale=True)
    x = 995
    D.pollice(x, 1010, 42); D.testo(x, 1075, "12K", 26, True, ancora="mm")
    D.pollice(x, 1170, 42, giu=True); D.testo(x, 1235, "Non mi piace", 22, True, ancora="mm")
    D.fumetto(x, 1330); D.testo(x, 1390, "456", 26, True, ancora="mm")
    D.freccia(x, 1485); D.testo(x, 1545, "Condividi", 22, True, ancora="mm")
    D.cerchio(x, 1640, 38, bordo=BIANCO, spessore=7); D.testo(x, 1700, "Remix", 22, True, ancora="mm")
    D.rett(x - 34, 1735, x + 34, 1800, pieno=(120, 120, 120, 255), raggio=12)
    D.avatar(80, 1600, 36)
    D.testo(132, 1600, "@canale", 32, True, ancora="lm")
    bx = 132 + D.lunghezza("@canale", 32, True) + 24
    D.rett(bx, 1572, bx + 180, 1628, pieno=(230, 30, 30, 255), raggio=28)
    D.testo(bx + 90, 1600, "Iscriviti", 26, True, ancora="mm")
    D.righe_testo(40, 1665, [720, 460], 24, 46)
    D.barra_menu(["Home", "Shorts", "+", "Iscrizioni", "Tu"], 1810, 1920)


def ui_storia(D):
    D.rett(20, 24, 1060, 30, pieno=(255, 255, 255, 230), raggio=3)
    D.avatar(70, 95, 34)
    D.testo(120, 95, "nomeutente  ·  2 h", 30, True, ancora="lm")
    D.puntini(960, 95)
    D.linea([(1015, 75), (1055, 115)], spessore=6); D.linea([(1055, 75), (1015, 115)], spessore=6)
    D.rett(30, 1810, 860, 1890, bordo=(255, 255, 255, 255), raggio=40, spessore=4)
    D.testo(70, 1850, "Invia messaggio", 30, ancora="lm")
    D.cuore(920, 1850, 34)
    D.aereo(1020, 1850, 34)


def ui_fbreels(D):
    D.testo(45, 115, "Reels", 46, True, ancora="lm")
    D.lente(900, 115)
    D.avatar(1010, 115, 32)
    x = 1005
    D.pollice(x, 1230, 42); D.testo(x, 1295, "1,2K", 26, True, ancora="mm")
    D.fumetto(x, 1395); D.testo(x, 1455, "89", 26, True, ancora="mm")
    D.freccia(x, 1550); D.testo(x, 1610, "Condividi", 22, True, ancora="mm")
    D.puntini(x, 1690)
    D.avatar(85, 1590, 38)
    D.testo(140, 1590, "Nome Pagina", 32, True, ancora="lm")
    D.testo(140 + D.lunghezza("Nome Pagina", 32, True) + 18, 1590, "·  Segui", 30, True, ancora="lm")
    D.righe_testo(45, 1655, [660, 430], 24, 46)
    D.testo(45, 1765, "♪  Nome Pagina · Audio originale", 26)


INTERFACCE = {"tiktok": ui_tiktok, "reels": ui_reels, "shorts": ui_shorts,
              "storia": ui_storia, "fbreels": ui_fbreels}


# --------------------------------------------------------------------------- disegno completo

def disegna(job):
    from PIL import Image, ImageDraw
    W, H = int(job["larghezza"]), int(job["altezza"])
    piatt = PIATTAFORME.get(job.get("piattaforma"), PIATTAFORME["tiktok"])
    fw, fh = piatt["formato"]
    ss = 2 if W * H <= 2_300_000 else 1          # disegno piu' grande e rimpicciolisco: bordi lisci
    Ws, Hs = W * ss, H * ss
    # riquadro del formato, il piu' grande possibile al centro del video
    scala = min(Ws / fw, Hs / fh)
    bw, bh = fw * scala, fh * scala
    ox, oy = (Ws - bw) / 2, (Hs - bh) / 2

    img = Image.new("RGBA", (Ws, Hs), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    D = Disegno(d, ox, oy, scala)

    # fuori dal formato: scuro (quello che il social taglia)
    if job.get("fuori", True) and (bw < Ws - 1 or bh < Hs - 1):
        nero = (0, 0, 0, 170)
        if ox > 0.5:
            d.rectangle([0, 0, ox, Hs], fill=nero); d.rectangle([ox + bw, 0, Ws, Hs], fill=nero)
        if oy > 0.5:
            d.rectangle([0, 0, Ws, oy], fill=nero); d.rectangle([0, oy + bh, Ws, Hs], fill=nero)
        d.rectangle([ox, oy, ox + bw, oy + bh], outline=(255, 255, 255, 230), width=max(1, int(3 * scala)))
        f = _font(max(12, 0.022 * min(Ws, Hs)), True)
        scritta = "Fuori dall'inquadratura " + piatt["nome"]
        if ox > 0.5 and f.getlength(scritta) < ox - 20:
            d.text((ox / 2, Hs / 2), scritta, font=f, fill=(255, 255, 255, 200), anchor="mm")
        elif oy > 0.5:
            d.text((Ws / 2, oy / 2), scritta, font=f, fill=(255, 255, 255, 200), anchor="mm")

    # zona sicura: le parti coperte dall'interfaccia in rosso chiaro, il bordo sicuro tratteggiato
    zl, zt, zr, zb = piatt["zona"]
    if job.get("zona", True) and any(piatt["zona"]):
        rosso = (255, 40, 40, 60)
        for b in ((0, 0, fw, zt), (0, fh - zb, fw, fh), (0, zt, zl, fh - zb), (fw - zr, zt, fw, fh - zb)):
            if b[2] > b[0] and b[3] > b[1]:
                d.rectangle(D.box(*b), fill=rosso)
        x1, y1, x2, y2 = zl, zt, fw - zr, fh - zb
        passo, lungo = 40, 22
        col, sp = (80, 230, 255, 255), 4
        for x in range(int(x1), int(x2), passo):
            D.linea([(x, y1), (min(x + lungo, x2), y1)], col, sp, False)
            D.linea([(x, y2), (min(x + lungo, x2), y2)], col, sp, False)
        for y in range(int(y1), int(y2), passo):
            D.linea([(x1, y), (x1, min(y + lungo, y2))], col, sp, False)
            D.linea([(x2, y), (x2, min(y + lungo, y2))], col, sp, False)
        D.testo(x1 + 14, y1 + 12, "ZONA SICURA", 24, True, col)

    # interfaccia finta (pulsanti, nome, descrizione, menu)
    if job.get("interfaccia", True) and job.get("piattaforma") in INTERFACCE:
        INTERFACCE[job["piattaforma"]](D)

    # anteprima nella griglia del profilo (3:4 al centro) per i post 4:5
    if job.get("piattaforma") == "post45" and job.get("zona", True):
        gw = fh * 3 / 4
        gx = (fw - gw) / 2
        d.rectangle(D.box(0, 0, gx, fh), fill=(255, 40, 40, 60))
        d.rectangle(D.box(fw - gx, 0, fw, fh), fill=(255, 40, 40, 60))
        D.testo(fw / 2, 30, "anteprima nella griglia del profilo", 28, True, (80, 230, 255, 255), "mt")

    # regola dei terzi e centro, dentro il formato
    if job.get("terzi"):
        for k in (1, 2):
            D.linea([(fw * k / 3, 0), (fw * k / 3, fh)], (255, 255, 255, 200), 3, True)
            D.linea([(0, fh * k / 3), (fw, fh * k / 3)], (255, 255, 255, 200), 3, True)
    if job.get("centro"):
        c = 50
        D.linea([(fw / 2 - c, fh / 2), (fw / 2 + c, fh / 2)], (255, 230, 80, 255), 4)
        D.linea([(fw / 2, fh / 2 - c), (fw / 2, fh / 2 + c)], (255, 230, 80, 255), 4)

    if ss > 1:
        img = img.resize((W, H), Image.LANCZOS)
    return img


def salva(job):
    """Scrive <uscita>_colore.png (premoltiplicato, senza trasparenza) e <uscita>_alfa.png."""
    import numpy as np
    from PIL import Image
    img = disegna(job)
    a = np.asarray(img, dtype=np.float32)
    opac = max(0.05, min(1.0, float(job.get("opacita", 0.8))))
    alfa = a[..., 3:4] / 255.0 * opac
    colore = (a[..., :3] * alfa + 0.5).clip(0, 255).astype(np.uint8)
    base = job["uscita"]
    os.makedirs(os.path.dirname(base), exist_ok=True)
    for suff, arr, modo in (("_colore.png", colore, "RGB"), ("_alfa.png", (alfa[..., 0] * 255 + 0.5).astype(np.uint8), "L")):
        tmp = base + suff + ".part.png"
        Image.fromarray(arr, modo).save(tmp)
        os.replace(tmp, base + suff)
    with open(base + "_pronto.txt", "w") as f:
        f.write("1")


def esegui(percorso):
    with open(percorso, encoding="utf-8") as f:
        job = json.load(f)
    try:
        salva(job)
    except Exception as e:
        with open(job["uscita"] + "_errore.txt", "w", encoding="utf-8") as f:
            f.write(str(e))
        raise
    finally:
        try:
            os.remove(percorso)
        except OSError:
            pass


if __name__ == "__main__":
    esegui(sys.argv[1])
