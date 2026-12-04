"""Una prueba por cada ``.srcx`` de ``test/regression/`` y por cada motor de su ``RUN``."""

import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import lit  # noqa: E402
from helpers import known_issue  # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))


def _generate():
    files = sorted(glob.glob(os.path.join(_HERE, "**", "*.srcx"), recursive=True))
    assert files, f"no hay pruebas .srcx en {_HERE}"
    for path in files:
        spec = lit.parse(path)
        rel = os.path.relpath(path, _HERE).replace(os.sep, "/")
        engines = ["compile"] if (spec.errors or spec.warnings) else spec.engines
        for engine in engines:
            name = "test_" + re.sub(r"\W", "_", rel[:-5]) + ("" if engine == "compile" else f"__{engine}")

            def prueba(spec=spec, engine=engine):
                lit.run(spec, engine)
            prueba.__name__ = name
            prueba.__doc__ = rel
            issue = spec.xfail.get(engine, spec.xfail.get("*"))
            if issue:
                prueba = known_issue(issue, rel)(prueba)
            globals()[name] = prueba


_generate()
