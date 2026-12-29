from reglas import calcular

BASE = {"Frecuencia": 3, "UnidadTiempo": "Mes", "S": 5, "O": 4, "D": 3,
        "Labour1Cantidad": 2, "Labour1Horas": 1.5}


def res(**cambios):
    return list(calcular({**BASE, **cambios}).values())


def test_casos():
    assert res() == [60, "baja", "no_critica", 4, 3, 12]
    assert res(O=5, D=4)[:3] == [100, "media", "no_critica"]
    assert res(S=8, O=5, D=5)[:3] == [200, "alta", "critica"]
    assert res(S=9, O=2, D=2)[:3] == [36, "baja", "critica"]
    assert res(S=9, O=2, D="")[:3] == ["pendiente", "pendiente", "critica"]
    assert res(S=15)[:3] == ["error", "error", "error"]
    assert res(Frecuencia=1)[3:] == [12, 3, 36]
    assert res(Labour2Cantidad=1)[4:] == ["pendiente", "pendiente"]
