# Radar Tikariy: avances

Estado al **2 de diciembre de 2026**. Para la puesta en marcha y el detalle técnico, ver [backend/radar.md](backend/radar.md) y [COMO-CORRER.md](../COMO-CORRER.md).

## Qué funciona hoy

### 1. Radar SECOP (fase 1), en producción
- Lee los procesos de **SECOP II** y **SECOP I** desde datos.gov.co, los filtra con el perfil de Tikariy (`config/perfil.yaml`), les asigna un puntaje y los guarda en **Supabase**.
- Corre en GitHub Actions (`.github/workflows/radar.yml`). Está programado para cada 3 horas y también se puede lanzar a mano.
- **Primera carga (30 días):** 19.418 procesos leídos, 717 relevantes, 0 omitidos.
- Se verificó que la hora de cierre que entrega SECOP ya viene en hora de Colombia.

### 2. Base de datos en Supabase
- Proyecto `TikariyAutomatico`, conectado con la CLI de Supabase.
- Migración `supabase/migrations/20261201000000_radar_inicial.sql` aplicada. Tablas: `procesos`, `analisis`, `corridas`, `perfiles`; vistas: `v_bandeja` (candidatos abiertos ordenados por puntaje) y `seguimiento`.
- No se repiten procesos (`unique (fuente, id_proceso)`).

### 3. Boletín diario por correo
- Todos los días a las **7:30 a. m.** (hora Colombia) llega un correo con los procesos relevantes (`radar/boletin.py`, `.github/workflows/boletin.yml`).
- Se envía desde una cuenta de Gmail creada solo para el radar, con contraseña de aplicación. Secrets configurados en GitHub: `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `BOLETIN_PARA`.
- **Prueba del 02/12/2026:** enviado y recibido (390 nuevos, 91 cierran pronto).

### 4. Nuevo diseño del boletín (mini-dashboard)
El primer boletín era largo y difícil de leer. Ahora tiene:
- **Tres cifras grandes arriba:** procesos nuevos, procesos que cierran en 3 días o menos y presupuesto total en juego.
- **Una fila por proceso:** relevancia (punto verde = alta, ámbar = media), nombre con enlace a SECOP, entidad, fecha de cierre (en rojo si cierra en 24 h o menos) y valor abreviado ($41 M).
- **Top 10 por sección.** El resto se indica con "+ N más en el archivo adjunto".
- **Archivo adjunto en CSV** con la lista completa (se abre en Excel con columnas separadas).
- Pruebas automáticas: 26, todas pasan.

> ⚠️ Este nuevo diseño está **terminado pero sin subir** a GitHub. Hasta que se haga commit y push, el correo diario sigue saliendo con el formato anterior.

### 5. Confiabilidad (02/12/2026)
- **Vigilancia:** un workflow nuevo (`vigilancia.yml`) revisa cada hora la última corrida exitosa. Si pasan más de 6 horas sin una, manda una alerta por correo y repite el aviso cada 12 horas mientras siga caído. También avisa si Supabase no responde (por ejemplo, si pausó el proyecto).
- **El boletín sale todos los días**, aunque no haya procesos, y al final dice "Última corrida OK: hace X h". Si pasan más de 6 horas, el asunto lleva ⚠️.
- **"Nuevo" ahora significa "no notificado antes".** Hay una marca `procesos.notificado`: lo que ya salió en un boletín no se repite ni infla la cifra.
- **Vencimiento en la bandeja (`v_bandeja`):** se ocultan los procesos cancelados, seleccionados o en borrador de SECOP II. Los de SECOP I se ocultan a los 10 días de publicados o cuando dejan de estar convocados.
- **Revalidación diaria:** antes del boletín, el bot vuelve a consultar por ID los candidatos abiertos (unos 640) para detectar cancelaciones, adendas y cambios de cierre o de estado.
- Migración: `supabase/migrations/20261202000000_vencimiento_y_notificacion.sql`. Pruebas: 31, todas pasan.
- Los horarios automáticos de GitHub ya funcionan: la primera corrida programada fue el 02/12 a las 15:05 UTC.

> ⚠️ **Orden para publicarlo:** primero aplicar la migración (`npx supabase db push`) y después subir el código. Si se sube el código sin la migración, el boletín falla.

### 6. Presentables y adjudicados (03/12/2026)
- **Presentables:** la bandeja y el boletín ahora solo muestran procesos de **5 a 70 millones**. La revalidación diaria saca los de más de 70 M que ya estaban.
- **Documentos de cada presentable:** lista clasificada (pliego, estudio previo, anexos y formatos, adendas, CDP, riesgos…) con enlace. Se refresca a diario. Ficha por proceso con `python -m radar.ficha <ID>`.
- **Adjudicados:** contratos firmados del perfil (cualquier monto) con el ganador y sus datos de contacto (correo, teléfono, dirección, representante legal). Corre a diario. En una prueba de 30 días salieron 708 contratos de 574 proveedores (158 alta, 213 media, 337 baja).
- Migración: `supabase/migrations/20261203000000_adjudicados_y_presentables.sql`. Pruebas: 38, todas pasan.
- Workflow nuevo: `adjudicados.yml` (5:00 a. m. Colombia).

### 7. Orden y base reiniciada (03/12/2026)
- Las tres migraciones se fusionaron en una: `supabase/migrations/20261203100000_esquema.sql`. Se quitó la tabla `entidades`, que nunca se usó.
- El radar ya no guarda todo lo que lee (antes eran ~20.700 procesos para ~475 útiles): solo los relevantes y los que ya estaban.
- Limpieza diaria `limpiar_datos_viejos()`: procesos no relevantes o cerrados hace más de 30 días, y corridas de más de 90 días.
- La base se reinició y se recargó: procesos de 30 días (marcados como ya notificados) y adjudicados de 180 días.

### 8. Boletín con presentables y adjudicados (03/12/2026)
- Un solo correo a las 7:30, sin emojis: **Presentables** a la izquierda y **Adjudicados** a la derecha, 10 tarjetas por lado, emparejadas por fila y con la misma altura.
- Cada tarjeta: monto grande, prioridad (alta o media) y un resumen corto. En presentables: quién contrata, la modalidad, el cierre, los documentos y por qué encaja. En adjudicados: tipo de empresa, cuándo firmó, con quién, la vigencia, el objeto, y el correo y teléfono del ganador.
- Orden: prioridad alta primero; luego los presentables que cierran antes y los adjudicados de mayor valor.
- Dos Excel adjuntos: `presentables_<fecha>.csv` y `adjudicados_<fecha>.csv`.
- Migración `20261204000000_contratos_notificado.sql`: los contratos también tienen marca de "ya notificado". Los 3.504 de la carga inicial quedaron marcados.

### 9. RUP, monto y pantalla Empresa (10/12/2026)
- **Tikariy no tiene RUP.** El perfil tiene un bloque `rup` (`tiene: false`).
  - Afecta a la selección abreviada (incluida la subasta inversa), la licitación y el concurso de méritos.
  - Esos procesos quedan en la bandeja con el motivo "requiere RUP", pero en prioridad baja y sin urgencia: no salen en el boletín.
  - En el panel aparece el chip rojo "Requiere RUP".
- **Monto:** hasta **100 M** en las modalidades sin RUP (mínima cuantía, régimen especial y directa con ofertas). En las que exigen RUP sigue en 70 M.
- **Comparación con Leadcitaciones** (495 alertas, del 23/09 al 10/12, solo SECOP II):
  - Solo el 20 % es del tema según el filtro: alerta por palabras sueltas ("niños", "dotación", "ICBF").
  - Desde el 01/12, el radar tenía 6 de sus 8 procesos del tema.
- **Panel, pantalla Empresa:**
  - Datos fijos de la empresa y documentos (RUT, Cámara de Comercio, cédula, certificación bancaria…).
  - Aviso de vencimiento a los 30 días en Cámara de Comercio, certificación bancaria y parafiscales.
  - Migración `20261210000000_empresa.sql`, ya aplicada.

### 10. Reorganización en backend y frontend (14/12/2026)
- `bot/` pasó a `backend/`, `panel/` a `frontend/` y `supabase/` a `backend/supabase/`. Workflows, Dependabot y `.gitignore` apuntan a las rutas nuevas; los nombres de los workflows no cambian.
- La CLI de Supabase se corre desde `backend/`. En Vercel, el Root Directory pasa a `frontend`.
- Documentación nueva: [COMO-CORRER.md](../COMO-CORRER.md), [arquitectura.md](arquitectura.md), [backend/base-de-datos.md](backend/base-de-datos.md), y la guía del radar reescrita con las reglas vigentes.
- Las bitácoras de arriba conservan las rutas que había en su fecha.

## Pendientes

1. **Aplicar la migración y subir todo** (diseño del boletín + confiabilidad) con commit + push. Después, enviar un boletín de prueba.
2. **Confirmar** que el boletín de las 7:30 a. m. salga solo y que la vigilancia corra cada hora.
3. **Cambiar la contraseña de la base de datos** en Supabase (quedó escrita en un chat).
4. **Validar la calidad del filtro:** comparar 2 semanas contra los correos de Leadcitaciones y confirmar los códigos UNSPSC de `config/perfil.yaml` con el RUP de Tikariy (falta que Tikariy lo comparta).
5. **Fase 2:** análisis con IA de los procesos relevantes y luego un dashboard web (Next.js) sobre `v_bandeja` y `seguimiento`.
6. **Menores:**
   - Actualizar las actions de GitHub que usan Node 20 (deprecado).
   - Corregir los comentarios de hora de `radar.yml`: las horas reales en Colombia son 1:17, 4:17, 7:17, etc.
   - Opcional: mostrar montos grandes como "$88 mil M" en lugar de "$88.036 M".
