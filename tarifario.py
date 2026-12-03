import hmac
import math
import os
import re
import secrets
import sqlite3
import unicodedata
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from flask import (Blueprint, abort, current_app, g, make_response, redirect, render_template,
                   request, url_for)
from itsdangerous import BadData, URLSafeTimedSerializer
from openpyxl.utils.exceptions import InvalidFileException

from importar_tarifario import VERSION_INICIAL, leer_tarifario


tarifario = Blueprint("tarifario", __name__, url_prefix="/tarifario")
SECCIONES = ("Tarifas", "Terceros", "Certificaciones")
CAMPOS = {
    "grupo": "Cliente, división o versión", "ruta": "Ruta", "sap": "Código SAP",
    "ejes": "Configuración de ejes", "km": "Kilómetros", "empresa": "Tarifa empresa",
    "tercero": "Tarifa tercero", "observacion": "Observaciones", "detalles": "Datos adicionales",
}
COLUMNAS = ("seccion", *CAMPOS, "origen")
NUMERO = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?")
POR_PAGINA = 50
LIMITE_ARCHIVO = 8_000_000
COOKIE = "movitransa_tarifario"
SESION_SEGUNDOS = 8 * 60 * 60
ABREVIATURAS = {"cam": "campo", "est": "estacion", "ref": "refineria"}


def normalizar(valor):
    texto = "".join(c for c in unicodedata.normalize("NFD", valor.casefold())
                    if not unicodedata.combining(c))
    return " ".join(ABREVIATURAS.get(palabra, palabra)
                    for palabra in re.findall(r"[^\W_]+", texto))


def coincide_busqueda(valor, consulta):
    if not consulta:
        return True
    texto = normalizar(valor)
    return all(palabra in texto for palabra in consulta.split())


def conectar():
    ruta = Path(os.environ.get("TARIFARIO_DB") or
                Path(current_app.instance_path) / "tarifario.sqlite3")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(ruta)
    db.row_factory = sqlite3.Row
    db.create_function("coincide_busqueda", 2, coincide_busqueda)
    campos = ", ".join(f"{campo} TEXT NOT NULL" for campo in COLUMNAS)
    db.execute(f"CREATE TABLE IF NOT EXISTS rutas (id INTEGER PRIMARY KEY AUTOINCREMENT, "
               f"revision INTEGER NOT NULL DEFAULT 0, {campos})")
    db.execute("CREATE TABLE IF NOT EXISTS importaciones (id INTEGER PRIMARY KEY)")
    return closing(db)


def insertar(db, item):
    columnas = ", ".join(COLUMNAS)
    parametros = ", ".join(f":{campo}" for campo in COLUMNAS)
    db.execute(f"INSERT INTO rutas ({columnas}) VALUES ({parametros})", item)


@tarifario.before_app_request
def proteger():
    if request.endpoint in (None, "static"):
        return
    if not os.environ.get("TARIFARIO_CLAVE"):
        return "El acceso a Movitransa todavía no está configurado.", 503
    es_post_tarifario = request.blueprint == "tarifario" and request.method == "POST"
    if es_post_tarifario:
        if request.content_length is None or request.content_length > LIMITE_ARCHIVO + 65536:
            abort(413)
    if request.endpoint == "tarifario.login":
        return
    try:
        g.sesion_tarifario = firmador().loads(request.cookies.get(COOKIE, ""), max_age=SESION_SEGUNDOS)
    except BadData:
        return redirect(url_for("tarifario.login"), 303)
    if es_post_tarifario:
        if not hmac.compare_digest(request.form.get("csrf", "").encode(), token_csrf().encode()):
            abort(403)


@tarifario.after_app_request
def evitar_cache(respuesta):
    if request.endpoint not in (None, "static"):
        respuesta.headers["Cache-Control"] = "private, no-store"
    return respuesta


def token_csrf():
    return g.sesion_tarifario


def firmador():
    return URLSafeTimedSerializer(os.environ["TARIFARIO_CLAVE"], salt="movitransa-tarifario")


def opciones_cookie():
    return dict(httponly=True, samesite="Lax", path="/",
                secure=request.is_secure or os.environ.get("RENDER") == "true")


@tarifario.route("/ingresar", methods=["GET", "POST"])
def login():
    error = None
    estado = 200
    if request.method == "POST":
        csrf = request.cookies.get(f"{COOKIE}_ingreso")
        if not csrf or not hmac.compare_digest(csrf.encode(), request.form.get("csrf", "").encode()):
            abort(403)
        usuario = os.environ.get("TARIFARIO_USUARIO") or "movitransa"
        usuario_valido = hmac.compare_digest(request.form.get("usuario", "").encode(), usuario.encode())
        clave_valida = hmac.compare_digest(request.form.get("clave", "").encode(),
                                          os.environ["TARIFARIO_CLAVE"].encode())
        if usuario_valido and clave_valida:
            respuesta = redirect(url_for("inicio"), 303)
            respuesta.set_cookie(COOKIE, firmador().dumps(secrets.token_urlsafe(32)),
                                 max_age=SESION_SEGUNDOS, **opciones_cookie())
            respuesta.delete_cookie(COOKIE, **dict(opciones_cookie(), path="/tarifario"))
            respuesta.delete_cookie(f"{COOKIE}_ingreso", **opciones_cookie())
            return respuesta
        error = "El usuario o la clave son incorrectos."
        estado = 401
    csrf = secrets.token_urlsafe(32)
    respuesta = make_response(render_template("tarifario_login.html", csrf=csrf, error=error), estado)
    respuesta.set_cookie(f"{COOKIE}_ingreso", csrf, max_age=900, **opciones_cookie())
    return respuesta


@tarifario.post("/salir")
def salir():
    respuesta = redirect(url_for(".login"), 303)
    respuesta.delete_cookie(COOKIE, **opciones_cookie())
    respuesta.delete_cookie(COOKIE, **dict(opciones_cookie(), path="/tarifario"))
    return respuesta


@tarifario.app_template_filter("dato_tarifario")
def mostrar_numero(valor, decimales=None):
    if not valor:
        return "—"
    if NUMERO.fullmatch(valor):
        numero = Decimal(valor.replace(",", ""))
        if decimales is not None:
            texto = f"{numero:,.{decimales}f}"
            return texto.rstrip("0").rstrip(".") if decimales else texto
        return f"{numero:,f}"
    return valor


@tarifario.app_template_filter("detalles_tarifario")
def mostrar_detalles(detalles):
    lineas = []
    for linea in detalles.splitlines():
        etiqueta, separador, valor = linea.partition(" = ")
        if separador and etiqueta.upper().startswith("TARIFA") and NUMERO.fullmatch(valor):
            lineas.append((f"{etiqueta}: ", mostrar_numero(valor, 0)))
        else:
            lineas.append((linea, ""))
    return lineas


@tarifario.get("")
def listar():
    seccion = request.args.get("seccion", SECCIONES[0])
    if seccion not in SECCIONES:
        abort(400)
    consulta = request.args.get("q", "").strip()[:150]
    grupo = request.args.get("grupo", "")
    pagina = max(1, request.args.get("pagina", 1, type=int))
    with conectar() as db:
        grupos = [fila[0] for fila in db.execute(
            "SELECT DISTINCT grupo FROM rutas WHERE seccion = ? ORDER BY grupo", (seccion,))]
        if not grupo and "grupo" not in request.args and VERSION_INICIAL in grupos:
            grupo = VERSION_INICIAL
        condicion = ("WHERE seccion = ? AND (? = '' OR grupo = ?) AND "
                     "coincide_busqueda(ruta || ' ' || sap || ' ' || ejes || ' ' || grupo, ?)")
        filtros = (seccion, grupo, grupo, normalizar(consulta))
        total = db.execute(f"SELECT count(*) FROM rutas {condicion}", filtros).fetchone()[0]
        paginas = max(1, math.ceil(total / POR_PAGINA))
        pagina = min(pagina, paginas)
        rutas = db.execute(f"SELECT * FROM rutas {condicion} ORDER BY grupo, ruta, id LIMIT ? OFFSET ?",
                           (*filtros, POR_PAGINA, (pagina - 1) * POR_PAGINA)).fetchall()
        importado = db.execute("SELECT 1 FROM importaciones").fetchone()
    return render_template("tarifario.html", rutas=rutas, grupos=grupos, grupo=grupo,
                           seccion=seccion, secciones=SECCIONES, q=consulta, pagina=pagina,
                           paginas=paginas, total=total, csrf=token_csrf(), importado=importado)


def buscar(db, ruta_id):
    item = db.execute("SELECT * FROM rutas WHERE id = ?", (ruta_id,)).fetchone()
    if item is None:
        abort(404)
    return item


def validar():
    item = {campo: request.form.get(campo, "").strip() for campo in ("seccion", *CAMPOS)}
    if item["seccion"] not in SECCIONES or not item["ruta"] or not item["grupo"]:
        return item, "Completa la sección, el cliente o versión y la ruta."
    if any(len(valor) > limite(campo) for campo, valor in item.items()):
        return item, "Uno de los campos supera la longitud permitida."
    for campo in ("km", "empresa", "tercero"):
        valor = item[campo]
        if not valor or valor.upper() == "N/A":
            continue
        if not NUMERO.fullmatch(valor):
            return item, f"{CAMPOS[campo]} debe usar un formato como 1,250.50."
        item[campo] = valor.replace(",", "")
    return item, None


def limite(campo):
    return 12000 if campo in ("observacion", "detalles") else 250


@tarifario.route("/nueva", methods=["GET", "POST"])
@tarifario.route("/<int:ruta_id>/editar", methods=["GET", "POST"])
def editar(ruta_id=None):
    error = None
    estado = 200
    with conectar() as db:
        original = buscar(db, ruta_id) if ruta_id is not None else None
        seccion = request.args.get("seccion", SECCIONES[0])
        if seccion not in SECCIONES:
            seccion = SECCIONES[0]
        item = dict(original) if original is not None else {
            "seccion": seccion, "grupo": request.args.get("grupo", "")[:250]}
        if request.method == "POST":
            cambios, error = validar()
            item.update(cambios)
            estado = 400
            if not error:
                with db:
                    if original is None:
                        insertar(db, dict(cambios, origen=""))
                    else:
                        campos = ", ".join(f"{campo} = :{campo}" for campo in cambios)
                        actualizado = db.execute(
                            f"UPDATE rutas SET {campos}, revision = revision + 1 "
                            "WHERE id = :id AND revision = :revision",
                            dict(cambios, id=ruta_id, revision=request.form.get("revision", "")))
                        if not actualizado.rowcount:
                            abort(409, "Otro usuario modificó esta ruta. Vuelve a abrirla.")
                return redirect(url_for(".listar", seccion=item["seccion"], grupo=item["grupo"]), 303)
    return render_template("tarifario_form.html", item=item, ruta_id=ruta_id, error=error,
                           secciones=SECCIONES, campos=CAMPOS, csrf=token_csrf(), limite=limite), estado


@tarifario.post("/<int:ruta_id>/eliminar")
def eliminar(ruta_id):
    with conectar() as db, db:
        item = buscar(db, ruta_id)
        borrado = db.execute("DELETE FROM rutas WHERE id = ? AND revision = ?",
                             (ruta_id, request.form.get("revision", "")))
        if not borrado.rowcount:
            abort(409, "Otro usuario modificó esta ruta. Vuelve a abrirla.")
    return redirect(url_for(".listar", seccion=item["seccion"], grupo=item["grupo"]), 303)


@tarifario.post("/importar")
def importar():
    archivo = request.files.get("archivo")
    if not archivo or not archivo.filename.lower().endswith(".xlsx"):
        abort(400, "Selecciona un archivo .xlsx.")
    try:
        with ZipFile(archivo.stream) as zip_excel:
            if sum(entrada.file_size for entrada in zip_excel.infolist()) > 80_000_000:
                abort(413)
        archivo.stream.seek(0)
        registros = leer_tarifario(archivo.stream)
    except (BadZipFile, InvalidFileException, KeyError, ValueError, ParseError):
        abort(400, "No se pudo leer el tarifario organizado de Movitransa.")
    if not registros:
        abort(400, "El archivo no contiene rutas para importar.")
    with conectar() as db, db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM importaciones").fetchone():
            abort(409, "El tarifario ya tiene una importación inicial.")
        for item in registros:
            insertar(db, item)
        db.execute("INSERT INTO importaciones VALUES (1)")
    return redirect(url_for(".listar"), 303)
