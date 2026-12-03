from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal
import re
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter


DIVISIONES = ("NACIONAL", "MAGDALENA MEDIO", "CAÑO SUR", "PUTUMAYO")
CLIENTES = (*DIVISIONES, "PETROMIL", "IMPALA", "GOAM BP", "FRONTERA", "PAREX", "HOCOL")
VERSION_INICIAL = "11-11-2026 RUTAS"
CAMPOS = {
    "KM": "km", "DISTANCIA": "km", "EJES": "ejes", "TARIFA TERCERO": "tercero",
    "TARIFA PARA LA EMPRESA": "empresa", "TARIFA EMPRESA": "empresa",
    "OBSERVACION": "observacion", "OBSERVACIÓN": "observacion",
}


def limpiar(valor):
    if valor is None:
        return ""
    if isinstance(valor, datetime):
        return valor.date().isoformat()
    if isinstance(valor, (int, float)):
        return format(Decimal(str(valor)).normalize(), "f")
    return str(valor).strip()


def registro(seccion, grupo, ruta, hoja, fila):
    return dict(seccion=seccion, grupo=grupo, ruta=ruta, sap="", ejes="", km="",
                empresa="", tercero="", observacion="", detalles="", origen=f"{hoja}!{fila}")


def asignar(registro, etiqueta, valor, extras):
    if not valor:
        return
    campo = CAMPOS.get(etiqueta.upper())
    if campo:
        # Algunos kilómetros de las hojas históricas se guardaron como texto con coma decimal.
        if campo == "km" and re.fullmatch(r"[0-9]+,[0-9]{1,2}", valor):
            entero, decimal = valor.split(",")
            valor = f"{entero}.{decimal}"
        registro[campo] = valor
    else:
        extras.append(f"{etiqueta} = {valor}")


def tarifas(hoja, filas):
    bloques = {}
    for fila, celdas in enumerate(filas, 1):
        encabezados = [
            i for i, valor in enumerate(celdas[:-1])
            if valor.upper() in ("RUTA", "RUTAS")
            and celdas[i + 1].upper().startswith(("KM", "TARIFA", "EJES", "CLIENTE"))
        ]
        if hoja == "Hoja2" and encabezados == [1]:
            break
        for inicio in encabezados:
            siguiente = min((i for i in (*bloques, *encabezados) if i > inicio),
                            default=len(celdas))
            bloques[inicio] = celdas[inicio + 1:siguiente]
        for inicio, etiquetas in bloques.items():
            ruta = celdas[inicio]
            if inicio in encabezados or not ruta or ruta.upper() in ("RUTA", "RUTAS"):
                continue
            seccion = "Terceros" if hoja == "Tarifas Terceros" else "Tarifas"
            grupo = f"Ecopetrol · {hoja}" if hoja in DIVISIONES else hoja
            if hoja == "Hoja2":
                grupo = "Ecopetrol · GNV"
            item = registro(seccion, grupo, ruta, hoja, f"{get_column_letter(inicio + 1)}{fila}")
            extras = []
            for columna, etiqueta in enumerate(etiquetas, inicio + 1):
                asignar(item, etiqueta or f"Columna {get_column_letter(columna + 1)}",
                        celdas[columna], extras)
            item["detalles"] = "\n".join(extras)
            yield item


def certificaciones(hoja, filas):
    for fila, celdas in enumerate(filas, 1):
        if celdas[0].upper() == "RUTA" and celdas[1].upper() == "DENOMINACIÓN":
            encabezado, sap, ruta = celdas[:8], 0, 1
            break
        if celdas[1].upper() == "COD. SAP" and celdas[4].upper() == "RUTA":
            encabezado, sap, ruta = celdas[:9], 1, 4
            break
    else:
        return
    for numero, celdas in enumerate(filas[fila:], fila + 1):
        if not celdas[ruta]:
            continue
        item = registro("Certificaciones", hoja, celdas[ruta], hoja, numero)
        item["sap"] = celdas[sap]
        extras = []
        for columna, etiqueta in enumerate(encabezado):
            if columna not in (sap, ruta) and etiqueta:
                asignar(item, etiqueta, celdas[columna], extras)
        item["detalles"] = "\n".join(extras)
        yield item


def agrupar_ejes(registros):
    grupos = {}
    for item in registros:
        eje = item["ejes"].strip("() ").upper()
        if eje not in ("3S2", "3S3"):
            yield item
            continue
        clave = tuple(valor for campo, valor in item.items() if campo not in ("ejes", "origen"))
        variantes = grupos.setdefault(clave, {})
        opuesto = "3S3" if eje == "3S2" else "3S2"
        if variantes.get(opuesto):
            anterior = variantes[opuesto].pop(0)
            yield dict(anterior, ejes="3S2, 3S3",
                       origen=f"{anterior['origen']}, {item['origen']}")
        else:
            variantes.setdefault(eje, []).append(dict(item, ejes=eje))
    for variantes in grupos.values():
        for pendientes in variantes.values():
            yield from pendientes


def leer_tarifario(archivo):
    with _libro(archivo) as libro:
        hojas = {hoja.title.strip(): hoja for hoja in libro}
        if not set((*CLIENTES, VERSION_INICIAL)).issubset(hojas):
            raise ValueError("Selecciona el Excel organizado de Movitransa.")
        resultados = []
        for nombre, hoja in hojas.items():
            if nombre in ("INICIO", "Hoja1", "Hoja3"):
                continue
            if hoja.max_row and hoja.max_row > 2000:
                raise ValueError("La hoja supera el límite de filas.")
            filas = [tuple(map(limpiar, fila)) for fila in
                     hoja.iter_rows(min_col=1, max_col=26, max_row=hoja.max_row or 2000,
                                    values_only=True)]
            if nombre in (*CLIENTES, "Tarifas Terceros", "Hoja2"):
                resultados.extend(agrupar_ejes(tarifas(nombre, filas)))
            else:
                resultados.extend(certificaciones(nombre, filas))
        return resultados


@contextmanager
def _libro(archivo):
    libro = load_workbook(archivo, read_only=True, data_only=True, keep_links=False)
    try:
        yield libro
    finally:
        libro.close()
