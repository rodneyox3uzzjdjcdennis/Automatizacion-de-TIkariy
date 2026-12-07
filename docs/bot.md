# Tikariy Radar: bot de licitaciones (fase 1)

Código en [`bot/`](../bot). Volver al [README](../README.md).

Lee los procesos nuevos de **SECOP II** y **SECOP I** desde datos abiertos (datos.gov.co) cada 3 horas. Los filtra con el perfil de Tikariy, les da un puntaje y los guarda en **Supabase**. Reemplaza el rastreo de Leadcitaciones.

```
GitHub Actions (cada 3 h) → datos.gov.co (SECOP II p6dx-8zbt · SECOP I f789-7hwg)
   → normaliza → filtro y puntaje (config/perfil.yaml) → Supabase (procesos, analisis, corridas)
   → CSV de candidatos + resumen en la pestaña Actions
```

## Puesta en marcha (unos 15 minutos)

### 1. Crear las tablas en Supabase
Todo el esquema está en una sola migración: `supabase/migrations/20261203100000_esquema.sql`. Con la CLI vinculada al proyecto:
`npx supabase db push --remote --yes` (proyecto nuevo) o `npx supabase db reset --linked` (borra todo y lo crea de cero).
Sin CLI: Supabase → **SQL Editor** → pegar el archivo → **Run**.

### 2. Copiar las llaves de Supabase
En **Project Settings → API**, copia:
- **Project URL**, que será `SUPABASE_URL`.
- **service_role key** (la secreta, no la `anon`), que será `SUPABASE_SERVICE_ROLE_KEY`.

> La service_role key salta la seguridad de filas. Va **solo** en los *secrets* de GitHub; nunca en el código ni en el dashboard.

### 3. (Opcional, recomendado) Sacar el token de datos.gov.co
Crea una cuenta en datos.gov.co. Luego ve a **Developer Settings → Create New App Token** y copia el *App Token*, que será `SOCRATA_APP_TOKEN`. Sin token el bot funciona igual, pero con un límite de consultas más bajo.

### 4. Subir el código y configurar los secrets
1. Sube esta carpeta al repositorio (con la carpeta oculta `.github` incluida).
2. En GitHub ve a **Settings → Secrets and variables → Actions → New repository secret**.
3. Crea los tres secrets del paso anterior.

### 5. Primera carga
En GitHub ve a **Actions → Radar SECOP → Run workflow** con `dias = 30`, y a **Actions → Adjudicados → Run workflow** con `dias = 180`. Desde ahí todo corre solo: el radar cada 3 horas (relee los últimos 3 días) y los adjudicados una vez al día.

**Qué se guarda:** solo los procesos relevantes (y los que ya estaban, para registrar si cierran o se cancelan). Cada mañana, antes del boletín, `limpiar_datos_viejos()` borra los procesos que dejaron de ser relevantes o cerraron hace más de 30 días (con su análisis y documentos) y las corridas de más de 90 días. Los contratos y proveedores no se borran: son la base de contactos. Lo que tenga seguimiento del equipo tampoco se borra.

Revisa el resultado en:
- **Actions:** el resumen de cada corrida y el CSV descargable.
- **Supabase → Table editor → `v_bandeja`:** los candidatos abiertos, ordenados por puntaje.
- **Supabase → `corridas`:** la bitácora (leídos, relevantes, errores).

## Probar en tu computador

Todos los comandos del bot se corren **dentro de `bot/`**. Las rutas de esta guía (`config/`, `productos/`, `salida/`) son relativas a esa carpeta.

```bash
cd bot
pip install -r requirements.txt
python -m unittest discover -s tests       # 77 pruebas
python -m radar.main --dias 2 --sin-db     # consulta real sin escribir en Supabase → salida/*.csv
```

Con base de datos:

```bash
export SUPABASE_URL=...
export SUPABASE_SERVICE_ROLE_KEY=...
python -m radar.main --dias 7
```

## Cómo decide el filtro

Todo se configura en **`config/perfil.yaml`**. Cada cambio genera una nueva versión del perfil, que queda guardada en la tabla `perfiles`.

| Regla | Efecto |
|---|---|
| Modalidad directa o régimen especial (salvo "con ofertas"), enajenación, concurso de méritos | Descartado |
| Precio fuera de $5 millones – $3.000 millones | Descartado (sin precio: se deja pasar y se marca) |
| Fecha de cierre ya pasada | Descartado |
| Término de **producto** (material didáctico, juguetes, psicomotricidad…) o código **UNSPSC** del perfil | Relevante |
| Término de **contexto** (primera infancia, ICBF, CDI, niños…) **más** uno de **compra** (dotación, suministro…) | Relevante |
| Término de **exclusión** (obra, interventoría, servicios profesionales…) sin producto ni UNSPSC | Descartado |

**Puntaje 0 a 100:** producto 40, +10 si hay varios; UNSPSC 25; contexto con compra 20; región prioritaria 10; cuantía en rango 10; exclusión −30. Con 60 o más el nivel es **alta**, de 35 a 59 **media**, y por debajo **baja**.

Ningún proceso se borra: los descartados quedan en `analisis` con su `motivo`, para poder auditar por qué no salió algo.

## Pendientes y advertencias

- **Rezago de datos abiertos.** Los datasets se actualizan una vez al día. Por eso el bot relee 3 días en cada corrida. Durante 2 semanas hay que comparar contra los correos de Leadcitaciones: todo lo que llegue allí debe estar en `procesos`.
- **Hora de cierre (verificado el 2026-12-01).** `fecha_de_recepcion_de` llega sin zona horaria y está en **hora de Colombia**. En 15.138 procesos los cierres se concentran a las 8:00, 10:00 y 17:00, con un bajón a las 13:00 (almuerzo). Si estuvieran en UTC, el patrón aparecería corrido 5 horas. Los cierres de madrugada son 42 casos aislados de la fuente.
- **SECOP I no trae fecha de cierre** en datos abiertos. Esos procesos aparecen con cierre vacío y hay que verificarlo en el enlace.
- **Códigos UNSPSC.** Las familias de `perfil.yaml` hay que confirmarlas contra el RUP real de Tikariy.
- **Repositorio privado.** Mantén el repositorio privado: GitHub desactiva los cron de repositorios públicos sin actividad en 60 días.
- **Horarios puntuales.** Los crons de GitHub llegan tarde o no llegan; los flujos los dispara cron-job.org a la hora exacta y los `schedule:` quedan de respaldo. Configuración en [cron-externo.md](cron-externo.md). El boletín sale una sola vez por día (`--forzar` para reenviarlo).

## Boletín diario por correo

Todos los días a las 7:30 a. m. (hora Colombia), `.github/workflows/boletin.yml` envía un correo con dos secciones:
- **Cierran pronto:** relevantes de nivel alta o media que cierran en `dias_urgente` días o menos (ver `perfil.yaml`).
- **Nuevos:** candidatos de nivel alta o media que aparecieron en las últimas 24 horas.

Cada sección muestra máximo 30 procesos. Si no hay novedades, no se envía nada.

Para activarlo, crea estos *repository secrets* además de los de Supabase:

| Secret | Ejemplo con Gmail |
|---|---|
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` (opcional) |
| `SMTP_USER` | la cuenta que envía |
| `SMTP_PASSWORD` | contraseña de aplicación de Google (Cuenta → Seguridad → Verificación en dos pasos → Contraseñas de aplicaciones) |
| `BOLETIN_PARA` | `ana@tikariy.com,luis@tikariy.com` |
| `BOLETIN_DE` | opcional; por defecto `SMTP_USER` |

Para verlo sin enviarlo: `python -m radar.boletin --vista-previa salida/boletin.html`.

## Dos categorías: presentables y adjudicados

**Presentables** son los procesos abiertos del perfil con presupuesto entre 5 y **70 millones** (`cuantia` en `config/perfil.yaml`). Son los que salen en la bandeja (`v_bandeja`, `v_presentables`) y en el boletín.
- Cada día, antes del boletín, se guarda en la tabla `documentos` la lista de archivos de cada uno: estudio previo, pliego o invitación, anexos y formatos, adendas, CDP, matriz de riesgos, etc. Viene del dataset *SECOP II – Archivos Descarga Histórico 2026* (`dmgg-8hin`) y cada archivo queda clasificado por tipo.
- Los archivos **no se descargan solos**: SECOP rechaza las descargas automáticas (HTTP 403). Los enlaces sí abren desde el navegador.
- Ficha de un proceso (datos completos + documentos en orden para armar la oferta):
  `python -m radar.ficha CO1.REQ.11136804 --abrir` → `salida/fichas/CO1.REQ.11136804.html`
- SECOP I no publica sus documentos en datos abiertos: para esos procesos la ficha solo trae el enlace.
- ⚠️ El dataset de documentos cambia de id cada año (`DATASET_DOCUMENTOS` en `radar/secop.py`). En enero de 2027 hay que poner el de "Histórico 2027".

**Adjudicados** son los contratos ya firmados cuyo objeto es del perfil, sin importar el monto. Sirven para contactar al ganador y ofrecerle lo que necesita para cumplir el contrato.
- `adjudicados.yml` corre todos los días a las 5:00 a. m. Lee *SECOP II – Contratos Electrónicos* (`jbjy-vk9h`) y cruza al ganador con *Proveedores Registrados* (`qmzu-gj57`), que trae correo, teléfono, dirección y representante legal.
- Tablas `contratos` y `proveedores`. Vistas `v_adjudicados` (un renglón por contrato) y `v_directorio_proveedores` (uno por proveedor, con cuántos contratos y por cuánto).
- Carga inicial: Actions → Adjudicados → Run workflow → `dias` = 180.
- El nivel `baja` trae ruido (pólizas, elementos de protección personal). Para contactar, usa `alta` y `media`.
- ⚠️ Muchos ganadores son **personas naturales**. Sus datos son públicos en SECOP, pero usarlos para email marketing exige cumplir la Ley 1581 de 2012 (habeas data): autorización o base legal, aviso de privacidad y opción de darse de baja.

`fuente` ya no está limitada a `secop1`/`secop2`, para poder sumar otros portales (por ejemplo, Fiduprevisora).

## Catálogo de productos y cotejo con un proceso

Los PDF de `productos/` (fichas técnicas ICBF, MEN, kits FAMI, libros) se leen **una sola vez** y quedan en:
- `productos/catalogo.json`: todas las fichas con nombre, elemento análogo, categoría, clasificación, UNSPSC, descripción, especificaciones, requerimientos, vida útil, página y texto completo.
- `productos/catalogo_indice.csv`: una línea por producto, sin texto largo, para mirar o buscar rápido.
- Tabla `productos` en Supabase (migración `20261205000000_productos.sql`), con la función `buscar_productos('texto')`.

```bash
python -m radar.productos --extraer   # se corre de nuevo solo si cambian o se agregan PDF en productos/
python -m radar.productos --cargar    # sube el catálogo a Supabase (borra las fichas que ya no estén)
```
Un PDF que no es catálogo (p. ej. el pliego de Buenaventura) queda listado en `documentos_sin_catalogo`. Los archivos repetidos se omiten.

Extraer necesita `pip install pymupdf` (solo en el computador; el bot en Actions no lo usa).

### Cotejo automático: qué pide cada proceso contra lo que tenemos
El bot lo hace solo, sin IA, después de cada lectura (cada 3 h) y en la revalidación diaria antes del boletín. Guarda el resultado en la tabla **`cotejos`** y en la vista **`v_presentables_cotejo`** (base del dashboard). Solo recalcula los procesos nuevos o los que se cotejaron con otra versión del catálogo.

- **Qué es "lo que piden"**: cada código UNSPSC del proceso (SECOP II trae el principal y los adicionales; SECOP I, la clase). El nombre de cada código sale de `config/unspsc_clases.json`, que se arma con `python -m radar.unspsc --actualizar`. Además se mira qué líneas y productos del catálogo nombra el objeto ("menaje", "colchonetas", "mobiliario escolar").
- **Qué es "lo que tenemos"**: cada ficha del catálogo cae en familias UNSPSC según `config/catalogo_unspsc.yaml`, editable si Tikariy suma o quita líneas. También cuenta si el código coincide exacto con una ficha del Anexo 1 del MEN.
- **Resultado por proceso**: cada código como LO TENEMOS / NO LO MANEJAMOS con las fichas que mejor encajan, cobertura (códigos que tenemos ÷ pedidos), veredicto **alto** (≥ 60 %), **parcial**, **bajo** o **sin_datos**, una línea de resumen ("Tenemos 4 de 15 categorías: Muebles…; no manejamos: Harina…") y las fichas sugeridas para la oferta.
- ⚠️ Es un cruce **por categoría**: el detalle por ítem y especificación está en el anexo técnico, que SECOP no deja descargar de forma automática (403).

```bash
python -m radar.cotejo CO1.REQ.123                        # ver el cotejo automático de un proceso
python -m radar.cotejo --todos [--forzar]                 # cotejar toda la bandeja y guardar (lo que hace el bot)
python -m radar.cotejo CO1.REQ.123 -r anexo.pdf --guardar # detalle con el anexo bajado a mano (pdf, xlsx, csv o txt)
python -m radar.cotejo -b "silla infantil apilable"       # buscar en el catálogo
```
Con el anexo, cada ítem sale como **LO TENEMOS** (puntaje ≥ 0,70), **PARECIDO** (≥ 0,45; revisar especificaciones contra la ficha indicada) o **NO LO MANEJAMOS**. Con `--guardar` reemplaza el cotejo automático de ese proceso (`fuente_cotejo = 'anexo'`) y el bot ya no lo sobrescribe.

## Siguiente fase
1. Análisis con IA de los relevantes: resumen, línea de Tikariy, riesgos y decisión AVANZAR / REVISAR / DESCARTAR (columnas ya creadas en `analisis`).
2. Dashboard (Next.js + Supabase Auth) sobre `v_bandeja` y `seguimiento`.
