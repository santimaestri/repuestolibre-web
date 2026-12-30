#!/usr/bin/env python3
"""Foto principal apta para Google Merchant Center (lado corto de 1024 o más).

El mínimo obligatorio de Google es 500x500 desde el 31/01/2027. La nota «Imágenes de alta
resolución» de Merchant Center pide más: 1024 es una estimación (30/12/2026: 55 % medido, 52 % en Google).

ML guarda muchas fotos de flex y placas angostas (ej. 1200x250). Para cada producto:
- toma la foto principal en tamaño grande (-F, ~1200 px);
- si el lado corto ya mide 1024 o más, el feed usa esa URL de ML;
- si no, arma una copia cuadrada con fondo blanco en fotos-google/<foto>.jpg y el feed usa esa.

Guarda las medidas en fotos-google/medidas.json para no volver a bajar lo ya medido.
Lo corre la Action antes de armar_sitio.py. Necesita Pillow.
"""
import io
import json
import pathlib
import re
import urllib.request

from PIL import Image

RAIZ = pathlib.Path(__file__).resolve().parent
DIR = RAIZ / "fotos-google"
MEDIDAS = DIR / "medidas.json"
MINIMO = 1024


def grande(u):
    return re.sub(r"-O\.(jpg|jpeg|webp|png)$", r"-F.\1", u or "")


def nombre(u):
    m = re.search(r"D_(?:NQ_NP_)?([0-9]+-ML[A-Z]\d+_\d+)", u)
    return (m.group(1) if m else re.sub(r"\W", "_", u)[-60:]) + ".jpg"


def main():
    DIR.mkdir(exist_ok=True)
    medidas = json.loads(MEDIDAS.read_text()) if MEDIDAS.exists() else {}
    datos = json.loads((RAIZ / "productos.json").read_text())
    productos = datos["productos"] if isinstance(datos, dict) else datos
    usadas = set()
    for p in productos:
        u = grande(p.get("foto"))
        if not u:
            continue
        usadas.add(u)
        m = medidas.get(u)
        if m:
            # sirve lo ya medido si cumple el MINIMO de hoy (la copia mide el lado largo, o MINIMO)
            if m.get("archivo"):
                listo = (DIR / m["archivo"]).exists() and m.get("lado", max(m["w"], m["h"])) >= MINIMO
            else:
                listo = min(m["w"], m["h"]) >= MINIMO
            if listo:
                continue
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            img = Image.open(io.BytesIO(urllib.request.urlopen(req, timeout=30).read()))
        except Exception as e:  # una foto caída no frena la web
            print("no pude bajar", u, e)
            continue
        w, h = img.size
        reg = {"w": w, "h": h}
        if min(w, h) < MINIMO:
            lado = max(w, h, MINIMO)
            fondo = Image.new("RGB", (lado, lado), "white")
            img = img.convert("RGBA")
            fondo.paste(img, ((lado - w) // 2, (lado - h) // 2), img)
            if lado > 1200:
                fondo = fondo.resize((1200, 1200), Image.LANCZOS)
            reg["archivo"] = nombre(u)
            reg["lado"] = fondo.size[0]
            fondo.save(DIR / reg["archivo"], "JPEG", quality=85, optimize=True)
        medidas[u] = reg
    # se borra lo que ya no usa ningún producto
    for u in [k for k in medidas if k not in usadas]:
        a = medidas.pop(u).get("archivo")
        if a and (DIR / a).exists():
            (DIR / a).unlink()
    MEDIDAS.write_text(json.dumps(medidas, indent=1, sort_keys=True))
    n = sum(1 for v in medidas.values() if v.get("archivo"))
    print(f"fotos medidas: {len(medidas)} · cuadradas armadas: {n}")


if __name__ == "__main__":
    main()
