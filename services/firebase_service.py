
"""Servicio de conexión y verificación de Firebase Admin."""

import os

import firebase_admin
from firebase_admin import auth, credentials
from flask import current_app


def inicializar_firebase():
    """Inicializa Firebase Admin una sola vez."""

    try:
        return firebase_admin.get_app()

    except ValueError:
        ruta_credenciales = os.path.join(
            current_app.instance_path,
            "firebase-service-account.json",
        )

        if not os.path.isfile(ruta_credenciales):
            raise FileNotFoundError(
                "No se encontró el archivo privado de credenciales de Firebase."
            )

        credencial = credentials.Certificate(ruta_credenciales)

        return firebase_admin.initialize_app(credencial)


def verificar_token_firebase(id_token):
    """Verifica un token de Firebase y devuelve sus datos."""

    if not isinstance(id_token, str) or not id_token.strip():
        raise ValueError("El token de Firebase no es válido.")

    inicializar_firebase()

    return auth.verify_id_token(
        id_token.strip(),
        check_revoked=True,
        clock_skew_seconds=5,
    )
