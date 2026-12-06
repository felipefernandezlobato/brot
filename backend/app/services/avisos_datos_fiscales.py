"""El correo que le pide al cliente que cargue sus datos fiscales.

**Sin token de un solo uso**, a diferencia de `acceso_cliente`: el enlace va a
`/cliente/cuenta`, donde el cliente entra con la contrasena que ya tiene. Un
token sirve para PONER una contrasena, no para rellenar un formulario -- y el
endpoint que manda esto exige que el cliente ya tenga acceso, justamente para
que el enlace no lo deje frente a un login que no puede pasar.

Recibe dos strings y no un `ClienteB2B`: no depende de que la sesion siga viva.
"""

from app.services.email import app_url, enviar_email


def pedir_datos_fiscales(email: str, nombre: str) -> bool:
    """Devuelve si el correo salio. `enviar_email` nunca lanza.

    No comprueba que haya email: el endpoint ya responde 422 sin el, y una
    guarda que no se puede alcanzar solo hace creer que si.
    """
    cuerpo = f"""Hola {nombre},

Estamos poniendo al dia la facturacion y nos faltan tus datos fiscales.

Podes cargarlos vos mismo desde tu cuenta, son dos minutos:

{app_url()}/cliente/cuenta

Lo que necesitamos es:

  - Razon social (el nombre legal, si es distinto del comercial)
  - CUIT
  - Condicion frente al IVA
  - Domicilio fiscal, si no es el mismo al que te llevamos el pedido

Sin eso no podemos emitirte la factura. Si algo no te cierra o preferis
pasarnoslos por otro lado, respondenos este correo y lo cargamos nosotros.

Gracias,
BROT La Panaderia
"""
    return enviar_email(email, "Nos faltan tus datos para facturarte", cuerpo)
