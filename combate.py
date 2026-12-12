import random
from modelos import LutadorCombate, VereditoJuiz


def processar_inicio_turno(lutador: LutadorCombate) -> list[str]:
    eventos = []
    para_remover = []

    for status, turnos in lutador.status_ativos.items():
        s = status.lower()
        if any(p in s for p in ["queim", "envenen", "sangr"]):
            dano_dot = 6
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
) -> tuple[int, str]:
    """Aplica consumo de recursos, rola d20, calcula dano/cura e retorna (dano_final, narracao_formatada)."""
    aviso_item = ""
    if item_consumido:
        for item_real in list(atacante.ficha.inventario):
            if item_consumido.lower() in item_real.lower() or item_real.lower() in item_consumido.lower():
                atacante.ficha.inventario.remove(item_real)
                aviso_item = f" | 🎒 Usou: [bold yellow]{item_real}[/bold yellow]"
                break

    atacante.mana = max(0, atacante.mana - veredito.custo_mana)
    dado_puro = random.randint(1, 20)
    mod_status, notas_mod = calcular_modificador_dado(atacante)
    dado_total = max(1, min(20, dado_puro + mod_status))

    multiplicador = 1.0
    texto_mod = f" ({', '.join(notas_mod)})" if notas_mod else ""
    nota_dado = f"🎲 d20: [bold]{dado_puro}[/bold]{texto_mod}"

    if dado_puro == 1:
        multiplicador = 0.2
        nota_dado += " [bold red](FALHA CRÍTICA!)[/bold red]"
    elif dado_puro == 20:
        multiplicador = 1.5
        nota_dado += " [bold yellow](CRÍTICO!)[/bold yellow]"
    elif dado_total < 7:
        multiplicador = 0.6
        nota_dado += " (Raspão)"

    reducao_defesa = 1.0
    nota_defesa = ""
    if any("proteg" in s.lower() for s in defensor.status_ativos) and veredito.dano > 0:
        reducao_defesa = 0.65
        nota_defesa = " 🛡️ (Bloqueio parcial)"

    bonus_attr, nota_attr = calcular_bonus_atributo(atacante, veredito.custo_mana)
    dano_bruto = (veredito.dano + bonus_attr) if veredito.dano > 0 else 0
    dano_final = int(dano_bruto * multiplicador * reducao_defesa)
    cura_final = int(veredito.cura * (1.2 if dado_total >= 15 else 1.0))

    defensor.hp = max(0, defensor.hp - dano_final)
    atacante.hp = min(atacante.ficha.atributos_base.hp_max, atacante.hp + cura_final)

    if dado_puro > 3:
        if st_inimigo:
            defensor.status_ativos[st_inimigo] = 2
        if st_proprio:
            atacante.status_ativos[st_proprio] = 2

    atacante.mana = min(atacante.ficha.atributos_base.mana_max, atacante.mana + 5)

    detalhes = f"{nota_dado} | Dano: [bold red]-{dano_final}[/bold red]"
    if nota_attr and dano_final > 0:
        detalhes += f" ({nota_attr})"
    detalhes += nota_defesa
    if cura_final > 0:
        detalhes += f" | Cura: [bold green]+{cura_final}[/bold green]"
    if veredito.custo_mana > 0:
        detalhes += f" | Mana: [bold blue]-{veredito.custo_mana}[/bold blue]"
    detalhes += aviso_item

    narracao_completa = f"{veredito.narracao}\n\n[dim]{detalhes}[/dim]"
    return dano_final, narracao_completa