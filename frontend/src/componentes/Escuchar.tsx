import { useRef, useState } from "react";
import { Loader2, Square, Volume2 } from "lucide-react";
import { voz } from "../api";

export default function Escuchar({ texto }: { texto: string }) {
  const [estado, setEstado] = useState<"quieto" | "cargando" | "sonando">("quieto");
  const audio = useRef<HTMLAudioElement | null>(null);

  async function alternar() {
    if (estado === "sonando") {
      audio.current?.pause();
      setEstado("quieto");
      return;
    }
    setEstado("cargando");
    try {
      const { url } = await voz(texto);
      const a = new Audio(url);
      audio.current = a;
      a.onended = () => setEstado("quieto");
      await a.play();
      setEstado("sonando");
    } catch {
      // Respaldo: voz del navegador si Polly no responde.
      if ("speechSynthesis" in window) {
        const u = new SpeechSynthesisUtterance(texto);
        u.lang = "es-CO";
        u.onend = () => setEstado("quieto");
        speechSynthesis.speak(u);
        setEstado("sonando");
      } else {
        setEstado("quieto");
      }
    }
  }

  const Icono = estado === "cargando" ? Loader2 : estado === "sonando" ? Square : Volume2;
  return (
    <button className="boton-icono" onClick={alternar} aria-label={estado === "sonando" ? "Detener lectura" : "Escuchar esta respuesta"}>
      <Icono aria-hidden="true" size={20} className={estado === "cargando" ? "girando" : undefined} />
      <span>{estado === "sonando" ? "Detener" : "Escuchar"}</span>
    </button>
  );
}
