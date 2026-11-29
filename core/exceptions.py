"""Excepções do sistema multi-agente NBRLux."""


class IrreversibleActionBlocked(Exception):
    """Levantada quando um agente tenta executar uma acção irreversível
    sem passar pela fila de aprovação humana.

    Esta excepção representa uma violação do princípio fundamental:
    os agentes preparam e recomendam; os humanos executam.
    """

    def __init__(self, action: str, agent_id: str):
        self.action = action
        self.agent_id = agent_id
        super().__init__(
            f"[BLOQUEADO] Agente '{agent_id}' tentou executar acção irreversível "
            f"'{action}' sem aprovação humana. Use request_approval() em vez disso."
        )


class ApprovalRequired(Exception):
    """Levantada para sinalizar que uma acção foi submetida à fila de aprovação.

    Não é um erro — é o fluxo normal para acções que requerem revisão humana.
    O caller deve informar o utilizador que a acção está pendente de aprovação.
    """

    def __init__(self, approval_id: str, action_title: str):
        self.approval_id = approval_id
        self.action_title = action_title
        super().__init__(
            f"Acção '{action_title}' submetida para aprovação humana "
            f"(ID: {approval_id}). Aguarda decisão."
        )


class InsufficientPermissions(Exception):
    """Levantada quando um agente tenta aceder a dados fora do seu scope."""

    def __init__(self, agent_id: str, requested_scope: str, operation: str = "ler"):
        self.agent_id = agent_id
        self.requested_scope = requested_scope
        self.operation = operation
        super().__init__(
            f"Agente '{agent_id}' não tem permissão para {operation} "
            f"o scope '{requested_scope}'."
        )


class DailyCostLimitExceeded(Exception):
    """Levantada quando o limite diário de custo da API seria excedido."""

    def __init__(self, current_cost: float, limit: float):
        self.current_cost = current_cost
        self.limit = limit
        super().__init__(
            f"Limite diário de API excedido: ${current_cost:.4f} >= ${limit:.2f}. "
            f"Aguarda reset às 00:00 UTC ou aumenta MAX_DAILY_COST_USD."
        )


class AgentNotFound(Exception):
    """Levantada quando o Boss não consegue identificar o agente destino."""

    def __init__(self, intent: str):
        self.intent = intent
        super().__init__(f"Não foi possível determinar o agente para: '{intent}'")


class IntegrationUnavailable(Exception):
    """Levantada quando uma integração externa (UNIFIED, ERP) não está disponível."""

    def __init__(self, integration: str, reason: str = ""):
        self.integration = integration
        super().__init__(
            f"Integração '{integration}' indisponível. {reason}".strip()
        )
