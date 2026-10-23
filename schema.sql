-- =====================================================================
-- VetFlow - schema.sql (SQLite)
-- =====================================================================
-- CONVENCOES
--  * Datas e horas: TEXT em horario local (America/Sao_Paulo)
--      data+hora : 'YYYY-MM-DD HH:MM'
--      so data   : 'YYYY-MM-DD'
--      so hora   : 'HH:MM'
--  * Dinheiro: INTEGER em centavos (R$ 12,50 = 1250). Nunca usar REAL.
--  * Dia da semana: 0 = segunda ... 6 = domingo (igual ao weekday() do Python).
--  * Telefone: somente digitos, com DDI (ex.: 5511999998888). Normalizar no codigo.
--  * Booleanos: INTEGER 0/1.
--
-- IMPORTANTE: foreign_keys vale POR CONEXAO. O db.py deve executar
--   PRAGMA foreign_keys = ON;   a cada conexao aberta.
-- O modo WAL fica gravado no arquivo do banco depois de ligado uma vez.
-- =====================================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- ---------------------------------------------------------------------
-- CONFIGURACOES (chave/valor, editavel no painel)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS configuracoes (
    chave      TEXT PRIMARY KEY,
    valor      TEXT NOT NULL,
    descricao  TEXT
);

INSERT OR IGNORE INTO configuracoes (chave, valor, descricao) VALUES
    ('nome_estabelecimento',   'VetFlow', 'Nome exibido nas mensagens do bot'),
    ('slot_minutos',           '30',         'Granularidade da agenda em minutos (duracao dos servicos deve ser multiplo disso)'),
    ('antecedencia_min_horas', '2',          'Antecedencia minima para agendar'),
    ('janela_max_dias',        '30',         'Ate quantos dias a frente o tutor pode agendar');

-- ---------------------------------------------------------------------
-- USUARIOS DO PAINEL (funcionarios com login)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS usuarios (
    id          INTEGER PRIMARY KEY,
    nome        TEXT    NOT NULL,
    email       TEXT    NOT NULL UNIQUE,
    senha_hash  TEXT    NOT NULL,                       -- nunca guardar a senha pura
    papel       TEXT    NOT NULL CHECK (papel IN ('admin', 'atendente', 'veterinario')),
    ativo       INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
    criado_em   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ---------------------------------------------------------------------
-- CLIENTES (tutores) - identificados pelo telefone do WhatsApp, sem senha
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS clientes (
    id                    INTEGER PRIMARY KEY,
    nome                  TEXT    NOT NULL,
    telefone              TEXT    NOT NULL UNIQUE,
    cpf                   TEXT,
    email                 TEXT,
    aceita_lembretes      INTEGER NOT NULL DEFAULT 1 CHECK (aceita_lembretes IN (0, 1)),  -- opt-out ("parar")
    consentimento_lgpd_em TEXT,                         -- quando o tutor aceitou o uso dos dados
    ativo                 INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
    criado_em             TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS enderecos (
    id           INTEGER PRIMARY KEY,
    cliente_id   INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
    apelido      TEXT,                                  -- "Casa", "Trabalho"
    cep          TEXT,
    rua          TEXT    NOT NULL,
    numero       TEXT    NOT NULL,
    complemento  TEXT,
    bairro       TEXT,
    cidade       TEXT    NOT NULL,
    uf           TEXT    NOT NULL CHECK (length(uf) = 2),
    referencia   TEXT,                                  -- dica para o entregador
    padrao       INTEGER NOT NULL DEFAULT 0 CHECK (padrao IN (0, 1))
);

-- No maximo UM endereco padrao por cliente
CREATE UNIQUE INDEX IF NOT EXISTS ux_endereco_padrao
    ON enderecos (cliente_id) WHERE padrao = 1;

CREATE TABLE IF NOT EXISTS pets (
    id               INTEGER PRIMARY KEY,
    cliente_id       INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
    nome             TEXT    NOT NULL,
    especie          TEXT    NOT NULL CHECK (especie IN ('cao', 'gato', 'outro')),
    raca             TEXT,
    porte            TEXT    CHECK (porte IN ('pequeno', 'medio', 'grande')),
    data_nascimento  TEXT,
    observacoes      TEXT,                              -- alergias, comportamento
    ativo            INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
    UNIQUE (id, cliente_id)                             -- permite checar "pet pertence ao cliente" no agendamento
);

-- ---------------------------------------------------------------------
-- PROFISSIONAIS E SERVICOS
-- Capacidade: 2 tosadores = 2 linhas em profissionais.
-- Cada profissional atende um servico por vez; isso e garantido pelo banco
-- (ver agenda_slots).
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS profissionais (
    id          INTEGER PRIMARY KEY,
    nome        TEXT    NOT NULL,
    tipo        TEXT    NOT NULL CHECK (tipo IN ('veterinario', 'esteticista')),
    usuario_id  INTEGER UNIQUE REFERENCES usuarios(id) ON DELETE SET NULL,  -- opcional: quem tem login
    ativo       INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
);

CREATE TABLE IF NOT EXISTS servicos (
    id              INTEGER PRIMARY KEY,
    nome            TEXT    NOT NULL,
    categoria       TEXT    NOT NULL CHECK (categoria IN ('consulta', 'estetica')),
    duracao_min     INTEGER NOT NULL CHECK (duracao_min > 0),
    preco_centavos  INTEGER NOT NULL DEFAULT 0 CHECK (preco_centavos >= 0),
    ativo           INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
);

-- Quais profissionais fazem quais servicos
CREATE TABLE IF NOT EXISTS profissional_servicos (
    profissional_id  INTEGER NOT NULL REFERENCES profissionais(id) ON DELETE CASCADE,
    servico_id       INTEGER NOT NULL REFERENCES servicos(id)      ON DELETE CASCADE,
    PRIMARY KEY (profissional_id, servico_id)
);

-- ---------------------------------------------------------------------
-- DISPONIBILIDADE (regras; os horarios livres sao CALCULADOS, nao gravados)
-- ---------------------------------------------------------------------
-- Expediente semanal. Almoco = dois trechos (08:00-12:00 e 14:00-18:00).
CREATE TABLE IF NOT EXISTS expediente (
    id               INTEGER PRIMARY KEY,
    profissional_id  INTEGER NOT NULL REFERENCES profissionais(id) ON DELETE CASCADE,
    dia_semana       INTEGER NOT NULL CHECK (dia_semana BETWEEN 0 AND 6),
    hora_inicio      TEXT    NOT NULL,                  -- 'HH:MM'
    hora_fim         TEXT    NOT NULL,                  -- 'HH:MM'
    CHECK (hora_fim > hora_inicio)
);
CREATE INDEX IF NOT EXISTS ix_expediente_prof_dia ON expediente (profissional_id, dia_semana);

-- Folgas, ferias, feriados, manutencao. profissional_id NULL = loja inteira.
CREATE TABLE IF NOT EXISTS bloqueios (
    id                INTEGER PRIMARY KEY,
    profissional_id   INTEGER REFERENCES profissionais(id) ON DELETE CASCADE,
    data_hora_inicio  TEXT NOT NULL,                    -- 'YYYY-MM-DD HH:MM'
    data_hora_fim     TEXT NOT NULL,
    motivo            TEXT,
    CHECK (data_hora_fim > data_hora_inicio)
);
CREATE INDEX IF NOT EXISTS ix_bloqueios_periodo ON bloqueios (data_hora_inicio, data_hora_fim);

-- ---------------------------------------------------------------------
-- AGENDAMENTOS
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS agendamentos (
    id                INTEGER PRIMARY KEY,
    cliente_id        INTEGER NOT NULL REFERENCES clientes(id),
    pet_id            INTEGER NOT NULL,
    servico_id        INTEGER NOT NULL REFERENCES servicos(id),
    profissional_id   INTEGER NOT NULL,
    data_hora_inicio  TEXT    NOT NULL,                 -- 'YYYY-MM-DD HH:MM'
    data_hora_fim     TEXT    NOT NULL,
    status            TEXT    NOT NULL DEFAULT 'agendado'
                      CHECK (status IN ('agendado', 'confirmado', 'concluido', 'cancelado', 'faltou')),
    origem            TEXT    NOT NULL DEFAULT 'whatsapp' CHECK (origem IN ('whatsapp', 'painel')),
    observacoes       TEXT,
    criado_em         TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (data_hora_fim > data_hora_inicio),
    -- o pet precisa ser do cliente
    FOREIGN KEY (pet_id, cliente_id) REFERENCES pets (id, cliente_id),
    -- o profissional precisa fazer aquele servico
    FOREIGN KEY (profissional_id, servico_id) REFERENCES profissional_servicos (profissional_id, servico_id)
);
CREATE INDEX IF NOT EXISTS ix_agend_inicio  ON agendamentos (data_hora_inicio);
CREATE INDEX IF NOT EXISTS ix_agend_cliente ON agendamentos (cliente_id);
CREATE INDEX IF NOT EXISTS ix_agend_status  ON agendamentos (status);

-- TRAVA ANTI DUPLO AGENDAMENTO
-- O servico de agenda grava UMA linha por bloco (slot) ocupado, na MESMA
-- transacao do agendamento. Ex.: tosa de 120 min com slot de 30 min = 4 linhas.
-- O UNIQUE abaixo impede que dois agendamentos ocupem o mesmo bloco do mesmo
-- profissional, mesmo que comecem em horarios diferentes (sobreposicao).
-- Quem perder a corrida recebe IntegrityError -> HorarioIndisponivel.
CREATE TABLE IF NOT EXISTS agenda_slots (
    agendamento_id   INTEGER NOT NULL REFERENCES agendamentos(id) ON DELETE CASCADE,
    profissional_id  INTEGER NOT NULL REFERENCES profissionais(id),
    slot_inicio      TEXT    NOT NULL,                  -- 'YYYY-MM-DD HH:MM'
    PRIMARY KEY (agendamento_id, slot_inicio),
    UNIQUE (profissional_id, slot_inicio)
);

-- Cancelou? Os blocos voltam a ficar livres automaticamente.
CREATE TRIGGER IF NOT EXISTS trg_agendamento_libera_slots
AFTER UPDATE OF status ON agendamentos
WHEN NEW.status = 'cancelado'
BEGIN
    DELETE FROM agenda_slots WHERE agendamento_id = NEW.id;
END;

-- ---------------------------------------------------------------------
-- PRODUTOS, RECORRENCIAS E PEDIDOS
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS produtos (
    id              INTEGER PRIMARY KEY,
    nome            TEXT    NOT NULL,
    categoria       TEXT    NOT NULL CHECK (categoria IN ('racao', 'areia', 'higiene', 'outro')),
    unidade         TEXT,                               -- "12 kg", "sache 85 g"
    preco_centavos  INTEGER NOT NULL DEFAULT 0 CHECK (preco_centavos >= 0),
    estoque         INTEGER NOT NULL DEFAULT 0 CHECK (estoque >= 0),
    ativo           INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
);

-- Compras recorrentes: o agendador procura as vencidas e manda o lembrete.
CREATE TABLE IF NOT EXISTS recorrencias (
    id             INTEGER PRIMARY KEY,
    cliente_id     INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
    pet_id         INTEGER REFERENCES pets(id) ON DELETE SET NULL,
    produto_id     INTEGER NOT NULL REFERENCES produtos(id),
    quantidade     INTEGER NOT NULL DEFAULT 1 CHECK (quantidade > 0),
    intervalo_dias INTEGER NOT NULL CHECK (intervalo_dias > 0),
    proxima_data   TEXT    NOT NULL,                    -- 'YYYY-MM-DD'
    entrega_tipo   TEXT    NOT NULL CHECK (entrega_tipo IN ('entrega', 'retirada')),
    endereco_id    INTEGER REFERENCES enderecos(id) ON DELETE SET NULL,
    ativa          INTEGER NOT NULL DEFAULT 1 CHECK (ativa IN (0, 1)),
    criado_em      TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (entrega_tipo = 'retirada' OR endereco_id IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_recorrencias_vencimento
    ON recorrencias (proxima_data) WHERE ativa = 1;

CREATE TABLE IF NOT EXISTS pedidos (
    id               INTEGER PRIMARY KEY,
    cliente_id       INTEGER NOT NULL REFERENCES clientes(id),
    recorrencia_id   INTEGER REFERENCES recorrencias(id) ON DELETE SET NULL,
    entrega_tipo     TEXT    NOT NULL CHECK (entrega_tipo IN ('entrega', 'retirada')),
    endereco_id      INTEGER REFERENCES enderecos(id) ON DELETE SET NULL,
    status           TEXT    NOT NULL DEFAULT 'pendente'
                     CHECK (status IN ('pendente', 'confirmado', 'separando', 'pronto', 'entregue', 'cancelado')),
    origem           TEXT    NOT NULL DEFAULT 'whatsapp' CHECK (origem IN ('whatsapp', 'painel', 'recorrencia')),
    total_centavos   INTEGER NOT NULL DEFAULT 0 CHECK (total_centavos >= 0),
    observacoes      TEXT,
    criado_em        TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    atualizado_em    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (entrega_tipo = 'retirada' OR endereco_id IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_pedidos_status  ON pedidos (status);
CREATE INDEX IF NOT EXISTS ix_pedidos_cliente ON pedidos (cliente_id);
CREATE INDEX IF NOT EXISTS ix_pedidos_criado  ON pedidos (criado_em);

CREATE TABLE IF NOT EXISTS itens_pedido (
    id                    INTEGER PRIMARY KEY,
    pedido_id             INTEGER NOT NULL REFERENCES pedidos(id) ON DELETE CASCADE,
    produto_id            INTEGER NOT NULL REFERENCES produtos(id),
    quantidade            INTEGER NOT NULL CHECK (quantidade > 0),
    preco_unit_centavos   INTEGER NOT NULL CHECK (preco_unit_centavos >= 0)   -- preco no momento da compra
);
CREATE INDEX IF NOT EXISTS ix_itens_pedido ON itens_pedido (pedido_id);

-- ---------------------------------------------------------------------
-- WHATSAPP: estado da conversa, log e avaliacoes
-- ---------------------------------------------------------------------
-- Estado da conversa por telefone (o bot lembra em que etapa estava).
CREATE TABLE IF NOT EXISTS conversas (
    id             INTEGER PRIMARY KEY,
    telefone       TEXT NOT NULL UNIQUE,
    cliente_id     INTEGER REFERENCES clientes(id) ON DELETE SET NULL,   -- NULL ate o cadastro
    etapa          TEXT NOT NULL DEFAULT 'inicio',
    dados_json     TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(dados_json)),  -- dados parciais
    atualizado_em  TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Log de mensagens. O UNIQUE em mensagem_externa_id descarta webhooks repetidos.
-- Evitar guardar dados sensiveis no texto (CPF, endereco completo).
CREATE TABLE IF NOT EXISTS mensagens_log (
    id                    INTEGER PRIMARY KEY,
    mensagem_externa_id   TEXT UNIQUE,                  -- id vindo da Evolution API
    telefone              TEXT NOT NULL,
    direcao               TEXT NOT NULL CHECK (direcao IN ('entrada', 'saida')),
    texto                 TEXT,
    criado_em             TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS ix_mensagens_tel ON mensagens_log (telefone, criado_em);

-- Satisfacao do tutor com o atendimento do bot (meta da proposta: > 70%)
CREATE TABLE IF NOT EXISTS avaliacoes (
    id              INTEGER PRIMARY KEY,
    cliente_id      INTEGER NOT NULL REFERENCES clientes(id) ON DELETE CASCADE,
    agendamento_id  INTEGER REFERENCES agendamentos(id) ON DELETE SET NULL,
    nota            INTEGER NOT NULL CHECK (nota BETWEEN 1 AND 5),
    comentario      TEXT,
    criado_em       TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);