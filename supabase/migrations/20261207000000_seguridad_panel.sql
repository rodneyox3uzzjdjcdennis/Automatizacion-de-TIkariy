-- =====================================================================
-- Seguridad para el panel web (panel/).
--
-- Antes: cualquier usuario autenticado leía todo ("to authenticated using (true)"). Con el registro
-- público abierto y la clave pública en un front, cualquiera podía crear una cuenta y leer
-- proveedores (correos y teléfonos).
--
-- Ahora:
--   · Solo leen y escriben los usuarios de public.equipo, y solo con sesión de 2FA (aal2).
--   · El rol anon no tiene ningún permiso sobre las tablas.
--   · authenticated solo lee, salvo en seguimiento (insertar y actualizar).
--   · El bot usa la service_role, que salta RLS: no le afecta nada de esto.
--
-- Agregar a alguien (en el SQL editor, después de crear el usuario en Auth):
--   insert into public.equipo (user_id, nombre)
--   select id, 'Nombre Apellido' from auth.users where email = 'correo@tikariy.co';
-- =====================================================================

-- 1. Miembros del equipo -----------------------------------------------
create table public.equipo (
    user_id  uuid primary key references auth.users (id) on delete cascade,
    nombre   text not null,
    creado   timestamptz not null default now()
);
alter table public.equipo enable row level security;
-- Cada quien ve solo su propia fila. Nadie la edita desde la API.
create policy "propia fila" on public.equipo
    for select to authenticated using (user_id = (select auth.uid()));

-- 2. Función de acceso, en un esquema que la API no expone ---------------
create schema if not exists privado;
revoke all on schema privado from public, anon;
grant usage on schema privado to authenticated;

create function privado.es_equipo() returns boolean
language sql stable security definer
set search_path = ''
as $$
    select coalesce((auth.jwt() ->> 'aal') = 'aal2', false)
       and exists (select 1 from public.equipo e where e.user_id = auth.uid());
$$;
revoke execute on function privado.es_equipo() from public, anon;
grant execute on function privado.es_equipo() to authenticated;

-- 3. Políticas: se cambian las abiertas por la del equipo ---------------
do $$
declare
    t text;
begin
    foreach t in array array['procesos', 'perfiles', 'analisis', 'corridas', 'proveedores', 'contratos',
                             'documentos', 'seguimiento', 'productos', 'cotejos', 'cotejos_contratos']
    loop
        execute format('drop policy if exists "lectura equipo" on public.%I', t);
        execute format('create policy "lectura equipo" on public.%I for select to authenticated '
                       'using ((select privado.es_equipo()))', t);
    end loop;
end $$;

drop policy if exists "edicion equipo"   on public.seguimiento;
drop policy if exists "actualiza equipo" on public.seguimiento;
create policy "edicion equipo" on public.seguimiento
    for insert to authenticated with check ((select privado.es_equipo()));
create policy "actualiza equipo" on public.seguimiento
    for update to authenticated using ((select privado.es_equipo())) with check ((select privado.es_equipo()));

-- 4. Permisos mínimos (además de RLS) --------------------------------------
-- Supabase da por defecto todos los permisos a anon y authenticated en public.
revoke all on all tables    in schema public from anon;
revoke all on all sequences in schema public from anon;
revoke all on all functions in schema public from anon;
alter default privileges in schema public revoke all on tables    from anon;
alter default privileges in schema public revoke all on sequences from anon;
alter default privileges in schema public revoke all on functions from anon;

revoke insert, update, delete, truncate, references, trigger on all tables in schema public from authenticated;
grant insert, update on public.seguimiento to authenticated;
alter default privileges in schema public revoke insert, update, delete, truncate, references, trigger on tables from authenticated;
