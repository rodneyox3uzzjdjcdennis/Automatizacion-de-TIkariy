# Arquitectura

Cómo funciona el sistema de punta a punta y con qué tecnologías. Volver al [README](../README.md).

## Flujo

```
                        cron-job.org (horarios exactos, hora Bogotá)
                                     │ dispara el workflow
                                     ▼
 SECOP I ─┐            ┌──────── BACKEND (GitHub Actions) ────────┐
 SECOP II ┤  lectura   │ 1. Lectura y normalización               │
 UNGM ────┼──────────► │ 2. Filtro y puntaje (perfil.yaml)        │
 OEI ─────┘   HTTP     │ 3. Cotejo con el catálogo                │
                       │ 4. Documentos y revalidación             │
                       └───────────────────┬──────────────────────┘
                                           │ escribe (service_role)
                                           ▼
                          SUPABASE (Postgres + RLS + Auth + Storage)
                             │                │               │
                       lee   │          lee con RLS     sin corrida > 6 h
                             ▼                ▼               ▼
                   Boletín 7:30 a. m.   FRONTEND (panel)   Alerta por correo
                      (SMTP)             Next.js · Vercel
```

No hay servidores propios: el cómputo del backend ocurre en GitHub Actions y el del frontend en Vercel. Supabase es la única pieza con estado.

## Etapas

1. **Disparo.** cron-job.org llama a GitHub Actions a la hora exacta. Los `schedule:` de GitHub quedan de respaldo porque llegan tarde.
2. **Lectura.** SECOP I y II por la API Socrata de datos.gov.co, UNGM y OEI por HTTP. Todo se normaliza a la misma forma. Es incremental: desde la última corrida exitosa menos 3 días.
3. **Filtro.** Reglas del negocio en `perfil.yaml`: modalidades, RUP, montos, términos, UNSPSC. Sin IA. Sale prioridad alta, media o baja con el motivo.
4. **Cotejo.** Lo que pide cada proceso contra las 1.033 fichas del catálogo, con % de cobertura.
5. **Documentos y revalidación.** Enlaces a pliegos y anexos; revisión diaria de los abiertos por cancelaciones o adendas.
6. **Adjudicados y colegios.** Contratos firmados con el contacto del ganador, y compras de colegios como prospectos.
7. **Entrega.** Boletín por correo a las 7:30 y panel web del CEO.
8. **Vigilancia.** Alerta si pasan más de 6 horas sin una corrida exitosa.

Detalle en [backend/radar.md](backend/radar.md).

## Tecnologías

| Capa | Tecnología | Para qué |
|---|---|---|
| Backend | Python 3.12, requests, PyYAML, unittest | Lectura, filtro, cotejo, boletín |
| Datos públicos | API Socrata de datos.gov.co; UNGM y OEI | SECOP I y II, contratos, proveedores, documentos |
| Orquestación | GitHub Actions y cron-job.org | Correr el backend a horario |
| Base de datos | Supabase: Postgres, PostgREST, Auth con TOTP, Storage | Datos, vistas, permisos por fila, archivos |
| Migraciones | Supabase CLI | Esquema versionado en `backend/supabase/migrations` |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind 4, Zod | Panel del CEO, todo del lado del servidor |
| Hosting del frontend | Vercel (`panel.tikariy.co`); DNS en Hostinger | Publicación del panel |
| Correo | SMTP | Boletín y alertas |
| Calidad | 118 pruebas, ESLint, `tsc`, `npm audit`, Dependabot | Que nada roto ni vulnerable llegue a `main` |

## Seguridad

- **La llave que salta RLS (`service_role`) solo la tiene el backend**, en los secrets de GitHub. El frontend usa la clave publishable y se niega a arrancar si recibe una secreta.
- **RLS en todas las tablas:** solo lee quien está en `equipo` y tiene sesión con segundo factor. El anónimo no tiene permisos.
- **Registro público apagado** y 2FA obligatorio en el panel.
- **Panel endurecido:** CSP con nonce, cookies httpOnly que caducan a las 12 h sin uso, sesión verificada en cada página y acción, enlaces externos solo a dominios permitidos.
- **Secretos** solo en `.env` locales (fuera de git), en los secrets de GitHub y en las variables de Vercel. Los datos sensibles de la empresa van en `insumos/`, que tampoco se sube.

Detalle en [frontend/panel.md](frontend/panel.md) y [backend/base-de-datos.md](backend/base-de-datos.md).

## Lo que sigue (fase 2)

| Bloque | Estado | Necesita |
|---|---|---|
| F1. Documentos para el SECOP | Pantalla Empresa hecha | Plantillas LaTeX y un contenedor con Tectonic para compilarlas |
| F2. Costos y margen | Sin empezar | Archivo de costos por producto, margen mínimo y capacidad mensual |
| F3. Agente de IA | Sin empezar | API de Claude, solo desde el servidor, con tope de gasto |
| F4. Exportación y campañas | Sin empezar | Brevo, dominio con SPF, DKIM y DMARC, lista de bajas, revisión legal |

Pendientes de infraestructura: publicar el panel (plan de Vercel), pasar las cuentas a nombre de la empresa, rotar la contraseña de la base y revisar el plan de Supabase.
