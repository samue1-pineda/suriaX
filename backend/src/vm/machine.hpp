// La clase Machine: ejecuta el MIR. Cada responsabilidad (despacho, excepciones, monton, cadenas, formatos, llamadas al host) esta en su .cpp (ver backend/README.md).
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

    // Una cadena NUEVA entra en la tabla y devuelve su indice. Se deduplica
    // por texto para que la tabla no crezca sin freno en un bucle que
    // construye siempre lo mismo.
    // Una EXCEPCION DEL PROGRAMA (EXCxxx): la operacion no tiene resultado y
    // el runtime LANZA un valor, igual que un 'throw'. Es el mismo objeto que
    // construye el interprete —'excepciones.<tipo>{mensaje, linea, columna}'—
    // y viaja con la etiqueta de ese tipo, asi que un 'catch
    // (exc.DivisionPorCero e)' lo atrapa por la maquinaria de siempre. Si el
    // programa no nombra ese tipo en ningun 'catch', no hay etiqueta (-1) y
    // solo un 'catch (e)' sin tipo lo atrapa.
    RunStatus raise_exception(const std::string& tipo, const char* codigo,
                        const std::string& mensaje, std::uint32_t ln,
                        std::uint32_t col);

public:
    // Si 'handle' es una excepcion del runtime, su descripcion ("EXC001: ...").
    // Lo que se escribe de un valor lanzado que nadie atrapo: su texto si es
    // un primitivo (la etiqueta dice de que tipo es), como 'format_value'.
    std::string describe_thrown(std::int64_t valor, std::int64_t tag_of);

    bool describe_exception(std::int64_t handle, std::string& texto) const;

private:
    // Una cadena NUEVA entra en la tabla; una que ya estaba devuelve su
    // indice. La busqueda es por hash: antes era LINEAL sobre todas las
    // cadenas que el programa habia creado, y cada '+' o f-string costaba
    // O(cadenas vivas) — un lexer que arma lexemas se volvia cuadratico.
    std::int64_t internal_error(std::string texto);

    // RECOGER CADENAS. Una cadena no tiene un solo dueño —'var str b = a'
    // comparte el indice, y la tabla deduplica— asi que no muere con nadie:
    // se barre. Es CONSERVADOR: se marca todo valor de los marcos activos,
    // de las globales y de los campos de los objetos vivos que PUEDA ser el
    // indice de una cadena; un entero que coincide por casualidad solo la
    // mantiene viva un rato mas, nunca libera una que se usa. Las constantes
    // del programa no se recogen.
    //
    // Se hace cuando se crearon tantas cadenas como hay vivas (o 4096), asi
    // que el costo es amortizado: cada barrido paga las que se crearon.
    void sweep_strings();

public:
    // Al terminar: ya no hay marcos activos, asi que lo que no alcanzan las
    // globales ni los objetos vivos es basura. Es lo que hace que "vivas al
    // terminar" diga si el programa pierde cadenas.
    // Las globales que son duenas de un objeto, cuando 'main' vuelve: su
    // memoria, sin destructor (el interprete no corre '__free__' al salir).
    // De la ultima a la primera, como se destruiria un ambito.
    void release_globals();

    void final_sweep() {
        if (marcos_.empty()) sweep_strings();
    }

private:

    // Un texto como se escribiria en el fuente: entre 'comilla', con los
    // escapes que acepta el lexer (los de '_cadena_repr' del interprete).
    static void with_escapes(const std::string& texto, char comilla, std::string& out);

    static std::string short_name(const std::string& nombre) {
        const auto punto = nombre.rfind('.');
        return punto == std::string::npos ? nombre : nombre.substr(punto + 1);
    }

    // El especificador '[0][ancho][.precision][tipo]' sobre el 'texto' de 'v'.
    // El MISMO algoritmo que '_con_formato' del interprete: 'd x X b o' en
    // esa base con el signo delante, 'f' con la precision (6 si no), y el
    // ancho rellena a la izquierda un numero y a la derecha lo demas.
    static std::string formatted(Value v, const Formato& f, std::string texto);

    // 'ToStr' completo: los escalares (texto_de), la cadena, la CAJA de un
    // 'T?' (null o su valor), un enum suma ('Nodo(3, x)', recursivo en su
    // payload) y un struct ('Punto{x: 1, y: 2}', sus campos en su
    // representacion). Con 'repr' ('{x!r}'), una cadena y un char van con sus
    // comillas y un enum con su tipo ('Color.Verde'). Lo mismo que '_texto'
    // del interprete.
    RunStatus write_value(Value v, std::int64_t imm, const Inst& inst, std::string& out,
                       bool repr = false);

    // 'Punto{x: 1, nombre: "a"}': los campos en el orden declarado, cada uno
    // en su representacion.
    RunStatus write_struct(Value v, const Inst& inst, std::string& out);

    // 'hash(x)' de un primitivo: el MISMO numero que el interprete ('_hash'
    // de evaluator.py), porque de el depende el orden de un diccionario.
    std::int64_t hash_of(Value v, std::int64_t modo) const;

    // Un valor escrito como texto. Tiene que dar EXACTAMENTE lo mismo que
    // 'format_value' del interprete: es lo que acaba en la salida del
    // programa, y el diferencial compara salidas.
    std::string text_of(Value v, std::int64_t modo) const;

    // '__copy__(dst, src, n)': POR VALOR, celda a celda. Si las celdas son
    // objetos, cada una se copia en profundidad: despues de crecer, el bloque
    // viejo se suelta con sus objetos, y el nuevo tiene que tener los suyos.
    RunStatus copy_blocks(const Inst& inst, Frame& frame);

    // Un acceso por INDICE: el bloque tiene que existir y el indice caer
    // dentro. El mensaje nombra el tamano porque un "fuera de rango" sin el
    // no dice que rango era.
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

    // ------------------------------------------------------------------ //
    // el MONTON: objetos con generacion, huecos reutilizables
    // ------------------------------------------------------------------ //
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

    // Por que 'handle' no es un objeto: uno que YA SE LIBERO (RT003, la
    // misma clase que el interprete) o algo que nunca lo fue.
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

    // La memoria del PROGRAMA (ver 'kSinLimiteDeMemoria'): cada reserva suma,
    // cada liberacion resta. Pasarse del limite no corta aqui —esta funcion
    // no puede devolver un error— sino al terminar la instruccion en curso.
    void add_bytes(std::uint64_t n);

    void sub_bytes(std::uint64_t n) {
        memoria_.bytes = n > memoria_.bytes ? 0 : memoria_.bytes - n;
    }

    std::int64_t new_object(std::size_t campos, std::int32_t layout);

    // Los indices de los campos PROPIOS de un objeto, segun su forma (los
    // objetos, o los punteros que pueden guardar un bloque suyo).
    const std::vector<std::uint32_t>* of_shape(
        const HeapObject& obj,
        std::vector<std::vector<std::uint32_t>> Layout::*lista) const;
    const std::vector<std::uint32_t>* owned_of(const HeapObject& obj) const {
        return of_shape(obj, &Layout::propios);
    }

    // ¿El campo 'c' de 'obj' guarda un BLOQUE que es suyo?
    bool owned_block(const HeapObject& obj, std::uint32_t c);

    // Lo atrapado por un 'catch (e)' SIN tipo: ¿es un objeto? Si su etiqueta
    // es la de un tipo objeto, o si es una excepcion del runtime (EXCxxx).
    bool is_thrown_object(std::int64_t valor, std::int64_t tag_of) const {
        const bool objeto_por_tipo =
            tag_of >= 0 &&
            static_cast<std::size_t>(tag_of) < program_.tags_objeto.size() &&
            program_.tags_objeto[static_cast<std::size_t>(tag_of)] != 0;
        return objeto_por_tipo || excepciones_.count(valor) != 0;
    }

    // DESTRUIR POR TIPO ('drop glue'): 'raiz' muere, y lo que corre lo dice
    // su FORMA. Es la misma regla con que el frontend aplana los drops de un
    // tipo que conoce, y la del interprete ('_destruir_por_tipo'):
    //   - si el tipo declara '__free__', corre ese, y se hace cargo de sus
    //     campos;
    //   - si no, sus campos propios y sus bloques, del ultimo al primero;
    //   - un bloque, sus celdas no vacias, de la ultima a la primera.
    // Despues libera la memoria de todo ('liberar'). Con una PILA, como
    // 'liberar': una lista enlazada de bloques no agota la de C++.
    RunStatus destroy(std::int64_t raiz, const Inst& inst);

    // Un '__free__' que corre la VM (no el MIR). Si lanza, el programa
    // termina: RT021, como el 'Call' marcado 'destructor'.
    RunStatus call_destructor(std::int32_t func, std::int64_t valor, const Inst& inst);

    // '__move__(dst, src, n)': como '__copy__', pero las celdas de origen
    // quedan VACIAS (0: ningun objeto) y el valor no se copia: cada uno sigue
    // con un solo dueño, ahora el bloque nuevo.
    RunStatus move_blocks(const Inst& inst, Frame& frame);

    // Libera 'handle' y todo lo que es suyo. Iterativo: una lista enlazada
    // larga no agota la pila de C++. Un handle que no es un objeto vivo no
    // hace nada (ver 'Op::Free').
    void release(std::int64_t handle);

    // Una copia NUEVA de 'handle', profunda en sus objetos propios.
    std::int64_t copy_object(std::int64_t handle);

public:
    Memoria memory_stats() const;

private:

    // Las primitivas del host. La VM cumple las que puede sin salir del
    // proceso; el resto se reportan por su NOMBRE, que es lo que el backend
    // nativo enlazara y lo que el usuario declaro.
    RunStatus host_call(const Inst& inst, Frame& frame);

    // Una llamada a C++. Cada argumento cruza segun la firma que calculo el
    // MIR: los escalares tal cual (un valor de la VM ya es de maquina), una
    // cadena como su 'const char*' y un bloque como el puntero a sus celdas
    // —la memoria de la VM, no una copia: 'Value' mide 8 bytes, asi que un
    // bloque de 'int' ES un 'int64_t[]'—.
    RunStatus call_cpp(const Inst& inst, Frame& frame);

    // Las llamadas al HOST de 'stdlib/sistema': archivos, argumentos y salida.
    // El contrato es el del interprete ('runtime/interpreter/intrinsics.py'),
    // letra por letra, porque un programa no puede notar en que motor corre:
    //   - UTF-8 sin traducir los fines de linea (modo binario);
    //   - mensajes de error CANONICOS, no los del sistema;
    //   - una carpeta se lista ordenada por nombre.
    // Devuelve false si 'nombre' no es una de ellas.
    // El desplazamiento en BYTES del code point 'cp' de un texto UTF-8 (el
    // largo si 'cp' es el final). Un indice de suriaX cuenta caracteres.
    static std::size_t byte_of(const std::string& s, std::size_t cp);

    // Cuantos code points hay en los primeros 'bytes' bytes.
    static std::size_t chars_until(const std::string& s, std::size_t bytes);

    // Las primitivas de 'stdlib/text'. El contrato es el del interprete
    // ('runtime/interpreter/intrinsics.py'): indices en CARACTERES, y los
    // mismos mensajes en las mismas excepciones.
    bool text_call(const std::string& nombre, const Inst& inst,
                          Frame& frame, RunStatus& status);

    bool system_call(const std::string& nombre, const Inst& inst,
                            Frame& frame, RunStatus& status);

    // Lista 'ruta' ORDENADA en 'listado_'. Si no puede, deja el mensaje
    // canonico en 'problema'.
    bool list_dir(const std::string& ruta, std::string& problema);

    // Una ruta de suriaX (UTF-8) como ruta del sistema. En Windows un
    // 'std::string' se leeria en la pagina de codigos del sistema y una 'ñ'
    // apuntaria a otro archivo.
    static std::filesystem::path fs_path(const std::string& ruta) {
        return std::filesystem::path(std::u8string(ruta.begin(), ruta.end()));
    }

    // ¿Es UTF-8 valido? Estricto como el decodificador de Python: sin formas
    // largas, sin sustitutos (U+D800..U+DFFF) y nada por encima de U+10FFFF.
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
    //: la tabla de cadenas VIVA: arranca con las del programa y crece
    // 'deque' y no 'vector': crecer no mueve las cadenas que ya estan, asi
    // que las claves del indice (vistas sobre ellas) siguen validas.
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
    // Los code points de las cadenas que se indexan o se miden, por indice.
    // Una cadena es inmutable, asi que se decodifica UNA vez: decodificarla
    // en cada 's[i]' volvia cuadratico a un lexer que recorre su fuente
    // caracter a caracter. Una cadena ASCII no guarda nada: su byte i ES su
    // caracter i.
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
