import re
import random
from typing import Optional
import ollama
from modelos import MODELO_IA, LutadorCombate, VereditoJuiz

try:
    cliente_ollama = ollama.Client(timeout=90.0)
except Exception:
    cliente_ollama = ollama

SYSTEM_PROMPT_JUIZ = """És o Juiz de uma arena PvP de RPG. Lê a ficha do atacante e julga a ação declarada.

REGRAS RÍGIDAS:
1. VALIDA: Escreve SIM se a ação faz sentido com a classe, habilidades ou inventário do atacante. Escreve NAO apenas se o jogador tentar usar um item que NÃO está no inventário dele, soltar magia sem ter habilidade/classe para isso, ou declarar morte instantânea ("mato ele com um golpe").
2. DANO: 0 se for defesa/esquiva/cura; 10 a 15 para ataque básico; 16 a 24 para habilidade especial ou item ofensivo.
3. MANA: 0 para ataque físico ou uso de item; 15 a 25 se usar uma habilidade especial.
4. ITEM: Se o jogador usou um item do inventário dele, escreve o nome exato do item. Caso contrário, escreve NENHUM.
5. STATUS_INIMIGO: Escreve Queimando, Envenenado, Atordoado, Cego ou NENHUM.
6. STATUS_PROPRIO: Escreve Protegido, Focado, Oculto ou NENHUM.
7. NARRACAO: Escreve exatamente 2 frases completas e empolgantes em Português descrevendo o golpe e o impacto, terminando com ponto final.

Responde EXATAMENTE neste formato:
VALIDA: SIM
MOTIVO: NENHUM
DANO: 15
MANA: 0
CURA: 0
ITEM: NENHUM
STATUS_INIMIGO: NENHUM
STATUS_PROPRIO: NENHUM
NARRACAO: Frase 1 da narração. Frase 2 concluindo o impacto."""


def chamar_modelo_texto(
    mensagens: list[dict], temperatura: float = 0.65, max_tokens: int = 320
) -> tuple[str, Optional[str]]:
    try:
        response = cliente_ollama.chat(
            model=MODELO_IA,
            messages=mensagens,
            keep_alive="15m",
            options={
                "temperature": temperatura,
                "num_ctx": 1536,
                "num_predict": max_tokens,
            },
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


def gerar_kit_inicial(nome: str, classe: str, foco: str) -> tuple[list[str], list[str], Optional[str]]:
    prompt = f"""Cria 3 habilidades de combate e 2 itens consumíveis em Português do Brasil para um personagem de RPG.

REGRAS IMPORTANTES:
- Nomes curtos, claros e diretos (2 ou 3 palavras no máximo).
- As habilidades devem combinar com a classe "{classe}" (exemplos: Corte Relâmpago, Bola de Fogo, Escudo de Pedra, Passo Sombrio).
- Os itens devem ser consumíveis simples de batalha (exemplos: Poção de Cura, Bomba de Fumaça, Elixir de Mana, Frasco de Veneno).

Personagem: {nome} | Classe: {classe} | Estilo: {foco}

Responde EXATAMENTE nestas 5 linhas (sem explicações extras):
HAB1: Nome da habilidade 1
HAB2: Nome da habilidade 2
HAB3: Nome da habilidade 3
ITEM1: Nome do item 1
ITEM2: Nome do item 2"""

    texto, erro = chamar_modelo_texto([{"role": "user", "content": prompt}], temperatura=0.6, max_tokens=140)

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

    return habs[:3], itens[:2], erro


def _formatar_lutador_prompt(titulo: str, l: LutadorCombate) -> str:
    ab = l.ficha.atributos_base
    status_str = ", ".join(l.status_ativos.keys()) if l.status_ativos else "Nenhum"
    itens_str = ", ".join(l.ficha.inventario) if l.ficha.inventario else "Vazio"
    mem_str = "; ".join(l.ficha.memoria_evolutiva) if l.ficha.memoria_evolutiva else "Nenhuma"
    return (
        f"[{titulo}] {l.ficha.nome} ({ab.classe}) | HP: {l.hp}/{ab.hp_max} | Mana: {l.mana}/{ab.mana_max}\n"
        f"- Atributos: Força {ab.forca}, Agilidade {ab.agilidade}, Arcano {ab.arcano}\n"
        f"- Habilidades: {', '.join(ab.habilidades_base)}\n"
        f"- Inventário: {itens_str}\n"
        f"- Status atuais: {status_str}\n"
        f"- Memória/Cicatrizes: {mem_str}"
    )


def consultar_juiz(
    arena: str,
    ultimo_evento: str,
    atacante: LutadorCombate,
    defensor: LutadorCombate,
    acao: str,
) -> VereditoJuiz:
    prompt_turno = (
        f"ARENA: {arena}\n"
        f"TURNO ANTERIOR: {ultimo_evento}\n\n"
        f"{_formatar_lutador_prompt('ATACANTE', atacante)}\n\n"
        f"{_formatar_lutador_prompt('DEFENSOR', defensor)}\n\n"
        f"AÇÃO DECLARADA POR {atacante.ficha.nome}: \"{acao}\""
    )

    texto, erro = chamar_modelo_texto(
        [
            {"role": "system", "content": SYSTEM_PROMPT_JUIZ},
            {"role": "user", "content": prompt_turno},
        ],
        temperatura=0.65,
        max_tokens=320,
    )

    if erro:
        return VereditoJuiz(
            dano=random.randint(12, 18),
            narracao=f"[yellow](Aviso IA: {erro})[/yellow] {atacante.ficha.nome} investe contra {defensor.ficha.nome} com '{acao}'!",
            resumo=f"{atacante.ficha.nome} atacou {defensor.ficha.nome}.",
        )

    valida_str = extrair_campo(texto, r"V[AÁ]LIDA", "SIM").lower()
    valida = not any(p in valida_str for p in ["nao", "não", "false", "inval"])

    motivo = limpar_nulo(extrair_campo(texto, "MOTIVO", "")) or "Ação incompatível com a ficha ou inventário."
    dano = max(0, min(28, extrair_inteiro(texto, "DANO", random.randint(12, 18))))
    mana = max(0, min(40, extrair_inteiro(texto, "MANA", 0)))
    cura = max(0, min(30, extrair_inteiro(texto, "CURA", 0)))
    item = limpar_nulo(extrair_campo(texto, "ITEM", ""))
    st_inimigo = limpar_nulo(extrair_campo(texto, "STATUS_INIMIGO", ""))
    st_proprio = limpar_nulo(extrair_campo(texto, "STATUS_PROPRIO", ""))

    match_narr = re.search(r"NARRA[CÇ][AÃ]O\s*:\s*(.+)$", texto, re.IGNORECASE | re.DOTALL)
    if match_narr:
        narracao = " ".join(match_narr.group(1).strip().strip('"\'').split())
    else:
        linhas_limpas = [l.strip() for l in texto.splitlines() if ":" not in l[:18] and l.strip()]
        narracao = " ".join(linhas_limpas) if linhas_limpas else f"{atacante.ficha.nome} executa '{acao}' contra {defensor.ficha.nome}!"

    return VereditoJuiz(
        valida=valida,
        motivo_bloqueio=motivo,
        custo_mana=mana,
        dano=dano,
        cura=cura,
        item_usado=item,
        status_inimigo=st_inimigo,
        status_proprio=st_proprio,
        narracao=narracao,
        resumo=f"{atacante.ficha.nome} usou '{acao}'.",
    )


def executar_cronista_pos_luta(
    lutador: LutadorCombate,
    venceu: bool,
    nome_oponente: str,
    resumo_batalha: list[str],
) -> Optional[str]:
    ficha = lutador.ficha
    desfecho = f"VENCEU contra {nome_oponente}" if venceu else f"PERDEU para {nome_oponente}"
    eventos = " | ".join(resumo_batalha[-6:])

    prompt = f"""Atualiza a ficha após a batalha em Português.
Lutador: {ficha.nome} ({ficha.atributos_base.classe}) — {desfecho}.
Memória antiga: {ficha.memoria_evolutiva}
Eventos da luta: {eventos}

Sintetiza no máximo 5 tópicos curtos (cicatrizes, traumas ou golpes aprendidos) e 1 item saqueado se venceu (ou NENHUM se perdeu).
Responde EXATAMENTE neste formato de linhas:
MEM1: Primeiro tópico curto
MEM2: Segundo tópico curto
MEM3: NENHUM
MEM4: NENHUM
MEM5: NENHUM
SAQUE: Nome do item conquistado ou NENHUM"""

    texto, _ = chamar_modelo_texto([{"role": "user", "content": prompt}], temperatura=0.6, max_tokens=220)

    novas_memorias = []
    for i in range(1, 6):
        item_mem = limpar_nulo(extrair_campo(texto, f"MEM{i}", ""))
        if item_mem:
            novas_memorias.append(item_mem)

    if novas_memorias:
        ficha.memoria_evolutiva = novas_memorias[:5]
    else:
        registro = f"{'Venceu' if venceu else 'Sobreviveu a'} duelo contra {nome_oponente}."
        ficha.memoria_evolutiva = (ficha.memoria_evolutiva + [registro])[-5:]

    item_ganho = limpar_nulo(extrair_campo(texto, "SAQUE", "")) if venceu else None
    if item_ganho:
        ficha.inventario.append(item_ganho)

    return item_ganho