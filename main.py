"""Ponto de entrada principal — FastAPI + bot Telegram da NBRLux."""

import asyncio
import logging
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Header
from fastapi.responses import JSONResponse

from config.settings import settings
from core.database import get_db, run_migrations
from core.memory import SharedMemory
from core.approval_queue import ApprovalQueue
from core.audit import AuditLogger
from core.cost_tracker import cost_tracker
from agents.boss import BossAgent
from agents.obras import ObrasAgent
from agents.empresa import EmpresaAgent
from agents.scie import SCIEAgent
from agents.renovaveis import RenovaveisAgent
from agents.concursos import ConcursosAgent
from agents.digital import DigitalAgent
from agents.direcao import DirecaoAgent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Inicialização do sistema de agentes
# ---------------------------------------------------------------------------

def build_agent_system() -> BossAgent:
    """Constrói e regista todos os agentes."""
    memory = SharedMemory()
    queue = ApprovalQueue()
    audit = AuditLogger()

    boss = BossAgent(memory, queue, audit, cost_tracker)

    for AgentClass in [
        ObrasAgent,
        EmpresaAgent,
        SCIEAgent,
        RenovaveisAgent,
        ConcursosAgent,
        DigitalAgent,
        DirecaoAgent,
    ]:
        agent = AgentClass(memory, queue, audit, cost_tracker)
        boss.register_agent(agent)

    logger.info(f"Sistema de agentes iniciado — {len(boss._agents)} agentes registados.")
    return boss


# ---------------------------------------------------------------------------
# Lifespan (startup / shutdown)
# ---------------------------------------------------------------------------

_boss: BossAgent | None = None
_telegram_bot = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _boss, _telegram_bot

    # Migrações de BD
    with get_db() as conn:
        run_migrations(conn)

    # Agentes
    _boss = build_agent_system()

    # Bot Telegram (opcional — apenas se token configurado)
    if settings.telegram_bot_token:
        try:
            from integrations.telegram_bot import TelegramBot
            _telegram_bot = TelegramBot(_boss)
            await _telegram_bot.start()
            logger.info("Bot Telegram iniciado.")
        except Exception as e:
            logger.error(f"Falha ao iniciar bot Telegram: {e}")
    else:
        logger.warning("TELEGRAM_BOT_TOKEN não definido — bot Telegram desactivado.")

    logger.info("NBRLux Multi-Agent System pronto.")
    yield

    # Shutdown
    if _telegram_bot:
        await _telegram_bot.stop()
    logger.info("Sistema encerrado.")


# ---------------------------------------------------------------------------
# Aplicação FastAPI
# ---------------------------------------------------------------------------

app = FastAPI(
    title="NBRLux Multi-Agent System",
    description="Sistema de agentes IA para a NBRLux Unipessoal Lda.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url=None,
)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    """Health check — usado pelo Docker e load balancer."""
    daily_cost = cost_tracker.summary()
    return {
        "status": "ok",
        "agents": list(_boss._agents.keys()) if _boss else [],
        "daily_cost_usd": daily_cost["daily_total_usd"],
        "environment": settings.environment,
    }


@app.post("/webhook/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(None),
):
    """Recebe updates do Telegram via webhook (alternativa ao polling)."""
    if settings.webhook_secret and x_telegram_bot_api_secret_token != settings.webhook_secret:
        raise HTTPException(status_code=403, detail="Token inválido")

    if not _telegram_bot or not _telegram_bot._app:
        raise HTTPException(status_code=503, detail="Bot não iniciado")

    from telegram import Update
    data = await request.json()
    update = Update.de_json(data, _telegram_bot._app.bot)
    await _telegram_bot._app.process_update(update)
    return {"ok": True}


@app.post("/api/message")
async def api_message(request: Request):
    """API REST para mensagens (canal web — UNIFIED)."""
    if not _boss:
        raise HTTPException(status_code=503, detail="Sistema não iniciado")

    body = await request.json()
    message = body.get("message", "").strip()
    user_id = body.get("user_id", "api_user")

    if not message:
        raise HTTPException(status_code=400, detail="Campo 'message' obrigatório")

    try:
        result = _boss.handle(message, user_id)
        return {"response": result, "user_id": user_id}
    except Exception as e:
        logger.error(f"Erro na API: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/pending-approvals")
async def pending_approvals():
    """Lista aprovações pendentes."""
    if not _boss:
        raise HTTPException(status_code=503, detail="Sistema não iniciado")
    queue = ApprovalQueue()
    return {"pending": queue.get_pending()}


@app.post("/api/approve/{approval_id}")
async def approve_action(approval_id: str, request: Request):
    """Aprova uma acção pendente."""
    body = await request.json()
    user_id = body.get("user_id", "api_admin")
    queue = ApprovalQueue()
    try:
        queue.approve(approval_id, user_id)
        return {"status": "approved", "id": approval_id}
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/reject/{approval_id}")
async def reject_action(approval_id: str, request: Request):
    """Rejeita uma acção pendente."""
    body = await request.json()
    user_id = body.get("user_id", "api_admin")
    reason = body.get("reason", "Rejeitado via API")
    queue = ApprovalQueue()
    try:
        queue.reject(approval_id, user_id, reason)
        return {"status": "rejected", "id": approval_id}
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/digest")
async def daily_digest():
    """Digest diário — resumo de actividade."""
    if not _boss:
        raise HTTPException(status_code=503, detail="Sistema não iniciado")
    return {"digest": _boss.daily_digest()}


# ---------------------------------------------------------------------------
# Entrypoint CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=not settings.is_production,
        log_level="info",
    )
