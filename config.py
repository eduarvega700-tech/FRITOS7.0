"""Configuración de FRITOS TECH."""
import os

from pymysql.cursors import DictCursor

EXTENSIONES_IMAGEN = {"jpg", "jpeg", "png", "webp"}


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "cambiar-en-produccion")

    # Datos de conexión a MySQL (variables de entorno o valores por defecto).
    MYSQL = {
        "host": os.environ.get("MYSQL_HOST", "localhost"),
        "port": int(os.environ.get("MYSQL_PORT", "3306")),
        "user": os.environ.get("MYSQL_USER", "root"),
        "password": os.environ.get("MYSQL_PASSWORD", ""),
        "database": os.environ.get("MYSQL_DB", "fritos_tech"),
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": True,
    }

    # PayPal: usar credenciales de Sandbox durante pruebas y Live en producción.
    PAYPAL_CLIENT_ID = os.environ.get("PAYPAL_CLIENT_ID", "")
    PAYPAL_CLIENT_SECRET = os.environ.get("PAYPAL_CLIENT_SECRET", "")
    PAYPAL_MODE = os.environ.get("PAYPAL_MODE", "sandbox").lower()
    PAYPAL_API_BASE = ("https://api-m.paypal.com" if PAYPAL_MODE == "live"
                       else "https://api-m.sandbox.paypal.com")
    PAYPAL_CURRENCY = "USD"  # PayPal REST no incluye COP en su lista de monedas de pago.
    # Pesos colombianos por 1 USD. Debe configurarse con la tasa que decida el negocio.
    PAYPAL_COP_PER_USD = float(os.environ.get("PAYPAL_COP_PER_USD", "0"))

    MAX_CONTENT_LENGTH = 2 * 1024 * 1024  # 2 MB por foto
