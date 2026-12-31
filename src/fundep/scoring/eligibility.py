"""Call-specific eligibility checks and evidence for human review."""

import json
import re
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
StatusCriterio = Literal["atendido", "nao_atendido", "desconhecido"]
StatusElegibilidade = Literal["elegivel", "inelegivel", "revisao_humana"]

STATUS_CRITERIO_PT = {
    "atendido": "Atendido",
    "nao_atendido": "Não atendido",
    "desconhecido": "Desconhecido",
}

STATUS_ELEGIBILIDADE_PT = {
    "elegivel": "Elegível",
    "inelegivel": "Inelegível",
    "revisao_humana": "Revisão humana necessária",
}

_VALOR_SOLICITADO = re.compile(r"^\s*valor solicitado(?: à fundep)?\s*:\s*(.*)$", re.IGNORECASE)
_VALOR_BRL = re.compile(r"R\$\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{2}))?", re.IGNORECASE)


class Requisito(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Texto
    descricao: Texto
    fonte: Texto
    trecho_edital: Texto
    limite_centavos: Annotated[int, Field(strict=True, gt=0)] | None = None
    minimo_centavos: Annotated[int, Field(strict=True, gt=0)] | None = None

    @model_validator(mode="after")
    def validar_faixa(self):
        if self.minimo_centavos is not None and (
            self.limite_centavos is None or self.minimo_centavos > self.limite_centavos
        ):
            raise ValueError("A faixa de aporte precisa de um teto igual ou superior ao mínimo.")
        return self


class EvidenciaRevisor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["atendido", "nao_atendido"]
    fonte: Texto
    evidencia: Texto


class RevisaoElegibilidade(BaseModel):
    """Operator-provided findings tied to the proposal and the reviewed rules."""

    model_config = ConfigDict(extra="forbid")

    referencia: Texto
    revisor: Texto
    criterios: dict[str, EvidenciaRevisor]


@dataclass
class DetalheCriterio:
    id: str
    descricao: str
    status: StatusCriterio
    fonte_edital: str
    trecho_edital: str
    evidencia: str
    fonte_evidencia: str = ""


@dataclass
class ResultadoElegibilidade:
    status: StatusElegibilidade
    criterios: list[DetalheCriterio]
    referencia: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _objeto_sem_chaves_duplicadas(pares: list[tuple[str, object]]) -> dict:
    objeto = dict(pares)
    if len(objeto) != len(pares):
        raise ValueError("Chaves duplicadas no checklist de elegibilidade.")
    return objeto


def _carregar_requisitos(chamada_id: str, arquivo: Path) -> list[Requisito]:
    with arquivo.open(encoding="utf-8") as stream:
        chamadas = json.load(stream, object_pairs_hook=_objeto_sem_chaves_duplicadas)
    if not isinstance(chamadas, dict):
        raise ValueError("Esperado um objeto com os IDs das chamadas como chaves.")
    dados = chamadas.get(chamada_id, [])
    if not isinstance(dados, list):
        raise ValueError("Esperada uma lista de requisitos para a chamada.")
    requisitos = [Requisito.model_validate(item) for item in dados]
    if len({item.id for item in requisitos}) != len(requisitos):
        raise ValueError("IDs de requisitos duplicados na chamada.")
    return requisitos


def _valor_solicitado(proposta: str) -> tuple[int, str] | None:
    """Read a single, explicitly labelled BRL amount from the submitted text."""
    linhas = [
        (linha.strip(), match.group(1).strip())
        for linha in proposta.splitlines()
        if (match := _VALOR_SOLICITADO.fullmatch(linha))
    ]
    if len(linhas) != 1:
        return None
    trecho, valor = linhas[0]
    match = _VALOR_BRL.fullmatch(valor)
    if not match:
        return None
    reais, centavos = match.groups()
    digitos = reais.replace(".", "")
    if len(digitos) > 15:
        return None
    total = int(digitos) * 100 + int(centavos or 0)
    return (total, trecho) if total > 0 else None


def _formatar_centavos(valor: int) -> str:
    reais, fracao = divmod(valor, 100)
    return f"R$ {reais:,}".replace(",", ".") + f",{fracao:02d}"


def _avaliar_criterio(
    requisito: Requisito,
    valor: tuple[int, str] | None,
    revisao: RevisaoElegibilidade | None,
) -> DetalheCriterio:
    status: StatusCriterio = "desconhecido"
    evidencia = "Aguardando evidência e parecer do revisor."
    fonte_evidencia = ""
    parecer = revisao.criterios.get(requisito.id) if revisao else None

    if requisito.limite_centavos is not None:
        if valor is None:
            evidencia = "Valor solicitado ausente ou ambíguo. Confirme o orçamento na revisão humana."
        else:
            centavos, trecho = valor
            minimo = requisito.minimo_centavos
            limite = requisito.limite_centavos
            dentro_da_faixa = (minimo is None or minimo <= centavos) and centavos <= limite
            status = "atendido" if dentro_da_faixa else "nao_atendido"
            teto = _formatar_centavos(limite)
            faixa = (
                f"Faixa cadastrada de {_formatar_centavos(minimo)} a {teto}"
                if minimo is not None
                else f"Limite cadastrado de {teto}"
            )
            evidencia = f'“{trecho}” · {faixa}.'
            fonte_evidencia = "Proposta avaliada e limite cadastrado no edital"

    if parecer and (status == "desconhecido" or parecer.status == "nao_atendido"):
        status = parecer.status
        evidencia = parecer.evidencia
        fonte_evidencia = f"{parecer.fonte} (revisor: {revisao.revisor})"

    return DetalheCriterio(
        id=requisito.id,
        descricao=requisito.descricao,
        status=status,
        fonte_edital=requisito.fonte,
        trecho_edital=requisito.trecho_edital,
        evidencia=evidencia,
        fonte_evidencia=fonte_evidencia,
    )


def avaliar_elegibilidade(
    proposta: str,
    chamada: dict | None,
    arquivo_requisitos: Path | None,
    revisao: RevisaoElegibilidade | None = None,
) -> ResultadoElegibilidade:
    chamada_id = str(chamada["id"]) if chamada and chamada.get("id") is not None else ""
    requisitos = []
    motivo = "Nenhum checklist de requisitos obrigatórios cadastrado para a chamada selecionada."
    if chamada_id and arquivo_requisitos:
        try:
            requisitos = _carregar_requisitos(chamada_id, arquivo_requisitos)
        except (OSError, ValueError):
            motivo = "Checklist de elegibilidade inválido ou indisponível. Verifique a configuração."
    if not requisitos:
        return ResultadoElegibilidade("revisao_humana", [
            DetalheCriterio(
                id="checklist_edital",
                descricao="Cobertura dos requisitos obrigatórios do edital",
                status="desconhecido",
                fonte_edital=(chamada or {}).get("url") or "",
                trecho_edital="",
                evidencia=motivo,
            )
        ])

    texto_normalizado = proposta.replace("\r\n", "\n").replace("\r", "\n")
    regras_revisadas = [
        item.model_dump(exclude={"minimo_centavos"} if item.minimo_centavos is None else None)
        for item in requisitos
    ]
    dados = [chamada_id, texto_normalizado, regras_revisadas]
    referencia = sha256(json.dumps(dados, sort_keys=True).encode("utf-8")).hexdigest()
    revisao_desatualizada = revisao is not None and revisao.referencia != referencia
    valor = _valor_solicitado(proposta)
    criterios = [
        _avaliar_criterio(item, valor, None if revisao_desatualizada else revisao)
        for item in requisitos
    ]
    if revisao_desatualizada:
        for criterio in criterios:
            if criterio.status == "desconhecido":
                criterio.evidencia += " O parecer fornecido corresponde a outra versão ou chamada."

    status: StatusElegibilidade = "elegivel"
    if any(c.status == "nao_atendido" for c in criterios):
        status = "inelegivel"
    elif any(c.status == "desconhecido" for c in criterios):
        status = "revisao_humana"
    return ResultadoElegibilidade(status, criterios, referencia)
