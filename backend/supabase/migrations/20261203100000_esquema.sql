-- =====================================================================
-- Tikariy Radar · Esquema completo (consolida las migraciones del 01 al 03/12/2026)
--
-- Dos categorías:
--   · PRESENTABLES: procesos abiertos del perfil (5–70 M, ver config/perfil.yaml) con sus documentos.
--   · ADJUDICADOS: contratos firmados del perfil, con el proveedor ganador y su contacto.
-- Solo se guardan procesos relevantes; limpiar_datos_viejos() borra a diario lo vencido.
-- Las fechas sin zona (timestamp) están en hora de Colombia, tal como las publica cada portal.
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1. Procesos (presentables y los que lo fueron)
-- ---------------------------------------------------------------------
create table public.procesos (
    id                        bigint generated always as identity primary key,
    fuente                    text not null,             -- secop1, secop2… (abierto para otros portales)
    id_proceso                text not null,             -- 'CO1.REQ.123' (SECOP II) / '26-13-148' (SECOP I)
    id_portafolio             text,                      -- SECOP II: 'CO1.BDOS.123' (enlaza contratos y documentos)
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
    fecha_publicacion         timestamp not null,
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
    raw                       jsonb,                     -- registro original
    notificado                timestamptz,               -- cuándo salió por primera vez en el boletín (NULL = nuevo)
    primera_vez_visto         timestamptz not null default now(),
    actualizado               timestamptz not null default now(),
    busqueda                  tsvector generated always as (
        to_tsvector('spanish', coalesce(nombre, '') || ' ' || coalesce(descripcion, '') || ' ' || coalesce(entidad, ''))
    ) stored,
    unique (fuente, id_proceso)
);
create index procesos_fecha_cierre_idx  on public.procesos (fecha_cierre);
create index procesos_fecha_pub_idx     on public.procesos (fecha_publicacion desc);
create index procesos_portafolio_idx    on public.procesos (id_portafolio);
create index procesos_busqueda_idx      on public.procesos using gin (busqueda);
create index procesos_sin_notificar_idx on public.procesos (id) where notificado is null;

-- ---------------------------------------------------------------------
-- 2. Versiones del perfil de búsqueda (config/perfil.yaml)
-- ---------------------------------------------------------------------
create table public.perfiles (
    version    text primary key,                         -- hash corto del archivo
    contenido  jsonb not null,
    creado     timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 3. Resultado del filtro por proceso y versión de perfil
-- ---------------------------------------------------------------------
create table public.analisis (
    id              bigint generated always as identity primary key,
    proceso_id      bigint not null references public.procesos (id) on delete cascade,
    perfil_version  text not null references public.perfiles (version),
    relevante       boolean not null,
    nivel           text check (nivel in ('alta', 'media', 'baja')),
    puntaje         integer,
    motivo          text,
    coincidencias   jsonb,
    urgente         boolean not null default false,
    -- Fase 2 (IA)
    resumen_ia      text,
    linea_tikariy   text,
    decision_ia     text check (decision_ia in ('AVANZAR', 'REVISAR', 'DESCARTAR')),
    detalle_ia      jsonb,
    creado          timestamptz not null default now(),
    unique (proceso_id, perfil_version)
);
create index analisis_proceso_idx on public.analisis (proceso_id, creado desc);
create index analisis_perfil_idx  on public.analisis (perfil_version);

-- ---------------------------------------------------------------------
-- 4. Seguimiento interno (lo editará el equipo desde el dashboard)
-- ---------------------------------------------------------------------
create table public.seguimiento (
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
create table public.corridas (
    id              bigint generated always as identity primary key,
    tipo            text not null default 'radar',       -- radar, adjudicados (la vigilancia solo mira radar)
    iniciada        timestamptz not null default now(),
    terminada       timestamptz,
    estado          text not null default 'corriendo' check (estado in ('corriendo', 'ok', 'error')),
    desde           timestamp,
    perfil_version  text,
    estadisticas    jsonb,
    error           text
);
create index corridas_tipo_idx on public.corridas (tipo, estado, iniciada desc);

-- ---------------------------------------------------------------------
-- 6. Proveedores (los que ganan contratos) y su contacto
-- ---------------------------------------------------------------------
create table public.proveedores (
    id                       bigint generated always as identity primary key,
    fuente                   text not null,
    codigo                   text not null,                -- SECOP II: codigo_proveedor
    documento                text,                         -- NIT o cédula
    tipo_documento           text,
    nombre                   text not null,
    tipo_empresa             text,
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
create index proveedores_documento_idx on public.proveedores (documento);

-- ---------------------------------------------------------------------
-- 7. Contratos adjudicados del perfil (solo se guardan los relevantes)
-- ---------------------------------------------------------------------
create table public.contratos (
    id                  bigint generated always as identity primary key,
    fuente              text not null,
    id_contrato         text not null,
    id_portafolio       text,
    proceso_id          bigint references public.procesos (id) on delete set null,
    proveedor_id        bigint references public.proveedores (id) on delete set null,
    proveedor_nombre    text,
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
    fecha_firma         timestamp,
    fecha_inicio        timestamp,
    fecha_fin           timestamp,
    unspsc_principal    text,
    url                 text,
    perfil_version      text,
    nivel               text check (nivel in ('alta', 'media', 'baja')),
    puntaje             integer,
    motivo              text,
    coincidencias       jsonb,
    primera_vez_visto   timestamptz not null default now(),
    actualizado         timestamptz not null default now(),
    unique (fuente, id_contrato)
);
create index contratos_firma_idx      on public.contratos (fecha_firma desc);
create index contratos_proveedor_idx  on public.contratos (proveedor_id);
create index contratos_portafolio_idx on public.contratos (id_portafolio);

-- ---------------------------------------------------------------------
-- 8. Documentos de los presentables (uno por nombre y tamaño: SECOP repite archivos)
-- ---------------------------------------------------------------------
create table public.documentos (
    id              bigint generated always as identity primary key,
    proceso_id      bigint not null references public.procesos (id) on delete cascade,
    id_documento    text not null,
    nombre          text not null,
    tamano          bigint not null default 0,
    extension       text,
    descripcion     text,
    tipo            text not null default 'otro',          -- ver radar/documentos.py
    fecha_carga     timestamp,
    url             text not null,
    actualizado     timestamptz not null default now(),
    unique (proceso_id, nombre, tamano)
);
create index documentos_proceso_idx on public.documentos (proceso_id, tipo);

-- ---------------------------------------------------------------------
-- 9. Vistas
-- ---------------------------------------------------------------------
-- Bandeja: procesos en los que todavía se puede participar (último análisis relevante).
--   · SECOP II: fuera cancelados, seleccionados, borradores y los ya cerrados.
--   · SECOP I: no publica cierre; se muestra mientras siga convocado y 10 días desde su publicación.
create view public.v_bandeja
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

-- Presentables: la bandeja con el conteo de documentos por tipo.
create view public.v_presentables
with (security_invoker = true) as
select
    b.*,
    p.id_portafolio,
    coalesce(d.total, 0)              as documentos,
    coalesce(d.por_tipo, '{}'::jsonb) as documentos_por_tipo
from public.v_bandeja b
join public.procesos p on p.id = b.id
left join lateral (
    select sum(n) as total, jsonb_object_agg(tipo, n) as por_tipo
    from (select tipo, count(*) as n from public.documentos where proceso_id = b.id group by tipo) t
) d on true;

-- Adjudicados: un renglón por contrato, con el contacto del ganador.
create view public.v_adjudicados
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
create view public.v_directorio_proveedores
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
-- 10. Limpieza diaria (la llama el bot en el paso de revalidación)
--   · Procesos que ya no sirven: último análisis no relevante, o cerrados hace más de 30 días
--     (SECOP I: publicados hace más de 40). Se borran con su análisis y documentos.
--     Se conservan los que tienen seguimiento del equipo.
--   · Corridas de más de 90 días y perfiles que ya nadie usa.
--   · Contratos y proveedores NO se borran: son la base de contactos.
-- ---------------------------------------------------------------------
create function public.limpiar_datos_viejos(dias_cerrados integer default 30, dias_corridas integer default 90)
returns jsonb
language plpgsql
set search_path = public
as $$
declare
    hoy       timestamp := now() at time zone 'America/Bogota';
    n_proc    integer;
    n_corr    integer;
    n_perf    integer;
begin
    delete from public.procesos p
     where not exists (select 1 from public.seguimiento s where s.proceso_id = p.id)
       and (
             not coalesce((select a.relevante from public.analisis a
                            where a.proceso_id = p.id order by a.creado desc limit 1), false)
          or (p.fuente <> 'secop1' and p.fecha_cierre < hoy - make_interval(days => dias_cerrados))
          or (p.fuente =  'secop1' and p.fecha_publicacion < hoy - make_interval(days => dias_cerrados + 10))
          or (p.estado in ('Cancelado', 'Seleccionado') and p.actualizado < now() - make_interval(days => dias_cerrados))
       );
    get diagnostics n_proc = row_count;

    delete from public.corridas where iniciada < now() - make_interval(days => dias_corridas);
    get diagnostics n_corr = row_count;

    delete from public.perfiles pf
     where pf.creado < now() - interval '7 days'
       and not exists (select 1 from public.analisis a where a.perfil_version = pf.version);
    get diagnostics n_perf = row_count;

    return jsonb_build_object('procesos', n_proc, 'corridas', n_corr, 'perfiles', n_perf);
end;
$$;
revoke execute on function public.limpiar_datos_viejos(integer, integer) from public, anon, authenticated;

-- ---------------------------------------------------------------------
-- 11. Seguridad: el bot usa la service_role key (salta RLS).
--     El equipo (authenticated) solo lee, y edita seguimiento.
-- ---------------------------------------------------------------------
alter table public.procesos    enable row level security;
alter table public.perfiles    enable row level security;
alter table public.analisis    enable row level security;
alter table public.seguimiento enable row level security;
alter table public.corridas    enable row level security;
alter table public.proveedores enable row level security;
alter table public.contratos   enable row level security;
alter table public.documentos  enable row level security;

create policy "lectura equipo" on public.procesos    for select to authenticated using (true);
create policy "lectura equipo" on public.perfiles    for select to authenticated using (true);
create policy "lectura equipo" on public.analisis    for select to authenticated using (true);
create policy "lectura equipo" on public.corridas    for select to authenticated using (true);
create policy "lectura equipo" on public.proveedores for select to authenticated using (true);
create policy "lectura equipo" on public.contratos   for select to authenticated using (true);
create policy "lectura equipo" on public.documentos  for select to authenticated using (true);
create policy "lectura equipo" on public.seguimiento for select to authenticated using (true);
create policy "edicion equipo" on public.seguimiento for insert to authenticated with check (true);
create policy "actualiza equipo" on public.seguimiento for update to authenticated using (true) with check (true);
