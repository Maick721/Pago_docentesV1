"""Notificaciones (RF-CORE-06) y correo institucional (RNF-15)."""
import smtplib

import pytest

from app.core import tasks
from app.core.config import settings
from tests.soporte import auth, filas_auditoria


@pytest.fixture
def cola(monkeypatch):
    """Captura las tareas encoladas en lugar de hablar con el broker."""
    enviados = []
    monkeypatch.setattr(tasks.enviar_correo, "apply_async", lambda args, **kw: enviados.append(args))
    return enviados


async def test_crear_listar_y_marcar_leida(client, db, admin, consultor, cola):
    r = await client.post(
        "/api/v1/core/notificaciones",
        json={"id_destinatario": consultor.id_usuario, "tipo": "aviso", "mensaje": "Hola"},
        headers=auth(admin),
    )
    assert r.status_code == 201, r.text
    notif = r.json()
    assert notif["leida"] is False
    assert cola == []  # enviar_correo=false

    mias = (await client.get("/api/v1/core/notificaciones/mias", headers=auth(consultor))).json()
    assert [n["id_notificacion"] for n in mias] == [notif["id_notificacion"]]
    assert (await client.get("/api/v1/core/notificaciones/mias", headers=auth(admin))).json() == []

    url = f"/api/v1/core/notificaciones/{notif['id_notificacion']}/leida"
    assert (await client.put(url, headers=auth(admin))).status_code == 403
    r = await client.put(url, headers=auth(consultor))
    assert r.status_code == 200 and r.json()["leida"] is True

    acciones = [f["accion"] for f in await filas_auditoria(db, tabla_afectada="core.notificaciones")]
    assert acciones == ["CREAR", "MARCAR_LEIDA"]


async def test_enviar_correo_encola_tarea(client, admin, consultor, cola):
    r = await client.post(
        "/api/v1/core/notificaciones",
        json={"id_destinatario": consultor.id_usuario, "tipo": "aviso", "mensaje": "Hola", "enviar_correo": True},
        headers=auth(admin),
    )
    assert r.status_code == 201
    assert cola == [["consultor_test@itq.edu.ec", "ITQ Conecta: aviso", "Hola"]]


async def test_fallo_del_broker_no_pierde_la_notificacion(client, admin, consultor, monkeypatch):
    def caido(*a, **kw):
        raise ConnectionError("broker caído")
    monkeypatch.setattr(tasks.enviar_correo, "apply_async", caido)
    r = await client.post(
        "/api/v1/core/notificaciones",
        json={"id_destinatario": consultor.id_usuario, "tipo": "aviso", "mensaje": "x", "enviar_correo": True},
        headers=auth(admin),
    )
    assert r.status_code == 201


async def test_destinatario_inexistente_da_404(client, admin, cola):
    r = await client.post(
        "/api/v1/core/notificaciones",
        json={"id_destinatario": 9999, "tipo": "aviso", "mensaje": "x"},
        headers=auth(admin),
    )
    assert r.status_code == 404


def test_tarea_sin_smtp_registra_y_no_falla(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    assert tasks.enviar_correo.run("a@itq.edu.ec", "Asunto", "Cuerpo") == "omitido"


def test_tarea_con_smtp_envia(monkeypatch):
    enviados = []

    class SMTPFalso:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("smtp.itq.test", 2525)
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def starttls(self):
            enviados.append("tls")
        def login(self, u, p):
            enviados.append(("login", u))
        def send_message(self, msg):
            enviados.append((msg["To"], msg["Subject"]))

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.itq.test")
    monkeypatch.setattr(settings, "SMTP_PORT", 2525)
    monkeypatch.setattr(settings, "SMTP_USER", "bot")
    monkeypatch.setattr(smtplib, "SMTP", SMTPFalso)
    assert tasks.enviar_correo.run("a@itq.edu.ec", "Asunto", "Cuerpo") == "enviado"
    assert enviados == ["tls", ("login", "bot"), ("a@itq.edu.ec", "Asunto")]


def test_worker_registra_la_tarea():
    from app.core.celery import celery_app

    celery_app.loader.import_default_modules()
    assert "core.enviar_correo" in celery_app.tasks
