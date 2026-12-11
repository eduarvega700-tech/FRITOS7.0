"""Modelo Usuario: tabla usuario e historial_acceso."""
from db import consultar, ejecutar
from db import consultar, ejecutar, get_db

_COLUMNAS_LISTA = "id, nombre, correo, rol, activo, creado_en, ultimo_acceso"


def buscar_para_login(correo, rol):
    return consultar(
        "SELECT id, nombre, correo, clave_hash, rol "
        "FROM usuario WHERE correo = %s AND rol = %s AND activo = 1",
        (correo, rol),
        uno=True,
    )


def registrar_acceso(usuario_id, ip):
    ejecutar("UPDATE usuario SET ultimo_acceso = NOW() WHERE id = %s", (usuario_id,))
    ejecutar(
        "INSERT INTO historial_acceso (usuario_id, ip) VALUES (%s, %s)",
        (usuario_id, ip),
    )


def crear(nombre, correo, clave_hash, rol):
    return ejecutar(
        "INSERT INTO usuario (nombre, correo, clave_hash, rol) VALUES (%s, %s, %s, %s)",
        (nombre, correo, clave_hash, rol),
    )


def crear_o_actualizar_admin(nombre, correo, clave_hash):
    return ejecutar(
        "INSERT INTO usuario (nombre, correo, clave_hash, rol) "
        "VALUES (%s, %s, %s, 'administrador') "
        "ON DUPLICATE KEY UPDATE nombre = VALUES(nombre), "
        "clave_hash = VALUES(clave_hash), rol = 'administrador', activo = 1",
        (nombre, correo, clave_hash),
    )


def listar(rol=""):
    base = f"SELECT {_COLUMNAS_LISTA} FROM usuario "
    if rol:
        return consultar(base + "WHERE rol = %s ORDER BY id DESC", (rol,))
    return consultar(base + "ORDER BY id DESC")


def recientes(limite=6):
    return consultar(
        "SELECT nombre, correo, rol, activo, creado_en "
        "FROM usuario ORDER BY id DESC LIMIT %s",
        (limite,),
    )


def alternar_activo(usuario_id):
    """Activa/desactiva una cuenta. Devuelve las filas afectadas."""
    return ejecutar(
        "UPDATE usuario SET activo = 1 - activo WHERE id = %s", (usuario_id,)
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