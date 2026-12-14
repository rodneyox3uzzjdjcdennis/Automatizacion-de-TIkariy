-- =====================================================================
-- Tikariy Radar · Adjudicados en el boletín diario
-- Un contrato es "nuevo" en el boletín mientras no se haya notificado (igual que procesos.notificado).
-- =====================================================================

alter table public.contratos add column if not exists notificado timestamptz;
comment on column public.contratos.notificado is
    'Cuándo salió por primera vez en el boletín diario. NULL = todavía no se ha notificado.';

-- La carga inicial (6 meses, ~3.500 contratos) no cuenta como nueva: el boletín solo trae lo que llegue de aquí en adelante.
update public.contratos set notificado = primera_vez_visto where notificado is null;

create index if not exists contratos_sin_notificar_idx on public.contratos (id) where notificado is null;

-- create or replace view solo permite agregar columnas al final.
create or replace view public.v_adjudicados
with (security_invoker = true) as
select
    c.id, c.fuente, c.id_contrato, c.entidad, c.departamento, c.ciudad, c.objeto, c.modalidad,
    c.tipo_contrato, c.estado, c.valor, c.fecha_firma, c.fecha_fin, c.url,
    c.nivel, c.puntaje, c.motivo,
    pr.id as proveedor_id, coalesce(pr.nombre, c.proveedor_nombre) as proveedor,
    coalesce(pr.documento, c.proveedor_documento) as documento_proveedor,
    pr.tipo_empresa, pr.es_pyme, pr.correo, pr.telefono, pr.direccion, pr.municipio,
    pr.departamento as departamento_proveedor, pr.representante_legal, pr.correo_representante,
    pr.telefono_representante, c.primera_vez_visto,
    c.notificado
from public.contratos c
left join public.proveedores pr on pr.id = c.proveedor_id;
