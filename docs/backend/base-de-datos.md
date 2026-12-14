# Backend: base de datos (Supabase)

Proyecto **TikariyAutomatico** en Supabase: Postgres, PostgREST, Auth y Storage. El esquema está versionado en [`backend/supabase/migrations/`](../../backend/supabase/migrations). Volver al [README](../../README.md).

## Quién escribe y quién lee

| Cliente | Llave | Permisos |
|---|---|---|
| Backend (GitHub Actions) | `service_role` | Todo: salta RLS. Vive solo en los secrets de GitHub y en `backend/.env`. |
| Frontend (panel) | Clave publishable más la sesión del usuario | Solo lo que dejen las políticas RLS. |
| Anónimo | — | Nada. |

Las políticas usan `privado.es_equipo()`: el usuario tiene que estar en `public.equipo` y tener sesión con segundo factor (`aal2`). Con eso, `authenticated` solo lee, salvo en las tablas de seguimiento y de empresa, que el equipo edita desde el panel (columna "La escribe").

## Tablas

| Tabla | Qué guarda | La escribe |
|---|---|---|
| `procesos` | Procesos relevantes de todas las fuentes (`fuente`: secop1, secop2, ungm, oei) | Backend |
| `perfiles` | Cada versión de `config/perfil.yaml` | Backend |
| `analisis` | Resultado del filtro por proceso y versión de perfil: nivel, puntaje, motivo. Tiene columnas reservadas para la IA | Backend |
| `cotejos` | Cotejo de cada presentable contra el catálogo | Backend |
| `documentos` | Enlaces a los documentos de cada presentable, con tipo | Backend |
| `corridas` | Bitácora de cada ejecución: leídos, relevantes, errores, atraso de SECOP II | Backend |
| `contratos` | Contratos adjudicados del tema | Backend |
| `proveedores` | Ganadores con su contacto | Backend |
| `cotejos_contratos` | Qué del catálogo se le podría vender a cada ganador | Backend |
| `compras_colegios` | Compras de colegios por régimen especial | Backend |
| `productos` | Catálogo de fichas, con búsqueda `buscar_productos('texto')` | Backend |
| `equipo` | Usuarios que pueden entrar al panel | A mano, por SQL |
| `seguimiento` | Estado interno de cada presentable | Panel |
| `seguimiento_proveedores` | Estado de contacto con cada ganador | Panel |
| `seguimiento_colegios` | Estado de contacto con cada colegio | Panel |
| `empresa`, `documentos_empresa` | Datos fijos de Tikariy y sus documentos (RUT, Cámara, cédula…) con vencimiento | Panel |

**Storage:** bucket privado `empresa` (máximo 8 MB por archivo). El panel lo lee con URLs firmadas de 60 segundos.

## Vistas

| Vista | Para qué |
|---|---|
| `v_bandeja` | Candidatos abiertos, ordenados por puntaje, sin cancelados ni vencidos |
| `v_presentables`, `v_presentables_cotejo` | Presentables con su cotejo |
| `v_adjudicados` | Un renglón por contrato, con el ganador |
| `v_directorio_proveedores` | Un renglón por proveedor, con cuántos contratos y por cuánto |
| `v_colegios` | Colegios con sus compras del tema |

## Migraciones

| Archivo | Qué hace |
|---|---|
| `20261203100000_esquema.sql` | Esquema base: procesos, análisis, contratos, documentos, vistas |
| `20261204000000_contratos_notificado.sql` | Marca de "ya notificado" en contratos |
| `20261205000000_productos.sql` | Catálogo y búsqueda |
| `20261206000000_cotejo_contratos.sql` | Cotejo de los adjudicados |
| `20261207000000_seguridad_panel.sql` | `equipo`, `privado.es_equipo()` y RLS |
| `20261208000000_seguimiento_panel.sql` | Seguimiento de proveedores |
| `20261210000000_empresa.sql` | Empresa, documentos y bucket |
| `20261212000000_fuentes_externas.sql` | UNGM y OEI como fuentes |
| `20261213000000_colegios.sql` | Compras y seguimiento de colegios |

**Reglas:**
1. Cada cambio de esquema es una migración nueva en `backend/supabase/migrations/`, con fecha en el nombre. Nunca se edita una que ya se aplicó.
2. Se aplica **antes** de subir el código que la usa: si no, el backend o el panel fallan.
3. Desde `backend/`: `npx supabase db push --remote --yes`. Para ver el estado: `npx supabase migration list --remote`.
