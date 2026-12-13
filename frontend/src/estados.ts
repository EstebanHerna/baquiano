export const ESTADOS: Record<string, { texto: string; ayuda: string; tono: "neutro" | "avance" | "alerta" | "listo" }> = {
  DIAGNOSTICO: { texto: "Entendiendo tu caso", ayuda: "Estamos viendo qué trámite es y qué necesitas.", tono: "neutro" },
  PREPARANDO: { texto: "Reuniendo papeles", ayuda: "Revisa la lista y sube fotos de lo que ya tienes.", tono: "avance" },
  LISTO: { texto: "Listo para ir", ayuda: "Tienes todo. Lleva tu kit a la ventanilla o radica en línea.", tono: "avance" },
  RADICADO: { texto: "Radicado, esperando respuesta", ayuda: "La entidad tiene un plazo legal para responder. Te avisamos.", tono: "avance" },
  RESPONDIDO: { texto: "Ya respondieron", ayuda: "Cuéntale a Baquiano qué te dijeron para ver si queda algo pendiente.", tono: "avance" },
  CERRADO: { texto: "Terminado", ayuda: "Este trámite quedó cerrado.", tono: "listo" },
  INACTIVO: { texto: "En pausa", ayuda: "Llevas tiempo sin avanzar. Retómalo cuando quieras; no empiezas de cero.", tono: "neutro" },
  PLAZO_VENCIDO: { texto: "Plazo vencido", ayuda: "La entidad no respondió a tiempo. Baquiano te ayuda con el siguiente paso.", tono: "alerta" },
};

export const ORDEN = ["DIAGNOSTICO", "PREPARANDO", "LISTO", "RADICADO", "RESPONDIDO", "CERRADO"];

export function fechaLarga(iso?: string) {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? `${iso}T12:00:00` : iso);
  return d.toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long" });
}

export function diasHasta(iso?: string): number | null {
  if (!iso) return null;
  const hoy = new Date();
  hoy.setHours(0, 0, 0, 0);
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`);
  return Math.round((d.getTime() - hoy.getTime()) / 86_400_000);
}
