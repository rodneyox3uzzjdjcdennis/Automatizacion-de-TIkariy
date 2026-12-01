# Tikariy Radar: bot de licitaciones (fase 1)

Lee los procesos nuevos de **SECOP II** y **SECOP I** desde datos abiertos (datos.gov.co) cada 3 horas. Los filtra con el perfil de Tikariy, les da un puntaje y los guarda en **Supabase**. Reemplaza el rastreo de Leadcitaciones.

```
GitHub Actions (cada 3 h) → datos.gov.co (SECOP II p6dx-8zbt · SECOP I f789-7hwg)
   → normaliza → filtro y puntaje (config/perfil.yaml) → Supabase (procesos, analisis, corridas)
   → CSV de candidatos + resumen en la pestaña Actions
```

## Puesta en marcha (unos 15 minutos)

### 1. Crear las tablas en Supabase
Abre Supabase → **SQL Editor** → **New query**. Pega el contenido de `supabase/migrations/20261201000000_radar_inicial.sql` y dale **Run**.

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
En GitHub ve a **Actions → Radar SECOP → Run workflow**. Escribe `dias = 30` para cargar el último mes. Desde ahí el cron corre solo cada 3 horas y en cada corrida relee los últimos 3 días.

Revisa el resultado en:
- **Actions:** el resumen de cada corrida y el CSV descargable.
- **Supabase → Table editor → `v_bandeja`:** los candidatos abiertos, ordenados por puntaje.
- **Supabase → `corridas`:** la bitácora (leídos, relevantes, errores).

## Probar en tu computador

```bash
pip install -r requirements.txt
python -m unittest discover tests          # 20 pruebas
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
- **Hora de cierre.** `fecha_de_recepcion_de` llega sin zona horaria y se guarda tal cual. Se vieron cierres a las 03:00 o 04:30, que pueden estar en UTC. Hay que comparar 2 o 3 procesos contra su página en SECOP; si están en UTC se ajusta en `radar/secop.py`.
- **SECOP I no trae fecha de cierre** en datos abiertos. Esos procesos aparecen con cierre vacío y hay que verificarlo en el enlace.
- **Códigos UNSPSC.** Las familias de `perfil.yaml` hay que confirmarlas contra el RUP real de Tikariy.
- **Repositorio privado.** Mantén el repositorio privado: GitHub desactiva los cron de repositorios públicos sin actividad en 60 días.

## Siguiente fase
1. Análisis con IA de los relevantes: resumen, línea de Tikariy, riesgos y decisión AVANZAR / REVISAR / DESCARTAR (columnas ya creadas en `analisis`).
2. Boletín diario por correo y alerta para los urgentes.
3. Dashboard (Next.js + Supabase Auth) sobre `v_bandeja` y `seguimiento`.
