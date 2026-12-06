"""Loader del intérprete: lee y valida los ``.phir`` de un programa y los liga en una :class:`Image`."""

from __future__ import annotations

from .module import SUPPORTED_SCHEMA_VERSIONS, HIRLoadError, load_module
from .unit import index_hooks, Unit
from .image import Image, _type_params_of, load_image
from .summary import summarize

__all__ = ["SUPPORTED_SCHEMA_VERSIONS", "HIRLoadError", "load_module", "index_hooks", "format_type", "summarize", "Unit", "Image", "load_image"]
