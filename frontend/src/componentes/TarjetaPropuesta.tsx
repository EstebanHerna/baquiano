import { useState, type FormEvent } from "react";
import { CalendarPlus, Check, FileDown, Flag, PenLine } from "lucide-react";
import { confirmar, type Propuesta } from "../api";

const ICONOS = { recordatorio: CalendarPlus, kit: FileDown, peticion: PenLine, cierre: Flag };
const BOTON = {
  recordatorio: "Programar aviso",
  kit: "Generar mi kit",
  peticion: "Generar el documento",
  cierre: "Cerrar el trámite",
};

function descargarIcs(ics: string) {
  const url = URL.createObjectURL(new Blob([ics], { type: "text/calendar" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "recordatorio-baquiano.ics";
  a.click();
  URL.revokeObjectURL(url);
}

export default function TarjetaPropuesta({ propuesta, expId }: { propuesta: Propuesta; expId: string | null }) {
  const [estado, setEstado] = useState<"pendiente" | "formulario" | "enviando" | "hecho">("pendiente");
  const [error, setError] = useState("");
  const [url, setUrl] = useState<string | null>(null);
  const [correoConfigurado, setCorreoConfigurado] = useState<boolean | null>(null);
  const [datos, setDatos] = useState({ nombre: "", cedula: "", ciudad: "", direccion: "", correo: "", telefono: "" });
  const Icono = ICONOS[propuesta.accion];

  async function ejecutar(e?: FormEvent) {
    e?.preventDefault();
    if (!expId) return;
    if (propuesta.accion === "peticion" && estado === "pendiente") {
      setEstado("formulario");
      return;
    }
    setError("");
    setEstado("enviando");
    try {
      const r = await confirmar(expId, propuesta.propId, propuesta.accion === "peticion" ? datos : undefined);
      if (r.ics) descargarIcs(r.ics);
      if (r.url) setUrl(r.url);
      if (propuesta.accion === "recordatorio") setCorreoConfigurado(r.correoConfigurado ?? null);
      setEstado("hecho");
    } catch (err) {
      setError((err as Error).message);
      setEstado(propuesta.accion === "peticion" ? "formulario" : "pendiente");
    }
  }

  const campo = (k: keyof typeof datos, etiqueta: string, extra: Record<string, unknown> = {}) => (
    <label className="campo">
      <span>{etiqueta}</span>
      <input value={datos[k]} onChange={(e) => setDatos({ ...datos, [k]: e.target.value })} {...extra} />
    </label>
  );

  return (
    <div className="propuesta" role="group" aria-label="Acción que necesita tu confirmación">
      <div className="propuesta-cabeza">
        <Icono aria-hidden="true" size={24} strokeWidth={1.75} />
        <p>{propuesta.resumen}</p>
      </div>

      {estado === "hecho" ? (
        <p className="propuesta-hecho" role="status">
          <Check aria-hidden="true" size={20} /> Listo.
          {url && (
            <a href={url} target="_blank" rel="noreferrer" className="enlace">Abrir el PDF</a>
          )}
          {propuesta.accion === "recordatorio" && (
            <span>
              {correoConfigurado === true
                ? " El aviso quedó programado; el envío por correo depende de la autorización y entregabilidad de SES. También se descargó el evento para tu calendario."
                : correoConfigurado === false
                  ? " El aviso quedó programado y se descargó el evento para tu calendario. No hay remitente o dirección de correo configurados para este aviso."
                  : " El aviso quedó programado y se descargó el evento para tu calendario. No se pudo confirmar si el correo está configurado."}
            </span>
          )}
        </p>
      ) : estado === "formulario" || (estado === "enviando" && propuesta.accion === "peticion") ? (
        <form className="formulario formulario-compacto" onSubmit={ejecutar}>
          <p className="nota">
            Estos datos van solo al PDF. No se envían a la inteligencia artificial y no los guardamos.
          </p>
          {campo("nombre", "Nombre completo", { required: true, autoComplete: "name" })}
          {campo("cedula", "Número de cédula", { required: true, inputMode: "numeric" })}
          {campo("ciudad", "Ciudad", { required: true, autoComplete: "address-level2" })}
          {campo("direccion", "Dirección para respuesta (opcional)", { autoComplete: "street-address" })}
          {campo("correo", "Correo para respuesta (opcional)", { type: "email", autoComplete: "email" })}
          {campo("telefono", "Teléfono (opcional)", { type: "tel", autoComplete: "tel" })}
          {error && <p className="mensaje mensaje-error" role="alert">{error}</p>}
          <button className="boton boton-principal" disabled={estado === "enviando"}>
            {estado === "enviando" ? "Generando…" : "Generar el documento"}
          </button>
        </form>
      ) : (
        <>
          {error && <p className="mensaje mensaje-error" role="alert">{error}</p>}
          <button className="boton boton-principal boton-pequeno" onClick={() => ejecutar()} disabled={estado === "enviando" || !expId}>
            {estado === "enviando" ? "Un momento…" : BOTON[propuesta.accion]}
          </button>
        </>
      )}
    </div>
  );
}
