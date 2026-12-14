import { useCallback, useEffect, useState } from "react";
import { BarChart3, FolderOpen, LogIn, MessageCircle, Settings2 } from "lucide-react";
import { Hub } from "aws-amplify/utils";
import { salir, usuarioActual } from "./auth";
import Inicio from "./vistas/Inicio";
import Acceso from "./vistas/Acceso";
import Conversacion from "./vistas/Conversacion";
import Expedientes from "./vistas/Expedientes";
import DetalleExpediente from "./vistas/DetalleExpediente";
import Ajustes from "./vistas/Ajustes";
import Impacto from "./vistas/Impacto";

export type Vista =
  | { nombre: "inicio" }
  | { nombre: "acceso" }
  | { nombre: "conversar"; expId?: string | null }
  | { nombre: "tramites" }
  | { nombre: "tramite"; expId: string }
  | { nombre: "ajustes" }
  | { nombre: "impacto" };

const TAMANOS = ["normal", "grande", "muy-grande"] as const;
export type Tamano = (typeof TAMANOS)[number];

function leer<T extends string>(llave: string, defecto: T): T {
  try {
    return (localStorage.getItem(llave) as T) || defecto;
  } catch {
    return defecto;
  }
}

export default function App() {
  const [vista, setVista] = useState<Vista>({ nombre: "inicio" });
  const [correo, setCorreo] = useState<string | null>(null);
  const [cargando, setCargando] = useState(true);
  const [tamano, setTamano] = useState<Tamano>(() => leer("baquiano.tamano", "normal"));
  const [lecturaFacil, setLecturaFacil] = useState(() => leer<string>("baquiano.facil", "no") === "si");

  useEffect(() => {
    usuarioActual().then((c) => {
      setCorreo(c);
      if (c) setVista({ nombre: "tramites" });
      setCargando(false);
    });
    // Regreso del inicio de sesion con Google.
    return Hub.listen("auth", ({ payload }) => {
      if (payload.event === "signInWithRedirect" || payload.event === "signedIn") {
        usuarioActual().then((c) => {
          setCorreo(c);
          if (c) setVista({ nombre: "tramites" });
        });
      }
    });
  }, []);

  useEffect(() => {
    document.documentElement.dataset.tamano = tamano;
    try {
      localStorage.setItem("baquiano.tamano", tamano);
      localStorage.setItem("baquiano.facil", lecturaFacil ? "si" : "no");
    } catch {
      /* sin almacenamiento: se mantiene en memoria */
    }
  }, [tamano, lecturaFacil]);

  useEffect(() => {
    document.getElementById("principal")?.focus();
    window.scrollTo(0, 0);
  }, [vista.nombre]);

  const ir = useCallback((v: Vista) => setVista(v), []);

  const alEntrar = (c: string) => {
    setCorreo(c);
    setVista({ nombre: "tramites" });
  };

  const alSalir = async () => {
    await salir();
    setCorreo(null);
    setVista({ nombre: "inicio" });
  };

  if (cargando) return <div className="cargando-app" aria-busy="true" />;

  const nav = [
    { id: "conversar", etiqueta: "Conversar", icono: MessageCircle, v: { nombre: "conversar" } as Vista },
    ...(correo ? [{ id: "tramites", etiqueta: "Mis trámites", icono: FolderOpen, v: { nombre: "tramites" } as Vista }] : []),
    { id: "impacto", etiqueta: "Impacto", icono: BarChart3, v: { nombre: "impacto" } as Vista },
    { id: "ajustes", etiqueta: "Ajustes", icono: Settings2, v: { nombre: "ajustes" } as Vista },
  ];
  const activa = vista.nombre === "tramite" ? "tramites" : vista.nombre;

  return (
    <>
      <a className="saltar" href="#principal">Ir al contenido</a>
      <header className="barra">
        <button className="marca" onClick={() => ir(correo ? { nombre: "tramites" } : { nombre: "inicio" })}>
          <svg viewBox="0 0 64 64" aria-hidden="true" className="marca-icono">
            <rect width="64" height="64" rx="14" />
            <path d="M14 46 C24 40 26 26 32 18 C38 26 40 40 50 46" />
            <circle cx="32" cy="18" r="4" />
          </svg>
          <span>Baquiano</span>
        </button>
        <nav aria-label="Principal" className="nav">
          {nav.map((n) => (
            <button
              key={n.id}
              className="nav-item"
              aria-current={activa === n.id ? "page" : undefined}
              onClick={() => ir(n.v)}
            >
              <n.icono aria-hidden="true" size={22} strokeWidth={2} />
              <span>{n.etiqueta}</span>
            </button>
          ))}
          {!correo && (
            <button className="nav-item nav-entrar" aria-current={activa === "acceso" ? "page" : undefined}
              onClick={() => ir({ nombre: "acceso" })}>
              <LogIn aria-hidden="true" size={22} strokeWidth={2} />
              <span>Entrar</span>
            </button>
          )}
        </nav>
      </header>

      <main
        id="principal"
        tabIndex={-1}
        className={`principal${vista.nombre === "conversar" ? " principal-chat" : ""}${vista.nombre === "acceso" ? " principal-acceso" : ""}`}
      >
        {vista.nombre === "inicio" && <Inicio ir={ir} />}
        {vista.nombre === "acceso" && <Acceso alEntrar={alEntrar} />}
        {vista.nombre === "conversar" && (
          <Conversacion conCuenta={!!correo} expIdInicial={vista.expId ?? null} lecturaFacil={lecturaFacil} ir={ir} />
        )}
        {vista.nombre === "tramites" && correo && <Expedientes ir={ir} />}
        {vista.nombre === "tramite" && correo && <DetalleExpediente expId={vista.expId} ir={ir} />}
        {vista.nombre === "impacto" && <Impacto ir={ir} />}
        {vista.nombre === "ajustes" && (
          <Ajustes
            correo={correo}
            tamano={tamano}
            setTamano={setTamano}
            lecturaFacil={lecturaFacil}
            setLecturaFacil={setLecturaFacil}
            alSalir={alSalir}
            ir={ir}
          />
        )}
      </main>
    </>
  );
}
