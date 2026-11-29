"""Agente Concursos Públicos — prospeção, filtragem e alertas."""

import json
import logging
from datetime import date, timedelta
from typing import Optional

import httpx

from agents.base import BaseAgent, MODEL_HAIKU, MODEL_SONNET
from core.database import get_db
from config.settings import settings
from core.exceptions import ApprovalRequired

logger = logging.getLogger(__name__)

# Códigos CPV relevantes para a NBRLux
NBR_CPV_CODES = [
    "45310000",  # Trabalhos de instalação elétrica
    "45311000",  # Instalação elétrica de equipamentos e cablagem
    "45312000",  # Instalação de sistemas de alarme e de antenas
    "45316000",  # Instalação de sistemas de iluminação
    "35121000",  # Equipamento de segurança
    "09331200",  # Painéis solares fotovoltaicos
    "45317000",  # Outros trabalhos de instalação elétrica
    "45314000",  # Instalação de redes de telecomunicações
    "31625000",  # Alarmes contra incêndio e roubos
    "45343000",  # Trabalhos de instalação de proteção contra incêndios
    "31158000",  # Carregadores
    "45261215",  # Trabalhos de cobertura com painéis solares
]


class ConcursosAgent(BaseAgent):
    """Prospeção automática de concursos públicos compatíveis com a NBRLux."""

    agent_id = "concursos"
    allowed_read_scopes = ["empresa", "estrategia", "conhecimento_tecnico"]
    allowed_write_scopes = ["concursos"]
    default_model = MODEL_HAIKU

    def handle(self, message: str, user_id: str) -> str:
        classify_prompt = f"""Classifica este pedido de concursos:
- pesquisar: pesquisar novos concursos
- listar: listar concursos encontrados
- analisar: analisar um concurso específico
- estado: estado de concursos em curso
- outro

Pedido: {message}
Responde apenas com a categoria."""

        categoria = self.call_claude(classify_prompt, max_tokens=20).strip().lower()

        if "pesquisar" in categoria:
            return self._search_and_report(user_id)
        elif "listar" in categoria:
            return self._list_tenders(message)
        elif "analisar" in categoria:
            return self._analyze_tender(message, user_id)
        else:
            return self.call_claude(
                f"Pedido sobre concursos públicos: {message}", max_tokens=600
            )

    async def search_base_gov(self) -> list[dict]:
        """Pesquisa concursos no Base.gov.pt por CPV.

        Consulta a API pública do Base.gov.pt e filtra por CPV.
        """
        tenders = []
        base_url = settings.base_gov_api_url

        async with httpx.AsyncClient(timeout=30.0) as client:
            for cpv in NBR_CPV_CODES[:6]:  # Limitar chamadas por execução
                try:
                    response = await client.get(
                        f"{base_url}/contratos",
                        params={
                            "cpvs": cpv,
                            "tipo": "2",  # Ajuste directo e concurso
                            "estado": "1",  # Em curso
                            "pageSize": "20",
                        },
                    )
                    if response.status_code == 200:
                        data = response.json()
                        items = data.get("items", data if isinstance(data, list) else [])
                        for item in items:
                            tenders.append({
                                "portal": "base.gov.pt",
                                "reference": str(item.get("id", "")),
                                "title": item.get("descricaoTipo", item.get("objectoContrato", ""))[:200],
                                "entity": item.get("entidadeAdjudicante", {}).get("description", "") if isinstance(item.get("entidadeAdjudicante"), dict) else str(item.get("entidadeAdjudicante", "")),
                                "cpv_codes": json.dumps([cpv]),
                                "estimated_value": float(item.get("precoContratual", 0) or 0),
                                "deadline": item.get("prazoExecucao"),
                                "raw": item,
                            })
                except Exception as e:
                    logger.warning(f"Erro a pesquisar CPV {cpv} no Base.gov: {e}")

        logger.info(f"Base.gov.pt: {len(tenders)} concursos encontrados")
        return tenders

    def score_tender(self, tender: dict) -> float:
        """Atribui um score de relevância 0-10 ao concurso usando Haiku."""
        empresa_facts = self.memory.get_facts("empresa")
        empresa_context = "\n".join(
            f"- {f['key']}: {f['value']}" for f in empresa_facts[:5]
        ) if empresa_facts else "Empresa de instalações técnicas em Portugal."

        prompt = f"""Avalia a relevância deste concurso público para a NBRLux (empresa de instalações técnicas: eletricidade, SCIE, solar, telecomunicações, segurança, domótica).

EMPRESA:
{empresa_context}
Localização: Braga, Porto, Lisboa

CONCURSO:
Título: {tender.get('title', '')}
Entidade: {tender.get('entity', '')}
Valor estimado: €{tender.get('estimated_value', 0):,.0f}
CPV: {tender.get('cpv_codes', '')}

Atribui um score de 0 a 10 onde:
10 = concurso ideal (serviços elétricos/SCIE/solar, valor 10k-500k, zona Norte/Centro)
7-9 = muito relevante
5-6 = relevante mas com reservas
0-4 = pouco ou nada relevante

Responde APENAS com o número (ex: 7.5)"""

        try:
            result = self.call_claude(prompt, max_tokens=10)
            score = float(result.strip().split()[0])
            return min(10.0, max(0.0, score))
        except Exception:
            return 5.0

    def save_tender(self, tender: dict, score: float) -> str:
        """Guarda concurso na base de dados."""
        import uuid as uuid_mod
        tender_id = str(uuid_mod.uuid4())

        with get_db() as conn:
            existing = conn.execute(
                "SELECT id FROM public_tenders WHERE reference=? AND portal=?",
                (tender.get("reference", ""), tender.get("portal", "")),
            ).fetchone()

            if existing:
                conn.execute(
                    "UPDATE public_tenders SET relevance_score=? WHERE id=?",
                    (score, existing["id"]),
                )
                return existing["id"]

            conn.execute(
                """INSERT INTO public_tenders(
                    id, portal, reference, title, entity, cpv_codes,
                    estimated_value, deadline, relevance_score, status
                ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    tender_id,
                    tender.get("portal", "base.gov.pt"),
                    tender.get("reference", ""),
                    tender.get("title", "")[:200],
                    tender.get("entity", "")[:200],
                    tender.get("cpv_codes", "[]"),
                    tender.get("estimated_value", 0),
                    tender.get("deadline"),
                    score,
                    "encontrado",
                ),
            )
        return tender_id

    def _search_and_report(self, user_id: str) -> str:
        """Versão síncrona para uso via Telegram (chama asyncio)."""
        import asyncio
        try:
            loop = asyncio.get_event_loop()
            tenders = loop.run_until_complete(self.search_base_gov())
        except RuntimeError:
            tenders = asyncio.run(self.search_base_gov())

        relevant = []
        for tender in tenders:
            score = self.score_tender(tender)
            self.save_tender(tender, score)
            if score >= settings.tender_min_score:
                relevant.append((tender, score))

        relevant.sort(key=lambda x: x[1], reverse=True)

        if not relevant:
            return f"🔍 Pesquisa concluída — {len(tenders)} concursos encontrados, nenhum acima do score {settings.tender_min_score}."

        lines = [f"🏛️ {len(relevant)} concurso(s) relevante(s) encontrado(s):\n"]
        for tender, score in relevant[:5]:
            lines.append(
                f"• [{score:.1f}/10] {tender['title'][:60]}\n"
                f"  Entidade: {tender.get('entity','?')[:50]}\n"
                f"  Valor: €{tender.get('estimated_value',0):,.0f}\n"
            )

        return "\n".join(lines)

    def _list_tenders(self, message: str) -> str:
        """Lista concursos guardados por relevância."""
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM public_tenders WHERE status='encontrado' "
                "ORDER BY relevance_score DESC LIMIT 10"
            ).fetchall()

        if not rows:
            return "Nenhum concurso em análise. Usa 'pesquisar concursos' para actualizar."

        lines = ["📋 Concursos em análise:\n"]
        for r in rows:
            lines.append(
                f"• [{r['relevance_score']:.1f}/10] {r['title'][:60]}\n"
                f"  {r['entity'][:40]} | €{r['estimated_value']:,.0f}\n"
            )
        return "\n".join(lines)

    def _analyze_tender(self, message: str, user_id: str) -> str:
        """Análise detalhada de um concurso específico."""
        return self.call_claude(
            f"Análise detalhada de concurso público: {message}\n\n"
            "Avalia: viabilidade, competências necessárias, riscos, estimativa de custo de proposta.",
            model=MODEL_SONNET,
            max_tokens=1000,
        )

    def submit_bid_directly(self, *args, **kwargs) -> None:
        """BLOQUEADO — submissão de proposta requer aprovação humana."""
        self._block_irreversible("submeter_proposta_concurso")
