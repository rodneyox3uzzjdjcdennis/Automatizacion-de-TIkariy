# Automatización Tikariy

Herramientas internas de Tikariy para encontrar compras públicas de juguetes y mobiliario educativo, cotejarlas con el catálogo y hacerles seguimiento.

**Para empezar:** [COMO-CORRER.md](COMO-CORRER.md). **Para entender el sistema:** [docs/arquitectura.md](docs/arquitectura.md).

## Estructura

```
.
├── backend/              Radar en Python (corre en GitHub Actions)
│   ├── radar/            Lectura de fuentes, filtro, cotejo, boletín
│   ├── config/           Reglas del negocio (perfil.yaml) y mapas
│   ├── productos/        Catálogo de fichas
│   ├── supabase/         Migraciones SQL de la base
│   └── tests/            Pruebas
├── frontend/             Panel web del CEO (Next.js, ingreso con 2FA)
│   └── src/              Páginas, consultas y componentes
├── docs/                 Documentación
│   ├── arquitectura.md   Flujo, tecnologías, seguridad y lo que sigue
│   ├── backend/          Radar, base de datos y horarios
│   ├── frontend/         Panel (publicación y seguridad) e identidad de marca
│   └── avances.md        Bitácora
├── .github/workflows/    Automatizaciones
└── COMO-CORRER.md        Instalar, correr, probar y publicar
```

| Parte | Tecnología | Corre en |
|---|---|---|
| [`backend/`](backend) | Python 3.12 | GitHub Actions, disparado por cron-job.org |
| [`frontend/`](frontend) | Next.js 16, TypeScript | Vercel (`panel.tikariy.co`) |
| Base de datos | Supabase (Postgres, Auth, Storage) | Supabase |

## Documentación

| Guía | Qué tiene |
|---|---|
| [COMO-CORRER.md](COMO-CORRER.md) | Requisitos, secretos, comandos, migraciones, publicación y qué hacer si algo falla |
| [arquitectura.md](docs/arquitectura.md) | El flujo de punta a punta, tecnologías, seguridad y fase 2 |
| [backend/radar.md](docs/backend/radar.md) | Fuentes, filtro, cotejo, adjudicados, colegios, boletín y vigilancia |
| [backend/base-de-datos.md](docs/backend/base-de-datos.md) | Tablas, vistas, permisos y migraciones |
| [backend/cron-externo.md](docs/backend/cron-externo.md) | Horarios con cron-job.org |
| [frontend/panel.md](docs/frontend/panel.md) | Capas de seguridad y publicación del panel en Vercel |
| [frontend/identidad-marca.md](docs/frontend/identidad-marca.md) | Colores, tipografía y tono de Tikariy |
| [avances.md](docs/avances.md) | Bitácora del proyecto |

## Automatizaciones (`.github/workflows/`)

| Workflow | Qué hace | Cuándo |
|---|---|---|
| `radar.yml` | Lee las fuentes, filtra, coteja y guarda | Cada 3 h |
| `adjudicados.yml` | Contratos firmados y compras de colegios | 5:00 |
| `boletin.yml` | Revalida los abiertos y manda el boletín | 7:30 |
| `vigilancia.yml` | Alerta si el radar dejó de correr | Cada hora |
| `bot.yml` | Pruebas del backend | Cuando cambia `backend/` |
| `panel.yml` | Auditoría, lint, tipos y build del frontend | Cuando cambia `frontend/`, y los lunes |

**Los nombres de los workflows no se cambian:** cron-job.org los llama por nombre.

## Reglas

- **Secretos:** solo en `backend/.env` y `frontend/.env.local` (nunca se suben) y en los secrets de GitHub o de Vercel. Cada carpeta tiene su `.env.example`.
- **service_role:** la usa **solo el backend**. El frontend trabaja con la clave publishable, la sesión del usuario y RLS.
- **Migraciones:** van en `backend/supabase/migrations/` y se aplican desde `backend/` con `npx supabase db push --remote --yes`, **antes** de subir el código que las usa.
- **Datos sensibles de la empresa:** en `insumos/`, que no se sube.
