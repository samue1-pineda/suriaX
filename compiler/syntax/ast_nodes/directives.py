"""Directivas: #import, #export, #from y #extern cpp."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional
from .base import Declaration


@dataclass(slots=True)
class ImportDirective(Declaration):
    lib: str  # puede ser punteado: 'io' | 'io.string' (submodulo de un paquete)
    alias: Optional[str] = None
    # anotaciones de la semántica: 'unit' es la unidad calificada que resolvió
    # el linker ('IO.stdp') y 'binding' el nombre local; viajan al HIR para que
    # nadie vuelva a resolver el import
    unit: str = ""
    binding: str = ""


@dataclass(slots=True)
class ExportDirective(Declaration):
    alias: str
    package: bool = False
    """``#export package as <alias>``: este archivo es el PADRE de un
    paquete .libsrx (la carpeta entera se expone bajo <alias>, ver
    ``src/linker_p/``). ``False`` = export normal de un solo archivo."""


@dataclass(slots=True)
class FromDirective(Declaration):
    lib: str
    name: str
    alias: Optional[str] = None
    unit: str = ""  # unidad calificada resuelta (ver ImportDirective.unit)


@dataclass(slots=True)
class ExternBlock(Declaration):
    target: str  # hoy solo 'cpp'
    raw: str
    #: banderas que esta unidad necesita para enlazar su C++ (``requires("-lX11")``);
    #: el linker las suma a las del proyecto
    requires: List[str] = field(default_factory=list)
