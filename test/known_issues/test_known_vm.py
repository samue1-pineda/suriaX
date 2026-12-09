"""Fallos conocidos de la VM: el mismo ``.phir`` tiene que dar en la VM lo
mismo que en el intérprete (ver ``known_issues_support``).

Solo entran las entradas cuyo defecto se VE en la salida, el código de
salida o los códigos de error. Las otras (un mensaje que no nombra el
archivo, el verificador de propiedad que no bloquea) necesitan su propia
aserción; una comparación de salidas las daría por arregladas sin estarlo.
Tampoco ``vm_aborta_pasos`` (VM-9): es un bucle sin fin que choca con el
límite de pasos de la VM, y el intérprete no tiene ese límite.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from known_issues_support import generate, vm_matches_interpreter  # noqa: E402

CASOS = [
    ("VM-1", "vm001_fn_valor", "la VM rechaza las funciones como valores (VM001)"),
    ("VM-2", "vm002_opcional", "la VM rechaza 'case v' sobre un T? y '??' (VM002)"),
    ("VM-2", "vm002_enum_generico", "la VM rechaza los enums genéricos (VM002)"),
    ("VM-2", "lib_result_vm", "importar 'result' hace rechazar el programa entero (VM002)"),
    ("VM-3", "vm003_cota", "la VM rechaza lo que despacha una cota en ejecución (VM003)"),
    ("VM-4", "vm004_lambda", "la VM rechaza las lambdas (VM004)"),
    ("VM-4", "vm005_print", "la VM rechaza print(x) de un primitivo (VM005)"),
    ("VM-5", "vm_host_text", "llamadas al host de 'text' que la VM no tiene (RT008)"),
    ("VM-5", "vm_host_tiempo", "llamadas al host de tiempo que la VM no tiene (RT008)"),
    ("VM-6", "nuevo_vm_script", "la VM no ejecuta un programa sin main"),
    ("VM-6", "nuevo_vm_solo_defs", "la VM no ejecuta un programa solo de definiciones"),
    ("VM-7", "vm_cmp", "la VM no conoce __cmp__"),
    ("VM-7", "vm_igualdad", "la VM no compara structs por valor"),
    ("VM-8", "vm_global_destruye", "la VM no destruye las globales"),
    ("VM-9", "vm_aborta_rt", "al abortar por un RT la VM no cierra sus ámbitos"),
    ("VM-11", "vm_mem_take", "leer una celda sacada con mem.take da 0 en la VM"),
    ("VM-13", "vm_prestamo_ramas", "un préstamo cruzado con una transferencia da otros códigos"),
    ("C3-6", "caza3/eval_order_index", "en 'v[i] = f(...)' la VM evalúa el índice antes que el valor"),
    ("VM-24", "typ4_match_no_arm", "un 'match' sin rama que encaje no lanza EXC006 en la VM"),
]

generate(globals(), CASOS, vm_matches_interpreter)
