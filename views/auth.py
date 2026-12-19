
"""Vistas de autenticación: roles, inicio de sesión, registro y salida."""

import hashlib
import re
import secrets

import pymysql
from firebase_admin.exceptions import FirebaseError
from flask import (
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from correo import enviar_correo_recuperacion
from models import usuario
from models.roles import ROLES_REGISTRO, buscar_rol, buscar_rol_acceso
from services.firebase_service import verificar_token_firebase


PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ROLES_CON_FIREBASE = ("cliente", "vendedor", "domiciliario")


def destino_por_rol(rol):
    """Determina la página de destino según el rol."""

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
    """Muestra la selección de tipo de usuario."""

    return render_template(
        "seleccionar_rol.html",
        roles=ROLES_REGISTRO,
    )


def acceso_rol(rol):
    """Inicio de sesión tradicional con correo y contraseña."""

    rol_actual = buscar_rol_acceso(rol)

    if rol_actual is None:
        abort(404)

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

            if (
                usr is None
                or not usr.get("clave_hash")
                or not check_password_hash(usr["clave_hash"], clave)
            ):
                flash("Correo o contraseña incorrectos.", "danger")
                return redirect(url_for("acceso_rol", rol=rol))

            if not usr.get("activo"):
                flash(
                    "Tu cuenta está desactivada. Contacta con soporte.",
                    "danger",
                )
                return redirect(url_for("acceso_rol", rol=rol))

            usuario.registrar_acceso(
                usr["id"],
                request.remote_addr,
            )

        except pymysql.MySQLError:
            current_app.logger.exception(
                "Error de MySQL durante el inicio de sesión."
            )

            flash(
                "No pudimos conectar con la base de datos. "
                "Inténtalo de nuevo en unos minutos.",
                "danger",
            )
            return redirect(url_for("acceso_rol", rol=rol))

        session.clear()
        session["usuario_id"] = usr["id"]
        session["nombre"] = usr["nombre"]
        session["rol"] = usr["rol"]

        return redirect(destino_por_rol(usr["rol"]))

    return render_template("auth.html", rol=rol_actual)


def autenticar_firebase(rol):
    """Verifica la identidad de Firebase y crea o inicia una cuenta."""

    rol_actual = buscar_rol(rol)

    if rol_actual is None:
        return jsonify({
            "ok": False,
            "mensaje": (
                "Este tipo de cuenta no permite "
                "autenticación con Firebase."
            ),
        }), 403

    datos = request.get_json(silent=True)

    if not isinstance(datos, dict):
        return jsonify({
            "ok": False,
            "mensaje": "Los datos recibidos no son válidos.",
        }), 400

    id_token = datos.get("idToken", "")
    nombre_recibido = datos.get("nombre", "")

    if not isinstance(id_token, str) or not id_token.strip():
        return jsonify({
            "ok": False,
            "mensaje": "No recibimos un token de autenticación válido.",
        }), 400

    if not isinstance(nombre_recibido, str):
        return jsonify({
            "ok": False,
            "mensaje": "El nombre recibido no es válido.",
        }), 400

    id_token = id_token.strip()
    nombre_recibido = nombre_recibido.strip()

    try:
        identidad = verificar_token_firebase(id_token)

        firebase_uid = identidad.get("uid")

        correo = (
            identidad.get("email")
            if identidad.get("email_verified")
            else None
        )

        telefono = identidad.get("phone_number")
        nombre = identidad.get("name") or nombre_recibido

        if not isinstance(firebase_uid, str) or not firebase_uid.strip():
            return jsonify({
                "ok": False,
                "mensaje": "No se pudo identificar tu cuenta de Firebase.",
            }), 401

        firebase_uid = firebase_uid.strip()

        if correo is not None:
            if not isinstance(correo, str):
                correo = None
            else:
                correo = correo.strip().lower() or None

        if telefono is not None and not isinstance(telefono, str):
            telefono = None

        if telefono:
            telefono = telefono.strip() or None

        if correo and len(correo) > 150:
            return jsonify({
                "ok": False,
                "mensaje": "El correo supera el límite permitido.",
            }), 400

        if telefono and len(telefono) > 20:
            return jsonify({
                "ok": False,
                "mensaje": "El teléfono supera el límite permitido.",
            }), 400

        if not correo and not telefono:
            return jsonify({
                "ok": False,
                "mensaje": (
                    "Necesitas un correo verificado "
                    "o un teléfono verificado."
                ),
            }), 400

        if not isinstance(nombre, str):
            nombre = ""

        nombre = nombre.strip()

        usr = usuario.buscar_por_firebase_uid(firebase_uid)

        if usr is not None:

            if not usr.get("activo"):
                return jsonify({
                    "ok": False,
                    "mensaje": (
                        "Tu cuenta está desactivada. "
                        "Contacta con soporte."
                    ),
                }), 403

            if usr["rol"] != rol:
                return jsonify({
                    "ok": False,
                    "mensaje": (
                        "Esta cuenta está registrada "
                        "con otro tipo de usuario."
                    ),
                }), 403

        else:
            # No vincular automáticamente cuentas por coincidencia de correo.
            if correo and usuario.buscar_por_correo(correo):
                return jsonify({
                    "ok": False,
                    "mensaje": (
                        "Este correo ya pertenece a una cuenta. "
                        "Inicia sesión con tu método habitual."
                    ),
                }), 409

            if telefono and usuario.buscar_por_telefono(telefono):
                return jsonify({
                    "ok": False,
                    "mensaje": (
                        "Este teléfono ya pertenece a "
                        "una cuenta registrada."
                    ),
                }), 409

            if not nombre:
                return jsonify({
                    "ok": False,
                    "mensaje": "Necesitamos tu nombre para crear la cuenta.",
                }), 400

            if len(nombre) > 120:
                return jsonify({
                    "ok": False,
                    "mensaje": (
                        "El nombre no puede superar los 120 caracteres."
                    ),
                }), 400

            usuario.crear_desde_firebase(
                nombre,
                correo,
                telefono,
                firebase_uid,
                rol,
            )

            usr = usuario.buscar_por_firebase_uid(firebase_uid)

            if usr is None:
                return jsonify({
                    "ok": False,
                    "mensaje": "No pudimos crear tu cuenta.",
                }), 500

            if not usr.get("activo"):
                return jsonify({
                    "ok": False,
                    "mensaje": "Tu cuenta está desactivada.",
                }), 403

        usuario.registrar_acceso(
            usr["id"],
            request.remote_addr,
        )

        session.clear()
        session["usuario_id"] = usr["id"]
        session["nombre"] = usr["nombre"]
        session["rol"] = usr["rol"]

        return jsonify({
            "ok": True,
            "mensaje": "Autenticación exitosa.",
            "redirect": destino_por_rol(usr["rol"]),
        }), 200

    except FirebaseError:
        current_app.logger.exception(
            "No se pudo verificar la identidad de Firebase."
        )

        return jsonify({
            "ok": False,
            "mensaje": (
                "No pudimos verificar tu identidad con Firebase."
            ),
        }), 401

    except pymysql.IntegrityError:
        current_app.logger.exception(
            "Conflicto al crear una cuenta de Firebase."
        )

        return jsonify({
            "ok": False,
            "mensaje": "Ya existe una cuenta con esos datos.",
        }), 409

    except pymysql.MySQLError:
        current_app.logger.exception(
            "Error de MySQL durante la autenticación Firebase."
        )

        return jsonify({
            "ok": False,
            "mensaje": "No pudimos conectar con la base de datos.",
        }), 500

    except (ValueError, TypeError):
        current_app.logger.exception(
            "Datos inválidos durante la autenticación Firebase."
        )

        return jsonify({
            "ok": False,
            "mensaje": "Los datos recibidos no son válidos.",
        }), 400


def vincular_google():
    """Vincula Google con la cuenta que ya inició sesión en FRITOS TECH."""

    usuario_id = session.get("usuario_id")
    rol_sesion = session.get("rol")

    if not usuario_id:
        return jsonify({
            "ok": False,
            "mensaje": "Debes iniciar sesión antes de vincular Google.",
        }), 401

    if rol_sesion not in ROLES_CON_FIREBASE:
        return jsonify({
            "ok": False,
            "mensaje": "Esta cuenta no permite vincular Google.",
        }), 403

    datos = request.get_json(silent=True)

    if not isinstance(datos, dict):
        return jsonify({
            "ok": False,
            "mensaje": "Los datos recibidos no son válidos.",
        }), 400

    id_token = datos.get("idToken")

    if not isinstance(id_token, str) or not id_token.strip():
        return jsonify({
            "ok": False,
            "mensaje": "No recibimos un token válido de Google.",
        }), 400

    try:
        identidad = verificar_token_firebase(id_token.strip())

        datos_firebase = identidad.get("firebase") or {}

        if not isinstance(datos_firebase, dict):
            return jsonify({
                "ok": False,
                "mensaje": "Los datos de autenticación no son válidos.",
            }), 401

        # Comprobar que Google está realmente vinculado a Firebase.
        identidades = datos_firebase.get("identities") or {}

        if (
            not isinstance(identidades, dict)
            or not identidades.get("google.com")
        ):
            return jsonify({
                "ok": False,
                "mensaje": (
                    "Esta identidad Firebase todavía no tiene "
                    "Google vinculado."
                ),
            }), 403

        correo_google = identidad.get("email")

        if (
            not identidad.get("email_verified")
            or not isinstance(correo_google, str)
            or not correo_google.strip()
        ):
            return jsonify({
                "ok": False,
                "mensaje": (
                    "Tu cuenta de Google debe tener un correo verificado."
                ),
            }), 403

        correo_google = correo_google.strip().lower()
        firebase_uid = identidad.get("uid")

        if not isinstance(firebase_uid, str) or not firebase_uid.strip():
            return jsonify({
                "ok": False,
                "mensaje": "No pudimos identificar tu cuenta de Google.",
            }), 401

        firebase_uid = firebase_uid.strip()

        usr = usuario.buscar_por_id(usuario_id)

        if usr is None or not usr.get("activo"):
            return jsonify({
                "ok": False,
                "mensaje": (
                    "No encontramos tu cuenta o está desactivada."
                ),
            }), 403

        if usr.get("rol") != rol_sesion:
            return jsonify({
                "ok": False,
                "mensaje": "La sesión no coincide con tu cuenta.",
            }), 403

        correo_cuenta = (usr.get("correo") or "").strip().lower()

        if not correo_cuenta or correo_cuenta != correo_google:
            return jsonify({
                "ok": False,
                "mensaje": (
                    "El correo de Google debe coincidir con "
                    "el correo de tu cuenta de FRITOS TECH."
                ),
            }), 409

        cuenta_uid = usuario.buscar_por_firebase_uid(firebase_uid)

        if cuenta_uid and cuenta_uid["id"] != usr["id"]:
            return jsonify({
                "ok": False,
                "mensaje": (
                    "Esta cuenta de Google ya está vinculada "
                    "a otro usuario."
                ),
            }), 409

        uid_actual = usr.get("firebase_uid")

        if uid_actual and uid_actual != firebase_uid:
            return jsonify({
                "ok": False,
                "mensaje": (
                    "Tu cuenta ya tiene otra identidad Firebase vinculada."
                ),
            }), 409

        if not uid_actual:
            filas_afectadas = usuario.vincular_firebase_uid(
                usr["id"],
                firebase_uid,
            )

            if filas_afectadas != 1:
                return jsonify({
                    "ok": False,
                    "mensaje": (
                        "No se pudo guardar la vinculación. "
                        "La cuenta pudo haber cambiado; "
                        "vuelve a intentarlo."
                    ),
                }), 409

        cuenta_verificada = usuario.buscar_por_firebase_uid(firebase_uid)

        if (
            not cuenta_verificada
            or cuenta_verificada["id"] != usr["id"]
        ):
            return jsonify({
                "ok": False,
                "mensaje": (
                    "No pudimos confirmar la vinculación de Google."
                ),
            }), 500

        return jsonify({
            "ok": True,
            "mensaje": (
                "Tu cuenta de Google quedó vinculada correctamente."
            ),
        }), 200

    except FirebaseError:
        current_app.logger.exception(
            "Error al verificar Google durante la vinculación."
        )

        return jsonify({
            "ok": False,
            "mensaje": "No pudimos verificar tu cuenta de Google.",
        }), 401

    except pymysql.IntegrityError:
        current_app.logger.exception(
            "Conflicto de UID durante la vinculación de Google."
        )

        return jsonify({
            "ok": False,
            "mensaje": "Esta cuenta de Google ya está vinculada.",
        }), 409

    except pymysql.MySQLError:
        current_app.logger.exception(
            "Error de MySQL durante la vinculación de Google."
        )

        return jsonify({
            "ok": False,
            "mensaje": (
                "No pudimos guardar la vinculación en la base de datos."
            ),
        }), 500


def vincular_apple():
    """Confirma Apple en la identidad Firebase del usuario actual."""

    usuario_id = session.get("usuario_id")
    rol_sesion = session.get("rol")

    if not usuario_id:
        return jsonify({
            "ok": False,
            "mensaje": "Debes iniciar sesión antes de vincular Apple.",
        }), 401

    if rol_sesion not in ROLES_CON_FIREBASE:
        return jsonify({
            "ok": False,
            "mensaje": "Esta cuenta no permite vincular Apple.",
        }), 403

    datos = request.get_json(silent=True)

    if not isinstance(datos, dict):
        return jsonify({
            "ok": False,
            "mensaje": "Los datos recibidos no son válidos.",
        }), 400

    id_token = datos.get("idToken")

    if not isinstance(id_token, str) or not id_token.strip():
        return jsonify({
            "ok": False,
            "mensaje": "No recibimos un token válido de Apple.",
        }), 400

    try:
        identidad = verificar_token_firebase(id_token.strip())

        firebase_uid = identidad.get("uid")

        if not isinstance(firebase_uid, str) or not firebase_uid.strip():
            return jsonify({
                "ok": False,
                "mensaje": "No pudimos identificar tu cuenta Firebase.",
            }), 401

        firebase_uid = firebase_uid.strip()

        usr = usuario.buscar_por_id(usuario_id)

        if (
            usr is None
            or not usr.get("activo")
            or usr.get("rol") != rol_sesion
        ):
            return jsonify({
                "ok": False,
                "mensaje": "No encontramos una cuenta activa válida.",
            }), 403

        # Apple debe estar asociado al mismo UID guardado en MySQL.
        if usr.get("firebase_uid") != firebase_uid:
            return jsonify({
                "ok": False,
                "mensaje": (
                    "La identidad Firebase no coincide con tu cuenta "
                    "de FRITOS TECH."
                ),
            }), 409

        # Confirmar que el token incluye la identidad Apple.
        datos_firebase = identidad.get("firebase") or {}

        if not isinstance(datos_firebase, dict):
            return jsonify({
                "ok": False,
                "mensaje": "No pudimos comprobar los proveedores Firebase.",
            }), 401

        identidades = datos_firebase.get("identities") or {}

        if (
            not isinstance(identidades, dict)
            or not identidades.get("apple.com")
        ):
            return jsonify({
                "ok": False,
                "mensaje": (
                    "Firebase todavía no confirma la vinculación de Apple."
                ),
            }), 409

        # Confirmar que el UID sigue perteneciendo al mismo usuario.
        cuenta_verificada = usuario.buscar_por_firebase_uid(firebase_uid)

        if (
            not cuenta_verificada
            or cuenta_verificada.get("id") != usr["id"]
        ):
            return jsonify({
                "ok": False,
                "mensaje": (
                    "No pudimos confirmar la vinculación con tu cuenta."
                ),
            }), 409

        return jsonify({
            "ok": True,
            "mensaje": (
                "Apple quedó vinculado correctamente a tu cuenta."
            ),
        }), 200

    except FirebaseError:
        current_app.logger.exception(
            "Error verificando Apple durante la vinculación."
        )

        return jsonify({
            "ok": False,
            "mensaje": "No pudimos verificar la vinculación de Apple.",
        }), 401

    except pymysql.MySQLError:
        current_app.logger.exception(
            "Error de MySQL durante la vinculación de Apple."
        )

        return jsonify({
            "ok": False,
            "mensaje": "No pudimos consultar tu cuenta.",
        }), 500


def recuperar_contrasena():
    """Solicita un enlace para recuperar la contraseña."""

    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()

        if not correo or not PATRON_CORREO.fullmatch(correo):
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

        except Exception:
            current_app.logger.exception(
                "Error al solicitar recuperación de contraseña."
            )

        # Mensaje genérico para no revelar si el correo está registrado.
        flash(
            "Si el correo está registrado, recibirás instrucciones "
            "para recuperar tu contraseña.",
            "info",
        )

        return redirect(url_for("recuperar_contrasena"))

    return render_template("recuperar_contrasena.html")


def restablecer_contrasena(token):
    """Valida el token y permite establecer una nueva contraseña."""

    token_hash = hashlib.sha256(token.encode()).hexdigest()

    try:
        registro_token = usuario.buscar_token_recuperacion(token_hash)

    except pymysql.MySQLError:
        current_app.logger.exception(
            "Error al validar token de recuperación."
        )

        flash(
            "No pudimos validar el enlace. Inténtalo nuevamente.",
            "danger",
        )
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
                "danger",
            )

        elif clave != confirmar_clave:
            flash("Las contraseñas no coinciden.", "danger")

        else:
            nueva_clave_hash = generate_password_hash(clave)

            try:
                actualizado = usuario.cambiar_clave_recuperacion(
                    registro_token["id"],
                    registro_token["correo"],
                    nueva_clave_hash,
                )

                if actualizado:
                    flash(
                        "¡Contraseña actualizada! Ya puedes iniciar sesión.",
                        "success",
                    )
                    return redirect(url_for("iniciar_sesion"))

                flash(
                    "El enlace ya no es válido o ha expirado.",
                    "danger",
                )
                return redirect(url_for("recuperar_contrasena"))

            except pymysql.MySQLError:
                current_app.logger.exception(
                    "Error al cambiar contraseña."
                )

                flash(
                    "No pudimos actualizar tu contraseña. "
                    "Inténtalo nuevamente.",
                    "danger",
                )

    return render_template("nueva_contrasena.html")


def salir():
    """Cierra la sesión del usuario."""

    session.clear()

    flash(
        "Cerraste sesión. ¡Vuelve pronto!",
        "info",
    )

    return redirect(url_for("index"))


def registro():
    """Redirige a la selección de rol."""

    return redirect(url_for("iniciar_sesion"))


def registro_rol(rol):
    """Registro tradicional con correo y contraseña."""

    rol_actual = buscar_rol(rol)

    if rol_actual is None:
        abort(404)

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        clave = request.form.get("clave", "")
        confirmar_clave = request.form.get("confirmar_clave", "")

        if not nombre or not correo or not clave or not confirmar_clave:
            flash(
                "Completa todos los campos.",
                "danger",
            )

        elif (
            len(nombre) > 120
            or len(correo) > 150
            or not PATRON_CORREO.fullmatch(correo)
        ):
            flash(
                "Revisa tu nombre y tu correo electrónico.",
                "danger",
            )

        elif clave != confirmar_clave:
            flash(
                "Las contraseñas no coinciden.",
                "danger",
            )

        elif not clave_segura(clave):
            flash(
                "La contraseña debe tener mínimo 8 caracteres, "
                "al menos un número y un símbolo.",
                "danger",
            )

        else:
            try:
                usuario.crear(
                    nombre,
                    correo,
                    generate_password_hash(clave),
                    rol,
                )

                flash(
                    "¡Cuenta creada! Ya puedes iniciar sesión.",
                    "success",
                )

                return redirect(
                    url_for("acceso_rol", rol=rol)
                )

            except pymysql.IntegrityError:
                flash(
                    "Ese correo ya está registrado.",
                    "danger",
                )

            except pymysql.MySQLError:
                current_app.logger.exception(
                    "Error de MySQL durante el registro."
                )

                flash(
                    "No pudimos conectar con la base de datos. "
                    "Inténtalo de nuevo en unos minutos.",
                    "danger",
                )

        return redirect(
            url_for("registro_rol", rol=rol)
        )

    return render_template(
        "registro.html",
        rol=rol_actual,
    )
