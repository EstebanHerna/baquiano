import { useState, type FormEvent } from "react";
import { confirmar, entrar, mensajeError, reenviar, registrar } from "../auth";

type Paso = "entrar" | "registro" | "codigo";

export default function Acceso({ alEntrar }: { alEntrar: (correo: string) => void }) {
  const [paso, setPaso] = useState<Paso>("entrar");
  const [correo, setCorreo] = useState("");
  const [clave, setClave] = useState("");
  const [codigo, setCodigo] = useState("");
  const [error, setError] = useState("");
  const [aviso, setAviso] = useState("");
  const [ocupado, setOcupado] = useState(false);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    setError("");
    setAviso("");
    setOcupado(true);
    const c = correo.trim().toLowerCase();
    try {
      if (paso === "registro") {
        await registrar(c, clave);
        setPaso("codigo");
        setAviso(`Te enviamos un código a ${c}. Puede tardar un par de minutos; revisa también no deseados.`);
      } else if (paso === "codigo") {
        await confirmar(c, codigo);
        await entrar(c, clave);
        alEntrar(c);
      } else {
        const r = await entrar(c, clave);
        if (r.nextStep.signInStep === "CONFIRM_SIGN_UP") {
          await reenviar(c);
          setPaso("codigo");
          setAviso("Falta confirmar tu correo. Te enviamos un código nuevo.");
        } else {
          alEntrar(c);
        }
      }
    } catch (err) {
      const nombre = (err as { name?: string })?.name;
      if (nombre === "UserNotConfirmedException") {
        await reenviar(c).catch(() => undefined);
        setPaso("codigo");
        setAviso("Falta confirmar tu correo. Te enviamos un código nuevo.");
      } else {
        setError(mensajeError(err));
      }
    } finally {
      setOcupado(false);
    }
  }

  const titulos: Record<Paso, string> = {
    entrar: "Entra a tu cuenta",
    registro: "Crea tu cuenta",
    codigo: "Confirma tu correo",
  };

  return (
    <section className="acceso" aria-labelledby="titulo-acceso">
      <h1 id="titulo-acceso">{titulos[paso]}</h1>
      <p className="entrada">
        {paso === "codigo"
          ? "Escribe el código de 6 números que llegó a tu correo."
          : "Con tu cuenta guardamos dónde quedaste en cada trámite y te avisamos antes de que venzan los plazos."}
      </p>

      <form onSubmit={enviar} className="formulario" noValidate>
        {paso !== "codigo" && (
          <>
            <label className="campo">
              <span>Correo electrónico</span>
              <input type="email" autoComplete="email" inputMode="email" required value={correo}
                onChange={(e) => setCorreo(e.target.value)} />
            </label>
            <label className="campo">
              <span>Contraseña</span>
              <input type="password" required minLength={8} value={clave}
                autoComplete={paso === "registro" ? "new-password" : "current-password"}
                onChange={(e) => setClave(e.target.value)} aria-describedby={paso === "registro" ? "ayuda-clave" : undefined} />
              {paso === "registro" && (
                <small id="ayuda-clave">Mínimo 8 caracteres, con mayúscula, minúscula, número y un símbolo como ! o #.</small>
              )}
            </label>
          </>
        )}
        {paso === "codigo" && (
          <label className="campo">
            <span>Código</span>
            <input inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]*" maxLength={6} required value={codigo}
              onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ""))} className="campo-codigo" />
          </label>
        )}

        {aviso && <p className="mensaje mensaje-info" role="status">{aviso}</p>}
        {error && <p className="mensaje mensaje-error" role="alert">{error}</p>}

        <button className="boton boton-principal" disabled={ocupado} aria-busy={ocupado}>
          {ocupado ? "Un momento…" : paso === "registro" ? "Crear cuenta" : paso === "codigo" ? "Confirmar y entrar" : "Entrar"}
        </button>
      </form>

      <div className="acceso-alterno">
        {paso === "entrar" && (
          <button className="enlace" onClick={() => { setPaso("registro"); setError(""); }}>
            ¿No tienes cuenta? Créala aquí
          </button>
        )}
        {paso === "registro" && (
          <button className="enlace" onClick={() => { setPaso("entrar"); setError(""); }}>
            Ya tengo cuenta
          </button>
        )}
        {paso === "codigo" && (
          <button className="enlace" disabled={ocupado}
            onClick={() => reenviar(correo.trim().toLowerCase()).then(() => setAviso("Código reenviado.")).catch((e) => setError(mensajeError(e)))}>
            No me llegó, enviar otro código
          </button>
        )}
      </div>
    </section>
  );
}
