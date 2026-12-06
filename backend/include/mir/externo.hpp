// '#extern cpp' en la VM: construir el C++ del programa, cargarlo y llamar
// sus funciones 'extern "C"' con el mismo contrato que el interprete
// ('runtime/extern_cpp/').
#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "hir/view.hpp"
#include "mir/mir.hpp"
#include "mir/vm.hpp"

namespace suriax::mir {

// Una biblioteca compartida cargada. Se descarga al destruirse.
class Externo {
public:
    // Un simbolo de C, como 'void (*)()' (convertible a cualquier otro
    // puntero a funcion sin perder nada).
    using Funcion = void (*)();

    Externo() = default;
    ~Externo();
    Externo(const Externo&) = delete;
    Externo& operator=(const Externo&) = delete;

    // Carga 'ruta'. false, con el porque en 'error', si no se pudo (p. ej.
    // una biblioteca de 32 bits).
    bool cargar(const std::string& ruta, std::string& error);
    // El simbolo exportado con ese nombre, o nullptr.
    Funcion simbolo(const std::string& nombre) const;

private:
    void* manejador_ = nullptr;
};

// Lo que paso al construir. Nunca lanza.
struct ReporteExterno {
    bool hubo_bloques = false;
    std::string biblioteca;   // la construida (o la de la cache)
    std::string error;        // por que no hay biblioteca
};

// Construye la biblioteca de los '#extern cpp' de 'image' en 'carpeta'.
// 'prototipos' son los nombres que el programa declara sin cuerpo: con un
// toolchain de ABI de MSVC son los que se exportan (ver 'definidos_coff').
ReporteExterno construir_externo(const hir::Image& image, const std::string& carpeta,
                                 const std::vector<std::string>& prototipos);

// Liga cada primitiva del programa ('Program::hosts') a su simbolo de C++,
// si 'externo' lo exporta y su firma cruza la frontera. El resultado es
// paralelo a 'hosts' (nullptr = no ligada: la cumple la VM, o nadie).
std::vector<Externo::Funcion> ligar_externo(
    const Program& program, const Externo& externo,
    std::vector<std::string>& ligados,
    std::vector<std::pair<std::string, std::string>>& omitidos);

// Tope de parametros de una funcion de C++: con 6, una llamada tipada con
// enteros de 64 bits y doubles es correcta en System V, AArch64 y Windows
// aunque C++ declare 'bool', 'uint32_t' o un puntero.
constexpr std::size_t kMaxParamsExterno = 6;

// Un argumento convertido a la frontera: un entero de 64 bits (tambien un
// bool, un char o un puntero) o un double.
struct Crudo {
    std::int64_t i = 0;
    double f = 0.0;
    bool flotante = false;
};

// Llama a 'f' con 'args' y devuelve lo que devuelva segun 'retorno'.
Value llamar_externo(Externo::Funcion f, Abi retorno, const std::vector<Crudo>& args);

// Los simbolos externos que define un objeto COFF (el '.obj' de Windows),
// como 'definidos_coff' de 'runtime/extern_cpp/'.
std::vector<std::string> definidos_coff(const std::string& contenido);

}  // namespace suriax::mir
