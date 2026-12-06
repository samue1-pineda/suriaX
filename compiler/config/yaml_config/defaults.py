"""La configuración por defecto y su archivo generado."""

from __future__ import annotations

import os
from typing import Optional
from .. import dependencies as deps


CONFIG_FNAME = ".suriaX_config.yaml"


def default_config() -> dict:
    """Esquema del formato de compilación con la información que cada fase
    necesita: toolchain, target, salidas (volcados/logs/caché) y búsqueda de
    librerías nativas.
    """
    return {
        "version": 2,
        # target de ejecución, todos desde el mismo HIR:
        #   native  -> HIR -> MIR -> la VM de C++ (suriax-hir)
        #   wasm    -> el target web, artefacto .wasm
        #   interp  -> HIR -> intérprete tree-walk (runtime/interpreter/)
        # '--run compiler|interpreter' manda sobre el yaml; sin la VM
        # construida se interpreta con un aviso.
        "target": "wasm" if deps.IS_WEB else "native",  # native | wasm | interp
        "platform": (
            "win32" if deps.IS_WIN32 else "linux" if deps.IS_LINUX else
            "macos" if deps.IS_MACOS else "unknown"
        ),
        "optimization": "O0",  # O0 | O1 | O2 | O3

        # --- toolchain: lo que hace falta para compilar (solo del compilador)
        "toolchain": {
            "linker": deps.detect_linker(),
            "sysroot": os.environ.get("SURIAX_SYSROOT", ""),

            # --- '#extern cpp' / '#extern c': el compilador de C/C++ del
            # sistema, sin build system. Vacío = detectar.
            "cxx_compiler": deps.detect_cxx(),
            "c_compiler": deps.detect_cc(),
            # rutas de cabeceras para los bloques '#extern' ('-I<ruta>')
            "include_c_paths": [],
            # banderas del usuario para sus bloques ('-lGL', '-lX11', '-pthread')
            "cxx_flags": [],
            "c_flags": [],
        },

        # --- target detallado: triple/arch/artefacto + opciones wASM ---
        "codegen": {
            "triple": deps.detect_target_triple(),
            "arch": deps.machine_arch(),
            "artifact": deps.default_artifact(),   # o | exe | wasm
            "wasm": {
                "enabled": deps.IS_WEB,
                "stack_size": 1048576,
                "export_all": False,
            },
        },

        # --- salidas del compilador (cada tipo en su carpeta) ---
        "output": {
            "dumps_dir": "./dumps",   # volcados: AST .json, tokens .txt
            "build_dir": "./build",   # artefactos del build
        },
        "logging": {
            "dir": "./log",          # <fuente>.log (por archivo) + notes.jsonl / errors.jsonl
            "enabled": True,
        },
        "cache": {
            "dir": "./build/cache",  # caché de build (compiler/config/cache.py)
            "enabled": True,
        },

        # --- intérprete tree-walk (target 'interp'): consume el HIR ---
        # solo tienen efecto al ejecutar en el intérprete
        "interpreter": {
            "entry": "main",         # función de entrada a ejecutar
            "trace_memory": False,   # traza move/free en runtime
            "max_steps": 0,          # 0 = sin límite; guarda contra bucles infinitos
        },

        # --- visualización: qué etapas volcar ---
        "visualization": {
            "stages": [],        # p.ej. ["tokens", "ast", "hir", "mir", "bytecode"]
            "format": "text",    # text | json | dot
        },

        # --- librerías nativas: búsqueda de .libsrx y bindings C++ ---
        # Rutas RELATIVAS A LA RAÍZ DEL PROYECTO (donde vive este yaml).
        # Por defecto solo './lib'; el usuario añade las suyas aquí.
        "libraries": {
            "libsrx_paths": ["./lib"],
            "extern_cpp_include": [],   # headers C++ para '#extern cpp{}'
            "bindings": [],             # módulos pybind11 a enlazar
        },

        # --- extensiones del proyecto (HTIMS) -------------------------------
        # Las declara 'extends.srcx' (manifiesto en la raíz: logic_dir C++ /
        # calls_dir Python) o se escriben a mano aquí:
        #
        #   project: "MiJuego"
        #   extensions:
        #     - path: "plugins/physics.py"
        #
        # 'project' lo declara la extensión ('PROJECT' en su .py); escribirlo
        # aquí solo cuenta si ninguna lo declara. El descubrimiento es de
        # compiler/htims; aquí solo está el esquema.
        "project": "",
        "extensions": [],

        "paths": {
            "input": "",
            "output": "out",
        },
        "flags": {
            "is_web": deps.IS_WEB,
        },
    }


def generate_config(path: Optional[str] = None, *, overwrite: bool = False) -> str:
    """Genera el ``.suriaX_config.yaml`` por defecto y devuelve su ruta.

    No sobreescribe un archivo existente salvo ``overwrite=True``.
    """
    import yaml  # local: pyyaml es opcional

    target = path or os.path.join(os.getcwd(), CONFIG_FNAME)
    if os.path.exists(target) and not overwrite:
        return target

    with open(target, "w", encoding="utf-8") as fh:
        yaml.safe_dump(default_config(), fh, sort_keys=False, allow_unicode=True)
    return target
