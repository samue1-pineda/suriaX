"""Scanners de directivas (``#``), decoradores (``@``), el bloque ``#extern cpp{}`` y comentarios."""

from __future__ import annotations

from .comments import skip_line_comment, skip_block_comment
from .extern_block import _peek_extern_cpp, _scan_requires, _scan_extern_block
from .directives import scan_directive
from .decorators import scan_decorator
