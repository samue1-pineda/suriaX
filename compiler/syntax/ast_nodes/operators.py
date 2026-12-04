"""Operadores: unarios, '&', binarios y la asignación."""

from __future__ import annotations

from dataclasses import dataclass
from compiler.syntax.types_ast import Type
from typing import Optional
from .base import Expression


@dataclass(slots=True)
class UnaryOp(Expression):
    operator: str  # 'not' | '-'  ('&' tiene nodo propio: AddrOf)
    operand: Expression
    restype: Optional[Type] = None


@dataclass(slots=True)
class AddrOf(Expression):
    """``&expr`` -- direccion de un lvalue.

    Nodo propio en vez de un ``UnaryOp`` con operador string: los
    consumidores del HIR (LLVM, interprete) despachan por CLASE de nodo, y
    las reglas de punteros (lvalue obligatorio, mutabilidad heredada del
    binding) son semantica de este nodo, no de un operador generico.
    """
    operand: Expression
    restype: Optional[Type] = None
    mut: Optional[bool] = None
    """Mutabilidad del puntero resultante, resuelta por la Semantica:
    ``&x`` sobre un binding ``var`` -> ``True`` (``ptr mutable T``); sobre
    un ``const`` -> ``False`` (``ptr T``). ``None`` hasta esa fase."""


@dataclass(slots=True)
class BinaryOp(Expression):
    operator: str
    left: Expression
    right: Expression
    restype: Optional[Type] = None


@dataclass(slots=True)
class Assignment(Expression):
    """``target = value``. ``target`` debe ser un lvalue (Identifier /
    MemberAccess / Index); ``expressions/led.py`` lo valida al construirse."""
    target: Expression
    value: Expression
    restype: Optional[Type] = None
    drops_old: bool = False
    """El destino posee recursos: su valor viejo se destruye (por su tipo
    concreto) al recibir el nuevo. Lo decide la Semántica."""
    azucar: str = ""
    """De qué AZÚCAR salió este nodo (``"'+=': ..."``, ``"with: ..."``), o
    ``""`` si se escribió tal cual. No viaja al HIR: lo lee la vista
    ``--emit-stage desugar``."""
