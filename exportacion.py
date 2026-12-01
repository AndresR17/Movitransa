from datetime import date
from io import BytesIO
from math import ceil

from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

COLUMNAS = (
    ("placa", "Placa", 12), ("origen", "Origen", 16), ("destino", "Destino", 16),
    ("cliente", "Cliente", 16), ("oferta", "Oferta", 12),
    ("transportadora", "Transportadora", 21), ("observaciones", "Observaciones", 28),
    ("ubicacion", "Ubicación", 19), ("cumplimiento", "Cumplimiento", 16),
    ("observacionTrafico", "Observación de tráfico", 28),
)


def crear_excel(fecha: date, elaboracion: date, filas, ruta_logo):
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Cumplimiento"
    hoja.sheet_view.showGridLines = False
    hoja.freeze_panes = "D6"
    hoja.merge_cells("A1:C3")
    logo = Image(ruta_logo)
    escala = min(213 / logo.width, 70 / logo.height)
    logo.width *= escala
    logo.height *= escala
    hoja.add_image(logo, "A1")
    hoja.merge_cells("D1:L1")
    hoja["D1"] = "MOVITRANSA | CUADRO DE CUMPLIMIENTO"
    hoja["D1"].font = Font(size=17, bold=True, color="831325")
    hoja["D1"].alignment = Alignment(vertical="center")
    hoja.row_dimensions[1].height = 28
    hoja.merge_cells("D2:L2")
    hoja["D2"] = f"Programación: {fecha:%d/%m/%Y}    ·    Elaborado: {elaboracion:%d/%m/%Y}    ·    Vehículos: {len(filas)}"
    hoja["D2"].font = Font(size=11, color="475569")
    hoja.row_dimensions[2].height = 18
    hoja.row_dimensions[3].height = 12

    hoja.merge_cells("A4:I4")
    hoja["A4"] = "OPERACIÓN"
    hoja.merge_cells("J4:L4")
    hoja["J4"] = "TRÁFICO"
    encabezados = [("N.º", 6), ("Fecha programada", 19)] + [(nombre, ancho) for _, nombre, ancho in COLUMNAS]
    for columna, (nombre, ancho) in enumerate(encabezados, 1):
        hoja.column_dimensions[get_column_letter(columna)].width = ancho
        hoja.cell(5, columna, nombre)
        for fila in (4, 5):
            celda = hoja.cell(fila, columna)
            celda.fill = PatternFill("solid", fgColor="831325" if fila == 4 else "9D1830")
            celda.font = Font(bold=True, color="FFFFFF")
            celda.alignment = Alignment(horizontal="center", vertical="center")
    hoja.row_dimensions[4].height = 22
    hoja.row_dimensions[5].height = 24

    colores = {"Cumple": ("DCFCE7", "166534"), "No cumple": ("FEE2E2", "991B1B"),
               "Pendiente": ("FEF3C7", "854D0E")}
    for numero, datos in enumerate(filas, 1):
        valores = [numero, fecha] + [datos[campo] for campo, *_ in COLUMNAS]
        renglon = numero + 5
        lineas = 1
        for indice, valor in enumerate(valores, 1):
            celda = hoja.cell(renglon, indice, valor)
            fondo, texto = ("F8FAFC" if numero % 2 == 0 else "FFFFFF"), "172033"
            if isinstance(valor, str):
                celda.data_type = "s"
                ancho = encabezados[indice - 1][1] - 2
                lineas = max(lineas, sum(max(1, ceil(len(linea) / ancho)) for linea in valor.split("\n")))
            if indice == 11:
                fondo, texto = colores[valor]
            celda.fill = PatternFill("solid", fgColor=fondo)
            celda.font = Font(color=texto, bold=indice in (3, 11))
            celda.alignment = Alignment(vertical="center", wrap_text=True,
                                        horizontal="center" if indice in (1, 2, 3, 11) else "left")
            if indice == 2:
                celda.number_format = "dd/mm/yyyy"
        hoja.row_dimensions[renglon].height = max(22, lineas * 16 + 6)

    hoja.auto_filter.ref = f"A5:L{hoja.max_row}"
    hoja.print_title_rows = "1:5"
    hoja.print_options.horizontalCentered = True
    hoja.page_setup.orientation = "landscape"
    hoja.page_setup.paperSize = hoja.PAPERSIZE_A3
    hoja.sheet_properties.pageSetUpPr.fitToPage = True
    hoja.page_setup.fitToWidth = 1
    hoja.page_setup.fitToHeight = 0
    archivo = BytesIO()
    libro.save(archivo)
    archivo.seek(0)
    return archivo
