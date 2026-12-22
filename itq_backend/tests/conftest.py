"""
Configuración de pytest. Las pruebas requieren una base PostgreSQL DEDICADA en
TEST_DATABASE_URL (ver README). Sin esa variable no se recolecta ninguna prueba,
para no importar la app contra la base real definida en .env.
"""
import os

if not os.environ.get("TEST_DATABASE_URL"):
    collect_ignore_glob = ["test_*.py"]

    def pytest_report_header(config):
        return "AVISO: TEST_DATABASE_URL no está definida; no se ejecuta ninguna prueba (ver README)."
else:
    from tests.soporte import *  # noqa: F401,F403  (fixtures)
