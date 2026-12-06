"""Excepciones que escapan: sin atrapar, desde un destructor, desde un finally."""

from __future__ import annotations

from .base import SuriaXRuntimeError


class UncaughtThrowError(SuriaXRuntimeError):
    """Un ``throw`` escapó de todo ``try``/``catch`` y terminó el programa."""
    code = "RT020"


class DestructorThrewError(SuriaXRuntimeError):
    """Un ``__free__`` lanzó: un destructor nunca puede fallar.

    Cubre lo que SEM034 no ve al compilar: un ``__free__`` que llama a una función que lanza.
    """
    code = "RT021"


class FinallyThrewError(SuriaXRuntimeError):
    """Un ``finally`` lanzó mientras ya viajaba otra excepción (la misma regla que RT021)."""
    code = "RT022"
