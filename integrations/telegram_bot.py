"""Bot Telegram — canal de interacção principal para a NBRLux."""

import logging
import re
from typing import TYPE_CHECKING

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config.settings import settings
from core.approval_queue import ApprovalQueue

if TYPE_CHECKING:
    from agents.boss import BossAgent

logger = logging.getLogger(__name__)

MAX_MSG_LEN = 4000


class TelegramBot:
    """Bot Telegram assíncrono com roteamento para o agente Boss."""

    def __init__(self, boss_agent: "BossAgent") -> None:
        self.boss = boss_agent
        self.queue = ApprovalQueue()
        self._app: Application | None = None

    async def start(self) -> None:
        """Inicializa e arranca o bot em modo polling."""
        self._app = (
            Application.builder()
            .token(settings.telegram_bot_token)
            .build()
        )

        self._app.add_handler(CommandHandler("start", self._cmd_start))
        self._app.add_handler(CommandHandler("prazos", self._cmd_prazos))
        self._app.add_handler(CommandHandler("concursos", self._cmd_concursos))
        self._app.add_handler(CommandHandler("pendentes", self._cmd_pendentes))
        self._app.add_handler(
            MessageHandler(filters.Regex(r"^/aprovar_(.+)$"), self._cmd_aprovar)
        )
        self._app.add_handler(
            MessageHandler(filters.Regex(r"^/rejeitar_(.+)$"), self._cmd_rejeitar)
        )
        self._app.add_handler(CallbackQueryHandler(self._callback_handler))
        self._app.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self._text_handler)
        )
        self._app.add_error_handler(self._error_handler)

        await self._app.initialize()
        await self._app.start()
        await self._app.updater.start_polling(drop_pending_updates=True)
        logger.info("Bot Telegram iniciado.")

    async def stop(self) -> None:
        """Encerramento gracioso do bot."""
        if self._app:
            await self._app.updater.stop()
            await self._app.stop()
            await self._app.shutdown()
            logger.info("Bot Telegram encerrado.")

    # ------------------------------------------------------------------
    # Verificação de acesso
    # ------------------------------------------------------------------

    def _user_allowed(self, update: Update) -> bool:
        """Verifica se o utilizador tem acesso ao bot."""
        if not settings.telegram_allowed_users:
            return False
        allowed = [u.strip() for u in settings.telegram_allowed_users.split(",")]
        chat_id = str(update.effective_chat.id)
        allowed_flag = chat_id in allowed
        if not allowed_flag:
            logger.warning(f"Acesso negado ao chat_id {chat_id}")
        return allowed_flag

    def _get_user_id(self, update: Update) -> str:
        return str(update.effective_chat.id)

    # ------------------------------------------------------------------
    # Utilitários de envio
    # ------------------------------------------------------------------

    async def _send_long(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        text: str,
        reply_markup=None,
    ) -> None:
        """Divide mensagens longas em chunks para o Telegram."""
        if len(text) <= MAX_MSG_LEN:
            await update.message.reply_text(text, reply_markup=reply_markup)
            return
        chunks = [text[i : i + MAX_MSG_LEN] for i in range(0, len(text), MAX_MSG_LEN)]
        for i, chunk in enumerate(chunks):
            markup = reply_markup if i == len(chunks) - 1 else None
            await update.message.reply_text(chunk, reply_markup=markup)

    def _approval_keyboard(self, approval_id: str) -> InlineKeyboardMarkup:
        return InlineKeyboardMarkup([
            [
                InlineKeyboardButton("✅ Aprovar", callback_data=f"approve:{approval_id}"),
                InlineKeyboardButton("❌ Rejeitar", callback_data=f"reject:{approval_id}"),
            ]
        ])

    # ------------------------------------------------------------------
    # Comandos
    # ------------------------------------------------------------------

    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._user_allowed(update):
            return
        await update.message.reply_text(
            "👋 Olá! Sou o assistente NBRLux.\n\n"
            "Posso ajudar com:\n"
            "• Obras e orçamentos\n"
            "• SCIE e prazos de inspecção\n"
            "• Concursos públicos\n"
            "• Renováveis e VE\n"
            "• Relatórios de direcção\n\n"
            "Comandos rápidos:\n"
            "/prazos — prazos SCIE urgentes\n"
            "/concursos — pesquisar concursos\n"
            "/pendentes — aprovações pendentes\n\n"
            "Ou escreve a tua questão directamente."
        )

    async def _cmd_prazos(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._user_allowed(update):
            return
        user_id = self._get_user_id(update)
        await update.message.reply_text("🔍 A verificar prazos SCIE...")
        try:
            result = self.boss.handle("verificar prazos scie", user_id)
            await self._send_long(update, context, result)
        except Exception as e:
            logger.error(f"Erro em /prazos: {e}")
            await update.message.reply_text(f"Erro ao verificar prazos: {e}")

    async def _cmd_concursos(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._user_allowed(update):
            return
        user_id = self._get_user_id(update)
        await update.message.reply_text("🔍 A pesquisar concursos no Base.gov.pt...")
        try:
            result = self.boss.handle("pesquisar concursos públicos", user_id)
            await self._send_long(update, context, result)
        except Exception as e:
            logger.error(f"Erro em /concursos: {e}")
            await update.message.reply_text(f"Erro: {e}")

    async def _cmd_pendentes(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._user_allowed(update):
            return
        user_id = self._get_user_id(update)
        pending = self.queue.get_pending()
        if not pending:
            await update.message.reply_text("✅ Sem aprovações pendentes.")
            return

        for item in pending[:5]:
            payload_preview = str(item.get("payload", ""))[:100]
            text = (
                f"⏳ Aprovação pendente\n"
                f"Acção: {item['action_type']}\n"
                f"Agente: {item['agent_id']}\n"
                f"Detalhe: {payload_preview}\n"
                f"ID: {item['id']}"
            )
            keyboard = self._approval_keyboard(item["id"])
            await update.message.reply_text(text, reply_markup=keyboard)

    async def _cmd_aprovar(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._user_allowed(update):
            return
        user_id = self._get_user_id(update)
        match = re.match(r"^/aprovar_(.+)$", update.message.text)
        if not match:
            return
        approval_id = match.group(1)
        try:
            self.queue.approve(approval_id, user_id)
            await update.message.reply_text(f"✅ Acção {approval_id[:8]}... aprovada.")
        except Exception as e:
            await update.message.reply_text(f"Erro ao aprovar: {e}")

    async def _cmd_rejeitar(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._user_allowed(update):
            return
        user_id = self._get_user_id(update)
        match = re.match(r"^/rejeitar_(.+)$", update.message.text)
        if not match:
            return
        approval_id = match.group(1)
        try:
            self.queue.reject(approval_id, user_id, "Rejeitado via Telegram")
            await update.message.reply_text(f"❌ Acção {approval_id[:8]}... rejeitada.")
        except Exception as e:
            await update.message.reply_text(f"Erro ao rejeitar: {e}")

    # ------------------------------------------------------------------
    # Handler de texto geral
    # ------------------------------------------------------------------

    async def _text_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._user_allowed(update):
            await update.message.reply_text("Acesso não autorizado.")
            return

        user_id = self._get_user_id(update)
        text = update.message.text.strip()

        await update.message.reply_chat_action("typing")

        try:
            result = self.boss.handle(text, user_id)

            # Detecta se a resposta requer aprovação para mostrar botões
            if "REQUER APROVAÇÃO" in result or "APROVAÇÃO PENDENTE" in result:
                # Tenta extrair approval_id da resposta
                id_match = re.search(r"ID:\s*([a-f0-9\-]{36})", result)
                if id_match:
                    keyboard = self._approval_keyboard(id_match.group(1))
                    await self._send_long(update, context, result, reply_markup=keyboard)
                    return

            await self._send_long(update, context, result)

        except Exception as e:
            logger.error(f"Erro ao processar mensagem de {user_id}: {e}", exc_info=True)
            await update.message.reply_text(
                f"Ocorreu um erro ao processar o pedido. Por favor tenta novamente.\n"
                f"Detalhe técnico: {type(e).__name__}"
            )

    # ------------------------------------------------------------------
    # Callback de botões inline
    # ------------------------------------------------------------------

    async def _callback_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        await query.answer()

        if not self._user_allowed(update):
            await query.edit_message_text("Acesso não autorizado.")
            return

        user_id = self._get_user_id(update)
        data = query.data

        if data.startswith("approve:"):
            approval_id = data.split(":", 1)[1]
            try:
                self.queue.approve(approval_id, user_id)
                await query.edit_message_text(
                    query.message.text + "\n\n✅ APROVADO"
                )
            except Exception as e:
                await query.edit_message_text(f"Erro ao aprovar: {e}")

        elif data.startswith("reject:"):
            approval_id = data.split(":", 1)[1]
            try:
                self.queue.reject(approval_id, user_id, "Rejeitado via botão Telegram")
                await query.edit_message_text(
                    query.message.text + "\n\n❌ REJEITADO"
                )
            except Exception as e:
                await query.edit_message_text(f"Erro ao rejeitar: {e}")

    # ------------------------------------------------------------------
    # Error handler
    # ------------------------------------------------------------------

    async def _error_handler(
        self, update: object, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        logger.error(f"Erro no bot Telegram: {context.error}", exc_info=context.error)
