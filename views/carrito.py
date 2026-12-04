"""Vistas del carrito y de los pedidos del cliente."""
import json

import pymysql
from flask import (current_app, flash, jsonify, redirect, render_template,
                   request, session, url_for)

from decoradores import cliente_requerido
from helpers import leer_items
from imagenes import ruta_imagen
from models import catalogo
from models import pedido as pedido_model


def carrito():
    # El contenido vive en el navegador; main.js lo dibuja pidiendo los datos
    # reales (precios, fotos) a /api/carrito.
    if session.get("rol") == "administrador":
        return redirect(url_for("admin_dashboard"))
    return render_template("carrito.html", max_unidades=pedido_model.MAX_UNIDADES)


def api_carrito():
    datos = request.get_json(silent=True) or {}
    items = leer_items(json.dumps(datos.get("items", {})))
    try:
        filas = catalogo.productos_por_ids(list(items))
    except pymysql.MySQLError as error:
        current_app.logger.error("Error de MySQL: %s", error)
        return jsonify({"error": "db"}), 503

    productos = [{
        "id": f["id"],
        "nombre": f["nombre"],
        "vendedor": f["vendedor"],
        "precio": int(f["precio_final"]),
        "cantidad": min(items[f["id"]], int(f["cantidad_disponible"])),
        "stock": int(f["cantidad_disponible"]),
        "img": url_for("static", filename=ruta_imagen(f["nombre"], f["img"])),
    } for f in filas if int(f["cantidad_disponible"]) > 0]
    return jsonify({"productos": productos})


@cliente_requerido
def mis_pedidos():
    pedidos, items = [], {}
    try:
        pedidos, items = pedido_model.de_cliente(session["usuario_id"])
    except pymysql.MySQLError as error:
        current_app.logger.error("Error de MySQL: %s", error)
        flash("No pudimos cargar tus pedidos.", "danger")
    return render_template(
        "mis_pedidos.html", pedidos=pedidos, items=items,
        vaciar=request.args.get("vaciar") == "1",
    )
