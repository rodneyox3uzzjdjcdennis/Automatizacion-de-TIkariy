-- =====================================================================
-- Tikariy Radar · Cotejo de los adjudicados contra el catálogo
-- Igual que `cotejos` para procesos (radar/cotejo.py): por cada contrato ganado del perfil (nivel alta/media),
-- si lo que compró cae en una línea del catálogo de Tikariy y qué fichas se le podrían vender al ganador.
-- Un contrato trae un solo código UNSPSC (unspsc_principal) y el objeto: se coteja con eso.
-- =====================================================================
create table public.cotejos_contratos (
    contrato_id         bigint primary key references public.contratos (id) on delete cascade,
    veredicto           text not null,             -- alto / parcial / bajo / sin_datos
    cobertura           numeric,
    items_total         integer not null default 0,
    items_tenemos       integer not null default 0,
    resumen             text,
    items               jsonb not null default '[]'::jsonb,
    lineas              jsonb not null default '[]'::jsonb,
    productos           jsonb not null default '[]'::jsonb,
    fuente_cotejo       text not null default 'automatico',
    catalogo_version    text,
    actualizado         timestamptz not null default now()
);
create index cotejos_contratos_veredicto_idx on public.cotejos_contratos (veredicto);

alter table public.cotejos_contratos enable row level security;
create policy "lectura equipo" on public.cotejos_contratos for select to authenticated using (true);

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
    c.notificado,
    k.veredicto, k.cobertura, k.items_total, k.items_tenemos, k.resumen as resumen_cotejo,
    k.items as items_cotejo, k.productos as productos_cotejo
from public.contratos c
left join public.proveedores pr on pr.id = c.proveedor_id
left join public.cotejos_contratos k on k.contrato_id = c.id;
