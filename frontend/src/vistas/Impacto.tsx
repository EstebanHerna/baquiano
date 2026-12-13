import { useEffect, useMemo, useState } from "react";
import { impacto, tramites } from "../api";
import type { Vista } from "../App";

type Fila = { tramiteId: string; mes: string; iniciados?: number; radicados?: number; completados?: number; inactivos?: number; plazos_vencidos?: number };
type Totales = { iniciados: number; radicados: number; completados: number; inactivos: number; vencidos: number };

const CERO: Totales = { iniciados: 0, radicados: 0, completados: 0, inactivos: 0, vencidos: 0 };

function sumar(filas: Fila[]): Totales {
  return filas.reduce(
    (t, f) => ({
      iniciados: t.iniciados + Number(f.iniciados ?? 0),
      radicados: t.radicados + Number(f.radicados ?? 0),
      completados: t.completados + Number(f.completados ?? 0),
      inactivos: t.inactivos + Number(f.inactivos ?? 0),
      vencidos: t.vencidos + Number(f.plazos_vencidos ?? 0),
    }),
    CERO,
  );
}

const n = (x: number) => x.toLocaleString("es-CO");
const pct = (a: number, b: number) => (b > 0 ? Math.round((a / b) * 100) : 0);

export default function Impacto({ ir }: { ir: (v: Vista) => void }) {
  const [filas, setFilas] = useState<Fila[] | null>(null);
  const [nombres, setNombres] = useState<Record<string, string>>({});
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([impacto(), tramites()])
      .then(([m, t]) => {
        setFilas(m.metricas as Fila[]);
        setNombres(Object.fromEntries(t.tramites.map((x) => [x.id, x.nombre])));
      })
      .catch((e) => setError((e as Error).message));
  }, []);

  const mesActual = new Date().toISOString().slice(0, 7);
  const total = useMemo(() => sumar(filas ?? []), [filas]);
  const delMes = useMemo(() => sumar((filas ?? []).filter((f) => f.mes === mesActual)), [filas, mesActual]);
  const porTramite = useMemo(() => {
    const grupos: Record<string, Fila[]> = {};
    (filas ?? []).forEach((f) => (grupos[f.tramiteId] ??= []).push(f));
    return Object.entries(grupos)
      .map(([id, fs]) => ({ id, ...sumar(fs) }))
      .sort((a, b) => b.iniciados - a.iniciados);
  }, [filas]);

  const embudo = [
    { etiqueta: "Empezaron un trámite", valor: total.iniciados, ayuda: "Abrieron un expediente con Baquiano." },
    { etiqueta: "Llegaron a radicar", valor: total.radicados, ayuda: "Entregaron su solicitud a la entidad." },
    { etiqueta: "Terminaron", valor: total.completados, ayuda: "Recibieron respuesta y cerraron el trámite." },
  ];
  const maximo = Math.max(total.iniciados, 1);

  return (
    <section className="impacto" aria-labelledby="titulo-impacto">
      <h1 id="titulo-impacto">Impacto</h1>
      <p className="entrada">
        Cuántas personas empiezan un trámite con Baquiano y cuántas lo terminan. Son cifras agregadas: no incluyen nombres,
        documentos ni nada que identifique a alguien.
      </p>

      {error && <p className="mensaje mensaje-error" role="alert">{error}</p>}
      {!filas && !error && <p className="nota" aria-busy="true">Cargando cifras…</p>}

      {filas && total.iniciados === 0 && (
        <div className="vacio">
          <h2>Todavía no hay trámites registrados</h2>
          <p>Las cifras aparecen apenas alguien con cuenta abre su primer expediente.</p>
          <button className="boton boton-principal" onClick={() => ir({ nombre: "conversar" })}>Empezar un trámite</button>
        </div>
      )}

      {filas && total.iniciados > 0 && (
        <>
          <p className="impacto-titular">
            <strong className="cifra">{pct(total.completados, total.iniciados)}%</strong> de los trámites acompañados ya
            terminaron. Este mes van <strong className="cifra">{n(delMes.iniciados)}</strong> iniciados y{" "}
            <strong className="cifra">{n(delMes.completados)}</strong> terminados.
          </p>

          <section className="bloque" aria-labelledby="titulo-embudo">
            <h2 id="titulo-embudo">De empezar a terminar</h2>
            <ol className="embudo">
              {embudo.map((e, i) => (
                <li key={e.etiqueta}>
                  <div className="embudo-cabeza">
                    <span className="embudo-etiqueta">{e.etiqueta}</span>
                    <span className="cifra embudo-valor">
                      {n(e.valor)}
                      {i > 0 && <span className="embudo-pct"> · {pct(e.valor, total.iniciados)}%</span>}
                    </span>
                  </div>
                  <div className="embudo-pista" aria-hidden="true">
                    <div className="embudo-barra" style={{ width: `${Math.max((e.valor / maximo) * 100, e.valor ? 2 : 0)}%` }} />
                  </div>
                  <p className="nota">{e.ayuda}</p>
                </li>
              ))}
            </ol>
            {(total.inactivos > 0 || total.vencidos > 0) && (
              <p className="nota">
                {n(total.inactivos)} quedaron en pausa (Baquiano les escribió para retomarlos) y en {n(total.vencidos)} la entidad
                no respondió dentro del plazo legal.
              </p>
            )}
          </section>

          <section className="bloque" aria-labelledby="titulo-por-tramite">
            <h2 id="titulo-por-tramite">Por trámite</h2>
            <div className="tabla-envoltura">
              <table className="tabla">
                <thead>
                  <tr>
                    <th scope="col">Trámite</th>
                    <th scope="col" className="num">Iniciados</th>
                    <th scope="col" className="num">Radicados</th>
                    <th scope="col" className="num">Terminados</th>
                  </tr>
                </thead>
                <tbody>
                  {porTramite.map((t) => (
                    <tr key={t.id}>
                      <th scope="row">{nombres[t.id] ?? t.id}</th>
                      <td className="num cifra">{n(t.iniciados)}</td>
                      <td className="num cifra">{n(t.radicados)}</td>
                      <td className="num cifra">{n(t.completados)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      <p className="nota pie-impacto-fuente">
        Las cifras salen en vivo de la base de datos de Baquiano (Amazon DynamoDB). Cada cambio de estado de un expediente suma
        un contador anónimo por trámite y por mes.
      </p>
    </section>
  );
}
