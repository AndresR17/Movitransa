
from flask import Flask, render_template, request, send_from_directory
import qrcode
import os
import re
from PIL import Image

app = Flask(__name__)

CARPETA_QR = os.path.join(app.static_folder, "qr")
RUTA_LOGO = os.path.join(app.static_folder, "img", "logo-movitransa.png")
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


@app.route("/", methods=["GET", "POST"])
def inicio():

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


@app.route("/descargar/<nombre>")
def descargar(nombre):
    return send_from_directory(
        CARPETA_QR,
        nombre,
        as_attachment=True
    )


if __name__ == "__main__":
    app.run(debug=True)
