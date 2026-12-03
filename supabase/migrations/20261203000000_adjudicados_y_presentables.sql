-- =====================================================================
-- Tikariy Radar · Dos categorías de procesos
--   · PRESENTABLES: procesos abiertos del perfil con presupuesto ≤ 70 M (el tope vive en
--     config/perfil.yaml → cuantia.maximo). Se guarda su ficha y la lista de documentos.
--   · ADJUDICADOS: contratos ya firmados del perfil, con el proveedor que ganó y sus datos
--     de contacto, para ofrecerle los productos que necesita para cumplir.
-- Además se abre `fuente` para poder sumar otros portales (Fiduprevisora, etc.).
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Fuentes abiertas: ya no solo secop1/secop2
-- ---------------------------------------------------------------------
alter table public.procesos drop constraint if exists procesos_fuente_check;
comment on column public.procesos.fuente is
    'Portal de origen: secop1, secop2… (abierto para sumar otros portales como fiduprevisora).';

-- SECOP II identifica el proceso con dos códigos: CO1.REQ (solicitud) y CO1.BDOS (portafolio).
-- Contratos y documentos de datos abiertos usan el CO1.BDOS.
alter table public.procesos add column if not exists id_portafolio text;
update public.procesos
   set id_portafolio = raw ->> 'id_del_portafolio'
 where fuente = 'secop2' and id_portafolio is null and raw ? 'id_del_portafolio';
create index if not exists procesos_portafolio_idx on public.procesos (id_portafolio);

-- ---------------------------------------------------------------------
-- 2. Corridas por tipo: la vigilancia de 6 h solo mira las del radar
-- ---------------------------------------------------------------------
alter table public.corridas add column if not exists tipo text not null default 'radar';
create index if not exists corridas_tipo_idx on public.corridas (tipo, estado, iniciada desc);

-- ---------------------------------------------------------------------
-- 3. Proveedores (los que ganan contratos) y sus datos de contacto
-- ---------------------------------------------------------------------
create table if not exists public.proveedores (
    id                       bigint generated always as identity primary key,
    fuente                   text not null,                -- secop2…
    codigo                   text not null,                -- código interno del portal (SECOP II: codigo_proveedor)
    documento                text,                         -- NIT o cédula
    tipo_documento           text,
    nombre                   text not null,
    tipo_empresa             text,                         -- 'Persona Natural colombiana', 'Persona Jurídica'…
    es_pyme                  boolean,
    correo                   text,
    telefono                 text,
    direccion                text,
    municipio                text,
    departamento             text,
    sitio_web                text,
    representante_legal      text,
    correo_representante     text,
    telefono_representante   text,
    activo                   boolean,
    actualizado              timestamptz not null default now(),
    unique (fuente, codigo)
);
create index if not exists proveedores_documento_idx on public.proveedores (documento);

-- ---------------------------------------------------------------------
-- 4. Contratos adjudicados del perfil
-- ---------------------------------------------------------------------
create table if not exists public.contratos (
    id                  bigint generated always as identity primary key,
    fuente              text not null,
    id_contrato         text not null,                     -- CO1.PCCNTR.123
    id_portafolio       text,                              -- CO1.BDOS.123 (enlaza con procesos.id_portafolio)
    proceso_id          bigint references public.procesos (id) on delete set null,
    proveedor_id        bigint references public.proveedores (id) on delete set null,
    proveedor_nombre    text,                              -- tal como viene en el contrato
    proveedor_documento text,
    entidad             text,
    nit_entidad         text,
    departamento        text,
    ciudad              text,
    objeto              text not null,
    descripcion         text,
    modalidad           text,
    tipo_contrato       text,
    estado              text,
    valor               numeric,
    fecha_firma         timestamp,                         -- hora Colombia
    fecha_inicio        timestamp,
    fecha_fin           timestamp,
    unspsc_principal    text,
    url                 text,
    -- relevancia según el perfil (solo se guardan los relevantes)
    perfil_version      text,
    nivel               text check (nivel in ('alta', 'media', 'baja')),
    puntaje             integer,
    motivo              text,
    coincidencias       jsonb,
    primera_vez_visto   timestamptz not null default now(),
    actualizado         timestamptz not null default now(),
    unique (fuente, id_contrato)
);
create index if not exists contratos_firma_idx     on public.contratos (fecha_firma desc);
create index if not exists contratos_proveedor_idx on public.contratos (proveedor_id);
create index if not exists contratos_portafolio_idx on public.contratos (id_portafolio);

-- ---------------------------------------------------------------------
-- 5. Documentos de cada proceso presentable (estudio previo, pliego, anexos, adendas…)
--    SECOP sube el mismo archivo varias veces con IDs distintos: se guarda uno por nombre y tamaño.
-- ---------------------------------------------------------------------
create table if not exists public.documentos (
    id              bigint generated always as identity primary key,
    proceso_id      bigint not null references public.procesos (id) on delete cascade,
    id_documento    text not null,
    nombre          text not null,
    tamano          bigint not null default 0,             -- bytes
    extension       text,
    descripcion     text,
    tipo            text not null default 'otro',          -- clasificación por nombre (radar/documentos.py)
    fecha_carga     timestamp,
    url             text not null,
    actualizado     timestamptz not null default now(),
    unique (proceso_id, nombre, tamano)
);
create index if not exists documentos_proceso_idx on public.documentos (proceso_id, tipo);

-- ---------------------------------------------------------------------
-- 6. Vistas
-- ---------------------------------------------------------------------
-- Presentables: la bandeja (abiertos y relevantes; el tope de 70 M lo aplica el filtro)
-- con el conteo de documentos por tipo.
create or replace view public.v_presentables
with (security_invoker = true) as
select
    b.*,
    p.id_portafolio,
    coalesce(d.total, 0)              as documentos,
    coalesce(d.por_tipo, '{}'::jsonb) as documentos_por_tipo
from public.v_bandeja b
join public.procesos p on p.id = b.id
left join lateral (
    select count(*) as total, jsonb_object_agg(tipo, n) as por_tipo
    from (select tipo, count(*) as n from public.documentos where proceso_id = b.id group by tipo) t
) d on true;

-- Adjudicados: un renglón por contrato, con el contacto del ganador.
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
    pr.telefono_representante, c.primera_vez_visto
from public.contratos c
left join public.proveedores pr on pr.id = c.proveedor_id;

-- Directorio de proveedores ganadores: uno por proveedor, con lo que ha ganado.
create or replace view public.v_directorio_proveedores
with (security_invoker = true) as
select
    pr.*,
    count(c.id)          as contratos,
    sum(c.valor)         as valor_total,
    max(c.fecha_firma)   as ultimo_contrato,
    array_agg(distinct c.entidad) filter (where c.entidad is not null) as entidades
from public.proveedores pr
join public.contratos c on c.proveedor_id = pr.id
group by pr.id;

-- ---------------------------------------------------------------------
-- 7. Seguridad (igual que el resto: el bot usa service_role, el equipo solo lee)
-- ---------------------------------------------------------------------
alter table public.proveedores enable row level security;
alter table public.contratos   enable row level security;
alter table public.documentos  enable row level security;

create policy "lectura equipo" on public.proveedores for select to authenticated using (true);
create policy "lectura equipo" on public.contratos   for select to authenticated using (true);
create policy "lectura equipo" on public.documentos  for select to authenticated using (true);
