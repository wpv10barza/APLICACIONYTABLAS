"""Interfaz del estudio. Estado aislado por sesión. Sin escrituras externas."""
import json
import os
from time import monotonic

import streamlit as st

import amef_v2
import fmeca_ia as ia
from evaluacion import referencia_hvac, Reloj, exportar, ficha, muestra, tablas, utc
from reglas import calcular


def descarga(nombre, filas):
    st.download_button("Descargar " + nombre, exportar(filas), nombre + ".csv", "text/csv",
                       key="csv_" + nombre)


def ver_ia(resp):
    for k, titulo in ia.CAMPOS.items():
        st.markdown("**" + titulo + "**")
        if not resp[k]:
            st.caption("Pendiente · sin evidencia suficiente o sin selección válida.")
        for dato in resp[k]:
            st.write(dato["texto"])
            st.caption(" · ".join(dato["evidencia"]))


def lote(casos, modelo):
    st.subheader("Verificación técnica de las 15 fichas")
    st.caption("No cuenta como medición del especialista. La duración de cada consulta es solo latencia.")
    resultados = st.session_state.setdefault("lote", {})
    sin_consulta = [k for k in casos if k not in resultados]
    st.write(f"{len(casos)} tareas · {len({r[0]['registro']['ModoDeFalla'] for r in casos.values()})} modos")
    st.dataframe([{"TareaId":tid, "Data":r[0]["fila"], "AMEF":r[1]["fila"],
                   "Tarea":r[0]["registro"]["Nombre"],
                   "Estado":resultados.get(tid,{}).get("Estado","Sin consulta"),
                   "Nota de frecuencia":referencia_hvac(r[0]["registro"])}
                  for tid,r in casos.items()], hide_index=True, use_container_width=True)
    if sin_consulta and modelo:
        st.caption("Conserva esta sesión abierta. Cada solicitud genera consumo por tokens.")
        if st.button(f"Ejecutar consultas pendientes ({len(sin_consulta)})", type="primary"):
            barra = st.progress(0)
            for i, tid in enumerate(sin_consulta):
                if tid in resultados:
                    continue
                fila = {**ficha(tid, casos[tid]), "Modelo":modelo, "Inicio_UTC":utc(),
                        "Estado":"Interrumpida"}
                resultados[tid] = fila
                t0 = monotonic()
                try:
                    respuesta = ia.generar(modelo, casos[tid])
                    fila["Latencia_s"] = monotonic()-t0
                    fila.update({k: json.dumps(v, ensure_ascii=False) for k,v in respuesta.items()})
                    fila["Estado"] = "Propuesta sin validar"
                except Exception as exc:
                    code = getattr(getattr(exc,"response",None),"status_code","")
                    motivo = str(exc)[:80] if isinstance(exc, ValueError) else code
                    fila["Estado"] = f"Error {type(exc).__name__} {motivo}"
                    if code in (400,401,403,404,429) or not isinstance(exc, ValueError):
                        break
                barra.progress((i+1)/len(sin_consulta), text=f"Tarea {tid}")
            st.rerun()
    elif not modelo:
        st.info("IA pendiente")
    if resultados:
        descarga("T26_lote_tecnico", list(resultados.values()))
        st.download_button("Descargar tabla AMEF v2", amef_v2.exportar(resultados.values()),
                           "T26_AMEF_v2.csv", "text/csv")
        for tid, fila in resultados.items():
            with st.expander(f"{tid} · {fila['Estado']}"):
                if "funcion" in fila:
                    ver_ia({k:json.loads(fila[k]) for k in ia.CAMPOS})
                else:
                    st.warning("Sin respuesta válida. Verifica la configuración antes de continuar.")


@st.fragment(run_every=1)
def contador():
    actual = st.session_state.get("actual")
    if actual:
        reloj = actual["reloj"]
        seg = int(reloj.neto())
        st.metric("En pausa" if reloj.pausa else "Tiempo neto",
                  f"{seg//3600:02d}:{seg//60%60:02d}:{seg%60:02d}")


def notas(datos, prefix, campos):
    for k in campos:
        datos[k] = st.text_input(k, value=datos.get(k,""), key=prefix + k).strip()


def completo(d, campos):
    return all(d.get(k) for k in campos)


def valores(prefijo):
    return {k:c.number_input(k, 1, 10, None, 1, key=prefijo+k)
            for k,c in zip("SOD",st.columns(3))}


def preparar(casos, historial, modelo):
    st.subheader("Nueva medición")
    tipo = st.radio("Registro", ["Ensayo", "Oficial"], horizontal=True)
    tid = st.selectbox("TareaId", list(casos))
    metodo = st.radio("Procedimiento", ["Manual", "Asistido"], horizontal=True)
    oficial = tipo == "Oficial"
    ficha_actual = ficha(tid, casos[tid])
    st.write(ficha_actual["Tarea"])
    st.caption(f"Data · fila {ficha_actual['Data']}   /   AMEF_T26 · fila {ficha_actual['AMEF_T26']}")
    if ficha_actual["Nota de frecuencia"]:
        st.warning(ficha_actual["Nota de frecuencia"])
    anteriores = [r for r in historial if r["TareaId"] == tid and r["Tipo"] == tipo
                  and r["Estado"] == "Cerrado"]
    if oficial and any(r["Método"] == metodo for r in anteriores):
        st.info("El procedimiento ya está cerrado. Consulta Resultados.")
        return
    if metodo == "Asistido" and not modelo:
        st.info("IA pendiente")
        return
    prefijo = f"{tipo}_{tid}_"
    evaluador = st.text_input("Evaluador",key=prefijo+"evaluador").strip()
    referencia = {}
    if oficial:
        if anteriores:
            referencia = json.loads(anteriores[0]["Referencia"])
            st.caption("Se conserva la misma referencia técnica del primer procedimiento.")
        else:
            st.info("El especialista debe fijar el criterio antes de iniciar el par.")
            notas(referencia,prefijo,["Especialista","Fuente y criterio","Modo de referencia",
                                      "Criterio del plan y frecuencia de referencia"])
            referencia.update(valores(prefijo+"ref"))
            if not all(referencia.values()) or not st.checkbox("Referencia validada por el especialista",
                                                               key=prefijo+"val"):
                return
            referencia["Fijada_UTC"] = utc()
    if metodo == "Asistido":
        st.caption("Iniciar incluye una llamada al modelo y su tiempo de espera.")
    if st.button("Iniciar medición", disabled=not evaluador, type="primary"):
        datos = {**ficha_actual,"Tipo":tipo,"Método":metodo,"Evaluador":evaluador,
                 "Referencia":json.dumps(referencia, sort_keys=True, ensure_ascii=False),
                 "Modelo":modelo if metodo=="Asistido" else ""}
        if oficial:
            ref = calcular(referencia)
            datos.update({"Nivel experto":ref["Criticidad"],"Clase experta":ref["ClasificacionTarea"]})
        actual = {"datos":datos, "reloj":Reloj()}
        st.session_state.actual = actual
        if metodo == "Asistido":
            try:
                with st.spinner("Preparando propuesta con IA"):
                    actual["ia"] = ia.generar(modelo, casos[tid])
                    actual["reloj"].avanzar()
                    datos["Propuesta IA"] = json.dumps(actual["ia"],ensure_ascii=False)
            except Exception as exc:
                code = getattr(getattr(exc,"response",None),"status_code","")
                datos["Estado"] = f"Error {type(exc).__name__} {code}"
                datos["Inicio_UTC"] = actual["reloj"].marcas["Inicio"][1]
                datos["Interrupción_UTC"] = utc()
                historial.append(datos)
                del st.session_state["actual"]
                st.error(datos["Estado"] + " · Mediciones oficiales sin cambios.")
                return
        st.rerun()


def medir(casos, historial, actual):
    d, reloj = actual["datos"], actual["reloj"]
    tid = d["TareaId"]
    n = len(reloj.marcas)
    prefijo = f"t26_{len(historial)}_{tid}_"
    st.subheader(f"{tid} · {d['Método']} · {d['Tipo']}")
    st.write(d["Tarea"])
    contador()
    if reloj.pausa:
        st.info(reloj.pausa[2])
        if st.button("Reanudar"):
            reloj.reanudar()
            st.rerun()
    else:
        motivo = st.text_input("Motivo de interrupción", key=prefijo+f"pausa_{len(reloj.pausas)}")
        if st.button("Pausar", disabled=not motivo.strip()):
            reloj.pausar(motivo)
            st.rerun()
    if st.checkbox("Descartar esta medición",key=prefijo+"desc"):
        if st.button("Confirmar descarte"):
            historial.append({**d,"Estado":"Descartado","Inicio_UTC":reloj.marcas["Inicio"][1],
                              "Descarte_UTC":utc()})
            del st.session_state["actual"]
            st.rerun()
    if reloj.pausa:
        # Conservar las entradas de los widgets ocultos durante la interrupción.
        for clave in list(st.session_state):
            if clave.startswith(prefijo) and clave != prefijo+"desc":
                st.session_state[clave] = st.session_state[clave]
        return
    with st.expander("Fuentes del caso"):
        for reg in casos[tid]:
            st.write(f"{reg['hoja']} · fila {reg['fila']}")
            st.dataframe([{"Campo":k,"Valor":str(v)} for k,v in reg["registro"].items() if v != ""])
    if "ia" in actual:
        ver_ia(actual["ia"])
    campos = ["Modo identificado","Función","Causa","Efecto","Controles","Plan"]
    if n == 1 or n == 3:
        st.caption("Registra como pendiente cualquier dato sin sustento.")
        notas(d, prefijo+str(n), campos)
    if n == 1 and st.button("Presentar propuesta", disabled=not completo(d,campos)):
        d["Propuesta manual"] = json.dumps({k:d[k] for k in campos}, ensure_ascii=False)
        reloj.avanzar()
        st.rerun()
    if n == 2 and st.button("Iniciar revisión",type="primary"):
        reloj.avanzar()
        if "ia" in actual:
            for destino, campo in zip(campos[1:],["funcion","causas","efectos","controles","acciones"]):
                d[destino] = " | ".join(v["texto"] for v in actual["ia"][campo]) or "Pendiente"
        st.rerun()
    if n == 3:
        d.update(valores(prefijo+"sod"))
        r = calcular(d)
        st.write(f"RPN {r['RPN']} · {r['Criticidad']} · {r['ClasificacionTarea']}")
        if d["Tipo"] == "Oficial":
            st.caption("Criterio previo del especialista")
            st.json(json.loads(d["Referencia"]))
        d["Identificación"] = st.selectbox("Concordancia del modo con la referencia",
                                            ["Pendiente","Correcta","Incorrecta"],key=prefijo+"modo")
        notas(d,prefijo,["Sustento","Decisión"])
        for k in ("Validada","Aprobada","Aplicada","Verificada"):
            d[k] = st.selectbox("Tarea propuesta · "+k, ["Pendiente","Sí","No"],key=prefijo+k)
        ok = completo(d,campos+["Sustento","Decisión"])
        if d["Tipo"] == "Oficial":
            ok = (ok and all(d[k] for k in "SOD") and d["Identificación"]!="Pendiente"
                  and st.checkbox("Revisión del especialista completada",key=prefijo+"rev"))
        if st.button("Finalizar revisión",disabled=not ok):
            d.update({k:r[k] for k in ("RPN","Criticidad","ClasificacionTarea")})
            reloj.avanzar()
            st.rerun()
    if n == 4:
        st.write(d["Decisión"])
        if st.button("Cerrar medición", type="primary"):
            reloj.avanzar()
            historial.append({**d,**reloj.registro(),"Estado":"Cerrado"})
            del st.session_state["actual"]
            st.rerun()


def mostrar(leer, vista):
    ss = st.session_state
    historial = ss.setdefault("historial",[])
    modelo = os.getenv("MODELO_IA","").strip()
    st.caption("Datos de sesión. Descarga los resultados antes de recargar o cerrar la pestaña.")
    if "casos" not in ss:
        try:
            ss.casos = muestra(leer("Data"),leer("AMEF_T26"))
        except ValueError as exc:
            st.error(str(exc))
            return
        except Exception as exc:
            st.error(f"No se pudo cargar la muestra · {type(exc).__name__}")
            return
    if "actual" in ss:
        medir(ss.casos,historial,ss.actual)
    elif vista == "Lote técnico":
        lote(ss.casos, modelo)
    elif vista == "Cronómetro":
        preparar(ss.casos,historial,modelo)
        if historial:
            st.info(f"Último registro · {historial[-1]['Estado']} · {historial[-1]['Tipo']}")
            descarga("T26_registros",historial)
    else:
        st.subheader("Comparaciones pareadas")
        tiempos, niveles, planes = tablas(ss.casos,historial)
        st.metric("Pares oficiales completos", f"{sum(t['Par']=='Completo' for t in tiempos)} / 15")
        st.caption("Neto con revisión, descontando interrupciones. Sin datos se mantiene la celda vacía.")
        for nombre,filas in [("19_Tiempos",tiempos),("20_Concordancia",niveles),("21_Planes",planes)]:
            st.markdown("**Tabla " + nombre.replace("_"," · ") + "**")
            st.dataframe(filas, hide_index=True, use_container_width=True)
            descarga("T26_"+nombre, filas)
        if historial:
            descarga("T26_registros",historial)
