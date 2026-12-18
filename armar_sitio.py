#!/usr/bin/env python3
"""Arma las páginas por producto (p/<id>.html), el feed de Google Merchant Center
(feed.xml) y el sitemap.xml a partir de productos.json.

Lo corre la Action `Actualizar productos` después de bajar productos.json.
Sin dependencias: sólo la biblioteca estándar (las fotos cuadradas las arma fotos_google.py, antes).
"""
import html
import json
import pathlib
import shutil
from xml.sax.saxutils import escape as xesc

BASE = "https://www.repuestolibre.com.ar/"
TIENDA = "https://www.mercadolibre.com.ar/tienda/repuestolibre"
RAIZ = pathlib.Path(__file__).resolve().parent

GRUPO_TEXTO = {
    "Samsung": "celulares Samsung",
    "iPhone": "iPhone",
    "Motorola": "celulares Motorola",
    "Xiaomi": "celulares Xiaomi",
    "Consolas": "joysticks y consolas",
    "Herramientas e insumos": "reparación de celulares",
    "Otros": "reparación",
}


def pesos(n):
    return "$" + f"{round(n):,}".replace(",", ".")


def descripcion(p):
    g = GRUPO_TEXTO.get(p["grupo"], "reparación")
    extra = []
    if p.get("envio_gratis"):
        extra.append("Envío gratis.")
    if p.get("full"):
        extra.append("Llega rápido con Mercado Envíos Full.")
    return (
        f"{p['titulo']}. Repuesto nuevo para {g}. "
        "Se compra por Mercado Libre, con garantía y Compra Protegida. "
        + " ".join(extra)
    ).strip()

# ---------- modelos, tipo de pieza y páginas por marca/modelo (06/12/2026) ----------
import re
import unicodedata

MARCA_SLUG = {
    "Samsung": "samsung", "iPhone": "iphone", "Motorola": "motorola", "Xiaomi": "xiaomi",
    "Consolas": "joysticks-y-consolas", "Herramientas e insumos": "herramientas-e-insumos", "Otros": "otros",
}
MARCA_TITULO = {
    "Samsung": "Samsung", "iPhone": "iPhone", "Motorola": "Motorola", "Xiaomi": "Xiaomi",
    "Consolas": "joysticks y consolas", "Herramientas e insumos": "herramientas e insumos", "Otros": "otros repuestos",
}

RX_IPHONE = re.compile(r"iPhone\s+(\d{1,2}s?|X[SR]?)\b(\s+(?:Pro Max|Pro|Plus|Mini|Max|Air))?", re.I)
RX_SAMSUNG = re.compile(r"\b([AMS]\d{2}[se]?)\b(\s+(?:Ultra|Plus|Fe|Core|4g|5g))?", re.I)
RX_MOTO = re.compile(
    r"\b(One Macro|Edge\s?\d{2}(?:\s+(?:Lite|Pro|Neo))?|[EG]\d{1,3}[is]?(?:\s+(?:Plus|Power|Play))?)\b", re.I)
RX_CONSOLA = re.compile(r"\b(Ps[345]|Xbox (?:360|One|Series)|Nintendo Switch|Joy-?con)\b", re.I)


def cap(g):
    t = MARCA_TITULO[g]
    return t if t.startswith("iPhone") else t[0].upper() + t[1:]


def slug(t):
    t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def bonito(m):
    m = re.sub(r"\s+", " ", m.strip())
    partes = []
    for w in m.split(" "):
        if re.fullmatch(r"[a-z]\d.*|\d.*|x[sr]?|xs", w, re.I):
            w = w[0].upper() + w[1:].lower() if not re.fullmatch(r"x[sr]?", w, re.I) else w.upper()
            w = re.sub(r"(\d)G$", r"\1G", w)
        elif w.lower() in ("ps3", "ps4", "ps5"):
            w = w.upper()
        else:
            w = w[0].upper() + w[1:].lower()
        partes.append(w)
    return " ".join(partes).replace("4g", "4G").replace("5g", "5G").replace("Edge", "Edge")


def modelos(p):
    """Lista de (nombre, slug) de los equipos a los que sirve, sacada del título."""
    t, g = p["titulo"], p["grupo"]
    out = []
    if g == "iPhone":
        for m in RX_IPHONE.finditer(t):
            out.append("iPhone " + bonito((m.group(1) + (m.group(2) or ""))))
    elif g == "Samsung":
        for m in RX_SAMSUNG.finditer(t):
            out.append("Samsung " + bonito(m.group(1) + (m.group(2) or "")).replace(" Fe", " FE"))
    elif g == "Motorola":
        for m in RX_MOTO.finditer(t):
            x = bonito(m.group(1))
            x = re.sub(r"^Edge(\d)", r"Edge \1", x)
            out.append("Moto " + x)
    elif g == "Xiaomi" and re.search(r"\bMi A1\b", t, re.I):
        out.append("Xiaomi Mi A1")
    elif g == "Consolas":
        for m in RX_CONSOLA.finditer(t):
            x = m.group(1)
            x = "Nintendo Switch" if re.match(r"joy|nintendo", x, re.I) else bonito(x).replace("Xbox Series", "Xbox Series X|S")
            out.append(x if x.startswith(("Xbox", "Nintendo")) else "PlayStation " + x[-1])
    vistos, res = set(), []
    for n in out:
        n = n.replace("Xbox Series X|S", "Xbox Series")
        s = slug(n)
        if s not in vistos:
            vistos.add(s)
            res.append((n, s))
    return res


TIPOS = [
    (r"\bm[oó]dulo\b", "Módulo de pantalla",
     "El módulo es la pantalla completa: display y táctil en una sola pieza. Se cambia cuando el vidrio está roto, "
     "hay líneas o manchas, no da imagen o el táctil no responde."),
    (r"placa (pin )?de carga|pin de carga", "Placa de carga",
     "La placa de carga tiene el conector donde se enchufa el cargador. Se cambia cuando el celular no carga, "
     "carga sólo en una posición o la computadora no lo reconoce."),
    (r"flex power volumen", "Flex de encendido y volumen",
     "Es el flex de los botones de encendido y volumen. Se cambia cuando un botón no responde, queda trabado "
     "o hay que apretarlo varias veces."),
    (r"conector fpc", "Conector FPC de display",
     "Es el conector de la placa donde se enchufa la pantalla. Se cambia cuando tiene pines dañados "
     "y la pantalla no da imagen aunque sea nueva."),
    (r"flex main", "Flex main",
     "El flex main une la placa principal con la placa de carga. Si está cortado o dañado, "
     "el celular puede dejar de cargar o fallar el micrófono."),
    (r"hongos", "Hongos para sticks",
     "Son las gomas de los sticks analógicos. Se cambian cuando están gastadas, rotas o resbalan."),
    (r"gomitas conductivas", "Gomitas conductivas",
     "Hacen el contacto entre el botón y la placa. Se cambian cuando un botón no responde o hay que apretarlo fuerte."),
    (r"membrana", "Membrana de botones",
     "Es la membrana que hace contacto debajo de los botones. Se cambia cuando varios botones fallan."),
    (r"\bstick\b", "Stick analógico",
     "Se cambia cuando el personaje o la cámara se mueven solos (drift) o el stick no responde bien."),
    (r"gatillo|bumper|resortes", "Gatillos y botones",
     "Repuesto para los gatillos o botones superiores cuando están rotos, flojos o no vuelven a su lugar."),
    (r"flex bot[oó]n", "Flex de botón",
     "Se cambia cuando ese botón del Joy-Con no responde."),
    (r"pegamento", "Pegamento",
     "Pegamento para pantallas, tapas y marcos de celulares."),
]


TIPO_SLUG = {
    "Módulo de pantalla": "modulos-de-pantalla", "Placa de carga": "placas-de-carga",
    "Flex de encendido y volumen": "flex-de-encendido-y-volumen", "Conector FPC de display": "conectores-fpc",
    "Flex main": "flex-main", "Hongos para sticks": "hongos-para-sticks", "Gomitas conductivas": "gomitas-conductivas",
    "Membrana de botones": "membranas-de-botones", "Stick analógico": "sticks-analogicos",
    "Gatillos y botones": "gatillos-y-botones", "Flex de botón": "flex-de-boton", "Pegamento": "pegamentos",
}
TIPO_PLURAL = {
    "Módulo de pantalla": "Módulos de pantalla", "Placa de carga": "Placas de carga",
    "Flex de encendido y volumen": "Flex de encendido y volumen", "Conector FPC de display": "Conectores FPC de display",
    "Flex main": "Flex main", "Hongos para sticks": "Hongos para sticks", "Gomitas conductivas": "Gomitas conductivas",
    "Membrana de botones": "Membranas de botones", "Stick analógico": "Sticks analógicos",
    "Gatillos y botones": "Gatillos y botones", "Flex de botón": "Flex de botón", "Pegamento": "Pegamentos",
}
MARCAS_SOLAS = {"apple", "lg", "motorola", "samsung", "iphone", "xiaomi", "nokia", "huawei", "sony", "nintendo"}


def compatibles(p):
    """Modelos compatibles de la ficha de ML, sin las listas que son sólo marcas."""
    c = p.get("compatibles") or ""
    partes = [x.strip() for x in c.split(",") if x.strip()]
    if not partes or all(x.lower() in MARCAS_SOLAS for x in partes):
        return []
    vistos, out = set(), []
    for x in partes:
        if x.lower() not in vistos:
            vistos.add(x.lower())
            out.append(x)
    return out


def preguntas(p, tnom):
    q = []
    if p["grupo"] in CELULARES:
        q.append(("¿Cómo sé si sirve para mi celular?",
                  "Mirá el modelo exacto en Ajustes › Acerca del teléfono y comparalo con la lista de compatibles. "
                  "Si tenés dudas, preguntá en la publicación de Mercado Libre antes de comprar."))
    if tnom == "Módulo de pantalla":
        q.append(("¿Qué diferencia hay entre Incell y OLED?",
                  "Incell es una pantalla LCD con el táctil integrado: es la opción más económica. "
                  "OLED da colores y negros más parecidos a la pantalla original y cuesta más."))
    q.append(("¿Cómo lo compro?",
              "Por Mercado Libre: tocá «Comprar en Mercado Libre». Pagás ahí, con Compra Protegida."))
    q.append(("¿Hacen factura A?",
              "Sí. Cargá tus datos fiscales en Mercado Libre cuando comprás."))
    q.append(("¿Lo puedo devolver?",
              "Sí. Tenés 30 días desde que lo recibís y la devolución es gratis, por Mercado Libre."))
    return q


def tipo(p):
    t = p["titulo"].lower()
    for rx, nombre, texto in TIPOS:
        if re.search(rx, t):
            return nombre, texto
    return None, None


def calidad(p):
    t = p["titulo"].lower()
    out = []
    if "incell" in t:
        out.append("Calidad Incell: pantalla LCD con el táctil integrado.")
    if "oled" in t:
        out.append("Calidad OLED.")
    if "con marco" in t or re.search(r"\bmarco\b", t) and "sin marco" not in t:
        out.append("Viene con marco.")
    if "sin marco" in t:
        out.append("Viene sin marco.")
    return out


def miga(items, prof):
    """items: [(texto, href|None)]. prof: cuántos ../ hasta la raíz."""
    base = "../" * prof
    partes = []
    for texto, href in items:
        partes.append(f'<a href="{base}{href}">{html.escape(texto)}</a>' if href is not None else f"<span>{html.escape(texto)}</span>")
    return '<nav class="miga" aria-label="Ruta">' + " › ".join(partes) + "</nav>"


def miga_ld(items):
    return {
        "@context": "https://schema.org", "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": t, **({"item": BASE + h} if h is not None else {})}
            for i, (t, h) in enumerate(items)
        ],
    }


def tarjeta(p, prof):
    base = "../" * prof
    t = html.escape(p["titulo"])
    return (f'<a class="card" href="{base}p/{p["id"]}.html"><img src="{html.escape(p["foto"])}" alt="{t}" loading="lazy">'
            f'<div class="card-body"><h3>{t}</h3><div class="precio">{pesos(p["precio"])}</div></div></a>')


def cabeza(titulo, desc, canon, prof, ld):
    base = "../" * prof
    lds = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in ld)
    return f"""<!doctype html>
<html lang="es-AR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(titulo)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{canon}">
<link rel="icon" href="{base}logo.svg" type="image/svg+xml">
<meta name="theme-color" content="#0F0F43">
<link rel="stylesheet" href="{base}style.css">
<script src="{base}medir.js" defer></script>
{lds}
</head>
<body>
<header class="top">
  <div class="wrap top-in">
    <a class="logo" href="{base}"><img src="{base}logo.svg" alt="RL" width="62" height="23"><span>Repuestolibre</span></a>
    <a class="btn btn-ml" href="{TIENDA}" target="_blank" rel="noopener">Seguí la tienda en Mercado Libre</a>
  </div>
</header>
"""


PIE = """<footer class="pie"><div class="wrap"><span>© Repuestolibre · Capital Federal, Argentina</span><a href="{b}devoluciones.html">Cambios y devoluciones</a></div></footer>
</body>
</html>
"""


def lista_tipos(ps):
    vistos = []
    for p in ps:
        n, _ = tipo(p)
        if n and n.lower() not in vistos:
            vistos.append(n.lower())
    return vistos


def pagina_modelo(nombre, s, grupo, ps):
    tipos = lista_tipos(ps)
    titulo = f"Repuestos {nombre}" + (f": {', '.join(tipos[:3])}" if tipos else "") + " — Repuestolibre"
    desc = (f"Repuestos para {nombre}: {', '.join(tipos) or 'piezas'}. {len(ps)} producto{'s' if len(ps) != 1 else ''} "
            "nuevos. Se compran por Mercado Libre, con garantía y Compra Protegida.")
    canon = f"{BASE}repuestos/{s}/"
    migas = [("Inicio", ""), (cap(grupo), f"repuestos/{MARCA_SLUG[grupo]}/"), (nombre, None)]
    ld = [miga_ld(migas)]
    cuerpo = (f'<main class="wrap listado">{miga(migas, 2)}<h1>Repuestos para {html.escape(nombre)}</h1>'
              f'<p class="sub">{len(ps)} repuesto{"s" if len(ps) != 1 else ""} para {html.escape(nombre)}. '
              'Cada uno se compra por Mercado Libre.'
              + (' Confirmá el modelo exacto en Ajustes › Acerca del teléfono antes de comprar.' if grupo in CELULARES else '')
              + '</p>'
              f'<div class="grilla">{"".join(tarjeta(p, 2) for p in ps)}</div></main>')
    return cabeza(titulo, desc, canon, 2, ld) + cuerpo + PIE.format(b="../../")


def pagina_marca(grupo, ps, mods):
    nombre = MARCA_TITULO[grupo]
    s = MARCA_SLUG[grupo]
    titulo = f"Repuestos para {nombre} — Repuestolibre"
    tipos = lista_tipos(ps)
    desc = (f"Repuestos para {nombre}: {', '.join(tipos) or 'piezas'}. {len(ps)} productos nuevos. "
            "Se compran por Mercado Libre, con garantía y Compra Protegida.")
    canon = f"{BASE}repuestos/{s}/"
    migas = [("Inicio", ""), (cap(grupo), None)]
    chips = "".join(f'<a class="chip" href="../{ms}/">{html.escape(mn)} <small>({n})</small></a>' for mn, ms, n in mods)
    bloque_mods = f'<h2>Elegí tu modelo</h2><div class="chips modelos">{chips}</div>' if mods else ""
    cuerpo = (f'<main class="wrap listado">{miga(migas, 2)}<h1>Repuestos para {html.escape(nombre)}</h1>'
              f'<p class="sub">{len(ps)} productos. Cada uno se compra por Mercado Libre.</p>{bloque_mods}'
              f'<h2>Todos los productos</h2><div class="grilla">{"".join(tarjeta(p, 2) for p in ps)}</div></main>')
    return cabeza(titulo, desc, canon, 2, [miga_ld(migas)]) + cuerpo + PIE.format(b="../../")


CELULARES = ("Samsung", "iPhone", "Motorola", "Xiaomi")


def pagina_tipo(n, ps):
    plural = TIPO_PLURAL[n]
    s = TIPO_SLUG[n]
    marcas = []
    for p in ps:
        m = MARCA_TITULO[p["grupo"]]
        if p["grupo"] in CELULARES and m not in marcas:
            marcas.append(m)
    titulo = f"{plural}" + (f" para {', '.join(marcas)}" if marcas else "") + " — Repuestolibre"
    _, texto = next(((a, c) for r, a, c in TIPOS if a == n), (None, ""))
    desc = (f"{plural}: {len(ps)} productos nuevos" + (f" para {', '.join(marcas)}" if marcas else "")
            + ". Se compran por Mercado Libre, con garantía y Compra Protegida.")
    canon = f"{BASE}repuestos/{s}/"
    migas = [("Inicio", ""), (plural, None)]
    cuerpo = (f'<main class="wrap listado">{miga(migas, 2)}<h1>{html.escape(plural)}</h1>'
              f'<p class="sub">{html.escape(texto)} {len(ps)} producto{"s" if len(ps) != 1 else ""}. '
              'Cada uno se compra por Mercado Libre.</p>'
              f'<div class="grilla">{"".join(tarjeta(p, 2) for p in ps)}</div></main>')
    return cabeza(titulo, desc, canon, 2, [miga_ld(migas)]) + cuerpo + PIE.format(b="../../")
ORDEN_GRUPOS = ["Samsung", "iPhone", "Motorola", "Xiaomi", "Consolas", "Herramientas e insumos", "Otros"]


def clave_modelo(n):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n.lower())]



def grande(u):
    """Foto de ML a 1200 px: la «-O» mide ~353x500 y Google exige 500x500 desde el 31/01/2027."""
    return re.sub(r"-O\.(jpg|jpeg|webp|png)$", r"-F.\1", u or "")


_MEDIDAS = None


def foto_google(p):
    """Foto principal del feed: la cuadrada de fotos-google/ si la de ML es angosta (ver fotos_google.py)."""
    global _MEDIDAS
    if _MEDIDAS is None:
        f = RAIZ / "fotos-google" / "medidas.json"
        _MEDIDAS = json.loads(f.read_text()) if f.exists() else {}
    u = grande(p["foto"])
    a = _MEDIDAS.get(u, {}).get("archivo")
    return f"{BASE}fotos-google/{a}" if a else u


# Lo mismo que Merchant Center (07/12): envío gratis desde $33.000, $8.990 abajo, 1 a 6 días.
# Y lo mismo que devoluciones.html: 30 días, gratis, por correo (Compra Protegida de ML).
ENVIO_GRATIS_DESDE = 33000
ENVIO_COSTO = 8990
DEVOLUCION_LD = {
    "@type": "MerchantReturnPolicy",
    "applicableCountry": "AR",
    "returnPolicyCategory": "https://schema.org/MerchantReturnFiniteReturnWindow",
    "merchantReturnDays": 30,
    "returnMethod": "https://schema.org/ReturnByMail",
    "returnFees": "https://schema.org/FreeReturn",
}


def envio_ld(precio):
    return {
        "@type": "OfferShippingDetails",
        "shippingRate": {"@type": "MonetaryAmount",
                         "value": "0" if precio >= ENVIO_GRATIS_DESDE else f"{ENVIO_COSTO:.2f}",
                         "currency": "ARS"},
        "shippingDestination": {"@type": "DefinedRegion", "addressCountry": "AR"},
        "deliveryTime": {
            "@type": "ShippingDeliveryTime",
            "handlingTime": {"@type": "QuantitativeValue", "minValue": 0, "maxValue": 1, "unitCode": "DAY"},
            "transitTime": {"@type": "QuantitativeValue", "minValue": 1, "maxValue": 5, "unitCode": "DAY"},
        },
    }


def pagina(p, hermanos=None):
    t = html.escape(p["titulo"])
    d = html.escape(descripcion(p))
    url_pag = f"{BASE}p/{p['id']}.html"
    ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": p["titulo"],
        "image": [grande(u) for u in (p.get("fotos") or [p["foto"]])[:8]],
        "description": descripcion(p),
        "sku": p["id"],
        "brand": {"@type": "Brand", "name": "RepuestoLibre"},
        **({"gtin13": p["gtin"]} if p.get("gtin") and len(p["gtin"]) == 13 else {}),
        **({"color": p["color"]} if p.get("color") else {}),
        "offers": {
            "@type": "Offer",
            "url": url_pag,
            "price": f"{p['precio']:.2f}",
            "priceCurrency": "ARS",
            "availability": "https://schema.org/InStock",
            "itemCondition": "https://schema.org/NewCondition",
            "shippingDetails": envio_ld(p["precio"]),
            "hasMerchantReturnPolicy": DEVOLUCION_LD,
        },
    }
    antes = (
        f'<span class="antes">{pesos(p["precio_antes"])}</span>'
        if p.get("precio_antes") and p["precio_antes"] > p["precio"]
        else ""
    )
    # Nota de ML como texto visible, sin JSON-LD: Google no permite marcar opiniones de otro sitio.
    op = p.get("opiniones") or {}
    opinion = ""
    if op.get("nota") and op.get("total"):
        cuantas = f'{op["total"]} {"opiniones" if op["total"] != 1 else "opinión"}'
        nota = f'{op["nota"]:.1f}'.replace(".", ",")
        opinion = (f'<a class="opinion" href="{html.escape(p["url"])}" rel="noopener">'
                   f'★ {nota} · {cuantas} del producto en Mercado Libre</a>')
    tags = ("<span class=\"tag\">Envío gratis</span>" if p.get("envio_gratis") else "") + (
        "<span class=\"tag\">⚡ Full</span>" if p.get("full") else ""
    )
    mods = modelos(p)
    tnom, ttexto = tipo(p)
    migas = [("Inicio", ""), (cap(p["grupo"]), f"repuestos/{MARCA_SLUG[p['grupo']]}/")]
    if mods:
        migas.append((mods[0][0], f"repuestos/{mods[0][1]}/"))
    migas.append((p["titulo"], None))
    ld_miga = json.dumps(miga_ld(migas), ensure_ascii=False)
    sirve = ""
    if ttexto or mods:
        lineas = []
        if ttexto:
            lineas.append(html.escape(ttexto))
        lineas += [html.escape(c) for c in calidad(p)]
        if p.get("pantalla") and p["pantalla"].lower() not in ("pegamento",) and not calidad(p):
            lineas.append("Calidad: " + html.escape(p["pantalla"]) + ".")
        if mods:
            lineas.append("Sirve para: " + ", ".join(
                f'<a href="../repuestos/{ms}/">{html.escape(mn)}</a>' for mn, ms in mods) + ".")
            if p["grupo"] in CELULARES:
                lineas.append("Antes de comprar, confirmá el modelo exacto en Ajustes › Acerca del teléfono.")
        sirve = '<h2>Para qué sirve</h2><p>' + "</p><p>".join(lineas) + "</p>"
    comp = compatibles(p)
    if comp:
        sirve += ('<h2>Modelos compatibles</h2><ul class="compat">'
                  + "".join(f"<li>{html.escape(c)}</li>" for c in comp[:30]) + "</ul>")
    if tnom and tnom in TIPO_SLUG:
        sirve += (f'<p><a href="../repuestos/{TIPO_SLUG[tnom]}/">Ver todos los '
                  f'{html.escape(TIPO_PLURAL[tnom].lower())} →</a></p>')
    faq = preguntas(p, tnom)
    faq_html = ('<section class="wrap faq"><h2>Preguntas frecuentes</h2>'
                + "".join(f"<details><summary>{html.escape(a)}</summary><p>{html.escape(b)}</p></details>" for a, b in faq)
                + "</section>")
    ld_faq = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": a, "acceptedAnswer": {"@type": "Answer", "text": b}} for a, b in faq]},
        ensure_ascii=False)
    fotos = (p.get("fotos") or [p["foto"]])[:8]
    galeria = ""
    if len(fotos) > 1:
        galeria = ('<div class="galeria">' + "".join(
            f'<a href="{html.escape(grande(u))}" target="_blank" rel="noopener"><img src="{html.escape(u)}" alt="{t} — foto {i + 1}" loading="lazy"></a>'
            for i, u in enumerate(fotos[1:], 1)) + "</div>")
    otros = ""
    if hermanos:
        otros = (f'<section class="wrap relacionados"><h2>Otros repuestos para {html.escape(mods[0][0])}</h2>'
                 f'<div class="grilla">{"".join(tarjeta(h, 1) for h in hermanos[:8])}</div>'
                 f'<p><a href="../repuestos/{mods[0][1]}/">Ver todos los repuestos para {html.escape(mods[0][0])} →</a></p></section>')
    return f"""<!doctype html>
<html lang="es-AR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t} — Repuestolibre</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{url_pag}">
<meta property="og:title" content="{t}">
<meta property="og:image" content="{html.escape(grande(p['foto']))}">
<meta property="og:type" content="product">
<link rel="icon" href="../logo.svg" type="image/svg+xml">
<meta name="theme-color" content="#0F0F43">
<link rel="stylesheet" href="../style.css">
<script src="../medir.js" defer></script>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<script type="application/ld+json">{ld_miga}</script>
<script type="application/ld+json">{ld_faq}</script>
</head>
<body>
<header class="top">
  <div class="wrap top-in">
    <a class="logo" href="../"><img src="../logo.svg" alt="RL" width="62" height="23"><span>Repuestolibre</span></a>
    <a class="btn btn-ml" href="{TIENDA}" target="_blank" rel="noopener">Seguí la tienda en Mercado Libre</a>
  </div>
</header>
<div class="wrap">{miga(migas, 1)}</div>
<main class="wrap producto">
  <div class="producto-fotos"><img class="producto-foto" src="{html.escape(grande(p['foto']))}" alt="{t}">{galeria}</div>
  <div class="producto-info">
    <h1>{t}</h1>
    <div class="precio">{antes}{pesos(p['precio'])}</div>
    {opinion}
    <div class="tags">{tags}</div>
    <p>{d}</p>
    {sirve}
    <a class="btn btn-ml btn-grande" href="{html.escape(p['url'])}" rel="noopener">Comprar en Mercado Libre</a>
    <p class="nota">Vendemos sólo por Mercado Libre. Las preguntas se hacen en la publicación.</p>
    <p><a href="../repuestos/{MARCA_SLUG[p['grupo']]}/">← Ver todos los repuestos para {html.escape(MARCA_TITULO[p['grupo']])}</a></p>
  </div>
</main>
{faq_html}
{otros}
<footer class="pie"><div class="wrap"><span>© Repuestolibre · Capital Federal, Argentina</span><a href="../devoluciones.html">Cambios y devoluciones</a></div></footer>
</body>
</html>
"""


def item_feed(p):
    campos = [
        ("g:id", p["id"]),
        ("title", p["titulo"][:150]),
        ("description", descripcion(p)),
        ("link", f"{BASE}p/{p['id']}.html"),
        ("g:image_link", foto_google(p)),
        ("g:availability", "in_stock"),
        ("g:condition", "new"),
        ("g:price", f"{p['precio']:.2f} ARS"),
        ("g:brand", "RepuestoLibre"),
        *([("g:gtin", p["gtin"])] if p.get("gtin") else [("g:identifier_exists", "no")]),
        ("g:product_type", p["grupo"]),
    ]
    campos += [("g:additional_image_link", grande(u)) for u in (p.get("fotos") or [])[1:8]]
    if p.get("precio_antes") and p["precio_antes"] > p["precio"]:
        campos[7] = ("g:price", f"{p['precio_antes']:.2f} ARS")
        campos.append(("g:sale_price", f"{p['precio']:.2f} ARS"))
    cuerpo = "".join(f"<{k}>{xesc(str(v))}</{k}>" for k, v in campos)
    return f"<item>{cuerpo}</item>"


def ficha_hist(p):
    """Lo mínimo para saber a dónde mandar la página si el producto deja de estar."""
    t = tipo(p)[0]
    return {"titulo": p["titulo"], "grupo": p["grupo"], "modelos": [ms for _, ms in modelos(p)],
            "tipo": TIPO_SLUG.get(t) if t else None}


def pagina_baja(h, destino):
    """Página de algo que ya no está: redirige (meta refresh 0 + canonical) en vez de dar 404."""
    u = BASE + destino
    t = html.escape(h.get("titulo", "Repuesto"))
    return f"""<!doctype html>
<html lang="es-AR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t} · ya no está a la venta</title>
<meta http-equiv="refresh" content="0; url={u}">
<link rel="canonical" href="{u}">
</head>
<body>
<p>{t} ya no está a la venta. <a href="{u}">Ver repuestos parecidos</a>.</p>
</body>
</html>
"""


def main():
    datos = json.loads((RAIZ / "productos.json").read_text())
    prods = datos["productos"]
    assert len(prods) >= 50, f"muy pocos productos: {len(prods)}"

    carpeta = RAIZ / "p"
    if carpeta.exists():
        shutil.rmtree(carpeta)
    carpeta.mkdir()
    # equipos -> productos
    por_modelo = {}
    for p in prods:
        for mn, ms in modelos(p):
            por_modelo.setdefault(ms, (mn, p["grupo"], []))[2].append(p)
    nombres_tipo = [t[1] for t in TIPOS]
    orden_tit = lambda x: (nombres_tipo.index(tipo(x)[0]) if tipo(x)[0] else 99, x["titulo"])
    for p in prods:
        mods = modelos(p)
        hermanos = []
        if mods:
            hermanos = [h for h in sorted(por_modelo[mods[0][1]][2], key=orden_tit) if h["id"] != p["id"]]
        (carpeta / f"{p['id']}.html").write_text(pagina(p, hermanos))

    rep = RAIZ / "repuestos"
    if rep.exists():
        shutil.rmtree(rep)
    urls_extra = []
    for ms, (mn, g, ps) in por_modelo.items():
        (rep / ms).mkdir(parents=True)
        (rep / ms / "index.html").write_text(pagina_modelo(mn, ms, g, sorted(ps, key=orden_tit)))
        urls_extra.append(f"{BASE}repuestos/{ms}/")
    grupos = [g for g in ORDEN_GRUPOS if any(p["grupo"] == g for p in prods)]
    nav = []
    for g in grupos:
        ps = sorted([p for p in prods if p["grupo"] == g], key=orden_tit)
        mods = sorted(((mn, ms, len(pp)) for ms, (mn, gg, pp) in por_modelo.items() if gg == g),
                      key=lambda x: clave_modelo(x[0]))
        (rep / MARCA_SLUG[g]).mkdir(parents=True)
        (rep / MARCA_SLUG[g] / "index.html").write_text(pagina_marca(g, ps, mods))
        urls_extra.insert(0, f"{BASE}repuestos/{MARCA_SLUG[g]}/")
        enlaces = "".join(f'<a class="chip" href="repuestos/{ms}/">{html.escape(mn)}</a>' for mn, ms, _ in mods)
        nav.append(f'<div class="modelos-marca"><h3><a href="repuestos/{MARCA_SLUG[g]}/">{html.escape(cap(g))}</a> '
                   f'<small>({len(ps)})</small></h3><div class="chips modelos">{enlaces}</div></div>')

    # páginas por tipo de pieza (06/12/2026): /repuestos/modulos-de-pantalla/ ...
    por_tipo = {}
    for p in prods:
        n, _ = tipo(p)
        if n in TIPO_SLUG:
            por_tipo.setdefault(n, []).append(p)
    tipos_ok = [n for n in nombres_tipo if n in por_tipo]
    for n in tipos_ok:
        ts = TIPO_SLUG[n]
        assert not (rep / ts).exists(), f"choque de slug: {ts}"
        (rep / ts).mkdir(parents=True)
        (rep / ts / "index.html").write_text(pagina_tipo(n, sorted(por_tipo[n], key=lambda x: (ORDEN_GRUPOS.index(x["grupo"]), x["titulo"]))))
        urls_extra.insert(0, f"{BASE}repuestos/{ts}/")
    # páginas que existieron y ya no (10/12/2026): redirigen a la más parecida en vez de dar 404.
    # historial.json guarda cada URL que la web publicó alguna vez.
    hist_f = RAIZ / "historial.json"
    hist = json.loads(hist_f.read_text()) if hist_f.exists() else {}
    for p in prods:
        hist[f"p/{p['id']}.html"] = ficha_hist(p)
    for ms, (mn, g, _) in por_modelo.items():
        hist[f"repuestos/{ms}/"] = {"titulo": "Repuestos para " + mn, "grupo": g}
    for u in urls_extra:
        hist.setdefault(u[len(BASE):], {"titulo": "Repuestos"})
    vivas = {f"p/{p['id']}.html" for p in prods} | {u[len(BASE):] for u in urls_extra}
    slugs_tipo = {TIPO_SLUG[n] for n in tipos_ok}

    def destino(h):
        for ms in h.get("modelos") or []:
            if f"repuestos/{ms}/" in vivas:
                return f"repuestos/{ms}/"
        if h.get("tipo") in slugs_tipo:
            return f"repuestos/{h['tipo']}/"
        if h.get("grupo") in grupos:
            return f"repuestos/{MARCA_SLUG[h['grupo']]}/"
        return ""

    bajas = 0
    for url, h in hist.items():
        if url in vivas:
            continue
        arch = RAIZ / (url + "index.html" if url.endswith("/") else url)
        arch.parent.mkdir(parents=True, exist_ok=True)
        arch.write_text(pagina_baja(h, destino(h)))
        bajas += 1
    hist_f.write_text(json.dumps(dict(sorted(hist.items())), ensure_ascii=False, indent=1) + "\n")

    chips_tipo = "".join(f'<a class="chip" href="repuestos/{TIPO_SLUG[n]}/">{html.escape(TIPO_PLURAL[n])} <small>({len(por_tipo[n])})</small></a>'
                         for n in tipos_ok)
    modulos = sorted(por_tipo.get("Módulo de pantalla", []), key=lambda x: (ORDEN_GRUPOS.index(x["grupo"]), x["titulo"]))
    bloque_mod = ""
    if modulos:
        bloque_mod = ('<h2>Módulos de pantalla</h2><p class="sub">Incell y OLED para iPhone, Samsung y Motorola.</p>'
                      f'<div class="grilla">{"".join(tarjeta(p, 0) for p in modulos[:12])}</div>'
                      f'<p><a class="btn btn-ml" href="repuestos/modulos-de-pantalla/">Ver los {len(modulos)} módulos de pantalla</a></p>')
    nav.insert(0, f'{bloque_mod}<h2>Por tipo de repuesto</h2><div class="chips modelos">{chips_tipo}</div><h2>Por marca y modelo</h2>')

    # bloque estático en la portada, entre marcadores
    idx = RAIZ / "index.html"
    ih = idx.read_text()
    a, b = "<!-- MODELOS:INICIO -->", "<!-- MODELOS:FIN -->"
    assert a in ih and b in ih, "faltan los marcadores de modelos en index.html"
    bloque = (f'{a}\n<section id="modelos" class="bloque"><div class="wrap"><p class="kicker oscuro">Por modelo</p>'
              f'<h2>Repuestos por tipo, marca y modelo</h2>{"".join(nav)}</div></section>\n{b}')
    ih = ih[: ih.index(a)] + bloque + ih[ih.index(b) + len(b):]
    idx.write_text(ih)

    feed = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>'
        f"<title>Repuestolibre</title><link>{BASE}</link>"
        "<description>Repuestos para celulares y joysticks</description>\n"
        + "\n".join(item_feed(p) for p in prods)
        + "\n</channel></rss>\n"
    )
    (RAIZ / "feed.xml").write_text(feed)

    urls = [BASE, f"{BASE}tecnicos.html", f"{BASE}devoluciones.html"] + urls_extra + [f"{BASE}p/{p['id']}.html" for p in prods]
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(f"<url><loc>{u}</loc></url>" for u in urls)
        + "\n</urlset>\n"
    )
    (RAIZ / "sitemap.xml").write_text(sitemap)
    print(f"redirigidas: {bajas} · modelos: {len(por_modelo)} · marcas: {len(grupos)} · páginas: {len(prods)} · feed: {len(prods)} items · sitemap: {len(urls)} urls")


if __name__ == "__main__":
    main()
