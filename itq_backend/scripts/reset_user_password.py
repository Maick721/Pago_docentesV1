"""Set a user's password through hidden local prompts."""
import argparse
import asyncio
import getpass
import warnings

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.middleware.audit_logging import registrar_auditoria
from app.modules.core.models.core import Usuario


def _hidden_input(prompt: str) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt)


def prompt_new_password() -> str:
    password = _hidden_input("Nueva contraseña (mínimo 8 caracteres): ")
    if len(password) < 8:
        raise ValueError("La contraseña debe tener al menos 8 caracteres.")
    confirmation = _hidden_input("Confirma la nueva contraseña: ")
    if password != confirmation:
        raise ValueError("Las contraseñas no coinciden.")
    return password


async def reset_password(username: str, password: str) -> None:
    async with AsyncSessionLocal() as db:
        async with db.begin():
            user = await db.scalar(
                select(Usuario)
                .where(Usuario.nombre_usuario == username)
                .with_for_update()
            )
            if user is None:
                raise ValueError(f"No existe el usuario '{username}'.")
            if user.estado != "activo":
                raise ValueError("La cuenta está inactiva; no se cambió la contraseña.")

            user.contrasena_hash = hash_password(password)
            await db.flush()
            await registrar_auditoria(
                db,
                id_usuario=None,
                modulo="CORE",
                accion="CAMBIAR_PASSWORD_ADMIN",
                tabla_afectada="core.usuarios",
                id_registro=user.id_usuario,
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Restablece la contraseña de una cuenta activa sin mostrarla."
    )
    parser.add_argument(
        "--username",
        required=True,
        help="Nombre de usuario existente; no incluyas la contraseña aquí.",
    )
    args = parser.parse_args()
    password = prompt_new_password()
    asyncio.run(reset_password(args.username, password))
    print("Contraseña actualizada. No se muestra ni se guarda en texto plano.")


if __name__ == "__main__":
    main()
