-- =====================================================================
-- Colegios que compran lo que vende Tikariy (prospección).
-- Los colegios oficiales compran con sus fondos de servicios educativos (Decreto 4791 de 2008) por
-- "Contratación régimen especial": piden cotizaciones directamente y publican en SECOP II cuando el
-- contrato ya está hecho (el de Tikariy con la IE Santa Rita de Casia salió 3 meses después del pago).
-- No son presentables: dicen qué colegio compra qué, cuánto y a quién, para ofrecerle antes de su
-- próxima compra. Las carga radar/colegios.py (180 días, mismo filtro del perfil).
-- Lo leen solo los del equipo con 2FA (privado.es_equipo(), ver seguridad_panel).
-- =====================================================================

create table public.compras_colegios (
    id                  bigint generated always as identity primary key,
    id_proceso          text not null unique,          -- CO1.REQ… de SECOP II
    id_portafolio       text,
    nit_entidad         text not null,
    entidad             text not null,
    departamento        text,
    ciudad              text,
    nombre              text,
    descripcion         text,
    estado              text,
    precio_base         numeric check (precio_base is null or precio_base >= 0),
    fecha_publicacion   timestamp,
    unspsc_principal    text,
    unspsc_adicionales  text[],
    url                 text,
    proveedor           text,                          -- a quién le compró, si SECOP lo trae
    nivel               text check (nivel in ('alta', 'media', 'baja')),
    puntaje             integer,
    motivo              text,
    coincidencias       jsonb,
    perfil_version      text,
    primera_vez_visto   timestamptz not null default now(),
    actualizado         timestamptz not null default now()
);
create index compras_colegios_nit_idx   on public.compras_colegios (nit_entidad);
create index compras_colegios_fecha_idx on public.compras_colegios (fecha_publicacion desc);

alter table public.compras_colegios enable row level security;
create policy "lectura equipo" on public.compras_colegios
    for select to authenticated using ((select privado.es_equipo()));
revoke all on public.compras_colegios from anon;

-- Contacto con cada colegio (por NIT), igual que seguimiento_proveedores.
create table public.seguimiento_colegios (
    nit_entidad      text primary key,
    estado           text not null default 'pendiente' check (estado in
                     ('pendiente', 'contactado', 'respondio', 'cliente', 'descartado')),
    notas            text check (char_length(notas) <= 4000),
    actualizado      timestamptz not null default now(),
    actualizado_por  uuid references auth.users (id) on delete set null default auth.uid()
);

alter table public.seguimiento_colegios enable row level security;
create policy "lectura equipo" on public.seguimiento_colegios
    for select to authenticated using ((select privado.es_equipo()));
create policy "edicion equipo" on public.seguimiento_colegios
    for insert to authenticated with check ((select privado.es_equipo()));
create policy "actualiza equipo" on public.seguimiento_colegios
    for update to authenticated using ((select privado.es_equipo())) with check ((select privado.es_equipo()));
revoke all on public.seguimiento_colegios from anon;
grant select, insert, update on public.seguimiento_colegios to authenticated;

-- Un colegio por fila: sus compras del tema (prioridad alta y media) en la ventana que guarda el bot.
create view public.v_colegios
with (security_invoker = true) as
select
    c.nit_entidad,
    (array_agg(c.entidad order by c.fecha_publicacion desc nulls last))[1]                   as entidad,
    (array_agg(c.departamento order by c.fecha_publicacion desc nulls last)
        filter (where c.departamento is not null))[1]                                        as departamento,
    (array_agg(c.ciudad order by c.fecha_publicacion desc nulls last)
        filter (where c.ciudad is not null))[1]                                              as ciudad,
    count(*)                                                                                 as compras,
    count(*) filter (where c.nivel = 'alta')                                                 as compras_alta,
    coalesce(sum(c.precio_base), 0)                                                          as valor_total,
    max(c.fecha_publicacion)                                                                 as ultima_compra,
    min(c.fecha_publicacion)                                                                 as primera_compra,
    (select array_agg(t order by n desc) from (
        select t, count(*) as n
        from public.compras_colegios c2, jsonb_array_elements_text(c2.coincidencias -> 'producto') t
        where c2.nit_entidad = c.nit_entidad and c2.nivel in ('alta', 'media')
        group by t) x)                                                                       as que_compra,
    array_remove(array_agg(distinct c.proveedor), null)                                      as proveedores,
    coalesce(s.estado, 'pendiente')                                                          as estado_contacto,
    s.notas,
    s.actualizado                                                                            as contacto_actualizado
from public.compras_colegios c
left join public.seguimiento_colegios s on s.nit_entidad = c.nit_entidad
where c.nivel in ('alta', 'media')
group by c.nit_entidad, s.estado, s.notas, s.actualizado;

revoke all on public.v_colegios from anon;
grant select on public.v_colegios to authenticated;
