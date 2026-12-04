11. Ejemplos
=============

Programas completos, agrupados por lo que enseñan. Todos se ejecutan igual:

.. code-block:: console

   $ python compiler/main.py ejemplo.srcx --run

Y todos sirven para mirar dentro del compilador, que es de lo que va el
proyecto:

.. code-block:: console

   $ python compiler/main.py ejemplo.srcx --emit-tokens
   $ python compiler/main.py ejemplo.srcx --emit-ast-json
   $ python compiler/main.py ejemplo.srcx --dump-symbols-table
   $ python compiler/main.py ejemplo.srcx --hir-pretty

.. toctree::
   :maxdepth: 2

   basics
   control
   types
   hooks
   libraries
