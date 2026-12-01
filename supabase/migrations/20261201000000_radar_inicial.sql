-- =====================================================================
-- Tikariy Radar · Migración inicial (fase 1)
-- Ejecutar una sola vez en Supabase: SQL Editor → pegar → Run
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Procesos normalizados de SECOP I y SECOP II
-- ---------------------------------------------------------------------
create table if not exists public.procesos (
    id                        bigint generated always as identity primary key,
    fuente                    text not null check (fuente in ('secop1', 'secop2')),
    id_proceso                text not null,             -- 'CO1.REQ.123' (SECOP II) / '26-13-148' (SECOP I)
    referencia                text not null,
    entidad                   text,
    nit_entidad               text,
    departamento              text,
    ciudad                    text,
    orden_entidad             text,
    nombre                    text not null,
    descripcion               text,
    modalidad                 text not null,
    tipo_contrato             text,
    estado                    text not null,
    fase                      text,
    precio_base               numeric not null check (precio_base >= 0),
    fecha_publicacion         timestamp not null,        -- hora de Colombia, tal como la publica SECOP
    fecha_ultima_publicacion  timestamp not null,
    fecha_cierre              timestamp,                 -- SECOP II: recepción de ofertas. SECOP I: no la trae
    unspsc_principal          text,                      -- 8 dígitos
    unspsc_adicionales        text[],
    url                       text not null,
    proveedores_interesados   integer,
    respuestas                integer,
    adjudicado                boolean not null default false,
    proveedor_adjudicado      text,
    valor_adjudicado          numeric,
    raw                       jsonb,                     -- registro original (solo para candidatos)
    primera_vez_visto         timestamptz not null default now(),
    actualizado               timestamptz not null default now(),
    busqueda                  tsvector generated always as (
        to_tsvector('spanish', coalesce(nombre, '') || ' ' || coalesce(descripcion, '') || ' ' || coalesce(entidad, ''))
    ) stored,
    unique (fuente, id_proceso)                          -- clave natural: el bot hace upsert sobre ella
);

create index if not exists procesos_fecha_cierre_idx  on public.procesos (fecha_cierre);
create index if not exists procesos_fecha_pub_idx     on public.procesos (fecha_publicacion desc);
create index if not exists procesos_departamento_idx  on public.procesos (departamento);
create index if not exists procesos_nit_idx           on public.procesos (nit_entidad);
create index if not exists procesos_busqueda_idx      on public.procesos using gin (busqueda);

-- ---------------------------------------------------------------------
-- 2. Versiones del perfil de búsqueda (config/perfil.yaml)
-- ---------------------------------------------------------------------
create table if not exists public.perfiles (
    version    text primary key,                         -- hash corto del archivo
    contenido  jsonb not null,
    creado     timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 3. Resultado del filtro por proceso y versión de perfil
-- ---------------------------------------------------------------------
create table if not exists public.analisis (
    id              bigint generated always as identity primary key,
    proceso_id      bigint not null references public.procesos (id) on delete cascade,
    perfil_version  text not null references public.perfiles (version),
    relevante       boolean not null,
    nivel           text check (nivel in ('alta', 'media', 'baja')),
    puntaje         integer,
    motivo          text,                                -- por qué es relevante o por qué se descartó
    coincidencias   jsonb,                               -- términos y códigos que coincidieron
    urgente         boolean not null default false,      -- cierra en ≤ N días
    -- Fase 2 (IA): resumen, línea Tikariy, riesgos, decisión sugerida
    resumen_ia      text,
    linea_tikariy   text,
    decision_ia     text check (decision_ia in ('AVANZAR', 'REVISAR', 'DESCARTAR')),
    detalle_ia      jsonb,
    creado          timestamptz not null default now(),
    unique (proceso_id, perfil_version)
);

create index if not exists analisis_relevante_idx on public.analisis (relevante, puntaje desc);

-- ---------------------------------------------------------------------
-- 4. Seguimiento interno (lo edita el equipo desde el dashboard)
-- ---------------------------------------------------------------------
create table if not exists public.seguimiento (
    proceso_id       bigint primary key references public.procesos (id) on delete cascade,
    estado_interno   text not null default 'nuevo' check (estado_interno in
                     ('nuevo', 'en_revision', 'aprobado', 'descartado', 'presentado', 'ganado', 'perdido')),
    responsable      text,
    notas            text,
    valor_ofertado   numeric,
    actualizado      timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 5. Bitácora de ejecuciones del bot
-- ---------------------------------------------------------------------
create table if not exists public.corridas (
    id              bigint generated always as identity primary key,
    iniciada        timestamptz not null default now(),
    terminada       timestamptz,
    estado          text not null default 'corriendo' check (estado in ('corriendo', 'ok', 'error')),
    desde           timestamp,                           -- ventana consultada (hora Colombia)
    perfil_version  text,
    estadisticas    jsonb,                               -- leídos, candidatos, por fuente…
    error           text
);

-- ---------------------------------------------------------------------
-- 6. Directorio de entidades compradoras (se carga desde el Excel)
-- ---------------------------------------------------------------------
create table if not exists public.entidades (
    id              bigint generated always as identity primary key,
    nit             text unique,                         -- sin dígito de verificación
    nombre          text not null,
    categoria       text,
    orden           text,
    departamento    text,
    prioridad       text,
    regimen         text,
    donde_consultar text,
    notas           text
);
create index if not exists entidades_nit_idx on public.entidades (nit);

-- ---------------------------------------------------------------------
-- 7. Vista para el dashboard: candidatos abiertos, mejor puntaje primero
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
    p.primera_vez_visto
from public.procesos p
join lateral (
    select * from public.analisis a2
    where a2.proceso_id = p.id
    order by a2.creado desc
    limit 1
) a on true
left join public.seguimiento s on s.proceso_id = p.id
where a.relevante
  and (p.fecha_cierre is null or p.fecha_cierre > (now() at time zone 'America/Bogota'));

-- ---------------------------------------------------------------------
-- 8. Seguridad: el bot usa la service_role key (salta RLS).
--    Los usuarios del dashboard (authenticated) solo leen, y editan seguimiento.
-- ---------------------------------------------------------------------
alter table public.procesos    enable row level security;
alter table public.perfiles    enable row level security;
alter table public.analisis    enable row level security;
alter table public.seguimiento enable row level security;
alter table public.corridas    enable row level security;
alter table public.entidades   enable row level security;

create policy "lectura equipo" on public.procesos    for select to authenticated using (true);
create policy "lectura equipo" on public.perfiles    for select to authenticated using (true);
create policy "lectura equipo" on public.analisis    for select to authenticated using (true);
create policy "lectura equipo" on public.corridas    for select to authenticated using (true);
create policy "lectura equipo" on public.entidades   for select to authenticated using (true);
create policy "lectura equipo" on public.seguimiento for select to authenticated using (true);
create policy "edicion equipo" on public.seguimiento for insert to authenticated with check (true);
create policy "actualiza equipo" on public.seguimiento for update to authenticated using (true) with check (true);
