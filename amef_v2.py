"""Tabla AMEF de proceso (orden de la plantilla AMEFP). S, O y D los llena el especialista."""
import csv
import io
import json

COLUMNAS = ["Pasos del proceso / Función", "ID", "Producto", "Proceso", "Modo de falla potencial",
            "Efecto potencial", "Severidad", "Clasificación", "Causa potencial",
            "Control de prevención", "Ocurrencia", "Control de detección", "Detección", "NPR",
            "Acciones recomendadas", "Responsable y fecha meta", "Acciones tomadas",
            "Severidad 2", "Ocurrencia 2", "Detección 2", "NPR 2",
            "Hipótesis por verificar", "Estado IA", "Revisión especialista"]


def textos(fila, campo, fuente=""):
    items = json.loads(fila.get(campo) or "[]")
    return " | ".join(i["texto"] for i in items if any(fuente in e for e in i["evidencia"]))


def seguro(v):
    v = str(v)
    return "'" + v if v.startswith(("=", "+", "-", "@")) else v


def exportar(resultados):
    salida = io.StringIO()
    w = csv.writer(salida)
    w.writerow(COLUMNAS)
    for n, f in enumerate(resultados, 2):
        d = dict.fromkeys(COLUMNAS, "")
        d.update({
            "Pasos del proceso / Función": textos(f, "funcion"), "ID": f.get("TareaId", ""),
            "Proceso": f.get("Tarea", ""), "Modo de falla potencial": f.get("Modo", ""),
            "Efecto potencial": textos(f, "efectos"), "Causa potencial": textos(f, "causas"),
            "Control de prevención": textos(f, "controles", "Control de prevención"),
            "Control de detección": textos(f, "controles", "Control de detección"),
            "Acciones recomendadas": textos(f, "acciones"),
            "Hipótesis por verificar": textos(f, "hipotesis"), "Estado IA": f.get("Estado", ""),
            "Revisión especialista": "Pendiente"})
        d = {k: seguro(v) for k, v in d.items()}
        d["NPR"] = f'=IF(G{n}*K{n}*M{n}=0,"",G{n}*K{n}*M{n})'
        d["NPR 2"] = f'=IF(R{n}*S{n}*T{n}=0,"",R{n}*S{n}*T{n})'
        w.writerow([d[c] for c in COLUMNAS])
    return salida.getvalue().encode("utf-8-sig")
