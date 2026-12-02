-- =====================================================================
-- Tikariy Radar · Vencimiento de procesos y marca de "ya notificado"
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Marca de envío: un proceso es "nuevo" en el boletín mientras no se haya notificado.
-- ---------------------------------------------------------------------
alter table public.procesos add column if not exists notificado timestamptz;
comment on column public.procesos.notificado is
    'Cuándo salió por primera vez en el boletín diario. NULL = todavía no se ha notificado.';

-- Lo que ya se vio en el boletín de prueba del 02/12/2026 (15:04 UTC) no vuelve a contar como nuevo.
update public.procesos
   set notificado = primera_vez_visto
 where notificado is null
   and primera_vez_visto <= '2026-12-02 15:04:30+00';

create index if not exists procesos_sin_notificar_idx on public.procesos (id) where notificado is null;

-- ---------------------------------------------------------------------
-- 2. Bandeja: solo procesos en los que todavía se puede participar.
--    · SECOP II: fuera los cancelados, seleccionados (adjudicados) y borradores, y los ya cerrados.
--    · SECOP I: no publica fecha de cierre. Se muestra mientras siga "Convocado" (o equivalente)
--      y durante 10 días desde su publicación.
--    La columna nueva (notificado) va al final: create or replace view solo permite agregar al final.
-- ---------------------------------------------------------------------
create or replace view public.v_bandeja
with (security_invoker = true) as
select
    p.id, p.fuente, p.id_proceso, p.referencia, p.entidad, p.departamento, p.ciudad, p.nombre, p.descripcion,
    p.modalidad, p.precio_base, p.fecha_publicacion, p.fecha_cierre, p.url,
    p.unspsc_principal, p.estado, p.fase,
    a.nivel, a.puntaje, a.motivo, a.coincidencias, a.urgente,
    a.resumen_ia, a.decision_ia, a.perfil_version,
    coalesce(s.estado_interno, 'nuevo') as estado_interno, s.responsable, s.notas,
    p.primera_vez_visto,
    p.notificado
from public.procesos p
join lateral (
    select * from public.analisis a2
    where a2.proceso_id = p.id
    order by a2.creado desc
    limit 1
) a on true
left join public.seguimiento s on s.proceso_id = p.id
where a.relevante
  and not p.adjudicado
  and p.estado not in ('Cancelado', 'Seleccionado', 'Borrador')
  and (
        (p.fuente = 'secop2'
         and (p.fecha_cierre is null or p.fecha_cierre > (now() at time zone 'America/Bogota')))
     or (p.fuente = 'secop1'
         and p.estado in ('Convocado', 'Publicación para manifestaciones de interés',
                          'Expresión de Interés', 'Lista Corta')
         and p.fecha_publicacion >= (now() at time zone 'America/Bogota')::date - 10)
  );
