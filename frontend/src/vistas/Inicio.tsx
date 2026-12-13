import { useEffect, useState } from "react";
import { ArrowRight, FileCheck2, CalendarClock, Printer, PenLine } from "lucide-react";
import { impacto } from "../api";
import type { Vista } from "../App";

const PASOS = [
  { icono: FileCheck2, titulo: "Revisa tus papeles", texto: "Le tomas foto a un documento y te dice si sirve, si está vencido o qué le falta." },
  { icono: Printer, titulo: "Arma tu kit para la ventanilla", texto: "Una hoja con todo lo que debes llevar, para imprimir o mostrar en el celular." },
  { icono: PenLine, titulo: "Redacta el derecho de petición", texto: "Tú cuentas el problema y queda listo el escrito. Tus datos se ponen al final, fuera de la inteligencia artificial." },
  { icono: CalendarClock, titulo: "Cuenta los días por ti", texto: "Calcula el plazo legal de respuesta con los festivos de Colombia y te avisa antes de que venza." },
];

export default function Inicio({ ir }: { ir: (v: Vista) => void }) {
  const [acompanados, setAcompanados] = useState<number | null>(null);

  useEffect(() => {
    impacto()
      .then(({ metricas }) => setAcompanados(metricas.reduce((s, m) => s + Number(m.iniciados ?? 0), 0)))
      .catch(() => setAcompanados(null));
  }, []);

  return (
    <div className="inicio">
      <section className="portada" aria-labelledby="titulo-portada">
        <h1 id="titulo-portada">Terminemos tu trámite, paso a paso.</h1>
        <p className="entrada">
          Baquiano te dice qué llevar, a dónde ir y qué sigue. Recuerda dónde quedaste, así que no empiezas de cero cada vez.
        </p>
        <div className="acciones">
          <button className="boton boton-principal" onClick={() => ir({ nombre: "conversar" })}>
            Empezar ahora
            <ArrowRight aria-hidden="true" size={22} />
          </button>
          <button className="boton boton-secundario" onClick={() => ir({ nombre: "acceso" })}>
            Crear cuenta para guardar mi avance
          </button>
        </div>
        <p className="nota">Puedes probar sin cuenta. Con cuenta guardamos tu expediente y te avisamos los plazos.</p>
      </section>

      <section aria-labelledby="titulo-que-hace" className="bloque">
        <h2 id="titulo-que-hace">Lo que hace por ti</h2>
        <ul className="lista-funciones">
          {PASOS.map((p) => (
            <li key={p.titulo}>
              <p.icono aria-hidden="true" className="lista-icono" size={28} strokeWidth={1.75} />
              <div>
                <h3>{p.titulo}</h3>
                <p>{p.texto}</p>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="titulo-limites" className="bloque bloque-aviso">
        <h2 id="titulo-limites">Un apoyo, no un reemplazo</h2>
        <p>
          Baquiano no radica por ti, no pide tus contraseñas y no recibe pagos. La ventanilla y las líneas de atención siguen siendo
          el camino oficial; aquí llegas a ellas preparado. En Bogotá también puedes llamar a la Línea 195.
        </p>
      </section>

      {acompanados !== null && acompanados > 0 && (
        <p className="pie-impacto">
          Este mes Baquiano ha acompañado <strong>{acompanados.toLocaleString("es-CO")}</strong>{" "}
          {acompanados === 1 ? "trámite" : "trámites"}.
        </p>
      )}
    </div>
  );
}
