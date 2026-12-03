
from flask import Flask, render_template, request, send_file, send_from_directory
import qrcode
import os
import re
from PIL import Image
from datetime import date
from exportacion import COLUMNAS, crear_excel
from tarifario import tarifario

app = Flask(__name__)
app.register_blueprint(tarifario)

CARPETA_QR = os.path.join(app.static_folder, "qr")
RUTA_LOGO = os.path.join(app.static_folder, "img", "logo-movitransa.png")
RUTA_LOGO_EXCEL = os.path.join(app.static_folder, "img", "logo-cumplimiento.png")
os.makedirs(CARPETA_QR, exist_ok=True)


def agregar_logo(imagen, qr):
    modulos = qr.modules_count
    ancho_modulos = max(3, int(modulos * 0.19))
    # Mantener el recuadro centrado y sus bordes sobre la cuadrícula del QR.
    if ancho_modulos % 2 == 0:
        ancho_modulos -= 1
    ancho = ancho_modulos * qr.box_size
    margen = qr.box_size // 2

    with Image.open(RUTA_LOGO) as original:
        logo = original.convert("RGBA")
    logo.thumbnail((ancho - 2 * margen, ancho - 2 * margen), Image.Resampling.LANCZOS)

    fondo = Image.new("RGB", (ancho, ancho), "white")
    fondo.paste(logo, ((ancho - logo.width) // 2, (ancho - logo.height) // 2), logo)
    centro = (imagen.width - ancho) // 2
    imagen.paste(fondo, (centro, centro))


@app.get("/")
def inicio():
    return render_template("inicio.html")


@app.post("/")
@app.route("/qr", methods=["GET", "POST"])
def generador_qr():
    archivo = None
    error = None

    if request.method == "POST":

        url = request.form.get("url", "").strip()
        nombre = request.form.get("nombre", "").strip()

        if not url or not nombre:
            error = "Debes completar todos los campos."

        elif not re.match(r"^https?://", url, re.I):
            error = "Ingresa una URL válida con http:// o https://"

        else:
            nombre = re.sub(r'[\\/:*?"<>|]', "_", nombre)
            nombre = nombre[:100]

            archivo = nombre + ".png"
            ruta = os.path.join(CARPETA_QR, archivo)

            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_H,
                box_size=12,
                border=4
            )

            qr.add_data(url)
            qr.make(fit=True)

            imagen = qr.make_image(
                fill_color="#111827",
                back_color="white"
            ).get_image().convert("RGB")
            agregar_logo(imagen, qr)
            imagen.save(ruta)

    return render_template(
        "index.html",
        archivo=archivo,
        error=error
    )


@app.get("/cumplimiento")
def cumplimiento():
    return render_template("cumplimiento.html")


@app.post("/cumplimiento/excel")
def exportar_cumplimiento():
    if request.content_length is None or request.content_length > 3_000_000:
        return {"error": "El cuadro supera el tamaño permitido."}, 413
    cuadro = request.get_json(silent=True)
    if not isinstance(cuadro, dict):
        return {"error": "No se recibió un cuadro válido."}, 400
    try:
        fecha = date.fromisoformat(cuadro.get("fecha"))
        elaboracion = date.fromisoformat(cuadro.get("fechaElaboracion", fecha.isoformat()))
        if min(fecha.year, elaboracion.year) < 1900:
            raise ValueError
    except (TypeError, ValueError):
        return {"error": "La fecha del cuadro no es válida."}, 400
    filas = cuadro.get("filas")
    if not isinstance(filas, list) or len(filas) > 1000:
        return {"error": "El cuadro admite hasta 1.000 filas por archivo."}, 400

    registros = []
    for fila in filas:
        if not isinstance(fila, dict):
            return {"error": "Hay una fila inválida."}, 400
        datos = {}
        for campo, *_ in COLUMNAS:
            valor = fila.get(campo, "")
            if not isinstance(valor, str):
                return {"error": "Hay un campo inválido."}, 400
            datos[campo] = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", valor).strip()[:250]
        if not any(datos.values()):
            continue
        if not datos["placa"]:
            return {"error": "Hay una fila con datos sin placa. Completa la placa para exportar."}, 400
        if datos["cumplimiento"] not in ("Cumple", "No cumple"):
            datos["cumplimiento"] = "Pendiente"
        registros.append(datos)
    if not registros:
        return {"error": "Agrega al menos una placa para exportar el cuadro."}, 400

    respuesta = send_file(
        crear_excel(fecha, elaboracion, registros, RUTA_LOGO_EXCEL),
        as_attachment=True,
        download_name=f"Cumplimiento-MOVITRANSA-{fecha.isoformat()}.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@app.route("/descargar/<nombre>")
def descargar(nombre):
    return send_from_directory(
        CARPETA_QR,
        nombre,
        as_attachment=True
    )


if __name__ == "__main__":
    app.run(debug=True)
