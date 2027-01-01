"""Consulta integrada T26 (solo lectura) y propuesta FMECA."""
import os

import streamlit as st

import fmeca_ia
from reglas import calcular
from evaluacion import normalizar_id, buscar_tarea, verificar_vinculo, referencia_hvac


def mostrar(leer, fila_encabezado):
    st.divider()
    st.subheader("Consulta integrada T26")
    tarea = normalizar_id(st.text_input("TareaId exacto", "102671", key="t26_id"))
    if st.button("Consultar tarea", key="t26_ver"):
        st.session_state.pop("t26", None)
        st.session_state.pop("t26_ia", None)
        if not tarea.isdigit():
            st.warning("Introduce un TareaId numérico.")
            return
        try:
            res = [buscar_tarea(leer(h), h, fila_encabezado.get(h, 1), tarea)
                   for h in ("Data", "AMEF_T26")]
        except ValueError as e:
            st.error(str(e))
            return
        except Exception as e:
            st.error(f"Consulta no completada: {type(e).__name__}")
            return
        st.session_state["t26"] = (tarea, res)

    guardado = st.session_state.get("t26")
    if not guardado or guardado[0] != tarea:
        return
    data, amef = guardado[1]
    if len(data) != 1:
        st.error(f"Data: se esperaba 1 registro; hay {len(data)}.")
        return
    for r in data + amef:
        st.caption(f"Origen: {r['hoja']} | Fila: {r['fila']}")
        st.dataframe([{"Campo": k, "Valor": str(v)} for k, v in r["registro"].items()])
    try:
        verificar_vinculo(tarea, data, amef)
    except ValueError as exc:
        st.warning(str(exc))
        return
    nota = referencia_hvac(data[0]["registro"])
    if nota:
        st.warning(nota)
    generador(tarea, data + amef)


def generador(tarea, registros):
    st.subheader("Propuesta FMECA con IA")
    modelo = os.environ.get("MODELO_IA", "").strip()
    if not modelo:
        st.info("IA pendiente: falta configurar el modelo (MODELO_IA).")
    elif st.button("Generar FMECA con IA", key="t26_generar"):
        st.session_state.pop("t26_ia", None)
        try:
            with st.spinner("Generando..."):
                st.session_state["t26_ia"] = (tarea, fmeca_ia.generar(modelo, registros))
        except Exception as e:
            codigo = getattr(getattr(e, "response", None), "status_code", "")
            st.error(f"No se pudo generar: {type(e).__name__} {codigo}")

    ia = st.session_state.get("t26_ia")
    if ia and ia[0] == tarea:
        for clave, titulo in fmeca_ia.CAMPOS.items():
            st.markdown(f"**{titulo}**")
            if not ia[1][clave]:
                st.write("Pendiente · sin evidencia suficiente o sin selección válida.")
            for item in ia[1][clave]:
                st.write(item["texto"], unsafe_allow_html=False)
                st.caption("Evidencia citada: " + ", ".join(item["evidencia"]))

    st.markdown("**Valoración del especialista**")
    sod = {}
    for columna, k in zip(st.columns(3), "SOD"):
        v = columna.number_input(k, 1, 10, None, 1, key=f"t26_{k}_{tarea}")
        sod[k] = "" if v is None else int(v)
    r = calcular(sod)
    st.write(f"RPN: {r['RPN']} | Criticidad: {r['Criticidad']} | "
             f"Clase: {r['ClasificacionTarea']}")
    st.caption("Propuesta no validada. Validación técnica del especialista pendiente.")
