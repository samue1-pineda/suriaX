"""El registro: nombre de cada llamada al host -> su implementación."""

from __future__ import annotations

from typing import Any, Callable, Dict
from .clock import _clock_ns, _now_ms, _sleep_ms
from .commands import _LAST_RUN, _run_command
from .files import _delete, _entry_at, _entry_count, _exists, _file_size, _make_dir, _modified_ms, _read_bytes, _read_file, _rename, _write_bytes, _write_file
from .io import _suriax_write
from .memory import _float_bits, _float_from_bits, _suriax_copy, _suriax_move, _suriax_release, _suriax_reserve, _suriax_take
from .paths import RUTAS
from .process import _argument_at, _argument_count, _exit_now, _write_stderr
from .stdin import _read_all_stdin, _read_line, _stdin_done
from .text import TEXTO, _find, _join, _parse_float_text, _parse_int_text, _slice, _utf8_from_bytes, _utf8_length, _utf8_to_bytes


SISTEMA: Dict[str, Callable[..., Any]] = {
    "__borrar__": _delete,
    "__renombrar__": _rename,
    "__modificado__": _modified_ms,
    "__entrada_terminada__": _stdin_done,
    "__leer_linea__": _read_line,
    "__leer_entrada__": _read_all_stdin,
    "__ejecutar__": _run_command,
    "__salida_ejecutada__": lambda: _LAST_RUN["salida"],
    "__errores_ejecutados__": lambda: _LAST_RUN["errores"],
    "__ahora_ms__": _now_ms,
    "__reloj_ns__": _clock_ns,
    "__dormir_ms__": _sleep_ms,
}


REGISTRY: Dict[str, Callable[..., Any]] = {
    # primitivas base de IO: 'suriax_write' (docs/examples/io.libsrx) y
    # '__write__' (stdlib/io/print.libsrx). Ambas escriben una cadena a stdout;
    # son el mismo servicio del host bajo los dos nombres del ecosistema.
    "suriax_write": _suriax_write,
    "__write__": _suriax_write,
    # primitivas de MEMORIA (stdlib/mem): reserva cruda + copia de bloques, la
    # base sobre la que se construye un vector SIN meter cada hook en el
    # compilador (mismo patrón prototipo+intrínseco que __write__).
    "__reserve__": _suriax_reserve,
    "__copy__": _suriax_copy,
    "__release__": _suriax_release,
    "__take__": _suriax_take,
    "__move__": _suriax_move,
    # llamadas al host de 'stdlib/sistema'
    "__leer_archivo__": _read_file,
    "__escribir_archivo__": _write_file,
    "__existe__": _exists,
    "__crear_carpeta__": _make_dir,
    "__entradas__": _entry_count,
    "__entrada__": _entry_at,
    "__argumentos__": _argument_count,
    "__argumento__": _argument_at,
    "__salir__": _exit_now,
    "__escribir_error__": _write_stderr,
    "__tamano__": _file_size,
    # stdlib/text
    "__trozo__": _slice,
    "__buscar__": _find,
    "__empieza__": lambda s, p: s.startswith(p),
    "__termina__": lambda s, p: s.endswith(p),
    "__unir__": _join,
    "__entero_de__": _parse_int_text,
    "__flotante_de__": _parse_float_text,
    "__bits_de_float__": _float_bits,
    "__float_de_bits__": _float_from_bits,
    "__utf8_largo__": _utf8_length,
    "__utf8_a_bytes__": _utf8_to_bytes,
    "__utf8_de_bytes__": _utf8_from_bytes,
    "__leer_bytes__": _read_bytes,
    "__escribir_bytes__": _write_bytes,
    # stdlib/text: mayúsculas y clases de caracteres
    **TEXTO,
    # stdlib/sistema/rutas
    **RUTAS,
    # stdlib/sistema: entrada, archivos (borrar, renombrar, fecha), comandos, tiempo
    **SISTEMA,
}


def register(name: str, fn: Callable[..., Any]) -> None:
    """Punto de extensión del host (p. ej. tests o un REPL embebido)."""
    REGISTRY[name] = fn


def lookup(name: str) -> Callable[..., Any] | None:
    return REGISTRY.get(name)
