"""Excepciones a fondo: la interacción de ``throw``/``try``/``catch`` con
bucles, ``break``/``continue``, ``return``, anidamiento, re-lanzado y el
desenrollado a través de muchos marcos. Un ``throw`` que escapa de todo
``catch`` aborta con código 70.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import assert_output, run_program, run_source  # noqa: E402

W = "fn __write__(str s) -> void;\n"


def _run(body: str, expected: str, extra: str = "") -> None:
    assert_output(W + extra + "\nfn main() -> int {\n" + body + "\n};\n", expected)


# --------------------------------------------------------------------------- #
# captura básica y propagación
# --------------------------------------------------------------------------- #

def test_captura_en_el_mismo_bloque():
    _run("""
    try {
        throw 7;
        __write__("inalcanzable\\n");
    } catch (int e) {
        __write__(f"cap {e}\\n");
    };
    return 0;""", "cap 7\n")


def test_el_catch_se_salta_si_no_hay_throw():
    _run("""
    try { __write__("ok\\n"); } catch (e) { __write__("NO\\n"); };
    return 0;""", "ok\n")


def test_propagacion_desde_una_funcion():
    _run("""
    try { boom(); } catch (int e) { __write__(f"cap {e}\\n"); };
    return 0;""", "cap 42\n",
         extra="fn boom() -> error int { throw 42; };\n")


def test_propagacion_por_dos_niveles():
    _run("""
    try { outer(); } catch (int e) { __write__(f"cap {e}\\n"); };
    return 0;""", "cap 9\n",
         extra="fn inner() -> error int { throw 9; };\n"
               "fn outer() -> error int { return inner(); };\n")


def test_propagacion_a_traves_de_recursion_profunda():
    """El desenrollado atraviesa 50 marcos sin perder el valor."""
    _run("""
    try { deep(50); } catch (int e) { __write__(f"cap {e}\\n"); };
    return 0;""", "cap 0\n",
         extra="fn deep(int n) -> error int {\n"
               "    if (n == 0) { throw 0; };\n"
               "    return deep(n - 1);\n};\n")


def test_se_puede_lanzar_una_cadena():
    _run("""
    try { throw "roto"; } catch (str e) { __write__(f"cap {e}\\n"); };
    return 0;""", "cap roto\n")


# --------------------------------------------------------------------------- #
# anidamiento y re-lanzado
# --------------------------------------------------------------------------- #

def test_el_try_interno_captura_y_el_externo_no_se_entera():
    _run("""
    try {
        try { throw 1; } catch (int e) { __write__(f"in {e}\\n"); };
        __write__("sigue\\n");
    } catch (e) {
        __write__("el externo NO debe capturar\\n");
    };
    return 0;""", "in 1\nsigue\n")


def test_relanzar_desde_el_catch_lo_captura_el_externo():
    _run("""
    try {
        try { throw 1; } catch (e) { __write__("in\\n"); throw 2; };
    } catch (int e) {
        __write__(f"out {e}\\n");
    };
    return 0;""", "in\nout 2\n")


# --------------------------------------------------------------------------- #
# interacción con bucles y con 'return'
# --------------------------------------------------------------------------- #

def test_un_throw_desde_dentro_del_bucle_lo_corta():
    _run("""
    try {
        var int i = 0;
        while (i < 10) {
            if (i == 3) { throw i; };
            __write__(f"{i} ");
            i = i + 1;
        };
    } catch (int e) { __write__(f"| cap {e}\\n"); };
    return 0;""", "0 1 2 | cap 3\n")


def test_try_dentro_del_bucle_captura_cada_vuelta():
    _run("""
    var int i = 0;
    while (i < 3) {
        try { throw i; } catch (int e) { __write__(f"c{e} "); };
        i = i + 1;
    };
    __write__("\\n");
    return 0;""", "c0 c1 c2 \n")


def test_break_dentro_de_un_try_sale_del_bucle():
    _run("""
    var int i = 0;
    while (i < 5) {
        try {
            if (i == 2) { break; };
            __write__(f"{i} ");
        } catch (e) { __write__("NO"); };
        i = i + 1;
    };
    __write__("\\n");
    return 0;""", "0 1 \n")


def test_continue_dentro_de_un_try_salta_la_vuelta():
    _run("""
    var int i = 0;
    while (i < 4) {
        i = i + 1;
        try {
            if (i == 2) { continue; };
            __write__(f"{i} ");
        } catch (e) { __write__("NO"); };
    };
    __write__("\\n");
    return 0;""", "1 3 4 \n")


def test_return_dentro_del_try():
    code, out, _err = run_program(
        W + 'fn main() -> int { try { __write__("t\\n"); return 5; } '
            "catch (e) { return 1; }; return 0; };")
    assert "t\n" in out and code == 5, f"exit={code} out={out!r}"


def test_return_dentro_del_catch():
    code, out, _err = run_program(
        W + 'fn main() -> int { try { throw 3; } '
            'catch (e) { __write__("c\\n"); return 4; }; return 0; };')
    assert "c\n" in out and code == 4, f"exit={code} out={out!r}"


# --------------------------------------------------------------------------- #
# scope del binding y throw no capturado
# --------------------------------------------------------------------------- #

def test_el_binding_del_catch_vive_solo_en_su_bloque():
    _run("""
    try { throw 1; } catch (int e) { __write__(f"{e}\\n"); };
    __write__("fin\\n");
    return 0;""", "1\nfin\n")


def test_usar_el_binding_fuera_del_catch_es_error():
    code, _out, err = run_program(
        W + "fn main() -> int { try { throw 1; } catch (e) { }; "
            '__write__(f"{e}"); return 0; };')
    assert code != 0 and "SEM001" in err, err


def test_throw_no_capturado_aborta_con_codigo_70():
    code, _out, err = run_program(W + "fn main() -> int { throw 99; return 0; };")
    assert code == 70, f"exit={code}"
    assert "99" in err, err


def test_throw_no_capturado_desde_una_funcion_anidada():
    code, _out, _err = run_program(
        W + "fn boom() -> error int { throw 1; };\n"
            "fn main() -> int { boom(); return 0; };")
    assert code == 70, f"exit={code}"


# --------------------------------------------------------------------------- #
# el binding de un 'catch (e)' sin tipo es OPACO
# --------------------------------------------------------------------------- #
# 'throw' acepta cualquier valor, así que el binding de un 'catch' sin tipo es
# un 'error' opaco: se relanza o pasa a otro 'error', y cualquier otro uso es
# AST006 al compilar. Para usar el valor, se atrapa con su tipo.

def _rejected_ast006(body: str, extra: str = "") -> None:
    code, _out, err = run_program(
        W + extra + "fn main() -> int { try { throw 5; } catch (e) { "
        + body + " }; return 0; };")
    assert code != 0 and "AST006" in err, f"exit={code} err={err}"
    assert "catch (e)" in err, err


def test_el_catch_sin_tipo_no_se_liga_a_otro_tipo():
    _rejected_ast006("var int n = e;")


def test_el_catch_sin_tipo_no_opera():
    _rejected_ast006("var int n = e + 1;")


def test_el_catch_sin_tipo_no_se_pasa_como_otro_tipo():
    _rejected_ast006("doble(e);", extra="fn doble(int n) -> void { };\n")


def test_el_catch_sin_tipo_no_se_convierte():
    _rejected_ast006("var int n = cast<int>(e);")


def test_el_catch_sin_tipo_no_se_interpola():
    _rejected_ast006('__write__(f"{e}");')


def test_el_catch_sin_tipo_no_tiene_campos():
    _rejected_ast006("var int n = e.codigo;")


def test_el_catch_sin_tipo_se_relanza():
    _run("""
    try {
        try { throw 5; } catch (e) { __write__("in\\n"); throw e; };
    } catch (int n) { __write__(f"out {n}\\n"); };
    return 0;""", "in\nout 5\n")


def test_un_error_con_estructura_se_maneja_por_sus_campos():
    """El caso real: un tipo de error propio, lanzado desde una función que
    declara ``error T`` y manejado por el llamador."""
    _run("""
    try {
        __write__(f"{dividir(10, 2)}\\n");
        __write__(f"{dividir(1, 0)}\\n");
    } catch (Fallo e) {
        __write__(f"fallo {e.codigo}: {e.msg}\\n");
    };
    return 0;""", "5\nfallo 1: division por cero\n",
         extra="struct { int codigo; str msg; } Fallo;\n"
               "fn dividir(int a, int b) -> error int {\n"
               '    if (b == 0) { throw Fallo{ codigo: 1, msg: "division por cero" }; };\n'
               "    return a / b;\n};\n")


# --------------------------------------------------------------------------- #
# catch TIPADO: filtrar por lo que se lanzó
# --------------------------------------------------------------------------- #
# Con el tipo escrito, cada rama atrapa lo suyo y liga la variable ya tipada;
# lo que ninguna rama entiende sigue propagándose.

DOS = ("struct { int codigo; } Fallo;\n"
       "struct { str recurso; } NoEncontrado;\n")


def test_cada_rama_atrapa_su_tipo():
    _run("""
    try { throw Fallo{ codigo: 7 }; }
    catch (Fallo f)        { __write__(f"fallo {f.codigo}\\n"); }
    catch (NoEncontrado n) { __write__("NO\\n"); };
    return 0;""", "fallo 7\n", extra=DOS)


def test_gana_la_rama_que_encaja_no_la_primera():
    _run("""
    try { throw NoEncontrado{ recurso: "x" }; }
    catch (Fallo f)        { __write__("NO\\n"); }
    catch (NoEncontrado n) { __write__(f"falta {n.recurso}\\n"); };
    return 0;""", "falta x\n", extra=DOS)


def test_el_binding_tipado_se_usa_sin_convertir():
    _run("""
    try { throw 42; } catch (int n) { __write__(f"{n * 2}\\n"); };
    return 0;""", "84\n")


def test_los_primitivos_tambien_filtran():
    _run("""
    try { throw "texto"; }
    catch (int n) { __write__("NO\\n"); }
    catch (str s) { __write__(f"cadena {s}\\n"); };
    return 0;""", "cadena texto\n")


def test_una_rama_sin_tipo_atrapa_lo_que_quede():
    _run("""
    try { throw 1.5; }
    catch (int n) { __write__("NO\\n"); }
    catch (e)     { __write__("otro\\n"); };
    return 0;""", "otro\n")


def test_lo_que_ninguna_rama_entiende_sigue_propagando():
    """Es la mitad que hace útil el filtro: un ``catch`` que no sabe manejar
    el fallo no se lo queda."""
    _run("""
    try {
        try { throw NoEncontrado{ recurso: "cfg" }; }
        catch (Fallo f) { __write__("NO\\n"); };
    } catch (NoEncontrado n) {
        __write__(f"propago {n.recurso}\\n");
    };
    return 0;""", "propago cfg\n", extra=DOS)


def test_un_throw_que_nadie_atrapa_sigue_abortando():
    code, _out, _err = run_program(
        W + "struct { int c; } A;\nstruct { int c; } B;\n"
            "fn main() -> int { try { throw B{ c: 1 }; } "
            "catch (A a) { }; return 0; };")
    assert code == 70, f"exit={code}"


def test_un_enum_suma_tambien_se_filtra():
    _run("""
    try { throw Estado.Roto(3); }
    catch (Estado e) { __write__("es un Estado\\n"); }
    catch (e)        { __write__("NO\\n"); };
    return 0;""", "es un Estado\n",
         extra="enum Estado { Ok, Roto(int) };\n")


# --------------------------------------------------------------------------- #
# un 'match' sin rama que encaje lanza EXC006 (F10a)
# --------------------------------------------------------------------------- #

# Solo el intérprete lo lanza todavía (la VM: VM-24; el target web: WEB-14).

def _interpreted(source: str) -> tuple[int, str, str]:
    return run_source(source, args=["--run", "interpreter"])


def test_un_match_sin_rama_que_encaje_lanza_exc006():
    code, out, err = _interpreted(
        "#import excepciones as exc\n" + W +
        "enum E { A, B, C };\n"
        "fn main() -> int {\n"
        "    var E n = E.C;\n"
        "    try {\n"
        '        match (n) { case E.A { __write__("a\\n"); } case E.B { __write__("b\\n"); } }\n'
        '        __write__("NO\\n");\n'
        '    } catch (exc.MatchFailure e) { __write__(f"{e.mensaje}\\n"); };\n'
        "    return 0;\n};\n")
    assert code == 0, f"exit={code} err={err}"
    assert "ninguna rama del 'match' encaja con el valor\n" in out, out
    assert "NO" not in out, out


def test_un_match_sin_rama_sin_atrapar_termina_con_70():
    code, _out, err = _interpreted(
        W + "enum E { A, B, C };\n"
            "fn main() -> int { var E e = E.C; "
            "match (e) { case E.A { } case E.B { } } return 0; };")
    assert code == 70 and "EXC006" in err, f"exit={code} err={err}"


def test_un_opcional_sin_case_null_lanza_exc006():
    code, _out, err = _interpreted(
        W + "fn main() -> int { var int? o = null; "
            "match (o) { case 3 { } } return 0; };")
    assert code == 70 and "EXC006" in err, f"exit={code} err={err}"


# --------------------------------------------------------------------------- #
# un destructor nunca lanza
# --------------------------------------------------------------------------- #

def test_un_throw_escrito_en_un_free_es_sem034():
    """La parte que se ve al compilar. La indirecta (el __free__ llama a
    algo que lanza) es RT021: ver excepciones/12_un_destructor_no_lanza."""
    code, _out, err = run_program(
        W + "struct { int v; } R;\n"
            "hook fn __free__(R ptr r) -> void { throw r.v; }\n"
            "fn main() -> int { var R r = R{ v: 1 }; return 0; };")
    assert code != 0 and "SEM034" in err, err
