"""Crea feature/t26-amef-v2 desde a094ec5. Ejecutar dentro del repo APLICACIONYTABLAS.
Uso: python crear_rama_v2.py [--sin-push]"""
import pathlib
import subprocess
import sys

BASE, RAMA = "a094ec5", "feature/t26-amef-v2"


def sh(*c):
    subprocess.run(c, check=True)


def cambiar(archivo, viejo, nuevo):
    p = pathlib.Path(archivo)
    s = p.read_text(encoding="utf-8")
    assert s.count(viejo) == 1, f"{archivo}: no encontré exactamente una vez {viejo[:40]!r}"
    p.write_text(s.replace(viejo, nuevo), encoding="utf-8")


AMEF = '''"""Tabla AMEF de proceso (orden de la plantilla AMEFP). S, O y D los llena el especialista."""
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
'''

PRUEBA = '''import csv
import io
import json

import amef_v2


def test_tabla_amef():
    item = [{"texto": "=x", "evidencia": ["AMEF_T26.fila2.Control de detección"]}]
    datos = amef_v2.exportar([{"TareaId": "1", "controles": json.dumps(item)}])
    fila = next(csv.DictReader(io.StringIO(datos.decode("utf-8-sig"))))
    assert fila["Control de detección"] == "'=x"
    assert fila["Control de prevención"] == "" and fila["Severidad"] == ""
    assert fila["NPR"].startswith("=IF(G2*K2*M2")
'''

if subprocess.run(["git", "status", "--porcelain", "-uno"], capture_output=True, text=True).stdout.strip():
    sys.exit("Hay cambios sin guardar; no hago nada.")
sh("git", "fetch", "-q", "origin", "feature/t26-fmeca-ia")
sh("git", "switch", "-c", RAMA, BASE)          # falla si la rama ya existe
pathlib.Path("amef_v2.py").write_text(AMEF, encoding="utf-8")
pathlib.Path("test_amef_v2.py").write_text(PRUEBA, encoding="utf-8")

# 1) Menos tokens: el modelo ve e1, e2... en vez de repetir referencias largas
cambiar("fmeca_ia.py", "def validar(texto, evidencia):", '''def leer_json(texto):
    if not isinstance(texto, str):
        raise ValueError("Respuesta sin texto")
    return json.loads(texto[texto.find("{"):texto.rfind("}") + 1])


def expandir(texto, alias):
    datos = leer_json(texto)
    if not isinstance(datos, dict):
        raise ValueError("Formato FMECA inesperado")
    return json.dumps({k: [alias.get(x, x) if isinstance(x, str) else x for x in v]
                       if isinstance(v, list) else v for k, v in datos.items()})


def validar(texto, evidencia):''')
cambiar("fmeca_ia.py", '    datos = json.loads(re.sub(r"^\\s*```(?:json)?\\s*|\\s*```\\s*$", "", texto.strip()))\n',
        '    datos = leer_json(texto)\n')
cambiar("fmeca_ia.py", '    payload = {"fuentes_permitidas": opciones(evidencia), "datos": evidencia}\n',
        '''    corto = {ref: f"e{i}" for i, ref in enumerate(evidencia, 1)}
    payload = {"fuentes_permitidas": {c: [corto[r] for r in refs]
                                      for c, refs in opciones(evidencia).items()},
               "datos": {corto[r]: {"campo": r.split(".", 2)[-1], "valor": v}
                         for r, v in evidencia.items()}}
''')
cambiar("fmeca_ia.py", "json.dumps(payload, ensure_ascii=False)}",
        'json.dumps(payload, ensure_ascii=False, separators=(",", ":"))}')
cambiar("fmeca_ia.py", "    return validar(texto, evidencia)",
        "    return validar(expandir(texto, {v: k for k, v in corto.items()}), evidencia)")

# 2) HTTP 503: hasta dos reintentos con espera
cambiar("fmeca_ia.py", "import re\n", "import re\nimport time\n")
cambiar("fmeca_ia.py", "    r = requests.post(url, headers=cfg.authenticate(), json=cuerpo, timeout=120)\n",
        '''    for espera in (2, 6, None):
        r = requests.post(url, headers=cfg.authenticate(), json=cuerpo, timeout=120)
        if r.status_code != 503 or espera is None:
            break
        time.sleep(espera)
''')

# 3) Guardar el motivo del ValueError y descargar la tabla AMEF
cambiar("estudio.py", '                    fila["Estado"] = f"Error {type(exc).__name__} {code}"\n',
        '''                    motivo = str(exc)[:80] if isinstance(exc, ValueError) else code
                    fila["Estado"] = f"Error {type(exc).__name__} {motivo}"
''')
cambiar("estudio.py", '        descarga("T26_lote_tecnico", list(resultados.values()))\n',
        '''        descarga("T26_lote_tecnico", list(resultados.values()))
        st.download_button("Descargar tabla AMEF v2", amef_v2.exportar(resultados.values()),
                           "T26_AMEF_v2.csv", "text/csv")
''')
cambiar("estudio.py", "import fmeca_ia as ia\n", "import amef_v2\nimport fmeca_ia as ia\n")

# 4) Prueba antigua desactualizada (ya fallaba en a094ec5)
p = pathlib.Path("test_consulta.py")
s = p.read_text(encoding="utf-8")
p.write_text(s[:s.index("def test_descarta_sin_evidencia")] + '''def test_descarta_sin_evidencia():
    ref = "AMEF_T26.fila2.Causa potencial"
    r = validar('{"causas": ["%s", "inventada"]}' % ref, {ref: "a"})
    assert [x["texto"] for x in r["causas"]] == ["a"]
    assert r["efectos"] == []
''', encoding="utf-8")

sh(sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider")   # si falla, no se publica
sh("git", "add", "amef_v2.py", "test_amef_v2.py", "fmeca_ia.py", "estudio.py", "test_consulta.py")
sh("git", "commit", "-qm", "T26 AMEF v2: tabla AMEF, prompt compacto y reintento 503")
if "--sin-push" not in sys.argv:
    sh("git", "push", "-u", "origin", RAMA)
sh("git", "log", "--oneline", "-1")
