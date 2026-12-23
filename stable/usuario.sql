-- Cria o usuário que a demo publicada usa no banco. Rode uma vez, inteiro, depois do schema.sql.
--
-- Ele só alcança as tabelas do schema "suporte". Por isso a demo pode dividir um projeto do Supabase
-- com outro sistema: o plano grátis permite dois projetos ativos. A última linha mostra a senha dele.

do $$
declare
    senha text := replace(gen_random_uuid()::text || gen_random_uuid()::text, '-', '');
begin
    execute format('create role suporte_app login connection limit 15 password %L', senha);
    perform set_config('suporte.senha', senha, false);
end $$;

grant usage on schema suporte to suporte_app;
grant select on suporte.pedidos to suporte_app;
grant select, insert, delete on suporte.tickets, suporte.conversas to suporte_app;
grant usage on sequence suporte.tickets_id_seq to suporte_app;
grant select, insert, update, delete
    on suporte.checkpoints, suporte.checkpoint_blobs, suporte.checkpoint_writes to suporte_app;

-- O schema.sql fecha as tabelas para todos, menos o dono. Aqui, abre só para este usuário.
create policy suporte_app on suporte.pedidos to suporte_app using (true);
create policy suporte_app on suporte.tickets to suporte_app using (true) with check (true);
create policy suporte_app on suporte.conversas to suporte_app using (true) with check (true);
create policy suporte_app on suporte.checkpoints to suporte_app using (true) with check (true);
create policy suporte_app on suporte.checkpoint_blobs to suporte_app using (true) with check (true);
create policy suporte_app on suporte.checkpoint_writes to suporte_app using (true) with check (true);

-- "tabelas_de_fora" precisa ser 0: este usuário não lê nenhuma tabela de outro sistema.
select
    current_setting('suporte.senha') as senha,
    (
        select count(*)
        from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where c.relkind in ('r', 'v', 'm', 'p', 'f')
            and n.nspname not in ('pg_catalog', 'information_schema', 'extensions', 'suporte')
            and has_schema_privilege('suporte_app', n.oid, 'usage')
            and has_table_privilege('suporte_app', c.oid, 'select')
    ) as tabelas_de_fora;
