# Backend

Radar de licitaciones en Python y base de datos de Supabase. Corre en GitHub Actions.

| Carpeta | Qué es |
|---|---|
| `radar/` | El código: lectura de fuentes, filtro, cotejo, adjudicados, colegios, boletín y vigilancia |
| `config/` | Reglas del negocio (`perfil.yaml`) y mapas del catálogo y las fuentes |
| `productos/` | Catálogo de fichas (`catalogo.json`) y tienda de tikariy.co |
| `supabase/` | Migraciones SQL y configuración de la CLI |
| `tests/` | Pruebas (`python -m unittest discover -s tests`) |

Todo se corre desde esta carpeta, con las variables cargadas: `set -a; . ./.env; set +a`.

- Cómo instalar y correr: [COMO-CORRER.md](../COMO-CORRER.md)
- Cómo funciona el radar: [docs/backend/radar.md](../docs/backend/radar.md)
- Base de datos: [docs/backend/base-de-datos.md](../docs/backend/base-de-datos.md)
- Horarios con cron-job.org: [docs/backend/cron-externo.md](../docs/backend/cron-externo.md)
