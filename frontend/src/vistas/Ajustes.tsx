import { useState } from "react";
import { borrarCuenta, guardarPerfil } from "../api";
import type { Tamano, Vista } from "../App";

type Props = {
  correo: string | null;
  tamano: Tamano;
  setTamano: (t: Tamano) => void;
  lecturaFacil: boolean;
  setLecturaFacil: (v: boolean) => void;
  alSalir: () => void;
  ir: (v: Vista) => void;
};

const OPCIONES: { valor: Tamano; etiqueta: string }[] = [
  { valor: "normal", etiqueta: "Normal" },
  { valor: "grande", etiqueta: "Grande" },
  { valor: "muy-grande", etiqueta: "Muy grande" },
];

export default function Ajustes({ correo, tamano, setTamano, lecturaFacil, setLecturaFacil, alSalir, ir }: Props) {
  const [confirmando, setConfirmando] = useState(false);
  const [estado, setEstado] = useState("");

  function cambiarFacil(v: boolean) {
    setLecturaFacil(v);
    if (correo) guardarPerfil(v ? ["lectura-facil"] : []).catch(() => undefined);
  }

  async function borrar() {
    setEstado("Borrando…");
    try {
      const r = await borrarCuenta();
      setEstado(`Borramos ${r.borrados.registros} registros y ${r.borrados.archivos} archivos.`);
      setTimeout(alSalir, 2500);
    } catch (e) {
      setEstado((e as Error).message);
    }
  }

  return (
    <section className="ajustes" aria-labelledby="titulo-ajustes">
      <h1 id="titulo-ajustes">Ajustes</h1>

      <fieldset className="grupo">
        <legend>Tamaño de la letra</legend>
        <div className="segmentado">
          {OPCIONES.map((o) => (
            <label key={o.valor} className={tamano === o.valor ? "activo" : ""}>
              <input type="radio" name="tamano" value={o.valor} checked={tamano === o.valor} onChange={() => setTamano(o.valor)} />
              <span>{o.etiqueta}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className="grupo">
        <legend>Forma de las respuestas</legend>
        <label className="interruptor">
          <input type="checkbox" checked={lecturaFacil} onChange={(e) => cambiarFacil(e.target.checked)} />
          <span>
            <strong>Lectura fácil</strong>
            <small>Frases cortas y palabras de todos los días.</small>
          </span>
        </label>
      </fieldset>

      {correo ? (
        <div className="grupo">
          <h2>Tu cuenta</h2>
          <p>Entraste como <strong>{correo}</strong>.</p>
          <button className="boton boton-secundario" onClick={alSalir}>Cerrar sesión</button>

          <h2 className="peligro-titulo">Borrar mis datos</h2>
          <p>Elimina tus expedientes, documentos generados y recordatorios. No se puede deshacer.</p>
          {!confirmando ? (
            <button className="boton boton-peligro" onClick={() => setConfirmando(true)}>Borrar todo</button>
          ) : (
            <div className="confirmar-peligro" role="group" aria-label="Confirmar borrado">
              <p><strong>¿Seguro?</strong> Se borra todo lo que Baquiano guardó de ti.</p>
              <button className="boton boton-peligro" onClick={borrar}>Sí, borrar todo</button>
              <button className="boton boton-secundario" onClick={() => setConfirmando(false)}>Cancelar</button>
            </div>
          )}
          {estado && <p className="mensaje mensaje-info" role="status">{estado}</p>}
        </div>
      ) : (
        <div className="grupo">
          <h2>Guarda tu avance</h2>
          <p>Con una cuenta, Baquiano recuerda en qué vas y te avisa antes de que venzan los plazos.</p>
          <button className="boton boton-principal" onClick={() => ir({ nombre: "acceso" })}>Crear cuenta o entrar</button>
        </div>
      )}

      <p className="nota">
        Baquiano usa solo información pública y no reemplaza la asesoría de un abogado ni la atención de la entidad.
        Proyecto del Hackathon AWS desde Cero de Código Facilito.
      </p>
    </section>
  );
}
