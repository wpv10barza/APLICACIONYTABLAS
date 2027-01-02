import csv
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
