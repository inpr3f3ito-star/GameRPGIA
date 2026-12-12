import random
from textwrap import shorten
from typing import Optional
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.prompt import Prompt
from rich import box

from modelos import Arena, AtributosBase, FichaEvolutiva, LIMITE_INVENTARIO, LutadorCombate
from persistencia import salvar_ficha, carregar_todas_fichas
from ia_mestre import gerar_kit_inicial

console = Console()


def criar_barra(atual: int, maximo: int, cor: str) -> str:
    proporcao = max(0.0, min(1.0, atual / maximo))
    cheios = int(proporcao * 15)
    vazios = 15 - cheios
    return f"[{cor}]{'█' * cheios}{'░' * vazios}[/{cor}] {atual}/{maximo}"


def formatar_status(status_dict: dict[str, int]) -> str:
    if not status_dict:
        return "Normal"
    return ", ".join(f"{k} ({v}t)" for k, v in status_dict.items())


def solicitar_reacao(defensor: LutadorCombate) -> tuple[str, str | None]:
    console.print(
        Panel(
            "[cyan]1.[/cyan] Esquivar — AGI e bônus da arena; sucesso evita 100% do dano\n"
            "[yellow]2.[/yellow] Bloquear — FOR e bônus da arena; sucesso reduz o dano\n"
            "[red]3.[/red] Contra-atacar — sucesso evita o golpe e devolve dano; falha aumenta o dano recebido\n"
            "Opcional: habilidade própria (+3, custa 15 Mana) ou item do inventário "
            "(+3, será consumido se válido).",
            title=f"Reação de {defensor.ficha.nome}",
            border_style="magenta",
        )
    )
    escolha = Prompt.ask(
        "Reação (1/2/3 ou nome de habilidade/item)", default="1"
    ).strip()
    tipos = {"1": "ESQUIVAR", "2": "BLOQUEAR", "3": "CONTRA-ATACAR"}
    if escolha in tipos:
        return tipos[escolha], None

    console.print(
        Panel(
            f"{defensor.ficha.nome} prepara [bold]{escolha}[/bold]. "
            "Escolha como usar esse recurso na reação.",
            title="Tipo de reação",
            border_style="magenta",
        )
    )
    tipo = Prompt.ask(
        "Reação", choices=["1", "2", "3"], default="1"
    )
    return tipos[tipo], escolha


def renderizar_abertura_duelo(arena: Arena, prologo: str, iniciativa: str) -> None:
    console.print(
        Panel(
            f"[italic]{arena['lore']}[/italic]\n\n"
            f"{prologo}\n\n[bold cyan]{iniciativa}[/bold cyan]",
            title="📖 Prólogo do Mestre",
            border_style="gold1",
        )
    )


def renderizar_arena(turno: int, arena: Arena, l1: LutadorCombate, l2: LutadorCombate, ultimo_evento: str):
    console.clear()
    console.print(
        Panel(
            f"[bold yellow]⚔️  RPG BATTLEGROUNDS - TURNO {turno} ⚔️[/bold yellow]\n"
            f"[italic white]Arena: {arena['nome']} — {arena['descricao']}[/italic white]\n"
            f"[bold yellow]Efeito: {arena['efeito']}[/bold yellow]",
            box=box.DOUBLE,
            expand=False,
        )
    )
    console.print(
        "[dim]Descreva livremente como executa o golpe, usando a arena a seu favor. "
        "Também pode informar uma habilidade ou item, ou usar 'def' para se proteger.[/dim]"
    )

    tabela = Table(box=box.ROUNDED, expand=True)
    tabela.add_column(f"[bold cyan]{l1.ficha.nome}[/bold cyan] ({l1.ficha.atributos_base.classe})", ratio=1)
    tabela.add_column(f"[bold magenta]{l2.ficha.nome}[/bold magenta] ({l2.ficha.atributos_base.classe})", ratio=1)

    colunas = []
    for l in (l1, l2):
        ab = l.ficha.atributos_base
        mem_txt = (
            "\n  ".join(f"• {m}" for m in l.ficha.memoria_evolutiva)
            if l.ficha.memoria_evolutiva
            else "Nenhuma"
        )
        info = (
            f"HP:   {criar_barra(l.hp, ab.hp_max, 'green' if l.hp > 35 else 'red')}\n"
            f"Mana: {criar_barra(l.mana, ab.mana_max, 'blue')}\n"
            f"[italic]{l.ficha.personalidade or 'Personalidade não definida'}[/italic]\n"
            f"[dim]{shorten(l.ficha.historia, width=90, placeholder='…') if l.ficha.historia else 'História não registrada'}[/dim]\n"
            f"[bold]Atributos:[/bold] FOR {ab.forca} | AGI {ab.agilidade} | ARC {ab.arcano}\n"
            f"[bold]Status:[/bold] {formatar_status(l.status_ativos)}\n"
            f"[bold]Habilidades:[/bold] {', '.join(ab.habilidades_base)}\n"
            f"[bold]Inventário ({len(l.ficha.inventario)}/{LIMITE_INVENTARIO}):[/bold] "
            f"{', '.join(l.ficha.inventario) if l.ficha.inventario else 'Vazio'}\n"
            f"[bold yellow]Memória Evolutiva:[/bold yellow]\n  {mem_txt}"
        )
        colunas.append(info)

    tabela.add_row(colunas[0], colunas[1])
    console.print(tabela)

    if ultimo_evento:
        console.print(Panel(ultimo_evento, title="[bold gold1]Crônica do Turno[/bold gold1]", border_style="gold1"))


def criar_novo_personagem() -> FichaEvolutiva:
    console.print(Panel("[bold cyan]✨ CRIADOR DE FICHA EVOLUTIVA ✨[/bold cyan]", expand=False))
    nome = Prompt.ask("[bold]Nome do lutador[/bold]").strip() or f"Lutador_{random.randint(10, 99)}"
    classe = Prompt.ask("[bold]Classe ou conceito livre[/bold] (ex: Ninja, Samurai Ciborgue, Mago)").strip() or "Guerreiro"
    conceito = Prompt.ask(
        "[bold]Breve conceito ou motivação[/bold] (opcional; Enter para a IA criar)",
        default="",
    ).strip()

    console.print("\n[bold]Escolha o arquétipo (atributos base fixos para equilíbrio PvP):[/bold]")
    console.print("  [cyan]1.[/cyan] Vanguarda  — 125 HP | 55 Mana | Força 8, Agilidade 4, Arcano 3")
    console.print("  [cyan]2.[/cyan] Duelista   — 100 HP | 80 Mana | Força 5, Agilidade 8, Arcano 4")
    console.print("  [cyan]3.[/cyan] Arcanista  —  85 HP | 100 Mana | Força 3, Agilidade 5, Arcano 8")
    opcao = Prompt.ask("Arquétipo", choices=["1", "2", "3"], default="2")

    if opcao == "1":
        atributos = AtributosBase(
            classe=classe, hp_max=125, mana_max=55, forca=8, agilidade=4, arcano=3, habilidades_base=[]
        )
        foco = "Combate pesado e defesa"
    elif opcao == "3":
        atributos = AtributosBase(
            classe=classe, hp_max=85, mana_max=100, forca=3, agilidade=5, arcano=8, habilidades_base=[]
        )
        foco = "Magias e técnicas arcanas"
    else:
        atributos = AtributosBase(
            classe=classe, hp_max=100, mana_max=80, forca=5, agilidade=8, arcano=4, habilidades_base=[]
        )
        foco = "Velocidade e precisão"

    while True:
        with console.status("[bold green]Forjando habilidades e itens da classe...[/bold green]", spinner="dots"):
            habs, itens, historia, personalidade, erro = gerar_kit_inicial(
                nome, classe, foco, conceito
            )
        if erro:
            console.print(f"[yellow]Aviso da IA ({erro}). Usando kit padrão da classe.[/yellow]")

        console.print(
            Panel(
                f"[bold]Kit gerado para {nome} ({classe}):[/bold]\n"
                f"• [bold cyan]Habilidades:[/bold cyan] {', '.join(habs)}\n"
                f"• [bold yellow]Inventário:[/bold yellow] {', '.join(itens)}\n"
                f"• [bold]História:[/bold] {historia}\n"
                f"• [bold]Personalidade:[/bold] {personalidade}",
                border_style="cyan",
            )
        )
        decisao = Prompt.ask(
            "O que deseja fazer? ([bold green]S[/bold green]=Salvar | [bold yellow]R[/bold yellow]=Gerar outros | [bold cyan]E[/bold cyan]=Editar manualmente)",
            choices=["s", "S", "r", "R", "e", "E"],
            default="S",
        ).lower()

        if decisao == "r":
            continue
        elif decisao == "e":
            habs = [
                Prompt.ask("Habilidade 1", default=habs[0]).strip(),
                Prompt.ask("Habilidade 2", default=habs[1]).strip(),
                Prompt.ask("Habilidade 3", default=habs[2]).strip(),
            ]
            itens = [
                Prompt.ask("Item 1", default=itens[0]).strip(),
                Prompt.ask("Item 2", default=itens[1]).strip(),
            ]
            break
        else:
            break

    atributos.habilidades_base = habs
    ficha = FichaEvolutiva(
        nome=nome,
        atributos_base=atributos,
        inventario=itens,
        memoria_evolutiva=[],
        historia=historia,
        personalidade=personalidade,
    )
    caminho = salvar_ficha(ficha)

    console.print(f"[bold green]✅ Ficha salva em {caminho}![/bold green]")
    Prompt.ask("Pressione Enter para continuar")
    return ficha


def selecionar_ou_criar_jogador(numero_jogador: int, escolhido_p1: Optional[str] = None) -> FichaEvolutiva:
    cor_titulo = "cyan" if numero_jogador == 1 else "magenta"

    while True:
        console.clear()
        if escolhido_p1:
            console.print(f"[bold green]✔ Jogador 1 confirmado:[/bold green] [bold cyan]{escolhido_p1}[/bold cyan]\n")

        console.print(
            Panel(
                f"[bold {cor_titulo}]SELEÇÃO DO JOGADOR {numero_jogador}[/bold {cor_titulo}]",
                expand=False,
            )
        )

        todas_fichas = carregar_todas_fichas()
        opcoes_validas = ["n", "N"]

        if todas_fichas:
            tabela = Table(box=box.ROUNDED, expand=True)
            tabela.add_column("#", style="bold cyan", width=3)
            tabela.add_column("Lutador", style="bold")
            tabela.add_column("Atributos & Kit")
            tabela.add_column("História & Personalidade")
            tabela.add_column("Placar", width=9)
            tabela.add_column("Memória Evolutiva")

            for idx, f in enumerate(todas_fichas, start=1):
                em_uso = escolhido_p1 is not None and f.nome.lower() == escolhido_p1.lower()
                if not em_uso:
                    opcoes_validas.append(str(idx))

                ab = f.atributos_base
                nome_exib = f"{f.nome} [bold red](JÁ ESCOLHIDO)[/bold red]" if em_uso else f.nome
                stats = (
                    f"[bold]{ab.classe}[/bold] | HP:{ab.hp_max} MP:{ab.mana_max}\n"
                    f"[dim]Habs: {', '.join(ab.habilidades_base)}[/dim]"
                )
                mem = (
                    "\n".join(f"• {m}" for m in f.memoria_evolutiva)
                    if f.memoria_evolutiva
                    else "[dim]Sem cicatrizes ainda[/dim]"
                )
                narrativa = (
                    f"{f.historia or 'História não registrada.'}\n"
                    f"[italic]{f.personalidade or 'Personalidade não definida.'}[/italic]"
                )
                tabela.add_row(
                    str(idx),
                    nome_exib,
                    stats,
                    narrativa,
                    f"{f.vitorias}V-{f.derrotas}D",
                    mem,
                )
            console.print(tabela)
        else:
            console.print("[italic]Nenhuma ficha salva ainda. Crie a primeira abaixo![/italic]\n")

        console.print("[bold green][N][/bold green] Criar novo personagem")
        escolha = Prompt.ask(
            f"[bold {cor_titulo}]Jogador {numero_jogador}[/bold {cor_titulo}] — Digite o número da ficha ou N para criar",
            choices=opcoes_validas,
            default="N" if len(opcoes_validas) == 2 else opcoes_validas[2],
        )

        if escolha.lower() == "n":
            nova = criar_novo_personagem()
            if escolhido_p1 is None or nova.nome.lower() != escolhido_p1.lower():
                return nova
        else:
            return todas_fichas[int(escolha) - 1]