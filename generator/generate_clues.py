#!/usr/bin/env python3
"""
Generador de pistas para el crucigrama.

Lee puzzle.json (generado por generate_grid.py), pide a la API de Claude que
escriba las pistas con un estilo ingenioso al estilo periódico, y guarda el
puzzle.json actualizado con las pistas rellenas.

Las palabras que ya tienen pista preestablecida (símbolos químicos,
pronombres, etc.) NO se mandan a la API, así ahorramos tokens.

Las palabras invertidas reciben una pista sutil con un toque que sugiere la
inversión, sin decirlo abiertamente.

Requisitos:
- pip install anthropic
- Variable de entorno ANTHROPIC_API_KEY (o ponerla en --api-key)
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

try:
    from anthropic import Anthropic
except ImportError:
    print("[error] falta el paquete 'anthropic'. Instala con:")
    print("        pip install anthropic")
    sys.exit(1)

# Importar el catálogo de pistas predefinidas del otro script
sys.path.insert(0, str(Path(__file__).parent))
try:
    from generate_grid import PISTAS_2_LETRAS
except ImportError:
    print("[warn] no se pudo importar PISTAS_2_LETRAS de generate_grid.py")
    PISTAS_2_LETRAS = {}


# ---------- CONFIGURACIÓN ----------
PUZZLE_FILE = Path(__file__).parent.parent / "puzzle.json"

# Modelo: Haiku es el más barato y suficiente para pistas
MODEL = "claude-sonnet-5-5"

# Cuántas pistas pedir por llamada (más = menos llamadas pero más larga la respuesta)
BATCH_SIZE = 40

SYSTEM_PROMPT = """Eres un veterano constructor de crucigramas para un periódico español de referencia, al estilo de El País. Tu especialidad: escribir definiciones ingeniosas, evocadoras y precisas, con la justa dosis de juego y de cultura.

REGLA ABSOLUTA — HONESTIDAD ANTE TODO:
Si NO conoces con seguridad el significado de una palabra, NO inventes una definición plausible. Es preferible marcarla como desconocida. Marca como desconocidas estas categorías:
- Palabras muy raras o regionales que no estés seguro de qué significan
- Combinaciones de letras que no reconozcas como palabra del español
- Abreviaturas o siglas cuyo referente no te conste
- Palabras donde solo intuyes el significado por contexto morfológico

Para marcarlas, devuelve: {"id": X, "clue": "DESCONOCIDA"}.
Es mucho mejor decir "DESCONOCIDA" que inventar. NUNCA inventes definiciones.

Reglas de oro para las pistas que SÍ conoces:

1. **Brevedad**: máximo 8 palabras, idealmente entre 3 y 6.

2. **Ingenio sin oscuridad**: resoluble si conoces la palabra. Juega con sinónimos, metonimias, referencias culturales o pequeñas paradojas, pero siempre con un camino claro a la respuesta.

3. **Variedad de registros**: alterna entre definiciones secas ("Capital de Italia"), descripciones evocadoras ("Donde acaba el río"), referencias culturales ("Hidalgo de la Mancha") y descripciones funcionales.

4. **Cero comillas, cero artículos al principio**: nunca empieces con "El", "La", "Un", "Una" salvo que sea imprescindible. Nunca uses comillas.

5. **Sin la palabra misma**: la pista no puede contener la palabra-respuesta ni ninguna palabra de su misma familia (no uses "amar" en la pista de "AMOR", ni "asa" en la de "ASA").

5b. **Concordancia exacta**: la pista debe poder sustituir a la respuesta en una frase. Mismo género, número, tiempo y persona: ÚNICA → "Sola, sin igual" (no "Solo"); NÍTIDA → "Clara, diáfana"; RETRATA → "Pinta a alguien" (presente); TEN → "Posee tú" (imperativo).

5c. **Exactitud**: si dudas entre dos significados, elige el más conocido. Si no estás seguro de que la definición sea correcta, marca DESCONOCIDA.

6. **Palabras al revés**: cuando te diga que una palabra va "al revés", añade un toque sutil al final — por ejemplo, "(visto al espejo)", "(en sentido contrario)", "(de derecha a izquierda)". Varía las fórmulas. No digas literalmente "al revés".

7. **Palabras compuestas**: cuando te indique que es compuesta sin espacio, añade "(todo junto)" o "(en una sola palabra)" al final.

8. **Hispanoamericanismos**: si la palabra es de uso latinoamericano específico, menciónalo brevemente ("Voz andina para...", "En México...").

9. **Respuesta exclusivamente en JSON**: no añadas texto fuera del JSON. No expliques nada.

Devuelve un objeto JSON con esta estructura exacta:
{"clues": [{"id": 1, "clue": "Texto de la pista"}, {"id": 2, "clue": "DESCONOCIDA"}, ...]}

El "id" es el que te pase en la petición."""


RETRY_PROMPT = SYSTEM_PROMPT + """

SEGUNDA OPORTUNIDAD: estas palabras ya se marcaron como desconocidas, pero todas figuran en el diccionario de la RAE (pueden ser plurales, femeninos, formas verbales o voces poco usadas). Da su definición de diccionario más común, breve y correcta. Marca DESCONOCIDA solo si de verdad no conoces ningún significado."""


def cargar_puzzle():
    if not PUZZLE_FILE.exists():
        print(f"[error] no existe {PUZZLE_FILE}")
        print("        ejecuta primero generate_grid.py")
        sys.exit(1)
    with open(PUZZLE_FILE, encoding="utf-8") as f:
        return json.load(f)


def guardar_puzzle(puzzle):
    PUZZLE_FILE.write_text(
        json.dumps(puzzle, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def palabras_pendientes(puzzle):
    """Devuelve las entradas que necesitan pista (las que tienen clue=='')."""
    out = []
    for direction in ("across", "down"):
        for entry in puzzle[direction]:
            if entry.get("clue", "").strip() == "":
                out.append((direction, entry))
    return out


def construir_peticion(batch):
    """Construye el bloque de texto que se manda a Claude con las palabras del lote."""
    lineas = []
    for idx, (_, entry) in enumerate(batch, start=1):
        palabra = entry["original"]
        notas = []
        if entry.get("reversed"):
            notas.append("AL REVÉS")
        if entry.get("compound"):
            notas.append("COMPUESTA SIN ESPACIO")
        nota = f" [{', '.join(notas)}]" if notas else ""
        lineas.append(f"{idx}. {palabra}{nota}")
    return "\n".join(lineas)


def pedir_pistas(client, batch, intentos=3, system=None):
    """Llama a la API de Claude con un lote y devuelve un dict {id: pista}."""
    bloque = construir_peticion(batch)
    user_msg = (
        f"Genera pistas en español para estas {len(batch)} palabras:\n\n"
        f"{bloque}\n\n"
        f"Recuerda: devuelve SOLO el JSON con la estructura "
        f'{{"clues": [{{"id": 1, "clue": "..."}}, ...]}}'
    )

    last_error = None
    for intento in range(intentos):
        try:
            res = client.messages.create(
                model=MODEL,
                max_tokens=8000,
                system=system or SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_msg}],
            )
            texto = "".join(b.text for b in res.content if getattr(b, "type", "") == "text").strip()
            ini, fin = texto.find("{"), texto.rfind("}")
            if ini == -1 or fin == -1:
                raise json.JSONDecodeError("no JSON object found", texto, 0)
            data = json.loads(texto[ini:fin + 1])
            return {c["id"]: c["clue"] for c in data["clues"]}
        except json.JSONDecodeError as e:
            last_error = f"respuesta no es JSON válido: {e} | inicio: {texto[:200]!r}"
        except Exception as e:
            last_error = str(e)
        time.sleep(1)
    print(f"[error] fallo tras {intentos} intentos: {last_error}")
    return {}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-key", help="API key de Anthropic (también acepta env ANTHROPIC_API_KEY)")
    parser.add_argument("--force", action="store_true",
                        help="Regenerar TODAS las pistas, incluso las ya preestablecidas")
    args = parser.parse_args()

    api_key = args.api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("[error] falta la API key. Opciones:")
        print("        1) export ANTHROPIC_API_KEY=sk-ant-...")
        print("        2) python generate_clues.py --api-key sk-ant-...")
        sys.exit(1)

    client = Anthropic(api_key=api_key)
    puzzle = cargar_puzzle()

    if args.force:
        # Borrar todas las pistas existentes (también las preestablecidas;
        # las restauraremos justo después desde el catálogo)
        for direction in ("across", "down"):
            for entry in puzzle[direction]:
                entry["clue"] = ""
                entry.pop("unknown", None)

    # Aplicar pistas predefinidas (símbolos químicos, abreviaturas, etc.)
    # SIEMPRE, esté o no en --force. Estas palabras no se mandan a la IA.
    predefinidas = 0
    for direction in ("across", "down"):
        for entry in puzzle[direction]:
            if entry.get("clue", "").strip(): continue  # ya tiene
            preset = PISTAS_2_LETRAS.get(entry.get("original", ""), "")
            if preset:
                entry["clue"] = preset
                predefinidas += 1
    if predefinidas:
        print(f"[predefinidas] {predefinidas} pistas rellenadas del catálogo")
        guardar_puzzle(puzzle)

    pendientes = palabras_pendientes(puzzle)
    if not pendientes:
        print("[ok] todas las pistas ya están rellenadas")
        return

    print(f"[info] {len(pendientes)} pistas pendientes para la IA")
    print(f"[info] mandando en lotes de {BATCH_SIZE}")

    total = 0
    for i in range(0, len(pendientes), BATCH_SIZE):
        batch = pendientes[i:i + BATCH_SIZE]
        n_lote = i // BATCH_SIZE + 1
        n_total = (len(pendientes) + BATCH_SIZE - 1) // BATCH_SIZE
        print(f"\n[lote {n_lote}/{n_total}] enviando {len(batch)} palabras...")
        resultado = pedir_pistas(client, batch)
        if not resultado:
            print("        sin respuesta; pasando al siguiente lote")
            continue

        # Aplicar las pistas al puzzle
        for idx, (direction, entry) in enumerate(batch, start=1):
            pista = resultado.get(idx)
            if pista:
                pista_limpia = pista.strip()
                if pista_limpia.upper() == "DESCONOCIDA":
                    # Marcar como desconocida; no rellenamos
                    entry["clue"] = ""
                    entry["unknown"] = True
                    print(f"        {entry['original']:20s} → [DESCONOCIDA — sin pista]")
                else:
                    entry["clue"] = pista_limpia
                    entry["unknown"] = False
                    total += 1
                    print(f"        {entry['original']:20s} → {pista_limpia}")

        # Guardado parcial por si peta a mitad
        guardar_puzzle(puzzle)

    reintento = [(d, e) for d in ("across", "down") for e in puzzle[d] if e.get("unknown")]
    if reintento:
        print(f"\n[reintento] {len(reintento)} palabras desconocidas, segunda oportunidad")
        resultado = pedir_pistas(client, reintento, system=RETRY_PROMPT)
        for idx, (_, entry) in enumerate(reintento, start=1):
            pista = (resultado.get(idx) or "").strip()
            if pista and pista.upper() != "DESCONOCIDA":
                entry["clue"] = pista
                entry["unknown"] = False
                total += 1
                print(f"        {entry['original']:20s} → {pista}")
        guardar_puzzle(puzzle)

    vacias = [e["original"] for d in ("across", "down") for e in puzzle[d]
              if not e.get("clue", "").strip() and not e.get("unknown")]
    if vacias:
        print(f"\n[error] {len(vacias)} palabras sin pista por fallo de la API; no se publica")
        sys.exit(1)

    # Informe final
    desconocidas = []
    for direction in ("across", "down"):
        for entry in puzzle[direction]:
            if entry.get("unknown"):
                desconocidas.append(entry["original"])

    print(f"\n[ok] {total} pistas generadas y guardadas en {PUZZLE_FILE}")
    if desconocidas:
        print(f"\n[AVISO] {len(desconocidas)} palabras no se han podido definir:")
        for w in desconocidas:
            print(f"        - {w}")

        # Añadir a la lista negra para que el próximo generate_grid.py las evite
        blacklist_file = Path(__file__).parent / "blacklist.txt"
        existentes = set()
        if blacklist_file.exists():
            existentes = set(blacklist_file.read_text(encoding="utf-8").split())
        nuevas = set(desconocidas) - existentes
        if nuevas:
            with open(blacklist_file, "a", encoding="utf-8") as f:
                for w in sorted(nuevas):
                    f.write(w + "\n")
            print(f"\n[blacklist] {len(nuevas)} palabras añadidas a blacklist.txt")
            print("Se evitarán automáticamente en futuras generaciones.")
        sys.exit(2)


if __name__ == "__main__":
    main()
