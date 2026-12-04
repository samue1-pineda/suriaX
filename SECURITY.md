# Security policy

suriaX is pre-alpha software maintained by a single person. Only the latest
commit on `main` receives fixes; there are no supported releases yet.

## Reporting a vulnerability

Please **do not** open a public issue for a security problem. Use GitHub's
private reporting instead: the **Security** tab of the repository →
**Report a vulnerability**. Include the suriaX version (`version.py`), the
engine (interpreter, VM or web target), the operating system and the
smallest program that shows the problem.

You will get an answer as soon as the maintainer can look at it. A confirmed
problem is fixed on `main` and listed in the [CHANGELOG](CHANGELOG.md).

## What counts

- The compiler, the interpreter or the VM executing something a program did
  not ask for, or reading or writing outside what the program was allowed to
  touch.
- The playground (`tools/playground/`) running code outside its sandbox, or
  serving files outside `static/`.
- A crash of the VM on a `.phir` file that the compiler produced.

Known memory-safety limits of the language are not vulnerabilities: they are
listed in [c_errorstfix.md](c_errorstfix.md).

---

## Política de seguridad (resumen en español)

No abras un issue público para un problema de seguridad: usa el reporte
privado de GitHub (pestaña **Security** → **Report a vulnerability**) con la
versión, el motor, el sistema operativo y el programa mínimo que lo muestra.
Solo `main` recibe arreglos.
