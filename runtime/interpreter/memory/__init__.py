"""Modelo de memoria en runtime: celdas con estado, punteros, move y free."""

from .pointer import Cell, CellState, Pointer

__all__ = ["Cell", "CellState", "Pointer"]
