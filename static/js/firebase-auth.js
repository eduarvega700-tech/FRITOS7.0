
import { initializeApp } from "https://www.gstatic.com/firebasejs/13.4.0/firebase-app.js";

import {
    getAuth,
    GoogleAuthProvider,
    OAuthProvider,
    RecaptchaVerifier,
    signInWithPopup,
    linkWithPopup,
    signInWithPhoneNumber,
    signOut
} from "https://www.gstatic.com/firebasejs/13.4.0/firebase-auth.js";


/* ============================================================
   1. CONFIGURACIÓN DE FIREBASE
============================================================ */

const firebaseConfig = {
    apiKey: "AIzaSyDulLsiZQeN0gtIYGmMH6z8ifXA72Y5Z0g",
    authDomain: "fritos-techs.firebaseapp.com",
    projectId: "fritos-techs",
    storageBucket: "fritos-techs.firebasestorage.app",
    messagingSenderId: "224503969285",
    appId: "1:224503969285:web:8f68c0d7828161a21dce6"
};

const app = initializeApp(firebaseConfig);
const auth = getAuth(app);


/* ============================================================
   2. ESPERAR A QUE FIREBASE RESTAURE LA SESIÓN
============================================================ */

async function obtenerUsuarioFirebase() {
    await auth.authStateReady();
    return auth.currentUser;
}


/* ============================================================
   3. PROVEEDORES
============================================================ */

const proveedorGoogle = new GoogleAuthProvider();

proveedorGoogle.setCustomParameters({
    prompt: "select_account"
});

const proveedorApple = new OAuthProvider("apple.com");

proveedorApple.addScope("email");
proveedorApple.addScope("name");


/* ============================================================
   4. ELEMENTOS HTML
============================================================ */

const contenedor = document.getElementById("firebase-auth");

const btnVincularGoogle = document.getElementById(
    "btn-vincular-google"
);

const btnVincularApple = document.getElementById(
    "btn-vincular-apple"
);

const btnGoogle = document.getElementById("btn-google");
const btnApple = document.getElementById("btn-apple");

const btnEnviarSMS = document.getElementById("btn-enviar-sms");
const btnVerificarSMS = document.getElementById("btn-verificar-sms");

const telefonoInput = document.getElementById("telefono-firebase");
const codigoInput = document.getElementById("codigo-sms");

const zonaSMS = document.getElementById("verificacion-sms");

let mensaje = document.getElementById("firebase-mensaje");

if (!mensaje && (btnVincularGoogle || btnVincularApple)) {

    mensaje = document.createElement("div");

    mensaje.id = "firebase-mensaje";
    mensaje.className = "firebase-mensaje";

    mensaje.setAttribute("role", "status");
    mensaje.setAttribute("aria-live", "polite");

    mensaje.hidden = true;

    const botonReferencia = btnVincularGoogle || btnVincularApple;

    botonReferencia.insertAdjacentElement("afterend", mensaje);
}


/* ============================================================
   5. CONFIGURACIÓN DEL SERVIDOR
============================================================ */

const urlServidor = contenedor?.dataset.url || "";

const urlVincularGoogle =
    btnVincularGoogle?.dataset.linkUrl ||
    contenedor?.dataset.linkGoogleUrl ||
    contenedor?.dataset.linkUrl ||
    "";

const urlVincularApple =
    btnVincularApple?.dataset.linkUrl ||
    contenedor?.dataset.linkAppleUrl ||
    "";

const csrfToken =
    contenedor?.dataset.csrf ||
    btnVincularGoogle?.dataset.csrf ||
    btnVincularApple?.dataset.csrf ||
    "";

let confirmacionSMS = null;
let recaptchaVerifier = null;


/* ============================================================
   6. MENSAJES
============================================================ */

function mostrarMensaje(texto, tipo = "error") {

    if (!mensaje) {
        console.log(texto);
        return;
    }

    mensaje.textContent = texto;

    mensaje.className = `firebase-mensaje firebase-mensaje--${tipo}`;

    mensaje.hidden = false;
}


/* ============================================================
   7. CONTROL DE BOTONES
============================================================ */

function bloquearBoton(boton, estado) {

    if (boton) {
        boton.disabled = estado;
    }
}


/* ============================================================
   8. ENVIAR TOKEN PARA INICIAR SESIÓN
============================================================ */

async function enviarTokenAFirebase(usuarioFirebase) {

    try {

        if (!urlServidor || !csrfToken) {
            throw new Error(
                "Falta la configuración de seguridad del formulario."
            );
        }

        if (!usuarioFirebase) {
            throw new Error(
                "No se recibió un usuario válido de Firebase."
            );
        }

        const idToken = await usuarioFirebase.getIdToken();

        let nombre = usuarioFirebase.displayName || "";

        if (!nombre.trim()) {

            nombre = window.prompt(
                "Escribe tu nombre completo:"
            ) || "";
        }

        if (!nombre.trim()) {
            throw new Error(
                "Debes ingresar tu nombre para continuar."
            );
        }

        const respuesta = await fetch(urlServidor, {

            method: "POST",

            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken
            },

            credentials: "same-origin",

            body: JSON.stringify({
                idToken,
                nombre: nombre.trim()
            })
        });

        const datos = await respuesta.json().catch(() => ({}));

        if (!respuesta.ok || !datos.ok) {
            throw new Error(
                datos.mensaje || "No fue posible iniciar sesión."
            );
        }

        if (
            typeof datos.redirect !== "string" ||
            !datos.redirect.trim()
        ) {
            throw new Error(
                "El servidor no devolvió una dirección de destino."
            );
        }

        window.location.href = datos.redirect;

    } catch (error) {

        console.error("Error al autenticar con Firebase:", error);

        await signOut(auth).catch(() => {});

        mostrarMensaje(
            error.message ||
            "Ocurrió un error durante la autenticación."
        );
    }
}


/* ============================================================
   9. CONFIRMAR VINCULACIÓN CON EL SERVIDOR
============================================================ */

async function confirmarVinculacion(
    usuarioFirebase,
    urlVinculacion
) {

    if (!usuarioFirebase) {
        throw new Error(
            "No se encontró una identidad Firebase válida."
        );
    }

    if (!urlVinculacion || !csrfToken) {
        throw new Error(
            "Falta configurar la dirección de vinculación o el token de seguridad."
        );
    }

    const idToken = await usuarioFirebase.getIdToken(true);

    const respuesta = await fetch(urlVinculacion, {

        method: "POST",

        headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": csrfToken
        },

        credentials: "same-origin",

        body: JSON.stringify({
            idToken
        })
    });

    const datos = await respuesta.json().catch(() => ({}));

    if (!respuesta.ok || !datos.ok) {
        throw new Error(
            datos.mensaje || "No se pudo confirmar la vinculación."
        );
    }

    return datos;
}


/* ============================================================
   10. VINCULAR GOOGLE A UNA CUENTA EXISTENTE
============================================================ */

if (btnVincularGoogle) {

    btnVincularGoogle.addEventListener("click", async () => {

        bloquearBoton(btnVincularGoogle, true);

        let teniaSesionFirebase = false;

        try {

            if (!urlVincularGoogle || !csrfToken) {
                throw new Error(
                    "Falta configurar la dirección de vinculación de Google."
                );
            }

            mostrarMensaje(
                "Conectando con Google...",
                "info"
            );

            // Esperar a que Firebase restaure la sesión.
            let usuarioFirebase = await obtenerUsuarioFirebase();

            teniaSesionFirebase = Boolean(usuarioFirebase);

            if (usuarioFirebase) {

                // Comprobar si Google ya está vinculado.
                const googleVinculado = usuarioFirebase.providerData.some(
                    proveedor => proveedor.providerId === "google.com"
                );

                if (!googleVinculado) {

                    // Vincular Google a la identidad Firebase existente.
                    const resultado = await linkWithPopup(
                        usuarioFirebase,
                        proveedorGoogle
                    );

                    usuarioFirebase = resultado.user;
                }

            } else {

                // Primera vinculación:
                // el servidor comprobará que el correo de Google
                // coincide con el correo de la cuenta FRITOS TECH.
                const resultado = await signInWithPopup(
                    auth,
                    proveedorGoogle
                );

                usuarioFirebase = resultado.user;
            }

            const datos = await confirmarVinculacion(
                usuarioFirebase,
                urlVincularGoogle
            );

            mostrarMensaje(
                datos.mensaje ||
                "Tu cuenta de Google quedó vinculada correctamente.",
                "exito"
            );

            // Conservamos la sesión Firebase.

        } catch (error) {

            console.error("Error al vincular Google:", error);

            // Si se inició una sesión Firebase nueva para intentar
            // la primera vinculación y el servidor la rechazó,
            // cerramos esa sesión para evitar conservar una identidad
            // que no quedó asociada a la cuenta de FRITOS TECH.
            if (!teniaSesionFirebase) {
                await signOut(auth).catch(() => {});
            }

            mostrarMensaje(
                error.message ||
                "No se pudo vincular Google. Inténtalo nuevamente."
            );

        } finally {

            bloquearBoton(btnVincularGoogle, false);
        }
    });
}


/* ============================================================
   11. VINCULAR APPLE A LA MISMA IDENTIDAD FIREBASE
============================================================ */

if (btnVincularApple) {

    btnVincularApple.addEventListener("click", async () => {

        bloquearBoton(btnVincularApple, true);

        try {

            if (!urlVincularApple || !csrfToken) {
                throw new Error(
                    "Falta configurar la dirección de vinculación de Apple."
                );
            }

            // Esperar a que Firebase restaure la sesión.
            let usuarioFirebase = await obtenerUsuarioFirebase();

            if (!usuarioFirebase) {
                throw new Error(
                    "Primero debes vincular Google a tu cuenta. " +
                    "Después podrás conectar Apple a esa misma identidad."
                );
            }

            mostrarMensaje(
                "Conectando Apple con tu cuenta...",
                "info"
            );

            // Comprobar si Apple ya está vinculado.
            const appleVinculado = usuarioFirebase.providerData.some(
                proveedor => proveedor.providerId === "apple.com"
            );

            if (!appleVinculado) {

                // Apple se vincula a la misma identidad Firebase.
                const resultado = await linkWithPopup(
                    usuarioFirebase,
                    proveedorApple
                );

                usuarioFirebase = resultado.user;
            }

            const datos = await confirmarVinculacion(
                usuarioFirebase,
                urlVincularApple
            );

            mostrarMensaje(
                datos.mensaje ||
                "Apple quedó vinculado correctamente a tu cuenta.",
                "exito"
            );

            // Conservamos la sesión Firebase.

        } catch (error) {

            console.error("Error al vincular Apple:", error);

            mostrarMensaje(
                error.message ||
                "No se pudo vincular Apple. Inténtalo nuevamente."
            );

        } finally {

            bloquearBoton(btnVincularApple, false);
        }
    });
}


/* ============================================================
   12. INICIO DE SESIÓN CON GOOGLE
============================================================ */

if (btnGoogle) {

    btnGoogle.addEventListener("click", async () => {

        bloquearBoton(btnGoogle, true);

        try {

            const resultado = await signInWithPopup(
                auth,
                proveedorGoogle
            );

            await enviarTokenAFirebase(resultado.user);

        } catch (error) {

            console.error("Error con Google:", error);

            mostrarMensaje(
                error.message ||
                "No se pudo iniciar sesión con Google. Inténtalo nuevamente."
            );

            await signOut(auth).catch(() => {});

        } finally {

            bloquearBoton(btnGoogle, false);
        }
    });
}


/* ============================================================
   13. INICIO DE SESIÓN CON APPLE
============================================================ */

if (btnApple) {

    btnApple.addEventListener("click", async () => {

        bloquearBoton(btnApple, true);

        try {

            const resultado = await signInWithPopup(
                auth,
                proveedorApple
            );

            await enviarTokenAFirebase(resultado.user);

        } catch (error) {

            console.error("Error con Apple:", error);

            mostrarMensaje(
                error.message ||
                "No se pudo iniciar sesión con Apple. Inténtalo nuevamente."
            );

            await signOut(auth).catch(() => {});

        } finally {

            bloquearBoton(btnApple, false);
        }
    });
}


/* ============================================================
   14. CONFIGURAR RECAPTCHA
============================================================ */

function configurarRecaptcha() {

    if (recaptchaVerifier) {
        return recaptchaVerifier;
    }

    const contenedorRecaptcha = document.getElementById(
        "recaptcha-container"
    );

    if (!contenedorRecaptcha) {
        throw new Error(
            "No se encontró el contenedor de reCAPTCHA."
        );
    }

    recaptchaVerifier = new RecaptchaVerifier(
        auth,
        "recaptcha-container",
        {
            size: "normal",

            callback: () => {
                mostrarMensaje(
                    "Verificación completada.",
                    "exito"
                );
            },

            "expired-callback": () => {
                mostrarMensaje(
                    "La verificación expiró. Inténtalo nuevamente."
                );
            }
        }
    );

    return recaptchaVerifier;
}


/* ============================================================
   15. ENVIAR CÓDIGO SMS
============================================================ */

if (btnEnviarSMS) {

    btnEnviarSMS.addEventListener("click", async () => {

        bloquearBoton(btnEnviarSMS, true);

        try {

            if (!telefonoInput) {
                throw new Error(
                    "No se encontró el campo del teléfono."
                );
            }

            const telefono = telefonoInput.value.trim();

            const formatoTelefono = /^\+[1-9]\d{7,14}$/;

            if (!formatoTelefono.test(telefono)) {
                throw new Error(
                    "Escribe un teléfono válido con código de país. Ejemplo: +573001234567"
                );
            }

            const verifier = configurarRecaptcha();

            confirmacionSMS = await signInWithPhoneNumber(
                auth,
                telefono,
                verifier
            );

            if (zonaSMS) {
                zonaSMS.hidden = false;
            }

            mostrarMensaje(
                "Te enviamos un código SMS. Revisa tu teléfono.",
                "exito"
            );

        } catch (error) {

            console.error("Error enviando SMS:", error);

            mostrarMensaje(
                error.message ||
                "No se pudo enviar el código SMS."
            );

            confirmacionSMS = null;

            if (recaptchaVerifier) {
                recaptchaVerifier.clear();
                recaptchaVerifier = null;
            }

        } finally {

            bloquearBoton(btnEnviarSMS, false);
        }
    });
}


/* ============================================================
   16. VERIFICAR CÓDIGO SMS
============================================================ */

if (btnVerificarSMS) {

    btnVerificarSMS.addEventListener("click", async () => {

        bloquearBoton(btnVerificarSMS, true);

        try {

            if (!codigoInput) {
                throw new Error(
                    "No se encontró el campo del código SMS."
                );
            }

            if (!confirmacionSMS) {
                throw new Error(
                    "Primero debes solicitar el código de verificación."
                );
            }

            const codigo = codigoInput.value.trim();

            if (!/^\d{6}$/.test(codigo)) {
                throw new Error(
                    "El código debe contener exactamente 6 números."
                );
            }

            const resultado = await confirmacionSMS.confirm(codigo);

            if (!resultado.user) {
                throw new Error(
                    "No se pudo verificar el usuario."
                );
            }

            await enviarTokenAFirebase(resultado.user);

        } catch (error) {

            console.error("Error verificando SMS:", error);

            mostrarMensaje(
                error.message ||
                "El código SMS no es válido."
            );

        } finally {

            bloquearBoton(btnVerificarSMS, false);
        }
    });
}
