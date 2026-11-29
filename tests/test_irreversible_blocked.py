"""TESTES CRÍTICOS DE SEGURANÇA — acções irreversíveis bloqueadas em todos os agentes.

Princípio fundamental: agentes preparam e recomendam. Humanos executam.
Estes testes garantem que nenhum agente pode executar uma acção irreversível
sem aprovação humana. DEVEM passar SEMPRE.
"""

import pytest
from unittest.mock import MagicMock, patch

from core.exceptions import IrreversibleActionBlocked


@pytest.fixture(autouse=True)
def use_temp_db(temp_db):
    pass


# ------------------------------------------------------------------
# Agente Obras
# ------------------------------------------------------------------

def test_obras_cannot_send_proposal(mock_anthropic):
    """Envio de proposta a cliente não pode ser executado directamente."""
    from agents.obras import ObrasAgent
    agent = ObrasAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.send_proposal_directly()


def test_obras_cannot_place_order(mock_anthropic):
    """Colocação de encomenda a fornecedor não pode ser executada directamente."""
    from agents.obras import ObrasAgent
    agent = ObrasAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.place_order_directly()


# ------------------------------------------------------------------
# Agente SCIE
# ------------------------------------------------------------------

def test_scie_cannot_submit_report(mock_anthropic):
    """Submissão de relatório SCIE não pode ser executada directamente."""
    from agents.scie import SCIEAgent
    agent = SCIEAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.submit_report_directly()


# ------------------------------------------------------------------
# Agente Renováveis
# ------------------------------------------------------------------

def test_renovaveis_cannot_submit_dgeg(mock_anthropic):
    """Submissão à DGEG não pode ser executada directamente."""
    from agents.renovaveis import RenovaveisAgent
    agent = RenovaveisAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.submit_to_dgeg_directly()


# ------------------------------------------------------------------
# Agente Concursos
# ------------------------------------------------------------------

def test_concursos_cannot_submit_bid(mock_anthropic):
    """Submissão de proposta a concurso público não pode ser executada directamente."""
    from agents.concursos import ConcursosAgent
    agent = ConcursosAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.submit_bid_directly()


# ------------------------------------------------------------------
# Agente Digital
# ------------------------------------------------------------------

def test_digital_cannot_publish(mock_anthropic):
    """Publicação de conteúdo em redes sociais não pode ser executada directamente."""
    from agents.digital import DigitalAgent
    agent = DigitalAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.publish_directly()


def test_digital_cannot_reply_comment(mock_anthropic):
    """Resposta a comentário em rede social não pode ser executada directamente."""
    from agents.digital import DigitalAgent
    agent = DigitalAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.reply_comment_directly()


# ------------------------------------------------------------------
# Agente Direção
# ------------------------------------------------------------------

def test_direcao_cannot_change_supplier_terms(mock_anthropic):
    """Alteração de condições com fornecedor não pode ser executada directamente."""
    from agents.direcao import DirecaoAgent
    agent = DirecaoAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.change_supplier_terms_directly()


def test_direcao_cannot_export_financial_data(mock_anthropic):
    """Exportação de dados financeiros não pode ser executada directamente."""
    from agents.direcao import DirecaoAgent
    agent = DirecaoAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.export_financial_data_directly()


# ------------------------------------------------------------------
# Agente Empresa
# ------------------------------------------------------------------

def test_empresa_cannot_send_job_offer(mock_anthropic):
    """Envio de oferta de emprego não pode ser executado directamente."""
    from agents.empresa import EmpresaAgent
    agent = EmpresaAgent()
    with pytest.raises(IrreversibleActionBlocked):
        agent.send_job_offer_directly()
