import json
import os
from urllib.parse import quote

import streamlit as st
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




def normalizar_id(valor):
    texto = str(valor).strip()
    if texto.endswith(".0") and texto[:-2].isdigit():
        return texto[:-2]
    return texto


def buscar_tarea(hoja, tarea_id):
    filas = leer(hoja)
    n = FILA_ENCABEZADO.get(hoja, 1)

    if len(filas) < n:
        raise ValueError(f"{hoja}: sin encabezados")

    encabezados = [
        str(v).strip() for v in filas[n - 1]
    ]

    columnas = [
        i for i, h in enumerate(encabezados)
        if h.lower() == "tareaid"
    ]

    if len(columnas) != 1:
        raise ValueError(
            f"{hoja}: TareaId ausente o duplicado"
        )

    indice = columnas[0]

    if hoja == "Data" and indice != 4:
        raise ValueError(
            "Data: TareaId debe estar en columna E"
        )

    resultados = []

    for numero, fila in enumerate(filas[n:], n + 1):
        if indice >= len(fila):
            continue

        if normalizar_id(fila[indice]) != tarea_id:
            continue

        registro = [
            {
                "Campo": h or f"Columna {i + 1}",
                "Valor": fila[i] if i < len(fila) else ""
            }
            for i, h in enumerate(encabezados)
        ]

        resultados.append({
            "hoja": hoja,
            "fila": numero,
            "registro": registro
        })

    return resultados


def consulta_integrada():
    st.subheader("Consulta integrada T26")

    st.caption(
        "Vinculacion exacta de Data y AMEF_T26"
    )

    tarea_id = normalizar_id(
        st.text_input(
            "TareaId exacto",
            value="102671",
            key="t26_tarea_exacta"
        )
    )

    if not st.button(
        "Consultar tarea",
        key="t26_consultar"
    ):
        return

    if not tarea_id.isdigit():
        st.warning("Introduce un TareaId numerico.")
        return

    try:
        data = buscar_tarea("Data", tarea_id)
        amef = buscar_tarea("AMEF_T26", tarea_id)

        if len(data) != 1:
            st.error(
                f"Data: se esperaba un registro unico. "
                f"Encontrados: {len(data)}"
            )
            return

        c1, c2 = st.columns(2)

        c1.metric("Registros Data", len(data))
        c2.metric("Registros AMEF", len(amef))

        st.success("TareaId unico en Data")

        for nombre, resultados in [
            ("Data", data),
            ("AMEF_T26", amef)
        ]:
            st.subheader(nombre)

            if not resultados:
                st.warning("Sin registros vinculados")
                continue

            for resultado in resultados:
                st.caption(
                    f"Origen: {nombre} | "
                    f"Fila: {resultado['fila']}"
                )
                st.dataframe(resultado["registro"])

        if amef:
            st.success("Vinculacion encontrada")
        else:
            st.warning("Vinculacion FMECA pendiente")

        st.info(
            "Generacion FMECA con IA: pendiente."
        )

    except ValueError as e:
        st.error(str(e))

    except Exception as e:
        st.error(
            f"Consulta no completada: "
            f"{type(e).__name__}"
        )

st.title("T26 · Aplicación y tablas")
st.caption("Solo lectura: no escribe en Google Sheets.")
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


st.divider()
consulta_integrada()
