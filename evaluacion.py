"""Muestra, reloj monotónico y registros de la evaluación pareada de T26."""
import csv
import io
import json
import time
from datetime import datetime, timezone

from reglas import calcular


def normalizar_id(valor):
    t = str(valor).strip()
    return t[:-2] if t.endswith(".0") and t[:-2].isdigit() else t


def buscar_tarea(filas, hoja, n, tarea_id):
    if len(filas) < n:
        raise ValueError(f"{hoja}: sin encabezados")
    enc = [str(v).strip() for v in filas[n - 1]]
    cols = [i for i, h in enumerate(enc) if h.lower() == "tareaid"]
    if len(cols) != 1:
        raise ValueError(f"{hoja}: TareaId ausente o duplicado")
    if hoja == "Data" and cols[0] != 4:
        raise ValueError("Data: TareaId debe estar en la columna E")
    salida = []
    for numero, fila in enumerate(filas[n:], n + 1):
        if cols[0] >= len(fila) or normalizar_id(fila[cols[0]]) != tarea_id:
            continue
        registro = {}
        for i, h in enumerate(enc):
            nombre = h or f"Columna {i + 1}"
            if nombre in registro:
                nombre = f"{nombre} ({i + 1})"
            registro[nombre] = fila[i] if i < len(fila) else ""
        salida.append({"hoja": hoja, "fila": numero, "registro": registro})
    return salida


def muestra(data, amef):
    if not amef or not data:
        raise ValueError("Faltan las hojas de origen")
    campos = amef[0]
    ids = []
    for fila in amef[1:]:
        r = dict(zip(campos, fila))
        if r.get("Paso o función") and r.get("Acción recomendada"):
            ids.append(normalizar_id(r.get("TareaId")))
    if len(ids) != 15 or len(set(ids)) != 15:
        raise ValueError("Se requieren exactamente 15 fichas distintas con función y acción recomendada.")
    casos = {}
    for tid in ids:
        d = buscar_tarea(data, "Data", 4, tid)
        a = buscar_tarea(amef, "AMEF_T26", 1, tid)
        if not tid.isdigit() or len(d) != 1 or len(a) != 1:
            raise ValueError(f"{tid} · Se requiere una fila única en cada hoja")
        verificar_vinculo(tid, d, a)
        casos[tid] = d + a
    return casos


def verificar_vinculo(tid, d, a):
    if len(d) != 1 or len(a) != 1:
        raise ValueError(f"{tid} · Se requiere una fila única en cada hoja")
    x, y = d[0]["registro"], a[0]["registro"]
    pares = (("EstrategiaId", "EstrategiaId"), ("Nombre", "Tarea"),
             ("ItemMantenible", "Componente"), ("ModoDeFalla", "Modo de falla"),
             ("Frecuencia", "Frecuencia"), ("UnidadTiempo", "UnidadTiempo"))
    if (any(not x.get(k) or x[k] != y.get(v) for k, v in pares)
            or y.get("Vínculo") != "vinculada" or y.get("HojaOrigen") != "Data"
            or y.get("FilaOrigen") != d[0]["fila"] or y.get("Coincidencias de ID") != 1
            or str(x.get("Eliminar", "")).strip().upper() == "X"):
        raise ValueError(f"{tid} · Revisar vínculo, exclusión o discrepancia entre hojas")


def referencia_hvac(x):
    if ("HVAC1" in str(x.get("Nombre","")).upper()
            and str(x.get("ItemMantenible","")).casefold().startswith("sistema de hvac")
            and x.get("Frecuencia") == 1 and x.get("UnidadTiempo") == "Mes"):
        return "HVAC1 · Sheets indica 1 mes. El estudio propone 3 meses de forma provisional. Pendiente de validación."
    return ""


def ficha(tid, registros):
    d, a = registros
    x = d["registro"]
    return {"TareaId": tid, "Data": d["fila"], "AMEF_T26": a["fila"],
            "EstrategiaId": x["EstrategiaId"], "Tarea": x["Nombre"],
            "Modo": x["ModoDeFalla"], "Frecuencia": x["Frecuencia"],
            "Unidad": x["UnidadTiempo"], "Nota de frecuencia": referencia_hvac(x)}


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class Reloj:
    PASOS = ("Inicio", "Propuesta", "Inicio_revision", "Fin_revision", "Cierre")

    def __init__(self):
        self.marcas = {}
        self.pausas = []
        self.pausa = None
        self.avanzar()

    def avanzar(self):
        if self.pausa or len(self.marcas) >= len(self.PASOS):
            raise ValueError("Reloj en pausa o cerrado")
        self.marcas[self.PASOS[len(self.marcas)]] = (time.monotonic(), utc())

    def pausar(self, motivo):
        if self.pausa or "Cierre" in self.marcas or not motivo.strip():
            raise ValueError("Se requiere un motivo y un reloj activo")
        self.pausa = (time.monotonic(), utc(), motivo.strip())

    def reanudar(self):
        if not self.pausa:
            raise ValueError("No existe una pausa abierta")
        t, inicio, motivo = self.pausa
        self.pausas.append((t, time.monotonic(), inicio, utc(), motivo))
        self.pausa = None

    def neto(self):
        fin = (self.pausa or self.marcas.get("Cierre") or (time.monotonic(),))[0]
        return max(0, fin - self.marcas["Inicio"][0] - sum(b-a for a,b,*_ in self.pausas))

    def registro(self):
        m = self.marcas
        if "Cierre" not in m:
            raise ValueError("Medición incompleta")
        inicio, fin = m["Inicio_revision"][0], m["Fin_revision"][0]
        paradas = sum(max(0, min(fin, b)-max(inicio, a)) for a,b,*_ in self.pausas)
        return {**{k + "_UTC": v[1] for k,v in m.items()},
                "Bruto_s": m["Cierre"][0]-m["Inicio"][0], "Neto_s": self.neto(),
                "Revision_neta_s": max(0, fin-inicio-paradas),
                "Pausas_s": sum(b-a for a,b,*_ in self.pausas),
                "Interrupciones": len(self.pausas),
                "Detalle_pausas": json.dumps([p[2:] for p in self.pausas], ensure_ascii=False)}


def exportar(filas):
    if not filas:
        raise ValueError("Sin filas")
    def seguro(valor):
        if isinstance(valor, str) and valor.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + valor
        return valor
    f = io.StringIO(newline="")
    cols = list(dict.fromkeys(k for r in filas for k in r))
    w = csv.DictWriter(f, fieldnames=cols, delimiter=";", quoting=csv.QUOTE_ALL)
    w.writeheader()
    for r in filas:
        w.writerow({k: seguro(v) for k,v in r.items()})
    return f.getvalue().encode("utf-8-sig")


def tablas(casos, historial):
    reales = {(r["TareaId"], r["Método"]): r for r in historial
              if r["Tipo"] == "Oficial" and r["Estado"] == "Cerrado"}
    tiempos, concordancia, planes = [], [], []
    for tid in casos:
        m, a = (reales.get((tid, metodo)) for metodo in ("Manual", "Asistido"))
        tm = m["Neto_s"]/60 if m else None
        ta = a["Neto_s"]/60 if a else None
        par = bool(m and a and m["Referencia"] == a["Referencia"])
        tiempos.append({"TareaId":tid, "Manual_min":tm, "Asistido_min":ta,
                        "Diferencia_min":tm-ta if par else None,
                        "Reducción_%":100*(tm-ta)/tm if par and tm > 0 else None,
                        "Par":"Completo" if par else "Pendiente"})
        fila = {"TareaId": tid}
        for metodo, r in (("Manual",m), ("Asistido",a)):
            fila["Modo_"+metodo] = r["Modo identificado"] if r else None
            fila["Nivel_"+metodo] = r["Criticidad"] if r else None
            fila["Coincide_nivel_"+metodo] = (r["Criticidad"] == r["Nivel experto"]) if r else None
            fila["Coincide_clase_"+metodo] = (r["ClasificacionTarea"] == r["Clase experta"]) if r else None
            fila["Identificación_"+metodo] = r["Identificación"] if r else None
            planes.append({"TareaId":tid, "Método":metodo, **{k:r[k] if r else None
                           for k in ("Plan","Decisión","Validada","Aprobada","Aplicada","Verificada","Sustento")}})
        concordancia.append(fila)
    return tiempos, concordancia, planes
