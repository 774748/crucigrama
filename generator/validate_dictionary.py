#!/usr/bin/env python3
"""
Valida el diccionario español completo usando la API de Claude.

Toma diccionario_espanol.txt, filtra heurísticamente las palabras evidentemente
raras, y luego manda el resto a Claude en lotes grandes para que marque cuáles
son palabras "buenas" para un crucigrama (conocidas, no demasiado oscuras).

Resultado: whitelist.txt con solo las palabras validadas.

A partir de aquí, generate_grid.py usará SOLO esa whitelist.

ESTO SE EJECUTA UNA SOLA VEZ. Coste estimado: ~$1, ~15 minutos.
"""

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

try:
    from anthropic import Anthropic
except ImportError:
    print("[error] pip install anthropic")
    sys.exit(1)


# ---------- CONFIG ----------
DICT_FILE = Path(__file__).parent / "diccionario_espanol.txt"
WHITELIST = Path(__file__).parent / "whitelist.txt"
PROGRESO = Path(__file__).parent / "whitelist_progreso.json"

MODEL = "claude-haiku-4-5-20251001"
BATCH_SIZE = 400   # palabras por llamada
MIN_LEN = 3
MAX_LEN = 12


SYSTEM = """Eres un lexicógrafo del español que ayuda a curar el vocabulario válido para un crucigrama de periódico (estilo El País).

Tarea: para cada palabra que te pase, decide si es VÁLIDA o NO según estos criterios.

ES VÁLIDA una palabra si cumple TODAS:
- Es una palabra real del español (España o Latinoamérica), reconocible para un hablante culto.
- Tiene una definición que un crucigrama de periódico podría usar.
- No es excesivamente técnica, dialectal, arcaica o de uso muy marginal.

NO ES VÁLIDA si:
- No reconoces la palabra o no estás seguro de su significado.
- Es una forma flexiva extremadamente rara (subjuntivos arcaicos, formas verbales muy poco usadas).
- Es claramente errata, neologismo no consolidado o palabra fabricada.
- Es un nombre propio o topónimo poco conocido.
- Es un tecnicismo muy especializado (química avanzada, biología, etc.).

ACEPTA con normalidad:
- Sustantivos, verbos y adjetivos comunes y sus formas habituales (plurales, conjugaciones frecuentes).
- Palabras del español americano de uso reconocido (poroto, ahorita, chamba, guagua...).
- Cultismos razonables (efímero, ubérrimo, palabras de la RAE de uso culto).
- Palabras coloquiales reales pero no vulgares.

Devuelve SOLO un JSON con esta estructura, sin texto fuera:
{"valid": [1, 3, 5, ...]}

Donde la lista contiene los IDs de las palabras que SON VÁLIDAS. Las que no incluyas se considerarán inválidas. Sé razonablemente generoso: si dudas pero tiene pinta de palabra real, inclúyela."""


# ---------- HEURÍSTICA PREVIA ----------
def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s)
                   if unicodedata.category(c) != 'Mn')

def normalize(w):
    s = strip_accents(w.upper().strip())
    return ''.join(c for c in s if c.isalpha())

def pasa_heuristica(w):
    """Filtra palabras que claramente son basura sin gastar IA."""
    if not (MIN_LEN <= len(w) <= MAX_LEN): return False
    # Más de 3 consonantes seguidas: sospechoso
    consonantes = "BCDFGHJKLMNÑPQRSTVWXYZ"
    cuenta = 0
    for c in w:
        if c in consonantes:
            cuenta += 1
            if cuenta > 3: return False
        else:
            cuenta = 0
    # Más de 2 vocales iguales seguidas (poco común)
    if re.search(r'([AEIOU])\1\1', w): return False
    # Combinaciones de letras imposibles en español
    malos = ['CW', 'CK', 'WH', 'SH', 'TH', 'CH' + 'X', 'KW']
    for m in malos:
        if m in w: return False
    return True


# ---------- VALIDACIÓN CON IA ----------
def validar_lote(client, palabras, intentos=3):
    """Pasa un lote a la IA. Devuelve set de palabras válidas."""
    lineas = [f"{i+1}. {w}" for i, w in enumerate(palabras)]
    user_msg = (
        f"Valida estas {len(palabras)} palabras españolas para un crucigrama. "
        f"Devuelve SOLO el JSON {{\"valid\": [ids]}} con los números de las VÁLIDAS:\n\n"
        + "\n".join(lineas)
    )
    last = None
    for intento in range(intentos):
        try:
            res = client.messages.create(
                model=MODEL,
                max_tokens=4096,
                system=SYSTEM,
                messages=[{"role": "user", "content": user_msg}],
            )
            txt = res.content[0].text.strip()
            if txt.startswith("```"):
                txt = txt.split("```", 2)[1]
                if txt.startswith("json"): txt = txt[4:]
                txt = txt.strip()
            data = json.loads(txt)
            ids_validos = set(data.get("valid", []))
            return {palabras[i-1] for i in ids_validos if 1 <= i <= len(palabras)}
        except Exception as e:
            last = str(e)
            time.sleep(2)
    print(f"   [error] lote fallido: {last}")
    return set()


# ---------- MAIN ----------
def cargar_progreso():
    if PROGRESO.exists():
        return json.loads(PROGRESO.read_text(encoding="utf-8"))
    return {"validas": [], "indice": 0}

def guardar_progreso(p):
    PROGRESO.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-key", help="API key (o env ANTHROPIC_API_KEY)")
    parser.add_argument("--reset", action="store_true", help="Empezar de cero")
    args = parser.parse_args()

    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("[error] falta API key")
        sys.exit(1)

    if not DICT_FILE.exists():
        print(f"[error] no existe {DICT_FILE}")
        print("        ejecuta generate_grid.py primero para descargarlo")
        sys.exit(1)

    if args.reset and PROGRESO.exists():
        PROGRESO.unlink()
        print("[reset] progreso anterior borrado")

    client = Anthropic(api_key=api_key)

    # 1. Cargar y filtrar heurística
    print("[1] cargando diccionario...")
    todas = []
    seen = set()
    for linea in DICT_FILE.read_text(encoding="utf-8").splitlines():
        w = normalize(linea)
        if w and w not in seen:
            seen.add(w)
            todas.append(w)
    print(f"    {len(todas)} palabras únicas")

    filtradas = [w for w in todas if pasa_heuristica(w)]
    descartadas = len(todas) - len(filtradas)
    print(f"[2] heurística: {len(filtradas)} pasan, {descartadas} descartadas")

    # Ordenar para que el progreso sea determinista
    filtradas.sort()

    # 2. Cargar progreso si existe
    progreso = cargar_progreso()
    validas = set(progreso["validas"])
    inicio = progreso["indice"]
    if inicio > 0:
        print(f"[resume] retomando desde palabra {inicio}/{len(filtradas)}")

    # 3. Validar en lotes
    n_lotes = (len(filtradas) - inicio + BATCH_SIZE - 1) // BATCH_SIZE
    print(f"[3] validando con IA: {n_lotes} lotes de {BATCH_SIZE}")
    print(f"    coste estimado restante: ~${n_lotes * 0.005:.2f}")
    print()

    t0 = time.time()
    for i in range(inicio, len(filtradas), BATCH_SIZE):
        lote_idx = (i - inicio) // BATCH_SIZE + 1
        lote = filtradas[i:i + BATCH_SIZE]
        ok = validar_lote(client, lote)
        validas.update(ok)
        # Guardar progreso
        progreso["validas"] = sorted(validas)
        progreso["indice"] = i + BATCH_SIZE
        guardar_progreso(progreso)

        pct = (i + BATCH_SIZE) / len(filtradas) * 100
        elapsed = time.time() - t0
        eta = elapsed / lote_idx * (n_lotes - lote_idx) if lote_idx > 0 else 0
        print(f"   lote {lote_idx}/{n_lotes}: {len(ok)}/{len(lote)} válidas "
              f"({pct:.1f}%, ETA {eta/60:.1f}min)")

    # 4. Guardar whitelist definitiva
    WHITELIST.write_text("\n".join(sorted(validas)) + "\n", encoding="utf-8")
    print(f"\n[ok] whitelist guardada: {len(validas)} palabras en {WHITELIST}")
    print(f"     {len(filtradas) - len(validas)} palabras descartadas por la IA")
    # Limpiar progreso
    if PROGRESO.exists(): PROGRESO.unlink()


if __name__ == "__main__":
    main()
