"""Pasarela de pago propia de FRITOS TECH (simulada: no mueve dinero real).

Flujo:  carrito -> pago_iniciar -> pago_pasarela -> pago_confirmar -> pago_exito
Hasta que el cliente confirma en la pasarela no se crea el pedido ni se toca
el inventario: lo que va a pagar se guarda en la sesión.
"""
import re
import secrets

import pymysql
from flask import (current_app, flash, redirect, render_template, request,
                   session, url_for)

from decoradores import cliente_requerido
from helpers import leer_items
from models import catalogo
from models import pedido as pedido_model

CORREO_VALIDO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _volver_al_carrito(mensaje, categoria="danger"):
    flash(mensaje, categoria)
    return redirect(url_for("carrito"))


@cliente_requerido
def pago_iniciar():
    """Botón «Ir a pagar» del carrito: valida y manda al cliente a la pasarela."""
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

    try:
        # Los precios y el inventario se consultan en el servidor, nunca se
        # confía en lo que mande el navegador.
        filas = catalogo.productos_por_ids(list(items))
        por_id = {int(f["id"]): f for f in filas}
        if len(por_id) != len(items):
            return _volver_al_carrito("Algún producto ya no está disponible. Revisa tu carrito.", "warning")
        total = 0
        for producto_id, cantidad in items.items():
            f = por_id[producto_id]
            if cantidad > int(f["cantidad_disponible"] or 0):
                return _volver_al_carrito("Inventario insuficiente para " + f["nombre"] + ".", "warning")
            total += int(f["precio_final"]) * cantidad
    except pymysql.MySQLError as error:
        current_app.logger.error("Error de MySQL: %s", error)
        return _volver_al_carrito("No pudimos preparar el pago. Inténtalo de nuevo.")

    session.pop("pago_aprobado", None)
    session["pago_pendiente"] = {
        "items": items, "tipo": tipo, "direccion": direccion,
        "notas": notas, "total": total,
    }
    return redirect(url_for("pago_pasarela"))


@cliente_requerido
def pago_pasarela():
    """Pantalla de la pasarela: resumen, correo y botón de pagar."""
    pendiente = session.get("pago_pendiente")
    if not pendiente:
        return _volver_al_carrito("No hay un pago en curso. Revisa tu carrito.", "warning")
    unidades = sum(int(v) for v in pendiente["items"].values())
    return render_template("pago_pasarela.html", total=pendiente["total"],
                           unidades=unidades, tipo=pendiente["tipo"])


@cliente_requerido
def pago_confirmar():
    """Aprueba el pago, registra el pedido y guarda la transacción."""
    pendiente = session.get("pago_pendiente")
    if not pendiente:
        # Doble clic o recarga: si ya se aprobó, se muestra la confirmación.
        if session.get("pago_aprobado"):
            return redirect(url_for("pago_exito"))
        return _volver_al_carrito("No hay un pago en curso. Revisa tu carrito.", "warning")

    correo = request.form.get("correo", "").strip()
    if len(correo) > 120 or not CORREO_VALIDO.match(correo):
        flash("Escribe un correo electrónico válido.", "danger")
        return redirect(url_for("pago_pasarela"))

    referencia = "FT-" + secrets.token_hex(5).upper()
    try:
        pedido_id = pedido_model.crear(
            session["usuario_id"], pendiente["tipo"], pendiente["direccion"],
            pendiente["notas"],
            # La sesión (JSON) convierte las claves numéricas en texto: se restauran.
            {int(k): int(v) for k, v in pendiente["items"].items()},
            pago={"referencia": referencia, "correo": correo, "monto": pendiente["total"]},
        )
    except ValueError as error:
        # Inventario o precios cambiaron mientras el cliente estaba en la pasarela.
        session.pop("pago_pendiente", None)
        return _volver_al_carrito(str(error), "warning")
    except pymysql.MySQLError as error:
        current_app.logger.error("Error de MySQL al registrar el pago: %s", error)
        return _volver_al_carrito("No pudimos registrar tu pago. No se cobró nada; inténtalo de nuevo.")

    session.pop("pago_pendiente", None)
    session["pago_aprobado"] = {
        "pedido_id": pedido_id, "referencia": referencia,
        "correo": correo, "total": pendiente["total"],
    }
    return redirect(url_for("pago_exito"))


@cliente_requerido
def pago_exito():
    """Confirmación de compra."""
    aprobado = session.get("pago_aprobado")
    if not aprobado:
        return redirect(url_for("mis_pedidos"))
    return render_template("pago_exito.html", **aprobado)


@cliente_requerido
def pago_cancelar():
    """El cliente sale de la pasarela sin pagar: su carrito sigue intacto."""
    session.pop("pago_pendiente", None)
    return _volver_al_carrito("Pago cancelado. Tu carrito sigue guardado.", "info")
