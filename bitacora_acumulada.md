# Bitácora acumulada — Destiny 2 Build AI

## 2026-12-11 — Configuración e implementación OAuth inicial

### Contexto
- Proyecto destinado a crear builds de Hechicero para máximo DPS contra jefes PvE.
- Plataforma seleccionada: PlayStation.
- Hosting seleccionado: Streamlit Community Cloud.
- Reutilización de la aplicación Bungie existente: JJ2-DESTINY.
- URL real de Streamlit confirmada: https://destiny2-build-ai-6dwoz7gekw4tacyjyhufde.streamlit.app/

### Seguridad y secretos
- Se indicó guardar los secretos de Bungie en Streamlit Community Cloud, nunca en el repositorio ni en el chat.
- Nombres de secretos esperados: BUNGIE_API_KEY, BUNGIE_CLIENT_ID, BUNGIE_CLIENT_SECRET.
- El usuario confirmó que terminó de guardar los secretos en Streamlit.
- No se registran valores de credenciales ni tokens.

### Cambios en código
- Se sustituyó el esqueleto de app.py por la primera implementación de conexión OAuth:
  - autorización oficial Bungie;
  - cliente Confidential con Basic Auth en el intercambio de tokens;
  - state firmado con HMAC y caducidad;
  - limpieza de parámetros OAuth de la URL tras el callback;
  - renovación del access token durante la sesión activa;
  - consulta de perfiles vinculados a partir del Bungie membership ID;
  - detección de membresía PlayStation.
- Se actualizó README.md con la configuración, alcance y limitaciones.
- Se creó memoria.md con arquitectura, decisiones y pendientes.

### Limitaciones
- El flujo aún no ha sido probado con una autorización real de Bungie.
- Los tokens se mantienen en st.session_state; no existe persistencia duradera entre reinicios.
- Aún no se ha implementado lectura del inventario ni el optimizador DPS.
- No se ejecutan transferencias ni equipamiento.

### Próximos pasos
1. Abrir la app desplegada y probar Conectar cuenta Bungie.
2. Completar autorización en el navegador oficial de Bungie.
3. Volver a Streamlit y comprobar la autorización.
4. Pulsar Consultar perfiles vinculados y verificar que aparece PlayStation.
5. Si hay error, registrar el mensaje no sensible y corregir OAuth/configuración.
6. Continuar con lectura de personajes e inventario.


## 2026-12-11 — Consulta consolidada de arsenal y Bóveda

### Solicitud
El usuario pidió incorporar en una sola entrega la consulta de los demás personajes y la Bóveda, evitando continuar con cambios fragmentados.

### Implementación publicada
- Se añadió una consulta única a GetProfile con componentes 100, 102, 200, 201, 205 y datos de instancia.
- Se recuperan los personajes disponibles.
- Se separa el equipamiento actual de cada personaje de su inventario no equipado.
- Se incorpora ProfileInventories para consultar los objetos de la Bóveda.
- La interfaz presenta secciones desplegables por personaje y Bóveda, además de conteos.
- Se reemplazó la consulta separada de equipamiento por el botón “Consultar arsenal completo (3 personajes + Bóveda)”.
- Se normaliza la respuesta de Bungie antes de construir las tablas para evitar asumir que cada componente es una lista directa.
- No se habilitaron acciones para transferir ni equipar objetos.

### Validación pendiente
- El commit se publicó en GitHub, pero aún debe comprobarse la ejecución real en Streamlit Cloud con la cuenta del usuario.
- La tabla muestra hashes de Bungie; falta integrar el Destiny Manifest para resolver nombres, iconos, perks y estadísticas.
- Confirmar que el permiso Bungie ReadDestinyInventoryAndVault esté habilitado y que la privacidad de inventario permita leer los datos.


## 2026-12-11 — Integración de Manifest y análisis inicial de DPS

### Objetivo de la entrega unificada
Se amplió la consulta del arsenal para que la app muestre información útil y legible, no solamente hashes de objetos.

### Cambios publicados
- Nuevo módulo `destiny_engine.py`.
- Obtiene la ruta del Manifest móvil publicada por Bungie y descarga su base SQLite versionada.
- Prefiere la localización española del Manifest y utiliza caché de Streamlit para evitar descargarlo en cada interacción.
- Resuelve nombres, iconos, descripciones, tipo de objeto, ranura y tipo de daño.
- Lee estadísticas y sockets/perks de objetos instanciados cuando Bungie los entrega.
- Enriquece equipamiento, inventarios de personajes y Bóveda.
- Muestra los iconos en tablas de Streamlit.
- Agrega estadísticas de armadura equipada por personaje.
- Añade ranking heurístico de armas especiales y pesadas con ventajas conocidas de daño/rotación, incluyendo el inventario de la Bóveda.
- El ranking declara expresamente que es orientativo y no una simulación exacta de DPS.
- No se añadieron operaciones de transferencia ni equipamiento.

### Commits
- Motor de arsenal y Manifest: `0046e05`.
- Integración del motor en Streamlit: `3fd68ed`.
- Manifest en español y corrección del mapeo de elementos: `18cd5a8`.

### Validación pendiente
- Los cambios están publicados en GitHub; no se ha ejecutado una prueba real en Streamlit Cloud con la cuenta Bungie del usuario.
- La primera descarga del Manifest puede tardar por el tamaño de la base SQLite; luego queda cacheada mientras viva el proceso de Streamlit.
- La clasificación de perks y el ranking requieren validación visual con el inventario real.
- El cálculo de DPS completo por encuentro, rotación, buffs/debuffs y sandbox vigente queda como siguiente iteración técnica; no debe presentarse el ranking heurístico como DPS matemáticamente exacto.


## 2026-12-11 — Análisis por personaje y mejoras de nivel de Luz

### Solicitud
El usuario pidió poder cambiar de personaje y ejecutar el mismo análisis, además de identificar cómo aumentar el nivel de Luz usando los objetos que ya posee y que la aplicación configure el análisis automáticamente.

### Cambios publicados
- Añadido selector de personaje (Titán, Cazador, Hechicero) basado en los personajes reales devueltos por Bungie.
- El panel de análisis se actualiza según el personaje seleccionado.
- Añadido comparador de poder por ranura: contrasta lo equipado con objetos del inventario personal y la Bóveda.
- Se filtran objetos de Bóveda por clase cuando la definición del Manifest informa classType.
- Las recomendaciones muestran objeto actual, objeto alternativo, poder, ganancia, ubicación y ventajas.
- El ranking de armas especiales/pesadas se calcula para el personaje seleccionado e incluye el arsenal de la Bóveda.
- No se realizan transferencias ni cambios de equipamiento.

### Validación y límites
- Cambios publicados en GitHub, pendientes de verificación con datos reales de la cuenta en Streamlit Cloud.
- La comparación depende de que Bungie entregue primaryStat por objeto y de que el perfil permita leer inventario y Bóveda.
- El comparador indica mejoras por ranura; el cálculo final del Poder total puede estar sujeto a reglas, límites y sistemas de progresión vigentes dentro del juego.
- La configuración automática actual selecciona el personaje y calcula recomendaciones; no ejecuta acciones dentro del juego.


## 2026-12-11 — Tema oscuro permanente
- Se creó `.streamlit/config.toml` con `base = "dark"` y una paleta azul oscura.
- La interfaz queda configurada para iniciar siempre en modo oscuro, independientemente del tema del dispositivo.


## 2026-12-12 — Corrección de perfil Cross Save y diagnóstico de arsenal
- Se corrigió el criterio de selección: primero se utiliza el perfil principal de Cross Save aplicable a PlayStation y no un perfil PSN sobrescrito.
- Se excluyen perfiles marcados como `isOverridden`.
- Se robusteció la lectura de componentes de inventario ausentes/vacíos.
- El error del arsenal ahora muestra tipo y mensaje técnico acotado, sin exponer tokens ni encabezados de autorización.
- Pendiente: validar con la cuenta real que los tres personajes y sus objetos aparecen con la membresía principal correcta; revisar la Luz 10 del Cazador contra la respuesta real de Bungie.


## 2026-12-12 — Corrección de AttributeError en el arsenal
- El usuario reportó: `AttributeError: 'int' object has no attribute 'get'` al procesar el arsenal.
- Causa probable localizada en el motor: algunas estadísticas de Bungie llegan como valores numéricos directos, pero el parser asumía que siempre eran objetos con clave `value`.
- Se añadieron normalizadores de objetos y lectura tolerante de estadísticas/Poder; se validan sockets, perks y componentes antes de leer propiedades.
- Pendiente: comprobar el despliegue y que el arsenal de la cuenta real se procese correctamente.


## 2026-12-12 — Corrección de inventarios por personaje

### Evidencia reportada
- El usuario confirmó que la Bóveda sí muestra objetos, mientras que equipamiento actual e inventario personal aparecen vacíos.
- La documentación del contrato Bungie indica que `characterEquipment` y `characterInventories` son respuestas diccionario envueltas en `data`, indexadas por CharacterId.

### Causa identificada y cambio publicado
- El parser buscaba el CharacterId en el nivel raíz del componente, sin desenvolver primero `component.data`.
- Se añadió normalización de diccionarios por personaje y se amplió `_items` para leer el objeto interno que contiene `items`.
- La recolección de hashes del Manifest y el armado del arsenal usan ahora la misma estructura normalizada.
- La Bóveda conserva su ruta de lectura y no se modifica su comportamiento.

### Validación pendiente
- Commit publicado: `e027b8c70b219292d041d57aac58a38b1caf3350`.
- Falta que Streamlit Cloud despliegue y que el usuario vuelva a consultar el arsenal. No se afirma todavía que los objetos personales ya estén visibles.
- Siguiente fase funcional: motor estadístico Python para progresión de Poder y optimizador de builds PvE/DPS, complementado por analista IA explicable; todas las acciones de equipar/mover seguirán sujetas a aprobación explícita.


## 2026-12-11 — Motor estadístico y optimizador PvE inicial

### Implementación publicada
- Se creó `build_optimizer.py` para separar la lógica de análisis de la interfaz.
- Estimación de Poder de equipo por ocho ranuras, usando el mejor objeto disponible entre personaje e inventario de Bóveda. Se informa como estimación de equipo, excluyendo bonus de artefacto; si faltan ranuras no se inventa un valor.
- Se añadió ranking de tríos de armas principal/especial/pesada y perfiles de encuentro (ventana corta, daño sostenido y precisión).
- Se añadió optimizador de armadura que selecciona cinco piezas según prioridades configurables y muestra totales/tier de estadísticas base.
- La interfaz muestra recomendaciones y explicaciones para el personaje seleccionado.
- El analista es determinista, auditable y no requiere API externa; no se presenta como un modelo LLM.
- Se corrigió el tratamiento de classType ausente para no asumir que un objeto desconocido pertenece al Titán y excluirlo de otros personajes.
- Se añadieron pruebas unitarias sintéticas y GitHub Actions para compilación y ejecución de tests.

### Alcance y validación
- Las puntuaciones de armas son heurísticas, no daño por segundo medido.
- No se modelan todavía mods, costes de energía, cooldowns exactos, aspectos/fragmentos completos, artefacto, buffs/debuffs, rotaciones ni mecánicas concretas de cada jefe.
- No se ejecutó todavía una prueba de integración contra la cuenta Bungie del usuario ni se confirmó el resultado del workflow CI.
- No se realizan cambios dentro del juego. Cualquier futura transferencia/equipamiento requerirá vista previa y aprobación explícita.

### Diagnóstico seguro de inventario
- Se añadieron conteos por personaje de componentes recibidos de equipamiento e inventario. La interfaz los muestra cuando una sección está vacía, sin mostrar IDs de instancia, tokens ni credenciales.

### Resultado de CI
- GitHub Actions, ejecución #9: `success`. Se completaron instalación de dependencias, compilación de `app.py`, `destiny_engine.py`, `build_optimizer.py` y ejecución de las pruebas unitarias. Esto valida el código y las funciones analíticas con fixtures; no equivale a probar la cuenta real de Bungie ni la interfaz desplegada.

## 2026-12-11 — Analista generativo opcional
- Se añadió un adaptador configurable para proveedores compatibles con OpenAI Chat Completions. Requiere `AI_API_KEY`, `AI_BASE_URL` y `AI_MODEL` en Streamlit Secrets.
- La solicitud es manual y bajo demanda; si no hay credenciales, se conserva el analista local. No se expone la clave ni el detalle de errores de red.
- No se afirma que exista un proveedor conectado: falta configurar y validar credenciales reales.

### Validación del analista generativo
- GitHub Actions ejecución #17: `success`. Pasaron instalación de dependencias, compilación de `app.py`, `destiny_engine.py`, `build_optimizer.py`, `ai_analyst.py` y pruebas unitarias. No valida una llamada real a un proveedor generativo porque no se han configurado sus credenciales.


## 2026-12-11 — Decisión de producto
- El propietario eligió la opción A: Destiny 2 Build AI será una aplicación pública y gratuita.
- Diseño objetivo: una integración central de Bungie; cada jugador entra mediante OAuth y consulta solo su propia cuenta, sin crear API keys individuales.
- No se incorporan planes premium ni cobros.
- Pendiente previo a apertura pública: confirmar requisitos de Bungie para uso público, cuotas, distribución y autorización OAuth; implementar y probar aislamiento de sesiones y credenciales con múltiples usuarios.


## 2026-12-11 — Endurecimiento inicial de OAuth multiusuario
- Se vinculó el OAuth state firmado a la sesión de navegador que inicia la autorización; el callback debe coincidir con el state guardado en esa sesión.
- El state se consume al validar, tiene TTL y no se puede reutilizar para un segundo callback.
- El cierre de sesión elimina token, state, perfiles, personajes, referencia del perfil y arsenal de la sesión.
- Se retiró de la interfaz la visualización del Bungie membership ID.
- Se añadió User-Agent identificable en las llamadas a Bungie API.
- Commits: 004f1dda, 842061c6, ec0f7d0.
- Pendiente: ejecutar y revisar CI, comprobar despliegue Streamlit y realizar prueba de aislamiento con dos cuentas distintas. El cambio reduce riesgos, pero no constituye certificación de seguridad ni prueba de multiusuario real.


## 2026-12-12 — CI de seguridad OAuth: aprobado
- GitHub Actions ejecución #31: `success`.
- Commit validado: `596cf4253bc6726bbb37c82e8c7a57fc19b43b7b`.
- El workflow compiló los módulos Python y ejecutó las pruebas unitarias existentes.
- Esto confirma que la rama compila y que las pruebas automatizadas pasan; no sustituye una prueba OAuth real ni la prueba simultánea de dos cuentas.
- Documentación oficial de OAuth Bungie revisada: Authorization Code; clientes Confidential reciben client secret y refresh token; el state debe usarse contra CSRF; redirect URL debe coincidir exactamente con la registrada; no se debe enviar scope dinámico. La implementación actual usa cliente Confidential, state y redirect URI fijo.
- El portal Bungie diferencia aplicaciones Private y Public principalmente por su descubribilidad; ambas pueden estar activas. Falta comprobar el estado real de JJ2-DESTINY en el portal del propietario.


## 2026-12-12 — Corrección del error OAuth `state`
- El usuario reportó rechazo de validación de `state` al volver desde Bungie.
- Se identificó que la validación dependía de un valor en `st.session_state`, frágil ante el cambio de sesión de ejecución durante el redirect OAuth.
- Se cambió a `state` stateless firmado con HMAC, nonce aleatorio y TTL de 10 minutos.
- Se actualizaron README y memoria para reflejar el alcance correcto: uso personal exclusivo, no servicio público multiusuario.
- Commit de código: `196fd4ab2863549414537d163b64a53d5761cb8e`.
- Commit README: `595175887116a4045c0fdf4d60ac3513b2bc8f2e`.
- Commit memoria: `199b223cbaa9c08a61aee0d87e35927bc2262f0e`.
- Pendiente crítico: probar OAuth en el despliegue real y aplicar allowlist con el Bungie membership ID del propietario antes de considerar que el acceso está limitado a una sola cuenta.

- GitHub Actions ejecución #34 sobre el commit OAuth `196fd4a`: `success` (compilación y pruebas automáticas). Esto no sustituye la prueba manual del redirect real en Streamlit Cloud.
