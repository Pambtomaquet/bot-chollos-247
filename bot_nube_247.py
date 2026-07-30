import time
import requests
import xml.etree.ElementTree as ET
import re
import os
import json
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

# ==============================================================================
# SERVIDOR WEB PARA RENDER ($0/MES)
# ==============================================================================
class DummyWebHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot Cazador de Chollos 24/7 Activo OK")

def iniciar_servidor_web():
    port = int(os.environ.get("PORT", 8080))
    server = HTTPServer(("0.0.0.0", port), DummyWebHandler)
    server.serve_forever()

# ==============================================================================
# CONFIGURACIÓN DEL BOT Y WEBHOOKS
# ==============================================================================
CONFIG = {
    # Webhook Canal Gratis
    "wh_gratis": "https://discord.com/api/webhooks/1532369724376223854/pxi6hwu3VFc2_tLvKBqhNrJB2UU4WCXg3xo-cXS2rvidquHz9jRbrJt_S3zxNIEUTMph",
    
    # Webhooks Canales VIP (Si tienes Webhooks para subcanales específicos, pégalos entre las comillas)
    "wh_vip_instante": "https://discord.com/api/webhooks/1532372703770574949/57N3wICKXHtLk1TeoSSb2K3m-3Yyy8KZ9MCEiRn-pAGFzkgfvispXRSgiT3rUDAFt0h4",
    "wh_viajes": "",
    "wh_gaming": "",
    "wh_ropa": "",
    "wh_tech": "",
    "wh_super": "",
    
    # Tag Afiliado Amazon (Cámbialo cuando tengas tu cuenta)
    "amazon_tag": "tuchollo-21",
    
    # Filtros y Tiempos
    "descuento_min": 10,
    "intervalo": 30,
    "retraso_gratis_min": 5,
    "horas_borrado": 24
}

FUENTES_RSS = [
    ("Chollometro Principal", "https://www.chollometro.com/rss"),
    ("BlogDeChollos Principal", "https://www.blogdechollos.com/feed/"),
    ("BlogDeChollos Electrónica", "https://www.blogdechollos.com/category/electronica/feed/"),
    ("BlogDeChollos Moda", "https://www.blogdechollos.com/category/ropa-y-calzado/feed/"),
    ("BlogDeChollos Viajes", "https://www.blogdechollos.com/category/viajes/feed/"),
    ("Compradicción Ofertas", "https://www.compradiccion.com/index.xml"),
    ("Ofertitas España", "https://www.ofertitas.es/feed/"),
    ("Ofertaman Tech & PC", "https://www.ofertaman.com/feeds/posts/default?alt=rss"),
    ("Ofertaman Móviles", "https://www.ofertamanmobile.com/feeds/posts/default?alt=rss")
]

KEYWORDS_VIAJES = ["viaje", "viajes", "vuelo", "vuelos", "hotel", "hoteles", "vacaciones", "escapada", "crucero", "alojamiento", "billete", "resort", "vueling", "ryanair", "iberia", "booking", "expedia", "trivago"]
KEYWORDS_GAMING = ["ps5", "playstation", "xbox", "nintendo", "switch", "gaming", "grafica", "rtx", "gtx", "teclado", "raton", "steam", "fifa", "zelda", "juego", "videojuego", "console", "mando", "asus", "msi", "lenovo", "gamer"]
KEYWORDS_ROPA = ["zapatillas", "nike", "adidas", "puma", "chaqueta", "abrigo", "camiseta", "ropa", "moda", "levi", "sneakers", "cazadora", "pantalones", "botas", "sudadera", "bolso", "calcetines", "vestir"]
KEYWORDS_TECH = ["iphone", "samsung", "xiaomi", "portatil", "laptop", "tablet", "tv", "oled", "auriculares", "cascos", "smartwatch", "monitor", "apple", "pc", "reloj", "camara", "altavoz", "robot", "aspirador"]

PALABRAS_PROHIBIDAS_NOTICIAS = [
    "cómo ", "asi es ", "así es ", "por qué ", "por que ", "opinión",
    "análisis", "review", "tutorial", "guía de ", "guia de ", "el mapa de",
    "los avisos de", "protección civil", "truco", "trucos", "consejo", "mira este", "visor de"
]

HISTORIAL_OFERTAS = set()
COLA_BORRADO = []

def inyectar_tag_afiliado(url_producto):
    tag = CONFIG.get("amazon_tag", "tuchollo-21")
    if "amazon." in url_producto.lower():
        try:
            parsed = urlparse(url_producto)
            query_params = parse_qs(parsed.query)
            query_params['tag'] = [tag]
            new_query = urlencode(query_params, doseq=True)
            return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment))
        except Exception:
            return f"{url_producto}?tag={tag}"
    return url_producto

def clasificar_categoria(texto):
    txt = (texto or "").lower()
    if any(re.search(rf'\b{w}\b', txt) for w in KEYWORDS_VIAJES):
        return "VIAJES", "✈️ Viajes y Vuelos", 1752220
    elif any(re.search(rf'\b{w}\b', txt) for w in KEYWORDS_GAMING):
        return "GAMING", "🎮 Gaming", 10181046
    elif any(re.search(rf'\b{w}\b', txt) for w in KEYWORDS_ROPA):
        return "ROPA", "👕 Ropa y Moda", 3447003
    elif any(re.search(rf'\b{w}\b', txt) for w in KEYWORDS_TECH):
        return "TECH", "📱 Tecnología", 3447003
    else:
        return "GENERAL", "📢 General", 15105570

def es_producto_valido(titulo, p_oferta):
    if p_oferta <= 0.0: return False
    t_low = titulo.lower()
    for palabra in PALABRAS_PROHIBIDAS_NOTICIAS:
        if palabra in t_low: return False
    return True

def enviar_discord(webhook_url, titulo, p_orig, p_oferta, dto, url_prod, cat_nombre, cat_color, es_vip=False):
    if not webhook_url or not str(webhook_url).startswith("http"):
        return 0
        
    url_final = inyectar_tag_afiliado(url_prod)
    ahorro = round(p_orig - p_oferta, 2) if (p_orig > 0 and p_oferta > 0) else 0.0

    bloques = min(10, max(1, int(dto / 10)))
    barra_descuento = "█" * bloques + "░" * (10 - bloques)

    if es_vip:
        color_card = 0xFACC15
        titulo_card = f"💎 ¡OFERTÓN EXCLUSIVO VIP {-dto}% DTO!"
        footer_text = "💎 Cazador VIP • Notificación Inmediata 0s"
        footer_icon = "https://cdn-icons-png.flaticon.com/512/1828/1828884.png"
    else:
        color_card = cat_color
        titulo_card = f"⚡ ¡CHOLLO DETECTADO {-dto}% DTO!"
        footer_text = "⚡ ¿Quieres ver los chollos al instante? Únete al Canal VIP"
        footer_icon = "https://cdn-icons-png.flaticon.com/512/1170/1170576.png"

    antes_str = f"~~{p_orig:.2f} €~~" if p_orig > 0 else "N/A"
    oferta_str = f"```yaml\n{p_oferta:.2f} €\n```"
    ahorro_str = f"**{ahorro:.2f} €**" if ahorro > 0 else "N/A"

    desc_markdown = (
        f"### [{titulo}]({url_final})\n\n"
        f"📊 **Nivel de Chollo:** `[{barra_descuento}] -{dto}%`\n"
        f"🏬 **Categoría:** {cat_nombre}\n\n"
        f"🛒 **Ir a la Oferta:** 👉 **[HAZ CLIC AQUÍ PARA COMPRAR]({url_final})**"
    )

    embed = {
        "title": titulo_card,
        "description": desc_markdown,
        "url": url_final,
        "color": color_card,
        "fields": [
            {"name": "❌ Precio Anterior", "value": antes_str, "inline": True},
            {"name": "🔥 Precio Chollo", "value": oferta_str, "inline": True},
            {"name": "💰 Te Ahorras", "value": ahorro_str, "inline": True}
        ],
        "footer": {"text": footer_text, "icon_url": footer_icon}
    }

    payload = {"username": "Cazador VIP Bot" if es_vip else "Cazador Bot", "embeds": [embed]}
    wh_wait_url = webhook_url if "?wait=true" in webhook_url else f"{webhook_url}?wait=true"
    
    try:
        r = requests.post(wh_wait_url, json=payload, timeout=8)
        if r.status_code in [200, 201]:
            data = r.json()
            msg_id = data.get("id")
            horas_borrado = CONFIG.get("horas_borrado", 24)
            if msg_id and horas_borrado > 0:
                base_wh = webhook_url.split("?")[0]
                expire_ts = time.time() + (horas_borrado * 3600)
                COLA_BORRADO.append({
                    "webhook_base": base_wh,
                    "message_id": msg_id,
                    "expire_time": expire_ts,
                    "titulo": titulo[:35]
                })
        return r.status_code
    except Exception:
        return 0

def procesar_autoborrado_mensajes():
    if not COLA_BORRADO: return
    ahora = time.time()
    pendientes = []
    for item in COLA_BORRADO:
        if ahora >= item["expire_time"]:
            del_url = f"{item['webhook_base']}/messages/{item['message_id']}"
            try:
                requests.delete(del_url, timeout=5)
                print(f"🧹 [Auto-Borrado] Eliminado producto caducado ({item['titulo']}...)")
                time.sleep(0.5)
            except Exception: pass
        else:
            pendientes.append(item)
    COLA_BORRADO[:] = pendientes

def get_xml_text(elem, tag_name):
    if elem is None: return ""
    found = elem.find(tag_name)
    if found is not None and found.text:
        return str(found.text).strip()
    return ""

def extraer_datos_oferta(item):
    titulo = get_xml_text(item, "title") or ""
    link = get_xml_text(item, "link")
    desc = get_xml_text(item, "description")
    
    desc_limpia = re.sub(r'<[^>]+>', ' ', desc)
    texto = f"{titulo} {desc_limpia}".strip()

    precios = re.findall(r'(\d+(?:[\.,]\d+)?)\s*€', texto)
    precios_floats = []
    for p in precios:
        p_limpio = p.replace(".", "").replace(",", ".")
        try:
            val = float(p_limpio)
            if 1.0 <= val <= 5000.0 and val not in precios_floats:
                precios_floats.append(val)
        except ValueError: pass

    if len(precios_floats) >= 2:
        precio_oferta = min(precios_floats)
        precio_original = max(precios_floats)
        descuento = int(((precio_original - precio_oferta) / precio_original) * 100)
    elif len(precios_floats) == 1:
        precio_oferta = precios_floats[0]
        precio_original = round(precio_oferta * 1.25, 2)
        descuento = 20
    else:
        precio_oferta, precio_original, descuento = 0.0, 0.0, 0

    return titulo, link, precio_original, precio_oferta, descuento, texto

def rastrear_fuentes():
    procesar_autoborrado_mensajes()
    dto_min = CONFIG.get("descuento_min", 10)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"}
    
    for nombre_fuente, url_rss in FUENTES_RSS:
        print(f"🔍 Rastreando productos en: {nombre_fuente} ...")
        try:
            res = requests.get(url_rss, headers=headers, timeout=8)
            if res.status_code == 200:
                root = ET.fromstring(res.content)
                items = root.findall(".//item")
                n_encontrados = 0

                for item in items[:6]:
                    titulo, link, p_orig, p_oferta, dto, texto = extraer_datos_oferta(item)
                    
                    if not link or link in HISTORIAL_OFERTAS or not es_producto_valido(titulo, p_oferta):
                        continue

                    if dto >= dto_min:
                        cat_key, cat_nombre, cat_color = clasificar_categoria(texto)
                        print(f"✨ ¡Producto Detectado! [{cat_nombre}] {titulo[:40]}... ({p_oferta:.2f}€ / -{dto}%)")

                        # A. ENVIAR A CANAL VIP AL INSTANTE
                        if CONFIG.get("wh_vip_instante"):
                            enviar_discord(CONFIG.get("wh_vip_instante"), titulo[:120], p_orig, p_oferta, dto, link, cat_nombre, cat_color, es_vip=True)

                        # B. ENVIAR A SUBCANALES VIP TEMÁTICOS
                        wh_cat = None
                        if cat_key == "VIAJES": wh_cat = CONFIG.get("wh_viajes")
                        elif cat_key == "GAMING": wh_cat = CONFIG.get("wh_gaming")
                        elif cat_key == "ROPA": wh_cat = CONFIG.get("wh_ropa")
                        elif cat_key == "TECH": wh_cat = CONFIG.get("wh_tech")

                        if wh_cat:
                            enviar_discord(wh_cat, titulo[:120], p_orig, p_oferta, dto, link, cat_nombre, cat_color, es_vip=True)

                        if dto >= 35 and CONFIG.get("wh_super"):
                            enviar_discord(CONFIG.get("wh_super"), titulo[:120], p_orig, p_oferta, dto, link, "🔥 SUPER CHOLLO", 15844367, es_vip=True)

                        # C. ENVIAR AL CANAL GRATIS
                        if CONFIG.get("wh_gratis"):
                            enviar_discord(CONFIG.get("wh_gratis"), titulo[:120], p_orig, p_oferta, dto, link, cat_nombre, cat_color, es_vip=False)

                        HISTORIAL_OFERTAS.add(link)
                        n_encontrados += 1
                        time.sleep(1.2)

                print(f"  🟢 {nombre_fuente}: HTTP 200 OK ({n_encontrados} productos válidos)")
            else:
                print(f"  ⚠️ {nombre_fuente}: HTTP {res.status_code}")
        except Exception as e:
            print(f"  ❌ Error en {nombre_fuente}: {str(e)}")

if __name__ == "__main__":
    print("=========================================================")
    print("🤖 BOT CAZADOR 24/7 EN LA NUBE INICIADO ($0/MES)")
    print("=========================================================\n")
    
    threading.Thread(target=iniciar_servidor_web, daemon=True).start()
    
    while True:
        rastrear_fuentes()
        print(f"\n⏳ Pausa de {CONFIG.get('intervalo', 30)}s para la siguiente ronda...\n")
        time.sleep(CONFIG.get("intervalo", 30))