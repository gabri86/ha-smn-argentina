import math, sys
import cairocffi as cairo

CELESTE = (0x74/255, 0xAC/255, 0xDF/255)
BLANCO = (1, 1, 1)
SOL = (0xF6/255, 0xB4/255, 0x0E/255)

def rounded(ctx, x, y, w, h, r):
    ctx.new_sub_path()
    ctx.arc(x+w-r, y+r, r, -math.pi/2, 0)
    ctx.arc(x+w-r, y+h-r, r, 0, math.pi/2)
    ctx.arc(x+r, y+h-r, r, math.pi/2, math.pi)
    ctx.arc(x+r, y+r, r, math.pi, 3*math.pi/2)
    ctx.close_path()

def cloud(ctx, s):
    # círculos que forman la nube (coordenadas sobre 160)
    parts = [(82, 116, 20), (106, 102, 26), (131, 114, 18)]
    for cx, cy, r in parts:
        ctx.arc(cx*s, cy*s, r*s, 0, 2*math.pi); ctx.close_path()
    rounded(ctx, 62*s, 112*s, 87*s, 28*s, 14*s)

def draw(size, path):
    s = size / 160
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surf)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    # fondo: cuadrado redondeado con franjas
    rounded(ctx, 0, 0, size, size, 34*s)
    ctx.clip()
    ctx.set_source_rgb(*CELESTE); ctx.paint()
    ctx.set_source_rgb(*BLANCO); ctx.rectangle(0, 53*s, size, 54*s); ctx.fill()
    # sol con rayos
    cx, cy = 64*s, 76*s
    ctx.set_source_rgb(*SOL)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for i in range(12):
        a = i * math.pi / 6
        long = 1 if i % 2 == 0 else 0.78
        r1, r2 = 27*s, (27 + 13*long)*s
        ctx.set_line_width((6.5 if i % 2 == 0 else 5)*s)
        ctx.move_to(cx + r1*math.cos(a), cy + r1*math.sin(a))
        ctx.line_to(cx + r2*math.cos(a), cy + r2*math.sin(a))
        ctx.stroke()
    ctx.arc(cx, cy, 21*s, 0, 2*math.pi); ctx.fill()
    # nube: borde celeste y relleno blanco
    cloud(ctx, s)
    ctx.set_source_rgb(*CELESTE); ctx.set_line_width(9*s); ctx.stroke_preserve()
    ctx.set_source_rgb(*BLANCO); ctx.fill()
    surf.write_to_png(path)

for size, name in [(256, "icon.png"), (512, "icon@2x.png")]:
    draw(size, f"{sys.argv[1]}/{name}")
