"""Canal --emit-stage: el volcado de UNA fase del pipeline."""

from __future__ import annotations

import os
import sys
from error_handler.InternalCompilerError import InternalCompilerError
from error_handler.lex_error import InvalidUnicodeCharacterError
from src.frontend.lexer import source_reader
from src.frontend.lexer.lexer import Lexer
from src.frontend.parser.parser import Parser
from typing import Optional
from ..options import EXIT_FILE_NOT_FOUND, EXIT_INTERNAL_ERROR, EXIT_OK


def emit_stage(path: str, stage: str, *,
               from_stdin: bool = False) -> tuple[int, Optional[str]]:
    """Vuelca UNA fase del pipeline a stdout.

    Es lo mismo que ``#test <fase>`` pero pedido desde fuera, para que un
    visualizador pueda mostrar cualquier etapa de un archivo sin obligar al
    usuario a escribir una directiva en el. Acepta ``--stdin``, asi que tambien
    funciona sobre un buffer sin guardar.

    Devuelve 2 si la fase no existe (con la lista en stderr), 6 si el
    compilador falló (ICE000, con su traza en stderr) y 0 en cualquier otro
    caso: el contenido se lee de stdout, no del exit code.
    """
    from src.linker_p import nueva_compilacion
    nueva_compilacion()     # la caché del linker es de ESTE volcado
    available = Parser.available_stages()
    if stage.lower() not in available:
        return (EXIT_FILE_NOT_FOUND,
                f"fase desconocida: '{stage}'\n"
                f"  disponibles: {', '.join(available)}")

    if not from_stdin and not os.path.isfile(path):
        return EXIT_FILE_NOT_FOUND, f"archivo no encontrado: {path}"

    try:
        if from_stdin:
            source = source_reader.decode(sys.stdin.buffer.read(), file=path)
        else:
            source = source_reader.read_file(path)
        lexer = Lexer(source, file=path)
        parser = Parser(lexer.tokenize())
        parser.fuente = source   # la vista de desugaring cita las lineas
        # Una directiva '#test' en el propio archivo se consume: la fase que se
        # muestra es la que pidio el visualizador, no la que traiga el fuente.
        parser.consume_test_directive()
        parser.run_stage(stage, source_path=path)
        if lexer.errors:
            detalle = "\n".join(
                f"  {err.code}: {err.message}  ({err.loc})" for err in lexer.errors)
            return EXIT_OK, f"\n=== errores lexicos ({len(lexer.errors)}) ===\n{detalle}"
    except InvalidUnicodeCharacterError as err:
        # un fuente que no es UTF-8 es un error del programa (LEX008), no un
        # fallo del compilador
        return EXIT_OK, (f"\n=== errores lexicos (1) ===\n"
                         f"  {err.code}: {err.message}  ({err.loc})")
    except Exception as exc:  # noqa: BLE001 - nunca romper el visor con un traceback
        # Antes esto devolvía EXIT_OK con "no se pudo volcar la fase": un
        # fallo del compilador que salía como éxito y sin decir qué falló.
        # Ahora es un ICE: su mensaje nombra la excepción y el sitio del
        # compilador, y el código de salida dice que algo se rompió.
        ice = InternalCompilerError.desde(exc, phase=f"volcado de la fase '{stage}'",
                                          file=path)
        return EXIT_INTERNAL_ERROR, ice.render()
    return EXIT_OK, None
