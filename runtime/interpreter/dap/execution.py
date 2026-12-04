"""Compilar y ejecutar el programa en su hilo, y avisar al editor cuando se detiene."""

from __future__ import annotations

import sys
from .. import depurador as nucleo
from .channel import _EditorOutput, _Shutdown, _THREAD_ID
from .narrator import _Narrator


class ExecutionMixin:
    __slots__ = ()

    # ------------------------------------------------------------------ #
    # el programa (su propio hilo)
    # ------------------------------------------------------------------ #
    def _run_program(self) -> None:
        codigo = 1
        previas = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = _EditorOutput(self, "stdout"), _EditorOutput(self, "stderr")
        try:
            codigo = self._compile_and_execute()
        except _Shutdown:
            codigo = 0
        except Exception as exc:  # noqa: BLE001 - fallo del compilador: se dice
            self.evento("output", {"category": "stderr", "output":
                                   f"error interno — {type(exc).__name__}: {exc}\n"})
            codigo = 6
        finally:
            sys.stdout, sys.stderr = previas
            self._dep = None
            self.evento("exited", {"exitCode": codigo})
            self.evento("terminated")
            self._fin.set()

    def _compile_and_execute(self) -> int:
        from compiler.driver import CompileOptions, compile_source, execute

        programa = self._lanzamiento["program"]
        pedido = self._banderas
        resultado = compile_source(
            programa,
            CompileOptions(run="interpreter", **pedido["compilar"]),
            reporter=_Narrator(self))
        if not resultado.should_run:
            return resultado.status or 1
        self._dep = nucleo.Depurador(
            self._on_stop,
            parar_al_entrar=bool(self._lanzamiento.get("stopOnEntry")))
        self._dep.para_en_errores(self._errores)
        for ruta, lineas in self._puntos.items():
            self._dep.pon_puntos(ruta, lineas)
        argumentos = [programa, *map(str, self._lanzamiento.get("args") or [])]
        # la entrada estándar de este proceso es el canal del protocolo: si el
        # programa la leyera ('sistema.entrada') se comería los mensajes del
        # editor. Lee una entrada vacía.
        import io
        from .. import intrinsics
        intrinsics.fijar_entrada(io.BytesIO(b""))
        try:
            return execute(resultado, depurador=self._dep, argumentos=argumentos,
                           **pedido["ejecutar"])
        finally:
            intrinsics.fijar_entrada(None)

    def _on_stop(self, dep: nucleo.Depurador, motivo: str) -> None:
        if self._terminar:
            raise _Shutdown()
        self._marcos = dep.marcos()
        self._refs.clear()
        self._seguir.clear()
        cuerpo = {"reason": motivo, "threadId": _THREAD_ID, "allThreadsStopped": True}
        if dep.error is not None:
            cuerpo["description"] = f"Error: {dep.error[0]}"
            cuerpo["text"] = dep.error[1]
        self.evento("stopped", cuerpo)
        self._seguir.wait()
        self._marcos = []
        self._refs.clear()
        if self._terminar:
            raise _Shutdown()
