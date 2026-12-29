"""Reglas de las columnas AO:AT de Prueba_1F."""
LABOUR = [(f"Labour{i}Cantidad", f"Labour{i}Horas") for i in range(1, 5)]
ENTRADAS = ["Frecuencia", "UnidadTiempo", "S", "O", "D"] + [c for p in LABOUR for c in p]
SALIDAS = ["RPN", "Criticidad", "ClasificacionTarea", "IntervencionesAnio", "HH_Intervencion", "HH_Anio"]
POR_ANIO = {"día": 365, "semana": 52, "mes": 12, "año": 1}


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def calcular(f):
    sod = [f.get(k, "") for k in ("S", "O", "D")]
    if any(v in ("", None) for v in sod):
        rpn = "pendiente"
    elif all(num(v) and v == int(v) and 1 <= v <= 10 for v in sod):
        rpn = int(sod[0] * sod[1] * sod[2])
    else:
        rpn = "error"

    crit = ("baja" if rpn < 100 else "media" if rpn < 200 else "alta") if num(rpn) else rpn

    if rpn == "error":
        clase = "error"
    elif (num(sod[0]) and sod[0] >= 9) or (num(rpn) and rpn >= 200):
        clase = "critica"
    else:
        clase = "no_critica" if num(rpn) else "pendiente"

    frec = f.get("Frecuencia", "")
    base = POR_ANIO.get(str(f.get("UnidadTiempo", "")).lower())
    interv = base / frec if base and num(frec) and frec > 0 else "pendiente"

    pares = [(f.get(c, ""), f.get(h, "")) for c, h in LABOUR]
    completos = [c * h for c, h in pares if num(c) and num(h)]
    incompleto = any(num(c) != num(h) for c, h in pares)
    hh = "pendiente" if incompleto or not completos else sum(completos)

    anual = interv * hh if num(interv) and num(hh) else "pendiente"
    return dict(zip(SALIDAS, [rpn, crit, clase, interv, hh, anual]))


def coincide(a, b):
    return abs(a - b) < 1e-6 if num(a) and num(b) else str(a) == str(b)
