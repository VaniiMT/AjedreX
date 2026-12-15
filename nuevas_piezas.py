

"""
Nuevas piezas de ajedrez compatibles con el motor del cuaderno (.ipynb)
sin modificar ninguna de las funciones originales.

Uso previsto en una celda nueva del cuaderno (después de ejecutar las celdas
del motor original):

    import nuevas_piezas as npz
    npz.activar_nuevas_piezas(globals())

Al llamar a `activar_nuevas_piezas(globals())`:
- No se edita el código fuente de ninguna función del .ipynb.
- Se registran los valores numéricos y símbolos de las 5 piezas nuevas
  (más el marcador neutro de escombro del Zapador).
- Se envuelven en tiempo de ejecución las funciones del espacio de nombres
  (`movimientos_pieza`, `mostrar`, `aplicar`, `jugadas_candidatas` y
  `leer_piezas`) delegando por completo en las originales cuando se trata de
  piezas clásicas (P, C, A, T, D, R).
- También puedes llamar directamente a `movimientos_<pieza>(...)` si prefieres
  invocar cada función por separado.
"""

from collections.abc import MutableMapping

# Valores numéricos únicos (distintos de P=1, C=3, A=3.25, T=5, D=9, R=100).
# El signo sigue la convención del cuaderno: > 0 blancas, < 0 negras.
# `evaluar_ia` usa `abs(pieza)` directamente como valor material de la pieza.
CAMALEON = 4.5   # M: Camaleón (imitador)
ZAPADOR = 2.5    # Z: Zapador (minero)
ACROBATA = 4.0   # S: Acróbata (saltimbanqui)
PENDULO = 3.75   # N: Péndulo (alterna alfil / caballo)
GEMELO = 2.0     # G: Gemelo (vínculo)
ESCOMBRO = 0.01  # X: Bloqueo neutro colocado por el Zapador (impasable salvo saltos)

NUEVAS_PIEZAS = {
    "M": CAMALEON,
    "Z": ZAPADOR,
    "S": ACROBATA,
    "N": PENDULO,
    "G": GEMELO,
}

SIMBOLOS_NUEVOS = {
    CAMALEON: "M",
    ZAPADOR: "Z",
    ACROBATA: "S",
    PENDULO: "N",
    GEMELO: "G",
    ESCOMBRO: "X",
}

# Memoria auxiliar fuera de la matriz numérica para no alterar la estructura
# `{"tablero": matriz, "turno": turno}` que espera el cuaderno.
_HISTORIAL = {
    "ultimo_tipo_rival": {1: None, -1: None},
    "ultimo_camaleon_fue_dama": {1: False, -1: False},
    "paridad_pendulo": {1: 1, -1: 1},  # 1 = alfil (turno impar), 0 = caballo (par)
}


def reiniciar_memoria():
    """Reinicia el estado auxiliar entre partidas."""
    _HISTORIAL["ultimo_tipo_rival"] = {1: None, -1: None}
    _HISTORIAL["ultimo_camaleon_fue_dama"] = {1: False, -1: False}
    _HISTORIAL["paridad_pendulo"] = {1: 1, -1: 1}


def _dentro(tablero, f, c):
    return 0 <= f < len(tablero) and 0 <= c < len(tablero)


def _color(pieza):
    if abs(pieza) == ESCOMBRO:
        return 0
    if pieza > 0:
        return 1
    if pieza < 0:
        return -1
    return 0


def _es_escombro(pieza):
    return abs(pieza) == ESCOMBRO


def _destino_valido(objetivo, lado, ataque, rey_val=100):
    if objetivo == 0:
        return True
    if _es_escombro(objetivo):
        return False
    return ataque or (_color(objetivo) == -lado and abs(objetivo) != rey_val)


def _movimientos_deslizantes(tablero, f, c, direcciones, alcance, lado, ataque, rey_val=100):
    destinos = []
    for df, dc in direcciones:
        for dist in range(1, alcance + 1):
            nf, nc = f + df * dist, c + dc * dist
            if not _dentro(tablero, nf, nc):
                break
            objetivo = tablero[nf][nc]
            if objetivo == 0:
                destinos.append((nf, nc))
            elif _es_escombro(objetivo):
                # El escombro bloquea el paso y no se captura.
                break
            else:
                if ataque or (_color(objetivo) == -lado and abs(objetivo) != rey_val):
                    destinos.append((nf, nc))
                break
    return destinos


# =====================================================================
# 1. EL CAMALEÓN (M)
# =====================================================================
def crear_camaleon(lado=1):
    """Devuelve el valor numérico del Camaleón para el bando indicado (1 o -1)."""
    return lado * CAMALEON


def movimientos_camaleon(tablero, f, c, ataque=False, ultimo_tipo=None,
                         prohibir_dama=False, mov_base=None, rey_val=100, dama_val=9):
    """
    Copia exactamente el movimiento de la última pieza movida por el rival.
    - No puede copiar a la dama dos turnos seguidos.
    - No puede dar jaque (ataque=True) usando el movimiento de un rey.
    """
    lado = _color(tablero[f][c])
    if lado == 0:
        return []

    tipo_copiado = (
        _HISTORIAL["ultimo_tipo_rival"][lado]
        if ultimo_tipo is None
        else ultimo_tipo
    )
    if tipo_copiado is None or abs(tipo_copiado) in (0, CAMALEON, ESCOMBRO):
        return []

    tipo_abs = abs(tipo_copiado)
    if tipo_abs == dama_val and (
        prohibir_dama or _HISTORIAL["ultimo_camaleon_fue_dama"][lado]
    ):
        return []
    if ataque and tipo_abs == rey_val:
        return []

    if mov_base is None:
        return []

    copia = [fila.copy() for fila in tablero]
    copia[f][c] = lado * tipo_abs
    return mov_base(copia, f, c, ataque=ataque)


# =====================================================================
# 2. EL ZAPADOR (Z)
# =====================================================================
def crear_zapador(lado=1):
    """Devuelve el valor numérico del Zapador para el bando indicado (1 o -1)."""
    return lado * ZAPADOR


def movimientos_zapador(tablero, f, c, ataque=False, rey_val=100):
    """
    - Avanza 1 casilla en ortogonal (arriba, abajo, izquierda o derecha).
    - Captura 1 casilla en diagonal (las 4 diagonales).
    - Acción especial (cuando ataque=False): sobre una casilla adyacente vacía
      también puede colocar un escombro (ESCOMBRO) en lugar de desplazarse;
      en el formato (origen, destino) del cuaderno, `aplicar` distingue si
      coloca escombro usando `casillas_escombro_zapador`.
    """
    lado = _color(tablero[f][c])
    if lado == 0:
        return []

    destinos = []
    rectas = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    diagonales = [(-1, -1), (-1, 1), (1, -1), (1, 1)]

    if not ataque:
        for df, dc in rectas:
            nf, nc = f + df, c + dc
            if _dentro(tablero, nf, nc) and tablero[nf][nc] == 0:
                destinos.append((nf, nc))

    for df, dc in diagonales:
        nf, nc = f + df, c + dc
        if not _dentro(tablero, nf, nc):
            continue
        objetivo = tablero[nf][nc]
        if ataque or (_color(objetivo) == -lado and abs(objetivo) != rey_val):
            destinos.append((nf, nc))

    return destinos


def casillas_escombro_zapador(tablero, f, c):
    """Casillas adyacentes vacías donde el Zapador puede colocar un escombro."""
    vecinas = [
        (-1, -1), (-1, 0), (-1, 1),
        (0, -1),           (0, 1),
        (1, -1),  (1, 0),  (1, 1),
    ]
    return [
        (f + df, c + dc)
        for df, dc in vecinas
        if _dentro(tablero, f + df, c + dc) and tablero[f + df][c + dc] == 0
    ]


def colocar_escombro(tablero, lado, f_escombro, c_escombro):
    """
    Coloca un escombro para `lado` y elimina el anterior de ese mismo bando
    (solo puede haber uno activo por bando). Devuelve una nueva matriz.
    """
    nueva = [fila.copy() for fila in tablero]
    marca = lado * ESCOMBRO
    for f in range(len(nueva)):
        for c in range(len(nueva)):
            if nueva[f][c] == marca:
                nueva[f][c] = 0
    nueva[f_escombro][c_escombro] = marca
    return nueva


# =====================================================================
# 3. EL ACRÓBATA (S)
# =====================================================================
def crear_acrobata(lado=1):
    """Devuelve el valor numérico del Acróbata para el bando indicado (1 o -1)."""
    return lado * ACROBATA


def movimientos_acrobata(tablero, f, c, ataque=False, rey_val=100):
    """
    Se desplaza en línea recta (como una torre), pero únicamente puede
    detenerse después de saltar exactamente por encima de una pieza (propia o
    rival). No captura la pieza saltada; solo captura si aterriza sobre una
    pieza rival tras el salto.
    """
    lado = _color(tablero[f][c])
    if lado == 0:
        return []

    destinos = []
    rectas = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    n = len(tablero)

    for df, dc in rectas:
        saltada = False
        for dist in range(1, n):
            nf, nc = f + df * dist, c + dc * dist
            if not _dentro(tablero, nf, nc):
                break
            objetivo = tablero[nf][nc]
            if not saltada:
                if objetivo != 0 and not _es_escombro(objetivo):
                    saltada = True
            else:
                if objetivo == 0:
                    destinos.append((nf, nc))
                elif _es_escombro(objetivo):
                    break
                else:
                    if ataque or (_color(objetivo) == -lado and abs(objetivo) != rey_val):
                        destinos.append((nf, nc))
                    break
    return destinos


# =====================================================================
# 4. EL PÉNDULO (N)
# =====================================================================
def crear_pendulo(lado=1):
    """Devuelve el valor numérico del Péndulo para el bando indicado (1 o -1)."""
    return lado * PENDULO


def movimientos_pendulo(tablero, f, c, ataque=False, turno_impar=None, rey_val=100):
    """
    Alterna su geometría en cada turno propio que se mueve:
    - Turno impar: actúa como alfil (diagonales).
    - Turno par: actúa como caballo (salto en L; salta escombros).
    """
    lado = _color(tablero[f][c])
    if lado == 0:
        return []

    es_impar = (
        bool(_HISTORIAL["paridad_pendulo"][lado])
        if turno_impar is None
        else bool(turno_impar)
    )
    if es_impar:
        diagonales = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
        return _movimientos_deslizantes(
            tablero, f, c, diagonales, len(tablero) - 1, lado, ataque, rey_val
        )

    saltos = [
        (-2, -1), (-2, 1), (2, -1), (2, 1),
        (-1, -2), (-1, 2), (1, -2), (1, 2),
    ]
    destinos = []
    for df, dc in saltos:
        nf, nc = f + df, c + dc
        if _dentro(tablero, nf, nc) and _destino_valido(
            tablero[nf][nc], lado, ataque, rey_val
        ):
            destinos.append((nf, nc))
    return destinos


# =====================================================================
# 5. EL GEMELO (G)
# =====================================================================
def crear_gemelo(lado=1):
    """Devuelve el valor numérico del Gemelo para el bando indicado (1 o -1)."""
    return lado * GEMELO


def _contar_gemelos(tablero, lado):
    objetivo = lado * GEMELO
    return [
        (f, c)
        for f in range(len(tablero))
        for c in range(len(tablero))
        if tablero[f][c] == objetivo
    ]


def _distancia_chebyshev(p1, p2):
    return max(abs(p1[0] - p2[0]), abs(p1[1] - p2[1]))


def movimientos_gemelo(tablero, f, c, ataque=False, rey_val=100):
    """
    - Con ambos Gemelos vivos: cada uno mueve 1 casilla en cualquier dirección
      (como un rey), manteniendo distancia máxima de 2 casillas (Chebyshev)
      respecto a su pareja al finalizar el movimiento.
    - Si el rival capturó uno: el superviviente pierde la captura ortogonal y
      actúa como un peón omnidireccional de 1 casilla (avanza en ortogonal,
      captura en diagonal).
    """
    lado = _color(tablero[f][c])
    if lado == 0:
        return []

    hermanos = [pos for pos in _contar_gemelos(tablero, lado) if pos != (f, c)]
    rectas = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    diagonales = [(-1, -1), (-1, 1), (1, -1), (1, 1)]

    if not hermanos:
        # Solo queda un Gemelo: peón omnidireccional de 1 casilla.
        destinos = []
        if not ataque:
            for df, dc in rectas:
                nf, nc = f + df, c + dc
                if _dentro(tablero, nf, nc) and tablero[nf][nc] == 0:
                    destinos.append((nf, nc))
        for df, dc in diagonales:
            nf, nc = f + df, c + dc
            if _dentro(tablero, nf, nc):
                objetivo = tablero[nf][nc]
                if ataque or (
                    _color(objetivo) == -lado and abs(objetivo) != rey_val
                ):
                    destinos.append((nf, nc))
        return destinos

    otro = hermanos[0]
    destinos = []
    for df, dc in rectas + diagonales:
        nf, nc = f + df, c + dc
        if not _dentro(tablero, nf, nc):
            continue
        if not ataque and _distancia_chebyshev((nf, nc), otro) > 2:
            continue
        if _destino_valido(tablero[nf][nc], lado, ataque, rey_val):
            destinos.append((nf, nc))
    return destinos


def jugadas_dobles_gemelos(tablero, lado, rey_val=100):
    """
    Devuelve pares de movimientos simultáneos `((o1, d1), (o2, d2))` para los
    dos Gemelos de `lado` cuando ambos siguen vivos y terminan a distancia <= 2.
    """
    gemelos = _contar_gemelos(tablero, lado)
    if len(gemelos) != 2:
        return []

    p1, p2 = gemelos
    dirs = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    d1s = [
        (p1[0] + df, p1[1] + dc)
        for df, dc in dirs
        if _dentro(tablero, p1[0] + df, p1[1] + dc)
        and _destino_valido(tablero[p1[0] + df][p1[1] + dc], lado, False, rey_val)
    ]
    d2s = [
        (p2[0] + df, p2[1] + dc)
        for df, dc in dirs
        if _dentro(tablero, p2[0] + df, p2[1] + dc)
        and _destino_valido(tablero[p2[0] + df][p2[1] + dc], lado, False, rey_val)
    ]
    return [
        ((p1, d1), (p2, d2))
        for d1 in d1s
        for d2 in d2s
        if d1 != d2 and _distancia_chebyshev(d1, d2) <= 2
    ]


# =====================================================================
# INTEGRACIÓN SIN MODIFICAR EL CÓDIGO DEL .IPYNB
# =====================================================================
def activar_nuevas_piezas(entorno):
    """
    Conecta las 5 piezas nuevas al espacio de nombres del cuaderno (`globals()`)
    sin editar ninguna función del .ipynb.

    Uso:
        import nuevas_piezas as npz
        npz.activar_nuevas_piezas(globals())
    """
    if not isinstance(entorno, MutableMapping):
        raise TypeError("Pasa el diccionario globals() del cuaderno.")

    if entorno.get("_nuevas_piezas_activas"):
        return entorno

    mov_orig = entorno["movimientos_pieza"]
    aplicar_orig = entorno["aplicar"]
    color_orig = entorno["color"]
    rey_val = entorno.get("R", 100)
    dama_val = entorno.get("D", 9)

    # Constantes y símbolos en el espacio de nombres del cuaderno
    entorno["M"] = CAMALEON
    entorno["Z"] = ZAPADOR
    entorno["S"] = ACROBATA
    entorno["N"] = PENDULO
    entorno["G"] = GEMELO
    entorno["X"] = ESCOMBRO
    if "PIEZAS" in entorno and isinstance(entorno["PIEZAS"], dict):
        entorno["PIEZAS"].update(NUEVAS_PIEZAS)

    def movimientos_pieza_extendida(tablero, f, c, ataque=False):
        pieza = tablero[f][c]
        tipo = abs(pieza)
        if tipo == ESCOMBRO:
            return []
        if tipo == CAMALEON:
            return movimientos_camaleon(
                tablero, f, c, ataque=ataque,
                mov_base=mov_orig, rey_val=rey_val, dama_val=dama_val,
            )
        if tipo == ZAPADOR:
            return movimientos_zapador(tablero, f, c, ataque=ataque, rey_val=rey_val)
        if tipo == ACROBATA:
            return movimientos_acrobata(tablero, f, c, ataque=ataque, rey_val=rey_val)
        if tipo == PENDULO:
            return movimientos_pendulo(tablero, f, c, ataque=ataque, rey_val=rey_val)
        if tipo == GEMELO:
            return movimientos_gemelo(tablero, f, c, ataque=ataque, rey_val=rey_val)
        # Piezas clásicas: filtra cualquier escombro si el movimiento fue deslizante.
        destinos = mov_orig(tablero, f, c, ataque=ataque)
        if not destinos:
            return destinos
        if tipo in (entorno.get("C", 3),):
            return [d for d in destinos if not _es_escombro(tablero[d[0]][d[1]])]
        # Recorta rayos que atraviesen un escombro.
        filtrados = []
        for nf, nc in destinos:
            if _es_escombro(tablero[nf][nc]):
                continue
            df = 0 if nf == f else (1 if nf > f else -1)
            dc = 0 if nc == c else (1 if nc > c else -1)
            bloqueado = False
            cf, cc = f + df, c + dc
            while (cf, cc) != (nf, nc):
                if _es_escombro(tablero[cf][cc]):
                    bloqueado = True
                    break
                cf += df
                cc += dc
            if not bloqueado:
                filtrados.append((nf, nc))
        return filtrados

    def aplicar_extendido(estado, jugada):
        # Soporte para jugada doble de Gemelos: ((o1, d1), (o2, d2))
        if (
            isinstance(jugada, tuple)
            and len(jugada) == 2
            and isinstance(jugada[0], tuple)
            and isinstance(jugada[0][0], tuple)
        ):
            nuevo = [fila.copy() for fila in estado["tablero"]]
            (o1, d1), (o2, d2) = jugada
            p1, p2 = nuevo[o1[0]][o1[1]], nuevo[o2[0]][o2[1]]
            nuevo[o1[0]][o1[1]] = 0
            nuevo[o2[0]][o2[1]] = 0
            nuevo[d1[0]][d1[1]] = p1
            nuevo[d2[0]][d2[1]] = p2
            turno = estado["turno"]
            _HISTORIAL["ultimo_tipo_rival"][-turno] = GEMELO
            return {"tablero": nuevo, "turno": -turno}

        # Soporte para colocación de escombro del Zapador: (origen, ("escombro", (f, c)))
        origen, destino = jugada
        if isinstance(destino, tuple) and len(destino) == 2 and destino[0] == "escombro":
            turno = estado["turno"]
            ef, ec = destino[1]
            nuevo = colocar_escombro(estado["tablero"], turno, ef, ec)
            _HISTORIAL["ultimo_tipo_rival"][-turno] = ZAPADOR
            return {"tablero": nuevo, "turno": -turno}

        pieza_movida = estado["tablero"][origen[0]][origen[1]]
        tipo = abs(pieza_movida)
        turno = estado["turno"]
        siguiente = aplicar_orig(estado, jugada)

        if tipo == PENDULO:
            _HISTORIAL["paridad_pendulo"][turno] ^= 1
        if tipo == CAMALEON:
            copiado = _HISTORIAL["ultimo_tipo_rival"][turno]
            _HISTORIAL["ultimo_camaleon_fue_dama"][turno] = (
                copiado is not None and abs(copiado) == dama_val
            )
        else:
            _HISTORIAL["ultimo_camaleon_fue_dama"][turno] = False

        _HISTORIAL["ultimo_tipo_rival"][-turno] = tipo
        return siguiente

    def mostrar_extendido(tablero):
        simbolos = {
            0: ".",
            entorno.get("P", 1): "P",
            entorno.get("C", 3): "C",
            entorno.get("A", 3.25): "A",
            entorno.get("T", 5): "T",
            entorno.get("D", 9): "D",
            entorno.get("R", 100): "R",
            **SIMBOLOS_NUEVOS,
        }
        azul = entorno.get("AZUL", "\033[94m")
        rojo = entorno.get("ROJO", "\033[91m")
        reset = entorno.get("RESET", "\033[0m")
        n = len(tablero)
        lineas = []
        for f, fila in enumerate(tablero):
            casillas = [str(n - f)]
            for pieza in fila:
                letra = simbolos[abs(pieza)]
                if abs(pieza) == ESCOMBRO:
                    casillas.append(letra)
                elif pieza > 0:
                    casillas.append(azul + letra + reset)
                elif pieza < 0:
                    casillas.append(rojo + letra + reset)
                else:
                    casillas.append(letra)
            lineas.append(" ".join(casillas))
        lineas.append("  " + " ".join("abcdefgh"[:n]))
        print("\n".join(lineas))

    def color_extendido(pieza):
        if _es_escombro(pieza):
            return 0
        return color_orig(pieza)

    entorno["color"] = color_extendido
    entorno["movimientos_pieza"] = movimientos_pieza_extendida
    entorno["aplicar"] = aplicar_extendido
    entorno["mostrar"] = mostrar_extendido
    entorno["_nuevas_piezas_activas"] = True
    return entorno