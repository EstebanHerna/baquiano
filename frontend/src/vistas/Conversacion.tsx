import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { FolderOpen, ImagePlus, Mic, MicOff, Send } from "lucide-react";
import { conversar, subirDocumento, verExpediente, type Mensaje } from "../api";
import Escuchar from "../componentes/Escuchar";
import TarjetaPropuesta from "../componentes/TarjetaPropuesta";
import type { Vista } from "../App";

const SUGERENCIAS = [
  "Me sacaron de la EPS y no sé qué hacer",
  "Quiero escribir un derecho de petición",
  "Mandé una petición y no me han respondido",
  "No entiendo esta página del gobierno: https://www.sisben.gov.co",
];

type Reconocedor = {
  lang: string;
  interimResults: boolean;
  onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
  onend: () => void;
  onerror: () => void;
  start: () => void;
  stop: () => void;
};

function crearReconocedor(): Reconocedor | null {
  const w = window as unknown as { SpeechRecognition?: new () => Reconocedor; webkitSpeechRecognition?: new () => Reconocedor };
  const C = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  return C ? new C() : null;
}

type Props = { conCuenta: boolean; expIdInicial: string | null; lecturaFacil: boolean; ir: (v: Vista) => void };

export default function Conversacion({ conCuenta, expIdInicial, lecturaFacil, ir }: Props) {
  const [mensajes, setMensajes] = useState<Mensaje[]>([]);
  const [texto, setTexto] = useState("");
  const [expId, setExpId] = useState<string | null>(expIdInicial);
  const [tramite, setTramite] = useState<string | null>(null);
  const [pensando, setPensando] = useState(false);
  const [error, setError] = useState("");
  const [dictando, setDictando] = useState(false);
  const reconocedor = useRef<Reconocedor | null>(null);
  const archivoCaptura = useRef<HTMLInputElement>(null);
  const final = useRef<HTMLDivElement>(null);
  const entrada = useRef<HTMLTextAreaElement>(null);
  const puedeDictar = typeof window !== "undefined" && !!crearReconocedor();

  useEffect(() => {
    if (!expIdInicial || !conCuenta) return;
    verExpediente(expIdInicial)
      .then((e) => {
        setTramite(e.nombreTramite);
        setMensajes([{ rol: "agente", texto: e.resumen
          ? `Retomamos tu trámite "${e.nombreTramite}". La última vez quedamos en: ${e.resumen}`
          : `Retomamos tu trámite "${e.nombreTramite}". ¿En qué vamos?` }]);
      })
      .catch(() => setExpId(null));
  }, [expIdInicial, conCuenta]);

  useEffect(() => {
    final.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [mensajes, pensando]);

  async function enviar(contenido: string) {
    const limpio = contenido.trim();
    if (!limpio || pensando) return;
    setError("");
    const previos = mensajes;
    setMensajes([...previos, { rol: "usuario", texto: limpio }]);
    setTexto("");
    setPensando(true);
    try {
      const pedido = lecturaFacil ? `${limpio}\n\n(Respóndeme en lectura fácil: frases cortas y palabras sencillas.)` : limpio;
      const r = await conversar(pedido, previos, expId, conCuenta);
      if (r.expId && r.expId !== expId) {
        setExpId(r.expId);
        verExpediente(r.expId).then((e) => setTramite(e.nombreTramite)).catch(() => undefined);
      }
      setMensajes((m) => [...m, { rol: "agente", texto: r.respuesta, propuestas: r.propuestas }]);
    } catch (e) {
      setError((e as Error).message);
      setMensajes(previos);
      setTexto(limpio);
    } finally {
      setPensando(false);
      entrada.current?.focus();
    }
  }

  function alEnviar(e: FormEvent) {
    e.preventDefault();
    enviar(texto);
  }

  function alTeclear(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      enviar(texto);
    }
  }

  async function enviarCaptura(archivo?: File) {
    if (!archivo || pensando) return;
    if (archivoCaptura.current) archivoCaptura.current.value = "";
    if (!archivo.type.startsWith("image/")) {
      setError("Sube una imagen (foto o captura de pantalla) en JPG, PNG o WebP.");
      return;
    }
    setError("");
    const previos = mensajes;
    const vista = URL.createObjectURL(archivo);
    setMensajes([...previos, { rol: "usuario", texto: "Te comparto una captura de la página que no entiendo.", imagen: vista }]);
    setPensando(true);
    try {
      const r = await subirDocumento(expId ?? "libre", archivo, "guia");
      const texto = r.estado === "LISTO" && r.guia
        ? `${r.guia}\n\nSi un campo te pide claves o datos bancarios, escríbelos solo tú, directamente en la página oficial.`
        : r.motivo ?? "No pude leer esa imagen. Intenta con una captura más nítida.";
      setMensajes((m) => [...m, { rol: "agente", texto }]);
    } catch (e) {
      setError((e as Error).message);
      setMensajes(previos);
    } finally {
      setPensando(false);
    }
  }

  function dictar() {
    if (dictando) {
      reconocedor.current?.stop();
      return;
    }
    const r = crearReconocedor();
    if (!r) return;
    r.lang = "es-CO";
    r.interimResults = false;
    r.onresult = (ev) => {
      const dicho = Array.from(ev.results).map((x) => x[0].transcript).join(" ");
      setTexto((t) => (t ? `${t} ${dicho}` : dicho));
    };
    r.onend = () => setDictando(false);
    r.onerror = () => setDictando(false);
    reconocedor.current = r;
    setDictando(true);
    r.start();
  }

  return (
    <div className="chat">
      <div className="chat-cabeza">
        {tramite ? (
          <p>
            Trámite: <strong>{tramite}</strong>
            {conCuenta && expId && (
              <button className="enlace" onClick={() => ir({ nombre: "tramite", expId })}>
                <FolderOpen aria-hidden="true" size={18} /> Ver expediente
              </button>
            )}
          </p>
        ) : (
          <p>{conCuenta ? "Cuéntame qué necesitas resolver." : "Estás sin cuenta: esta conversación no se guarda."}</p>
        )}
      </div>

      <div className="chat-mensajes" role="log" aria-live="polite" aria-relevant="additions" aria-label="Conversación con Baquiano">
        {mensajes.length === 0 && (
          <div className="chat-vacio">
            <h1>¿Qué trámite quieres terminar?</h1>
            <p>Escríbelo como se lo contarías a alguien de confianza. También puedes tocar una de estas opciones:</p>
            <ul className="sugerencias">
              {SUGERENCIAS.map((s) => (
                <li key={s}>
                  <button className="sugerencia" onClick={() => enviar(s)}>{s}</button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {mensajes.map((m, i) => (
          <div key={i} className={`globo globo-${m.rol}`}>
            <span className="sr-only">{m.rol === "usuario" ? "Tú dijiste:" : "Baquiano dice:"}</span>
            {m.imagen && <img src={m.imagen} alt="Captura de pantalla que compartiste" className="globo-imagen" />}
            <p className="globo-texto">{m.texto}</p>
            {m.rol === "agente" && (
              <div className="globo-acciones">
                <Escuchar texto={m.texto} />
              </div>
            )}
            {m.propuestas?.map((p) => <TarjetaPropuesta key={p.propId} propuesta={p} expId={expId} />)}
          </div>
        ))}

        {pensando && (
          <div className="globo globo-agente globo-pensando" aria-label="Baquiano está escribiendo">
            <span /><span /><span />
          </div>
        )}
        <div ref={final} />
      </div>

      <form className="compositor" onSubmit={alEnviar}>
        {error && <p className="mensaje mensaje-error" role="alert">{error}</p>}
        <div className="compositor-fila">
          <label htmlFor="mensaje" className="sr-only">Tu mensaje</label>
          <textarea
            id="mensaje"
            ref={entrada}
            rows={2}
            maxLength={2000}
            value={texto}
            placeholder="Escribe aquí tu pregunta…"
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={alTeclear}
          />
          {conCuenta ? (
            <>
              <input ref={archivoCaptura} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only"
                id="captura" onChange={(e) => enviarCaptura(e.target.files?.[0])} />
              <label htmlFor="captura" className="boton-redondo" title="Subir captura de una página del gobierno"
                aria-label="Subir captura de una página del gobierno para que te la explique">
                <ImagePlus aria-hidden="true" />
              </label>
            </>
          ) : (
            <button type="button" className="boton-redondo" aria-label="Subir captura de una página (requiere cuenta)"
              title="Subir captura de una página (requiere cuenta)"
              onClick={() => setError("Para explicarte una captura de pantalla necesitas una cuenta gratis. Así protegemos la imagen: se borra apenas la revisamos.")}>
              <ImagePlus aria-hidden="true" />
            </button>
          )}
          {puedeDictar && (
            <button type="button" className={`boton-redondo ${dictando ? "activo" : ""}`} onClick={dictar}
              aria-pressed={dictando} aria-label={dictando ? "Dejar de dictar" : "Dictar con la voz"}>
              {dictando ? <MicOff aria-hidden="true" /> : <Mic aria-hidden="true" />}
            </button>
          )}
          <button className="boton-redondo boton-redondo-principal" disabled={!texto.trim() || pensando} aria-label="Enviar mensaje">
            <Send aria-hidden="true" />
          </button>
        </div>
        <p className="nota nota-compositor">No escribas contraseñas ni números de tarjetas. Si compartes tu cédula, la ocultamos.</p>
      </form>
    </div>
  );
}
