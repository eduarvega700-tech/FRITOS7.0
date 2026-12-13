"""Vistas de autenticación: roles, inicio de sesión, registro y salida."""
import pymysql
import hashlib
import secrets
from flask import (abort, current_app, flash, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from models import usuario
from models.roles import (ROLES_REGISTRO, buscar_rol, buscar_rol_acceso)
from correo import enviar_correo_recuperacion


def destino_por_rol(rol):
    # El administrador y el vendedor entran a su panel; los demás a explorar.
    if rol == "administrador":
        return url_for("admin_dashboard")
    if rol == "vendedor":
        return url_for("panel_vendedor")
    return url_for("explorar")

def clave_segura(clave):
    """Comprueba los requisitos mínimos de seguridad."""
    tiene_longitud = len(clave) >= 8
    tiene_numero = any(caracter.isdigit() for caracter in clave)
    tiene_simbolo = any(
        not caracter.isalnum() and not caracter.isspace()
        for caracter in clave
    )
    return tiene_longitud and tiene_numero and tiene_simbolo

def iniciar_sesion():
    return render_template("seleccionar_rol.html", roles=ROLES_REGISTRO)


def acceso_rol(rol):
    rol_actual = buscar_rol_acceso(rol)
    if rol_actual is None:
        abort(404)

    # Si ya inició sesión, lo llevamos directo a su página.
    if request.method == "GET" and "usuario_id" in session:
        return redirect(destino_por_rol(session.get("rol")))

    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()
        clave = request.form.get("clave", "")

        if not correo or not clave:
            flash("Escribe tu correo y tu contraseña.", "danger")
            return redirect(url_for("acceso_rol", rol=rol))

        try:
            usr = usuario.buscar_para_login(correo, rol)
            if usr is None or not check_password_hash(usr["clave_hash"], clave):
                flash("Correo o contraseña incorrectos.", "danger")
                return redirect(url_for("acceso_rol", rol=rol))
            usuario.registrar_acceso(usr["id"], request.remote_addr)
        except pymysql.MySQLError as error:
            current_app.logger.error("Error de MySQL: %s", error)
            flash(
                "No pudimos conectar con la base de datos. "
                "Inténtalo de nuevo en unos minutos.",
                "danger",
            )
            return redirect(url_for("acceso_rol", rol=rol))

        # Sesión nueva (evita reutilizar sesiones anteriores).
        session.clear()
        session["usuario_id"] = usr["id"]
        session["nombre"] = usr["nombre"]
        session["rol"] = usr["rol"]
        return redirect(destino_por_rol(usr["rol"]))

    return render_template("auth.html", rol=rol_actual)


def salir():
    session.clear()
    flash("Cerraste sesión. ¡Vuelve pronto!", "info")
    return redirect(url_for("index"))


def registro():
    # Primero se debe seleccionar un rol.
    return redirect(url_for("iniciar_sesion"))


def registro_rol(rol):
    rol_actual = buscar_rol(rol)
    if rol_actual is None:
        abort(404)

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        clave = request.form.get("clave", "")
        confirmar_clave = request.form.get("confirmar_clave", "")

        if not nombre or not correo or not clave or not confirmar_clave:
            flash("Completa todos los campos.", "danger")
        elif "@" not in correo or len(correo) > 150 or len(nombre) > 120:
            flash("Revisa tu nombre y tu correo electrónico.", "danger")
        elif clave != confirmar_clave:
            flash("Las contraseñas no coinciden.", "danger")
            
        elif not clave_segura(clave):
         flash(
          "La contraseña debe tener mínimo 8 caracteres, "
          "al menos un número y un símbolo.",
          "danger", 
          )
         
        else:
            try:
                usuario.crear(nombre, correo, generate_password_hash(clave), rol)
                flash("¡Cuenta creada! Ya puedes iniciar sesión.", "success")
                return redirect(url_for("acceso_rol", rol=rol))
            except pymysql.IntegrityError:
                flash("Ese correo ya está registrado.", "danger")
            except pymysql.MySQLError as error:
                current_app.logger.error("Error de MySQL: %s", error)
                flash(
                    "No pudimos conectar con la base de datos. "
                    "Inténtalo de nuevo en unos minutos.",
                    "danger",
                )
        return redirect(url_for("registro_rol", rol=rol))

    return render_template("registro.html", rol=rol_actual)

def recuperar_contrasena():
    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()

        if not correo or "@" not in correo:
            flash("Escribe un correo electrónico válido.", "danger")
            return redirect(url_for("recuperar_contrasena"))

        try:
            cuenta = usuario.buscar_correo_recuperacion(correo)

            if cuenta:
                token = secrets.token_urlsafe(32)
                token_hash = hashlib.sha256(token.encode()).hexdigest()

                usuario.crear_token_recuperacion(correo, token_hash)

                enlace = url_for(
                    "restablecer_contrasena",
                    token=token,
                    _external=True,
                )

                enviar_correo_recuperacion(correo, enlace)

        except Exception as error:
            current_app.logger.error(
                "Error al solicitar recuperación de contraseña: %s",
                error,
            )

        flash(
            "Si el correo está registrado, recibirás instrucciones "
            "para recuperar tu contraseña.",
            "info",
        )
        return redirect(url_for("recuperar_contrasena"))

    return render_template("recuperar_contrasena.html")


def restablecer_contrasena(token):
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    try:
        registro_token = usuario.buscar_token_recuperacion(token_hash)
    except pymysql.MySQLError as error:
        current_app.logger.error(
            "Error al validar token de recuperación: %s",
            error,
        )
        flash("No pudimos validar el enlace. Inténtalo nuevamente.", "danger")
        return redirect(url_for("iniciar_sesion"))

    if registro_token is None:
        flash(
            "El enlace no es válido, ya fue utilizado o ha expirado.",
            "danger",
        )
        return redirect(url_for("recuperar_contrasena"))

    if request.method == "POST":
        clave = request.form.get("clave", "")
        confirmar_clave = request.form.get("confirmar_clave", "")

        if not clave_segura(clave):
            flash(
                "La contraseña debe tener mínimo 8 caracteres, "
                "al menos un número y un símbolo.",
                "danger"
            )
        elif clave != confirmar_clave:
            flash("Las contraseñas no coinciden.", "danger")
        else:
            nueva_clave_hash = generate_password_hash(clave)
            try:
                actualizado = usuario.cambiar_clave_recuperacion(
                    registro_token["id"], registro_token["correo"], nueva_clave_hash
                )
                if actualizado:
                    flash("¡Contraseña actualizada! Ya puedes iniciar sesión.", "success")
                    return redirect(url_for("iniciar_sesion"))

                flash("El enlace ya no es válido o ha expirado.", "danger")
                return redirect(url_for("recuperar_contrasena"))

            except pymysql.MySQLError as error:
                current_app.logger.error("Error al cambiar contraseña: %s", error)
                flash("No pudimos actualizar tu contraseña. Inténtalo nuevamente.", "danger")

    return render_template("nueva_contrasena.html")