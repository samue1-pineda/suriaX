# Backend C++

El lector del HIR, la resolución, el lowering a MIR, la verificación de
propiedad y la VM de registros que lo ejecuta (`suriax-hir`). Cómo funciona,
por qué es así y cómo se construye:
[docs/source/internals/vm.md](../docs/source/internals/vm.md).

```bash
cmake -S . -B build -DSURIAX_BUILD_NATIVE=OFF && cmake --build build --target suriax-hir
build/bin/suriax-hir dumps/programa.srcx.phir --run
```
