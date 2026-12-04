-- =====================================================================
-- Tikariy Radar · Catálogo de productos de Tikariy
-- Fichas técnicas extraídas de productos/*.pdf por radar/productos.py (python -m radar.productos --extraer)
-- y cargadas con  python -m radar.productos --cargar. La fuente de verdad es productos/catalogo.json.
-- El cotejo ítem por ítem (radar/cotejo.py) trabaja sobre el JSON; esta tabla es para cruces con SQL y el dashboard.
-- =====================================================================

create extension if not exists pg_trgm with schema extensions;

-- minúsculas y sin tildes, inmutable (unaccent no lo es y no sirve en columnas generadas)
create or replace function public.sin_tildes(t text) returns text
language sql immutable parallel safe
set search_path = public
as $$ select translate(lower(coalesce(t, '')), 'áéíóúüàèìòùâêîôû', 'aeiouuaeiouaeiou') $$;

create table public.productos (
    id                  bigint generated always as identity primary key,
    fuente              text not null,             -- A1.G10.PP, MEN-ANEXO1, MEN-MANUAL-2015, FAMI-KITS, ICBF-LIBROS…
    catalogo            text not null,             -- 'ICBF · Cocina', 'MEN · Fichas técnicas básica y media'…
    archivo             text not null,             -- PDF de origen en productos/
    pagina              integer,
    codigo_ficha        text not null,             -- '12', 'PA-PR-002'…
    nombre              text not null,
    elemento_analogo    text,
    segmento            text,
    categoria_general   text,
    categoria           text,
    clasificacion       text,                      -- grupo de edad / nivel / uso
    clase_bien          text,                      -- CONSUMO / DEVOLUTIVO
    unspsc              text,                      -- 8 dígitos (solo el Anexo 1 del MEN lo trae)
    descripcion         text,
    especificaciones    jsonb not null default '{}'::jsonb,
    requerimientos      text,
    unidad_medida       text,
    vida_util           text,
    texto               text,                      -- texto completo de la ficha
    actualizado         timestamptz not null default now(),
    clave               text generated always as (
        public.sin_tildes(nombre || ' ' || coalesce(elemento_analogo, ''))
    ) stored,
    busqueda            tsvector generated always as (
        to_tsvector('spanish', public.sin_tildes(
            nombre || ' ' || coalesce(elemento_analogo, '') || ' ' || coalesce(categoria, '') || ' ' ||
            coalesce(clasificacion, '') || ' ' || coalesce(descripcion, '')))
    ) stored,
    unique (fuente, codigo_ficha)
);
create index productos_busqueda_idx on public.productos using gin (busqueda);
create index productos_clave_trgm_idx on public.productos using gin (clave extensions.gin_trgm_ops);
create index productos_unspsc_idx on public.productos (unspsc);

alter table public.productos enable row level security;
create policy "lectura equipo" on public.productos for select to authenticated using (true);

-- Buscar en el catálogo: parecido de palabras con nombre/elemento análogo + texto completo, y un plus si el UNSPSC coincide.
--   select * from buscar_productos('silla infantil plástica');
--   select * from buscar_productos('balón de fútbol', 5, '49161509');
create or replace function public.buscar_productos(consulta text, limite integer default 5, codigo_unspsc text default null)
returns table (id bigint, fuente text, catalogo text, codigo_ficha text, nombre text, pagina integer, puntaje numeric)
language sql stable
set search_path = public, extensions
as $$
    with q as (select public.sin_tildes(consulta) as t)
    select p.id, p.fuente, p.catalogo, p.codigo_ficha, p.nombre, p.pagina,
           round((
               0.6 * greatest(word_similarity(p.clave, q.t), word_similarity(q.t, p.clave))
             + 0.3 * least(1.0, ts_rank(p.busqueda, websearch_to_tsquery('spanish', q.t)) * 10)
             + case when codigo_unspsc is null or p.unspsc is null then 0
                    when p.unspsc = codigo_unspsc then 0.1
                    when left(p.unspsc, 6) = left(codigo_unspsc, 6) then 0.05 else 0 end
           )::numeric, 3) as puntaje
    from public.productos p, q
    where p.clave operator(extensions.%>) q.t or q.t operator(extensions.%>) p.clave
       or p.busqueda @@ websearch_to_tsquery('spanish', q.t)
    order by puntaje desc
    limit limite
$$;

-- =====================================================================
-- Cotejo automático: por cada proceso guardado, qué de lo que pide maneja Tikariy (radar/cotejo.py).
-- Sin anexo técnico (SECOP bloquea las descargas) se coteja por categoría: cada código UNSPSC del proceso
-- es un "ítem pedido"; se marca si cae en una familia del catálogo y con qué productos.
-- =====================================================================
create table public.cotejos (
    proceso_id          bigint primary key references public.procesos (id) on delete cascade,
    veredicto           text not null,             -- alto / parcial / bajo / sin_datos
    cobertura           numeric,                   -- 0–1: parte de lo pedido que Tikariy maneja (NULL si no hay con qué medir)
    items_total         integer not null default 0,   -- códigos UNSPSC (automático) o ítems del anexo
    items_tenemos       integer not null default 0,
    resumen             text,                      -- una línea para el boletín y el dashboard
    items               jsonb not null default '[]'::jsonb,   -- [{item, codigo, estado, puntaje, productos:[…]}]
    lineas              jsonb not null default '[]'::jsonb,   -- líneas del catálogo que nombra el objeto
    productos           jsonb not null default '[]'::jsonb,   -- productos sugeridos para la oferta (mejor puntaje primero)
    fuente_cotejo       text not null default 'automatico',   -- automatico / anexo (cuando se coteja con el anexo técnico)
    catalogo_version    text,                      -- huella del catálogo con que se calculó (si cambia, se recalcula)
    actualizado         timestamptz not null default now()
);
create index cotejos_veredicto_idx on public.cotejos (veredicto);

alter table public.cotejos enable row level security;
create policy "lectura equipo" on public.cotejos for select to authenticated using (true);

-- Presentables con su cotejo (base del dashboard y del boletín).
create view public.v_presentables_cotejo
with (security_invoker = true) as
select
    pr.*,
    c.veredicto, c.cobertura, c.items_total, c.items_tenemos, c.resumen as resumen_cotejo,
    c.items as items_cotejo, c.lineas as lineas_cotejo, c.productos as productos_cotejo,
    c.fuente_cotejo, c.actualizado as cotejo_actualizado
from public.v_presentables pr
left join public.cotejos c on c.proceso_id = pr.id;
