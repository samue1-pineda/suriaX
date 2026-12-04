"""Directivas: #import, #export, #from y #extern cpp."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional
from .base import Declaration


# ============================================================================
# directivas / interoperabilidad
# ============================================================================

@dataclass(slots=True)
class ImportDirective(Declaration):
    lib: str  # puede ser punteado: 'io' | 'io.string' (submodulo de un paquete)
    alias: Optional[str] = None
    # ANOTACIONES de la Semantica (el parser las deja vacias): 'unit' es la
    # unidad calificada que resolvio 'linker_p' ('IO.stdp') y 'binding' el
    # nombre local que quedo en el scope. Viajan al HIR para que ningun
    # consumidor tenga que re-resolver el import (ver hir.proto).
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
    #: banderas que ESTA unidad necesita para compilar/enlazar su C++
    #: (``requires("-lX11")``). Las declara quien trae el C++ porque es quien
    #: sabe de qué depende; el linker las suma a las del proyecto, así que un
    #: consumidor no tiene que averiguar las dependencias de sus librerías.
    requires: List[str] = field(default_factory=list)
