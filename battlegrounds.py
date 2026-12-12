import random
import re
import unicodedata
from rich.panel import Panel
from rich.prompt import Prompt

from modelos import ARENAS, Arena, LutadorCombate
from persistencia import salvar_ficha
from ia_mestre import (
    consultar_juiz,
    executar_cronista_pos_luta,
    limpar_nulo,
    narrar_abertura_duelo,
)
from combate import (
    aplicar_resolucao_turno,
    preparar_reacao_defensor,
    processar_inicio_turno,
    resolver_choque_acao_reacao,
)
from interface import (
    console,
    renderizar_abertura_duelo,
    renderizar_arena,
    selecionar_ou_criar_jogador,
    solicitar_reacao,
)


def _acao_sem_reacao(acao: str) -> bool:
    acao_normalizada = acao.strip().casefold()
    return acao_normalizada == "def" or "concentr" in acao_normalizada


def _tokens_normalizados(texto: str) -> list[str]:
    sem_acentos = unicodedata.normalize("NFKD", texto)
    texto_ascii = sem_acentos.encode("ascii", "ignore").decode("ascii").lower()
    return re.findall(r"[a-z0-9]+", texto_ascii)


def _formas_palavra(palavra: str) -> set[str]:
    formas = {palavra}
    if palavra.endswith("s") and len(palavra) > 4:
        formas.add(palavra[:-1])
    if palavra.endswith("es") and len(palavra) > 5:
        formas.add(palavra[:-2])
    return formas


def _bonus_criativo_para_acao(acao_bruta: str, arena: Arena) -> bool:
    acao_normalizada = acao_bruta.strip().casefold()
    if re.fullmatch(r"(?:[1-3]|i[1-4])", acao_normalizada):
        return False
    palavras_acao = _tokens_normalizados(acao_bruta)
    if len(palavras_acao) >= 4:
        return True

    palavras_comuns = {
        "com", "das", "dos", "de", "do", "da", "e", "em", "na", "nas",
        "no", "nos", "o", "os", "a", "as", "por", "para", "sobre", "um",
        "uma", "que", "se", "ao",
    }
    palavras_arena = {
        palavra
        for campo in (arena["nome"], arena["descricao"])
        for palavra in _tokens_normalizados(campo)
        if palavra not in palavras_comuns and len(palavra) > 3
    }
    formas_acao = {
        forma
        for palavra in palavras_acao
        for forma in _formas_palavra(palavra)
    }
    formas_arena = {
        forma
        for palavra in palavras_arena
        for forma in _formas_palavra(palavra)
    }
    return bool(formas_acao & formas_arena)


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

    iniciativa1 = random.randint(1, 20) + l1.ficha.atributos_base.agilidade
    iniciativa2 = random.randint(1, 20) + l2.ficha.atributos_base.agilidade
    if iniciativa2 > iniciativa1:
        lutadores.reverse()
        primeiro = l2
    else:
        primeiro = l1
    iniciativa_texto = (
        f"Iniciativa: {l1.ficha.nome} {iniciativa1} "
        f"vs. {l2.ficha.nome} {iniciativa2}. "
        f"{primeiro.ficha.nome} age primeiro."
    )
    with console.status("[bold green]O Mestre prepara a abertura do duelo...[/bold green]", spinner="dots"):
        prologo, erro_prologo = narrar_abertura_duelo(arena, l1, l2)
    renderizar_abertura_duelo(arena, prologo, iniciativa_texto)
    if erro_prologo:
        console.print(f"[yellow]Aviso: o prólogo usou texto de contingência ({erro_prologo}).[/yellow]")
    ultima_cena = prologo

    while l1.hp > 0 and l2.hp > 0:
        indice_atual = (turno - 1) % 2
        atacante = lutadores[indice_atual]
        defensor = lutadores[1 - indice_atual]

        eventos_status = processar_inicio_turno(atacante, arena)
        if atacante.hp <= 0:
            narracao_tela += "\n\n" + "\n".join(eventos_status)
            historico_batalha.append(f"{atacante.ficha.nome} caiu devido aos ferimentos contínuos.")
            break

        exibicao_atual = narracao_tela
        if eventos_status:
            bloco_status = "\n".join(eventos_status)
            exibicao_atual = f"{narracao_tela}\n\n{bloco_status}".strip()

        renderizar_arena(turno, arena, l1, l2, exibicao_atual)

        cor = "cyan" if atacante is l1 else "magenta"
        acao_bruta = Prompt.ask(
            f"\n[bold {cor}]Turno de {atacante.ficha.nome}[/bold {cor}] — "
            "Descreva sua ação livremente (ou use 'def'/'sair')"
        )

        if acao_bruta.strip().lower() in {"sair", "exit", "quit"}:
            console.print("[yellow]Partida encerrada sem salvar evolução.[/yellow]")
            batalha_abortada = True
            break

        bonus_criativo = (
            not _acao_sem_reacao(acao_bruta)
            and _bonus_criativo_para_acao(acao_bruta, arena)
        )
        acao = acao_bruta
        if _acao_sem_reacao(acao):
            reacao = preparar_reacao_defensor(defensor, "NENHUMA")
        else:
            tipo_reacao, recurso_reacao = solicitar_reacao(defensor)
            reacao = preparar_reacao_defensor(
                defensor, tipo_reacao, recurso_reacao
            )
        resultado_choque = resolver_choque_acao_reacao(
            atacante,
            defensor,
            arena,
            reacao,
            bonus_criativo=bonus_criativo,
        )

        with console.status("[bold green]O Juiz está avaliando e narrando a jogada...[/bold green]", spinner="dots"):
            veredito = consultar_juiz(
                arena,
                ultima_cena,
                atacante,
                defensor,
                acao,
                reacao,
                resultado_choque,
            )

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
            resultado_choque=resultado_choque,
            acao=acao,
        )
        ultima_cena = veredito.narracao
        historico_batalha.append(f"T{turno}: {veredito.resumo} (Dano final: {dano_final})")
        turno += 1

    if not batalha_abortada:
        vencedor = l1 if l1.hp > 0 else l2
        perdedor = l2 if l1.hp > 0 else l1

        vencedor.ficha.vitorias += 1
        perdedor.ficha.derrotas += 1

        renderizar_arena(turno, arena, l1, l2, narracao_tela)

        with console.status("[bold yellow]O Cronista está registrando cicatrizes e aprendizados...[/bold yellow]", spinner="dots"):
            saque_vencedor, inventario_cheio, epilogo_vencedor, erro_cronista_vencedor = executar_cronista_pos_luta(
                vencedor, True, perdedor.ficha.nome, historico_batalha
            )
            _, _, _, erro_cronista_perdedor = executar_cronista_pos_luta(
                perdedor, False, vencedor.ficha.nome, historico_batalha
            )

        arq_venc = salvar_ficha(vencedor.ficha)
        arq_perd = salvar_ficha(perdedor.ficha)

        mem_venc_str = "\n".join(f"  • {m}" for m in vencedor.ficha.memoria_evolutiva)
        mem_perd_str = "\n".join(f"  • {m}" for m in perdedor.ficha.memoria_evolutiva)
        if inventario_cheio:
            linha_saque = "\n📦 [bold yellow]Inventário cheio: o saque não foi recebido.[/bold yellow]"
        else:
            linha_saque = f"\n🎁 [bold green]Item Saqueado:[/bold green] {saque_vencedor}" if saque_vencedor else ""
        aviso_cronista = ""
        if erro_cronista_vencedor or erro_cronista_perdedor:
            aviso_cronista = (
                "\n[yellow]Aviso: parte da crônica foi criada sem resposta do modelo. "
                f"Vencedor: {erro_cronista_vencedor or 'OK'}; "
                f"oponente: {erro_cronista_perdedor or 'OK'}.[/yellow]"
            )

        console.print(
            Panel(
                f"[bold yellow]🏆 VITÓRIA DE {vencedor.ficha.nome.upper()}! 🏆[/bold yellow]{linha_saque}\n\n"
                f"[bold gold1]Epílogo:[/bold gold1]\n{epilogo_vencedor}{aviso_cronista}\n\n"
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