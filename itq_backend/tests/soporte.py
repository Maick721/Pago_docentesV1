"""
Soporte de pruebas (fixtures y helpers); lo carga tests/conftest.py. Usan una base PostgreSQL DEDICADA indicada en TEST_DATABASE_URL
(nunca la base real). Antes de cada test se recrean los esquemas con
scripts/create_schemas.sql y las migraciones, así cada test parte de un estado limpio y conocido.
"""
import os
from pathlib import Path
from urllib.parse import urlparse

import pytest

TEST_DATABASE_URL = os.environ["TEST_DATABASE_URL"]  # conftest.py solo importa este módulo si existe
_db_name = urlparse(TEST_DATABASE_URL).path.lstrip("/")
if "test" not in _db_name.lower():
    raise pytest.UsageError(
        f"TEST_DATABASE_URL apunta a '{_db_name}'; el nombre de la base debe contener 'test'."
    )

# Deben fijarse ANTES de importar la app: las variables de entorno tienen
# prioridad sobre .env en pydantic-settings, así nunca se usa la base real.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["SECRET_KEY"] = "clave-solo-para-pruebas"

import asyncpg  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.database import AsyncSessionLocal, engine  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.core.models.core import Rol, Usuario, UsuarioRol  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
# Base inicial + migraciones versionadas en orden numérico (igual que en producción).
SCHEMA_SQL = [
    p.read_text(encoding="utf-8")
    for p in [SCRIPTS / "create_schemas.sql", *sorted((SCRIPTS / "migrations").glob("0*.sql"))]
]
PASSWORD = "Secreta123"


def _asyncpg_dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


@pytest.fixture(autouse=True)
async def base_limpia():
    conn = await asyncpg.connect(_asyncpg_dsn(TEST_DATABASE_URL))
    try:
        await conn.execute(
            "DROP SCHEMA IF EXISTS pagos_docentes CASCADE;"
            "DROP SCHEMA IF EXISTS graduacion CASCADE;"
            "DROP SCHEMA IF EXISTS docs CASCADE;"
            "DROP SCHEMA IF EXISTS core CASCADE;"
        )
        for sql in SCHEMA_SQL:
            await conn.execute(sql)
    finally:
        await conn.close()
    yield
    # El pool del engine queda ligado al event loop del test; se libera aquí.
    await engine.dispose()


@pytest.fixture
async def db():
    # expire_on_commit=False: los objetos de los fixtures siguen legibles tras commit.
    async with AsyncSessionLocal(expire_on_commit=False) as session:
        yield session


@pytest.fixture
async def client():
    transport = ASGITransport(app=app, client=("10.0.0.7", 50000))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def crear_usuario(db):
    """Crea un usuario con los roles indicados (por nombre) directamente en la BD."""

    async def _crear(nombre: str, roles: tuple[str, ...] = (), estado: str = "activo") -> Usuario:
        usuario = Usuario(
            nombre_usuario=nombre,
            correo_institucional=f"{nombre}@itq.edu.ec",
            contrasena_hash=hash_password(PASSWORD),
            estado=estado,
        )
        db.add(usuario)
        await db.flush()
        for nombre_rol in roles:
            rol = (await db.execute(select(Rol).where(Rol.nombre == nombre_rol))).scalar_one()
            db.add(UsuarioRol(id_usuario=usuario.id_usuario, id_rol=rol.id_rol))
        await db.commit()
        return usuario

    return _crear


def auth(usuario: Usuario) -> dict[str, str]:
    token = create_access_token(subject=usuario.id_usuario)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def admin(crear_usuario):
    return await crear_usuario("admin_test", ("administrador",))


@pytest.fixture
async def consultor(crear_usuario):
    return await crear_usuario("consultor_test", ("consultor",))


@pytest.fixture
async def sin_roles(crear_usuario):
    return await crear_usuario("sin_roles_test")


async def filas_auditoria(db, **filtros) -> list[dict]:
    """Filas de core.auditoria (como dicts), filtradas por igualdad de columnas."""
    from app.modules.core.models.core import Auditoria

    query = (
        select(Auditoria)
        .order_by(Auditoria.id_auditoria)
        .execution_options(populate_existing=True)
    )
    for col, val in filtros.items():
        query = query.where(getattr(Auditoria, col) == val)
    rows = (await db.execute(query)).scalars().all()
    return [
        {c: getattr(r, c) for c in ("id_usuario", "modulo", "accion", "tabla_afectada",
                                    "id_registro", "direccion_ip", "fecha_hora")}
        for r in rows
    ]
