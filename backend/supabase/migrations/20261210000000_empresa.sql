-- =====================================================================
-- Fase 2 · F1: datos fijos de la empresa y sus documentos.
--   · empresa (una sola fila): razón social, NIT, representante, contador, cuenta… Son las
--     variables de las plantillas de documentos. Los datos NO van en esta migración (el repo no
--     guarda datos sensibles): se cargan desde el panel o con el SQL de insumos/.
--   · documentos_empresa: RUT, Cámara de Comercio, cédula, certificación bancaria… con su fecha
--     de expedición, para avisar cuándo vencen. El archivo vive en el bucket privado "empresa".
-- Solo el equipo con 2FA (privado.es_equipo()). Descarga solo con URL firmada desde el servidor.
-- =====================================================================

-- 1. Datos de la empresa --------------------------------------------------
create table public.empresa (
    id                    smallint primary key default 1 check (id = 1),
    razon_social          text check (char_length(razon_social) <= 200),
    nit                   text check (nit ~ '^[0-9]{6,12}$'),
    dv                    text check (dv ~ '^[0-9]$'),
    direccion             text check (char_length(direccion) <= 200),
    ciudad                text check (char_length(ciudad) <= 100),
    telefono              text check (char_length(telefono) <= 40),
    telefono_2            text check (char_length(telefono_2) <= 40),
    correo                text check (char_length(correo) <= 200),
    matricula_mercantil   text check (char_length(matricula_mercantil) <= 40),
    tamano                text check (tamano in ('micro', 'pequena', 'mediana', 'grande')),
    tiene_rup             boolean not null default false,
    rep_nombre            text check (char_length(rep_nombre) <= 200),
    rep_cedula            text check (rep_cedula ~ '^[0-9]{5,12}$'),
    rep_cedula_expedicion text check (char_length(rep_cedula_expedicion) <= 100),
    rep_cargo             text check (char_length(rep_cargo) <= 100),
    suplente_nombre       text check (char_length(suplente_nombre) <= 200),
    suplente_cedula       text check (suplente_cedula ~ '^[0-9]{5,12}$'),
    contador_nombre       text check (char_length(contador_nombre) <= 200),
    contador_cedula       text check (contador_cedula ~ '^[0-9]{5,12}$'),
    contador_tarjeta      text check (char_length(contador_tarjeta) <= 40),
    banco                 text check (char_length(banco) <= 100),
    cuenta_tipo           text check (cuenta_tipo in ('ahorros', 'corriente')),
    cuenta_numero         text check (cuenta_numero ~ '^[0-9-]{4,30}$'),
    actualizado           timestamptz not null default now(),
    actualizado_por       uuid references auth.users (id) on delete set null default auth.uid()
);

alter table public.empresa enable row level security;
create policy "lectura equipo" on public.empresa
    for select to authenticated using ((select privado.es_equipo()));
create policy "edicion equipo" on public.empresa
    for insert to authenticated with check ((select privado.es_equipo()));
create policy "actualiza equipo" on public.empresa
    for update to authenticated using ((select privado.es_equipo())) with check ((select privado.es_equipo()));

revoke all on public.empresa from anon;
grant select, insert, update on public.empresa to authenticated;

-- 2. Documentos de la empresa ---------------------------------------------
create table public.documentos_empresa (
    id                bigint generated always as identity primary key,
    tipo              text not null check (tipo in
                      ('rut', 'camara_comercio', 'cedula_representante', 'certificacion_bancaria',
                       'parafiscales', 'estados_financieros', 'experiencia', 'rup', 'otro')),
    descripcion       text check (char_length(descripcion) <= 200),
    fecha_expedicion  date not null check (fecha_expedicion > '1950-01-01'),
    ruta              text not null unique check (ruta ~ '^[a-z_]+/[0-9a-f-]{36}\.(pdf|png|jpg)$'),
    nombre_original   text check (char_length(nombre_original) <= 200),
    tamano_bytes      integer check (tamano_bytes > 0),
    subido            timestamptz not null default now(),
    subido_por        uuid references auth.users (id) on delete set null default auth.uid()
);
create index documentos_empresa_tipo on public.documentos_empresa (tipo, fecha_expedicion desc);

alter table public.documentos_empresa enable row level security;
create policy "lectura equipo" on public.documentos_empresa
    for select to authenticated using ((select privado.es_equipo()));
create policy "edicion equipo" on public.documentos_empresa
    for insert to authenticated with check ((select privado.es_equipo()));
create policy "borra equipo" on public.documentos_empresa
    for delete to authenticated using ((select privado.es_equipo()));

revoke all on public.documentos_empresa from anon;
grant select, insert, delete on public.documentos_empresa to authenticated;

-- 3. Bucket privado para los archivos ---------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('empresa', 'empresa', false, 8 * 1024 * 1024, array['application/pdf', 'image/png', 'image/jpeg'])
on conflict (id) do update
    set public = false, file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;

create policy "empresa lectura equipo" on storage.objects
    for select to authenticated using (bucket_id = 'empresa' and (select privado.es_equipo()));
create policy "empresa subida equipo" on storage.objects
    for insert to authenticated with check (bucket_id = 'empresa' and (select privado.es_equipo()));
create policy "empresa borrado equipo" on storage.objects
    for delete to authenticated using (bucket_id = 'empresa' and (select privado.es_equipo()));
