.. _ref-gramatica:

Gramática completa
==================

Esta es la gramática entera de suriaX, en la notación de
:ref:`ref-notacion`. Se mantiene en un único archivo,
``docs/source/reference/grammar.ebnf``, escrito a partir del parser
(``compiler/suriax_parse/``) regla por regla. Una prueba
(``test/unit/test_docs_al_dia.py``) comprueba que no use reglas sin definir y
que nombre exactamente las palabras reservadas del lexer.

Primero van las reglas **sintácticas**, de ``program`` hacia abajo: las
declaraciones, las sentencias, las expresiones de menor a mayor precedencia y
los tipos. Después, las **léxicas**, agrupadas por categoría de token. Los
capítulos anteriores explican cada regla; aquí están todas juntas.

Ante cualquier duda sobre si un programa es válido, manda el parser: compilar
un programa mínimo responde antes que esta página.
``python compiler/main.py archivo.srcx --emit-tokens`` muestra los tokens de un
archivo, y ``--emit-ast-json``, el árbol que resulta.

Hay un límite que la gramática no expresa: una construcción no puede anidar
más de **500** niveles (bloques dentro de bloques, expresiones dentro de
expresiones). Pasarlo es ``PAR025``, y el mensaje dice qué anidaba.

.. literalinclude:: ../repo/grammar.ebnf
   :language: ebnf
   :linenos:
