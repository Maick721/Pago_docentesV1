"""
app/core/tasks.py
Tareas Celery del core (RF-CORE-06, RNF-15): envío de correo institucional.

Worker:  celery -A app.core.celery worker --loglevel=info
"""
import logging
import smtplib
from email.message import EmailMessage

from app.core.celery import celery_app
from app.core.config import settings

logger = logging.getLogger("itq_conecta.tasks")


@celery_app.task(
    name="core.enviar_correo",
    autoretry_for=(smtplib.SMTPException, OSError),
    retry_backoff=True,
    max_retries=3,
)
def enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str:
    """
    Envía un correo por SMTP. Si SMTP_HOST no está configurado, registra el
    correo en el log y termina sin error ("omitido").
    Errores SMTP/red se reintentan hasta 3 veces con backoff.
    """
    if not settings.SMTP_HOST:
        logger.info("SMTP no configurado; correo omitido para %s: %s", destinatario, asunto)
        return "omitido"

    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM
    msg["To"] = destinatario
    msg["Subject"] = asunto
    msg.set_content(cuerpo)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30) as smtp:
        if settings.SMTP_STARTTLS:
            smtp.starttls()
        if settings.SMTP_USER:
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD or "")
        smtp.send_message(msg)
    logger.info("Correo enviado a %s: %s", destinatario, asunto)
    return "enviado"
