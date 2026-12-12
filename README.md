# Destiny 2 Build AI

Aplicación Streamlit para analizar el equipamiento de Destiny 2 y preparar builds de Hechicero enfocadas en maximizar el DPS contra jefes PvE.

## Configuración del proyecto
- Plataforma principal: PlayStation.
- Clase inicial: Hechicero.
- Objetivo: máximo DPS contra jefes PvE.
- Autonomía: recomendaciones automáticas; equipar o mover objetos requiere aprobación explícita.
- Integración: Bungie OAuth y Bungie Platform API.
- Despliegue: Streamlit Community Cloud.

## Estado actual
**Fase 3 — consulta integral del arsenal, resolución mediante Manifest y ranking inicial de DPS implementados.**

La aplicación:
- Lee API Key, OAuth Client ID y OAuth Client Secret desde Streamlit Secrets.
- Genera una URL de autorización oficial de Bungie.
- Firma y valida el parámetro state para proteger el callback OAuth.
- Intercambia el código de autorización por tokens usando Authorization Code para cliente Confidential.
- Renueva el access token mientras la sesión activa de Streamlit siga disponible.
- Consulta perfiles vinculados y detecta una membresía PlayStation.
- No imprime ni guarda credenciales o tokens en GitHub.
- Consulta los tres personajes, sus objetos equipados y los inventarios no equipados.
- Consulta la Bóveda de la cuenta (ProfileInventories).
- No ejecuta operaciones para mover o equipar objetos.

## Secretos requeridos en Streamlit
En Manage app → Settings → Secrets deben existir estas entradas:

    BUNGIE_API_KEY = "..."
    BUNGIE_CLIENT_ID = "..."
    BUNGIE_CLIENT_SECRET = "..."

No compartir estos valores por chat ni subirlos al repositorio. El archivo local .streamlit/secrets.toml está excluido por .gitignore.

## Configuración Bungie
La aplicación Bungie debe ser de tipo Confidential y tener registrado exactamente este Redirect URL:

    https://destiny2-build-ai-6dwoz7gekw4tacyjyhufde.streamlit.app/

Mantener habilitado ReadDestinyInventoryAndVault y deshabilitado MoveEquipDestinyItems. Bungie configura los scopes en el portal y su documentación indica que no se debe enviar el parámetro scope en la petición OAuth.

## Limitaciones conocidas
- La sesión y los tokens viven en st.session_state; al perderse la sesión del navegador o reiniciarse el proceso, puede ser necesario volver a autorizar.
- La consulta consolidada obtiene personajes, equipamiento, inventarios individuales y Bóveda mediante GetProfile y componentes de perfil/personaje/objeto.
- Descarga y utiliza el Destiny Manifest móvil en español para resolver nombres, iconos, descripciones, ranuras, tipos y definiciones de objetos.
- Enriquecer objetos con estadísticas de instancia y perks/sockets cuando Bungie los devuelve.
- Presenta estadísticas agregadas de la armadura equipada.
- Genera un ranking heurístico de armas especiales y pesadas con perks conocidos de DPS, incluyendo armas de personajes y Bóveda.
- El ranking es orientativo, no una simulación exacta de daño ni una garantía de máximo DPS. El DPS real depende del encuentro, fase, buffs/debuffs, mods, subclase, rotación y sandbox vigente.
- El identificador de plataforma PlayStation es 2 en Bungie Platform API; las cuentas con Cross Save pueden mostrar más de una membresía.
- La app no realiza transferencias, cambios de equipamiento ni acciones de escritura.

## Ejecutar localmente

    pip install -r requirements.txt
    streamlit run app.py

Para pruebas locales, crea .streamlit/secrets.toml con las tres entradas indicadas. Nunca lo subas a Git.

## Documentación
- memoria.md: decisiones, arquitectura, requisitos y estado actual.
- bitacora_acumulada.md: historial cronológico de avances y pendientes.


## Cambio de personaje y optimización de nivel de Luz

- La interfaz incorpora un selector de personaje para aplicar el mismo análisis al Titán, Cazador o Hechicero disponible en la cuenta.
- Para el personaje seleccionado, compara por ranura el poder del objeto equipado con alternativas de mayor poder que ya existan en su inventario o en la Bóveda.
- Filtra las piezas de la Bóveda por clase cuando el Manifest identifica una clase específica para el objeto.
- Muestra recomendaciones de mejora y diferencia de poder; no mueve ni equipa piezas.
- El ranking de armas DPS también se filtra por personaje e incluye las armas de la Bóveda.
- La subida de Luz depende de las reglas vigentes de Destiny 2 y de los objetos que Bungie devuelva; esta función identifica mejoras disponibles, no garantiza un aumento inmediato del nivel total ni sustituye los límites de poder del juego.


## Apariencia
- Tema oscuro permanente configurado desde `.streamlit/config.toml` para toda la aplicación Streamlit.
- Paleta oscura azul; no depende de la preferencia visual del navegador.


## Integridad de perfiles y diagnóstico
- Se prioriza el perfil Cross Save principal que Bungie declara compatible con PlayStation.
- Los perfiles sobrescritos se descartan para evitar consultar datos antiguos.
- Ante errores del arsenal se presenta un diagnóstico técnico acotado sin exponer credenciales.


## Robustez del parser
- El motor tolera componentes Bungie con valores escalares y objetos incompletos al procesar estadísticas, Poder, sockets y perks.


## Corrección de inventarios por personaje
- Corregida la lectura de `characterInventories.data` y `characterEquipment.data`, que Bungie devuelve indexados por ID de personaje.
- La consulta de Bóveda se mantiene intacta. Pendiente validar la visualización real en Streamlit Cloud.

## Próxima evolución: motor de optimización
- Motor estadístico Python para identificar mejoras de Poder por ranura y estimar progreso con el equipo disponible.
- Optimizador PvE que evalúe armas, perks, subclase, aspectos, fragmentos, armadura, mods y rotaciones según encuentro y ventana de daño.
- Analista IA que explique las recomendaciones, limitaciones y configuración propuesta. No se equipará ni moverá equipo sin aprobación.


## Motor de análisis y optimización (fase actual)

El módulo `build_optimizer.py` añade:
- Estimación del Poder de equipo usando la mejor pieza disponible por cada una de las ocho ranuras reconocidas. El cálculo excluye el bonus del artefacto y solo se presenta si hay datos para las ocho ranuras.
- Comparación de equipo equipado contra inventario personal y Bóveda, con filtro de clase que conserva las piezas de clase desconocida en lugar de descartarlas.
- Ranking de combinaciones de armas principal, especial y pesada según el perfil elegido: daño explosivo, daño sostenido o precisión.
- Optimización de cinco piezas de armadura según estadísticas prioritarias configurables y reporte de tiers base.
- Analista determinista en español que explica las recomendaciones y sus límites.

**Importante:** las puntuaciones de armas no son DPS medido ni simulación del sandbox. El optimizador de armadura trabaja con estadísticas base que Bungie entrega; no calcula mods, coste de energía, cooldowns efectivos ni sinergias completas de subclase. No existe todavía integración con un LLM externo ni acciones de equipar/transferir.

## Pruebas automáticas
- `tests/test_build_optimizer.py` valida cálculo de Poder, datos incompletos, perfil de encuentro, composición de armas y optimización de armadura.
- GitHub Actions ejecuta compilación Python y pruebas unitarias en cada push a `main` y en pull requests.
- Las pruebas unitarias usan datos sintéticos; no sustituyen la validación con una cuenta real de Bungie.

- Cuando un personaje aparece vacío, la interfaz muestra si Bungie entregó el componente y cuántos objetos recibió, sin exponer IDs de instancia ni credenciales.

## Analista generativo opcional
Se puede conectar cualquier proveedor compatible con `/chat/completions` sin cambiar código. Añade en Streamlit Secrets:

    AI_API_KEY = "..."
    AI_BASE_URL = "https://api-proveedor/v1"
    AI_MODEL = "modelo-elegido"

El análisis solo se ejecuta al pulsar el botón. Si no se configuran esas tres claves, funciona el analista local determinista. No se incluyen claves en Git ni se muestran errores sensibles.


## Modo de uso personal
La configuración actual se orienta al uso personal del propietario, no a ofrecer un servicio multiusuario. La aplicación no debe anunciarse ni compartirse como servicio público hasta implementar una lista de cuentas Bungie autorizadas y validar los requisitos de distribución de Bungie.

### OAuth: corrección aplicada
- El `state` OAuth se firma con HMAC, incluye nonce aleatorio y vencimiento de 10 minutos.
- La validación ya no depende de `st.session_state`, porque Streamlit puede reanudar el callback en una sesión de ejecución distinta después del retorno desde Bungie.
- El token y los datos de Destiny permanecen en la sesión activa; al desconectar se limpian los datos de cuenta.
- Esta corrección resuelve la dependencia de sesión que provocaba falsos rechazos de `state`; todavía debe probarse con el OAuth real desplegado.
- **Bloqueo por propietario pendiente:** para garantizar que solo la cuenta del propietario pueda entrar, falta configurar una allowlist con su Bungie membership ID. No compartir el enlace como acceso privado hasta completar ese control.
