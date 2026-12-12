import random
from typing import cast
from modelos import (
    Arena,
    LutadorCombate,
    ReacaoDefensor,
    ResultadoChoque,
    TipoReacao,
    VereditoJuiz,
)


def processar_inicio_turno(lutador: LutadorCombate, arena: Arena) -> list[str]:
    eventos = []
    para_remover = []

    for status, turnos in lutador.status_ativos.items():
        s = status.lower()
        if any(p in s for p in ["queim", "envenen", "sangr"]):
            dano_dot = 6
            if "queim" in s:
                dano_dot = max(
                    0, dano_dot + arena["modificador_dano_queimando"]
                )
            lutador.hp = max(0, lutador.hp - dano_dot)
            eventos.append(
                f"🔥 {lutador.ficha.nome} sofreu [bold red]-{dano_dot} HP[/bold red] por estar [bold]{status}[/bold]!"
            )

        if turnos - 1 <= 0:
            para_remover.append(status)
            eventos.append(f"✨ O efeito [bold]{status}[/bold] em {lutador.ficha.nome} dissipou-se.")
        else:
            lutador.status_ativos[status] = turnos - 1

    for s in para_remover:
        del lutador.status_ativos[s]

    return eventos


def calcular_modificador_dado(atacante: LutadorCombate) -> tuple[int, list[str]]:
    mod = 0
    notas = []
    for status in atacante.status_ativos:
        s = status.lower()
        if "focado" in s or "oculto" in s:
            mod += 3
            notas.append(f"+3 ({status})")
        elif "atordoado" in s or "cego" in s:
            mod -= 4
            notas.append(f"-4 ({status})")
    return mod, notas


def _buscar_nome_correspondente(nomes: list[str], consulta: str) -> str | None:
    procurado = consulta.strip().casefold()
    if not procurado:
        return None

    for nome in nomes:
        if nome.casefold() == procurado:
            return nome

    if len(procurado) < 3:
        return None
    correspondencias = [
        nome
        for nome in nomes
        if procurado in nome.casefold() or nome.casefold() in procurado
    ]
    return correspondencias[0] if len(correspondencias) == 1 else None


def preparar_reacao_defensor(
    defensor: LutadorCombate, tipo: str, recurso: str | None = None
) -> ReacaoDefensor:
    tipos_validos = {"ESQUIVAR", "BLOQUEAR", "CONTRA-ATACAR", "NENHUMA"}
    tipo_normalizado = tipo.strip().upper()
    if tipo_normalizado not in tipos_validos:
        raise ValueError(f"Tipo de reação inválido: {tipo}")
    tipo_reacao = cast(TipoReacao, tipo_normalizado)

    if tipo_reacao == "NENHUMA" or not recurso:
        return ReacaoDefensor(tipo=tipo_reacao)

    item = _buscar_nome_correspondente(defensor.ficha.inventario, recurso)
    if item:
        return ReacaoDefensor(
            tipo=tipo_reacao,
            recurso=item,
            bonus=3,
            item_consumido=item,
        )

    habilidades = list(defensor.ficha.atributos_base.habilidades_base)
    for memoria in defensor.ficha.memoria_evolutiva:
        prefixo, separador, nome = memoria.partition(":")
        if separador and prefixo.strip().casefold() in {"técnica", "golpe"}:
            habilidades.append(nome.strip())

    habilidade = _buscar_nome_correspondente(habilidades, recurso)
    if habilidade:
        if defensor.mana < 15:
            return ReacaoDefensor(
                tipo=tipo_reacao,
                recurso=habilidade,
                aviso=f"Mana insuficiente para {habilidade}; reação sem bônus.",
            )
        return ReacaoDefensor(
            tipo=tipo_reacao,
            recurso=habilidade,
            bonus=3,
            custo_mana=15,
        )

    return ReacaoDefensor(
        tipo=tipo_reacao,
        recurso=recurso,
        aviso=f"{recurso} não está nas habilidades ou no inventário; reação sem bônus.",
    )


def resolver_choque_acao_reacao(
    atacante: LutadorCombate,
    defensor: LutadorCombate,
    arena: Arena,
    reacao: ReacaoDefensor,
    bonus_criativo: bool = False,
) -> ResultadoChoque:
    if reacao.tipo == "NENHUMA":
        return ResultadoChoque(
            reacao=reacao,
            dado_atacante=None,
            total_atacante=None,
            dado_defensor=None,
            total_defensor=None,
            categoria="SEM CONFRONTO",
            multiplicador_dano=0.0,
            multiplicador_contra=0.0,
            bonus_criativo=False,
        )

    dado_atacante = random.randint(1, 20)
    dado_defensor = random.randint(1, 20)
    modificador_atacante, _ = calcular_modificador_dado(atacante)
    modificador_defensor, _ = calcular_modificador_dado(defensor)
    atributos_atacante = atacante.ficha.atributos_base
    bonus_atacante = max(
        0,
        max(
            atributos_atacante.forca,
            atributos_atacante.agilidade,
            atributos_atacante.arcano,
        )
        - 4,
    )
    bonus_criativo = bool(bonus_criativo)
    total_atacante = (
        dado_atacante
        + bonus_atacante
        + modificador_atacante
        + (2 if bonus_criativo else 0)
    )

    atributos_defensor = defensor.ficha.atributos_base
    if reacao.tipo == "ESQUIVAR":
        bonus_atributo = max(0, atributos_defensor.agilidade - 4)
        bonus_arena = arena["modificador_esquiva"]
    else:
        bonus_atributo = max(0, atributos_defensor.forca - 4)
        bonus_arena = arena["modificador_bloqueio"]
    total_defensor = (
        dado_defensor
        + bonus_atributo
        + bonus_arena
        + modificador_defensor
        + reacao.bonus
    )

    venceu_reacao = total_defensor >= total_atacante
    if venceu_reacao and reacao.tipo == "ESQUIVAR":
        categoria = "ESQUIVA TOTAL"
        multiplicador_dano = 0.0
        multiplicador_contra = 0.0
    elif venceu_reacao and reacao.tipo == "BLOQUEAR":
        categoria = "BLOQUEIO PARCIAL"
        multiplicador_dano = 0.5
        multiplicador_contra = 0.0
    elif venceu_reacao and reacao.tipo == "CONTRA-ATACAR":
        categoria = "CONTRA-ATAQUE"
        multiplicador_dano = 0.0
        multiplicador_contra = 0.5
    else:
        if dado_atacante == 1:
            categoria = "FALHA CRÍTICA"
            multiplicador_dano = 0.2
        elif dado_atacante == 20:
            categoria = "ACERTO CRÍTICO"
            multiplicador_dano = 1.5
        elif reacao.tipo == "CONTRA-ATACAR":
            categoria = "ACERTO LIMPO"
            multiplicador_dano = 1.5
        elif total_atacante < 7:
            categoria = "RASPÃO"
            multiplicador_dano = 0.6
        else:
            categoria = "ACERTO LIMPO"
            multiplicador_dano = 1.0
        multiplicador_contra = 0.0

    return ResultadoChoque(
        reacao=reacao,
        dado_atacante=dado_atacante,
        total_atacante=total_atacante,
        dado_defensor=dado_defensor,
        total_defensor=total_defensor,
        categoria=categoria,
        multiplicador_dano=multiplicador_dano,
        multiplicador_contra=multiplicador_contra,
        bonus_criativo=bonus_criativo,
    )


def calcular_bonus_atributo(atacante: LutadorCombate, custo_mana: int) -> tuple[int, str]:
    ab = atacante.ficha.atributos_base
    if custo_mana > 0:
        bonus = max(0, ab.arcano - 4)
        return bonus, f"+{bonus} ARC" if bonus > 0 else ""

    if ab.forca >= ab.agilidade:
        bonus = max(0, ab.forca - 4)
        return bonus, f"+{bonus} FOR" if bonus > 0 else ""
    else:
        bonus = max(0, ab.agilidade - 4)
        return bonus, f"+{bonus} AGI" if bonus > 0 else ""


def aplicar_resolucao_turno(
    atacante: LutadorCombate,
    defensor: LutadorCombate,
    veredito: VereditoJuiz,
    item_consumido: str | None,
    st_inimigo: str | None,
    st_proprio: str | None,
    resultado_choque: ResultadoChoque,
    acao: str,
) -> tuple[int, str]:
    """Aplica o choque já definido, recursos, dano/cura e retorna dano e narração."""
    aviso_item = ""
    if item_consumido:
        item_real = _buscar_nome_correspondente(
            atacante.ficha.inventario, item_consumido
        )
        if item_real:
            atacante.ficha.inventario.remove(item_real)
            aviso_item = f" | 🎒 Usou: [bold yellow]{item_real}[/bold yellow]"

    aviso_item_reacao = ""
    custo_reacao = 0
    if veredito.dano > 0 and resultado_choque.reacao.tipo != "NENHUMA":
        if resultado_choque.reacao.custo_mana:
            custo_reacao = resultado_choque.reacao.custo_mana
            defensor.mana = max(0, defensor.mana - custo_reacao)
        if resultado_choque.reacao.item_consumido:
            item_reacao = _buscar_nome_correspondente(
                defensor.ficha.inventario,
                resultado_choque.reacao.item_consumido,
            )
            if item_reacao:
                defensor.ficha.inventario.remove(item_reacao)
                aviso_item_reacao = (
                    f" | 🎒 {defensor.ficha.nome} usou: "
                    f"[bold yellow]{item_reacao}[/bold yellow]"
                )

    custo_mana = (
        max(15, min(25, veredito.custo_mana)) if veredito.custo_mana > 0 else 0
    )
    atacante.mana = max(0, atacante.mana - custo_mana)
    categoria = resultado_choque.categoria
    dano_evitei = categoria in {
        "ESQUIVA TOTAL",
        "CONTRA-ATAQUE",
        "SEM CONFRONTO",
    }

    reducao_defesa = 1.0
    nota_defesa = ""
    if (
        any("proteg" in s.lower() for s in defensor.status_ativos)
        and veredito.dano > 0
        and not dano_evitei
    ):
        reducao_defesa = 0.65
        nota_defesa = " 🛡️ (Protegido)"

    bonus_attr, nota_attr = calcular_bonus_atributo(atacante, custo_mana)
    bonus_memoria = 3 if veredito.tecnica_memoria and veredito.dano > 0 else 0
    nota_memoria = "+3 Técnica aprendida" if bonus_memoria else ""
    dano_bruto = (
        veredito.dano + bonus_attr + bonus_memoria
        if veredito.dano > 0
        else 0
    )
    dano_final = (
        0
        if dano_evitei or veredito.dano <= 0
        else int(dano_bruto * resultado_choque.multiplicador_dano * reducao_defesa)
    )
    dano_contra = (
        int(veredito.dano * resultado_choque.multiplicador_contra)
        if resultado_choque.multiplicador_contra > 0
        else 0
    )
    total_atacante = resultado_choque.total_atacante or 0
    cura_final = int(veredito.cura * (1.2 if total_atacante >= 15 else 1.0))

    defensor.hp = max(0, defensor.hp - dano_final)
    atacante.hp = min(atacante.ficha.atributos_base.hp_max, atacante.hp + cura_final)
    atacante.hp = max(0, atacante.hp - dano_contra)

    dado_atacante = resultado_choque.dado_atacante
    if dado_atacante is None:
        if st_proprio:
            atacante.status_ativos[st_proprio] = 2
    elif dado_atacante > 3:
        if st_inimigo and not dano_evitei:
            defensor.status_ativos[st_inimigo] = 2
        if st_proprio:
            atacante.status_ativos[st_proprio] = 2

    mana_recuperada = (
        15
        if categoria == "SEM CONFRONTO" and acao.strip().casefold() == "def"
        else 5
    )
    atacante.mana = min(
        atacante.ficha.atributos_base.mana_max,
        atacante.mana + mana_recuperada,
    )

    if resultado_choque.dado_atacante is None:
        nota_dado = "Sem rolagem (ação defensiva/concentração)"
    else:
        nota_dado = (
            f"🎲 Ataque {resultado_choque.dado_atacante} "
            f"(total {resultado_choque.total_atacante}) vs. reação "
            f"{resultado_choque.dado_defensor} "
            f"(total {resultado_choque.total_defensor})"
        )
        if resultado_choque.bonus_criativo:
            nota_dado += " | +2 Criatividade/Arena"
    detalhes = (
        f"{nota_dado} | {categoria} | "
        f"Dano: [bold red]-{dano_final}[/bold red]"
    )
    if nota_attr and dano_final > 0:
        detalhes += f" ({nota_attr})"
    if nota_memoria and dano_final > 0:
        detalhes += f" ({nota_memoria})"
    detalhes += nota_defesa
    if dano_contra > 0:
        detalhes += f" | Contra-ataque: [bold red]-{dano_contra} HP[/bold red]"
    if cura_final > 0:
        detalhes += f" | Cura: [bold green]+{cura_final}[/bold green]"
    if custo_mana > 0:
        detalhes += f" | Mana: [bold blue]-{custo_mana}[/bold blue]"
    if custo_reacao > 0:
        detalhes += f" | Mana da reação: [bold blue]-{custo_reacao}[/bold blue]"
    if mana_recuperada > 0:
        detalhes += f" | Mana recuperada: [bold blue]+{mana_recuperada}[/bold blue]"
    detalhes += aviso_item
    detalhes += aviso_item_reacao
    if resultado_choque.reacao.aviso:
        detalhes += f" | [yellow]{resultado_choque.reacao.aviso}[/yellow]"

    narracao_completa = f"{veredito.narracao}\n\n[dim]{detalhes}[/dim]"
    return dano_final, narracao_completa