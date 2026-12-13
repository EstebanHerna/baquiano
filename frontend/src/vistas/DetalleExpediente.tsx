import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, Camera, CheckCircle2, Circle, MessageCircle, XCircle } from "lucide-react";
import { subirDocumento, verExpediente, type Expediente, type Requisito } from "../api";
import { ESTADOS, ORDEN, diasHasta, fechaLarga } from "../estados";
import type { Vista } from "../App";

const TIPOS = "image/jpeg,image/png,image/webp,application/pdf";

function FilaRequisito({ req, expId, alCambiar }: { req: Requisito; expId: string; alCambiar: () => void }) {
  const [revisando, setRevisando] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);

  async function subir(archivo?: File) {
    if (!archivo) return;
    setError("");
    setRevisando(true);
    try {
      await subirDocumento(expId, archivo, "requisito", req.reqId);
      alCambiar();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRevisando(false);
      if (input.current) input.current.value = "";
    }
  }

  const Icono = req.estado === "VALIDO" ? CheckCircle2 : req.estado === "RECHAZADO" ? XCircle : Circle;
  const estadoTexto = req.estado === "VALIDO" ? "Listo" : req.estado === "RECHAZADO" ? "Hay que corregirlo" : "Pendiente";

  return (
    <li className={`requisito requisito-${req.estado.toLowerCase()}`}>
      <Icono aria-hidden="true" size={26} className="requisito-icono" />
      <div className="requisito-cuerpo">
        <p className="requisito-titulo">{req.descripcion ?? req.reqId}</p>
        <p className="requisito-estado">{estadoTexto}{req.motivo ? `: ${req.motivo}` : ""}</p>
        {error && <p className="mensaje mensaje-error" role="alert">{error}</p>}
        {req.estado !== "VALIDO" && (
          <>
            <input ref={input} type="file" accept={TIPOS} capture="environment" className="sr-only"
              id={`archivo-${req.reqId}`} onChange={(e) => subir(e.target.files?.[0])} />
            <label htmlFor={`archivo-${req.reqId}`} className="boton boton-secundario boton-pequeno" aria-busy={revisando}>
              <Camera aria-hidden="true" size={20} />
              {revisando ? "Revisando tu documento…" : "Tomar o subir foto"}
            </label>
          </>
        )}
      </div>
    </li>
  );
}

export default function DetalleExpediente({ expId, ir }: { expId: string; ir: (v: Vista) => void }) {
  const [exp, setExp] = useState<Expediente | null>(null);
  const [error, setError] = useState("");

  const cargar = useCallback(() => {
    verExpediente(expId).then(setExp).catch((e) => setError((e as Error).message));
  }, [expId]);

  useEffect(cargar, [cargar]);

  if (error) return <p className="mensaje mensaje-error" role="alert">{error}</p>;
  if (!exp) return <p className="nota" aria-busy="true">Cargando tu expediente…</p>;

  const est = ESTADOS[exp.estado] ?? ESTADOS.DIAGNOSTICO;
  const paso = ORDEN.indexOf(exp.estado);
  const dias = diasHasta(exp.fechaLimite);
  const requisitos = exp.requisitos ?? [];
  const listos = requisitos.filter((r) => r.estado === "VALIDO").length;

  return (
    <article className="expediente" aria-labelledby="titulo-expediente">
      <button className="enlace volver" onClick={() => ir({ nombre: "tramites" })}>
        <ArrowLeft aria-hidden="true" size={20} /> Mis trámites
      </button>
      <h1 id="titulo-expediente">{exp.nombreTramite}</h1>

      <div className={`estado-grande estado-${est.tono}`}>
        <p className="estado-grande-titulo">{est.texto}</p>
        <p>{est.ayuda}</p>
      </div>

      {paso >= 0 && (
        <ol className="recorrido" aria-label="Avance del trámite">
          {ORDEN.map((e, i) => (
            <li key={e} className={i < paso ? "hecho" : i === paso ? "actual" : ""} aria-current={i === paso ? "step" : undefined}>
              <span>{ESTADOS[e].texto}</span>
            </li>
          ))}
        </ol>
      )}

      {exp.fechaLimite && (exp.estado === "RADICADO" || exp.estado === "PLAZO_VENCIDO") && (
        <section className="bloque" aria-labelledby="titulo-plazo">
          <h2 id="titulo-plazo">Plazo de respuesta</h2>
          <p className="plazo">
            {dias !== null && dias >= 0
              ? <>Deben responderte a más tardar el <strong>{fechaLarga(exp.fechaLimite)}</strong>{dias === 0 ? " (hoy)" : ` (faltan ${dias} días)`}.</>
              : <>El plazo venció el <strong>{fechaLarga(exp.fechaLimite)}</strong>.</>}
          </p>
          {exp.numeroRadicado && <p>Número de radicado: <strong className="cifra">{exp.numeroRadicado}</strong></p>}
          <p className="nota">Contado en días hábiles según la Ley 1755 de 2015, sin fines de semana ni festivos.</p>
        </section>
      )}

      {requisitos.length > 0 && (
        <section className="bloque" aria-labelledby="titulo-requisitos">
          <h2 id="titulo-requisitos">Lo que necesitas <span className="contador">{listos} de {requisitos.length} listos</span></h2>
          <ul className="requisitos">
            {requisitos.map((r) => <FilaRequisito key={r.reqId} req={r} expId={expId} alCambiar={cargar} />)}
          </ul>
          <p className="nota">Las fotos se borran apenas terminamos de revisarlas. Solo guardamos si sirvió o no.</p>
        </section>
      )}

      {exp.resumen && (
        <section className="bloque" aria-labelledby="titulo-resumen">
          <h2 id="titulo-resumen">Dónde quedamos</h2>
          <p>{exp.resumen}</p>
        </section>
      )}

      <button className="boton boton-principal" onClick={() => ir({ nombre: "conversar", expId })}>
        <MessageCircle aria-hidden="true" size={22} /> Seguir con Baquiano
      </button>

      {exp.eventos && exp.eventos.length > 0 && (
        <details className="historial">
          <summary>Historial del trámite</summary>
          <ol>
            {[...exp.eventos].reverse().map((ev) => (
              <li key={ev.sk}>
                <time dateTime={ev.fecha}>{new Date(ev.fecha).toLocaleString("es-CO", { dateStyle: "medium", timeStyle: "short" })}</time>
                <span>{({ creado: "Abriste el expediente", requisito: "Se revisó un requisito", recordatorio: "Programaste un aviso",
                  peticion: "Generaste el derecho de petición", aviso_enviado: "Te enviamos un aviso", estado: "Cambió el estado" } as Record<string, string>)[ev.evento] ?? ev.evento}</span>
              </li>
            ))}
          </ol>
        </details>
      )}
    </article>
  );
}
