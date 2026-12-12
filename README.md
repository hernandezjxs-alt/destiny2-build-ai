# Destiny 2 Build AI

Optimizador de builds de Destiny 2 centrado inicialmente en Hechicero y máximo DPS contra jefes PvE.

## Estado

Fase 0 — base del proyecto. OAuth de Bungie todavía no configurado; no introducir credenciales hasta desplegar y verificar el callback.

## Principios
- OAuth oficial de Bungie; nunca solicitar contraseña de PlayStation.
- Tokens y secretos únicamente en Streamlit Secrets o un gestor de secretos.
- Solo lectura por defecto.
- Cualquier operación para equipar objetos requiere aprobación explícita.
- El DPS se estimará con datos de armas, perks, buffs, debuffs, duración de fase y supuestos documentados; no se presentará como medición exacta cuando falten datos.

## Desarrollo

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Configuración pendiente
1. Registrar aplicación en Bungie Developer Portal.
2. Desplegar en Streamlit Community Cloud y confirmar el subdominio asignado.
3. Registrar el Redirect URI exacto en Bungie.
4. Añadir secretos mediante Streamlit Secrets; nunca subirlos al repositorio.

## Seguridad
No subir API keys, client secrets, access tokens ni refresh tokens a Git.