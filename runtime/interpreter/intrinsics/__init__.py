"""Interfaz del host: intrínsecos ``nombre -> callable`` (secc. 3).

Un PROTOTIPO del lenguaje (``fn suriax_write(str s) -> void;``) viaja en el
HIR sin cuerpo; ejecutarlo requiere que el host registre aquí su primitiva.
Es la costura de desacople: el backend C++ liga el mismo símbolo a su
``#extern``, el intérprete lo liga a Python — cero ``#extern`` requerido
para imprimir bajo ``target: interp``.

Registrar un intrínseco nuevo = una entrada en :data:`REGISTRY` (o
:func:`register` en tiempo de embed). Sin tocar evaluator ni loader.
"""

# Este paquete reemplaza al modulo intrinsics.py de un solo archivo:
# cada responsabilidad vive en su propio archivo y aqui se reexporta todo,
# asi que un 'import' de este paquete sigue funcionando igual.

from __future__ import annotations

from .io import _suriax_write
from .memory import _suriax_reserve, _suriax_copy, _suriax_take, _suriax_move, _suriax_release, _float_bits, _float_from_bits
from .casts import _int_cast_of, _float_cast_of, CASTS, ANCHOS, lookup_cast
from .process import _ARGUMENTS, fijar_argumentos, _argument_count, _argument_at, _exit_now, _write_stderr
from .files import _LISTING_CACHE, _read_file, _file_size, _read_bytes, _write_bytes, _write_file, _exists, _make_dir, _listing, _entry_count, _entry_at, _delete, _rename, _modified_ms
from .text import _slice, _find, _join, _parse_int_text, _FLOAT_PATTERN, _parse_float_text, _utf8_length, _utf8_to_bytes, _utf8_from_bytes, _is_alnum, _split_parts, _words_of, _lines_of, _write_parts, _count_occurrences, TEXTO
from .stdin import _STDIN, fijar_entrada, _stdin_stream, _decode, _peek_line, _stdin_done, _read_line, _read_all_stdin
from .commands import _LAST_RUN, _run_command
from .clock import _sleep_ms, _now_ms, _clock_ns
from .paths import _env_var, RUTAS
from .registry import SISTEMA, REGISTRY, register, lookup

__all__ = ["REGISTRY", "CASTS", "ANCHOS", "register", "lookup", "lookup_cast", "fijar_argumentos", "fijar_entrada"]
