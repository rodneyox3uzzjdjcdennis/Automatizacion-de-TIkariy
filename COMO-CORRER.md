# Cómo correr

Guía para instalar, correr, probar y publicar el proyecto. Qué hace cada parte: [docs/arquitectura.md](docs/arquitectura.md).

## 1. Requisitos

| Herramienta | Versión | Para |
|---|---|---|
| Git | cualquiera reciente | El repositorio |
| Python | 3.12 | `backend/` |
| Node.js | 24 (ver `frontend/.nvmrc`) | `frontend/` y la CLI de Supabase |
| GitHub CLI (`gh`) | opcional | Lanzar y revisar workflows |

En Windows los comandos de esta guía son para **Git Bash**.

## 2. Clonar y preparar los secretos

```bash
git clone <url-del-repositorio>
cd Automatizacion-de-TIkariy
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Completa los valores. Ninguno de los dos archivos va a git.

| Archivo | Variable | De dónde sale |
|---|---|---|
| `backend/.env` | `SUPABASE_URL` | Supabase → Project Settings → API |
| | `SUPABASE_SERVICE_ROLE_KEY` | Misma pantalla, la clave secreta. Solo el backend la usa |
| | `SOCRATA_APP_TOKEN` | datos.gov.co → Developer Settings → App Token (opcional, sube el límite de consultas) |
| | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD` | Cuenta que envía el boletín (con Gmail, contraseña de aplicación) |
| | `BOLETIN_PARA`, `BOLETIN_DE` | Destinatarios separados por coma; remitente opcional |
| `frontend/.env.local` | `SUPABASE_URL` | La misma URL |
| | `SUPABASE_PUBLISHABLE_KEY` | La clave publishable (`sb_publishable_…`). **Nunca** la service_role: el panel no arranca con ella |

## 3. Backend

Todo se corre **dentro de `backend/`**. El código no lee el `.env` solo: hay que cargarlo en cada terminal.

```bash
cd backend
python -m venv .venv && source .venv/Scripts/activate   # en Mac o Linux: .venv/bin/activate
pip install -r requirements.txt
set -a; . ./.env; set +a                                 # carga las variables
```

### Pruebas

```bash
python -m unittest discover -s tests     # 118 pruebas, no tocan Supabase ni mandan correos
```

### Correr sin tocar la base

```bash
python -m radar.main --dias 2 --sin-db                    # lee y filtra; deja salida/*.csv
python -m radar.adjudicados --dias 7 --sin-db
python -m radar.colegios --dias 7 --sin-db
python -m radar.boletin --prueba --vista-previa salida/boletin.html   # arma el correo sin enviarlo
```

### Correr contra Supabase (lo mismo que hace GitHub Actions)

```bash
python -m radar.main                    # radar incremental (cada 3 h en Actions)
python -m radar.main --dias 30          # releer 30 días
python -m radar.main --revalidar        # revisar los abiertos por ID
python -m radar.adjudicados             # contratos firmados (--dias 180 = carga inicial)
python -m radar.colegios                # compras de colegios
python -m radar.boletin                 # enviar el boletín (una vez al día; --forzar para reenviar)
python -m radar.boletin --vigilar       # revisar la salud y alertar si hace falta
```

### Herramientas sueltas

```bash
python -m radar.ficha CO1.REQ.123 --abrir                 # ficha HTML de un proceso
python -m radar.cotejo CO1.REQ.123                        # ver el cotejo de un proceso
python -m radar.cotejo CO1.REQ.123 -r anexo.pdf --guardar # cotejo con el anexo bajado a mano
python -m radar.cotejo -b "silla infantil apilable"       # buscar en el catálogo
python -m radar.cotejo --todos --forzar [--adjudicados]   # recalcular todos los cotejos
python -m radar.productos --extraer                       # releer los PDF (necesita pip install pymupdf)
python -m radar.productos --cargar                        # subir el catálogo a Supabase
python -m radar.unspsc --actualizar                       # refrescar el diccionario UNSPSC
```

## 4. Base de datos

La CLI de Supabase se corre **desde `backend/`**, que es donde está la carpeta `supabase/`.

```bash
cd backend
npx supabase login                          # una vez
npx supabase link --project-ref <ref>       # una vez; ref en Project Settings
npx supabase migration list --remote        # qué migraciones están aplicadas
npx supabase db push --remote --yes         # aplicar las nuevas
```

**Orden obligatorio:** primero se aplica la migración y después se sube el código que la usa. Reglas en [docs/backend/base-de-datos.md](docs/backend/base-de-datos.md).

## 5. Frontend

```bash
cd frontend
npm ci
npm run dev           # http://localhost:3000
npm run verificar     # lint + tipos + build, igual que en CI
```

Para entrar hace falta un usuario de Supabase Auth con 2FA y una fila en `public.equipo`. Cómo crearlo: [docs/frontend/panel.md](docs/frontend/panel.md), paso 3.

## 6. Automatizaciones (GitHub Actions)

Los secrets del repositorio (**Settings → Secrets and variables → Actions**) son los mismos de `backend/.env`.

```bash
gh workflow run radar.yml --ref main                     # radar ahora
gh workflow run radar.yml --ref main -f dias=30          # releer 30 días
gh workflow run adjudicados.yml --ref main -f dias=180   # carga inicial de adjudicados
gh workflow run boletin.yml --ref main -f prueba=true    # boletín de prueba: [PRUEBA] en el asunto
gh run list --limit 10                                   # últimas corridas
```

Los horarios los pone cron-job.org: [docs/backend/cron-externo.md](docs/backend/cron-externo.md). **No se cambian los nombres de los archivos `.yml`**, porque cron-job.org los llama por nombre.

## 7. Publicar

| Qué | Cómo |
|---|---|
| Backend | `git push` a `main`. Las Actions toman el código nuevo en la siguiente corrida |
| Base de datos | `npx supabase db push --remote --yes` desde `backend/`, **antes** del push |
| Frontend | Vercel despliega solo al hacer push a `main`. Root Directory del proyecto en Vercel: **`frontend`** |

Pasos completos de Vercel, dominio y Auth: [docs/frontend/panel.md](docs/frontend/panel.md).

## 8. Si algo falla

| Síntoma | Revisar |
|---|---|
| Llega la alerta "sin corrida hace más de 6 h" | `gh run list --workflow radar.yml`; si no hay corridas, el token de cron-job.org o el trabajo en cron-job.org |
| El radar lee 0 de SECOP II | Atraso de datos.gov.co: el panel lo muestra en Estado del radar. No es un error del código |
| Error 23503 o columna inexistente | Falta aplicar una migración |
| El panel dice "sin acceso" | Falta la fila en `public.equipo` o el 2FA |
| El panel no arranca | `frontend/.env.local` vacío o con una clave secreta |
| `KeyError: SUPABASE_URL` en local | Falta `set -a; . ./.env; set +a` en esa terminal |
