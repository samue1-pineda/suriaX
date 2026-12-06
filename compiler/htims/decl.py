"""Los decoradores que el usuario escribe en ``calls_dir`` (``@signature``, ``@signature_extends``).

Solo anotan la función con un :class:`HookSpec` y la devuelven intacta: el
compilador no los ejecuta, lee el archivo con ``ast.parse``. Existen para
que el archivo de declaraciones sea Python importable y comprobable.
"""

from __future__ import annotations

from typing import Any, Callable, Sequence

#: atributo donde queda el metadato en la función decorada.
ATTRIBUTE = "__suriax_hook__"


class HookSpec:
    """Metadato de una firma adjunto a la función; espejo en runtime de
    ``declarations.HookDecl``."""

    __slots__ = ("name", "owner", "params", "returns", "logic", "cxx", "fn")

    def __init__(self, name: str, owner: str, params: Sequence[str],
                 returns: str, logic: str, cxx: bool,
                 fn: Callable[..., Any]):
        self.name = name
        self.owner = owner
        self.params = tuple(params)
        self.returns = returns
        self.logic = logic
        #: ¿su implementación vive en ``logic_dir`` (C++)? Nunca por defecto.
        self.cxx = cxx
        self.fn = fn

    def __repr__(self) -> str:
        destino = " (cxx)" if self.cxx else ""
        return f"<HookSpec {self.owner}.{self.name} -> {self.returns}{destino}>"


def signature(name: str, *, owner: str, returns: str,
              params: Sequence[str] = ()
              ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Declara ``name`` como hook del tipo ``owner``, resuelto en el lenguaje.

    ``params``/``returns`` van en tipos de suriaX (``"Body ptr mutable"``).
    No acepta ``logic`` (``EXT028``): para C++, :func:`signature_extends`.
    """
    def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
        setattr(fn, ATTRIBUTE,
                HookSpec(name, owner, params, returns, "", False, fn))
        return fn
    return decorate


def signature_extends(name: str, *, owner: str, returns: str,
                      params: Sequence[str] = (), cxx: bool = False,
                      logic: str = ""
                      ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Declara un hook cuya implementación vive en ``logic_dir`` (C++).

    Exige ``cxx=True`` y ``logic`` (el símbolo nativo); sin ellos el
    escaneo da ``EXT029``.
    """
    def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
        setattr(fn, ATTRIBUTE,
                HookSpec(name, owner, params, returns, logic, cxx, fn))
        return fn
    return decorate


def hook(name: str, *, owner: str, returns: str,
         params: Sequence[str] = (), logic: str = ""
         ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Obsoleto: alias de :func:`signature` (el escaneo le aplica sus mismas
    reglas, incluido ``EXT028`` con ``logic``)."""
    def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
        setattr(fn, ATTRIBUTE,
                HookSpec(name, owner, params, returns, logic, bool(logic), fn))
        return fn
    return decorate


__all__ = ["ATTRIBUTE", "HookSpec", "signature", "signature_extends", "hook"]
