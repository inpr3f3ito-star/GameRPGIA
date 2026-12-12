import os
from typing import Optional
from pydantic import BaseModel, Field

MODELO_IA = "qwen2.5:1.5b"
PASTA_PERSONAGENS = "personagens"
os.makedirs(PASTA_PERSONAGENS, exist_ok=True)

ARENAS = [
    "Ruínas de um templo submerso, com pilares quebrados e poças d'água nas bordas.",
    "Ponte de pedra estreita suspensa sobre um desfiladeiro com ventos cortantes.",
    "Forja anã abandonada, cheia de correntes penduradas, brasas e bigornas.",
    "Coliseu de areia movediça cercado por estátuas antigas e tochas acesas.",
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
    cura: int = 0
    item_usado: Optional[str] = None
    status_inimigo: Optional[str] = None
    status_proprio: Optional[str] = None
    narracao: str = ""
    resumo: str = ""