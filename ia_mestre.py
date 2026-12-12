import re
import random
import unicodedata
from textwrap import shorten
from typing import Optional
import ollama
from modelos import (
    Arena,
    LIMITE_INVENTARIO,
    MODELO_IA,
    LutadorCombate,
    ReacaoDefensor,
    ResultadoChoque,
    VereditoJuiz,
)

try:
    cliente_ollama = ollama.Client(timeout=90.0)
except Exception:
    cliente_ollama = ollama

SYSTEM_PROMPT_JUIZ = """És o Juiz de uma arena PvP de fantasia medieval. Julga a ação e a reação declaradas usando o resultado fechado do choque de dados fornecido pelo motor.

REGRAS RÍGIDAS:
1. MEMÓRIA_EVOLUTIVA: Lê todos os tópicos. TÉCNICA/GOLPE identifica uma técnica aprendida e utilizável; CICATRIZ/TRAUMA é um fato permanente da história.
2. VALIDA: Escreve SIM se a ação faz sentido com classe, habilidades, inventário ou técnicas aprendidas na memória. Nunca bloqueies uma técnica registrada ali, mesmo que não esteja em habilidades_base ou não combine com a classe. Cicatrizes e traumas são fatos narrativos, não motivos para bloquear ações.
3. DESFECHO: A etiqueta seca recebida é definitiva; não inventes nem contradigas o resultado. ESQUIVA TOTAL evita todo o dano; BLOQUEIO PARCIAL reduz o dano; CONTRA-ATAQUE evita o golpe inicial; RASPÃO é superficial; ACERTO LIMPO é normal; ACERTO CRÍTICO é decisivo; FALHA CRÍTICA causa dano mínimo.
4. DANO: 0 para defesa/concentração/cura; 10 a 15 para ataque básico; 16 a 24 para habilidade especial ou item ofensivo. Para ataques defendidos, informa o dano-base normal; o motor calcula o dano final.
5. MANA: 0 para ataque físico ou uso de item; 15 a 25 se usar uma habilidade especial.
6. ITEM: Se o atacante usou item do próprio inventário, escreve o nome exato; caso contrário, NENHUM. O item usado na reação pertence ao defensor e não deve ser informado neste campo.
7. STATUS_INIMIGO: Escreve Queimando, Envenenado, Atordoado, Cego ou NENHUM. Em ESQUIVA TOTAL ou CONTRA-ATAQUE, escreve NENHUM.
8. STATUS_PROPRIO: Escreve Protegido, Focado, Oculto ou NENHUM.
9. CONTINUIDADE: Usa CENA ANTERIOR para manter exatamente posições, ferimentos visíveis e ritmo físico, sem reiniciar o combate nem contradizer o turno anterior.
10. NARRACAO: Escreve literatura de fantasia em terceira pessoa, como um único parágrafo fluido de 4 a 5 frases. Segue esta coreografia: (1) execução do golpe: prepara corpo, arma ou magia refletindo personalidade e ação do jogador; (2) reação do defensor: esquiva, apara ou contra-ataca conforme a REAÇÃO e interage fisicamente com elementos da arena; (3) consequência sensorial: impacto, som, recuo e estado físico, sempre respeitando 100% o DESFECHO REAL. Nunca narres esquiva se o golpe acertou nem acerto se houve esquiva. Não inventes dano, ferimento ou mudança de posição que contradiga os dados ou a cena anterior. Sem gírias, palavras inventadas ou colchetes em nomes. Português correto, tom sério e cinematográfico. Para SEM CONFRONTO, descreve apenas postura/concentração, sem inventar ataque.

Responde EXATAMENTE neste formato:
VALIDA: SIM
MOTIVO: NENHUM
DANO: 15
MANA: 0
CURA: 0
ITEM: NENHUM
STATUS_INIMIGO: NENHUM
STATUS_PROPRIO: NENHUM
NARRACAO: Vael inclinou o corpo e conduziu a lâmina num arco preciso, fiel à sua frieza. Nara recuou entre as correntes enferrujadas e ergueu a guarda. O aço atingiu seu ombro com um som seco, fazendo-a perder terreno sobre as pedras. O eco do choque atravessou a forja enquanto ambos buscavam firmar os pés.

O exemplo de NARRACAO acima corresponde a DESFECHO ACERTO LIMPO; adapta sempre a coreografia ao desfecho recebido."""


def chamar_modelo_texto(
    mensagens: list[dict],
    temperatura: float = 0.65,
    max_tokens: int = 320,
    repeat_penalty: float | None = None,
) -> tuple[str, Optional[str]]:
    try:
        opcoes = {
            "temperature": temperatura,
            "num_ctx": 1536,
            "num_predict": max_tokens,
        }
        if repeat_penalty is not None:
            opcoes["repeat_penalty"] = repeat_penalty
        response = cliente_ollama.chat(
            model=MODELO_IA,
            messages=mensagens,
            keep_alive="15m",
            options=opcoes,
        )
        texto = (response.message.content or "").strip()
        if not texto:
            return "", "O modelo devolveu uma resposta vazia."
        return texto, None
    except Exception as e:
        return "", str(e)


def extrair_campo(texto: str, padrao_chave: str, padrao: str = "") -> str:
    match = re.search(rf"^\s*{padrao_chave}\s*:\s*(.+)$", texto, re.MULTILINE | re.IGNORECASE)
    if not match:
        return padrao
    return match.group(1).strip().strip('"\'*')


def extrair_inteiro(texto: str, padrao_chave: str, padrao: int = 0) -> int:
    bruto = extrair_campo(texto, padrao_chave, "")
    nums = re.findall(r"\d+", bruto)
    return int(nums[0]) if nums else padrao


def limpar_nulo(valor: Optional[str]) -> Optional[str]:
    if not valor or not isinstance(valor, str):
        return None
    limpo = valor.strip().strip('"\'*')
    if limpo.lower() in {"none", "null", "nenhum", "nenhuma", "n/a", "não", "nao", "-", ""}:
        return None
    return limpo


def _normalizar_palavras(texto: str) -> list[str]:
    sem_acentos = unicodedata.normalize("NFKD", texto)
    texto_ascii = sem_acentos.encode("ascii", "ignore").decode("ascii").lower()
    return re.findall(r"[a-z0-9]+", texto_ascii)


def _extrair_tecnica_memoria(memoria: str) -> Optional[str]:
    palavras = _normalizar_palavras(memoria)
    marcadores_tecnica = {"tecnica", "golpe", "manobra", "finta", "movimento"}
    marcadores_aprendizado = {"aprendeu", "aprendida", "aprendido"}
    stopwords = {
        "a", "as", "com", "da", "das", "de", "do", "dos", "e", "em",
        "na", "nas", "no", "nos", "o", "os", "para", "por", "um", "uma",
        "usar", "executar",
    }

    if palavras and palavras[0] in marcadores_tecnica:
        nome_tokens = palavras[1:]
    else:
        indice_aprendizado = next(
            (i for i, palavra in enumerate(palavras) if palavra in marcadores_aprendizado),
            None,
        )
        if indice_aprendizado is None:
            return None
        nome_tokens = palavras[indice_aprendizado + 1 :]

    while nome_tokens and (
        nome_tokens[0] in stopwords
        or nome_tokens[0] in marcadores_tecnica | marcadores_aprendizado
    ):
        nome_tokens.pop(0)

    for i, palavra in enumerate(nome_tokens):
        if palavra in {"apos", "depois", "durante", "enquanto", "porque", "quando"}:
            nome_tokens = nome_tokens[:i]
            break

    nome_tokens = [
        palavra
        for palavra in nome_tokens
        if palavra not in stopwords
        and palavra not in marcadores_tecnica | marcadores_aprendizado
    ]
    return " ".join(nome_tokens) or None


def _encontrar_tecnica_memoria(lutador: LutadorCombate, acao: str) -> Optional[str]:
    stopwords = {
        "a", "as", "com", "da", "das", "de", "do", "dos", "e", "em",
        "na", "nas", "no", "nos", "o", "os", "para", "por", "um", "uma",
    }
    palavras_acao = [
        palavra
        for palavra in _normalizar_palavras(acao)
        if palavra not in stopwords
    ]
    for memoria in lutador.ficha.memoria_evolutiva:
        tecnica = _extrair_tecnica_memoria(memoria)
        if tecnica:
            palavras_tecnica = tecnica.split()
            tamanho = len(palavras_tecnica)
            if any(
                palavras_acao[i : i + tamanho] == palavras_tecnica
                for i in range(len(palavras_acao) - tamanho + 1)
            ):
                return tecnica
    return None


def gerar_kit_inicial(
    nome: str, classe: str, foco: str, conceito: str = ""
) -> tuple[list[str], list[str], str, str, Optional[str]]:
    conceito_prompt = conceito.strip() or "Nenhum conceito informado; inventa uma origem e motivação coerentes."
    prompt = f"""Cria o kit e a identidade narrativa de um personagem de fantasia medieval.

REGRAS IMPORTANTES:
- Nomes curtos, claros e diretos (2 ou 3 palavras no máximo).
- As habilidades devem combinar com a classe "{classe}" e ser adequadas a combate de fantasia medieval.
- Os itens devem ser consumíveis coerentes com fantasia medieval e combate.
- Não inclua armas modernas, veículos ou objetos náuticos.
- HISTORIA: exatamente 2 frases sobre a origem e o objetivo do lutador, respeitando o conceito fornecido.
- PERSONALIDADE: uma descrição curta, como "Frio e calculista" ou "Impulsivo e honrado".
- HISTORIA e PERSONALIDADE devem ficar completas na mesma linha de suas respectivas tags.

Personagem: {nome} | Classe: {classe} | Estilo: {foco}
Conceito ou motivação: {conceito_prompt}

Responde EXATAMENTE nestas 7 linhas (sem explicações extras):
HAB1: Nome da habilidade 1
HAB2: Nome da habilidade 2
HAB3: Nome da habilidade 3
ITEM1: Nome do item 1
ITEM2: Nome do item 2
HISTORIA: Duas frases sobre origem e objetivo.
PERSONALIDADE: Traços curtos de personalidade."""

    texto, erro = chamar_modelo_texto(
        [{"role": "user", "content": prompt}],
        temperatura=0.45,
        max_tokens=220,
    )

    habs = [extrair_campo(texto, f"HAB{i}") for i in range(1, 4)]
    habs = [h for h in habs if h and len(h) <= 35]

    itens = [extrair_campo(texto, f"ITEM{i}") for i in range(1, 3)]
    itens = [it for it in itens if it and len(it) <= 35]

    if len(habs) < 3:
        defaults_h = [f"Golpe de {classe}", "Postura Defensiva", "Investida Crítica"]
        habs.extend(defaults_h[len(habs):3])
    if len(itens) < 2:
        defaults_i = ["Poção de Cura", "Bomba de Fumaça"]
        itens.extend(defaults_i[len(itens):2])

    historia = extrair_campo(texto, "HISTORIA")
    personalidade = extrair_campo(texto, "PERSONALIDADE")
    frases_historia = _separar_frases(historia)
    if len(frases_historia) < 2:
        origem = conceito.strip() or f"um passado marcado pela vida como {classe.lower()}"
        historia = (
            f"{nome} veio de {origem}. Agora busca forjar seu próprio destino "
            "nas arenas."
        )
        frases_historia = _separar_frases(historia)
    historia = " ".join(frases_historia[:2])
    if not personalidade:
        personalidade = "Determinado e atento"

    return habs[:3], itens[:2], historia, personalidade, erro


def _formatar_lutador_prompt(titulo: str, l: LutadorCombate) -> str:
    ab = l.ficha.atributos_base
    status_str = ", ".join(l.status_ativos.keys()) if l.status_ativos else "Nenhum"
    itens_str = ", ".join(l.ficha.inventario) if l.ficha.inventario else "Vazio"
    mem_str = (
        "\n  - ".join(l.ficha.memoria_evolutiva)
        if l.ficha.memoria_evolutiva
        else "Nenhuma"
    )
    historia = (
        shorten(l.ficha.historia, width=220, placeholder="…")
        if l.ficha.historia
        else "Não registrada."
    )
    personalidade = l.ficha.personalidade or "Não definida."
    return (
        f"[{titulo}] {l.ficha.nome} ({ab.classe}) | HP: {l.hp}/{ab.hp_max} | Mana: {l.mana}/{ab.mana_max}\n"
        f"- História: {historia}\n"
        f"- Personalidade: {personalidade}\n"
        f"- Atributos: Força {ab.forca}, Agilidade {ab.agilidade}, Arcano {ab.arcano}\n"
        f"- Habilidades: {', '.join(ab.habilidades_base)}\n"
        f"- Inventário: {itens_str}\n"
        f"- Status atuais: {status_str}\n"
        f"- Memória evolutiva (técnicas aprendidas, cicatrizes e traumas):\n  - {mem_str}"
    )


def _ajustar_narracao_cinematografica(narracao: str) -> str:
    frases = _separar_frases(narracao)
    complementos = (
        "A tensão do duelo pesa sobre a arena.",
        "O ritmo do combate não cede.",
    )
    while len(frases) < 4:
        frases.append(complementos[(len(frases) - 2) % len(complementos)])
    return " ".join(frases[:5])


def _separar_frases(texto: str) -> list[str]:
    return [
        frase.strip()
        for frase in re.split(r"(?<=[.!?])\s+", texto.strip())
        if frase.strip()
    ]


def _ajustar_epilogo(epilogo: str) -> str:
    frases = _separar_frases(epilogo)
    if len(frases) < 2:
        frases.append("A multidão guarda o nome do vencedor.")
    return " ".join(frases[:3])


def _filtrar_memorias_de_batalha(memoria: list[str]) -> list[str]:
    categorias_validas = {
        "CICATRIZ",
        "TRAUMA",
        "RIVALIDADE",
        "MEDO",
        "POSTURA",
    }
    resultado = []
    vistos = set()
    for topico in memoria:
        categoria, separador, detalhe = topico.partition(":")
        categoria = categoria.strip().upper()
        palavras = detalhe.strip().split()
        if not separador or categoria not in categorias_validas or not palavras:
            continue
        topico_normalizado = f"{categoria}: {' '.join(palavras[:11])}"
        if re.search(r"[+-]\s*\d+|\b\d+\s*(?:de\s*)?(?:b[oô]nus|dano|mana|hp)\b", topico_normalizado, re.IGNORECASE):
            continue
        chave = topico_normalizado.casefold()
        if chave not in vistos:
            vistos.add(chave)
            resultado.append(topico_normalizado)
    return resultado[:4]


def narrar_abertura_duelo(
    arena: Arena, l1: LutadorCombate, l2: LutadorCombate
) -> tuple[str, Optional[str]]:
    prompt = f"""Escreve um prólogo atmosférico de exatamente 4 frases em Português.
Usa a lenda antiga e sombria da arena para situar por que estes dois lutadores se enfrentam ali.
Integra suas histórias, personalidades e cicatrizes/tópicos da memória evolutiva, sem contradizer as fichas.
Tom de RPG de mesa, fantasia medieval séria. Usa os nomes e terceira pessoa. Responde somente:
PROLOGO: quatro frases do prólogo

ARENA: {arena['nome']} — {arena['descricao']}
Lenda: {arena['lore']}
Elementos presentes: {', '.join(arena['elementos'])}
LUTADOR 1: {l1.ficha.nome} ({l1.ficha.atributos_base.classe})
HISTÓRIA: {l1.ficha.historia or 'Não registrada.'}
PERSONALIDADE: {l1.ficha.personalidade or 'Não definida.'}
MEMÓRIA/CICATRIZES: {', '.join(l1.ficha.memoria_evolutiva) or 'Nenhuma registrada.'}
LUTADOR 2: {l2.ficha.nome} ({l2.ficha.atributos_base.classe})
HISTÓRIA: {l2.ficha.historia or 'Não registrada.'}
PERSONALIDADE: {l2.ficha.personalidade or 'Não definida.'}
MEMÓRIA/CICATRIZES: {', '.join(l2.ficha.memoria_evolutiva) or 'Nenhuma registrada.'}"""
    texto, erro = chamar_modelo_texto(
        [{"role": "user", "content": prompt}],
        temperatura=0.6,
        max_tokens=220,
    )
    if erro:
        historia_l1 = re.sub(r"[.!?]+", "", l1.ficha.historia).strip()
        memoria_l2 = re.sub(
            r"[.!?]+",
            "",
            l2.ficha.memoria_evolutiva[-1]
            if l2.ficha.memoria_evolutiva
            else "marcas de batalhas passadas",
        ).strip()
        prologo_fallback = (
            f"{arena['lore']} "
            f"{l1.ficha.nome} chega a {arena['nome']} movido por "
            f"{historia_l1 or 'um passado que ainda não foi registrado'}. "
            f"{l2.ficha.nome} cruza seu caminho trazendo {memoria_l2}, "
            "e os destinos dos rivais colidem."
        )
        frases_fallback = _separar_frases(prologo_fallback)
        while len(frases_fallback) < 4:
            frases_fallback.append("A arena aguarda o primeiro choque entre os rivais.")
        return " ".join(frases_fallback[:4]), erro

    prologo = extrair_campo(texto, "PROLOGO")
    if not prologo:
        prologo = texto.strip()
    frases = _separar_frases(re.sub(r"\[([^\]]+)\]", r"\1", prologo))
    while len(frases) < 4:
        frases.append("A arena aguarda o primeiro choque entre os rivais.")
    return " ".join(frases[:4]), None


def _narracao_fallback(
    arena: Arena,
    atacante: LutadorCombate,
    defensor: LutadorCombate,
    acao: str,
    resultado_choque: ResultadoChoque,
) -> str:
    categoria = resultado_choque.categoria
    if categoria == "SEM CONFRONTO":
        primeira = (
            f"{atacante.ficha.nome} concentra a força e observa a arena."
            if "concentr" in acao.casefold()
            else f"{atacante.ficha.nome} assume uma postura defensiva."
        )
        segunda = f"{defensor.ficha.nome} mantém distância, atento ao próximo movimento."
        terceira = "Nenhum golpe é desferido neste turno."
    else:
        primeira = f"{atacante.ficha.nome} executa {acao} com determinação."
        if categoria == "ESQUIVA TOTAL":
            segunda = f"{defensor.ficha.nome} esquiva do ataque sem ser atingido."
            terceira = "O golpe corta o vazio e não causa dano."
        elif categoria == "BLOQUEIO PARCIAL":
            segunda = f"{defensor.ficha.nome} apara parte do golpe."
            terceira = "A defesa reduz o impacto, mas não o anula."
        elif categoria == "CONTRA-ATAQUE":
            segunda = f"{defensor.ficha.nome} contra-ataca e evita o golpe inicial."
            terceira = f"{atacante.ficha.nome} sente o revés do contra-ataque."
        elif categoria == "FALHA CRÍTICA":
            segunda = f"{defensor.ficha.nome} resiste enquanto a execução perde força."
            terceira = "O ataque falha e causa apenas dano mínimo."
        elif categoria == "RASPÃO":
            segunda = f"{defensor.ficha.nome} tenta aparar o golpe."
            terceira = "O ataque apenas o atinge de raspão."
        else:
            segunda = f"{defensor.ficha.nome} reage, mas não consegue deter o ataque."
            terceira = (
                "O golpe acerta em cheio."
                if categoria == "ACERTO CRÍTICO"
                else "O impacto interrompe o movimento do defensor."
            )
    elemento = arena["elementos"][0] if arena["elementos"] else arena["nome"]
    quarta = f"Entre {elemento}, o som do confronto ecoa pela arena."
    return " ".join((primeira, segunda, terceira, quarta))


def consultar_juiz(
    arena: Arena,
    ultima_cena: str,
    atacante: LutadorCombate,
    defensor: LutadorCombate,
    acao: str,
    reacao: ReacaoDefensor,
    resultado_choque: ResultadoChoque,
) -> VereditoJuiz:
    tecnica_memoria = _encontrar_tecnica_memoria(atacante, acao)
    acao_defensiva = acao.strip().casefold() == "def"
    recurso_reacao = f" usando {reacao.recurso}" if reacao.recurso else ""
    prompt_turno = (
        f"ARENA: {arena['nome']} — {arena['descricao']}\n"
        f"Lenda: {arena['lore']}\n"
        f"Elementos interagíveis: {', '.join(arena['elementos'])}\n"
        f"EFEITO DA ARENA: {arena['efeito']}\n"
        f"AÇÃO DO ATACANTE: {acao}\n"
        f"REAÇÃO DO DEFENSOR: {reacao.tipo}{recurso_reacao}\n"
        f"DESFECHO REAL: {resultado_choque.categoria}\n"
        f"CENA ANTERIOR: {ultima_cena}\n"
        "\n"
        "Continua a ação exatamente da posição física, ferimentos visíveis e ritmo deixados na cena anterior.\n"
        "PERSONALIDADE E HISTÓRIA resumida já constam nas fichas abaixo; use-as na narração.\n"
        f"{_formatar_lutador_prompt('ATACANTE', atacante)}\n\n"
        f"{_formatar_lutador_prompt('DEFENSOR', defensor)}\n\n"
        f"DESFECHO: segue o resultado já fechado; não determines outro."
    )

    texto, erro = chamar_modelo_texto(
        [
            {"role": "system", "content": SYSTEM_PROMPT_JUIZ},
            {"role": "user", "content": prompt_turno},
        ],
        temperatura=0.6,
        max_tokens=420,
        repeat_penalty=1.15,
    )

    if erro:
        narracao = _narracao_fallback(
            arena, atacante, defensor, acao, resultado_choque
        )
        return VereditoJuiz(
            dano=(
                0
                if resultado_choque.categoria == "SEM CONFRONTO"
                else random.randint(12, 18)
            ),
            tecnica_memoria=tecnica_memoria is not None,
            status_proprio="Protegido" if acao_defensiva else None,
            narracao=narracao,
            resumo=f"{atacante.ficha.nome} usou '{acao}'.",
        )

    valida_str = extrair_campo(texto, r"V[AÁ]LIDA", "SIM").lower()
    valida_modelo = not any(p in valida_str for p in ["nao", "não", "false", "inval"])

    motivo = limpar_nulo(extrair_campo(texto, "MOTIVO", "")) or "Ação incompatível com a ficha ou inventário."
    valida = (
        valida_modelo
        or tecnica_memoria is not None
        or resultado_choque.categoria == "SEM CONFRONTO"
    )
    if tecnica_memoria is not None and not valida_modelo:
        motivo = "Técnica aprendida na memória evolutiva."
    dano_padrao = (
        0
        if resultado_choque.categoria == "SEM CONFRONTO"
        else random.randint(12, 18)
    )
    dano = max(0, min(28, extrair_inteiro(texto, "DANO", dano_padrao)))
    if resultado_choque.categoria == "SEM CONFRONTO":
        dano = 0
    mana = max(0, min(40, extrair_inteiro(texto, "MANA", 0)))
    if mana > 0:
        mana = max(15, min(25, mana))
    cura = max(0, min(30, extrair_inteiro(texto, "CURA", 0)))
    item = limpar_nulo(extrair_campo(texto, "ITEM", ""))
    st_inimigo = limpar_nulo(extrair_campo(texto, "STATUS_INIMIGO", ""))
    st_proprio = limpar_nulo(extrair_campo(texto, "STATUS_PROPRIO", ""))
    if resultado_choque.categoria == "SEM CONFRONTO":
        mana = 0
        cura = 0
        item = None
        st_inimigo = None
        if acao_defensiva:
            st_proprio = "Protegido"

    match_narr = re.search(r"NARRA[CÇ][AÃ]O\s*:\s*(.+)$", texto, re.IGNORECASE | re.DOTALL)
    if match_narr:
        narracao = " ".join(match_narr.group(1).strip().strip('"\'').split())
    else:
        linhas_limpas = [l.strip() for l in texto.splitlines() if ":" not in l[:18] and l.strip()]
        narracao = " ".join(linhas_limpas) if linhas_limpas else f"{atacante.ficha.nome} executa '{acao}' contra {defensor.ficha.nome}!"
    narracao = re.sub(r"\[([^\]]+)\]", r"\1", narracao)
    narracao = _ajustar_narracao_cinematografica(narracao)

    return VereditoJuiz(
        valida=valida,
        motivo_bloqueio=motivo,
        custo_mana=mana,
        dano=dano,
        tecnica_memoria=tecnica_memoria is not None,
        cura=cura,
        item_usado=item,
        status_inimigo=None
        if resultado_choque.categoria in {"ESQUIVA TOTAL", "CONTRA-ATAQUE"}
        else st_inimigo,
        status_proprio=st_proprio,
        narracao=narracao,
        resumo=f"{atacante.ficha.nome} usou '{acao}'.",
    )


def executar_cronista_pos_luta(
    lutador: LutadorCombate,
    venceu: bool,
    nome_oponente: str,
    resumo_batalha: list[str],
) -> tuple[Optional[str], bool, str, Optional[str]]:
    ficha = lutador.ficha
    desfecho = f"VENCEU contra {nome_oponente}" if venceu else f"PERDEU para {nome_oponente}"
    eventos = " | ".join(resumo_batalha[-6:])

    prompt = f"""Atualiza a ficha após a batalha em Português.
Lutador: {ficha.nome} ({ficha.atributos_base.classe}) — {desfecho}.
Memória antiga: {ficha.memoria_evolutiva}
Eventos da luta: {eventos}
História do lutador: {ficha.historia or 'Não registrada.'}
Personalidade: {ficha.personalidade or 'Não definida.'}

Memória evolutiva: registra APENAS cicatrizes físicas, traumas, rivalidades, medos ou mudanças de postura/comportamento decorrentes das batalhas.
É proibido criar poderes, técnicas, magias, habilidades ou bônus numéricos. Descarte esses tópicos se estiverem na memória antiga.
Funde e condensa a memória antiga com os acontecimentos desta luta; preserve somente detalhes relevantes e não banais.
Gera no máximo 4 tópicos curtos, com até 12 palavras cada. Cada tópico deve começar por CICATRIZ:, TRAUMA:, RIVALIDADE:, MEDO: ou POSTURA:.
Se não houver nada relevante, usa NENHUM nos campos MEM. Inclui 1 item saqueado se venceu (ou NENHUM se perdeu).
Escreve EPILOGO em 2 a 3 frases dramáticas sobre o golpe final e a saída do vencedor da arena; mantém coerência com os eventos e coloca as frases numa única linha.
Responde EXATAMENTE neste formato de linhas:
MEM1: Primeiro tópico curto
MEM2: Segundo tópico curto
MEM3: NENHUM
MEM4: NENHUM
SAQUE: Nome do item conquistado ou NENHUM
EPILOGO: Duas ou três frases sobre o desfecho"""

    texto, erro = chamar_modelo_texto(
        [{"role": "user", "content": prompt}],
        temperatura=0.6,
        max_tokens=300,
    )

    novas_memorias = []
    for i in range(1, 5):
        item_mem = limpar_nulo(extrair_campo(texto, f"MEM{i}", ""))
        if item_mem:
            novas_memorias.append(item_mem)

    memoria_atualizada = _filtrar_memorias_de_batalha(novas_memorias)
    ficha.memoria_evolutiva = memoria_atualizada or _filtrar_memorias_de_batalha(
        ficha.memoria_evolutiva
    )

    item_ganho = limpar_nulo(extrair_campo(texto, "SAQUE", "")) if venceu else None
    inventario_cheio = False
    if item_ganho:
        if len(ficha.inventario) >= LIMITE_INVENTARIO:
            item_ganho = None
            inventario_cheio = True
        else:
            ficha.inventario.append(item_ganho)

    epilogo = limpar_nulo(extrair_campo(texto, "EPILOGO", "")) if venceu else None
    if venceu and not epilogo:
        epilogo = (
            f"Com o golpe final, {lutador.ficha.nome} encerra o duelo contra "
            f"{nome_oponente}. {lutador.ficha.nome} deixa a arena sob o peso "
            "de uma vitória conquistada diante de todos."
        )
    if venceu:
        epilogo = _ajustar_epilogo(epilogo or "")

    return item_ganho, inventario_cheio, epilogo or "", erro