"""Dónde están el esquema del HIR, su lector y el modelo C++ que se genera."""

import os

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
PROTO = os.path.join(REPO, "V0", "src", "HIR", "proto", "hir.proto")
SCHEMA_READER = os.path.join(REPO, "V0", "src", "HIR", "schema.py")
OUTPUT = os.path.join(REPO, "backend", "include", "suriax", "hir", "hir_modelo.hpp")
INFRASTRUCTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "infrastructure.hpp")
