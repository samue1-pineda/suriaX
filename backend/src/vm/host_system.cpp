// Las llamadas al host de la libreria 'sistema' (archivos, procesos, rutas).
#include "machine.hpp"

namespace suriax::mir::vm {

bool Machine::system_call(const std::string& nombre, const Inst& inst,
                        Frame& frame, RunStatus& status) {
    namespace fs = std::filesystem;
    const auto arg = [&](std::size_t i) -> Value {
        return frame.regs[inst.args[i]];
    };
    const auto texto = [&](std::size_t i) -> std::string {
        const std::string* t = string_of(arg(i).i);
        return t == nullptr ? std::string() : *t;
    };
    const auto devolver = [&](std::int64_t v) {
        if (inst.dst != kNoReg) frame.regs[inst.dst].i = v;
    };
    const auto fail = [&](const std::string& mensaje) {
        status = raise_exception("ErrorDeArchivo", "EXC003", mensaje, inst.line,
                           inst.col);
        return true;
    };
    status = RunStatus{};

    // stdlib/sistema/rutas: 'os.path' tal cual (ver suriax/mir/rutas.hpp)
    if (nombre == "__directorio_actual__" && inst.args.empty()) {
        devolver(internal_error(rutas::directorio_actual()));
        return true;
    }
    if (nombre == "__separador__" && inst.args.empty()) {
        devolver(internal_error(rutas::separador()));
        return true;
    }
    if (inst.args.size() == 1) {
        if (nombre == "__entorno__") { devolver(internal_error(rutas::entorno(texto(0)))); return true; }
        if (nombre == "__absoluta__") { devolver(internal_error(rutas::absoluta(texto(0)))); return true; }
        if (nombre == "__normaliza__") { devolver(internal_error(rutas::normaliza(texto(0)))); return true; }
        if (nombre == "__carpeta_de__") { devolver(internal_error(rutas::carpeta_de(texto(0)))); return true; }
        if (nombre == "__nombre_de__") { devolver(internal_error(rutas::nombre_de(texto(0)))); return true; }
        if (nombre == "__es_carpeta__") { devolver(rutas::es_carpeta(texto(0)) ? 1 : 0); return true; }
        if (nombre == "__es_archivo__") { devolver(rutas::es_archivo(texto(0)) ? 1 : 0); return true; }
    }
    if (nombre == "__une__" && inst.args.size() == 2) {
        devolver(internal_error(rutas::une(texto(0), texto(1))));
        return true;
    }

    if (nombre == "__leer_archivo__" && inst.args.size() == 1) {
        const std::string ruta = texto(0);
        const fs::path p = fs_path(ruta);
        std::error_code ec;
        if (fs::is_directory(p, ec)) {
            return fail("'" + ruta + "' es una carpeta, no un archivo");
        }
        if (!fs::exists(p, ec)) return fail("no existe el archivo '" + ruta + "'");
        std::ifstream archivo(p, std::ios::binary);
        if (!archivo) return fail("no se pudo leer '" + ruta + "'");
        std::ostringstream contenido;
        contenido << archivo.rdbuf();
        if (archivo.bad()) return fail("no se pudo leer '" + ruta + "'");
        std::string leido = contenido.str();
        if (!is_utf8(leido)) return fail("'" + ruta + "' no es texto UTF-8");
        devolver(internal_error(std::move(leido)));
        return true;
    }
    if (nombre == "__escribir_archivo__" && inst.args.size() == 2) {
        const std::string ruta = texto(0);
        std::ofstream archivo(fs_path(ruta), std::ios::binary | std::ios::trunc);
        const std::string contenido = texto(1);
        if (archivo) archivo.write(contenido.data(),
                                   static_cast<std::streamsize>(contenido.size()));
        if (!archivo) return fail("no se pudo escribir '" + ruta + "'");
        devolver(0);
        return true;
    }
    if (nombre == "__tamano__" && inst.args.size() == 1) {
        const std::string ruta = texto(0);
        const fs::path p = fs_path(ruta);
        std::error_code ec;
        if (fs::is_directory(p, ec)) {
            return fail("'" + ruta + "' es una carpeta, no un archivo");
        }
        if (!fs::exists(p, ec)) return fail("no existe el archivo '" + ruta + "'");
        const auto size_of = fs::file_size(p, ec);
        if (ec) return fail("no se pudo leer '" + ruta + "'");
        devolver(static_cast<std::int64_t>(size_of));
        return true;
    }
    if (nombre == "__leer_bytes__" && inst.args.size() == 3) {
        // directo al buffer compacto del bloque: sin pasar por celdas
        const std::string ruta = texto(0);
        HeapObject* block = object(arg(1).i);
        const std::int64_t n = arg(2).i;
        if (block == nullptr || !block->de_bytes || n < 0 ||
            static_cast<std::size_t>(n) > block->octetos.size()) {
            return fail("no se pudo leer '" + ruta + "'");
        }
        std::ifstream archivo(fs_path(ruta), std::ios::binary);
        if (!archivo) return fail("no existe el archivo '" + ruta + "'");
        archivo.read(reinterpret_cast<char*>(block->octetos.data()),
                     static_cast<std::streamsize>(n));
        if (archivo.gcount() != n) return fail("no se pudo leer '" + ruta + "'");
        devolver(0);
        return true;
    }
    if (nombre == "__escribir_bytes__" && inst.args.size() == 3) {
        const std::string ruta = texto(0);
        const HeapObject* block = object(arg(1).i);
        const std::int64_t n = arg(2).i;
        if (block == nullptr || !block->de_bytes || n < 0 ||
            static_cast<std::size_t>(n) > block->octetos.size()) {
            return fail("no se pudo escribir '" + ruta + "'");
        }
        std::ofstream archivo(fs_path(ruta), std::ios::binary | std::ios::trunc);
        if (archivo) archivo.write(reinterpret_cast<const char*>(block->octetos.data()),
                                   static_cast<std::streamsize>(n));
        if (!archivo) return fail("no se pudo escribir '" + ruta + "'");
        devolver(0);
        return true;
    }
    if (nombre == "__existe__" && inst.args.size() == 1) {
        std::error_code ec;
        devolver(fs::exists(fs_path(texto(0)), ec) ? 1 : 0);
        return true;
    }
    if (nombre == "__crear_carpeta__" && inst.args.size() == 1) {
        // 'mkdir -p': si ya existe, nada; un archivo con ese nombre, o
        // una ruta que no se puede crear, es ErrorDeArchivo (el mismo
        // mensaje que el interprete)
        const std::string ruta = texto(0);
        std::error_code ec;
        const fs::path p = fs_path(ruta);
        if (ruta.empty()) return fail("no se pudo crear la carpeta '" + ruta + "'");
        fs::create_directories(p, ec);
        if (ec || !fs::is_directory(p, ec)) {
            return fail("no se pudo crear la carpeta '" + ruta + "'");
        }
        devolver(0);
        return true;
    }
    if (nombre == "__entradas__" && inst.args.size() == 1) {
        const std::string ruta = texto(0);
        std::string problema;
        if (!list_dir(ruta, problema)) return fail(problema);
        devolver(static_cast<std::int64_t>(listado_.size()));
        return true;
    }
    if (nombre == "__entrada__" && inst.args.size() == 2) {
        const std::string ruta = texto(0);
        std::string problema;
        if (ruta != carpeta_listada_ && !list_dir(ruta, problema)) {
            return fail(problema);
        }
        const std::int64_t i = arg(1).i;
        if (i < 0 || static_cast<std::size_t>(i) >= listado_.size()) {
            status = raise_exception("IndiceFueraDeRango", "EXC002",
                               "entrada " + std::to_string(i) +
                                   " fuera de rango [0, " +
                                   std::to_string(listado_.size()) + ")",
                               inst.line, inst.col);
            return true;
        }
        devolver(internal_error(listado_[static_cast<std::size_t>(i)]));
        return true;
    }
    if (nombre == "__argumentos__" && inst.args.empty()) {
        devolver(static_cast<std::int64_t>(argumentos_.size()));
        return true;
    }
    if (nombre == "__argumento__" && inst.args.size() == 1) {
        const std::int64_t i = arg(0).i;
        if (i < 0 || static_cast<std::size_t>(i) >= argumentos_.size()) {
            status = raise_exception("IndiceFueraDeRango", "EXC002",
                               "argumento " + std::to_string(i) +
                                   " fuera de rango [0, " +
                                   std::to_string(argumentos_.size()) + ")",
                               inst.line, inst.col);
            return true;
        }
        devolver(internal_error(argumentos_[static_cast<std::size_t>(i)]));
        return true;
    }
    if (nombre == "__escribir_error__" && inst.args.size() == 1) {
        const std::string t = texto(0);
        std::fputs(t.c_str(), stderr);
        devolver(0);
        return true;
    }
    if (nombre == "__salir__" && inst.args.size() == 1) {
        // AHORA, sin desenrollar: los '__free__' pendientes no corren
        // (como 'std::exit'). Lo ya escrito se vuelca antes.
        std::fflush(stdout);
        std::fflush(stderr);
        std::exit(static_cast<int>(arg(0).i));
    }
    return false;
}

bool Machine::list_dir(const std::string& ruta, std::string& problema) {
    namespace fs = std::filesystem;
    const fs::path p = fs_path(ruta);
    std::error_code ec;
    carpeta_listada_.clear();
    listado_.clear();
    if (!fs::exists(p, ec)) {
        problema = "no existe la carpeta '" + ruta + "'";
        return false;
    }
    if (!fs::is_directory(p, ec)) {
        problema = "'" + ruta + "' no es una carpeta";
        return false;
    }
    for (fs::directory_iterator it(p, ec), fin; !ec && it != fin; it.increment(ec)) {
        const std::u8string nombre = it->path().filename().u8string();
        listado_.emplace_back(nombre.begin(), nombre.end());
    }
    if (ec) {
        listado_.clear();
        problema = "no se pudo listar '" + ruta + "'";
        return false;
    }
    // 'std::string' compara bytes sin signo, y en UTF-8 el orden de los
    // bytes es el de los code points: el mismo que 'sorted' en Python
    std::sort(listado_.begin(), listado_.end());
    carpeta_listada_ = ruta;
    return true;
}

bool Machine::is_utf8(const std::string& s) {
    std::size_t i = 0;
    const std::size_t n = s.size();
    while (i < n) {
        const auto c = static_cast<unsigned char>(s[i]);
        if (c < 0x80u) { ++i; continue; }
        std::size_t largo = 0;
        std::uint32_t punto = 0;
        std::uint32_t minimo = 0;
        if ((c & 0xE0u) == 0xC0u) { largo = 2; punto = c & 0x1Fu; minimo = 0x80u; }
        else if ((c & 0xF0u) == 0xE0u) { largo = 3; punto = c & 0x0Fu; minimo = 0x800u; }
        else if ((c & 0xF8u) == 0xF0u) { largo = 4; punto = c & 0x07u; minimo = 0x10000u; }
        else return false;
        if (i + largo > n) return false;
        for (std::size_t j = 1; j < largo; ++j) {
            const auto k = static_cast<unsigned char>(s[i + j]);
            if ((k & 0xC0u) != 0x80u) return false;
            punto = (punto << 6) | (k & 0x3Fu);
        }
        if (punto < minimo || punto > 0x10FFFFu ||
            (punto >= 0xD800u && punto <= 0xDFFFu)) {
            return false;
        }
        i += largo;
    }
    return true;
}

}  // namespace suriax::mir::vm
