# Disparo externo con cron-job.org

Los crons de GitHub Actions en un repositorio privado con poca actividad llegan tarde (hasta ~3 h) o no llegan.
Por eso los flujos los dispara **cron-job.org** a la hora exacta, llamando a la API de GitHub.
Los `schedule:` de cada workflow se dejan como **respaldo**: si cron-job.org falla, GitHub los corre tarde.
El boletín no se duplica: si ya salió hoy (fecha de Colombia), el segundo disparo no envía nada.

## 1. Token de GitHub (solo puede lanzar flujos de este repositorio)

**Lo tiene que crear el dueño del repositorio** (la cuenta `rodneyox3uzzjdjcdennis`), no un colaborador.
Los tokens *fine-grained* solo pueden apuntar a repositorios de la propia cuenta o de una organización:
un colaborador no ve este repositorio en *Only select repositories*. El dueño lo crea y lo pasa por un
canal privado a quien configura cron-job.org. No usar un token *classic* con permiso `repo` de un
colaborador: da acceso total a todos sus repositorios.

1. GitHub → foto de perfil → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Nombre: `cron-job-radar`. Expiración: 1 año (anotar la fecha para renovarlo). El token actual se
   creó el 2026-12-04: renovarlo antes del 2027-12-04 y reemplazarlo en los 4 trabajos (encabezado `Authorization`).
3. **Repository access** → *Only select repositories* → `Automatizacion-de-TIkariy`.
4. **Permissions** → *Repository permissions* → **Actions: Read and write**. Nada más (Metadata queda en solo lectura, es obligatorio).
5. Generar y copiar el token (`github_pat_...`). Solo va en cron-job.org: no se pega en el chat ni en el repositorio.

## 2. Los 4 trabajos en cron-job.org

Crear cuenta en https://cron-job.org → **Create cronjob**. En cada uno:

- **URL**: `https://api.github.com/repos/rodneyox3uzzjdjcdennis/Automatizacion-de-TIkariy/actions/workflows/<archivo>/dispatches`
- **Schedule** → *Custom* → zona horaria **America/Bogota**.
- **Advanced**:
  - Request method: **POST**
  - Headers:
    - `Accept: application/vnd.github+json`
    - `Authorization: Bearer github_pat_...`
    - `X-GitHub-Api-Version: 2022-11-28`
    - `Content-Type: application/json`
  - Request body: `{"ref":"main"}`
- **Notifications**: activar aviso por correo si falla.

| Título              | `<archivo>`        | Horario (Colombia)                          | Custom en cron-job.org              |
|---------------------|--------------------|---------------------------------------------|-------------------------------------|
| Radar SECOP         | `radar.yml`        | 1:17, 4:17, 7:17, 10:17, 13:17, 16:17, 19:17, 22:17 | minuto 17; horas 1,4,7,10,13,16,19,22 |
| Adjudicados         | `adjudicados.yml`  | 5:00 todos los días                         | minuto 0; hora 5                    |
| Boletín diario      | `boletin.yml`      | 7:30 todos los días                         | minuto 30; hora 7                   |
| Vigilancia          | `vigilancia.yml`   | cada hora al minuto 47                      | minuto 47; todas las horas          |

GitHub responde **204 No Content** cuando acepta el disparo; cron-job.org lo marca como éxito.

Atajo: crear el primero completo y luego, en su página, **Actions → Clone**. La copia trae los encabezados
(token incluido) y sale **desactivada**: cambiar título, URL y horario, activar *Enable job* y guardar.

## 3. Probar

En cron-job.org, en el trabajo de **Vigilancia** → *Test run*: debe responder 204 y aparecer en GitHub
Actions una corrida "Vigilancia del radar" con evento `workflow_dispatch`. Para probar correos:
Actions → Boletín diario → Run workflow → `prueba`.

Si el botón *Start test run* queda desactivado (pasa en algunos navegadores), probar cambiando la hora del
trabajo a 3–5 minutos en el futuro (con 1 minuto de margen no alcanza a tomar el cambio), revisar el
*History* del trabajo (204) y `gh run list`, y devolver la hora original. Probar el boletín así es seguro
si el de hoy ya salió: la corrida revalida y no manda otro correo. Ojo con la hora: cron-job.org usa
America/Bogota; en Git Bash `TZ=America/Bogota date` devuelve UTC en Windows.

Configuración vigente (cuenta de cron-job.org del equipo, desde 2026-12-04): Boletín 9011263, Radar 9011364,
Adjudicados 9011370, Vigilancia 9011372. Primera prueba OK: boletín disparado 14:42:02, GitHub 204.

## Si algo falla

- **401/403**: token vencido o sin permiso *Actions: Read and write* sobre este repositorio.
- **404**: URL mal escrita (nombre del archivo o del repositorio) o el token no incluye el repositorio.
- **422**: el cuerpo no es `{"ref":"main"}`.
- Boletín que hay que reenviar el mismo día: Actions → Boletín diario → Run workflow → `forzar`.
