from consulta import buscar_tarea
from fmeca_ia import validar


def test_id_exacto():
    filas = [["TareaId", "X"], [102671.0, "a"], [1026710, "b"]]
    r = buscar_tarea(filas, "AMEF_T26", 1, "102671")
    assert [x["fila"] for x in r] == [2]


def test_descarta_sin_evidencia():
    texto = ('{"causas": [{"texto": "a", "evidencia": ["k"]},'
             '{"texto": "b", "evidencia": ["inventada"]},'
             '{"texto": "c", "evidencia": []}]}')
    r = validar(texto, {"k": 1})
    assert [x["texto"] for x in r["causas"]] == ["a"]
    assert r["efectos"] == []