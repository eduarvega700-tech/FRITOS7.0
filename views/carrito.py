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
import paypal


def carrito():
    # El contenido vive en el navegador; main.js lo dibuja pidiendo los datos
    # reales (precios, fotos) a /api/carrito.
    if session.get("rol") == "administrador":
        return redirect(url_for("admin_dashboard"))
    paypal_listo = bool(current_app.config.get("PAYPAL_CLIENT_ID")
                        and current_app.config.get("PAYPAL_CLIENT_SECRET"))
    return render_template("carrito.html", max_unidades=pedido_model.MAX_UNIDADES,
                           paypal_listo=paypal_listo)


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
def pedido_nuevo():
    items = leer_items(request.form.get("items", ""))
    tipo = request.form.get("tipo_entrega", "")
    direccion = request.form.get("direccion", "").strip()
    notas = request.form.get("notas", "").strip()

    if not items:
        flash("Tu carrito está vacío.", "warning")
        return redirect(url_for("carrito"))
    if tipo not in pedido_model.TIPOS_ENTREGA:
        flash("Elige si quieres recoger o recibir a domicilio.", "danger")
        return redirect(url_for("carrito"))
    if tipo == "domicilio" and len(direccion) < 6:
        flash("Escribe la dirección de entrega.", "danger")
        return redirect(url_for("carrito"))
    if len(direccion) > 200 or len(notas) > 255:
        flash("La dirección o las notas son demasiado largas.", "danger")
        return redirect(url_for("carrito"))

    try:
        filas = catalogo.productos_por_ids(list(items))
        if len(filas) != len(items):
            flash("Algún producto ya no está disponible. Revisa tu carrito.", "warning")
            return redirect(url_for("carrito"))
        pedido_id = pedido_model.crear(
            session["usuario_id"], tipo, direccion, notas, items
        )
    except ValueError as error:
        flash(str(error), "warning")
        return redirect(url_for("carrito"))
    except pymysql.MySQLError as error:
        current_app.logger.error("Error de MySQL: %s", error)
        flash("No pudimos registrar tu pedido. Inténtalo de nuevo.", "danger")
        return redirect(url_for("carrito"))

    flash(f"¡Pedido #{pedido_id} recibido! Te avisaremos cuando avance.", "success")
    # vaciar=1 le dice a main.js que limpie el carrito del navegador.
    return redirect(url_for("mis_pedidos", vaciar=1))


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


def _volver_al_carrito(mensaje, categoria="danger"):
    flash(mensaje, categoria)
    return redirect(url_for("carrito"))


@cliente_requerido
def pago_iniciar():
    """Botón «Ir a pagar»: crea la orden en PayPal y manda al cliente a pagar allá."""
    items = leer_items(request.form.get("items", ""))
    tipo = request.form.get("tipo_entrega", "")
    direccion = request.form.get("direccion", "").strip()
    notas = request.form.get("notas", "").strip()

    if not items:
        return _volver_al_carrito("Tu carrito está vacío.", "warning")
    if tipo not in pedido_model.TIPOS_ENTREGA:
        return _volver_al_carrito("Elige si quieres recoger o recibir a domicilio.")
    if tipo == "domicilio" and len(direccion) < 6:
        return _volver_al_carrito("Escribe la dirección de entrega.")
    if len(direccion) > 200 or len(notas) > 255:
        return _volver_al_carrito("La dirección o las notas son demasiado largas.")
    tasa = current_app.config.get("PAYPAL_COP_PER_USD", 0)
    if tasa <= 0:
        current_app.logger.error("Falta configurar PAYPAL_COP_PER_USD")
        return _volver_al_carrito("El pago en línea aún no está configurado. Intenta más tarde.")

    try:
        # Los precios y el inventario se consultan en el servidor, nunca se
        # confía en lo que mande el navegador.
        filas = catalogo.productos_por_ids(list(items))
        por_id = {int(f["id"]): f for f in filas}
        if len(por_id) != len(items):
            return _volver_al_carrito("Algún producto ya no está disponible. Revisa tu carrito.", "warning")
        total_cop = 0
        for producto_id, cantidad in items.items():
            f = por_id[producto_id]
            if not f.get("cantidad_disponible") or cantidad > int(f["cantidad_disponible"]):
                return _volver_al_carrito("Inventario insuficiente para " + f["nombre"] + ".", "warning")
            total_cop += int(f["precio_final"]) * cantidad
        total_usd = f"{round(total_cop / tasa, 2):.2f}"
        if float(total_usd) <= 0:
            return _volver_al_carrito("El total calculado no es válido.")

        orden = paypal.crear_orden(
            total_usd, "USD", session["usuario_id"],
            url_for("pago_retorno", _external=True),
            url_for("pago_cancelado", _external=True),
        )
        enlace = paypal.enlace_pago(orden)
    except RuntimeError as error:
        return _volver_al_carrito(str(error))
    except pymysql.MySQLError as error:
        current_app.logger.error("Error de MySQL al preparar PayPal: %s", error)
        return _volver_al_carrito("No pudimos preparar el pago. Inténtalo de nuevo.")

    # Se guarda lo necesario para registrar el pedido cuando PayPal nos devuelva al cliente.
    session["paypal_checkout"] = {
        "order_id": orden["id"], "items": items, "tipo": tipo,
        "direccion": direccion, "notas": notas,
        "total_cop": total_cop, "total_usd": total_usd, "currency": "USD",
    }
    return redirect(enlace)


def _pedido_pagado(pedido_id):
    flash(f"¡Pago confirmado! Tu pedido #{pedido_id} fue recibido.", "success")
    # vaciar=1 le dice a main.js que limpie el carrito del navegador.
    return redirect(url_for("mis_pedidos", vaciar=1))


@cliente_requerido
def pago_retorno():
    """PayPal devuelve aquí al cliente: se captura el pago y se registra el pedido."""
    order_id = request.args.get("token", "")
    if not order_id:
        return _volver_al_carrito("No recibimos la confirmación del pago.")

    try:
        # Si el cliente recarga esta página, el pedido ya existe: no se cobra dos veces.
        existente = pedido_model.por_paypal_order(order_id)
        if existente:
            if int(existente["cliente_id"]) != int(session["usuario_id"]):
                return _volver_al_carrito("Esta orden no pertenece a tu cuenta.")
            return _pedido_pagado(existente["id"])

        checkout = session.get("paypal_checkout") or {}
        if order_id != checkout.get("order_id"):
            return _volver_al_carrito("La orden de pago no coincide con tu sesión. Inténtalo de nuevo.")

        resultado = paypal.capturar_orden(order_id)
        if resultado.get("status") != "COMPLETED":
            return _volver_al_carrito("PayPal todavía no confirma el pago.", "warning")
        unidades = (resultado.get("purchase_units") or [{}])[0]
        capturas = (unidades.get("payments") or {}).get("captures") or []
        captura = next((c for c in capturas if c.get("status") == "COMPLETED"), None)
        if not captura:
            return _volver_al_carrito("No encontramos un pago completado en PayPal.")
        importe = captura.get("amount") or {}
        if (importe.get("currency_code") != checkout.get("currency")
                or importe.get("value") != checkout.get("total_usd")):
            current_app.logger.error("Importe/moneda PayPal no coincide para %s", order_id)
            return _volver_al_carrito("El importe confirmado no coincide con el pedido.")

        try:
            pedido_id = pedido_model.crear(
                session["usuario_id"], checkout["tipo"], checkout["direccion"],
                checkout["notas"],
                # La sesión (JSON) convierte las claves numéricas en texto: se restauran.
                {int(k): int(v) for k, v in checkout["items"].items()},
                pago={"order_id": order_id, "capture_id": captura["id"],
                      "currency": "USD", "amount": checkout["total_usd"]},
            )
        except ValueError as error:
            # Pasa si el inventario cambió mientras el cliente pagaba.
            current_app.logger.error("Pago %s capturado pero el pedido no se registró: %s", order_id, error)
            session.pop("paypal_checkout", None)
            return _volver_al_carrito(
                f"Recibimos tu pago, pero {error} Contacta al administrador con el código {order_id}.",
                "warning",
            )
        session.pop("paypal_checkout", None)
        return _pedido_pagado(pedido_id)
    except RuntimeError as error:
        current_app.logger.exception("Error al confirmar pago PayPal")
        return _volver_al_carrito(str(error) or "No se pudo confirmar el pago.")
    except pymysql.MySQLError as error:
        current_app.logger.exception("Pago confirmado pero no se pudo registrar el pedido: %s", error)
        return _volver_al_carrito(
            "PayPal confirmó el pago, pero no pudimos registrar el pedido. "
            "Contacta al administrador con el código " + order_id + ".", "danger",
        )


@cliente_requerido
def pago_cancelado():
    """El cliente volvió desde PayPal sin pagar: su carrito sigue intacto."""
    session.pop("paypal_checkout", None)
    return _volver_al_carrito("Pago cancelado. Tu carrito sigue guardado.", "info")
