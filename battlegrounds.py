import random
from rich.panel import Panel
from rich.prompt import Prompt

from modelos import ARENAS, LutadorCombate
from persistencia import salvar_ficha
from ia_mestre import consultar_juiz, executar_cronista_pos_luta, limpar_nulo
from combate import processar_inicio_turno, aplicar_resolucao_turno
from interface import console, renderizar_arena, selecionar_ou_criar_jogador


def iniciar_jogo():
    ficha1 = selecionar_ou_criar_jogador(1)
    ficha2 = selecionar_ou_criar_jogador(2, escolhido_p1=ficha1.nome)

    l1 = LutadorCombate(ficha=ficha1, hp=ficha1.atributos_base.hp_max, mana=ficha1.atributos_base.mana_max)
    l2 = LutadorCombate(ficha=ficha2, hp=ficha2.atributos_base.hp_max, mana=ficha2.atributos_base.mana_max)

    arena = random.choice(ARENAS)
    lutadores = [l1, l2]
    turno = 1
    historico_batalha: list[str] = []
    narracao_tela = ""
    batalha_abortada = False

    while l1.hp > 0 and l2.hp > 0:
        indice_atual = (turno - 1) % 2
        atacante = lutadores[indice_atual]
        defensor = lutadores[1 - indice_atual]

        eventos_status = processar_inicio_turno(atacante)
        if atacante.hp <= 0:
            narracao_tela += "\n\n" + "\n".join(eventos_status)
            historico_batalha.append(f"{atacante.ficha.nome} caiu devido aos ferimentos contínuos.")
            break

        exibicao_atual = narracao_tela
        if eventos_status:
            bloco_status = "\n".join(eventos_status)
            exibicao_atual = f"{narracao_tela}\n\n{bloco_status}".strip()

        renderizar_arena(turno, arena, l1, l2, exibicao_atual)

        cor = "cyan" if indice_atual == 0 else "magenta"
        acao = Prompt.ask(
            f"\n[bold {cor}]Turno de {atacante.ficha.nome}[/bold {cor}] — O que você faz? (ou 'sair')"
        )

        if acao.strip().lower() in {"sair", "exit", "quit"}:
            console.print("[yellow]Partida encerrada sem salvar evolução.[/yellow]")
            batalha_abortada = True
            break

        ultimo_evento = historico_batalha[-1] if historico_batalha else "Início do combate."

        with console.status("[bold green]O Juiz está avaliando e narrando a jogada...[/bold green]", spinner="dots"):
            veredito = consultar_juiz(arena, ultimo_evento, atacante, defensor, acao)

        if not veredito.valida:
            narracao_tela = (
                f"[bold red]❌ AÇÃO BLOQUEADA PELO JUIZ:[/bold red] {veredito.motivo_bloqueio}\n"
                f"[italic]{atacante.ficha.nome} hesitou e perdeu a brecha![/italic]"
            )
            historico_batalha.append(f"{atacante.ficha.nome} tentou '{acao}', mas falhou ({veredito.motivo_bloqueio}).")
            turno += 1
            continue

        if atacante.mana < veredito.custo_mana:
            narracao_tela = (
                f"[bold red]💧 MANA INSUFICIENTE![/bold red] {atacante.ficha.nome} precisava de {veredito.custo_mana} de mana!"
            )
            historico_batalha.append(f"{atacante.ficha.nome} ficou sem mana ao tentar '{acao}'.")
            turno += 1
            continue

        dano_final, narracao_tela = aplicar_resolucao_turno(
            atacante=atacante,
            defensor=defensor,
            veredito=veredito,
            item_consumido=limpar_nulo(veredito.item_usado),
            st_inimigo=limpar_nulo(veredito.status_inimigo),
            st_proprio=limpar_nulo(veredito.status_proprio),
        )
        historico_batalha.append(f"T{turno}: {veredito.resumo} (Dano final: {dano_final})")
        turno += 1

    if not batalha_abortada:
        vencedor = l1 if l1.hp > 0 else l2
        perdedor = l2 if l1.hp > 0 else l1

        vencedor.ficha.vitorias += 1
        perdedor.ficha.derrotas += 1

        renderizar_arena(turno, arena, l1, l2, narracao_tela)

        with console.status("[bold yellow]O Cronista está registrando cicatrizes e aprendizados...[/bold yellow]", spinner="dots"):
            saque_vencedor = executar_cronista_pos_luta(
                vencedor, True, perdedor.ficha.nome, historico_batalha
            )
            executar_cronista_pos_luta(
                perdedor, False, vencedor.ficha.nome, historico_batalha
            )

        arq_venc = salvar_ficha(vencedor.ficha)
        arq_perd = salvar_ficha(perdedor.ficha)

        mem_venc_str = "\n".join(f"  • {m}" for m in vencedor.ficha.memoria_evolutiva)
        mem_perd_str = "\n".join(f"  • {m}" for m in perdedor.ficha.memoria_evolutiva)
        linha_saque = f"\n🎁 [bold green]Item Saqueado:[/bold green] {saque_vencedor}" if saque_vencedor else ""

        console.print(
            Panel(
                f"[bold yellow]🏆 VITÓRIA DE {vencedor.ficha.nome.upper()}! 🏆[/bold yellow]{linha_saque}\n\n"
                f"[bold cyan]{vencedor.ficha.nome}[/bold cyan] ({vencedor.ficha.vitorias}V - {vencedor.ficha.derrotas}D) — [dim]{arq_venc}[/dim]\n"
                f"[bold]Memória Evolutiva Atualizada:[/bold]\n{mem_venc_str}\n\n"
                f"[bold magenta]{perdedor.ficha.nome}[/bold magenta] ({perdedor.ficha.vitorias}V - {perdedor.ficha.derrotas}D) — [dim]{arq_perd}[/dim]\n"
                f"[bold]Memória Evolutiva Atualizada:[/bold]\n{mem_perd_str}",
                title="[bold gold1]Crônica Pós-Luta (Fichas Salvas)[/bold gold1]",
                border_style="green",
            )
        )


if __name__ == "__main__":
    while True:
        iniciar_jogo()
        if Prompt.ask("\nJogar outra partida?", choices=["s", "n"], default="s") == "n":
            break