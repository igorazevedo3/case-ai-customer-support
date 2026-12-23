-- Tabelas da demo publicada. Pode rodar de novo sem perder dados.
--
-- No Supabase: abra o SQL Editor, cole este arquivo inteiro e clique em Run.
-- Tudo fica em um schema próprio, "suporte", que a API pública do Supabase não expõe.
-- Na sua máquina, o serviço roda este arquivo sozinho ao abrir com Postgres.

create schema if not exists suporte;
set search_path to suporte;

-- Os cinco pedidos fictícios da loja. O serviço lê, e nunca altera.
create table if not exists pedidos (
    id text primary key,
    cliente text not null,
    status text not null,
    itens jsonb not null,
    valor numeric(10, 2) not null,
    data_compra date not null,
    previsao_entrega date
);
insert into pedidos values
    ('1001', 'Ana Souza', 'entregue', '["Fone Bluetooth X200"]', 249.90, '2026-12-01', '2026-12-06'),
    ('1002', 'Bruno Lima', 'em transporte', '["Teclado Mecânico K7", "Mouse Gamer M3"]', 589.80, '2026-12-12', '2026-12-20'),
    ('1003', 'Carla Mendes', 'aguardando pagamento', '["Monitor 27 polegadas"]', 1399.00, '2026-12-17', null),
    ('1004', 'Diego Rocha', 'atrasado', '["Smartwatch S5"]', 899.00, '2026-12-02', '2026-12-10'),
    ('1005', 'Elisa Prado', 'entregue', '["Notebook Pixel Air 14"]', 4299.00, '2026-11-20', '2026-11-27')
on conflict (id) do nothing;

-- Chamados abertos depois da aprovação. "dono" é o código da visita. Somem em 24 horas.
create table if not exists tickets (
    id serial primary key,
    dono text not null,
    pedido_id text not null references pedidos(id),
    motivo text not null,
    criado_em timestamptz not null default now()
);
create index if not exists tickets_dono_idx on tickets (dono);

-- De quem é cada conversa e quando começou. Serve para o limite e para apagar em 24 horas.
create table if not exists conversas (
    id text primary key,
    dono text not null,
    ip_hash text not null,
    criada_em timestamptz not null default now()
);
create index if not exists conversas_criada_em_idx on conversas (criada_em);

-- As quatro tabelas do LangGraph, onde ficam as mensagens. É o que permite pausar a conversa,
-- esperar a aprovação e continuar depois. Igual ao que o pacote langgraph-checkpoint-postgres cria.
create table if not exists checkpoint_migrations (v integer primary key);
create table if not exists checkpoints (
    thread_id text not null,
    checkpoint_ns text not null default '',
    checkpoint_id text not null,
    parent_checkpoint_id text,
    type text,
    checkpoint jsonb not null,
    metadata jsonb not null default '{}',
    primary key (thread_id, checkpoint_ns, checkpoint_id)
);
create table if not exists checkpoint_blobs (
    thread_id text not null,
    checkpoint_ns text not null default '',
    channel text not null,
    version text not null,
    type text not null,
    blob bytea,
    primary key (thread_id, checkpoint_ns, channel, version)
);
create table if not exists checkpoint_writes (
    thread_id text not null,
    checkpoint_ns text not null default '',
    checkpoint_id text not null,
    task_id text not null,
    idx integer not null,
    channel text not null,
    type text,
    blob bytea not null,
    task_path text not null default '',
    primary key (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);
create index if not exists checkpoints_thread_id_idx on checkpoints (thread_id);
create index if not exists checkpoint_blobs_thread_id_idx on checkpoint_blobs (thread_id);
create index if not exists checkpoint_writes_thread_id_idx on checkpoint_writes (thread_id);
insert into checkpoint_migrations select generate_series(0, 9) on conflict (v) do nothing;

-- Segunda barreira: sem política de acesso, só o dono das tabelas lê ou escreve.
alter table pedidos enable row level security;
alter table tickets enable row level security;
alter table conversas enable row level security;
alter table checkpoint_migrations enable row level security;
alter table checkpoints enable row level security;
alter table checkpoint_blobs enable row level security;
alter table checkpoint_writes enable row level security;

reset search_path;
