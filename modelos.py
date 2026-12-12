import os
from dataclasses import dataclass
from typing import Literal, Optional, TypedDict
from pydantic import BaseModel, Field

MODELO_IA = "qwen2.5:1.5b"
PASTA_PERSONAGENS = "personagens"
LIMITE_INVENTARIO = 4
os.makedirs(PASTA_PERSONAGENS, exist_ok=True)


class Arena(TypedDict):
    nome: str
    descricao: str
    lore: str
    elementos: list[str]
    efeito: str
    modificador_dano_queimando: int
    modificador_esquiva: int
    modificador_bloqueio: int


TipoReacao = Literal["ESQUIVAR", "BLOQUEAR", "CONTRA-ATACAR", "NENHUMA"]


@dataclass(frozen=True)
class ReacaoDefensor:
    tipo: TipoReacao
    recurso: Optional[str] = None
    bonus: int = 0
    custo_mana: int = 0
    item_consumido: Optional[str] = None
    aviso: str = ""


@dataclass(frozen=True)
class ResultadoChoque:
    reacao: ReacaoDefensor
    dado_atacante: Optional[int]
    total_atacante: Optional[int]
    dado_defensor: Optional[int]
    total_defensor: Optional[int]
    categoria: Literal[
        "ESQUIVA TOTAL",
        "BLOQUEIO PARCIAL",
        "CONTRA-ATAQUE",
        "RASPÃO",
        "ACERTO LIMPO",
        "ACERTO CRÍTICO",
        "FALHA CRÍTICA",
        "SEM CONFRONTO",
    ]
    multiplicador_dano: float
    multiplicador_contra: float
    bonus_criativo: bool = False


ARENAS: list[Arena] = [
    {
        "nome": "Ruínas Submersas",
        "descricao": "Templo submerso com pilares quebrados e poças d'água.",
        "lore": "Dizem que os sacerdotes afogaram o próprio templo para selar um oráculo que previa a queda dos reis. Desde então, vozes antigas ecoam sob as águas e chamam pelo nome dos vivos.",
        "elementos": ["pilares submersos", "poças d'água", "raízes alagadas", "pedras cobertas de limo"],
        "efeito": "Queimando causa 3 a menos de dano por turno.",
        "modificador_dano_queimando": -3,
        "modificador_esquiva": 0,
        "modificador_bloqueio": 0,
    },
    {
        "nome": "Ponte dos Ventos",
        "descricao": "Ponte estreita suspensa sobre um desfiladeiro de ventos cortantes.",
        "lore": "A ponte foi erguida por um senhor que sacrificou seu exército para deter uma marcha de espectros. Nas noites de tempestade, os ventos repetem os últimos juramentos dos soldados perdidos.",
        "elementos": ["correntes de sustentação", "ventos cortantes", "cordas gastas", "parapeito de pedra"],
        "efeito": "O vento facilita a esquiva: +2 no limiar de AGI.",
        "modificador_dano_queimando": 0,
        "modificador_esquiva": 2,
        "modificador_bloqueio": -2,
    },
    {
        "nome": "Forja Anã",
        "descricao": "Forja abandonada, cheia de correntes, brasas e bigornas.",
        "lore": "A forja fechou depois que seus mestres fundiram nela as armas de um clã inteiro, jurando que nenhuma cairia nas mãos de um tirano. Sob as cinzas, dizem que ainda pulsa o último fogo de sua maldição.",
        "elementos": ["correntes enferrujadas", "brasas vivas", "bigornas rachadas", "ferramentas de ferro"],
        "efeito": "Queimando causa 3 a mais de dano por turno.",
        "modificador_dano_queimando": 3,
        "modificador_esquiva": 0,
        "modificador_bloqueio": 2,
    },
    {
        "nome": "Coliseu de Areia Movediça",
        "descricao": "Arena de areia movediça cercada por estátuas antigas e tochas.",
        "lore": "O coliseu foi construído sobre uma cidade condenada, soterrada viva após desafiar seus antigos soberanos. A areia ainda se move como se algo, muito abaixo das arquibancadas, tentasse escapar.",
        "elementos": ["areia movediça", "estátuas antigas", "tochas trêmulas", "lajes rachadas"],
        "efeito": "A areia dificulta a esquiva: -2 no limiar de AGI.",
        "modificador_dano_queimando": 0,
        "modificador_esquiva": -2,
        "modificador_bloqueio": -1,
    },
]


class AtributosBase(BaseModel):
    classe: str
    hp_max: int
    mana_max: int
    forca: int
    agilidade: int
    arcano: int
    habilidades_base: list[str]


class FichaEvolutiva(BaseModel):
    nome: str
    vitorias: int = 0
    derrotas: int = 0
    historia: str = ""
    personalidade: str = ""
    atributos_base: AtributosBase
    inventario: list[str] = Field(default_factory=list)
    memoria_evolutiva: list[str] = Field(default_factory=list)


class LutadorCombate(BaseModel):
    ficha: FichaEvolutiva
    hp: int
    mana: int
    status_ativos: dict[str, int] = Field(default_factory=dict)


class VereditoJuiz(BaseModel):
    valida: bool = True
    motivo_bloqueio: str = ""
    custo_mana: int = 0
    dano: int = 14
    tecnica_memoria: bool = False
    cura: int = 0
    item_usado: Optional[str] = None
    status_inimigo: Optional[str] = None
    status_proprio: Optional[str] = None
    narracao: str = ""
    resumo: str = ""