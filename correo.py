"""Servicio de envío de correos de FRITOS TECH."""

from flask import current_app
from flask_mail import Mail, Message

mail = Mail()


def inicializar_correo(app):
    mail.init_app(app)


def enviar_correo_recuperacion(destinatario, enlace):
    mensaje = Message(
        subject="Recupera tu contraseña · FRITOS TECH",
        recipients=[destinatario],
        body=f"""
Hola,

Recibimos una solicitud para recuperar tu contraseña de FRITOS TECH.

Para crear una nueva contraseña, ingresa al siguiente enlace:

{enlace}

Este enlace estará disponible durante 30 minutos
y solamente podrá utilizarse una vez.

Si no solicitaste este cambio, puedes ignorar este mensaje.

Saludos,
Equipo FRITOS TECH
        """,
    )

    mail.send(mensaje)