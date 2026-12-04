.. _lib-math:

``math``: aritmética
====================

.. code-block:: srcx
   :class: fragmento

   #import math.basic as basic
   #import math.constants as constants

``math.basic``
--------------

Operaciones sobre ``float``:

``fn add(float a, float b) -> float``, ``sub``, ``mul``, ``div``
   La suma, la resta, el producto y el cociente.

``fn min(float a, float b) -> float``, ``fn max(float a, float b) -> float``
   El menor y el mayor.

``fn abs(float x) -> float``
   El valor absoluto.

``math.constants``
------------------

``const float PI``
   3.141592653589793

``const float E``
   2.718281828459045

.. code-block:: srcx

   #from io #import stdp
   #import math.basic as basic
   #import math.constants as constants

   fn main() -> int {
       var float r = 2.0;
       stdp.println(f"{constants.PI * r * r:.3f} {basic.max(1.5, -3.0)} {basic.abs(-2.5)}");
       // -> 12.566 1.5 2.5
       return 0;
   }

El paquete es pequeño a propósito: un área nueva (enteros, funciones
trigonométricas) entra como otro submódulo de la carpeta.
