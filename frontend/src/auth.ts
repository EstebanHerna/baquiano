import { Amplify } from "aws-amplify";
import {
  confirmSignUp,
  fetchAuthSession,
  fetchUserAttributes,
  getCurrentUser,
  resendSignUpCode,
  signIn,
  signOut,
  signInWithRedirect,
  signUp,
} from "aws-amplify/auth";
import "aws-amplify/auth/enable-oauth-listener";
import { COGNITO_DOMAIN, USER_POOL_CLIENT_ID, USER_POOL_ID } from "./config";

export const googleDisponible = COGNITO_DOMAIN.length > 0;
const regreso = `${window.location.origin}/`;

Amplify.configure({
  Auth: {
    Cognito: {
      userPoolId: USER_POOL_ID,
      userPoolClientId: USER_POOL_CLIENT_ID,
      loginWith: {
        email: true,
        ...(googleDisponible && {
          oauth: {
            domain: COGNITO_DOMAIN,
            scopes: ["openid", "email", "profile"],
            redirectSignIn: [regreso],
            redirectSignOut: [regreso],
            responseType: "code" as const,
          },
        }),
      },
    },
  },
});

export async function entrarConGoogle() {
  await signInWithRedirect({ provider: "Google" });
}

export async function token(): Promise<string | null> {
  try {
    const s = await fetchAuthSession();
    return s.tokens?.idToken?.toString() ?? null;
  } catch {
    return null;
  }
}

export async function usuarioActual(): Promise<string | null> {
  try {
    const u = await getCurrentUser();
    if (u.signInDetails?.loginId) return u.signInDetails.loginId;
    const atributos = await fetchUserAttributes().catch(() => ({} as Record<string, string>));
    return (atributos as Record<string, string | undefined>).email ?? u.username;
  } catch {
    return null;
  }
}

export async function registrar(correo: string, clave: string) {
  return signUp({ username: correo, password: clave, options: { userAttributes: { email: correo } } });
}

export async function confirmar(correo: string, codigo: string) {
  return confirmSignUp({ username: correo, confirmationCode: codigo.trim() });
}

export async function reenviar(correo: string) {
  return resendSignUpCode({ username: correo });
}

export async function entrar(correo: string, clave: string) {
  return signIn({ username: correo, password: clave });
}

export async function salir() {
  await signOut();
}

const MENSAJES: Record<string, string> = {
  UsernameExistsException: "Ya hay una cuenta con ese correo. Entra con tu contraseña.",
  NotAuthorizedException: "Correo o contraseña incorrectos.",
  UserNotConfirmedException: "Falta confirmar tu correo con el código que te enviamos.",
  CodeMismatchException: "Ese código no coincide. Revisa el correo e inténtalo otra vez.",
  ExpiredCodeException: "El código venció. Pide uno nuevo.",
  InvalidPasswordException: "La contraseña necesita 8 caracteres o más, con mayúscula, minúscula, número y un símbolo.",
  LimitExceededException: "Demasiados intentos seguidos. Espera unos minutos.",
  UserAlreadyAuthenticatedException: "Ya tienes la sesión abierta.",
};

export function mensajeError(e: unknown): string {
  const nombre = (e as { name?: string })?.name ?? "";
  return MENSAJES[nombre] ?? "No pudimos completar esto. Revisa tu conexión e inténtalo de nuevo.";
}
