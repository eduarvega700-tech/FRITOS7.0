
"""Modelo Usuario: tabla usuario e historial_acceso."""

from db import consultar, ejecutar
from db import consultar, ejecutar, get_db

_COLUMNAS_LISTA = "id, nombre, correo, rol, activo, creado_en, ultimo_acceso"


def buscar_para_login(correo, rol):
    """Busca una cuenta para el inicio de sesión tradicional."""
    return consultar(
        "SELECT id, nombre, correo, clave_hash, rol, activo "
        "FROM usuario WHERE correo = %s AND rol = %s",
        (correo, rol),
        uno=True,
    )


def buscar_por_id(usuario_id):
    """Busca una cuenta mediante su identificador interno."""
    return consultar(
        "SELECT id, nombre, correo, telefono, firebase_uid, rol, activo "
        "FROM usuario WHERE id = %s LIMIT 1",
        (usuario_id,),
        uno=True,
    )


def buscar_por_firebase_uid(firebase_uid):
    """Busca una cuenta mediante su identificador único de Firebase."""
    return consultar(
        "SELECT id, nombre, correo, telefono, firebase_uid, rol, activo "
        "FROM usuario WHERE firebase_uid = %s LIMIT 1",
        (firebase_uid,),
        uno=True,
    )


def buscar_por_correo(correo):
    """Busca una cuenta existente por correo para detectar conflictos."""
    if not correo:
        return None

    return consultar(
        "SELECT id, nombre, correo, telefono, firebase_uid, rol, activo "
        "FROM usuario WHERE correo = %s LIMIT 1",
        (correo,),
        uno=True,
    )


def buscar_por_telefono(telefono):
    """Busca una cuenta existente por número de teléfono."""
    if not telefono:
        return None

    return consultar(
        "SELECT id, nombre, correo, telefono, firebase_uid, rol, activo "
        "FROM usuario WHERE telefono = %s LIMIT 1",
        (telefono,),
        uno=True,
    )


def crear_desde_firebase(nombre, correo, telefono, firebase_uid, rol):
    """Crea una cuenta vinculada a una identidad verificada de Firebase."""
    return ejecutar(
        "INSERT INTO usuario "
        "(nombre, correo, clave_hash, firebase_uid, telefono, rol) "
        "VALUES (%s, %s, NULL, %s, %s, %s)",
        (nombre, correo or None, firebase_uid, telefono or None, rol),
    )


def registrar_acceso(usuario_id, ip):
    """Actualiza el último acceso y registra el historial."""
    ejecutar(
        "UPDATE usuario SET ultimo_acceso = NOW() WHERE id = %s",
        (usuario_id,),
    )

    ejecutar(
        "INSERT INTO historial_acceso (usuario_id, ip) VALUES (%s, %s)",
        (usuario_id, ip),
    )


def crear(nombre, correo, clave_hash, rol):
    """Crea una cuenta con correo y contraseña."""
    return ejecutar(
        "INSERT INTO usuario (nombre, correo, clave_hash, rol) "
        "VALUES (%s, %s, %s, %s)",
        (nombre, correo, clave_hash, rol),
    )


def crear_o_actualizar_admin(nombre, correo, clave_hash):
    """Crea un administrador nuevo o actualiza uno existente."""

    existente = buscar_por_correo(correo)

    if existente:
        if existente.get("rol") != "administrador":
            raise ValueError(
                "Ese correo ya pertenece a una cuenta que no es administrador."
            )

        return ejecutar(
            "UPDATE usuario "
            "SET nombre = %s, clave_hash = %s, activo = 1 "
            "WHERE id = %s AND rol = 'administrador'",
            (nombre, clave_hash, existente["id"]),
        )

    return ejecutar(
        "INSERT INTO usuario (nombre, correo, clave_hash, rol) "
        "VALUES (%s, %s, %s, 'administrador')",
        (nombre, correo, clave_hash),
    )


def listar(rol=""):
    """Lista las cuentas, opcionalmente filtradas por rol."""
    base = f"SELECT {_COLUMNAS_LISTA} FROM usuario "

    if rol:
        return consultar(
            base + "WHERE rol = %s ORDER BY id DESC",
            (rol,),
        )

    return consultar(base + "ORDER BY id DESC")


def recientes(limite=6):
    """Obtiene las cuentas creadas más recientemente."""
    return consultar(
        "SELECT nombre, correo, rol, activo, creado_en "
        "FROM usuario ORDER BY id DESC LIMIT %s",
        (limite,),
    )


def alternar_activo(usuario_id):
    """Activa o desactiva una cuenta."""
    return ejecutar(
        "UPDATE usuario SET activo = 1 - activo WHERE id = %s",
        (usuario_id,),
    )


def vincular_firebase_uid(usuario_id, firebase_uid):
    """Vincula una identidad Firebase a una cuenta existente."""

    if not usuario_id or not firebase_uid:
        raise ValueError("Faltan datos para vincular la cuenta.")

    return ejecutar(
        "UPDATE usuario "
        "SET firebase_uid = %s "
        "WHERE id = %s "
        "AND (firebase_uid IS NULL OR firebase_uid = %s) "
        "AND rol IN ('cliente', 'vendedor', 'domiciliario')",
        (firebase_uid, usuario_id, firebase_uid),
    )


def crear_token_recuperacion(correo, token_hash):
    """Crea un token e invalida los anteriores."""
    conexion = get_db()

    try:
        conexion.begin()

        with conexion.cursor() as cur:
            cur.execute(
                """
                UPDATE recuperacion_contrasena
                SET usado_en = NOW()
                WHERE correo = %s AND usado_en IS NULL
                """,
                (correo,),
            )

            cur.execute(
                """
                INSERT INTO recuperacion_contrasena
                    (correo, token_hash, expira_en)
                VALUES (%s, %s, DATE_ADD(NOW(), INTERVAL 30 MINUTE))
                """,
                (correo, token_hash),
            )

        conexion.commit()

    except Exception:
        conexion.rollback()
        raise


def buscar_token_recuperacion(token_hash):
    """Busca un token válido y no utilizado."""
    return consultar(
        """
        SELECT id, correo
        FROM recuperacion_contrasena
        WHERE token_hash = %s
          AND usado_en IS NULL
          AND expira_en > NOW()
        LIMIT 1
        """,
        (token_hash,),
        uno=True,
    )


def cambiar_clave_recuperacion(token_id, correo, nueva_clave_hash):
    """Actualiza la contraseña y consume el token."""
    conexion = get_db()

    try:
        conexion.begin()

        with conexion.cursor() as cur:
            cur.execute(
                """
                SELECT id
                FROM recuperacion_contrasena
                WHERE id = %s
                  AND correo = %s
                  AND usado_en IS NULL
                  AND expira_en > NOW()
                FOR UPDATE
                """,
                (token_id, correo),
            )

            if cur.fetchone() is None:
                conexion.rollback()
                return False

            cur.execute(
                """
                UPDATE usuario
                SET clave_hash = %s
                WHERE correo = %s
                """,
                (nueva_clave_hash, correo),
            )

            if cur.rowcount != 1:
                conexion.rollback()
                return False

            cur.execute(
                """
                UPDATE recuperacion_contrasena
                SET usado_en = NOW()
                WHERE id = %s AND usado_en IS NULL
                """,
                (token_id,),
            )

        conexion.commit()
        return True

    except Exception:
        conexion.rollback()
        raise

def buscar_correo_recuperacion(correo):
    """Busca una cuenta activa por su correo."""
    return consultar(
        """
        SELECT correo
        FROM usuario
        WHERE correo = %s AND activo = 1
        LIMIT 1
        """,
        (correo,),
        uno=True,
    )