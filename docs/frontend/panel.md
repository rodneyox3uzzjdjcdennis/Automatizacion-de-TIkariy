# Panel web: instalación y blindaje

Next.js 16 en [`frontend/`](../../frontend), Supabase Auth, pensado para Vercel como `panel.tikariy.co`. Volver al [README](../../README.md); para correrlo en local, ver [COMO-CORRER.md](../../COMO-CORRER.md).

## Capas de seguridad

| Capa | Qué hace |
|---|---|
| Sin registro público | Las cuentas se crean a mano en Supabase y no hay botón de "crear cuenta". |
| Clave + 2FA obligatorio | Se entra con contraseña y además con un código TOTP de una app. Sin 2FA no se ve nada. |
| Lista de equipo | Aunque alguien tenga cuenta y 2FA, solo pasa si está en `public.equipo`. |
| RLS en la base | La base exige `privado.es_equipo()`, es decir, equipo + sesión `aal2`, para leer cada tabla. Aunque el código del panel tuviera un error, la base no entrega datos. |
| Permisos mínimos | `anon` no tiene ningún permiso y `authenticated` solo lee, salvo en `seguimiento`. |
| El navegador no habla con Supabase | Todo pasa por el servidor del panel. La clave pública no llega al navegador. |
| Cookies httpOnly | El JavaScript del navegador no puede leer la sesión, así que un XSS no la roba. Caduca a las 12 h sin uso. |
| Verificación en cada acceso | Cada página y cada acción del servidor revisan sesión, 2FA y membresía (`src/lib/auth.ts`). El `proxy` es solo la primera barrera. |
| CSP con nonce | Solo corren los scripts firmados en cada petición. No se puede embeber en otro sitio (`frame-ancestors 'none'`). |
| Encabezados | HSTS, nosniff, `Referrer-Policy: no-referrer`, `Permissions-Policy`, COOP/CORP, `noindex`. Nada se guarda en cachés compartidas. |
| Sin service_role en Vercel | El panel no tiene ninguna clave que salte RLS. El bot sigue usando la suya solo en GitHub Actions. |
| CI | `.github/workflows/panel.yml` corre auditoría de dependencias, lint, tipos y build en cada cambio y cada lunes. Dependabot propone actualizaciones. |

## Pasos (en orden)

### 1. Aplicar la migración de seguridad

```bash
npx supabase db push --remote --yes
```

Se corre desde `backend/`. Aplica `backend/supabase/migrations/20261207000000_seguridad_panel.sql`. El bot no se afecta porque usa la service_role.

### 2. Ajustes de Auth en Supabase (Dashboard → Authentication)

- **Sign In / Providers → Email**:
  - Desactivar **Allow new users to sign up**.
  - Dejar activo Email.
  - Desactivar **Allow anonymous sign-ins**.
- **Sign In / Providers → Auth providers**: desactivar cualquier proveedor que no se use (Google, etc.).
- **Multi-Factor**: TOTP **Enabled**.
- **Passwords**:
  - Longitud mínima 12, con mayúsculas, minúsculas, dígitos y símbolos.
  - Activar **Prevent use of leaked passwords**, si el plan lo tiene.
- **URL Configuration**:
  - Site URL `https://panel.tikariy.co`.
  - Redirect URLs: solo `https://panel.tikariy.co/**`.
- **Rate Limits**: dejar los valores por defecto o bajar los intentos de ingreso.

### 3. Crear la cuenta del CEO

1. Authentication → Users → **Add user → Create new user**: su correo, una contraseña larga y **Auto Confirm User**.
2. SQL Editor:

   ```sql
   insert into public.equipo (user_id, nombre)
   select id, 'Nombre del CEO' from auth.users where email = 'correo-del-ceo@...';
   ```

3. El primer ingreso conviene hacerlo **con él presente**: al entrar le pide escanear el QR con su app de autenticación. Si alguien tuviera su clave antes de ese paso, podría registrar su propio 2FA.
4. Repetir con tu cuenta si vas a probar el panel.

Para quitar a alguien: `delete from public.equipo where user_id = ...`, y además eliminar el usuario en Auth.

### 4. Proyecto en Vercel (en la cuenta donde ya vive tikariy.co)

1. El dueño de la cuenta de GitHub del repositorio instala la app de Vercel en ese repo, **solo en ese repo**, no en todos.
2. Vercel → Add New → Project → importar el repo:
   - **Root Directory**: `frontend`. Si el proyecto ya existía con `panel`, cambiarlo en Settings → Build and Deployment antes del siguiente push.
   - Framework: Next.js. Lo demás sale de `frontend/vercel.json`.
3. **Settings → Environment Variables**, solo para Production y Preview:
   - `SUPABASE_URL` = `https://zivxdqkyelysofpvznhp.supabase.co`
   - `SUPABASE_PUBLISHABLE_KEY` = la publishable (`sb_publishable_…`) o la anon.
   - Marcarlas como **Sensitive**.
   - **Nunca** la service_role. El panel se niega a arrancar si la recibe.
4. **Settings → Deployment Protection**: **Vercel Authentication** en *Standard Protection*. Así las previews solo las ven miembros del equipo de Vercel.
5. **Settings → Git**: rama de producción `main`.
6. **Settings → General**: desactivar **Vercel Toolbar** en producción y previews.

### 5. Dominio `panel.tikariy.co`

1. Vercel → proyecto → Settings → Domains → agregar `panel.tikariy.co`.
2. El DNS de tikariy.co está en Hostinger (`dns-parking.com`). Allá crear el registro que indique Vercel, normalmente `CNAME panel → cname.vercel-dns.com`. No tocar los registros del sitio actual.
3. Vercel emite el certificado solo. HSTS ya va en los encabezados.

### 6. Comprobar

- Abrir `https://panel.tikariy.co`: debe pedir el ingreso.
- Entrar con clave, registrar 2FA y ver la tabla de Inicio con números. Si sale "sin acceso", falta la fila en `equipo` o la migración.
- Revisar los encabezados en https://securityheaders.com: debería dar A o A+.

## Desarrollo local

```bash
cd frontend
cp .env.example .env.local   # completar la clave publishable
npm ci
npm run dev                  # http://localhost:3000
npm run verificar            # lint + tipos + build, igual que en CI
```

## Pendientes de blindaje que dependen del plan

- **Vercel Hobby no permite uso comercial.** Para un panel de empresa corresponde Pro. Pro además da reglas de firewall, por ejemplo limitar intentos a `/ingresar` o bloquear países.
- Si la cuenta de Supabase pasa a Pro: **time-box de sesión** (vida máxima absoluta) y protección de contraseñas filtradas.
