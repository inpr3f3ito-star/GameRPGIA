import os
import re
import json
from modelos import PASTA_PERSONAGENS, AtributosBase, FichaEvolutiva


def caminho_arquivo_ficha(nome: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]", "_", nome.strip().lower())
    return os.path.join(PASTA_PERSONAGENS, f"{slug}.json")


def salvar_ficha(ficha: FichaEvolutiva) -> str:
    ficha.memoria_evolutiva = [m.strip() for m in ficha.memoria_evolutiva if m.strip()][:5]
    caminho = caminho_arquivo_ficha(ficha.nome)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(ficha.model_dump(), f, ensure_ascii=False, indent=2)
    return caminho


def carregar_todas_fichas() -> list[FichaEvolutiva]:
    fichas = []
    for arquivo in sorted(os.listdir(PASTA_PERSONAGENS)):
        if not arquivo.endswith(".json"):
            continue
        caminho = os.path.join(PASTA_PERSONAGENS, arquivo)
        try:
            with open(caminho, "r", encoding="utf-8") as f:
                dados = json.load(f)

            if "atributos_base" not in dados and "classe" in dados:
                migrada = FichaEvolutiva(
                    nome=dados["nome"],
                    vitorias=dados.get("vitorias", 0),
                    derrotas=dados.get("derrotas", 0),
                    atributos_base=AtributosBase(
                        classe=dados["classe"],
                        hp_max=dados.get("hp_max", 100),
                        mana_max=dados.get("mana_max", 80),
                        forca=5,
                        agilidade=5,
                        arcano=5,
                        habilidades_base=dados.get("habilidades", ["Golpe Rápido", "Guarda Fechada"]),
                    ),
                    inventario=dados.get("inventario", ["Poção de Cura"]),
                    memoria_evolutiva=[],
                )
                salvar_ficha(migrada)
                fichas.append(migrada)
            else:
                fichas.append(FichaEvolutiva.model_validate(dados))
        except Exception:
            continue
    return fichas