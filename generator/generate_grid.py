#!/usr/bin/env python3
"""
Generador de crucigramas estilo periódico.

- Descarga diccionario español (~80k palabras del Wiktionary).
- Coloca palabras por intersecciones, sin patrón fijo (estilo "denso").
- Soporta palabras compuestas (sin espacio): PORFAVOR, ALLIO, DEFRENTE...
- Algunas palabras se invierten al azar; la pista lo indicará.
- Numera correctamente las casillas según reglas del crucigrama.
- Exporta puzzle.json en la raíz del proyecto.
"""

import json
import random
import sys
import unicodedata
import urllib.request
from datetime import date
from pathlib import Path

# ---------- CONFIGURACIÓN ----------
TAMANO = 15           # rejilla 15×15 (estándar de periódico)
INTENTOS = 30000      # más intentos para llegar a 80-85% de relleno
REVERSED_RATIO = 0.12 # ~12% de palabras se mostrarán invertidas
MIN_WORD = 2          # permitir palabras de 2 letras (abreviaturas, símbolos)
TARGET_PALABRAS = 50  # objetivo mínimo de palabras
TARGET_FILL = 0.80    # objetivo mínimo de relleno
TARGET_FILL_GOOD = 0.85  # objetivo deseable

DICT_FILE = Path(__file__).parent / "diccionario_espanol.txt"
COMPOUNDS_FILE = Path(__file__).parent / "compuestos.txt"
OUTPUT = Path(__file__).parent.parent / "puzzle.json"

DICT_URLS = [
    # 1) DuenasLerin: ~700k formas (incluye conjugaciones) — el más completo
    "https://raw.githubusercontent.com/JorgeDuenasLerin/diccionario-espanol-txt/master/data/0_palabras_todas.txt",
    # 2) DuenasLerin: ~108k lemas (sin conjugaciones) — más limpio
    "https://raw.githubusercontent.com/JorgeDuenasLerin/diccionario-espanol-txt/master/data/0_palabras_todas_no_conjugaciones.txt",
    # 3) Versiones antiguas en la raíz (por si vuelven)
    "https://raw.githubusercontent.com/JorgeDuenasLerin/diccionario-espanol-txt/master/0_palabras_todas.txt",
    "https://raw.githubusercontent.com/JorgeDuenasLerin/diccionario-espanol-txt/master/0_palabras_todas_no_conjugaciones.txt",
    # 4) Listado general de Javier Arce (~80k)
    "https://raw.githubusercontent.com/javierarce/palabras/master/listado-general.txt",
    # 5) Lemario de Olea (~88k, calidad RAE)
    "https://raw.githubusercontent.com/olea/lemarios/master/lemario-espanol-2002-10-25.txt",
]

# Palabras de 2 letras válidas en crucigrama: pronombres, preposiciones,
# símbolos químicos, abreviaturas geográficas y unidades. Las pistas de Claude
# tendrán esto en cuenta.
DOSLETRAS = [
    # Pronombres y partículas españolas
    "MI", "TU", "EL", "LA", "LO", "SE", "ME", "TE", "NI", "NO", "SI", "SU",
    "YA", "DE", "EN", "AL", "ES", "OS", "UN", "VA", "VE", "VI", "DA", "DE",
    "DI", "DO", "FE", "FU", "HA", "ID", "IR", "OH", "AY", "EH", "UH",
    # Notas musicales
    "DO", "RE", "MI", "FA", "SOL", "LA", "SI",  # algunas se solapan
    # Símbolos químicos comunes
    "AG", "AL", "AR", "AU", "BA", "BE", "BR", "CA", "CD", "CL", "CO", "CR",
    "CS", "CU", "FE", "GA", "GE", "HE", "HG", "IN", "IR", "KR", "LI", "MG",
    "MN", "MO", "NA", "NE", "NI", "OS", "PB", "PT", "RA", "RB", "SB", "SC",
    "SE", "SI", "SN", "SR", "TA", "TC", "TI", "TL", "ZN", "ZR",
    # Códigos de país (ISO) frecuentes en crucigramas
    "AR", "BE", "BO", "BR", "CH", "CL", "CO", "CR", "CU", "DE", "DO", "EC",
    "EE", "ES", "FR", "GB", "GT", "HN", "IT", "JP", "MX", "NI", "PA", "PE",
    "PR", "PY", "SV", "UK", "UY", "VE",
    # Abreviaturas comunes en español
    "SR", "DR", "DO", "PD", "PS", "RR", "SS", "DD", "MM", "JR", "LB", "OZ",
    # Unidades y otros
    "CM", "KM", "MM", "ML", "GR", "KG", "DL", "CL", "HZ", "PI", "PH", "TV",
    # LATAM
    "CHE", "ÑE", "GO", "OK",  # algunas con 3, solo 2 letras puras arriba
]

# Pistas predefinidas para palabras de 2 letras (para que no haya que generar
# pistas raras vía IA: una abreviatura tiene una pista bastante fija).
PISTAS_2_LETRAS = {
    "AG": "Símbolo químico de la plata",
    "AL": "Contracción de 'a el'",
    "AR": "Símbolo químico del argón",
    "AU": "Símbolo químico del oro",
    "BA": "Símbolo químico del bario",
    "BR": "Símbolo químico del bromo",
    "CA": "Símbolo químico del calcio",
    "CL": "Símbolo químico del cloro",
    "CO": "Símbolo químico del cobalto",
    "CU": "Símbolo químico del cobre",
    "FE": "Símbolo químico del hierro",
    "HG": "Símbolo químico del mercurio",
    "LI": "Símbolo químico del litio",
    "MG": "Símbolo químico del magnesio",
    "NA": "Símbolo químico del sodio",
    "NE": "Símbolo químico del neón",
    "NI": "Símbolo químico del níquel",
    "OS": "Símbolo químico del osmio",
    "PB": "Símbolo químico del plomo",
    "PT": "Símbolo químico del platino",
    "ZN": "Símbolo químico del zinc",
    "DO": "Primera nota musical",
    "RE": "Segunda nota musical",
    "FA": "Cuarta nota musical",
    "SI": "Séptima nota musical (afirmativo, también)",
    "MI": "Pronombre posesivo de primera persona",
    "TU": "Pronombre posesivo de segunda persona",
    "SU": "Pronombre posesivo de tercera persona",
    "EL": "Artículo masculino",
    "LA": "Artículo femenino (también nota musical)",
    "LO": "Artículo neutro",
    "SE": "Pronombre reflexivo",
    "ME": "Pronombre de primera persona",
    "TE": "Pronombre de segunda persona (o infusión)",
    "DE": "Preposición de origen o pertenencia",
    "EN": "Preposición de lugar",
    "OH": "Interjección de sorpresa o admiración",
    "AY": "Interjección de dolor",
    "EH": "Interjección llamando la atención",
    "ID": "Forma verbal de 'ir', segunda persona del plural",
    "IR": "Verbo: trasladarse",
    "VA": "Tercera persona del verbo 'ir'",
    "ES": "Tercera persona del verbo 'ser'",
    "SR": "Abreviatura de 'señor'",
    "DR": "Abreviatura de 'doctor'",
    "PD": "Posdata, abreviado",
    "CM": "Centímetro, abreviado",
    "KM": "Kilómetro, abreviado",
    "MM": "Milímetro, abreviado",
    "KG": "Kilogramo, abreviado",
    "TV": "Televisión, abreviado",
    "OK": "Anglicismo: de acuerdo",
    "CHE": "Vocativo argentino para llamar a alguien",
    "PI": "Letra griega; constante 3,1416...",
    "PH": "Medida de acidez",
    "CR": "Símbolo químico del cromo",
    "GO": "Pieza de un juego de mesa oriental",
    "GR": "Gramo, abreviado",
    "CD": "Símbolo químico del cadmio",
    "CS": "Símbolo químico del cesio",
    "GA": "Símbolo químico del galio",
    "GE": "Símbolo químico del germanio",
    "HE": "Símbolo químico del helio (también forma verbal de 'haber')",
    "IN": "Símbolo químico del indio",
    "KR": "Símbolo químico del kriptón",
    "MN": "Símbolo químico del manganeso",
    "MO": "Símbolo químico del molibdeno",
    "RA": "Símbolo químico del radio",
    "RB": "Símbolo químico del rubidio",
    "SB": "Símbolo químico del antimonio",
    "SC": "Símbolo químico del escandio",
    "SN": "Símbolo químico del estaño",
    "SR": "Símbolo químico del estroncio (también 'señor', abreviado)",
    "TA": "Símbolo químico del tantalio",
    "TC": "Símbolo químico del tecnecio",
    "TI": "Símbolo químico del titanio",
    "ZR": "Símbolo químico del circonio",
    "BE": "Símbolo químico del berilio",
    "ZN": "Símbolo químico del zinc",
    "ML": "Mililitro, abreviado",
    "DL": "Decilitro, abreviado",
    "HZ": "Hercio, unidad de frecuencia",
    "OZ": "Onza, abreviado",
    "FU": "Interjección de desagrado",
    "ID": "Forma de 'ir', segunda persona del plural",
    "VI": "Pretérito perfecto del verbo 'ver' (yo)",
}


# Compuestos extra (sin espacio) que enriquecen el crucigrama
COMPUESTOS_BASE = [
    "PORFAVOR", "ALLIO", "DEFRENTE", "ENSEGUIDA", "ASIMISMO", "ANTEAYER",
    "ANOCHE", "MEDIODIA", "ENTRETANTO", "PORQUE", "ASIQUE", "OJALA",
    "DEPRONTO", "ENFIN",
    "PARAGUAS", "SACAPUNTAS", "SACACORCHOS", "SALVAVIDAS", "ABRELATAS",
    "LAVAPLATOS", "QUITAMANCHAS", "PORTAVOZ", "CORTACESPED", "ESPANTAPAJAROS",
    "GIRASOL", "PARARRAYOS", "MATAMOSCAS", "GUARDARROPA", "GUARDAESPALDAS",
    "LIMPIABOTAS", "PISAPAPELES", "CASCANUECES", "TRAGALUZ", "CUMPLEANOS",
    "HIERBABUENA", "BUENAVENTURA", "PELIRROJO", "PELIRROJA", "BOQUIABIERTO",
    "CABIZBAJO", "BARBIRRUBIO", "OJINEGRO", "MALHUMORADO", "BIENVENIDO",
    "BIENESTAR", "MALESTAR", "MEDIANOCHE", "SOBREMESA", "SOBRECARGA",
    "CONTRAATAQUE", "CONTRASENA", "CONTRABANDO", "CONTRATIEMPO",
    "PASATIEMPO", "RASCACIELOS", "AGRIDULCE", "BLANQUIAZUL", "ROJIBLANCO",
    "VERDIBLANCO", "CLAROSCURO", "VAIVEN", "DUERMEVELA", "TIOVIVO",
    "NOMEOLVIDES", "QUEHACER", "PORDIOSERO", "TODOTERRENO", "ALTIBAJO",
    "ALTAVOZ", "AUTOPISTA", "AUTOESCUELA", "TELEFERICO", "TELEDIARIO",
    "MATASELLOS",
    # LATAM
    "POROTO", "GUARO", "COYOTE", "ZACATE", "CHAMACO", "TIANGUIS",
]


# ---------- UTILIDADES ----------
def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s)
                   if unicodedata.category(c) != 'Mn')

def normalize(word):
    """Mayúsculas, sin tildes, solo letras (Ñ se conserva)."""
    w = strip_accents(word.upper().strip())
    return ''.join(c for c in w if c.isalpha())


# ---------- GENERADOR ----------
class GeneradorCrucigrama:
    def __init__(self, tamano=TAMANO, seed=None):
        self.tamano = tamano
        self.grid = [[' ' for _ in range(tamano)] for _ in range(tamano)]
        self.palabras_info = []
        self.diccionario = []
        self.compuestos_set = set()
        self.dosletras_set = set()
        if seed is not None:
            random.seed(seed)
        self.cargar_diccionario()

    def cargar_diccionario(self):
        if not DICT_FILE.exists():
            print("[fetch] descargando diccionario...")
            descargado = False
            for i, url in enumerate(DICT_URLS, 1):
                try:
                    print(f"   [{i}/{len(DICT_URLS)}] {url[:70]}...")
                    urllib.request.urlretrieve(url, DICT_FILE)
                    size = DICT_FILE.stat().st_size
                    if size < 50000:
                        print(f"      archivo demasiado pequeño ({size} bytes), descartando")
                        DICT_FILE.unlink()
                        continue
                    print(f"      OK ({size // 1024} KB)")
                    descargado = True
                    break
                except Exception as e:
                    print(f"      fallo: {e}")
            if not descargado:
                print("[error] ninguna URL funcionó. Comprueba tu conexión.")
                sys.exit(1)

        # Si existe whitelist (diccionario ya validado), usarla en lugar del crudo
        whitelist_file = Path(__file__).parent / "whitelist.txt"
        usando_whitelist = whitelist_file.exists()
        fuente = whitelist_file if usando_whitelist else DICT_FILE

        # Cargar la blacklist (palabras marcadas como inventadas/raras
        # por el generador de pistas)
        blacklist = set()
        blacklist_file = Path(__file__).parent / "blacklist.txt"
        if blacklist_file.exists():
            for linea in blacklist_file.read_text(encoding="utf-8").splitlines():
                w = normalize(linea)
                if w: blacklist.add(w)
            if blacklist:
                print(f"[blacklist] {len(blacklist)} palabras excluidas")

        if usando_whitelist:
            print(f"[whitelist] usando diccionario validado")

        seen = set()
        with open(fuente, 'r', encoding='utf-8') as f:
            for linea in f:
                p = normalize(linea)
                if MIN_WORD <= len(p) <= self.tamano and p not in seen:
                    if p in blacklist: continue
                    seen.add(p)
                    self.diccionario.append(p)

        # Compuestos (siempre se añaden, son curados a mano)
        for p in COMPUESTOS_BASE:
            n = normalize(p)
            if MIN_WORD <= len(n) <= self.tamano and n not in blacklist:
                self.compuestos_set.add(n)
                if n not in seen:
                    seen.add(n)
                    self.diccionario.append(n)

        # Palabras de 2 letras (curadas, con pista predefinida)
        self.dosletras_set = set()
        for p in DOSLETRAS:
            n = normalize(p)
            if len(n) == 2:
                self.dosletras_set.add(n)
                if n not in seen:
                    seen.add(n)
                    self.diccionario.append(n)

        if COMPOUNDS_FILE.exists():
            for linea in open(COMPOUNDS_FILE, encoding='utf-8'):
                n = normalize(linea)
                if MIN_WORD <= len(n) <= self.tamano and n not in blacklist:
                    self.compuestos_set.add(n)
                    if n not in seen:
                        seen.add(n)
                        self.diccionario.append(n)

        self.diccionario.sort(key=len, reverse=True)
        print(f"[dict] {len(self.diccionario)} palabras cargadas")

        # Índice por (longitud, posición, letra) para búsqueda rápida.
        # Permite encontrar en O(1) "palabras de N letras con C en pos i".
        self._build_index()

    def _build_index(self):
        """Indexa todas las palabras por longitud, posición y letra."""
        from collections import defaultdict
        self.por_longitud = defaultdict(list)
        self.indice = defaultdict(lambda: defaultdict(set))  # [L][(i,letra)] = {palabras}
        for w in self.diccionario:
            L = len(w)
            self.por_longitud[L].append(w)
            for i, ch in enumerate(w):
                self.indice[L][(i, ch)].add(w)

    def _buscar_que_encaje(self, patron):
        """Dado un patrón tipo ['C','A','_','A','_'] devuelve palabras que encajen.
           '_' = casilla vacía. Cualquier otra cosa = letra fija."""
        L = len(patron)
        if L not in self.por_longitud: return []
        constraints = [(i, ch) for i, ch in enumerate(patron) if ch != '_']
        if not constraints:
            return list(self.por_longitud[L])
        sets = [self.indice[L].get((i, ch), set()) for i, ch in constraints]
        if not sets or set() in sets: return []
        return list(set.intersection(*sets))

    def puede_colocarse(self, palabra, fila, col, es_horizontal):
        if es_horizontal:
            if col < 0 or col + len(palabra) > self.tamano: return False
            if fila < 0 or fila >= self.tamano: return False
        else:
            if fila < 0 or fila + len(palabra) > self.tamano: return False
            if col < 0 or col >= self.tamano: return False

        for i, letra in enumerate(palabra):
            f = fila if es_horizontal else fila + i
            c = col + i if es_horizontal else col
            if self.grid[f][c] != ' ' and self.grid[f][c] != letra:
                return False
            if self.grid[f][c] == ' ':
                if es_horizontal:
                    if f > 0 and self.grid[f-1][c] != ' ': return False
                    if f < self.tamano - 1 and self.grid[f+1][c] != ' ': return False
                else:
                    if c > 0 and self.grid[f][c-1] != ' ': return False
                    if c < self.tamano - 1 and self.grid[f][c+1] != ' ': return False

        if es_horizontal:
            if col > 0 and self.grid[fila][col-1] != ' ': return False
            if col + len(palabra) < self.tamano and self.grid[fila][col+len(palabra)] != ' ': return False
        else:
            if fila > 0 and self.grid[fila-1][col] != ' ': return False
            if fila + len(palabra) < self.tamano and self.grid[fila+len(palabra)][col] != ' ': return False

        return True

    def colocar_palabra(self, a_escribir, original, fila, col, es_horizontal, invertida):
        for i, letra in enumerate(a_escribir):
            f = fila if es_horizontal else fila + i
            c = col + i if es_horizontal else col
            self.grid[f][c] = letra
        self.palabras_info.append({
            'palabra': a_escribir,
            'original': original,
            'fila': fila, 'col': col,
            'horizontal': es_horizontal,
            'invertida': invertida,
        })

    def _ya_usada(self, original):
        return any(p['original'] == original for p in self.palabras_info)

    def _calcular_relleno(self):
        """Devuelve el porcentaje de la rejilla rellenado (sobre el bbox)."""
        if not self.palabras_info: return 0.0
        rmin, cmin, rmax, cmax = self.calcular_bbox()
        total = (rmax - rmin + 1) * (cmax - cmin + 1)
        llenas = sum(1 for r in range(rmin, rmax+1) for c in range(cmin, cmax+1)
                     if self.grid[r][c] != ' ')
        return llenas / total if total else 0.0

    def _resetear(self):
        self.grid = [[' ' for _ in range(self.tamano)] for _ in range(self.tamano)]
        self.palabras_info = []

    def _generar_una_vez(self, intentos):
        """Una pasada de generación. Devuelve el ratio de relleno final."""
        # Primera palabra: larga, en el centro, horizontal
        candidatas = [p for p in self.diccionario if len(p) >= self.tamano - 3]
        if not candidatas:
            candidatas = [p for p in self.diccionario if len(p) >= 7]
        p_inicial = random.choice(candidatas)
        self.colocar_palabra(
            p_inicial, p_inicial,
            self.tamano // 2,
            (self.tamano - len(p_inicial)) // 2,
            True, False
        )

        lotes = [
            ([p for p in self.diccionario if len(p) > 7], int(intentos * 0.20)),
            ([p for p in self.diccionario if 5 <= len(p) <= 7], int(intentos * 0.30)),
            ([p for p in self.diccionario if len(p) == 4], int(intentos * 0.20)),
            ([p for p in self.diccionario if len(p) == 3], int(intentos * 0.20)),
            ([p for p in self.diccionario if len(p) == 2], int(intentos * 0.10)),
        ]

        for palabras, num_intentos in lotes:
            if not palabras: continue
            for _ in range(num_intentos):
                original = random.choice(palabras)
                if self._ya_usada(original): continue

                invertir = (len(original) >= 4 and random.random() < REVERSED_RATIO)
                a_escribir = original[::-1] if invertir else original
                if invertir and a_escribir == original:
                    invertir = False

                self._intentar_colocar(a_escribir, original, invertir)

        # Fase final: rellenar huecos
        self._fase_final()

        # SANEAMIENTO COMPLETO: borrar huérfanas y palabras inválidas
        for _ in range(5):
            borradas = self._limpiar_invalidas()
            if borradas == 0: break
        self._purgar_huerfanas()
        self._validar_y_limpiar_final()
        self._purgar_huerfanas()

        # Registrar palabras válidas adicionales que aparecieron en cruces
        self._registrar_palabras_implicitas()

        return self._calcular_relleno()

    def _contar_palabras_reales(self):
        """Cuenta las palabras válidas extraídas DIRECTAMENTE de la rejilla."""
        ax, dn = self._extraer_palabras_desde_grid()
        return len(ax) + len(dn)

    def _intentar_colocar(self, a_escribir, original, invertir):
        """Busca un sitio donde encaje la palabra y la coloca si puede."""
        for f in range(self.tamano):
            for c in range(self.tamano):
                if self.grid[f][c] == ' ' or self.grid[f][c] not in a_escribir:
                    continue
                indices = [i for i, l in enumerate(a_escribir) if l == self.grid[f][c]]
                random.shuffle(indices)
                for idx in indices:
                    orientaciones = [(f - idx, c, False), (f, c - idx, True)]
                    random.shuffle(orientaciones)
                    for r, col, horiz in orientaciones:
                        if r < 0 or col < 0: continue
                        if self.puede_colocarse(a_escribir, r, col, horiz):
                            self.colocar_palabra(a_escribir, original, r, col, horiz, invertir)
                            return True
        return False

    def _detectar_huecos(self):
        return self._detectar_huecos_v2()

    def _detectar_huecos_v2(self):
        """Encuentra huecos rellenables: tramos rectos de celdas (>=2) que
        contienen al menos una casilla vacía y donde los bordes son válidos.
        Solo válidos si tienen al menos UNA letra fija (intersección)."""
        huecos = []
        N = self.tamano

        def es_borde(r, c):
            return not (0 <= r < N and 0 <= c < N) or self.grid[r][c] == ' '

        # Horizontales
        for r in range(N):
            for inicio in range(N):
                if not es_borde(r, inicio - 1): continue
                for L in range(MIN_WORD, N - inicio + 1):
                    fin = inicio + L - 1
                    if fin >= N: break
                    if not es_borde(r, fin + 1): continue
                    patron, tiene_vacia, tiene_letra = [], False, False
                    for i in range(L):
                        c = inicio + i
                        ch = self.grid[r][c]
                        if ch == ' ':
                            patron.append('_'); tiene_vacia = True
                        else:
                            patron.append(ch); tiene_letra = True
                    if not tiene_vacia or not tiene_letra: continue
                    huecos.append({'fila': r, 'col': inicio, 'longitud': L,
                                   'horizontal': True, 'patron': patron})
        # Verticales
        for c in range(N):
            for inicio in range(N):
                if not es_borde(inicio - 1, c): continue
                for L in range(MIN_WORD, N - inicio + 1):
                    fin = inicio + L - 1
                    if fin >= N: break
                    if not es_borde(fin + 1, c): continue
                    patron, tiene_vacia, tiene_letra = [], False, False
                    for i in range(L):
                        r = inicio + i
                        ch = self.grid[r][c]
                        if ch == ' ':
                            patron.append('_'); tiene_vacia = True
                        else:
                            patron.append(ch); tiene_letra = True
                    if not tiene_vacia or not tiene_letra: continue
                    huecos.append({'fila': inicio, 'col': c, 'longitud': L,
                                   'horizontal': False, 'patron': patron})
        return huecos

    def _detectar_palabras_implicitas(self):
        """Devuelve TODAS las secuencias de 2+ letras consecutivas en la rejilla,
        tanto horizontales como verticales. Cada una debe ser una palabra válida
        del diccionario o no es un crucigrama legal."""
        secuencias = []
        N = self.tamano
        # Horizontales
        for r in range(N):
            c = 0
            while c < N:
                if self.grid[r][c] == ' ':
                    c += 1; continue
                inicio = c
                while c < N and self.grid[r][c] != ' ':
                    c += 1
                fin = c - 1
                if fin - inicio + 1 >= 2:
                    palabra = ''.join(self.grid[r][inicio:fin+1])
                    secuencias.append({
                        'palabra': palabra, 'fila': r, 'col': inicio,
                        'longitud': fin - inicio + 1, 'horizontal': True
                    })
        # Verticales
        for c in range(N):
            r = 0
            while r < N:
                if self.grid[r][c] == ' ':
                    r += 1; continue
                inicio = r
                while r < N and self.grid[r][c] != ' ':
                    r += 1
                fin = r - 1
                if fin - inicio + 1 >= 2:
                    palabra = ''.join(self.grid[inicio:fin+1][i][c] for i in range(fin - inicio + 1))
                    palabra = ''.join(self.grid[inicio + i][c] for i in range(fin - inicio + 1))
                    secuencias.append({
                        'palabra': palabra, 'fila': inicio, 'col': c,
                        'longitud': fin - inicio + 1, 'horizontal': False
                    })
        return secuencias

    def _limpiar_invalidas(self):
        """Detecta palabras implícitas que NO están en el diccionario y borra
        las celdas que las forman (excepto las que pertenecen a palabras válidas
        en la otra dirección)."""
        validas = set(self.diccionario)
        # También válidas las invertidas que colocamos a propósito
        for p in self.palabras_info:
            validas.add(p['palabra'])

        secuencias = self._detectar_palabras_implicitas()
        invalidas = [s for s in secuencias if s['palabra'] not in validas]
        if not invalidas: return 0

        # Para cada palabra inválida, eliminar las palabras_info que la formen
        # y borrar sus letras EXCEPTO las que estén en una palabra válida perpendicular
        celdas_protegidas = set()
        for s in secuencias:
            if s['palabra'] in validas:
                for i in range(s['longitud']):
                    if s['horizontal']:
                        celdas_protegidas.add((s['fila'], s['col'] + i))
                    else:
                        celdas_protegidas.add((s['fila'] + i, s['col']))

        # Borrar las celdas de las palabras inválidas
        celdas_borradas = 0
        for s in invalidas:
            for i in range(s['longitud']):
                rr = s['fila'] if s['horizontal'] else s['fila'] + i
                cc = s['col'] + i if s['horizontal'] else s['col']
                if (rr, cc) not in celdas_protegidas:
                    if self.grid[rr][cc] != ' ':
                        self.grid[rr][cc] = ' '
                        celdas_borradas += 1

        # Quitar de palabras_info cualquier palabra que ya no esté completa en grid
        nuevas = []
        for p in self.palabras_info:
            ok = True
            for i in range(len(p['palabra'])):
                rr = p['fila'] if p['horizontal'] else p['fila'] + i
                cc = p['col'] + i if p['horizontal'] else p['col']
                if self.grid[rr][cc] != p['palabra'][i]:
                    ok = False; break
            if ok: nuevas.append(p)
        self.palabras_info = nuevas
        return celdas_borradas

    def _registrar_palabras_implicitas(self):
        """Tras la fase final, recorre toda la rejilla y añade a palabras_info
        cualquier palabra (>=2 letras) que aparezca pero no esté ya registrada.
        Útil cuando la fase final crea cruces que generan palabras válidas
        adicionales."""
        validas = set(self.diccionario)
        registradas = {(p['fila'], p['col'], p['horizontal']) for p in self.palabras_info}
        for s in self._detectar_palabras_implicitas():
            key = (s['fila'], s['col'], s['horizontal'])
            if key in registradas: continue
            if s['palabra'] in validas:
                self.palabras_info.append({
                    'palabra': s['palabra'], 'original': s['palabra'],
                    'fila': s['fila'], 'col': s['col'],
                    'horizontal': s['horizontal'], 'invertida': False,
                })
        """Encuentra huecos rellenables: tramos rectos de celdas (>=2) que
        contienen al menos una casilla vacía y donde los bordes son válidos."""
        huecos = []
        N = self.tamano

        def es_borde(r, c):
            return not (0 <= r < N and 0 <= c < N) or self.grid[r][c] == ' '

        # Horizontales
        for r in range(N):
            for inicio in range(N):
                if not es_borde(r, inicio - 1): continue
                # Hay que empezar en celda no vacía o en celda vacía con vecino
                # vertical (intersección potencial), pero NO en el medio del aire
                for L in range(MIN_WORD, N - inicio + 1):
                    fin = inicio + L - 1
                    if fin >= N: break
                    if not es_borde(r, fin + 1): continue
                    patron = []
                    tiene_vacia = False
                    tiene_letra = False
                    for i in range(L):
                        c = inicio + i
                        ch = self.grid[r][c]
                        if ch == ' ':
                            patron.append('_')
                            tiene_vacia = True
                        else:
                            patron.append(ch)
                            tiene_letra = True
                    if not tiene_vacia: continue
                    if not tiene_letra: continue  # no nos inventamos palabras en el aire
                    huecos.append({
                        'fila': r, 'col': inicio, 'longitud': L,
                        'horizontal': True, 'patron': patron,
                    })
        # Verticales
        for c in range(N):
            for inicio in range(N):
                if not es_borde(inicio - 1, c): continue
                for L in range(MIN_WORD, N - inicio + 1):
                    fin = inicio + L - 1
                    if fin >= N: break
                    if not es_borde(fin + 1, c): continue
                    patron = []
                    tiene_vacia = False
                    tiene_letra = False
                    for i in range(L):
                        r = inicio + i
                        ch = self.grid[r][c]
                        if ch == ' ':
                            patron.append('_')
                            tiene_vacia = True
                        else:
                            patron.append(ch)
                            tiene_letra = True
                    if not tiene_vacia: continue
                    if not tiene_letra: continue
                    huecos.append({
                        'fila': inicio, 'col': c, 'longitud': L,
                        'horizontal': False, 'patron': patron,
                    })
        return huecos

    def _fase_final(self):
        """Detecta huecos en la rejilla y los rellena con palabras del
        diccionario que encajen exactamente. Itera hasta que no se coloca nada."""
        for pasada in range(8):
            huecos = self._detectar_huecos_v2()
            if not huecos: break
            # Priorizar huecos con más letras ya fijas (más restringidos = más fáciles)
            random.shuffle(huecos)
            huecos.sort(key=lambda h: -sum(1 for ch in h['patron'] if ch != '_'))
            colocadas = 0
            for h in huecos:
                # ¿Sigue vacío?
                actual = [self.grid[h['fila'] + (i if not h['horizontal'] else 0)][
                                    h['col']  + (i if h['horizontal'] else 0)]
                          for i in range(h['longitud'])]
                if ' ' not in actual: continue
                patron = ['_' if x == ' ' else x for x in actual]
                # Buscar palabras que encajen
                cands = self._buscar_que_encaje(patron)
                if not cands: continue
                # Filtrar: no usar palabras ya usadas
                cands = [w for w in cands if not self._ya_usada(w)]
                if not cands: continue
                random.shuffle(cands)
                # Probar candidatos hasta encontrar uno que encaje sin romper nada
                for w in cands[:50]:
                    if self.puede_colocarse(w, h['fila'], h['col'], h['horizontal']):
                        self.colocar_palabra(w, w, h['fila'], h['col'],
                                             h['horizontal'], False)
                        colocadas += 1
                        break
            if colocadas == 0: break

    def generar(self, intentos=INTENTOS):
        """Lanza varios intentos completos y se queda con el mejor."""
        mejor_grid = None
        mejor_info = None
        mejor_score = -1
        for it in range(15):
            self._resetear()
            ratio = self._generar_una_vez(intentos)
            n_palabras = self._contar_palabras_reales()
            score = n_palabras + ratio * 20
            print(f"  intento {it+1}: {n_palabras} palabras válidas, "
                  f"{ratio*100:.1f}% relleno")
            if score > mejor_score:
                mejor_score = score
                mejor_grid = [row[:] for row in self.grid]
                mejor_info = list(self.palabras_info)
            if n_palabras >= TARGET_PALABRAS and ratio >= TARGET_FILL_GOOD:
                break
        self.grid = mejor_grid
        self.palabras_info = mejor_info
        n_final = self._contar_palabras_reales()
        ratio_final = self._calcular_relleno()
        print(f"[best] {n_final} palabras, {ratio_final*100:.1f}% relleno")
        if n_final < TARGET_PALABRAS:
            print(f"[warn] menos de {TARGET_PALABRAS} palabras objetivo")
        return ratio_final

    # ---------- SALIDA ----------
    def calcular_bbox(self):
        rmin = cmin = self.tamano; rmax = cmax = 0
        for r in range(self.tamano):
            for c in range(self.tamano):
                if self.grid[r][c] != ' ':
                    rmin = min(rmin, r); rmax = max(rmax, r)
                    cmin = min(cmin, c); cmax = max(cmax, c)
        return rmin, cmin, rmax, cmax

    def _purgar_huerfanas(self):
        """Borra letras que no formen parte de palabra >=2 letras en NINGUNA dirección."""
        N = self.tamano
        for _ in range(5):
            cambios = 0
            for r in range(N):
                for c in range(N):
                    if self.grid[r][c] == ' ': continue
                    # ¿Forma palabra horizontal de 2+ letras?
                    izq = c > 0 and self.grid[r][c-1] != ' '
                    der = c < N-1 and self.grid[r][c+1] != ' '
                    en_h = izq or der
                    # ¿Forma palabra vertical de 2+ letras?
                    arr = r > 0 and self.grid[r-1][c] != ' '
                    aba = r < N-1 and self.grid[r+1][c] != ' '
                    en_v = arr or aba
                    if not en_h and not en_v:
                        self.grid[r][c] = ' '
                        cambios += 1
            if cambios == 0: break

    def _extraer_palabras_desde_grid(self):
        """Recorre la rejilla y extrae todas las palabras (H y V) de 2+ letras.
        Devuelve dos listas: across, down. Cada entrada tiene fila, col, palabra."""
        N = self.tamano
        across, down = [], []
        # Horizontales
        for r in range(N):
            c = 0
            while c < N:
                if self.grid[r][c] == ' ':
                    c += 1; continue
                inicio = c
                while c < N and self.grid[r][c] != ' ':
                    c += 1
                if c - inicio >= 2:
                    palabra = ''.join(self.grid[r][i] for i in range(inicio, c))
                    across.append({'fila': r, 'col': inicio, 'palabra': palabra})
        # Verticales
        for c in range(N):
            r = 0
            while r < N:
                if self.grid[r][c] == ' ':
                    r += 1; continue
                inicio = r
                while r < N and self.grid[r][c] != ' ':
                    r += 1
                if r - inicio >= 2:
                    palabra = ''.join(self.grid[i][c] for i in range(inicio, r))
                    down.append({'fila': inicio, 'col': c, 'palabra': palabra})
        return across, down

    def _validar_y_limpiar_final(self):
        """Última pasada: borra cualquier palabra implícita que no esté en el
        diccionario ni sea una palabra invertida válida. Itera hasta estable."""
        validos = set(self.diccionario)
        # También admitimos las invertidas que hemos colocado a propósito
        palabras_invertidas_validas = set()
        for p in self.palabras_info:
            if p['invertida']:
                palabras_invertidas_validas.add(p['palabra'])  # la versión al revés

        for _ in range(10):
            across, down = self._extraer_palabras_desde_grid()
            todas = across + down
            invalidas = []
            for s in todas:
                w = s['palabra']
                if w in validos: continue
                if w in palabras_invertidas_validas: continue
                invalidas.append(s)
            if not invalidas: break

            # Para cada inválida, borrar la letra que menos rompa.
            # Estrategia: borrar las celdas de la palabra inválida que no
            # estén protegidas por una palabra válida perpendicular.
            celdas_validas = set()
            for s in todas:
                w = s['palabra']
                if w not in validos and w not in palabras_invertidas_validas: continue
                if s in across or any(s is x for x in across):
                    for i in range(len(w)):
                        celdas_validas.add((s['fila'], s['col'] + i))
                else:
                    for i in range(len(w)):
                        celdas_validas.add((s['fila'] + i, s['col']))

            # Reconstruir set de validas más limpiamente
            celdas_validas = set()
            ax, dn = self._extraer_palabras_desde_grid()
            for s in ax:
                if s['palabra'] in validos or s['palabra'] in palabras_invertidas_validas:
                    for i in range(len(s['palabra'])):
                        celdas_validas.add((s['fila'], s['col'] + i))
            for s in dn:
                if s['palabra'] in validos or s['palabra'] in palabras_invertidas_validas:
                    for i in range(len(s['palabra'])):
                        celdas_validas.add((s['fila'] + i, s['col']))

            borradas = 0
            for s in invalidas:
                w = s['palabra']
                horizontal = s in ax
                # Borrar la celda "más fácil de borrar" (la que esté en menos cruces válidos)
                for i in range(len(w)):
                    rr = s['fila'] if horizontal else s['fila'] + i
                    cc = s['col'] + i if horizontal else s['col']
                    if (rr, cc) not in celdas_validas:
                        self.grid[rr][cc] = ' '
                        borradas += 1
                        break
                else:
                    # Todas las celdas están protegidas (la palabra inválida usa
                    # solo letras de palabras válidas). Borrar cualquier celda
                    # del medio para romperla.
                    rr = s['fila'] if horizontal else s['fila'] + len(w)//2
                    cc = s['col'] + len(w)//2 if horizontal else s['col']
                    self.grid[rr][cc] = ' '
                    borradas += 1

            # Después de borrar, purgar huérfanas otra vez
            self._purgar_huerfanas()

    def exportar_json(self, date_str=None, edition=1):
        if date_str is None:
            date_str = date.today().isoformat()

        # === SANEAMIENTO FINAL ===
        # 1) Purgar letras huérfanas que no forman palabras
        self._purgar_huerfanas()
        # 2) Eliminar palabras inválidas iterativamente
        self._validar_y_limpiar_final()
        # 3) Purgar otra vez por si quedaron huérfanas
        self._purgar_huerfanas()

        # === BBOX Y CONSTRUCCIÓN ===
        rmin, cmin, rmax, cmax = self.calcular_bbox()
        if rmin > rmax or cmin > cmax:
            # Rejilla vacía: no hay nada que exportar
            raise RuntimeError("La rejilla quedó vacía tras la limpieza")
        H = rmax - rmin + 1
        W = cmax - cmin + 1
        N = max(H, W)
        N = max(N, self.tamano - 2)

        grid_bin = [[1] * N for _ in range(N)]
        solution = [[''] * N for _ in range(N)]
        off_r = (N - H) // 2
        off_c = (N - W) // 2
        for r in range(H):
            for c in range(W):
                ch = self.grid[rmin + r][cmin + c]
                rr = off_r + r; cc = off_c + c
                if ch != ' ':
                    grid_bin[rr][cc] = 0
                    solution[rr][cc] = ch

        # === EXTRAER PALABRAS DESDE LA REJILLA YA LIMPIA ===
        # En lugar de usar palabras_info (que tiene basura acumulada), recorremos
        # la rejilla final y construimos las entradas desde cero.
        N_orig = self.tamano  # tamaño antes del bbox
        ax_raw, dn_raw = self._extraer_palabras_desde_grid()

        # Mapa para saber si una palabra está marcada como invertida en palabras_info
        info_map = {}  # (fila, col, horizontal) -> entry de palabras_info
        for p in self.palabras_info:
            info_map[(p['fila'], p['col'], p['horizontal'])] = p

        def build_entry(s, horizontal):
            new_r = off_r + (s['fila'] - rmin)
            new_c = off_c + (s['col'] - cmin)
            info = info_map.get((s['fila'], s['col'], horizontal))
            original = info['original'] if info else s['palabra']
            invertida = info['invertida'] if info else False
            preset = PISTAS_2_LETRAS.get(original, '')
            return {
                'row': new_r, 'col': new_c,
                'length': len(s['palabra']),
                'answer': s['palabra'],
                'original': original,
                'reversed': invertida,
                'compound': original in self.compuestos_set,
                'short': len(original) == 2,
                'clue': preset,
            }

        across = [build_entry(s, True) for s in ax_raw]
        down = [build_entry(s, False) for s in dn_raw]

        # === NUMERACIÓN ESTÁNDAR ===
        numbers = {}
        n = 1
        for r in range(N):
            for c in range(N):
                if grid_bin[r][c] == 1: continue
                inicia_h = (c == 0 or grid_bin[r][c-1] == 1) and \
                            (c+1 < N and grid_bin[r][c+1] == 0)
                inicia_v = (r == 0 or grid_bin[r-1][c] == 1) and \
                            (r+1 < N and grid_bin[r+1][c] == 0)
                if inicia_h or inicia_v:
                    numbers[(r, c)] = n
                    n += 1

        for entry in across + down:
            entry['number'] = numbers.get((entry['row'], entry['col']), 0)
        # Quitar las que no consiguieron número (por si quedó alguna huérfana)
        across = [e for e in across if e['number'] > 0]
        down = [e for e in down if e['number'] > 0]
        across.sort(key=lambda x: x['number'])
        down.sort(key=lambda x: x['number'])

        return {
            'date': date_str, 'edition': edition,
            'size': N,
            'grid': grid_bin,
            'solution': solution,
            'across': across,
            'down': down,
        }

    def imprimir(self):
        print()
        for fila in self.grid:
            print(' '.join(c if c != ' ' else '·' for c in fila))
        print()
        ratio = self._calcular_relleno()
        print(f"Relleno final: {ratio*100:.1f}%")
        print(f"Palabras colocadas: {len(self.palabras_info)}")
        n_inv = sum(1 for p in self.palabras_info if p['invertida'])
        n_cmp = sum(1 for p in self.palabras_info if p['original'] in self.compuestos_set)
        n_short = sum(1 for p in self.palabras_info if len(p['original']) == 2)
        print(f"  invertidas: {n_inv}")
        print(f"  compuestas: {n_cmp}")
        print(f"  de 2 letras: {n_short}")


def main():
    today = date.today().isoformat()
    gen = GeneradorCrucigrama(tamano=TAMANO, seed=today)
    gen.generar(intentos=INTENTOS)
    gen.imprimir()
    puzzle = gen.exportar_json(date_str=today, edition=1)
    OUTPUT.write_text(json.dumps(puzzle, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\n[save] {OUTPUT}")
    print(f"       {puzzle['size']}x{puzzle['size']}")
    print(f"       {len(puzzle['across'])} horizontales, {len(puzzle['down'])} verticales")


if __name__ == '__main__':
    main()
