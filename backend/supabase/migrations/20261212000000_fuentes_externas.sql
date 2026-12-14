-- Fuentes fuera de SECOP (UNGM, OEI…): el radar las guarda en `procesos` con su propia `fuente`.
-- La bandeja solo dejaba pasar secop1 y secop2; ahora las demás entran mientras no hayan cerrado
-- (si no publican cierre, mientras sigan en la lista de su portal: el radar las relee en cada corrida).
-- Mismas columnas y en el mismo orden: create or replace conserva los permisos y las vistas que
-- dependen de esta (v_presentables, v_presentables_cotejo).
-- limpiar_datos_viejos no cambia: ya trata cualquier fuente distinta de secop1 por fecha_cierre.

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
     or (p.fuente not in ('secop1', 'secop2')
         and (p.fecha_cierre is null or p.fecha_cierre > (now() at time zone 'America/Bogota')))
  );
