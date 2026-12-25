#!/usr/bin/env python3
"""Bot de ventas del servicio: asistente de WhatsApp para bares.
AutoResponder: POST {"query":{"sender":..,"message":..,"chatId":..}}
-> {"replies":[{"message":"..."}]}. También formato Auto Reply.
"""
import json, os, re, unicodedata, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MENU = ("¡Hola! 👋 Soy el asistente de ventas.\n"
        "Creamos *automatizaciones para negocios*: asistentes de WhatsApp que responden solos a tus clientes, toman reservas y pedidos, enseñan tu carta o tus servicios y te avisan de todo.\n\n"
        "Escribe el número:\n"
        "1️⃣ Qué automatizaciones hacemos\n"
        "2️⃣ Precio\n"
        "3️⃣ Cómo funciona / qué necesito\n"
        "4️⃣ Quiero contratarlo\n"
        "5️⃣ Hablar con Jean\n"
        "6️⃣ *Prueba*: habla con la IA y hazle preguntas")

QUE_HACE = ("🤖 *Automatizaciones para tu negocio*\n"
            "Creamos asistentes de WhatsApp a medida de tu negocio:\n"
            "1️⃣ Responden solos a tus clientes, a cualquier hora.\n"
            "2️⃣ Enseñan tus servicios, tu carta o tus precios.\n"
            "3️⃣ Toman reservas y pedidos y te avisan.\n"
            "4️⃣ Para bares: además ponen la música que piden los clientes y toman reservas de mesa.\n"
            "5️⃣ Al terminar, piden las estrellas de Google.\n\n"
            "El dueño tiene su menú con PIN para cambiar precios y servicios y ver las reservas.\n\n"
            "Escribe *precio* o *servicios* para volver.")

PRECIO = ("💶 *Precio*\n"
          "• 100 € por crear el bot.\n"
          "• 20 € al mes por el mantenimiento: revisar cada mes que todo funcione, actualizar tus servicios, precios o carta, y añadir cosas nuevas si las necesitas.\n\n"
          "Por motivos de que no se puede controlar el WhatsApp de todas las personas en una sola plataforma, tendrás que pagar obligatoriamente la mensualidad de una aplicación externa, que gestionará y responderá por nosotros la respuesta automática de tu WhatsApp. Esa aplicación es AutoResponder para WhatsApp, cuesta 8,99 € al mes y la pagas tú directamente en tu teléfono.\n\n"
          "Escribe *contratar* si quieres que te lo deje funcionando.")

COMO = ("🛠️ *Cómo funciona*\n"
        "Necesitas:\n"
        "1. Una SIM con un número para el WhatsApp de tu negocio.\n"
        "2. Un teléfono Android con WhatsApp Business y AutoResponder para WhatsApp.\n"
        "3. Un ordenador o tablet en el negocio si tu automatización lo necesita.\n\n"
        "Yo te lo dejo todo configurado y funcionando.\n"
        "Escribe *precio* o *contratar*.")

CONTRATAR = ("✅ ¡Perfecto! Para contratarlo, dime:\n"
             "1. Nombre de tu negocio\n"
             "2. Tu nombre\n"
             "3. Un teléfono para llamarte\n\n"
             "Jean te contacta y te lo deja funcionando. El precio es 100 € por crearlo + 20 € al mes de mantenimiento.")

HABLAR = ("👤 Te paso con Jean. Déjame tu nombre, el nombre de tu negocio y tu teléfono, y te llama en cuanto pueda.\n"
          "Mientras tanto escribe *precio* si quieres ver cuánto cuesta.")

def normalizar(t):
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", " ", t).strip()

esperando = {}
historial = {}  # chat_id -> últimos mensajes, para pasarlos a la siguiente IA

SISTEMA = ("Eres el asistente de ventas de Jean. Vendes automatizaciones para negocios: asistentes de WhatsApp a medida que responden solos a los clientes, enseñan servicios, carta o precios, toman reservas y pedidos y avisan al negocio, y al terminar piden las estrellas de Google. Para bares, además, ponen la música que piden los clientes y toman reservas de mesa. El dueño tiene menú con PIN. Precio: 100 € por "
           "crearlo + 20 € al mes de mantenimiento. Aparte, el cliente "
           "paga AutoResponder para WhatsApp, 8,99 € al mes en su "
           "teléfono, porque no se puede controlar el WhatsApp de todas "
           "las personas en una sola plataforma. Necesita una SIM para "
           "el WhatsApp del bar, un Android con WhatsApp Business y la "
           "aplicación de música abierta en el bar. Jean lo deja todo "
           "configurado. Responde corto, en español, sin inventar precios "
           "ni servicios que no estén aquí. Si quieren contratar, pide "
           "nombre del negocio, su nombre y un teléfono.")

def _post(url, datos, cabeceras):
    req = urllib.request.Request(
        url, data=json.dumps(datos).encode(),
        headers={"Content-Type": "application/json", **cabeceras})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read())

def ia_gemini(mensajes):
    clave = os.environ.get("GEMINI_API_KEY", "")
    if not clave:
        raise RuntimeError("sin clave")
    texto = SISTEMA + "\n\n" + "\n".join(mensajes)
    d = _post("https://generativelanguage.googleapis.com/v1beta/models/"
              "gemini-flash-latest:generateContent",
              {"contents": [{"parts": [{"text": texto}]}]},
              {"x-goog-api-key": clave})
    return d["candidates"][0]["content"]["parts"][0]["text"].strip()

def ia_openai_compatible(url, clave, modelo, mensajes):
    if not clave:
        raise RuntimeError("sin clave")
    d = _post(url, {"model": modelo, "messages": [
        {"role": "system", "content": SISTEMA}] + [
        {"role": "user", "content": m} for m in mensajes]},
        {"Authorization": "Bearer " + clave})
    return d["choices"][0]["message"]["content"].strip()

def ia_groq(mensajes):
    return ia_openai_compatible(
        "https://api.groq.com/openai/v1/chat/completions",
        os.environ.get("GROQ_API_KEY", ""),
        "llama-3.3-70b-versatile", mensajes)

def ia_openrouter(mensajes):
    return ia_openai_compatible(
        "https://openrouter.ai/api/v1/chat/completions",
        os.environ.get("OPENROUTER_API_KEY", ""),
        "meta-llama/llama-3.3-70b-instruct:free", mensajes)

def ia_cerebras(mensajes):
    return ia_openai_compatible(
        "https://api.cerebras.ai/v1/chat/completions",
        os.environ.get("CEREBRAS_API_KEY", ""),
        "llama-3.3-70b", mensajes)

def responder_ia(chat_id, mensaje):
    """Gemini primero; si se acaban sus respuestas o falla, Groq, y
    luego OpenRouter, pasándole la conversación a la siguiente."""
    historial.setdefault(chat_id, []).append("Cliente: " + mensaje)
    historial[chat_id] = historial[chat_id][-10:]
    for ia in (ia_gemini, ia_groq, ia_openrouter, ia_cerebras):
        try:
            texto = ia(historial[chat_id])
            if texto:
                historial[chat_id].append("Asistente: " + texto)
                return texto
        except Exception:
            continue
    return None

en_prueba = set()

PRUEBA = ("🧪 *Prueba: habla con la IA*\n"
          "Pregúntame lo que quieras, como si hablaras con una IA de verdad. "
          "Así respondería el asistente de tu negocio a tus clientes.\n\n"
          "Escribe *salir* para volver al menú.")

def responder(mensaje, chat_id, sender=""):
    msg = normalizar(mensaje)
    if chat_id in en_prueba:
        if msg in ("salir", "servicios", "inicio", "menu", "volver", "0"):
            en_prueba.discard(chat_id)
            esperando[chat_id] = True
            return [MENU]
        texto_ia = responder_ia(chat_id, mensaje)
        if texto_ia:
            return [texto_ia]
        return ["Ahora mismo la IA de prueba no está disponible. "
                "Escribe *salir* para volver al menú o *5* para hablar con Jean."]
    if msg in ("6", "prueba", "probar", "hablar con la ia", "hablar con ia"):
        en_prueba.add(chat_id)
        esperando[chat_id] = False
        return [PRUEBA]
    if msg in ("servicios", "inicio", "menu", "volver", "0", "hola",
               "buenas", "buenos dias", "buenas tardes", "buenas noches") \
            or "que ofreces" in msg or "que vendes" in msg:
        esperando[chat_id] = True
        return [MENU]
    if esperando.get(chat_id) and msg in ("1", "2", "3", "4", "5"):
        esperando[chat_id] = False
        return [{"1": QUE_HACE, "2": PRECIO, "3": COMO,
                 "4": CONTRATAR, "5": HABLAR}[msg]]
    texto_ia = responder_ia(chat_id, mensaje)
    if texto_ia:
        return [texto_ia]
    if re.search(r"\b(precio|cuesta|vale|cuanto)\b", msg):
        return [PRECIO]
    if re.search(r"\b(contratar|quiero|comprar|me interesa)\b", msg):
        return [CONTRATAR]
    if re.search(r"\b(como funciona|que necesito|requisitos)\b", msg):
        return [COMO]
    if re.search(r"\b(jean|persona|humano|llamar|hablar)\b", msg):
        return [HABLAR]
    if re.search(r"\b(musica|cancion|reserva|carta|menu del dia|bot)\b", msg):
        return [QUE_HACE]
    if re.search(r"\b(gracias|adios|hasta luego)\b", msg):
        return ["¡Gracias a ti! 🍻 Escribe *servicios* cuando quieras verlo otra vez."]
    esperando[chat_id] = True
    return [MENU]

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/debug-ia"):
            salida = {}
            for nombre, ia in (("gemini", ia_gemini), ("groq", ia_groq),
                               ("openrouter", ia_openrouter),
                               ("cerebras", ia_cerebras)):
                try:
                    salida[nombre] = ia(["Cliente: Di solo: hola"])[:80]
                except Exception as e:
                    salida[nombre] = type(e).__name__ + ": " + str(e)[:200]
            return self._json(200, salida)
        self._json(200, {"ok": True, "bot": "ventas-servicio"})

    def do_POST(self):
        try:
            largo = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(largo) or b"{}")
        except Exception:
            data = {}
        if "senderMessage" in data or "senderMesage" in data:
            sender = str(data.get("senderName") or "")
            textos = responder(data.get("senderMessage")
                               or data.get("senderMesage") or "",
                               sender, sender)
            return self._json(200, {"data": [{"message": t} for t in textos]})
        query = data.get("query") or {}
        sender = str(query.get("sender") or "")
        textos = responder(query.get("message", ""),
                           str(query.get("chatId") or sender), sender)
        self._json(200, {"replies": [{"message": t} for t in textos]})

    def _json(self, codigo, obj):
        cuerpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    puerto = int(os.environ.get("PORT", "8793"))
    print(f"Bot de ventas escuchando en el puerto {puerto}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", puerto), Handler).serve_forever()
