"""Agente Presença Digital — conteúdo, redes sociais, marca NBRLux."""

import logging

from agents.base import BaseAgent, MODEL_SONNET
from core.exceptions import ApprovalRequired

logger = logging.getLogger(__name__)

TOM_MARCA = """Tom de comunicação NBRLux:
- Profissional, directo e técnico
- Sem anglicismos excessivos
- Destaca competência e fiabilidade
- Nunca menciona clientes sem autorização explícita
- Nunca publica valores ou preços de obras
- Foco em: qualidade técnica, equipa experiente, certificações, inovação"""


class DigitalAgent(BaseAgent):
    """Gestão de conteúdo digital e presença nas redes sociais da NBRLux."""

    agent_id = "digital"
    allowed_read_scopes = ["empresa", "clientes", "estrategia"]
    allowed_write_scopes = []  # Digital não escreve memória
    default_model = MODEL_SONNET

    def handle(self, message: str, user_id: str) -> str:
        classify_prompt = f"""Classifica este pedido de marketing digital:
- post: criar post para redes sociais
- calendario: plano de conteúdos mensal
- caso_estudo: transformar obra em caso de estudo
- resposta: rascunho de resposta a comentário
- estrategia: questão de estratégia digital
- outro

Pedido: {message}
Responde apenas com a categoria."""

        categoria = self.call_claude(classify_prompt, max_tokens=20).strip().lower()

        if "post" in categoria:
            return self._create_post(message, user_id)
        elif "calendario" in categoria:
            return self._content_calendar(message, user_id)
        elif "caso_estudo" in categoria:
            return self._case_study(message, user_id)
        elif "resposta" in categoria:
            return self._draft_reply(message, user_id)
        else:
            return self.call_claude(
                f"Questão de presença digital NBRLux: {message}\n\n{TOM_MARCA}",
                max_tokens=700,
            )

    def _create_post(self, message: str, user_id: str) -> str:
        """Cria rascunho de post — requer aprovação antes de publicar."""
        empresa_facts = self.memory.get_facts("empresa")
        empresa_context = "\n".join(
            f"- {f['key']}: {f['value']}" for f in empresa_facts[:3]
        ) if empresa_facts else ""

        prompt = f"""Cria rascunhos de posts para redes sociais da NBRLux.

{TOM_MARCA}

CONTEXTO DA EMPRESA:
{empresa_context}

PEDIDO: {message}

Cria 2 variantes:
1. LinkedIn (mais formal, 150-200 palavras, hashtags técnicas)
2. Instagram/Facebook (mais visual, 80-120 palavras, emojis moderados)

IMPORTANTE: Não incluir nomes de clientes, valores de obra ou dados confidenciais."""

        draft = self.call_claude(prompt, max_tokens=800)
        return (
            f"📝 Rascunhos preparados:\n\n{draft}\n\n"
            "⚠️ REQUER APROVAÇÃO antes de publicar em qualquer rede social.\n"
            "Para aprovar: /aprovar"
        )

    def _content_calendar(self, message: str, user_id: str) -> str:
        """Propõe calendário de conteúdos para o próximo mês."""
        from datetime import date
        import calendar

        hoje = date.today()
        proximo_mes = hoje.replace(day=1)
        if hoje.month == 12:
            proximo_mes = proximo_mes.replace(year=hoje.year + 1, month=1)
        else:
            proximo_mes = proximo_mes.replace(month=hoje.month + 1)

        empresa_facts = self.memory.get_facts("empresa")
        empresa_context = "\n".join(
            f"- {f['key']}: {f['value']}" for f in empresa_facts[:5]
        ) if empresa_facts else ""

        prompt = f"""Cria um calendário de conteúdos para a NBRLux para {proximo_mes.strftime('%B %Y')}.

{TOM_MARCA}

EMPRESA:
{empresa_context}

PEDIDO ADICIONAL: {message}

Propõe 8-12 publicações, distribuídas ao longo do mês:
- Tema da publicação
- Plataforma (LinkedIn, Instagram, ambas)
- Data sugerida
- Ideia de conteúdo (2-3 linhas)
- Tipo de media sugerido (foto, carrossel, texto)

Inclui variedade: obra concluída, dica técnica, equipa, produto/serviço, regulamentação."""

        return self.call_claude(prompt, max_tokens=1200)

    def _case_study(self, message: str, user_id: str) -> str:
        """Transforma uma obra num caso de estudo para publicação."""
        prompt = f"""Transforma a seguinte obra/projecto num caso de estudo para publicação digital.

{TOM_MARCA}

OBRA: {message}

Estrutura:
- Título apelativo (sem nome de cliente)
- Desafio / necessidade
- Solução implementada
- Tecnologias e materiais utilizados
- Resultado alcançado
- Citação fictícia de satisfação do cliente (sem identificar)

NÃO incluir: nome do cliente, valor da obra, morada exacta.
Usar apenas: cidade/zona geográfica, tipo de instalação, dimensão aproximada."""

        draft = self.call_claude(prompt, max_tokens=900)
        return (
            f"📖 Rascunho de caso de estudo:\n\n{draft}\n\n"
            "⚠️ Validar com o Bruno antes de publicar — verificar se o cliente autoriza."
        )

    def _draft_reply(self, message: str, user_id: str) -> str:
        """Rascunho de resposta a comentário/mensagem nas redes."""
        prompt = f"""Cria um rascunho de resposta para a NBRLux ao seguinte comentário/mensagem nas redes sociais:

{TOM_MARCA}

COMENTÁRIO/MENSAGEM: {message}

Tom: profissional, cordial, sem prometer nada específico.
Convida ao contacto directo para assuntos comerciais.
Máximo 3-4 frases."""

        draft = self.call_claude(prompt, max_tokens=300)
        return (
            f"💬 Rascunho de resposta:\n\n{draft}\n\n"
            "⚠️ Requer aprovação antes de publicar."
        )

    def publish_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — qualquer publicação requer aprovação humana."""
        self._block_irreversible("publicar_conteudo")

    def reply_comment_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — respostas nas redes requerem aprovação humana."""
        self._block_irreversible("responder_comentario")
