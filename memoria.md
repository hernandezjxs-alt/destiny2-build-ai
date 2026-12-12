# Memoria del proyecto — Destiny 2 Build AI

## Objetivo
Construir una aplicación Streamlit que lea el perfil y el inventario de Destiny 2 mediante la API oficial de Bungie y recomiende builds optimizadas para máximo DPS contra jefes PvE.

## Configuración acordada
- Repositorio: https://github.com/hernandezjxs-alt/destiny2-build-ai
- Aplicación: Destiny 2 Build AI
- Despliegue Streamlit: https://destiny2-build-ai-6dwoz7gekw4tacyjyhufde.streamlit.app/
- Aplicación Bungie existente: JJ2-DESTINY.
- Plataforma: PlayStation.
- Clase objetivo: Hechicero.
- Actividad: PvE contra jefes.
- Autonomía: preparar recomendaciones automáticamente; equipar o mover objetos solo después de aprobación explícita del usuario.
- Cliente OAuth: Confidential.
- Redirect URI: https://destiny2-build-ai-6dwoz7gekw4tacyjyhufde.streamlit.app/

## Arquitectura actual
- Frontend y backend: Streamlit (app.py).
- Integración Bungie: OAuth 2.0 Authorization Code y Bungie Platform API.
- Configuración sensible: Streamlit Secrets.
- Dependencias: Streamlit, Requests y python-dotenv.
- El archivo .streamlit/secrets.toml está excluido de Git.

## Secretos configurados
La aplicación espera estas claves en Streamlit Secrets:
- BUNGIE_API_KEY
- BUNGIE_CLIENT_ID
- BUNGIE_CLIENT_SECRET

No registrar valores de secretos, access tokens o refresh tokens en memoria, bitácora, logs ni GitHub.

## Seguridad
- Usar el navegador externo para la autorización de Bungie; nunca solicitar credenciales de PlayStation.
- No enviar el parámetro scope en las peticiones OAuth de Bungie; los scopes se configuran en el Developer Portal.
- Usar state firmado y con caducidad para validar el retorno OAuth.
- Mantener inicialmente ReadDestinyInventoryAndVault.
- Mantener MoveEquipDestinyItems deshabilitado hasta que exista un flujo de aprobación explícita.
- No exponer tokens en la interfaz ni en logs.
- Antes de persistir tokens entre sesiones, implementar almacenamiento privado cifrado y aislado por usuario.

## Estado técnico
### Implementado
- Consulta consolidada del arsenal: personajes, equipamiento, inventarios individuales y Bóveda.
- Módulo `destiny_engine.py` para descargar/cachear el Manifest móvil en español, resolver definiciones de objetos, iconos, ranuras, estadísticas y perks.
- Ranking heurístico inicial de armas especiales/pesadas a partir de ventajas reconocidas de DPS.
- Resumen agregado de estadísticas de armadura equipada.
- Consulta consolidada del arsenal mediante GetProfile: personajes, equipamiento, inventarios de cada personaje y Bóveda.
- Normalización de objetos de inventario/equipamiento y conteos por personaje y cuenta.
- Esqueleto Streamlit inicial.
- Lectura de los tres secretos desde st.secrets.
- URL de autorización Bungie.
- Validación de state.
- Intercambio de authorization code por tokens.
- Renovación de access token durante la sesión activa.
- Consulta de perfiles vinculados desde el Bungie membership ID devuelto por OAuth.
- Detección de perfil PlayStation (membership type 2).

### Pendiente
1. Probar OAuth real en el despliegue.
2. Confirmar que Bungie devuelve la membresía PlayStation esperada.
3. Resolver los hashes de objetos mediante el Destiny Manifest para mostrar nombres, iconos, perks y estadísticas.
4. Construir inventario normalizado y filtros de Hechicero.
5. Motor de evaluación DPS: armas, perks, subclase, fragmentos, aspectos, mods, buffs/debuffs, rotación y duración de fase.
6. Presentar builds recomendadas con supuestos y evidencia.
7. Diseñar almacenamiento seguro de tokens persistentes.
8. Implementar flujo de aprobación explícita antes de cualquier acción de equipamiento.
9. Añadir pruebas automatizadas, manejo de rate limits y errores de API.

## Decisiones
- No solicitar ni almacenar contraseña de PlayStation.
- No habilitar operaciones de escritura al inicio.
- No asumir que el mayor DPS es universal: evaluar encuentro, ventana de daño, distancia, buffs, debuffs y disponibilidad de munición.
- No afirmar que una build es óptima sin explicar supuestos y contexto del encuentro.


### Optimización multi-personaje y nivel de Luz
- Selector para aplicar el análisis al personaje elegido entre los personajes devueltos por Bungie.
- Comparador por ranura de piezas equipadas frente a piezas de mayor poder del inventario personal y Bóveda.
- Filtro de clase para evitar recomendar armadura de otra clase cuando el Manifest expone el dato.
- Ranking de armas DPS contextualizado al personaje seleccionado, manteniendo acceso a armas de Bóveda.
- La aplicación recomienda; no transfiere ni equipa automáticamente.


## Diseño visual
- Tema oscuro permanente en Streamlit mediante `.streamlit/config.toml`.
- Fondo #0B1020, superficies #151D32, texto claro y acento azul #4F8CFF.
- La aplicación debe conservar el tema oscuro en todas sus pantallas.


## Selección correcta de perfil PlayStation / Cross Save
- La aplicación prioriza el perfil marcado por Bungie como Cross Save principal cuando ese perfil incluye PlayStation en `applicableMembershipTypes`.
- Se excluyen perfiles marcados como sobrescritos (`isOverridden`) para evitar leer un perfil antiguo o vacío.
- Se añadió diagnóstico técnico seguro al fallo de lectura del arsenal (sin mostrar tokens ni credenciales).
- La extracción de hashes del Manifest tolera componentes ausentes o vacíos.


## Robustez de respuestas Bungie
- La respuesta de componentes puede contener valores escalares (por ejemplo, estadísticas numéricas) además de objetos JSON.
- El motor normaliza objetos antes de acceder a propiedades y admite valores numéricos directos para estadísticas y Poder.
- Se filtran entradas inesperadas en sockets, perks y personajes para evitar que un valor entero detenga el procesamiento de todo el arsenal.


## Corrección de estructura de componentes por personaje
- Bungie entrega `characterInventories` y `characterEquipment` como componentes diccionario con una envoltura superior `data`, cuyas claves son los IDs de personaje.
- El parser ahora desenvuelve esa estructura antes de buscar los objetos por personaje y admite tanto el formato de componente individual como el objeto interno con `items`.
- La lectura de la Bóveda (`profileInventory.data.items`) se mantiene compatible.
- Pendiente: comprobar el resultado desplegado con la cuenta real y validar conteos de equipamiento/inventario para los tres personajes.


## Motor de análisis ampliado — 2026-12-11
- Nuevo módulo `build_optimizer.py`, independiente de Streamlit y con funciones puras para análisis reproducible.
- Estimación de Poder de equipo: mejor pieza propia por ocho ranuras; exige cobertura completa y excluye bonus de artefacto.
- Combinaciones de armas principal/especial/pesada ponderadas según perfil de encuentro (burst, sostenido o precisión).
- Set de armadura de cinco ranuras optimizado por estadísticas prioritarias seleccionadas por el usuario; reporta totales y tiers base.
- Analista determinista en español, basado solo en datos recuperados y con advertencias sobre las limitaciones.
- UI integrada en Streamlit para seleccionar encuentro, ver Poder, builds, set de armadura y explicación.
- Se corrigió el valor por defecto de classType desconocido: ahora se conserva como desconocido para no excluir erróneamente objetos de Bóveda.
- Añadidas pruebas unitarias y workflow GitHub Actions para compilación y test.
- El analista actual es explicable y determinista, no un LLM conectado. Para incorporar un proveedor de IA se requiere definir credenciales seguras, proveedor, presupuesto y política de privacidad; nunca se deben guardar secretos en Git.
- La simulación exacta de DPS, mods de armadura, cooldowns del sandbox, aspectos/fragmentos y rotaciones por encuentro siguen siendo alcance pendiente. No se afirma que la build sea matemáticamente óptima.

- Diagnóstico seguro por personaje: presencia de componentes Bungie y conteos recibidos de equipamiento/inventario para distinguir respuesta vacía de fallo de parseo.

### Validación automatizada
- GitHub Actions, ejecución #9: completada con resultado `success` después de integrar optimización de armadura y diagnósticos de inventario. Pasaron compilación de módulos Python y pruebas unitarias. La validación de integración con Bungie/Streamlit real sigue pendiente.

### Integración opcional de IA generativa
- `ai_analyst.py` admite cualquier API compatible con OpenAI Chat Completions mediante `AI_API_KEY`, `AI_BASE_URL` y `AI_MODEL` en Streamlit Secrets.
- La llamada es manual bajo demanda, nunca automática en cada rerun; sin configuración se mantiene el analista local.
- La clave no se registra ni se expone. La integración no está activada ni probada con un proveedor real mientras el usuario no configure esas credenciales.

- Validación posterior a la integración del adaptador generativo: GitHub Actions ejecución #17 finalizada en `success`; instalación de dependencias, compilación de los cuatro módulos y pruebas unitarias completadas. La API externa sigue sin credenciales y no se ha probado con proveedor real.


## Modelo de publicación elegido — 2026-12-11
- Decisión del propietario: **A — aplicación pública gratuita para cualquier jugador**.
- No se solicitará que cada jugador cree ni registre su propia API key de Bungie.
- La aplicación utilizará una integración central registrada por el propietario, sujeta a las condiciones, límites, aprobación y políticas vigentes de Bungie.
- Cada jugador autorizará individualmente su cuenta mediante OAuth; los tokens serán propios de su sesión y nunca se compartirán entre usuarios.
- El usuario solo podrá consultar sus propios personajes, inventario y Bóveda. No se ofrecerán funciones de pago ni premium en el alcance elegido.
- Antes de anunciar disponibilidad pública, verificar con Bungie los requisitos para distribución/uso público, cuotas, OAuth y tratamiento de datos. No se presume que el registro actual ya tenga aprobación para uso público a escala.


## Seguridad multiusuario — implementación parcial
- OAuth state firmado HMAC y ligado al st.session_state de la sesión iniciadora; TTL de 10 minutos y consumo de un solo uso.
- La verificación compara el callback con el state guardado en la sesión, además de validar firma y antigüedad.
- Al desconectar se limpian token, state, perfiles, personajes, referencia de perfil y arsenal para evitar residuos al cambiar de cuenta en el mismo navegador.
- Se evita mostrar el Bungie membership ID en la interfaz.
- Las llamadas API incorporan User-Agent identificable.
- Los tokens permanecen en st.session_state aislado por sesión; no hay persistencia entre reinicios ni almacenamiento central de credenciales. Esto es intencional para la fase actual, pero las sesiones pueden perderse al reiniciar Streamlit.
- Pendiente: prueba simultánea de dos cuentas reales, validación del despliegue, revisión de rate limits y confirmación del estado Public/Private de la aplicación Bungie en su portal. No declarar producción multiusuario lista hasta completar estas verificaciones.
