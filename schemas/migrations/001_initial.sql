-- Migração inicial — sistema multi-agente NBRLux
-- Versão: 001
-- Data: 2026-11-29

-- Conhecimento empresarial (alimentado pelo Interrogador e pelos agentes)
CREATE TABLE IF NOT EXISTS company_facts (
    id         TEXT PRIMARY KEY,
    category   TEXT NOT NULL CHECK(category IN (
                   'empresa','clientes','fornecedores','projetos',
                   'equipa','processos','conhecimento_tecnico','estrategia'
               )),
    key        TEXT NOT NULL,
    value      TEXT NOT NULL,
    source     TEXT NOT NULL DEFAULT 'interrogador'
                   CHECK(source IN ('interrogador','agente','manual')),
    agent_id   TEXT,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_facts_category ON company_facts(category);

-- Projetos (sincronizado com UNIFIED; os agentes não substituem o ERP)
CREATE TABLE IF NOT EXISTS projects (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    client      TEXT,
    type        TEXT CHECK(type IN (
                    'eletricidade','scie','solar','ve','cctv',
                    'telecomunicacoes','domotica','seguranca','outro'
                )),
    status      TEXT NOT NULL DEFAULT 'prospecto'
                    CHECK(status IN (
                        'prospecto','orcamento','adjudicado',
                        'em_obra','concluido','faturado','cancelado'
                    )),
    start_date  DATE,
    end_date    DATE,
    budget      REAL,
    location    TEXT,
    agent_notes TEXT,
    updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
CREATE INDEX IF NOT EXISTS idx_projects_type ON projects(type);

-- Fornecedores
CREATE TABLE IF NOT EXISTS suppliers (
    id               TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    category         TEXT,
    contact_name     TEXT,
    contact_phone    TEXT,
    email            TEXT,
    times_used       INTEGER NOT NULL DEFAULT 0,
    avg_price_index  REAL NOT NULL DEFAULT 1.0,
    reliability      REAL NOT NULL DEFAULT 1.0 CHECK(reliability BETWEEN 0 AND 1),
    notes            TEXT,
    updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Histórico de preços (usado para aprovação automática)
CREATE TABLE IF NOT EXISTS price_history (
    id          TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL REFERENCES suppliers(id),
    material    TEXT NOT NULL,
    unit_price  REAL NOT NULL,
    quantity    REAL,
    date        DATE NOT NULL DEFAULT CURRENT_DATE,
    source      TEXT NOT NULL DEFAULT 'encomenda'
);
CREATE INDEX IF NOT EXISTS idx_price_history_supplier ON price_history(supplier_id, material);

-- Memória por agente (contexto persistente entre sessões)
CREATE TABLE IF NOT EXISTS agent_memory (
    id         TEXT PRIMARY KEY,
    agent_id   TEXT NOT NULL,
    scope      TEXT NOT NULL,
    key        TEXT NOT NULL,
    value      TEXT NOT NULL,
    expires_at DATETIME,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(agent_id, scope, key)
);
CREATE INDEX IF NOT EXISTS idx_agent_memory_agent ON agent_memory(agent_id, scope);

-- Fila de aprovação humana
CREATE TABLE IF NOT EXISTS approval_queue (
    id                TEXT PRIMARY KEY,
    agent_id          TEXT NOT NULL,
    action_type       TEXT NOT NULL,
    action_title      TEXT NOT NULL,
    action_description TEXT NOT NULL,
    payload           TEXT NOT NULL,  -- JSON
    requester         TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'pending'
                          CHECK(status IN (
                              'pending','approved','rejected',
                              'expired','auto_approved'
                          )),
    priority          INTEGER NOT NULL DEFAULT 1 CHECK(priority IN (1,2)),
    auto_approvable   INTEGER NOT NULL DEFAULT 0,  -- boolean
    auto_reason       TEXT,
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at        DATETIME,
    resolved_at       DATETIME,
    resolved_by       TEXT,
    rejection_reason  TEXT
);
CREATE INDEX IF NOT EXISTS idx_queue_status ON approval_queue(status, created_at);
CREATE INDEX IF NOT EXISTS idx_queue_agent ON approval_queue(agent_id, status);

-- Log de auditoria
-- NUNCA guardar dados sensíveis (financeiros, RH, conteúdo de emails)
CREATE TABLE IF NOT EXISTS audit_log (
    id           TEXT PRIMARY KEY,
    agent_id     TEXT,
    action_type  TEXT NOT NULL,
    description  TEXT NOT NULL,
    payload_hash TEXT,          -- SHA-256 do payload (não o payload)
    tokens_in    INTEGER,
    tokens_out   INTEGER,
    tokens_cache INTEGER,
    model        TEXT,
    cost_usd     REAL,
    duration_ms  INTEGER,
    success      INTEGER NOT NULL DEFAULT 1,  -- boolean
    error_code   TEXT,
    user_id      TEXT,
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_audit_agent ON audit_log(agent_id, created_at);
CREATE INDEX IF NOT EXISTS idx_audit_date ON audit_log(created_at);

-- Prazos de SCIE por obra/cliente
CREATE TABLE IF NOT EXISTS scie_schedules (
    id              TEXT PRIMARY KEY,
    project_id      TEXT REFERENCES projects(id),
    client          TEXT NOT NULL,
    inspection_type TEXT NOT NULL,  -- ex: 'verificacao_anual', 'manutencao_extintores'
    last_date       DATE,
    frequency_days  INTEGER NOT NULL,
    next_due        DATE NOT NULL,
    notes           TEXT
);
CREATE INDEX IF NOT EXISTS idx_scie_next_due ON scie_schedules(next_due);

-- Concursos públicos encontrados
CREATE TABLE IF NOT EXISTS public_tenders (
    id               TEXT PRIMARY KEY,
    portal           TEXT NOT NULL DEFAULT 'base.gov.pt',
    reference        TEXT,
    title            TEXT NOT NULL,
    entity           TEXT,
    cpv_codes        TEXT,  -- JSON array
    estimated_value  REAL,
    deadline         DATE,
    relevance_score  REAL,  -- 0-10
    status           TEXT NOT NULL DEFAULT 'encontrado'
                         CHECK(status IN (
                             'encontrado','a_analisar','ignorado',
                             'a_concorrer','submetido','ganho','perdido'
                         )),
    found_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_tenders_deadline ON public_tenders(deadline, status);
CREATE INDEX IF NOT EXISTS idx_tenders_score ON public_tenders(relevance_score DESC);

-- Tabela de versões de migração
CREATE TABLE IF NOT EXISTS schema_versions (
    version    INTEGER PRIMARY KEY,
    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT OR IGNORE INTO schema_versions(version) VALUES (1);
