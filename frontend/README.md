# Frontend

Panel web del CEO en Next.js 16, con ingreso por clave y 2FA. Lee Supabase solo desde el servidor, con la sesión del usuario y RLS.

## Páginas (`src/app/(panel)/`)

| Ruta | Qué muestra |
|---|---|
| `/` | Resumen: la versión web del boletín |
| `/presentables` | Procesos a los que Tikariy se puede presentar, con cotejo, documentos, requisitos y seguimiento |
| `/adjudicados` | Contratos firmados con el contacto del ganador |
| `/colegios` | Colegios que compran del tema (prospectos) |
| `/seguimiento` | Estado interno de los casos |
| `/competencia` | Directorio de proveedores que ganan |
| `/catalogo` | Búsqueda en el catálogo de fichas |
| `/empresa` | Datos y documentos de Tikariy, con vencimientos |
| `/radar` | Estado de las corridas y atraso de SECOP II |

Fuera del layout: `/ingresar` (clave y 2FA) y `/sin-acceso`.

## Código

| Ruta | Qué es |
|---|---|
| `src/proxy.ts` | CSP con nonce y refresco de sesión (en Next 16 reemplaza al middleware) |
| `src/lib/auth.ts` | `exigirSesion()`: sesión, 2FA y fila en `equipo`. Se llama en cada página y cada acción |
| `src/lib/env.ts` | Variables de entorno; rechaza claves secretas |
| `src/lib/datos.ts`, `colegios.ts`, `empresa.ts` | Consultas a Supabase |
| `src/lib/formato.ts`, `requisitos.ts`, `contacto.ts` | Formato de montos y fechas, requisitos por modalidad, enlaces de contacto |
| `src/components/` | Componentes de interfaz |

Reglas de diseño: Montserrat, sin tarjetas, sin estilos en línea (la CSP los bloquea). Marca en [docs/frontend/identidad-marca.md](../docs/frontend/identidad-marca.md).

- Cómo correrlo: [COMO-CORRER.md](../COMO-CORRER.md), sección 5
- Publicación y seguridad: [docs/frontend/panel.md](../docs/frontend/panel.md)
