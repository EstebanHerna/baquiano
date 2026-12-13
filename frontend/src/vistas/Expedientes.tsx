import { useEffect, useState } from "react";
import { ChevronRight, Plus } from "lucide-react";
import { listarExpedientes, type Expediente } from "../api";
import { ESTADOS, diasHasta, fechaLarga } from "../estados";
import type { Vista } from "../App";

export default function Expedientes({ ir }: { ir: (v: Vista) => void }) {
  const [lista, setLista] = useState<Expediente[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    listarExpedientes()
      .then((r) => setLista(r.expedientes.sort((a, b) => (b.ultimaActividad ?? "").localeCompare(a.ultimaActividad ?? ""))))
      .catch((e) => setError((e as Error).message));
  }, []);

  return (
    <section aria-labelledby="titulo-tramites" className="tramites">
      <div className="titulo-con-accion">
        <h1 id="titulo-tramites">Mis trámites</h1>
        <button className="boton boton-principal boton-pequeno" onClick={() => ir({ nombre: "conversar", expId: null })}>
          <Plus aria-hidden="true" size={20} /> Nuevo trámite
        </button>
      </div>

      {error && <p className="mensaje mensaje-error" role="alert">{error}</p>}
      {!lista && !error && <p className="nota" aria-busy="true">Cargando tus trámites…</p>}

      {lista && lista.length === 0 && (
        <div className="vacio">
          <h2>Aún no tienes trámites</h2>
          <p>Cuéntale a Baquiano qué necesitas resolver y abrimos tu primer expediente. Queda guardado para seguir otro día.</p>
          <button className="boton boton-principal" onClick={() => ir({ nombre: "conversar" })}>Empezar</button>
        </div>
      )}

      {lista && lista.length > 0 && (
        <ul className="lista-tramites">
          {lista.map((e) => {
            const est = ESTADOS[e.estado] ?? ESTADOS.DIAGNOSTICO;
            const dias = e.estado === "RADICADO" ? diasHasta(e.fechaLimite) : null;
            return (
              <li key={e.expId}>
                <button className="fila-tramite" onClick={() => ir({ nombre: "tramite", expId: e.expId })}>
                  <span className="fila-cuerpo">
                    <span className="fila-titulo">{e.nombreTramite}</span>
                    <span className={`estado estado-${est.tono}`}>{est.texto}</span>
                    {dias !== null && (
                      <span className="fila-plazo">
                        {dias >= 0 ? `Deben responderte a más tardar el ${fechaLarga(e.fechaLimite)}` : "El plazo de respuesta ya venció"}
                      </span>
                    )}
                    {e.resumen && <span className="fila-resumen">{e.resumen}</span>}
                  </span>
                  <ChevronRight aria-hidden="true" size={24} />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
