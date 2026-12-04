"""--check: qué tiene y qué le falta a este entorno."""

from __future__ import annotations

from capas import aplicacion, config


def comprobar() -> int:
    """``--check``: dice qué tiene y qué le falta a este entorno, y sale.

    Es la misma pregunta que ``GET /api/health``, sin levantar el servidor:
    para quien acaba de clonar el repositorio y quiere saber si puede usarlo.
    Sale con 0 solo si está todo.
    """
    salud = aplicacion.health()
    nombres = {"compiler": "compilador", "web": "target web"}
    for clave, datos in salud["providers"].items():
        linea = f"{nombres.get(clave, clave):<11} {datos['status']}"
        if datos["detail"]:
            linea += f"  ({datos['detail']})"
        print(linea)
    print(f"escucharía en http://{config.HOST}:{config.PUERTO}")
    return 0 if salud["status"] == "ok" else 1
