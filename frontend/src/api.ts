import { API_URL } from "./config";
import { token } from "./auth";

export type Rol = "usuario" | "agente";
export type Mensaje = { rol: Rol; texto: string; propuestas?: Propuesta[]; imagen?: string };
export type Propuesta = { propId: string; accion: "recordatorio" | "kit" | "peticion" | "cierre"; resumen: string };
export type Requisito = { reqId: string; estado: "PENDIENTE" | "VALIDO" | "RECHAZADO"; descripcion?: string; motivo?: string };
export type Evento = { sk: string; evento: string; fecha: string; detalle?: Record<string, unknown> };
export type Expediente = {
  expId: string;
  tramiteId: string;
  nombreTramite: string;
  estado: string;
  resumen?: string;
  fechaLimite?: string;
  numeroRadicado?: string;
  ultimaActividad?: string;
  requisitos?: Requisito[];
  eventos?: Evento[];
};

export class ErrorApi extends Error {
  constructor(public status: number, mensaje: string) {
    super(mensaje);
  }
}

async function llamar<T>(metodo: string, ruta: string, cuerpo?: unknown, conSesion = true): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (conSesion) {
    const t = await token();
    if (t) headers.Authorization = t;
  }
  let r: Response;
  try {
    r = await fetch(API_URL + ruta, { method: metodo, headers, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
  } catch {
    throw new ErrorApi(0, "Sin conexión. Revisa tu internet; lo que llevas no se pierde.");
  }
  const datos = await r.json().catch(() => ({}));
  if (!r.ok) throw new ErrorApi(r.status, (datos as { error?: string }).error ?? "Algo salió mal. Intenta de nuevo.");
  return datos as T;
}

export type RespuestaChat = { respuesta: string; propuestas: Propuesta[]; expId: string | null; expedienteCreado: string | null };

export function conversar(mensaje: string, historial: Mensaje[], expId: string | null, conCuenta: boolean) {
  const h = historial.slice(-8).map((m) => ({ rol: m.rol, texto: m.texto }));
  return llamar<RespuestaChat>("POST", conCuenta ? "/chat" : "/chat/invitado", { mensaje, historial: h, expId }, conCuenta);
}

export const listarExpedientes = () => llamar<{ expedientes: Expediente[] }>("GET", "/expedientes");
export const verExpediente = (id: string) => llamar<Expediente>("GET", `/expedientes/${id}`);
export const impacto = () =>
  llamar<{ metricas: { tramiteId: string; mes: string; iniciados?: number; radicados?: number; completados?: number }[] }>(
    "GET", "/impacto", undefined, false);
export const tramites = () =>
  llamar<{ tramites: { id: string; nombre: string; entidad: string; porVerificar: boolean }[] }>("GET", "/tramites", undefined, false);
export const voz = (texto: string) => llamar<{ url: string }>("POST", "/voz", { texto }, false);
export const borrarCuenta = () => llamar<{ borrados: { registros: number; archivos: number } }>("DELETE", "/me");
export const guardarPerfil = (accesibilidad: string[], idioma = "es") => llamar("PUT", "/perfil", { accesibilidad, idioma });

export type Confirmacion = { ok: boolean; url?: string; ics?: string; correoConfigurado?: boolean };
export const confirmar = (expId: string, propId: string, datosPersonales?: Record<string, string>) =>
  llamar<Confirmacion>("POST", `/expedientes/${expId}/confirmaciones`, { propId, datosPersonales });

export async function subirDocumento(expId: string, archivo: File, modo: "requisito" | "guia", reqId?: string) {
  const { llave, post } = await llamar<{ llave: string; post: { url: string; fields: Record<string, string> } }>(
    "POST", `/expedientes/${expId}/documentos`, { tipo: archivo.type });
  const form = new FormData();
  Object.entries(post.fields).forEach(([k, v]) => form.append(k, v));
  form.append("file", archivo);
  let subida: Response | undefined;
  for (let intento = 0; intento < 2; intento++) {
    try {
      subida = await fetch(post.url, { method: "POST", body: form });
      break;
    } catch {
      if (intento === 1) {
        throw new ErrorApi(0, "No se pudo subir el archivo por un problema de conexión. Revisa internet e inténtalo de nuevo.");
      }
    }
  }
  if (!subida?.ok) {
    throw new ErrorApi(subida?.status ?? 0, "El almacenamiento rechazó la subida. Comprueba el archivo e inténtalo de nuevo.");
  }
  const { docId } = await llamar<{ docId: string }>("POST", `/expedientes/${expId}/revisiones`, { llave, modo, reqId });
  for (let i = 0; i < 40; i++) {
    await new Promise((res) => setTimeout(res, 2500));
    const rev = await llamar<{ estado: string; cumple?: boolean; motivo?: string; guia?: string }>(
      "GET", `/expedientes/${expId}/revisiones/${docId}`);
    if (rev.estado !== "PROCESANDO") return rev;
  }
  throw new ErrorApi(504, "La revisión está tardando. Vuelve en un momento a tu trámite.");
}
