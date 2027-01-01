"""Pruebas sin red, con datos de ejemplo y sin solicitudes facturables."""
import csv
import io
import json

import pytest

import evaluacion as ev
import fmeca_ia as ia
from reglas import calcular


def origen():
    return [{"hoja":"Data","fila":5,"registro":{
        "ModoDeFalla":"[Equipo] (100) No gira", "LimitesAceptables":"Sin desgaste",
        "Nombre":"Inspección", "Frecuencia":1, "TipoTarea":"Inspección"}},
        {"hoja":"AMEF_T26","fila":2,"registro":{
        "Modo de falla":"[Equipo] (100) No gira", "Paso o función":"Girar",
        "Acción recomendada":"Abrir una orden", "Control de detección":"Inspección",
        "S":8,"O":5,"D":5}}]


def test_permitidas():
    evid = ia.preparar(origen())
    assert len(evid) == 7
    assert not any(k.endswith((".S",".O",".D",".Frecuencia",".TipoTarea")) for k in evid)
    res = ia.validar(json.dumps({c:list(evid) for c in ia.CAMPOS}),evid)
    assert not res["causas"] and not res["efectos"]
    assert res["hipotesis"][0]["texto"].startswith("¿")
    assert [i["texto"] for i in res["controles"]] == ["Inspección"]
    assert res["acciones"][0]["texto"] == "Abrir una orden"


def test_limites_no_son_causas():
    e = ia.preparar(origen())
    with pytest.raises(ValueError):
        ia.validar(json.dumps({"causas":["Data.fila5.LimitesAceptables"]}), e)


def test_accion_no_es_control():
    e = ia.preparar(origen())
    with pytest.raises(ValueError):
        ia.validar(json.dumps({"controles":["AMEF_T26.fila2.Acción recomendada"]}),e)


def test_modo_no_es_efecto():
    reg = origen()
    reg[1]["registro"]["Efecto potencial"] = "NO gira."
    e = ia.preparar(reg)
    assert not ia.validar(json.dumps(ia.opciones(e)),e)["efectos"]


def test_no_admitir_texto_generado_ni_fila_ajena():
    e = ia.preparar(origen())
    with pytest.raises(ValueError):
        ia.validar(json.dumps({"funcion":[{"texto":"Sin sustento","evidencia":list(e)},
                                         "AMEF_T26.fila3.Paso o función"]}),e)


def test_llamada(monkeypatch):
    reg = origen()
    reg[1]["registro"].update({"Causa potencial":"Posible desgaste","Efecto potencial":"Parada"})
    def responder(modelo,mensajes):
        datos = json.loads(mensajes[-1]["content"])
        return json.dumps(datos["fuentes_permitidas"])
    monkeypatch.setattr(ia,"llamar",responder)
    res = ia.generar("modelo.de.prueba",reg)
    assert res["causas"][0]["texto"] == "Posible desgaste"
    assert res["efectos"][0]["texto"] == "Parada"


def test_pausas_y_revision(monkeypatch):
    instantes = iter([0,2,5,6,7,8,10,13,15])
    monkeypatch.setattr(ev.time,"monotonic",lambda: next(instantes))
    r = ev.Reloj()
    r.pausar("prueba")
    with pytest.raises(ValueError):
        r.avanzar()
    r.reanudar()
    r.avanzar()
    r.avanzar()
    r.pausar("prueba en revisión")
    r.reanudar()
    r.avanzar()
    r.avanzar()
    d = r.registro()
    assert (d["Bruto_s"],d["Pausas_s"],d["Neto_s"],d["Revision_neta_s"]) == (15,5,10,4)
    assert d["Interrupciones"] == 2
    with pytest.raises(ValueError):
        r.avanzar()


def test_sin_cierre():
    r = ev.Reloj()
    for accion in [r.registro,r.reanudar,lambda:r.pausar(" ")]:
        with pytest.raises(ValueError):
            accion()


def test_sin_datos_y_descartes():
    for tipo,estado in [("Ensayo","Cerrado"),("Oficial","Descartado"),("Oficial","Error")]:
        t,n,p=ev.tablas(["x"],[{"Tipo":tipo,"Estado":estado}])
        assert t[0]["Reducción_%"] is None and n[0]["Nivel_Manual"] is None
        assert p[0]["Verificada"] is None


def test_csv():
    fila = {"Campo":"=2+2","Otro":"á;\nñ"}
    rows = list(csv.DictReader(io.StringIO(ev.exportar([fila]).decode("utf-8-sig")),delimiter=";"))
    assert rows == [{"Campo":"'=2+2","Otro":"á;\nñ"}]


def test_par():
    base = {"Tipo":"Oficial","Estado":"Cerrado","TareaId":"demo","Referencia":"prueba",
            "Nivel experto":"baja","Clase experta":"critica","Modo identificado":"X",
            "Identificación":"Correcta","Plan":"A","Sustento":"B","Decisión":"C",
            **dict.fromkeys(["Validada","Aprobada","Aplicada","Verificada"],"Pendiente"),
            **calcular(dict(S=9,O=2,D=2))}
    m = dict(base, Método="Manual",Neto_s=120)
    a = dict(base, Método="Asistido",Neto_s=60)
    t,n,p = ev.tablas(["demo"],[m,a])
    assert t[0]["Reducción_%"] == 50 and n[0]["Coincide_clase_Asistido"]
    assert len(p)==2 and p[0]["Aplicada"]=="Pendiente"
    assert ev.tablas(["demo"],[dict(m,Neto_s=0),a])[0][0]["Reducción_%"] is None
    assert ev.tablas(["demo"],[dict(m,Referencia="otra"),a])[0][0]["Reducción_%"] is None


def test_muestra_incompleta():
    with pytest.raises(ValueError):
        ev.muestra([[]],[[]])


def test_duplicados():
    t = [["","","","","TareaId"],["","","","",1],["","","","","1.0"]]
    assert len(ev.buscar_tarea(t,"Data",1,"1"))==2
    with pytest.raises(ValueError):
        ev.buscar_tarea([["TareaId"]],"Data",1,"1")
