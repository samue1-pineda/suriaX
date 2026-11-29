# Hooks, dunders y traits

Este documento se reemplazó por la **referencia del lenguaje** del sitio de
documentación, que es ahora la única descripción del lenguaje (y la de la
librería estándar). Su contenido anterior queda en el historial de git.

Lo que estaba aquí está en:

- Qué es un hook, la tabla completa con la firma de cada uno y qué lo dispara: [Modelo de datos, «Métodos especiales: los hooks»](../documentation/source/reference/datamodel.rst).
- `hook fn` y `dunder fn`, los traits (`@trait`, `@impl(Contrato)`) y las cotas: [Declaraciones](../documentation/source/reference/declarations.rst).
- Los prototipos sin cuerpo que implementa el host: [Declaraciones, «Prototipos»](../documentation/source/reference/declarations.rst).
- Hooks propios de un proyecto (HTIMS): [htims/readme.md](../htims/readme.md).

La tabla de hooks de la referencia es el inventario oficial: una prueba
(`test/unit/test_docs_al_dia.py`) exige que nombre cada hook del compilador
(`HOOK_SPECS`, en `V0/src/frontend/semantic/hooks/`) y ninguno más.
