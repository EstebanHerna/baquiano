"""Intro animada de Baquiano: un camino que se dibuja por las etapas del tramite y se vuelve el logo."""
import math
import subprocess
import sys

import cairocffi as cairo

W, H, FPS, DUR = 1920, 1080, 30, 10.0
PAPEL = (0xF4 / 255, 0xEF / 255, 0xE4 / 255)
TINTA = (0x1B / 255, 0x23 / 255, 0x1E / 255)
TINTA2 = (0x4A / 255, 0x51 / 255, 0x49 / 255)
MONTE = (0x1F / 255, 0x5A / 255, 0x43 / 255)
SOL = (0xE0 / 255, 0xA7 / 255, 0x3C / 255)
LINEA = (0xD6 / 255, 0xCC / 255, 0xB8 / 255)

F_REG = "Atkinson Hyperlegible Next"
F_SEMI = "Atkinson Hyperlegible Next SemiBold"
F_XB = "Atkinson Hyperlegible Next ExtraBold"


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def tramo(t, a, b):
    return clamp((t - a) / (b - a))


def bezier(p0, p1, p2, p3, n=200):
    pts = []
    for i in range(n + 1):
        u = i / n
        x = (1 - u) ** 3 * p0[0] + 3 * (1 - u) ** 2 * u * p1[0] + 3 * (1 - u) * u ** 2 * p2[0] + u ** 3 * p3[0]
        y = (1 - u) ** 3 * p0[1] + 3 * (1 - u) ** 2 * u * p1[1] + 3 * (1 - u) * u ** 2 * p2[1] + u ** 3 * p3[1]
        pts.append((x, y))
    return pts


# Camino ondulado de izquierda a derecha
CAMINO = (
    bezier((300, 640), (520, 640), (560, 470), (800, 470))
    + bezier((800, 470), (1060, 470), (920, 700), (1170, 700))[1:]
    + bezier((1170, 700), (1420, 700), (1400, 520), (1620, 520))[1:]
)
ACUM = [0.0]
for i in range(1, len(CAMINO)):
    ACUM.append(ACUM[-1] + math.dist(CAMINO[i - 1], CAMINO[i]))
LARGO = ACUM[-1]


def punto_en(f):
    d = f * LARGO
    for i in range(1, len(ACUM)):
        if ACUM[i] >= d:
            k = (d - ACUM[i - 1]) / max(ACUM[i] - ACUM[i - 1], 1e-9)
            a, b = CAMINO[i - 1], CAMINO[i]
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
    return CAMINO[-1]


ETAPAS = [
    (0.0, "Entender el caso", -1),
    (0.25, "Reunir papeles", -1),
    (0.5, "Ir a la ventanilla", 0),
    (0.75, "Radicar", 1),
    (1.0, "Recibir respuesta", -1),
]


def texto(ctx, s, x, y, familia, tam, color, alfa=1.0, centro=False):
    ctx.select_font_face(familia, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(tam)
    ext = ctx.text_extents(s)
    if centro:
        x -= ext[4] / 2
    ctx.new_path()
    ctx.set_source_rgba(*color, alfa)
    ctx.move_to(x, y)
    ctx.show_text(s)
    ctx.new_path()
    return ext[4]


def ancho(ctx, s, familia, tam):
    ctx.select_font_face(familia, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(tam)
    return ctx.text_extents(s)[4]


def redondeado(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def logo(ctx, cx, cy, lado, progreso_trazo, alfa):
    """Cuadro verde con el camino-montana y el sol, como el favicon (64x64)."""
    s = lado / 64
    x0, y0 = cx - lado / 2, cy - lado / 2
    ctx.save()
    redondeado(ctx, x0, y0, lado, lado, 14 * s)
    ctx.set_source_rgba(*MONTE, alfa)
    ctx.fill()
    ctx.move_to(x0 + 14 * s, y0 + 46 * s)
    ctx.curve_to(x0 + 24 * s, y0 + 40 * s, x0 + 26 * s, y0 + 26 * s, x0 + 32 * s, y0 + 18 * s)
    ctx.curve_to(x0 + 38 * s, y0 + 26 * s, x0 + 40 * s, y0 + 40 * s, x0 + 50 * s, y0 + 46 * s)
    ctx.set_line_width(5 * s)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    largo = 90 * s
    ctx.set_dash([largo * progreso_trazo + 0.01, largo * 2])
    ctx.set_source_rgba(*PAPEL, alfa)
    ctx.stroke()
    ctx.set_dash([])
    if progreso_trazo > 0.45:
        r = 4 * s * ease_out(tramo(progreso_trazo, 0.45, 1.0))
        ctx.arc(x0 + 32 * s, y0 + 18 * s, r, 0, 2 * math.pi)
        ctx.set_source_rgba(*SOL, alfa)
        ctx.fill()
    ctx.restore()


def cuadro(ctx, t):
    ctx.set_source_rgb(*PAPEL)
    ctx.paint()

    # --- Acto 1 (0.3 a 4.4 s): el camino se dibuja y pasa por las etapas ---
    dibujo = ease_in_out(tramo(t, 0.3, 3.9))
    salida = ease_in_out(tramo(t, 4.2, 5.0))  # el camino se desvanece
    alfa_camino = 1 - salida
    if alfa_camino > 0:
        n = max(2, int(len(CAMINO) * dibujo))
        # pista punteada completa, muy tenue
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.move_to(*CAMINO[0])
        for p in CAMINO[1:]:
            ctx.line_to(*p)
        ctx.set_source_rgba(*LINEA, 0.9 * alfa_camino * clamp(t / 0.6))
        ctx.set_line_width(6)
        ctx.set_dash([2, 16])
        ctx.stroke()
        ctx.set_dash([])
        # camino recorrido
        ctx.move_to(*CAMINO[0])
        for p in CAMINO[1:n]:
            ctx.line_to(*p)
        ctx.set_source_rgba(*MONTE, alfa_camino)
        ctx.set_line_width(10)
        ctx.stroke()

        for f, nombre, lado in ETAPAS:
            ap = ease_out(clamp((dibujo - f + 0.015) / 0.12))
            if ap <= 0:
                continue
            x, y = punto_en(f)
            # anillo y punto
            ctx.new_path()
            ctx.arc(x, y, 20 * ap, 0, 2 * math.pi)
            ctx.set_source_rgba(*PAPEL, alfa_camino)
            ctx.fill_preserve()
            ctx.set_line_width(6)
            ctx.set_source_rgba(*MONTE, alfa_camino)
            ctx.stroke()
            ctx.arc(x, y, 8 * ap, 0, 2 * math.pi)
            ctx.set_source_rgba(*MONTE, alfa_camino)
            ctx.fill()
            # etiqueta
            if lado == 0:
                texto(ctx, nombre, x + 44 + (1 - ap) * 18, y + 13, F_SEMI, 38, TINTA, ap * alfa_camino)
            else:
                dy = -58 if lado < 0 else 86
                sube = (1 - ap) * 18 * (1 if lado < 0 else -1)
                texto(ctx, nombre, x, y + dy + sube, F_SEMI, 38, TINTA, ap * alfa_camino, centro=True)

        # viajero (el sol) a la cabeza del trazo
        if 0.3 < t < 4.4:
            hx, hy = punto_en(dibujo)
            ctx.new_path()
            brillo = 0.5 + 0.5 * math.sin(t * 6)
            ctx.arc(hx, hy, 30 + 6 * brillo, 0, 2 * math.pi)
            ctx.set_source_rgba(*SOL, 0.22 * alfa_camino)
            ctx.fill()
            ctx.arc(hx, hy, 15, 0, 2 * math.pi)
            ctx.set_source_rgba(*SOL, alfa_camino)
            ctx.fill()

        # frase del acto 1
        a1 = ease_out(tramo(t, 0.5, 1.2)) * alfa_camino
        texto(ctx, "Un trámite tiene muchos pasos.", 150, 230, F_XB, 64, TINTA, a1)
        a2 = ease_out(tramo(t, 2.3, 3.0)) * alfa_camino
        texto(ctx, "Casi nadie te acompaña hasta el final.", 150, 300, F_REG, 44, TINTA2, a2)

    # --- Acto 2 (4.6 a 10 s): el logo y el nombre ---
    ent = ease_out(tramo(t, 4.7, 5.6))
    if ent > 0:
        nombre_tam = 168
        ancho_nombre = ancho(ctx, "Baquiano", F_XB, nombre_tam)
        lado = 190
        sep = 48
        total = lado + sep + ancho_nombre
        x_logo = W / 2 - total / 2 + lado / 2
        cy = 470
        escala = 0.6 + 0.4 * ent
        logo(ctx, x_logo, cy + (1 - ent) * 40, lado * escala, ease_in_out(tramo(t, 4.9, 6.0)), ent)

        nom = ease_out(tramo(t, 5.4, 6.3))
        x_nom = x_logo + lado / 2 + sep
        ctx.save()
        ctx.rectangle(x_nom - 10, cy - 160, ancho_nombre + 40, 230)
        ctx.clip()
        texto(ctx, "Baquiano", x_nom, cy + 58 + (1 - nom) * 120, F_XB, nombre_tam, TINTA, nom)
        ctx.restore()

        lema = ease_out(tramo(t, 6.4, 7.2))
        texto(ctx, "Terminemos tu trámite, paso a paso.", W / 2, 720 + (1 - lema) * 16, F_SEMI, 60, MONTE, lema, centro=True)

        pie = ease_out(tramo(t, 7.4, 8.2))
        ctx.set_source_rgba(*LINEA, pie)
        ctx.rectangle(W / 2 - 360 * pie, 818, 720 * pie, 2)
        ctx.fill()
        texto(ctx, "Hackathon AWS desde Cero · Reto 3: Impacto Social", W / 2, 884, F_REG, 36, TINTA2, pie, centro=True)
        texto(ctx, "Equipo Los Ki(e)roamigos", W / 2, 936, F_SEMI, 34, TINTA2, pie, centro=True)


def main():
    salida = sys.argv[1]
    solo = [float(x) for x in sys.argv[2:]]
    sup = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(sup)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    if solo:
        for t in solo:
            cuadro(ctx, t)
            sup.write_to_png(f"{salida}-{t:.1f}.png")
        return
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
         "-movflags", "+faststart", salida],
        stdin=subprocess.PIPE,
    )
    for i in range(int(DUR * FPS)):
        cuadro(ctx, i / FPS)
        sup.flush()
        ff.stdin.write(bytes(sup.get_data()))
    ff.stdin.close()
    sys.exit(ff.wait())


if __name__ == "__main__":
    main()
