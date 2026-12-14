-- =====================================================================
-- Seguimiento desde el panel.
--   · seguimiento (procesos): se anota quién hizo el último cambio.
--   · seguimiento_proveedores (nuevo): contacto con las empresas que ganan contratos
--     (pendiente → contactado → respondió → cliente / descartado).
-- Lo leen y escriben solo los del equipo con 2FA (privado.es_equipo(), ver seguridad_panel).
-- =====================================================================

-- 1. Quién cambió el seguimiento de un proceso -----------------------------
alter table public.seguimiento
    add column if not exists actualizado_por uuid references auth.users (id) on delete set null default auth.uid();

-- 2. Contacto con proveedores ganadores --------------------------------------
create table public.seguimiento_proveedores (
    proveedor_id     bigint primary key references public.proveedores (id) on delete cascade,
    estado           text not null default 'pendiente' check (estado in
                     ('pendiente', 'contactado', 'respondio', 'cliente', 'descartado')),
    notas            text check (char_length(notas) <= 4000),
    actualizado      timestamptz not null default now(),
    actualizado_por  uuid references auth.users (id) on delete set null default auth.uid()
);

alter table public.seguimiento_proveedores enable row level security;
create policy "lectura equipo" on public.seguimiento_proveedores
    for select to authenticated using ((select privado.es_equipo()));
create policy "edicion equipo" on public.seguimiento_proveedores
    for insert to authenticated with check ((select privado.es_equipo()));
create policy "actualiza equipo" on public.seguimiento_proveedores
    for update to authenticated using ((select privado.es_equipo())) with check ((select privado.es_equipo()));

revoke all on public.seguimiento_proveedores from anon;
grant select, insert, update on public.seguimiento_proveedores to authenticated;

-- 3. Límites de texto en el seguimiento de procesos -------------------------
alter table public.seguimiento
    add constraint seguimiento_notas_largo check (char_length(notas) <= 4000),
    add constraint seguimiento_responsable_largo check (char_length(responsable) <= 120),
    add constraint seguimiento_valor_ofertado_positivo check (valor_ofertado is null or valor_ofertado >= 0);

-- 4. Funciones: fuera el permiso por defecto de PUBLIC (que también alcanza a anon) ---
revoke execute on function public.buscar_productos(text, integer, text) from public, anon;
grant execute on function public.buscar_productos(text, integer, text) to authenticated, service_role;
revoke execute on function public.sin_tildes(text) from public, anon;
grant execute on function public.sin_tildes(text) to authenticated, service_role;
