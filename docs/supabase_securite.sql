-- BDE-Vote : à exécuter une fois dans Supabase (SQL Editor) AVANT le premier déploiement,
-- sur tout nouveau projet Supabase. Déjà appliqué sur le projet « bde-vote ».
--
-- Pourquoi : Supabase publie automatiquement les tables du schéma public via son API REST,
-- accessible avec la clé publique (anon / publishable). Par défaut, une table créée par Django
-- y serait lisible ET modifiable par n'importe qui. Django se connecte avec le rôle postgres et
-- n'utilise pas cette API : on retire donc tout droit aux rôles anon et authenticated.

alter default privileges for role postgres in schema public revoke all on tables from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on sequences from anon, authenticated;
alter default privileges for role postgres in schema public revoke all on functions from anon, authenticated;
revoke all on all tables in schema public from anon, authenticated;
revoke all on all sequences in schema public from anon, authenticated;
revoke all on all functions in schema public from anon, authenticated;

-- Défense en profondeur : RLS activée automatiquement sur chaque nouvelle table de public.
-- Django, propriétaire des tables, n'est pas concerné par la RLS.
create schema if not exists prive;
revoke all on schema prive from public, anon, authenticated;

create or replace function prive.activer_rls_nouvelles_tables()
returns event_trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  obj record;
begin
  for obj in
    select * from pg_event_trigger_ddl_commands()
    where object_type = 'table' and schema_name = 'public'
  loop
    execute format('alter table %s enable row level security', obj.object_identity);
  end loop;
end;
$$;

drop event trigger if exists activer_rls_nouvelles_tables;
create event trigger activer_rls_nouvelles_tables
  on ddl_command_end
  when tag in ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
  execute function prive.activer_rls_nouvelles_tables();
