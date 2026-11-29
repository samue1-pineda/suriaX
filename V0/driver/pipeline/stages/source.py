"""Etapas del fuente: lectura (UTF-8), léxico, volcado de tokens y la
directiva ``#test``."""

from __future__ import annotations

from src.frontend.lexer import source_reader
from src.frontend.lexer.lexer import Lexer
from src.frontend.parser.parser import Parser
from error_handler.lex_error import InvalidUnicodeCharacterError

from ...options import EXIT_COMPILE_ERROR, EXIT_FILE_NOT_FOUND
from ..control import StopCompilation
from ..tooling_bridge import compilerconfig


class SourceStages:
    """Del archivo a la lista de tokens, y la salida corta de ``#test``."""

    __slots__ = ()

    def _read_source(self) -> None:
        # decodificacion UTF-8 -> str
        self.phase.current = "lectura del fuente"
        try:
            with self._timed("source_reader"):
                self.source = source_reader.read_file(self.path)
        except InvalidUnicodeCharacterError as err:
            # Un fuente que no es UTF-8 es un error DEL PROGRAMA (LEX008), no un
            # fallo del compilador: antes salía como traceback crudo.
            self._publish("errores lexicos", [err])
            self.result.lexer_errors = [err]
            raise StopCompilation(EXIT_COMPILE_ERROR, flush_log=True) from None
        except OSError as exc:
            # existe (se comprobó arriba) pero no se puede leer: permisos, es un
            # directorio... Es del entorno, no del compilador.
            self.reporter.warn(f"no se pudo leer el fuente {self.path}: "
                               f"{type(exc).__name__}: {exc}")
            raise StopCompilation(EXIT_FILE_NOT_FOUND) from None

    def _lex(self) -> None:
        # lexer -> list[Token]
        self.phase.current = "lexer"
        with self._timed("lexer"):
            self.lexer = Lexer(self.source, file=self.path)
            self.tokens = self.lexer.tokenize()

    def _dump_tokens(self) -> None:
        # volcado de tokens (independiente de que el resto del pipeline siga)
        if self.options.emit_tokens is None:
            return
        out = compilerconfig.dump_tokens_txt(
            self.tokens, source_path=self.path, config=self.config,
            out_path=self.options.emit_tokens or None,
        )
        self.result.artifacts["tokens"] = out
        self.reporter.info(f"tokens volcados en: {out}")

    def _run_test_directive(self) -> bool:
        """¿El fuente pide ``#test <fase>``? Entonces vuelca esa fase y el
        resto del pipeline no corre. Devuelve si se ejecutó.

        El uso principal de la directiva es depurar; fuera de eso no tiene
        otro propósito.
        """
        self.phase.current = "directiva #test"
        self.parser = Parser(self.tokens)
        return self.parser.run_test_directive(source_path=self.path) is not None

    def _report_lexer_errors(self) -> None:
        # errores lexicos recuperados: PRIMERO, como en el canal del editor
        # (--emit-diagnostics): lexicos, sintaxis, semanticos y notas
        if self.lexer.errors:
            self._publish("errores lexicos", self.lexer.errors)
            self.exit_code = EXIT_COMPILE_ERROR

    def _open_debug_report(self) -> None:
        # --debug implica recolectar todo lo que las fases ya producen (cero
        # computo extra, solo se retiene y se serializa al final).
        if not self.options.debug:
            return
        report = compilerconfig.DebugReport(self.path, self.config)
        report.environment()
        report.dependencies(compilerconfig.check_dependencies())
        report.tokens(self.tokens)
        self.report = report
