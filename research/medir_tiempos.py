"""
MaiZap - Medición de tiempos de respuesta (componente de Probabilidad y Estadística)

Qué hace:
  1. Crea dos usuarios de prueba en MaiZap (a través del servidor Go, que registra en FastAPI).
  2. Repite N veces las operaciones principales y mide cuánto tarda cada una:
       login (iniciar sesión), enviar (correo), bandeja (ver inbox), leer (abrir un correo)
  3. Guarda cada medición en un CSV (datos crudos).
  4. Calcula por operación: media, mediana, moda, tabla de frecuencias e histograma.

Solo usa la biblioteca estándar de Python. Si tiene matplotlib instalado, además
guarda los histogramas como imágenes PNG.

Uso (con el servidor Go y FastAPI encendidos):
  python medir_tiempos.py --servidor http://127.0.0.1:8080 --n 30 --sede A

  Entre sedes, desde una laptop de la Sede B:
  python medir_tiempos.py --servidor http://10.10.20.2:8080 --n 30 --sede B
"""

import argparse
import csv
import json
import math
import os
import statistics
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime

OPERACIONES = ["login", "enviar", "bandeja", "leer"]
UMBRAL_MS = {"login": 2000, "enviar": 1000, "bandeja": 1000, "leer": 1000}  # RNF-01


def peticion(base, metodo, ruta, cuerpo=None, token=None):
    """Hace una petición HTTP y devuelve (codigo, datos, tiempo_ms)."""
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    req = urllib.request.Request(base + ruta, data=datos, method=metodo)
    req.add_header("Accept", "application/json")
    if datos is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            cuerpo_resp = resp.read()
            codigo = resp.status
    except urllib.error.HTTPError as e:
        cuerpo_resp = e.read()
        codigo = e.code
    fin = time.perf_counter()
    try:
        respuesta = json.loads(cuerpo_resp or b"{}")
    except json.JSONDecodeError:
        respuesta = {}
    return codigo, respuesta.get("data"), (fin - inicio) * 1000


def registrar(base, nombre, correo, clave, sede):
    codigo, _, _ = peticion(base, "POST", "/api/v1/users", {
        "name": nombre, "email": correo, "password": clave,
        "site": sede, "area": "Pruebas",
    })
    if codigo not in (201, 409):
        raise SystemExit(f"No se pudo registrar {correo} (HTTP {codigo}). ¿Están encendidos el servidor Go y FastAPI?")


def login(base, correo, clave):
    codigo, datos, ms = peticion(base, "POST", "/api/v1/sessions", {"email": correo, "password": clave})
    token = datos.get("token") if (codigo == 201 and datos) else None
    return codigo, token, ms


def medir(base, n, sede):
    marca = datetime.now().strftime("%m%d%H%M%S")
    clave = "Prueba2026*"
    remitente = f"prueba.a{marca}@maizap.com"
    destinatario = f"prueba.b{marca}@maizap.com"
    registrar(base, "Prueba Remitente", remitente, clave, sede)
    registrar(base, "Prueba Destinatario", destinatario, clave, sede)

    # Nota: las sesiones se cierran solo al final. Si se cierra sesión y se vuelve a iniciar
    # en el mismo segundo, FastAPI emite un token idéntico (iat/exp en segundos) y Go lo
    # rechaza porque ya está en su lista de tokens revocados.
    filas = []
    tokens = []
    for i in range(1, n + 1):
        ahora = lambda: datetime.now().isoformat(timespec="seconds")

        codigo, token_a, ms = login(base, remitente, clave)
        filas.append({"repeticion": i, "operacion": "login", "tiempo_ms": round(ms, 2), "codigo_http": codigo, "sede": sede, "fecha_hora": ahora()})
        if not token_a:
            raise SystemExit(f"El inicio de sesión falló (HTTP {codigo}). Revise la contraseña o el bloqueo por intentos.")

        codigo, datos, ms = peticion(base, "POST", "/api/v1/messages",
                                     {"to": [destinatario], "subject": f"Prueba {i}", "body": f"Mensaje de prueba número {i}"},
                                     token_a)
        filas.append({"repeticion": i, "operacion": "enviar", "tiempo_ms": round(ms, 2), "codigo_http": codigo, "sede": sede, "fecha_hora": ahora()})
        id_mensaje = datos.get("id") if datos else None

        _, token_b, _ = login(base, destinatario, clave)
        codigo, _, ms = peticion(base, "GET", "/api/v1/mailbox/inbox", token=token_b)
        filas.append({"repeticion": i, "operacion": "bandeja", "tiempo_ms": round(ms, 2), "codigo_http": codigo, "sede": sede, "fecha_hora": ahora()})

        if id_mensaje:
            codigo, _, ms = peticion(base, "GET", f"/api/v1/messages/{id_mensaje}", token=token_b)
            filas.append({"repeticion": i, "operacion": "leer", "tiempo_ms": round(ms, 2), "codigo_http": codigo, "sede": sede, "fecha_hora": ahora()})

        tokens.extend([token_a, token_b])

    for t in set(tok for tok in tokens if tok):
        peticion(base, "DELETE", "/api/v1/sessions/current", token=t)
    return filas


def tabla_frecuencias(valores):
    """Tabla con k clases según la regla de Sturges: k = 1 + 3,322·log10(n)."""
    n = len(valores)
    k = max(1, round(1 + 3.322 * math.log10(n)))
    minimo, maximo = min(valores), max(valores)
    ancho = (maximo - minimo) / k if maximo > minimo else 1
    tabla, acumulada = [], 0
    for c in range(k):
        li = minimo + c * ancho
        ls = li + ancho
        if c == k - 1:
            f = sum(1 for v in valores if li <= v <= ls)
        else:
            f = sum(1 for v in valores if li <= v < ls)
        acumulada += f
        tabla.append({"clase": f"[{li:.2f} - {ls:.2f}{']' if c == k - 1 else ')'}",
                      "marca": (li + ls) / 2, "f": f, "fr": f / n, "F": acumulada})
    return tabla


def analizar(filas, carpeta):
    resumen = []
    for op in OPERACIONES:
        valores = [f["tiempo_ms"] for f in filas if f["operacion"] == op and 200 <= f["codigo_http"] < 300]
        if not valores:
            continue
        redondeados = [round(v) for v in valores]
        conteo = Counter(redondeados)
        mayor = max(conteo.values())
        modas = sorted(v for v, c in conteo.items() if c == mayor)
        tabla = tabla_frecuencias(valores)
        clase_modal = max(tabla, key=lambda t: t["f"])
        cumple = sum(1 for v in valores if v < UMBRAL_MS[op])

        resumen.append({
            "operacion": op, "n": len(valores),
            "media_ms": round(statistics.mean(valores), 2),
            "mediana_ms": round(statistics.median(valores), 2),
            "moda_ms": ", ".join(str(m) for m in modas) + (" (sin repeticiones)" if mayor == 1 else ""),
            "clase_modal": clase_modal["clase"],
            "minimo_ms": round(min(valores), 2), "maximo_ms": round(max(valores), 2),
            "umbral_ms": UMBRAL_MS[op], "cumplen_umbral_pct": round(100 * cumple / len(valores), 1),
        })

        print(f"\n=== {op.upper()} (n = {len(valores)}) ===")
        print(f"Media: {resumen[-1]['media_ms']} ms | Mediana: {resumen[-1]['mediana_ms']} ms | Moda: {resumen[-1]['moda_ms']} ms")
        print(f"Clase modal: {clase_modal['clase']} ms | Cumplen el umbral de {UMBRAL_MS[op]} ms: {resumen[-1]['cumplen_umbral_pct']} %")
        print(f"{'Clase (ms)':<24}{'f':>4}{'fr':>8}{'F':>5}  Histograma")
        for t in tabla:
            print(f"{t['clase']:<24}{t['f']:>4}{t['fr']:>8.2%}{t['F']:>5}  {'█' * t['f']}")

        with open(os.path.join(carpeta, f"tabla_frecuencias_{op}.csv"), "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["Clase (ms)", "Marca de clase", "Frecuencia absoluta (f)", "Frecuencia relativa (fr)", "Frecuencia acumulada (F)"])
            for t in tabla:
                w.writerow([t["clase"], round(t["marca"], 2), t["f"], round(t["fr"], 4), t["F"]])

        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            bordes = [float(t["clase"].strip("[]()").split(" - ")[0]) for t in tabla] + [max(valores)]
            plt.figure(figsize=(7, 4))
            plt.hist(valores, bins=bordes, edgecolor="black")
            plt.title(f"Histograma de tiempos de respuesta: {op} (n = {len(valores)})")
            plt.xlabel("Tiempo de respuesta (ms)")
            plt.ylabel("Frecuencia")
            plt.tight_layout()
            plt.savefig(os.path.join(carpeta, f"histograma_{op}.png"), dpi=150)
            plt.close()
        except ImportError:
            pass

    with open(os.path.join(carpeta, "resumen.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(resumen[0].keys()))
        w.writeheader()
        w.writerows(resumen)
    return resumen


def main():
    p = argparse.ArgumentParser(description="Mide los tiempos de respuesta de MaiZap")
    p.add_argument("--servidor", default="http://127.0.0.1:8080", help="URL del servidor Go")
    p.add_argument("--n", type=int, default=30, help="repeticiones por operación (recomendado: 30 o más)")
    p.add_argument("--sede", default="A", choices=["A", "B"], help="sede desde la que se mide")
    p.add_argument("--salida", default="resultados", help="carpeta donde se guardan los archivos")
    a = p.parse_args()

    carpeta = os.path.join(a.salida, datetime.now().strftime("%Y%m%d_%H%M%S") + f"_sede{a.sede}")
    os.makedirs(carpeta, exist_ok=True)
    print(f"Midiendo contra {a.servidor} · {a.n} repeticiones · sede {a.sede} ...")

    filas = medir(a.servidor.rstrip("/"), a.n, a.sede)
    with open(os.path.join(carpeta, "datos_crudos.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0].keys()))
        w.writeheader()
        w.writerows(filas)

    analizar(filas, carpeta)
    print(f"\nArchivos guardados en: {os.path.abspath(carpeta)}")


if __name__ == "__main__":
    main()
