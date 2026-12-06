# Que el cliente cargue sus propios datos fiscales

**Fecha:** 2026-12-06
**Estado:** propuesto

## Intención y porqué

La factura de `/entregas` (shipped 2026-12-05) imprime como receptor los datos
del `ClienteB2B`: nombre, domicilio, CUIT y condición frente al IVA. Las dos
columnas fiscales se crearon ese día y **están vacías en los siete clientes**.
Sin ellas no se le puede mandar una factura a nadie.

Cargarlas a mano no es el trabajo —son cuatro clientes reales alcanzables— **el
trabajo es que BROT no tiene ese dato y el cliente sí**. Pedirlo por WhatsApp y
transcribirlo es el mismo viaje con un paso más donde equivocarse. Así que el
cliente los carga él, desde el portal, y el obrador le manda un correo
pidiéndoselo.

### Estado medido en producción (2026-12-06)

| cliente | entregas | correo | portal | CUIT | cond. IVA | dirección |
|---|---|---|---|---|---|---|
| Creme | 21 | sí | sí | — | — | sí |
| Olula | 18 | sí | sí | — | — | **no** |
| Frambuesa | 14 | **no** | no | — | — | no |
| Bodega Iaccarini | 5 | **no** | no | — | — | no |
| Salvador Market | 3 | sí | sí | — | — | sí |
| Olula West | 0 | sí | sí | — | — | sí |
| Felipe Prueba | 0 | sí | sí | — | — | sí |

Cuatro clientes reales con portal (Creme, Olula, Salvador Market, Olula West)
más la cuenta de prueba de Felipe. Frambuesa y Bodega Iaccarini **no tienen
correo cargado**: quedan fuera por construcción.

## Objetivos

1. El cliente puede editar sus datos fiscales desde `/cliente/cuenta`.
2. El obrador dispara, con un botón, un correo pidiéndoselo.
3. La factura imprime la **razón social legal**, no el apodo interno.
4. Un CUIT mal tipeado se rechaza al guardarlo.

## No objetivos

- **Los dos clientes sin correo.** Frambuesa y Bodega Iaccarini se cargan a
  mano desde `/entregas/clientes`, que ya se puede. Conseguirles el correo e
  invitarlos es un trámite aparte que ya tiene endpoint (`/invitar`).
- **Obligar a tener los datos para poder pedir.** Un pedido no se bloquea por
  esto. La factura ya avisa cuando falta (`advertencias.receptor_sin_cuit`).
- **Cambiar el tipo de comprobante (A/B) según la condición del receptor.** Ver
  "Lo que queda para después".
- **Que el cliente edite su correo.** Es su identidad de login y cambiarlo por
  su cuenta abre un camino de apropiación de cuenta que no hace falta hoy.

## Anti-objetivos

Cosas que harían fracasar esto aunque funcione:

- **Que el cliente pueda cambiar su `nombre`.** Ese campo es el apodo con el
  que el obrador lo conoce ("Creme", "Olula") y está **congelado dentro de los
  `referencia_origen` de sus 21 entregas** (`entrega_b2b:{id}:{nombre}`), en los
  informes y en la ficha de cuenta. Es exactamente la deriva contra la que ya se
  decidió en la fusión de Creme (CLAUDE.md, 2026-10-20: *"El `nombre` se deja
  como estaba... renombrar deja el histórico diciendo una cosa y lo nuevo
  otra"*). Si el cliente lo edita, `/entregas` empieza a decir "Cremé heladería
  y pastelería S.R.L." donde el panadero dice Creme.
- **Dos listas de condiciones frente al IVA.** Hoy `CONDICIONES_IVA` vive solo
  en `frontend/src/app/entregas/clientes/page.tsx`. Añadir una segunda copia en
  el portal es literalmente el fallo de `EstadoPedidoBadge` otra vez (CLAUDE.md,
  2026-10-20): dos copias, una con la lista equivocada, rota en vivo.

## Restricciones

- **El repo es público.** Nada de datos de clientes ni de direcciones de correo
  escritas en el código. El destino del correo sale del propio `cliente.email`.
- `SessionLocal` es `autoflush=False`.
- Vercel y Render despliegan por separado: durante la ventana, un frontend viejo
  habla con un backend nuevo. Campos nuevos opcionales, nunca obligatorios.
- La cabeza de Alembic es `d8f3a61c04b7`.
- `services/email.py` no estalla sin configurar: deja aviso en el log y sigue.

## Enfoques considerados

**A. Columna `razon_social` aparte; el `nombre` no se toca. ← elegido**
El cliente edita razón social, CUIT, condición IVA, domicilio y teléfono. La
factura imprime `razon_social or nombre`. Las pantallas del obrador siguen
usando `nombre`.
*A favor:* resuelve el problema real —el nombre legal no es el apodo— sin tocar
el invariante de nombres. *En contra:* una columna y una migración más.

**B. Que el cliente edite el `nombre` directamente.**
Sin columna nueva. *Descartado:* es el anti-objetivo de arriba. Rompe el
histórico y contradice una decisión ya tomada.

**C. Solo CUIT y condición IVA.**
Lo más chico. *Descartado:* no alcanza para lo pedido. La factura de Olula
saldría con receptor "Olula" (un apodo, no una razón social) y el domicilio en
blanco, porque Olula no tiene dirección cargada.

Felipe eligió **A** el 2026-12-06.

## El diseño

### Datos

Una migración sobre `d8f3a61c04b7` añade **dos columnas**:

```
clientes_b2b.razon_social       String(200)  nullable
clientes_b2b.domicilio_fiscal   Text         nullable
```

Las dos nullable y sin respaldo: vacía significa "no la dieron", y la factura
cae a `nombre` / `direccion`. Rellenarlas en la migración sería peor —dejaría
siete valores plausibles y falsos, que es la forma cara de equivocarse, la
misma razón por la que `EMISOR_RAZON_SOCIAL` no tiene valor por defecto.

**`domicilio_fiscal` existe porque `direccion` ya tiene dueño.** Hoy es la
dirección de ENTREGA —el formulario del obrador la etiqueta así y los valores
cargados lo confirman: "Dean funes 560", "Mitre 1653"— y la factura la reusa
como domicilio del receptor. Si el cliente escribe su domicilio legal en un
formulario rotulado "datos fiscales", pisa en silencio la dirección de reparto
y nadie se entera hasta que el pedido va a otro lado. Es la misma asimetría que
la fusión de Kiosco Gabo: lo que cargó el panadero y el cliente no sabe, se
rescata, no se sobrescribe. **El cliente nunca toca `direccion`.** En el portal,
el campo fiscal viene precargado con la de entrega y una casilla "es la misma",
así que cuando coinciden —el caso normal— no tiene que escribir nada.

`cuit` y `condicion_iva` ya existen (migración `d8f3a61c04b7`).

**Un campo nuevo en `ClienteB2B` toca cinco sitios** y olvidar uno lo deja
invisible sin fallar: el modelo, los tres schemas (`Create`/`Update`/`Out`), el
dict a mano de `_cliente_out`, la pantalla del obrador (`interface` +
`EMPTY_FORM` + `startEdit` + los dos `JSON.stringify`) y la migración. En el
portal, además, `GET /me` construye `ClienteOut` campo por campo.

### Validación del CUIT

`backend/app/services/cuit.py`, **puro, sin ORM** (mismo criterio que
`services/iva.py`):

- `normalizar(txt) -> str` — deja solo dígitos y devuelve `XX-XXXXXXXX-X`.
  Así "20123456786", "20-12345678-6" y "20 12345678 6" se guardan igual, y la
  factura no sale con tres formatos distintos según quién tipeó.
- `es_valido(txt) -> bool` — 11 dígitos y **dígito verificador por módulo 11**
  con los pesos `5 4 3 2 7 6 5 4 3 2`. Resto 0 → dígito 0; resto 1 → dígito 9.
- El prefijo (20/23/24/27/30/33/34...) **no se valida**: la tabla cambia con el
  tiempo y rechazar un CUIT real por tenerla vieja es peor que aceptar uno con
  prefijo raro que igual pasa el verificador.
- Vacío es válido: el campo es opcional. Lo que se rechaza es un CUIT *tipeado y
  mal*, no la ausencia.
- **Un CUIT que ya tenga otro cliente se rechaza con 409**, igual que
  `_email_libre` hace con el correo. Las fichas duplicadas son un problema
  recurrente y documentado (Creme 2026-10-20, Kiosco Gabo 2026-11-12); el CUIT
  es la única clave de verdad que tienen esas fichas, así que el choque se
  atrapa al tipearlo y no semanas después.

**La validación NO puede ser solo un `field_validator` de Pydantic.**
`apiClienteFetch` convierte un 422 de Pydantic v2 en los `msg` crudos, **en
inglés y sin decir qué campo falló** — un CUIT mal tipeado diría *"Value error,
..."*. Los endpoints escritos a mano con `detail` string salen tal cual en
castellano, que es exactamente por lo que `cambiar-password` está escrito así.
Así que el servicio es puro y compartido, pero cada endpoint lanza su propio
422 en castellano.

### Condiciones frente al IVA

`backend/app/services/iva.py` gana `CONDICIONES_RECEPTOR`, la **única**
definición: **las cuatro que ya están vivas** en `entregas/clientes/page.tsx` —
Responsable Inscripto, Monotributista, Exento, Consumidor Final. La tabla de
ARCA tiene más (Sujeto No Categorizado, IVA Liberado, Proveedor del Exterior…)
pero ninguna aplica a los clientes de una panadería, y una vez validada en el
schema lo que no esté en la lista es inguardable desde las dos pantallas:
mejor cuatro ciertas que ocho por si acaso. Agregar una es una línea.

Viaja al navegador por un endpoint de constantes **sin autenticar**: es una
lista estática, y las dos pantallas que la necesitan llevan tokens distintos
(empleado en `/entregas/clientes`, cliente en `/cliente/cuenta`). La copia de
`entregas/clientes/page.tsx` se borra y pasa a consumirla.

**`EMISOR_CONDICION_IVA` NO se valida contra esta lista**, aunque sea el mismo
dominio. Es una variable de entorno: si no valida, la factura deja de salir
entera en vez de salir con un campo raro, y el modo de fallo de una variable
mal tipeada ya está cubierto por la banda roja. Un dato que se escribe una vez
no necesita la misma red que uno que escriben cuatro clientes.

### Backend

- `PUT /api/auth/cliente/me` — `get_current_cliente` y **no**
  `get_cliente_aprobado`: un cliente pendiente de aprobación tiene que poder
  cargar sus datos, igual que ya puede cambiar su contraseña. Acepta
  `razon_social`, `cuit`, `condicion_iva`, `domicilio_fiscal` y `telefono`.
  **`direccion`, `nombre` y `email` no están en el schema**, así que enviarlos a
  mano no llega al modelo.
- `GET /api/auth/cliente/me` y `ClienteOut` suman los campos nuevos, más
  `datos_fiscales_completos: bool`.
  **Completo = `cuit` + `condicion_iva` + algún domicilio** (`domicilio_fiscal`
  o `direccion`). `telefono` no cuenta —casi nadie lo tiene y dejaría el aviso
  encendido para siempre, que es como se enseña a ignorarlo— y `razon_social`
  tampoco, porque cae a `nombre` y para "Salvador Market" eso puede ser
  exactamente lo correcto.
- `POST /api/clientes-b2b/{id}/pedir-datos-fiscales` — `require_permission`
  igual que `/invitar`, y **síncrono como él**, devolviendo `{enviado, email}`
  para que el toast pueda decir que no salió. No usa `BackgroundTasks`: ese
  patrón existe para que un SMTP caído no se lleve por delante algo que había
  que guardar, y aquí no se guarda nada — es un envío puro disparado a mano.
  422 si el cliente no tiene correo (Frambuesa, Bodega Iaccarini) **y también si
  no tiene acceso al portal**: mandarlo a `/cliente/cuenta` detrás de un login
  que no puede pasar es un callejón sin salida. En ese caso el botón sale
  deshabilitado diciendo que primero hay que darle acceso, que es el botón de al
  lado.
- El correo lo redacta `services/avisos_datos_fiscales.py`. **Sin token**: el
  destinatario ya tiene contraseña (lo garantiza la guarda de arriba), el
  enlace va a `{APP_URL}/cliente/cuenta` y entra como siempre. Un token de un
  solo uso es para poner contraseña, no para rellenar un formulario.
- `services/factura.py`: `receptor.nombre` pasa a `razon_social or nombre` y
  `receptor.domicilio` a `domicilio_fiscal or direccion`. Se añade
  `receptor.es_apodo: bool` (true cuando cayó al apodo) para que la hoja avise.
- **El remito NO sigue a la factura**: `get_remito` sigue devolviendo `nombre`.
  No es una divergencia por descuido — el remito es el papel que viaja con la
  mercadería y lo lee el que reparte, así que ahí vale el apodo con el que el
  obrador conoce al cliente. El número sí lo comparten, que es lo que los ata.

### Frontend

- **`/cliente/cuenta`**: la sección "Tus datos" deja de ser solo lectura para
  los campos editables. Nombre y correo siguen de lectura, con el texto actual
  ("escribinos y lo actualizamos") acotado a esos dos. Arriba, si faltan datos
  fiscales, un aviso que explique para qué se piden — un formulario que pide un
  CUIT sin decir por qué no lo rellena nadie.
  El domicilio fiscal arranca con una casilla **"es la misma que la de
  entrega"** marcada cuando `domicilio_fiscal` está vacío y hay `direccion`.
- **`components/CuentaPendiente.tsx` tiene una SEGUNDA copia** del bloque "Tus
  datos", con su propio *"¿Algún dato mal? Escribinos y lo corregimos."* Es la
  pantalla de inicio de un cliente sin aprobar, que es justo quien más probable
  es que tenga datos a medias. Se la manda a `/cliente/cuenta` en vez de dejar
  las dos diciendo cosas distintas.
- **`/entregas/clientes`**: botón "Pedir datos fiscales" junto al de invitar,
  deshabilitado y con motivo visible cuando el cliente no tiene correo o no
  tiene acceso al portal. La fila marca a quién le faltan, para verlo de un
  pantallazo sin abrir ficha por ficha.
- **El formulario del obrador gana `razon_social` y `domicilio_fiscal`.** Sin
  esto, el no objetivo de arriba no se sostiene: Frambuesa y Bodega Iaccarini
  quedarían sin forma de tener razón social en una factura, porque la vía "se
  cargan a mano" solo existe para los campos que ya están en ese formulario.

### Pruebas

- `test_cuit.py`, puro: un CUIT válido pasa; cambiarle un dígito lo invalida;
  los tres formatos normalizan igual; vacío pasa; y las dos ramas raras del
  módulo 11, **comprobadas con ejemplos reales antes de escribir el código**:
  resto 0 → verificador 0 (`3000000009`) y resto 1 → verificador 9
  (`3000000004`). Son las que casi todas las implementaciones se comen.
  **Los fixtures son CUITs sintéticos, nunca el de BROT**: el repo es público y
  meterlo en un test lo mete en git para siempre, justo lo que las variables de
  entorno del emisor existen para evitar.
- Un CUIT repetido en otro cliente da 409.
- El cliente **no** puede cambiar su `direccion` (la de entrega) desde el
  portal, aunque la mande.
- El endpoint del portal **no** puede cambiar `nombre` ni `email` aunque se
  manden (es el anti-objetivo; sin test, un campo añadido al schema por
  descuido lo abre en silencio).
- Un cliente no puede editar a otro.
- `pedir-datos-fiscales` da 422 sin correo, y un fallo del envío no deshace nada.
- La factura imprime la razón social cuando está, y el apodo cuando no.
- Una condición fuera de la lista se rechaza con 422.

## Lo que queda para después

**Los datos del receptor se leen en vivo, no se congelan en el comprobante.**
Decisión de Felipe (2026-12-06), con el coste explicado: si el cliente corrige
su CUIT después de recibir una factura, reimprimirla da un papel distinto del
que él tiene en la mano — la misma falla que el docstring de
`alicuota_de_linea` y la nota de `fecha_emision` ya describen. Se acepta porque
**todavía no se emitió ninguna factura**, así que hoy no hay nada que
proteger, y porque la integración real con ARCA va a necesitar una tabla de
comprobantes que congele todo de todos modos. El precio de postergarlo sube a
partir de la primera factura enviada de verdad.

**El comprobante no cambia de tipo según el receptor.** A un Responsable
Inscripto se le discrimina IVA (factura A); a un Monotributista o Consumidor
Final no se le discrimina, va dentro del precio (factura B). **La hoja
discrimina siempre.** Decisión mía y no de Felipe: hoy no sabemos la condición
de ningún cliente —están los siete vacíos— así que maquetar la variante B a
ciegas es especular. En su lugar, cuando el receptor no sea Responsable
Inscripto la hoja lo avisa, y se construye la variante B el día que aparezca el
primer cliente que la necesite, con un caso real delante.

Sigue valiendo lo que ya dice CLAUDE.md: esto **no es una factura fiscal** (sin
CAE de ARCA, sin punto de venta), y el portal le muestra al cliente precios sin
IVA sin decirlo en ningún lado.

## Lo que queda a criterio de quien lo construya

- Dónde cortar exactamente la sección editable de `/cliente/cuenta` (un
  formulario o campos sueltos con lápiz) mientras respete el patrón de edición
  del proyecto.
- El texto del correo, salvo que lleve el enlace a `/cliente/cuenta` y diga para
  qué se piden los datos.
- Si `datos_fiscales_completos` se calcula en el backend o se deriva en el
  navegador.
