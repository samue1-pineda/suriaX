// Lector del HIR: carga un '.phir' (con fail-fast de 'schema_version') y liga
// sus unidades en una 'Image'. Los errores viajan por codigo de estado.
#pragma once

#include <cstdint>
#include <map>
#include <memory>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

// El modelo del HIR, generado desde hir.proto por utils/gen_hir_cpp.py.
#include "suriax/hir/hir_modelo.hpp"

namespace suriax::hir {

namespace pb = ::suriax::hir::v0;

// Versiones de esquema que este lector interpreta; otra se rechaza antes de
// tocar el contenido. Se mueven a la vez que 'runtime/interpreter/loader/' y
// 'web/src/hir/decode.ts'. El 1 se normaliza a la forma del 2 al cargarlo.
inline constexpr std::uint32_t kSupportedSchemaVersions[] = {1, 2};

bool schema_supported(std::uint32_t version);

// Lleva en sitio un Module del esquema 1 a la forma del 2: construye el pool
// ('Module.types', entrada 0 = sin tipo) desde los tipos inline y pone cada
// indice en su sitio, con el mismo resultado y orden de pool que
// 'compiler/suriax_hir/schema_v1.normalize_v1'. 'schema_version' sigue en 1.
// Devuelve false, con el porque en 'error', si el archivo mezcla los dos
// esquemas.
bool normalize_schema_v1(pb::Module& module, std::string& error);

// Resultado de una carga. 'ok' falso trae en 'error' que fallo, donde y que
// hacer.
struct LoadStatus {
    bool ok = true;
    std::string error;

    static LoadStatus failure(std::string message) {
        return LoadStatus{false, std::move(message)};
    }
};

// Clave de despacho de un hook: la terna (dueno, clase, nombre); 'hook_name'
// va vacio en los hooks del vocabulario fijo. La misma clave que
// 'runtime/interpreter/hook/dispatch.hook_key'.
struct HookKey {
    std::string owner;
    pb::HookKind kind = pb::HOOK_UNSPECIFIED;
    std::string name;

    bool operator==(const HookKey& other) const noexcept {
        return kind == other.kind && owner == other.owner && name == other.name;
    }
};

struct HookKeyHash {
    std::size_t operator()(const HookKey& key) const noexcept;
};

// Clave de la tabla de conversiones: el par (origen, destino) de la firma del
// '__cast__', por la identidad estructural del tipo ('type_key').
struct CastKey {
    std::string from;
    std::string to;

    bool operator==(const CastKey& other) const noexcept {
        return from == other.from && to == other.to;
    }
};

struct CastKeyHash {
    std::size_t operator()(const CastKey& key) const noexcept;
};

// Una unidad HIR cargada (el main o una '.libsrx'), duena de su 'Module', con
// sus indices locales.
class Unit {
public:
    Unit(std::string alias, std::string path, std::unique_ptr<pb::Module> module);

    const std::string& alias() const noexcept { return alias_; }
    const std::string& path() const noexcept { return path_; }
    const pb::Module& module() const noexcept { return *module_; }

    // nombre -> FunctionDecl (un dunder que no es hook es una funcion
    // corriente).
    const pb::FunctionDecl* function(const std::string& name) const;
    // (nombre, linea) -> FunctionDecl: los overloads de '__cast__' solo se
    // distinguen por su posicion.
    const pb::FunctionDecl* dunder(const std::string& name, std::uint32_t line) const;
    // enum -> {item -> valor}. Solo variantes unidad: una con payload es un
    // constructor.
    const std::unordered_map<std::string, std::int64_t>* enum_values(
        const std::string& name) const;
    // Aridad de una variante con payload, o -1 si no es una.
    int variant_arity(const std::string& enum_name, const std::string& item) const;

    const std::vector<const pb::TestDecl*>& tests() const noexcept { return tests_; }

private:
    void index();

    std::string alias_;
    std::string path_;
    std::unique_ptr<pb::Module> module_;
    std::unordered_map<std::string, const pb::FunctionDecl*> functions_;
    std::map<std::pair<std::string, std::uint32_t>, const pb::FunctionDecl*> dunders_;
    std::unordered_map<std::string, std::unordered_map<std::string, std::int64_t>>
        enum_values_;
    std::unordered_map<std::string, std::unordered_map<std::string, int>> variants_;
    std::vector<const pb::TestDecl*> tests_;
};

// El main y sus librerias ligadas, con los indices de hooks y conversiones
// de todas las unidades (cada 'HookRef' se resuelve en O(1)).
class Image {
public:
    const Unit& main() const noexcept { return *main_; }
    const std::vector<std::unique_ptr<Unit>>& units() const noexcept { return units_; }

    // Resuelve un 'HookRef' del arbol contra la tabla de la imagen.
    const pb::Symbol* hook(const pb::HookRef& ref) const;
    // '__cast__' por par (origen -> destino), con las claves estructurales
    // que devuelve 'type_key'.
    const pb::Symbol* cast(const std::string& from, const std::string& to) const;
    // Una funcion por nombre en el main y, si no esta, en las unidades.
    const pb::FunctionDecl* function(const std::string& name) const;

    std::size_t hook_count() const noexcept { return hooks_.size(); }
    std::size_t cast_count() const noexcept { return casts_.size(); }

    friend LoadStatus load_image(const std::string& main_path, Image& out);

private:
    void index();

    std::unique_ptr<Unit> main_;
    std::vector<std::unique_ptr<Unit>> units_;  // el main NO esta aqui
    std::unordered_map<HookKey, const pb::Symbol*, HookKeyHash> hooks_;
    std::unordered_map<CastKey, const pb::Symbol*, CastKeyHash> casts_;
};

// Lee 'path' y devuelve el Module validado: los bytes tienen que parsear y la
// 'schema_version' tiene que estar soportada.
LoadStatus load_module(const std::string& path, std::unique_ptr<pb::Module>& out);

// Carga el '.phir' principal y todas las unidades que referencia,
// transitivamente y una vez por alias. Cada 'LibraryRef.phir' se resuelve
// relativo al directorio del archivo que lo referencia.
LoadStatus load_image(const std::string& main_path, Image& out);

// --- funciones como valores ('fn(A) -> R'): solo las ejecuta el interprete --- //

// El 'TypeKind' de un tipo funcion ('args' = parametros, 'inner' = retorno).
// Se nombra por su numero: el numero es el contrato del cable.
inline constexpr int kFunctionTypeKind = 13;

// El codigo con el que la VM rechaza las funciones como valores. Lo buscan
// las pruebas y la documentacion de errores.
inline constexpr char kFunctionValuesCode[] = "VM001";

// 'type' es un tipo funcion.
inline bool is_function_type(const pb::Type& type) {
    return static_cast<int>(type.kind()) == kFunctionTypeKind;
}

// El primer tipo funcion dentro de 'type' (el mismo, su 'inner' o sus
// 'args', a cualquier profundidad: '(fn(int) -> int)?', 'Caja<fn() -> int>'),
// o nullptr si no hay ninguno.
const pb::Type* find_function_type(const pb::Type& type);

// El mensaje de 'VM001' sin la posicion: que fuente usa un valor funcion, de
// que tipo y como ejecutarlo.
std::string function_values_message(const std::string& source, const pb::Type& found);

}  // namespace suriax::hir
