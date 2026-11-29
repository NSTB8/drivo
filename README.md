# NBRLux Multi-Agent System

Sistema de agentes IA para a NBRLux Unipessoal Lda. — instalações técnicas, SCIE, renováveis.

## Arquitectura

**Boss** orquestra 7 agentes especialistas:

| Agente | Domínio | Modelo |
|--------|---------|--------|
| Obras | Orçamentos, obras, fornecedores | Sonnet |
| Empresa | Equipa, frota, recrutamento | Haiku |
| SCIE | Segurança contra incêndio, prazos | Haiku + Sonnet |
| Renováveis | Solar, VE, DGEG | Haiku |
| Concursos | Base.gov.pt, CPV, scoring | Haiku |
| Digital | Redes sociais, conteúdo | Sonnet |
| Direção | Resumos financeiros, KPIs | Sonnet |

## Princípio fundamental

> **Agentes preparam e recomendam. Humanos executam acções irreversíveis.**

Envio de emails, pagamentos, encomendas, submissão de documentos — tudo passa pela fila de aprovação humana. Os testes em `tests/test_irreversible_blocked.py` verificam este princípio a cada build.

## Setup rápido

```bash
cp .env.example .env
# Editar .env com as chaves reais

docker compose up -d
```

## Desenvolvimento local

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# SQLCipher opcional — sem ele usa SQLite standard
export DATABASE_PATH=data/dev.db
export DATABASE_KEY=""

python main.py
```

## Testes

```bash
pytest tests/ -v
```

Os testes de segurança (`test_irreversible_blocked.py`) devem **sempre** passar.

## Decisões abertas

- **D1**: Integração com ERP — ver `integrations/erp.py`
- **D2**: Integração com UNIFIED — ver `integrations/unified.py`

## Custos estimados

Com utilização normal (Haiku para routing, Sonnet para análise, caching activado):
~€9–15/mês contra um limite configurado de €100/mês.
