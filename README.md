# Automatización Tikariy

Herramientas internas de Tikariy para encontrar licitaciones públicas, cotejarlas con el catálogo y hacerles seguimiento.

| Carpeta | Qué es | Guía |
|---|---|---|
| [`bot/`](bot) | **Radar** en Python. Lee SECOP, filtra con el perfil, coteja con el catálogo, guarda en Supabase y manda el boletín diario. Corre en GitHub Actions. | [docs/bot.md](docs/bot.md) |
| [`panel/`](panel) | **Panel web** del CEO, en Next.js, con ingreso por clave + 2FA. | [docs/panel-setup.md](docs/panel-setup.md) |
| [`supabase/`](supabase) | Base de datos compartida: migraciones SQL y configuración. | — |
| [`docs/`](docs) | Guías, avances e identidad de marca. | — |

## Documentación

- [bot.md](docs/bot.md): puesta en marcha y funcionamiento del radar, el boletín y el cotejo.
- [cron-externo.md](docs/cron-externo.md): horarios con cron-job.org. **Los nombres de los workflows no se cambian**, porque cron-job.org los llama por nombre.
- [panel-setup.md](docs/panel-setup.md): instalación y capas de seguridad del panel.
- [identidad-marca.md](docs/identidad-marca.md): colores, tipografía y tono de Tikariy.
- [avances.md](docs/avances.md): bitácora del proyecto.

## Automatizaciones (`.github/workflows/`)

| Workflow | Qué hace | Cuándo |
|---|---|---|
| `radar.yml` | Lee SECOP y actualiza presentables | Cada 3 h |
| `adjudicados.yml` | Actualiza contratos adjudicados | 5:00 |
| `boletin.yml` | Manda el boletín diario | 7:30 |
| `vigilancia.yml` | Vigila cambios en los procesos | Cada hora |
| `bot.yml` | Pruebas del bot | Cuando cambia `bot/` |
| `panel.yml` | Lint, tipos, build y auditoría del panel | Cuando cambia `panel/`, y los lunes |

## Reglas

- **Secretos:** solo en `.env` local (nunca se sube) y en los *secrets* de GitHub o del hosting. Cada carpeta tiene su `.env.example`.
- **Service_role:** la usa **solo el bot**. El panel trabaja con la clave pública, la sesión del usuario y RLS.
- **Migraciones:** van en `supabase/migrations/` y se aplican con `npx supabase db push --remote --yes` **antes** de subir el código que las usa.
