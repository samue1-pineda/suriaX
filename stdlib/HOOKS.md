# Hooks, dunders y traits

Los hooks se describen en la **referencia del lenguaje** del sitio de
documentación, la única descripción del lenguaje y de la librería estándar:

- Qué es un hook, la tabla completa con la firma de cada uno y qué lo dispara: [Modelo de datos, «Métodos especiales: los hooks»](../docs/source/reference/datamodel.rst).
- `hook fn` y `dunder fn`, los traits (`@trait`, `@impl(Contrato)`) y las cotas: [Declaraciones](../docs/source/reference/declarations.rst).
- Los prototipos sin cuerpo que implementa el host: [Declaraciones, «Prototipos»](../docs/source/reference/declarations.rst).
- Hooks propios de un proyecto (HTIMS): [docs/source/internals/linker.md](../docs/source/internals/linker.md#htims-extensiones-del-proyecto).

La tabla de hooks de la referencia es el inventario oficial: una prueba
(`test/unit/test_docs_al_dia.py`) exige que nombre cada hook del compilador
(`HOOK_SPECS`, en `compiler/sema/hooks/`) y ninguno más.
