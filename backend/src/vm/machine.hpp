// La clase Machine: ejecuta el MIR.
#pragma once

#include "suriax/mir/vm.hpp"
#include "suriax/mir/externo.hpp"
#include "suriax/mir/rutas.hpp"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <filesystem>
#include <fstream>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <iomanip>
#include <sstream>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>
#include "heap.hpp"

namespace suriax::mir::vm {

class Machine {
public:
    Machine(const Program& program, std::uint64_t limite, std::ostream* traza,
            std::vector<std::string> argumentos,
            const std::vector<FuncionExterna>* externos = nullptr,
            std::uint64_t limite_bytes = kSinLimiteDeMemoria)
        : program_(program), limite_(limite), limite_bytes_(limite_bytes),
          traza_(traza), argumentos_(std::move(argumentos)), externos_(externos) {
        globales_.assign(program.globals.size(), Value{0});
        for (const std::string& texto : program.strings) {
            textos_.push_back(texto);
            muerta_.push_back(0);
            indice_de_texto_.emplace(textos_.back(),
                                     static_cast<std::int64_t>(textos_.size() - 1));
        }
        constantes_ = textos_.size();
    }

    RunStatus call(std::size_t indice, const std::vector<Value>& args,
                   Value& salida);

private:
    RunStatus execute(const Function& fn, Frame& frame, Value& salida);

    RunStatus execute_inst(const Inst& inst, Frame& frame);

    static std::string slot_name(const Frame& frame, std::uint32_t slot) {
        if (frame.fn == nullptr || slot >= frame.fn->slot_names.size()) {
            return "slot" + std::to_string(slot);
        }
        return frame.fn->slot_names[slot];
    }

    // RT001 (movido) o RT003 (liberado), con el mensaje de 'Cell.read'.
    static RunStatus invalid_use(const Frame& frame, const Inst& inst,
                                  const char* verbo) {
        const std::string nombre = slot_name(frame, inst.slot);
        if (frame.estado[inst.slot] == 1) {
            return RunStatus::failure("RT001: '" + nombre + "' " + verbo +
                                          " despues de 'move' (detectado en "
                                          "runtime)",
                                      inst.line, inst.col);
        }
        return RunStatus::failure("RT003: '" + nombre + "' " + verbo +
                                      " despues de 'free'",
                                  inst.line, inst.col);
    }

    const CodePoints& code_points_of(std::int64_t indice, const std::string& texto) {
        const auto it = puntos_.find(indice);
        if (it != puntos_.end()) return it->second;
        CodePoints p;
        p.ascii = std::all_of(texto.begin(), texto.end(), [](char c) {
            return static_cast<unsigned char>(c) < 0x80u;
        });
        if (p.ascii) {
            p.largo = texto.size();
        } else {
            p.puntos = code_points(texto);
            p.largo = p.puntos.size();
        }
        return puntos_.emplace(indice, std::move(p)).first->second;
    }

    // La cadena que nombra un indice, o nullptr si no lo es.
    const std::string* string_of(std::int64_t indice) const {
        if (indice < 0 ||
            static_cast<std::size_t>(indice) >= textos_.size() ||
            muerta_[static_cast<std::size_t>(indice)] != 0) {
            return nullptr;
        }
        return &textos_[static_cast<std::size_t>(indice)];
    }

    // Lanza una excepcion del programa (EXCxxx): el mismo objeto que el
    // interprete ('excepciones.<tipo>{mensaje, linea, columna}'), con la
    // etiqueta de ese tipo; si ningun 'catch' lo nombra, etiqueta -1 y solo
    // lo atrapa un 'catch (e)' sin tipo.
    RunStatus raise_exception(const std::string& tipo, const char* codigo,
                        const std::string& mensaje, std::uint32_t ln,
                        std::uint32_t col);

public:
    // Lo que se escribe de un valor lanzado que nadie atrapo: su texto si es
    // un primitivo (la etiqueta dice de que tipo es), como 'format_value'.
    std::string describe_thrown(std::int64_t valor, std::int64_t tag_of);
    // Si 'handle' es una excepcion del runtime, su descripcion ("EXC001: ...").
    bool describe_exception(std::int64_t handle, std::string& texto) const;

private:
    // Una cadena nueva entra en la tabla; una que ya estaba devuelve su
    // indice (busqueda por hash).
    std::int64_t internal_error(std::string texto);

    // Barrido conservador de cadenas: marca todo valor de los marcos, las
    // globales y los objetos vivos que pueda ser un indice. Las constantes
    // del programa no se recogen.
    void sweep_strings();

public:
    // Las globales duenas de un objeto, cuando 'main' vuelve: su memoria, sin
    // destructor, de la ultima a la primera.
    void release_globals();

    // Al terminar ya no hay marcos: lo que no alcanzan las globales ni los
    // objetos vivos es basura ("vivas al terminar" mide lo que se pierde).
    void final_sweep() {
        if (marcos_.empty()) sweep_strings();
    }

private:

    // Un texto como se escribiria en el fuente: entre 'comilla', con los
    // escapes del lexer ('_cadena_repr' del interprete).
    static void with_escapes(const std::string& texto, char comilla, std::string& out);

    static std::string short_name(const std::string& nombre) {
        const auto punto = nombre.rfind('.');
        return punto == std::string::npos ? nombre : nombre.substr(punto + 1);
    }

    // El especificador '[0][ancho][.precision][tipo]' sobre el 'texto' de
    // 'v', con el algoritmo de '_con_formato' del interprete.
    static std::string formatted(Value v, const Formato& f, std::string texto);

    // 'ToStr' completo (escalares, cadena, caja de 'T?', enum suma, struct);
    // con 'repr' ('{x!r}') una cadena y un char llevan comillas y un enum su
    // tipo. Lo mismo que '_texto' del interprete.
    RunStatus write_value(Value v, std::int64_t imm, const Inst& inst, std::string& out,
                       bool repr = false);

    // 'Punto{x: 1, nombre: "a"}': los campos en el orden declarado.
    RunStatus write_struct(Value v, const Inst& inst, std::string& out);

    // 'hash(x)' de un primitivo: el mismo numero que '_hash' del interprete
    // (de el depende el orden de un diccionario).
    std::int64_t hash_of(Value v, std::int64_t modo) const;

    // Un valor escrito como texto: exactamente lo que da 'format_value' del
    // interprete.
    std::string text_of(Value v, std::int64_t modo) const;

    // '__copy__(dst, src, n)': por valor, celda a celda; si las celdas son
    // objetos, cada una se copia en profundidad.
    RunStatus copy_blocks(const Inst& inst, Frame& frame);

    // Un acceso por indice: el bloque tiene que existir y el indice caer
    // dentro (el mensaje nombra el tamano).
    RunStatus check_cell(const Inst& inst, std::int64_t handle,
                           std::int64_t indice, HeapObject*& obj) {
        obj = object(handle);
        if (obj == nullptr) return not_an_object(inst, handle, "indexar");
        if (indice < 0 || static_cast<std::size_t>(indice) >= obj->cells()) {
            const std::size_t largo = obj->cells();
            return raise_exception("IndiceFueraDeRango", "EXC002",
                             "índice " + std::to_string(indice) +
                                 " fuera de rango [0, " +
                                 std::to_string(largo) + ")",
                             inst.line, inst.col);
        }
        return RunStatus{};
    }

    RunStatus check_field(const Inst& inst, std::int64_t handle, HeapObject*& obj) {
        obj = object(handle);
        if (obj == nullptr) return not_an_object(inst, handle, "leer o escribir un campo de");
        if (inst.imm < 0 ||
            static_cast<std::size_t>(inst.imm) >= obj->campos.size()) {
            return RunStatus::failure(
                "el objeto no tiene el campo " + std::to_string(inst.imm),
                inst.line, inst.col);
        }
        return RunStatus{};
    }

    // --- el monton: objetos con generacion, huecos reutilizables ------- //
    static std::uint32_t index_of(std::int64_t handle) {
        return static_cast<std::uint32_t>(static_cast<std::uint64_t>(handle) &
                                          0xFFFFFFFFu);
    }
    static std::uint32_t generation_of(std::int64_t handle) {
        return static_cast<std::uint32_t>(static_cast<std::uint64_t>(handle) >> 32);
    }

    // El objeto VIVO que nombra 'handle', o nullptr.
    HeapObject* object(std::int64_t handle) {
        if (handle <= 0) return nullptr;
        const std::uint32_t i = index_of(handle);
        if (i >= monton_.size()) return nullptr;
        HeapObject& obj = monton_[i];
        if (!obj.vivo || obj.generacion != generation_of(handle)) return nullptr;
        return &obj;
    }

    // Por que 'handle' no es un objeto: uno ya liberado (RT003) o algo que
    // nunca lo fue.
    RunStatus not_an_object(const Inst& inst, std::int64_t handle, const char* que) {
        if (handle > 0) {
            const std::uint32_t i = index_of(handle);
            if (i < monton_.size() && generation_of(handle) != 0 &&
                generation_of(handle) <= monton_[i].generacion) {
                return RunStatus::failure(std::string("RT003: ") + que +
                                              " un objeto que ya se libero",
                                          inst.line, inst.col);
            }
        }
        return RunStatus::failure(std::string(que) + " algo que no es un objeto",
                                  inst.line, inst.col);
    }

    // La memoria del programa (ver 'kSinLimiteDeMemoria'). Pasarse del limite
    // no corta aqui sino al terminar la instruccion en curso.
    void add_bytes(std::uint64_t n);

    void sub_bytes(std::uint64_t n) {
        memoria_.bytes = n > memoria_.bytes ? 0 : memoria_.bytes - n;
    }

    std::int64_t new_object(std::size_t campos, std::int32_t layout);

    // Los indices de los campos propios de un objeto segun su forma (los
    // objetos, o los punteros que pueden guardar un bloque suyo).
    const std::vector<std::uint32_t>* of_shape(
        const HeapObject& obj,
        std::vector<std::vector<std::uint32_t>> Layout::*lista) const;
    const std::vector<std::uint32_t>* owned_of(const HeapObject& obj) const {
        return of_shape(obj, &Layout::propios);
    }

    // El campo 'c' de 'obj' guarda un bloque que es suyo.
    bool owned_block(const HeapObject& obj, std::uint32_t c);

    // Lo atrapado por un 'catch (e)' sin tipo es un objeto: su etiqueta es la
    // de un tipo objeto, o es una excepcion del runtime (EXCxxx).
    bool is_thrown_object(std::int64_t valor, std::int64_t tag_of) const {
        const bool objeto_por_tipo =
            tag_of >= 0 &&
            static_cast<std::size_t>(tag_of) < program_.tags_objeto.size() &&
            program_.tags_objeto[static_cast<std::size_t>(tag_of)] != 0;
        return objeto_por_tipo || excepciones_.count(valor) != 0;
    }

    // Destruir por tipo ('drop glue'), con la regla del frontend y de
    // '_destruir_por_tipo' del interprete:
    //   - si el tipo declara '__free__', corre ese y se hace cargo de sus
    //     campos;
    //   - si no, sus campos propios y sus bloques, del ultimo al primero;
    //   - un bloque, sus celdas no vacias, de la ultima a la primera.
    // Despues libera la memoria. Iterativo, con una pila propia.
    RunStatus destroy(std::int64_t raiz, const Inst& inst);

    // Un '__free__' que corre la VM (no el MIR). Si lanza: RT021.
    RunStatus call_destructor(std::int32_t func, std::int64_t valor, const Inst& inst);

    // '__move__(dst, src, n)': como '__copy__', pero las celdas de origen
    // quedan vacias (0) y nada se copia.
    RunStatus move_blocks(const Inst& inst, Frame& frame);

    // Libera 'handle' y todo lo que es suyo. Iterativo. Un handle que no es
    // un objeto vivo no hace nada.
    void release(std::int64_t handle);

    // Una copia nueva de 'handle', profunda en sus objetos propios.
    std::int64_t copy_object(std::int64_t handle);

public:
    Memoria memory_stats() const;

private:

    // Las primitivas del host: la VM cumple las que puede sin salir del
    // proceso; el resto se reportan por su nombre.
    RunStatus host_call(const Inst& inst, Frame& frame);

    // Una llamada a C++. Cada argumento cruza segun la firma del MIR: los
    // escalares tal cual, una cadena como 'const char*' y un bloque como el
    // puntero a sus celdas (sin copia).
    RunStatus call_cpp(const Inst& inst, Frame& frame);

    // El desplazamiento en bytes del code point 'cp' de un texto UTF-8 (el
    // largo si 'cp' es el final).
    static std::size_t byte_of(const std::string& s, std::size_t cp);

    // Cuantos code points hay en los primeros 'bytes' bytes.
    static std::size_t chars_until(const std::string& s, std::size_t bytes);

    // Las primitivas de 'stdlib/text', con el contrato del interprete
    // ('runtime/interpreter/intrinsics.py'): indices en caracteres, mismos
    // mensajes en las mismas excepciones.
    bool text_call(const std::string& nombre, const Inst& inst,
                          Frame& frame, RunStatus& status);

    // Las llamadas al host de 'stdlib/sistema', con el contrato del
    // interprete: UTF-8 en modo binario, mensajes de error canonicos y
    // carpetas ordenadas por nombre. Devuelve false si 'nombre' no es una.
    bool system_call(const std::string& nombre, const Inst& inst,
                            Frame& frame, RunStatus& status);

    // Lista 'ruta' ordenada en 'listado_'; si no puede, deja el mensaje
    // canonico en 'problema'.
    bool list_dir(const std::string& ruta, std::string& problema);

    // Una ruta UTF-8 como ruta del sistema (en Windows un 'std::string' se
    // leeria en la pagina de codigos del sistema).
    static std::filesystem::path fs_path(const std::string& ruta) {
        return std::filesystem::path(std::u8string(ruta.begin(), ruta.end()));
    }

    // UTF-8 valido, estricto como Python: sin formas largas, sin sustitutos
    // y nada por encima de U+10FFFF.
    static bool is_utf8(const std::string& s);

    const Program& program_;
    std::uint64_t limite_;
    std::uint64_t pasos_ = 0;
    std::size_t depth_ = 0;
    std::ostream* traza_ = nullptr;
    //: los argumentos del programa ('sistema.argumento')
    std::vector<std::string> argumentos_;
    //: la ultima carpeta listada ('__entradas__'), para no releerla en cada
    //: '__entrada__'
    std::string carpeta_listada_;
    std::vector<std::string> listado_;
    std::vector<Value> globales_;
    const std::vector<FuncionExterna>* externos_ = nullptr;
    //: la tabla de cadenas viva: arranca con las del programa y crece. Es un
    //: 'deque' para que crecer no invalide las claves de 'indice_de_texto_'.
    std::deque<std::string> textos_;
    //: 1 si el indice es un HUECO (una cadena recogida)
    std::vector<std::uint8_t> muerta_;
    std::vector<std::size_t> huecos_texto_;
    //: las primeras 'constantes_' son del programa y no se recogen
    std::size_t constantes_ = 0;
    std::uint64_t cadenas_nuevas_ = 0;
    std::uint64_t umbral_cadenas_ = 4096;
    bool barrido_pendiente_ = false;
    //: los marcos de las llamadas en curso: las RAICES del barrido
    std::vector<const Frame*> marcos_;
    std::unordered_map<std::string_view, std::int64_t> indice_de_texto_;
    // Los code points de cada cadena indexada o medida, decodificados una vez
    // (una cadena ASCII no guarda nada).
    std::unordered_map<std::int64_t, CodePoints> puntos_;
    std::vector<HeapObject> monton_;
    //: los indices de los objetos liberados, para reutilizarlos
    std::vector<std::uint32_t> huecos_;
    Memoria memoria_;
    //: el limite de memoria del programa (0 = sin limite) y si se paso
    std::uint64_t limite_bytes_ = 0;
    bool excedida_ = false;
    //: las excepciones que lanzo el runtime (EXCxxx), para reportarlas si
    //: nadie las atrapa
    std::unordered_map<std::int64_t, std::string> excepciones_;
};

}  // namespace suriax::mir::vm
