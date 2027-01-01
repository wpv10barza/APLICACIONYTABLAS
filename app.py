import json
import os
from urllib.parse import quote

import streamlit as st

import consulta
import estudio
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from reglas import ENTRADAS, SALIDAS, calcular, coincide

API = "https://sheets.googleapis.com/v4/spreadsheets/"
FILA_ENCABEZADO = {"Data": 4}  # las demás pestañas usan la fila 1


def pedir(ruta, **params):
    info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
    cred = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    url = API + os.environ["SPREADSHEET_ID"].strip() + ruta
    r = AuthorizedSession(cred).get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def leer(hoja):
    nombre = "'" + hoja.replace("'", "''") + "'"
    return pedir("/values/" + quote(nombre, safe=""),
                 valueRenderOption="UNFORMATTED_VALUE").get("values", [])


def rellenar(filas, ancho):
    return [list(f) + [""] * (ancho - len(f)) for f in filas]


def comparar(entradas, en_hoja):
    python = calcular(entradas)
    tabla = [{"Resultado": k, "Sheets": str(v), "Python": str(python[k]),
              "Estado": "coincide" if coincide(v, python[k]) else "NO coincide"}
             for k, v in zip(SALIDAS, en_hoja)]
    st.table(tabla)
    ok = sum(t["Estado"] == "coincide" for t in tabla)
    (st.success if ok == len(SALIDAS) else st.error)(f"{ok} de {len(SALIDAS)} coinciden")


def ver_prueba(filas):
    if len(filas) < 2 or any(h not in filas[0] for h in ENTRADAS + SALIDAS):
        st.error("Prueba_1F: faltan la fila 2 o columnas esperadas.")
        return
    fila = dict(zip(filas[0], rellenar([filas[1]], len(filas[0]))[0]))
    comparar(fila, [fila[k] for k in SALIDAS])


def ver_simulador(filas):
    f = rellenar(filas, 4)
    f += [[""] * 4 for _ in range(25 - len(f))]
    if f[3][0] != "Dato" or f[18][0] != "Resultado":
        st.info("Hoja 1 todavía no tiene el diseño del simulador.")
        return
    st.write("Comprueba la columna Simulado (C).")
    comparar(dict(zip(ENTRADAS, [x[2] for x in f[4:17]])), [x[2] for x in f[19:25]])


def ver_tabla(hoja, filas):
    n = FILA_ENCABEZADO.get(hoja, 1)
    if len(filas) < n:
        st.info("La pestaña está vacía.")
        return
    datos = filas[n:]
    ancho = max(len(x) for x in filas[n - 1:])
    nombres = []
    for i, h in enumerate(rellenar([filas[n - 1]], ancho)[0], 1):
        h = str(h) or f"col {i}"
        nombres.append(f"{h} ({i})" if h in nombres else h)
    registros = [[str(v) for v in x] for x in rellenar(datos, ancho) if any(v != "" for v in x)]
    texto = st.text_input("Buscar (por ejemplo, un TareaId)").strip().lower()
    if texto:
        registros = [x for x in registros if any(texto in v.lower() for v in x)]
    st.write(f"{len(registros)} filas")
    st.dataframe([dict(zip(nombres, x)) for x in registros])


st.set_page_config(page_title="T26 · FMECA", layout="wide")
st.title("T26 · Aplicación y tablas")
st.caption("Solo lectura: no escribe en Google Sheets.")
vista = st.radio("Vista", ["Tablas","Consulta integrada","Lote técnico","Cronómetro","Resultados"],
                 horizontal=True, disabled="actual" in st.session_state, key="vista_t26")
if "actual" in st.session_state or vista in ("Lote técnico","Cronómetro","Resultados"):
    estudio.mostrar(leer, vista)
    st.stop()
if vista == "Consulta integrada":
    consulta.mostrar(leer, FILA_ENCABEZADO)
    st.stop()
st.button("Actualizar")
try:
    hojas = [s["properties"]["title"]
             for s in pedir("", fields="sheets.properties.title")["sheets"]]
    hoja = st.selectbox("Pestaña", hojas,
                        index=hojas.index("Prueba_1F") if "Prueba_1F" in hojas else 0)
    filas = leer(hoja)
except Exception as e:
    codigo = getattr(getattr(e, "response", None), "status_code", "")
    st.error(f"No se pudo leer Google Sheets: {type(e).__name__} {codigo}")
    st.stop()

if hoja == "Prueba_1F":
    ver_prueba(filas)
elif hoja == "Hoja 1":
    ver_simulador(filas)
else:
    ver_tabla(hoja, filas)

consulta.mostrar(leer, FILA_ENCABEZADO)
