#!/usr/bin/env python3
"""Gera a capa (1200x630) do post larp-memoria no visual das outras capas.

Uso: python3 social/larp-memoria/make_cover.py
Saída: content/posts/larp-memoria/cover.jpg
"""
import random
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
POST = ROOT / "content/posts/larp-memoria"

W, H = 1200, 630

BG_TOP = "#1f1f2b"
BG_BOTTOM = "#2a2738"
PANEL = "#24222f"
CHIP = "#4a4559"
LINE = "#b2a5b7"
DIM = "#6e6878"
RED = "#ca7a85"
TEXT = "#b2a5b7"

MONO = "'DejaVu Sans Mono', monospace"


def hex_rows():
    rnd = random.Random(42)
    out = []
    for r in range(22):
        line = " ".join(f"{rnd.randrange(256):02X}" for _ in range(40))
        out.append(f'<text x="24" y="{30 + r * 29.5}">{line}</text>')
    return "\n".join(out)


def page_grid(x0, y0):
    """Grade 4x4 de páginas de 64 KiB: mapeadas, vazias e uma com erro."""
    cell, gap = 38, 8
    mapped = {(0, 0), (0, 1), (0, 2), (1, 2), (2, 0), (2, 1), (3, 3), (1, 3)}
    out = []
    for r in range(4):
        for c in range(4):
            x = x0 + c * (cell + gap)
            y = y0 + r * (cell + gap)
            if (r, c) == (3, 0):
                out.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="5" fill="{RED}"/>')
            elif (r, c) in mapped:
                out.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="5" fill="{LINE}" fill-opacity=".75"/>')
            else:
                out.append(
                    f'<rect x="{x + 1.5}" y="{y + 1.5}" width="{cell - 3}" height="{cell - 3}" rx="5" '
                    f'fill="none" stroke="{DIM}" stroke-width="3" stroke-dasharray="6 5"/>'
                )
    return "\n".join(out)


def chip_pins(x, y, size, n=6, length=22):
    step = size / (n + 1)
    out = []
    for i in range(1, n + 1):
        p = round(step * i)
        out += [
            f'<line x1="{x + p}" y1="{y - length}" x2="{x + p}" y2="{y}"/>',
            f'<line x1="{x + p}" y1="{y + size}" x2="{x + p}" y2="{y + size + length}"/>',
            f'<line x1="{x - length}" y1="{y + p}" x2="{x}" y2="{y + p}"/>',
            f'<line x1="{x + size}" y1="{y + p}" x2="{x + size + length}" y2="{y + p}"/>',
        ]
    return "\n".join(out)


def main():
    # ícone 1: páginas físicas (grade de 4x4 dentro de um painel)
    grid_x, grid_y = 160, 222
    # ícone 2: chip "xmem"
    chip_x, chip_y, chip = 500, 215, 200
    # ícone 3: espaço de endereços (três faixas empilhadas)
    sx, sw = 885, 170

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{BG_TOP}"/>
    <stop offset="1" stop-color="{BG_BOTTOM}"/>
  </linearGradient>
  <marker id="seta" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
    <path d="M0,0 L10,5 L0,10 z" fill="{DIM}"/>
  </marker>
  <marker id="seta-red" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">
    <path d="M0,0 L10,5 L0,10 z" fill="{RED}"/>
  </marker>
</defs>

<rect width="{W}" height="{H}" fill="url(#bg)"/>
<g font-family="{MONO}" font-size="16" fill="{LINE}" fill-opacity=".09">
{hex_rows()}
</g>

<!-- páginas físicas -->
<rect x="{grid_x - 24}" y="{grid_y - 24}" width="{4 * 38 + 3 * 8 + 48}" height="{4 * 38 + 3 * 8 + 48}" rx="14"
      fill="{PANEL}" stroke="{LINE}" stroke-width="6"/>
{page_grid(grid_x, grid_y)}

<!-- erro 487: volta do chip para a página com falha -->
<path d="M600 190 C600 125 330 118 268 172" fill="none" stroke="{RED}" stroke-width="4"
      stroke-dasharray="12 9" marker-end="url(#seta-red)"/>
<text x="440" y="98" text-anchor="middle" font-family="{MONO}" font-size="21" fill="{RED}">ERROR_INVALID_ADDRESS</text>

<!-- setas -->
<line x1="372" y1="315" x2="462" y2="315" stroke="{DIM}" stroke-width="5" marker-end="url(#seta)"/>
<line x1="740" y1="315" x2="842" y2="315" stroke="{DIM}" stroke-width="5" marker-end="url(#seta)"/>

<!-- chip xmem -->
<g stroke="{LINE}" stroke-width="5" stroke-linecap="round">
{chip_pins(chip_x, chip_y, chip)}
</g>
<rect x="{chip_x}" y="{chip_y}" width="{chip}" height="{chip}" rx="18" fill="{CHIP}" stroke="{LINE}" stroke-width="6"/>
<text x="{chip_x + chip / 2}" y="{chip_y + chip / 2 + 12}" text-anchor="middle" font-family="{MONO}"
      font-size="36" font-weight="700" fill="{LINE}">xmem</text>

<!-- espaço de endereços -->
<rect x="{sx}" y="200" width="{sw}" height="62" rx="10" fill="{PANEL}" stroke="{DIM}" stroke-width="5"/>
<rect x="{sx}" y="272" width="{sw}" height="80" rx="10" fill="{CHIP}" stroke="{LINE}" stroke-width="6"/>
<rect x="{sx}" y="362" width="{sw}" height="68" rx="10" fill="{PANEL}" stroke="{LINE}" stroke-width="6"/>
<rect x="{sx + 18}" y="380" width="{sw - 36}" height="32" rx="6" fill="none" stroke="{DIM}" stroke-width="4" stroke-dasharray="8 6"/>

<!-- legendas -->
<g font-family="{MONO}" font-size="22" fill="{TEXT}" letter-spacing="2.5" text-anchor="middle">
  <text x="{grid_x + 88}" y="532">PÁGINAS 64 KiB</text>
  <text x="{chip_x + chip / 2}" y="532">CAMADA</text>
  <text x="{sx + sw / 2}" y="532">ENDEREÇOS</text>
</g>
</svg>
"""
    out_svg = HERE / "cover.svg"
    out_svg.write_text(svg, encoding="utf-8")
    png = HERE / ".cover.png"
    subprocess.run(["rsvg-convert", "-w", str(W), "-h", str(H), "-o", str(png), str(out_svg)], check=True)
    subprocess.run(["magick", str(png), "-quality", "90", str(POST / "cover.jpg")], check=True)
    png.unlink(missing_ok=True)
    print(POST / "cover.jpg")


if __name__ == "__main__":
    main()
