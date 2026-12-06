// La VM: un interprete de registros del MIR con la misma semantica que el
// interprete de Python. Los errores viajan por codigo de estado.
#pragma once

#include <iosfwd>

#include <cstdint>
#include <map>
#include <string>
#include <vector>

#include "mir/mir.hpp"

namespace suriax::mir {

// Un valor de la VM, sin etiqueta: el MIR es tipado ('AddI'/'AddF') y cada
// instruccion sabe que mitad mirar.
union Value {
    std::int64_t i;
    double f;
};

// Como termino la ejecucion.
struct RunStatus {
    bool ok = true;
    std::string error;        // que fallo, redactado para un humano
    std::uint32_t line = 0;   // y donde
    std::uint32_t col = 0;
    std::int64_t exit = 0;    // el valor que devolvio la entrada
    // Una excepcion que sigue subiendo. No es '!ok': el llamador puede
    // atraparla, y solo es un fallo si nadie lo hace.
    bool thrown = false;
    std::int64_t thrown_value = 0;
    std::int64_t thrown_tag = -1;

    static RunStatus failure(std::string message, std::uint32_t ln,
                             std::uint32_t col) {
        return RunStatus{false, std::move(message), ln, col, 0};
    }
};

// Limite de pasos ('suriax-hir --pasos N'); cero = sin limite.
inline constexpr std::uint64_t kDefaultStepLimit = 100'000'000;

// Limite de la memoria del programa en bytes ('suriax-hir --memoria-max'):
// los campos de sus objetos y bloques (8 bytes cada uno), los bloques de
// 'byte' (uno por celda) y el texto de las cadenas que crea. No es la del
// proceso. Cero = sin limite (el defecto).
inline constexpr std::uint64_t kSinLimiteDeMemoria = 0;

// La memoria al terminar ('suriax-hir --run --memoria'). Un programa que
// libera todo lo que crea termina con 'vivos == 0'.
struct Memoria {
    std::uint64_t creados = 0;
    std::uint64_t liberados = 0;
    std::uint64_t vivos = 0;
    std::uint64_t maximo = 0;       // el pico de objetos vivos
    // Los bytes del programa (ver 'kSinLimiteDeMemoria'): vivos al terminar y
    // el pico.
    std::uint64_t bytes = 0;
    std::uint64_t bytes_maximo = 0;
    // Los que quedaron vivos, por tipo ("vector.Vector<int>", "bloque de
    // Punto", "objeto").
    std::map<std::string, std::uint64_t> vivos_por_tipo;
    // Las cadenas que el programa crea al ejecutar; las constantes del fuente
    // no cuentan.
    std::uint64_t cadenas_creadas = 0;
    std::uint64_t cadenas_recogidas = 0;
    std::uint64_t cadenas_vivas = 0;
};

// Ejecuta 'program' desde su entrada. No lanza.
//   'traza': si no es nulo, cada llamada y cada retorno ("[call] f (n)" /
//       "[ret ] f"), como '--trace-exec' del interprete.
//   'argumentos': lo que ve 'sistema.argumento(i)'; el 0 es el archivo.
//   'externos': paralelo a 'program.hosts', el simbolo de C++ que cumple cada
//       primitiva ('#extern cpp'); nullptr = la cumple la VM.
using FuncionExterna = void (*)();
RunStatus run(const Program& program,
              std::uint64_t step_limit = kDefaultStepLimit,
              std::ostream* traza = nullptr,
              std::vector<std::string> argumentos = {},
              Memoria* memoria = nullptr,
              const std::vector<FuncionExterna>* externos = nullptr,
              std::uint64_t limite_bytes = kSinLimiteDeMemoria);

}  // namespace suriax::mir
