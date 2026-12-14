# Backend: el radar de licitaciones

Código en [`backend/`](../../backend). Para instalarlo y correrlo, ver [COMO-CORRER.md](../../COMO-CORRER.md). Volver al [README](../../README.md).

El radar lee las compras públicas, se queda con las que Tikariy puede vender, las coteja con el catálogo, las guarda en Supabase y manda un boletín diario. Corre solo en GitHub Actions; no hay servidores propios.

```
cron-job.org → GitHub Actions
  → lectura: SECOP I y II (datos.gov.co), UNGM y OEI
  → normaliza → filtro y puntaje (config/perfil.yaml) → cotejo con el catálogo
  → Supabase (procesos, analisis, cotejos, documentos, contratos…)
  → boletín por correo a las 7:30 y panel web
```

Todos los comandos se corren **dentro de `backend/`**. Las rutas de esta guía (`config/`, `productos/`, `salida/`) son relativas a esa carpeta.

## Estructura

| Ruta | Qué es |
|---|---|
| `radar/main.py` | Corrida del radar: lee, filtra, coteja y guarda. También `--revalidar`. |
| `radar/secop.py` | Lectura de SECOP I y II por la API Socrata de datos.gov.co. |
| `radar/externas.py` | Lectores de UNGM y OEI, con la misma forma de registro que SECOP II. |
| `radar/filtro.py` | Filtro y puntaje, sin IA. |
| `radar/cotejo.py` | Cruce de lo que pide un proceso contra el catálogo. |
| `radar/productos.py` | Extracción del catálogo desde los PDF y la tienda de tikariy.co. |
| `radar/unspsc.py` | Diccionario UNSPSC en español (clase → nombre). |
| `radar/documentos.py` | Lista de documentos de cada presentable, con enlace. |
| `radar/adjudicados.py` | Contratos firmados del tema y contacto de quien ganó. |
| `radar/colegios.py` | Compras de colegios por régimen especial (prospectos). |
| `radar/boletin.py` | Boletín por correo y vigilancia (`--vigilar`). |
| `radar/ficha.py` | Ficha HTML de un proceso para preparar la oferta. |
| `radar/supabase_db.py` | Escritura en Supabase por PostgREST, sin librerías extra. |
| `config/perfil.yaml` | Reglas del negocio: modalidades, RUP, montos, términos, UNSPSC y puntaje. |
| `config/catalogo_unspsc.yaml`, `fichas_por_clase.yaml` | Qué familias UNSPSC cubre el catálogo y qué fichas sirven a cada clase. |
| `config/fuentes_externas.yaml` | Inventario de fuentes fuera de SECOP (las que tienen `lector:` ya se leen). |
| `productos/` | `catalogo.json`, `catalogo_indice.csv`, `tienda_tikariy.json`. Los PDF originales no van a git. |
| `supabase/` | Migraciones SQL y configuración de la CLI. Ver [base-de-datos.md](base-de-datos.md). |
| `tests/` | 118 pruebas con `unittest`. |
| `salida/` | CSV y vistas previas locales (no va a git). |

Dependencias: solo `requests` y `PyYAML`. Extraer el catálogo de los PDF pide además `pymupdf`, solo en el computador.

## Fuentes

| Fuente | Dataset o sitio | Qué trae |
|---|---|---|
| SECOP II procesos | `p6dx-8zbt` | Procesos abiertos |
| SECOP I procesos | `f789-7hwg` | Procesos abiertos (sin fecha de cierre) |
| SECOP II documentos | `dmgg-8hin` (Histórico 2026) | Pliegos, anexos, adendas: solo enlaces |
| SECOP II contratos | `jbjy-vk9h` | Contratos firmados (adjudicados y colegios) |
| Proveedores registrados | `qmzu-gj57` | Correo, teléfono y representante del ganador |
| UNGM | ungm.org, filtrado por Colombia | Compras de agencias de la ONU (OIM, UNICEF, PNUD…) |
| OEI | sitio de licitaciones de la OEI Colombia | Convocatorias |

UNGM y OEI no publican presupuesto: llegan con `precio_base = 0` y el filtro las marca "sin precio publicado". Findeter tiene antibots y no se salta. SECOP rechaza las descargas automáticas de documentos (HTTP 403): solo se guardan los enlaces.

**Ventana de lectura.** Cada corrida lee desde la última corrida exitosa menos 3 días. SECOP II tiene ventana propia porque el dataset se atrasa: lee desde el último dato que publicó menos 1 día, y si el atraso pasa de 36 horas lo anota en `corridas.estadisticas` y el panel lo muestra.

## Cómo decide el filtro

Todo está en `config/perfil.yaml`. Cada cambio genera una versión nueva del perfil, guardada en la tabla `perfiles`.

| Regla | Efecto |
|---|---|
| Contratación directa, régimen especial, enajenación, concurso de méritos (salvo "con ofertas") | Descartado |
| Modalidad que exige RUP (selección abreviada, subasta, licitación) | Queda, pero en prioridad baja con el motivo "requiere RUP": Tikariy no tiene RUP |
| Presupuesto fuera de 5 M a 100 M (sin RUP) o de 5 M a 70 M (con RUP) | Descartado. Sin precio: pasa y se marca |
| Cierre ya pasado | Descartado |
| Término de producto (material didáctico, juguetes, psicomotricidad…) o UNSPSC del perfil | Relevante |
| Contexto (primera infancia, ICBF, CDI…) más compra (dotación, suministro…) | Relevante |
| Exclusión (obra, interventoría, imprenta, POP…) sin producto ni UNSPSC | Descartado |

**Puntaje de 0 a 100:** producto 40 (+10 si hay varios), UNSPSC 25 (10 si es secundario), contexto con compra 20, región prioritaria 10, monto en rango 10, exclusión −30. Desde 60 es **alta**, de 35 a 59 **media**, y abajo **baja**. El boletín manda alta y media.

Nada se borra al filtrar: los descartados quedan en `analisis` con su motivo, para auditar por qué no salió algo.

## Cotejo con el catálogo

Corre solo, sin IA, después de cada lectura y en la revalidación diaria. El resultado queda en `cotejos` y en la vista `v_presentables_cotejo`.

- **Lo que piden:** los códigos UNSPSC del proceso y las líneas que nombra el objeto ("menaje", "colchonetas", "mobiliario").
- **Lo que tenemos:** 1.033 fichas (tienda de tikariy.co primero, luego anexos técnicos del ICBF y el MEN), cada una en familias UNSPSC según `config/catalogo_unspsc.yaml`.
- **Resultado:** cada código como LO TENEMOS o NO LO MANEJAMOS, cobertura en %, veredicto **alto** (60 % o más), **parcial**, **bajo** o **sin_datos**, y fichas sugeridas.
- Es un cruce por categoría: el detalle por ítem está en el anexo técnico, que se puede pasar a mano con `-r`.
- Si cambia el catálogo o el yaml, cambia la huella y las corridas recalculan solas.

## Presentables, adjudicados y colegios

- **Presentables:** procesos abiertos del perfil dentro del rango de monto. Salen en `v_bandeja`, `v_presentables`, el boletín y el panel. Antes del boletín se revalidan por ID (cancelaciones, adendas, cambios de cierre) y se refresca su lista de documentos.
- **Adjudicados:** contratos firmados del tema, de cualquier monto, con el contacto del ganador. Sirven para ofrecerle lo que necesita para cumplir. Cerca del 26 % son personas naturales: usarlos para marketing exige cumplir la Ley 1581.
- **Colegios:** los fondos de servicios educativos compran por régimen especial y publican después de contratar. No son presentables: son prospectos. Se leen 180 días cada mañana.

**Limpieza diaria** (`limpiar_datos_viejos()`): procesos que dejaron de ser relevantes o cerraron hace más de 30 días, y corridas de más de 90 días. Contratos, proveedores y lo que tenga seguimiento no se borran.

## Boletín y vigilancia

- **Boletín (7:30):** presentables a la izquierda y adjudicados a la derecha, 10 tarjetas por lado, con monto, prioridad y "le vendemos el N %". Adjunta CSV. Sale una vez al día aunque no haya novedades (`--forzar` para reenviar). Lo que ya salió queda marcado como notificado y no se repite.
- **Vigilancia (cada hora):** si pasan más de 6 horas sin una corrida exitosa, o Supabase no responde, manda una alerta y la repite cada 12 horas.

Variables del correo: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `BOLETIN_PARA` (separados por coma) y `BOLETIN_DE` (opcional).

## Automatizaciones

| Workflow | Comando | Cuándo |
|---|---|---|
| `radar.yml` | `python -m radar.main` | Cada 3 h, al minuto 17 |
| `adjudicados.yml` | `python -m radar.adjudicados` y `python -m radar.colegios` | 5:00 |
| `boletin.yml` | `python -m radar.main --revalidar` y `python -m radar.boletin` | 7:30 |
| `vigilancia.yml` | `python -m radar.boletin --vigilar` | Cada hora, al minuto 47 |
| `bot.yml` | Pruebas | Cada cambio en `backend/` |

Los dispara cron-job.org a la hora exacta: ver [cron-externo.md](cron-externo.md). **No se cambian los nombres de los archivos**, porque cron-job.org los llama por nombre.

## Advertencias

- **Rezago de datos.gov.co.** SECOP II ha llegado a pasar días sin publicar. El radar lo detecta y lo muestra, pero no puede inventar datos.
- **Hora de cierre.** `fecha_de_recepcion_de` llega sin zona y está en hora de Colombia (verificado el 01/12/2026).
- **SECOP I no trae fecha de cierre** en datos abiertos: hay que verla en el enlace.
- **Dataset de documentos.** Cambia de id cada año (`DATASET_DOCUMENTOS` en `radar/secop.py`). En enero de 2027 hay que poner el de "Histórico 2027".
- **Repositorio privado.** GitHub desactiva los cron de repositorios públicos sin actividad en 60 días.
