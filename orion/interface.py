"""A vitrine do Orion: interface JARVIS moderna e cinematográfica.

Front-end puro (Tkinter) — o Assistente roda em threads e comunica
por fila de eventos (Observer). Regra de ouro: só a thread da UI
mexe em widgets. A UI nunca congela.

Organização visual (o professor enxerga os requisitos em 3 segundos):
- cabeçalho com identidade, hora e estado do sistema;
- painel esquerdo: reator animado + nível de microfone + quem está
  na câmera + prévia ao vivo;
- painel direito: medidores obrigatórios de CPU e memória, botões
  de microfone/câmera, conversa e campo de texto.

As classes pequenas aqui são exemplos de ENCAPSULAMENTO: cada uma
guarda seu próprio estado e só expõe o que a janela precisa saber.
"""
import math
import queue
import threading
import time
import tkinter as tk
from tkinter import font as tkfont

import cv2
import psutil
from PIL import Image, ImageTk

from .assistente import Assistente, ObservadorDoOrion
from .boca import criar_boca, listar_vozes_disponiveis
from .config import NOME_DO_DONO

# ═══════════════════════════════════════════════════════════════
# DESIGN TOKENS — HUD escuro, alto contraste, acento ciano
# ═══════════════════════════════════════════════════════════════

# Superfícies (do mais fundo ao mais elevado)
BG_DEEP       = "#060a12"   # fundo geral
BG_PANEL      = "#0b121d"   # painéis
BG_CARD       = "#0f1927"   # cartões elevados
BG_INPUT      = "#111e2e"   # campos e botões
BG_CANVAS     = "#080f19"   # áreas desenhadas

# Bordas
BORDER_DIM    = "#203146"
BORDER_GLOW   = "#28506b"

# Texto — variações da mesma família de azul (não cinza puro)
TEXT_PRIMARY  = "#e8f1fb"
TEXT_SECOND   = "#a9b8ca"
TEXT_MUTED    = "#8295ab"
TEXT_DIM      = "#71839a"

# Acento e estados
ACCENT_CYAN   = "#43d9e8"
ACCENT_BLUE   = "#6e9eff"
ACCENT_AMBER  = "#f2b84b"
ACCENT_EMERALD= "#46d69a"
ACCENT_RED    = "#ff6b7a"
ACCENT_VIOLET = "#b99af7"

# Compatibilidade com o restante do projeto/experimentos antigos
COR_FUNDO     = BG_DEEP
COR_CARD      = BG_CARD
COR_VIDRO     = BG_CARD
COR_INPUT     = BG_INPUT
COR_BORDA     = BORDER_DIM
COR_BORDA_BRILHO = BORDER_GLOW
COR_TEXTO     = TEXT_PRIMARY
COR_TEXTO_SEC = TEXT_SECOND
COR_TEXTO_MUDO = TEXT_MUTED
COR_ACENTO    = ACCENT_CYAN
COR_FALA      = ACCENT_AMBER
COR_PENSANDO  = ACCENT_VIOLET
COR_OK        = ACCENT_EMERALD
COR_BLOQUEIO  = ACCENT_RED
COR_APAGADO   = TEXT_DIM

# VOZES é preenchido em Runtime (a boca descobre o que existe).
VOZES = []

DICA_ENTRADA = "Digite um comando ou pergunta para o Orion"

# ═══════════════════════════════════════════════════════════════
# UTILITÁRIOS DE DESENHO
# ═══════════════════════════════════════════════════════════════


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{r:02x}{g:02x}{b:02x}"


def _lerp_color(c1: str, c2: str, t: float) -> str:
    """Mistura duas cores: t=0 fica na primeira, t=1 na segunda."""
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return _rgb_to_hex(
        int(r1 + (r2 - r1) * t),
        int(g1 + (g2 - g1) * t),
        int(b1 + (b2 - b1) * t),
    )


def _draw_glow_arc(canvas: tk.Canvas, cx: int, cy: int, radius: int,
                   start: float, extent: float, color: str,
                   width: int = 2, glow_width: int = 4):
    """Arco com brilho suave, desenhado em camadas."""
    for i in range(glow_width, 0, -1):
        glow_color = _lerp_color(BG_CANVAS, color, 0.10 * (i / glow_width))
        canvas.create_arc(
            cx - radius - i, cy - radius - i,
            cx + radius + i, cy + radius + i,
            start=start, extent=extent,
            style="arc", outline=glow_color, width=1,
        )
    canvas.create_arc(
        cx - radius, cy - radius, cx + radius, cy + radius,
        start=start, extent=extent,
        style="arc", outline=color, width=width,
    )


def _escolher_fonte(raiz: tk.Tk) -> tuple[str, str]:
    """Usa o que existir na máquina — sem instalar pacote novo."""
    familias = set(tkfont.families(raiz))
    sem_serifa = next(
        (f for f in ("Inter", "IBM Plex Sans", "Ubuntu", "DejaVu Sans")
         if f in familias),
        "TkDefaultFont",
    )
    mono = next(
        (f for f in ("JetBrains Mono", "Fira Code", "DejaVu Sans Mono")
         if f in familias),
        "TkFixedFont",
    )
    return sem_serifa, mono

# ═══════════════════════════════════════════════════════════════
# PEÇAS DE INTERFACE (POO na própria vitrine)
# ═══════════════════════════════════════════════════════════════


class MedidorRecurso:
    """Um medidor de CPU/memória com título, número e barra.

    Encapsula o estado atual (valor/cor) e sabe se redesenhar sozinho
    quando a janela muda de tamanho.
    """

    def __init__(self, pai: tk.Widget, titulo: str, cor: str, fontes: dict):
        self.__valor = 0.0
        self.__cor = cor
        self.__barra_largura = 0
        self.__barra_altura = 8

        self.__moldura = tk.Frame(
            pai, bg=BG_CARD, highlightbackground=BORDER_DIM,
            highlightthickness=1, bd=0,
        )
        self.__moldura.columnconfigure(0, weight=1)

        self.__rotulo_titulo = tk.Label(
            self.__moldura, text=titulo, font=fontes["etiqueta"],
            fg=TEXT_MUTED, bg=BG_CARD, anchor="w",
        )
        self.__rotulo_titulo.grid(row=0, column=0, sticky="w",
                                  padx=(14, 8), pady=(12, 0))

        self.__rotulo_valor = tk.Label(
            self.__moldura, text="0%", font=fontes["metrica"],
            fg=TEXT_SECOND, bg=BG_CARD, anchor="e",
        )
        self.__rotulo_valor.grid(row=0, column=1, sticky="e",
                                 padx=(0, 14), pady=(12, 0))

        self.__barra = tk.Canvas(
            self.__moldura, height=self.__barra_altura, bg=BG_CANVAS,
            highlightthickness=0, bd=0,
        )
        self.__barra.grid(row=1, column=0, columnspan=2, sticky="ew",
                          padx=14, pady=(6, 14))
        self.__barra.bind("<Configure>", lambda _e: self.__desenhar())

    def lugar(self, linha: int, coluna: int, **opcoes) -> None:
        """Coloca o medidor no grid do painel de telemetria."""
        self.__moldura.grid(row=linha, column=coluna, sticky="nsew", **opcoes)

    @property
    def valor(self) -> float:
        return self.__valor

    def atualizar(self, valor: float) -> None:
        """Atualiza o número e a cor da barra (verde → âmbar → vermelho)."""
        self.__valor = max(0.0, min(100.0, valor))
        self.__rotulo_valor.config(text=f"{self.__valor:.0f}%")
        self.__desenhar()

    def __desenhar(self) -> None:
        largura = self.__barra.winfo_width()
        self.__barra_largura = largura
        if largura <= 1:
            return
        if self.__valor >= 85:
            cor = ACCENT_RED
        elif self.__valor >= 65:
            cor = ACCENT_AMBER
        else:
            cor = self.__cor
        self.__rotulo_valor.config(fg=TEXT_PRIMARY)
        self.__barra.delete("all")
        altura = self.__barra_altura
        self.__barra.create_rectangle(0, 0, largura, altura,
                                      fill=BG_INPUT, outline="")
        preenchido = max(2, int(largura * self.__valor / 100))
        self.__barra.create_rectangle(0, 0, preenchido, altura,
                                      fill=cor, outline="")
        self.__barra.create_rectangle(preenchido - 2, 0, preenchido, altura,
                                      fill=TEXT_PRIMARY, outline="")


class ReatorJarvis:
    """O símbolo do assistente: anéis girando conforme o estado.

    Ele lê o nível do microfone e o estado atual para escolher cor e
    velocidade — animação aqui é INFORMAÇÃO, não enfeite.
    """

    def __init__(self, canvas: tk.Canvas, fonte_mono: str):
        self.__canvas = canvas
        self.__fonte_mono = fonte_mono
        self.__angulo = 12.0
        self.__angulo_onda = 0.0
        self.__historico = [0.0] * 48

    @property
    def angulo(self) -> float:
        """Exposto só para provar no teste que ele está animando."""
        return self.__angulo

    def desenhar(self, estado: str, nivel: float, travado: bool) -> tuple[str, str]:
        """Desenha um quadro e devolve (texto do estado, cor)."""
        self.__historico.pop(0)
        self.__historico.append(nivel)

        if estado == "pensando":
            texto, cor, velocidade = "PROCESSANDO", ACCENT_VIOLET, 3.4
        elif estado == "falando":
            texto, cor, velocidade = "RESPONDENDO", ACCENT_CYAN, 2.2
        elif nivel > 0.04:
            texto, cor, velocidade = "OUVINDO", ACCENT_AMBER, 4.6
        elif travado:
            texto, cor, velocidade = "BLOQUEADO", ACCENT_RED, 0.8
        else:
            texto, cor, velocidade = "EM ESPERA", ACCENT_CYAN, 1.2

        self.__angulo = (self.__angulo + velocidade) % 360
        self.__angulo_onda = (self.__angulo_onda + 2.2) % 360

        c = self.__canvas
        largura = max(1, c.winfo_width())
        altura = max(1, c.winfo_height())
        c.delete("all")
        cx, cy = largura / 2, altura / 2
        raio = max(66, min(largura * 0.32, altura * 0.34, 126))

        # Malha discreta: dá leitura de "painel técnico" sem poluir.
        for raio_anel in (0.58, 0.82, 1.0):
            r = raio * raio_anel
            c.create_oval(cx - r, cy - r, cx + r, cy + r,
                          outline=_lerp_color(BG_CANVAS, ACCENT_CYAN, 0.10),
                          width=1)

        # Três arcos em velocidades diferentes é o que o cérebro lê como vida.
        _draw_glow_arc(c, cx, cy, int(raio), self.__angulo, 72, cor, 3, 6)
        _draw_glow_arc(c, cx, cy, int(raio * 0.86), self.__angulo + 130, 48, cor, 2, 4)
        _draw_glow_arc(c, cx, cy, int(raio * 0.72), self.__angulo + 250, 34, cor, 2, 4)

        # Onda circular em volta do reator, reagindo ao microfone.
        for i, valor in enumerate(self.__historico):
            angulo = (i / len(self.__historico)) * 2 * math.pi
            altura_barra = max(3, valor * 30 + 3)
            r_interno = raio + 10
            r_externo = r_interno + altura_barra
            x1 = cx + r_interno * math.cos(angulo)
            y1 = cy + r_interno * math.sin(angulo)
            x2 = cx + r_externo * math.cos(angulo)
            y2 = cy + r_externo * math.sin(angulo)
            if valor > 0.18:
                cor_barra = ACCENT_AMBER
            else:
                cor_barra = _lerp_color(BG_CANVAS, ACCENT_CYAN, 0.55)
            c.create_line(x1, y1, x2, y2, fill=cor_barra, width=2,
                          capstyle="round")

        # Núcleo pulsante.
        raio_nucleo = int(
            22 + nivel * 18 + 3 * math.sin(time.time() * 5)
            if estado != "dormindo" else 18 + nivel * 12
        )
        raio_nucleo = max(12, raio_nucleo)
        for i in range(10, 0, -1):
            c.create_oval(cx - raio_nucleo - i, cy - raio_nucleo - i,
                          cx + raio_nucleo + i, cy + raio_nucleo + i,
                          outline=_lerp_color(BG_CANVAS, cor, 0.16 * (i / 10)),
                          width=1)
        c.create_oval(cx - raio_nucleo, cy - raio_nucleo,
                      cx + raio_nucleo, cy + raio_nucleo,
                      fill=_lerp_color(BG_CANVAS, cor, 0.92), outline="")
        c.create_text(cx, cy, text="ORION", fill=BG_CANVAS,
                      font=(self.__fonte_mono, 9, "bold"))
        return texto, cor


# ═══════════════════════════════════════════════════════════════
# INTERFACE PRINCIPAL
# ═══════════════════════════════════════════════════════════════


class InterfaceOrion(ObservadorDoOrion):
    """Janela JARVIS: recebe eventos do Assistente e mostra tudo."""

    def __init__(self, orion: Assistente):
        self.__orion = orion
        self.__fila: queue.Queue = queue.Queue()
        self.__estado = "dormindo"
        self.__travado = False
        self.__mic_ligado = True
        self.__camera_ligada = bool(orion.visao_ativa)
        self.__tem_camera = bool(orion.tem_camera)
        self.__nivel_mic = 0.0
        self.__nivel_mic_suave = 0.0
        self.__mic_pico = 0.0
        self.__foto_camera = None
        self.__quadro_camera = 0
        self.__verificando_presenca = False
        self.__encerrando = False
        self.__placeholder_ativo = False
        self.__diagnostico_visivel = True

        self.__raiz = tk.Tk()
        self.__raiz.title(f"ORION — {NOME_DO_DONO}")
        self.__raiz.configure(bg=BG_DEEP)

        # Tamanho que cabe na tela do professor (sem cortar em 1366x768).
        tela_l = self.__raiz.winfo_screenwidth()
        tela_a = self.__raiz.winfo_screenheight()
        largura = min(1440, max(1024, tela_l - 80))
        altura = min(920, max(660, tela_a - 80))
        pos_x = max(0, (tela_l - largura) // 2)
        pos_y = max(0, (tela_a - altura) // 2)
        self.__raiz.geometry(f"{largura}x{altura}+{pos_x}+{pos_y}")
        self.__raiz.minsize(1024, 660)
        self.__raiz.protocol("WM_DELETE_WINDOW", self.fechar)

        self.__raiz.columnconfigure(0, minsize=372)
        self.__raiz.columnconfigure(1, weight=1)
        self.__raiz.rowconfigure(1, weight=1)

        # Fontes: sans para texto, mono só para números e código.
        self.__fonte_sans, self.__fonte_mono = _escolher_fonte(self.__raiz)
        self.__fontes = {
            "titulo": (self.__fonte_sans, 22, "bold"),
            "display": (self.__fonte_sans, 20, "bold"),
            "corpo": (self.__fonte_sans, 11),
            "corpo_forte": (self.__fonte_sans, 11, "bold"),
            "etiqueta": (self.__fonte_sans, 9, "bold"),
            "metrica": (self.__fonte_mono, 20, "bold"),
            "mono": (self.__fonte_mono, 10),
            "pequena": (self.__fonte_sans, 9),
        }

        # Vozes disponíveis (Edge/Piper/silenciosa) aparecem no seletor.
        global VOZES
        vozes_dict = listar_vozes_disponiveis()
        VOZES = []
        for categoria, vozes in vozes_dict.items():
            if isinstance(vozes, dict):
                for chave, descricao in vozes.items():
                    VOZES.append((descricao, chave))
            else:
                VOZES.append((vozes, categoria))

        self.__montar_topo()
        self.__montar_painel_nucleo()
        self.__montar_painel_conversa()

        orion.adicionar_observador(self)

        # Timers: 25 fps para animação e 6 fps para a prévia da câmera.
        # Menos trabalho por quadro deixa a interface mais leve.
        self.__raiz.after(40, self.__loop_animacao)
        self.__raiz.after(250, self.__atualizar_sistema)
        self.__raiz.after(1000, self.__verificar_presenca)
        self.__raiz.after(50, self.__consumir_fila)

    # ═══════════════════════════════════════════════
    # LAYOUT
    # ═══════════════════════════════════════════════

    def __montar_topo(self) -> None:
        topo = tk.Frame(self.__raiz, bg=BG_DEEP, height=86)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew",
                  padx=24, pady=(18, 0))
        topo.columnconfigure(1, weight=1)

        # Marca desenhada (não emoji): um núcleo dentro de um hexágono.
        logo = tk.Canvas(topo, width=44, height=44, bg=BG_DEEP,
                         highlightthickness=0, bd=0)
        logo.grid(row=0, rowspan=2, column=0, padx=(0, 12))
        self.__desenhar_logo(logo)

        textos = tk.Frame(topo, bg=BG_DEEP)
        textos.grid(row=0, rowspan=2, column=1, sticky="w")
        tk.Label(textos, text="ORION", font=self.__fontes["titulo"],
                 fg=TEXT_PRIMARY, bg=BG_DEEP, anchor="w").pack(fill="x")
        tk.Label(textos, text="Assistente virtual · visão · voz · comandos protegidos",
                 font=self.__fontes["pequena"], fg=TEXT_SECOND,
                 bg=BG_DEEP, anchor="w").pack(fill="x")

        relogio = tk.Frame(topo, bg=BG_DEEP)
        relogio.grid(row=0, rowspan=2, column=2, sticky="e")
        self.__label_online = tk.Label(
            relogio, text="SISTEMA OPERACIONAL", font=self.__fontes["etiqueta"],
            fg=ACCENT_EMERALD, bg=BG_DEEP,
        )
        self.__label_online.pack(fill="x", anchor="e")
        self.__label_relogio = tk.Label(
            relogio, text="--:--:--", font=self.__fontes["metrica"],
            fg=TEXT_PRIMARY, bg=BG_DEEP,
        )
        self.__label_relogio.pack(fill="x", anchor="e")
        self.__label_data = tk.Label(
            relogio, text="", font=self.__fontes["pequena"],
            fg=TEXT_MUTED, bg=BG_DEEP,
        )
        self.__label_data.pack(fill="x", anchor="e")

    def __desenhar_logo(self, canvas: tk.Canvas) -> None:
        """Hexágono técnico com núcleo: o ícone do HUD."""
        cx, cy, r = 22, 22, 18
        pontos: list[float] = []
        for angulo in range(0, 360, 60):
            rad = math.radians(angulo)
            pontos.extend((cx + r * math.cos(rad), cy + r * math.sin(rad)))
        canvas.create_polygon(*pontos, outline=ACCENT_CYAN, width=2, fill="")
        canvas.create_oval(cx - 6, cy - 6, cx + 6, cy + 6,
                           outline=ACCENT_CYAN, width=2, fill=BG_CARD)
        canvas.create_oval(cx - 2.5, cy - 2.5, cx + 2.5, cy + 2.5,
                           fill=ACCENT_CYAN, outline="")

    def __montar_painel_nucleo(self) -> None:
        painel = tk.Frame(self.__raiz, bg=BG_PANEL,
                          highlightbackground=BORDER_DIM, highlightthickness=1)
        painel.grid(row=1, column=0, sticky="nsew",
                    padx=(24, 12), pady=18)
        painel.columnconfigure(0, weight=1)
        painel.rowconfigure(1, weight=1)

        cabeca = tk.Frame(painel, bg=BG_PANEL)
        cabeca.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        tk.Label(cabeca, text="NÚCLEO DO ORION", font=self.__fontes["etiqueta"],
                 fg=TEXT_MUTED, bg=BG_PANEL, anchor="w").pack(side="left")
        self.__label_estado = tk.Label(
            cabeca, text="EM ESPERA", font=self.__fontes["etiqueta"],
            fg=ACCENT_CYAN, bg=BG_PANEL, anchor="e",
        )
        self.__label_estado.pack(side="right")

        self.__canvas_reator = tk.Canvas(painel, bg=BG_CANVAS,
                                         highlightthickness=0, bd=0)
        self.__canvas_reator.grid(row=1, column=0, sticky="nsew",
                                  padx=16, pady=(0, 8))
        self.__reator = ReatorJarvis(self.__canvas_reator, self.__fonte_mono)

        rodape_mic = tk.Frame(painel, bg=BG_PANEL)
        rodape_mic.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.__mic_label = tk.Label(
            rodape_mic, text="MICROFONE ATIVO", font=self.__fontes["etiqueta"],
            fg=ACCENT_CYAN, bg=BG_PANEL, anchor="w",
        )
        self.__mic_label.pack(fill="x")
        self.__mic_visual = tk.Canvas(rodape_mic, height=4, bg=BG_CANVAS,
                                      highlightthickness=0, bd=0)
        self.__mic_visual.pack(fill="x", pady=(4, 0))

        identidade = tk.Frame(painel, bg=BG_CARD,
                              highlightbackground=BORDER_DIM, highlightthickness=1)
        identidade.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 12))
        identidade.columnconfigure(1, weight=1)

        self.__avatar_canvas = tk.Canvas(identidade, width=48, height=48,
                                         bg=BG_CARD, highlightthickness=0)
        self.__avatar_canvas.grid(row=0, rowspan=2, column=0,
                                  padx=(14, 12), pady=12)
        self.__desenhar_avatar(None, TEXT_MUTED)

        self.__label_usuario = tk.Label(
            identidade, text="Aguardando identificação", font=self.__fontes["corpo_forte"],
            fg=TEXT_PRIMARY, bg=BG_CARD, anchor="w",
        )
        self.__label_usuario.grid(row=0, column=1, sticky="ew", pady=(12, 0))
        self.__label_presenca = tk.Label(
            identidade, text="Nenhuma face detectada", font=self.__fontes["pequena"],
            fg=TEXT_MUTED, bg=BG_CARD, anchor="w",
        )
        self.__label_presenca.grid(row=1, column=1, sticky="ew", pady=(0, 12))

        texto_camera, cor_camera = (
            ("VISÃO COMPUTACIONAL · INDISPONÍVEL (OCUPADA OU AUSENTE)", TEXT_MUTED)
            if not self.__tem_camera else
            ("VISÃO COMPUTACIONAL · ATIVA" if self.__camera_ligada
             else "VISÃO COMPUTACIONAL · DESLIGADA",
             ACCENT_EMERALD if self.__camera_ligada else TEXT_MUTED)
        )
        self.__camera_label = tk.Label(
            painel, text=texto_camera,
            font=self.__fontes["etiqueta"], fg=cor_camera, bg=BG_PANEL, anchor="w",
        )
        self.__camera_label.grid(row=4, column=0, sticky="ew",
                                 padx=16, pady=(0, 4))
        self.__camera_canvas = tk.Canvas(painel, bg=BG_CANVAS,
                                         highlightthickness=0, bd=0, height=140)
        self.__camera_canvas.grid(row=5, column=0, sticky="ew",
                                  padx=16, pady=(0, 16))

    def __montar_painel_conversa(self) -> None:
        painel = tk.Frame(self.__raiz, bg=BG_DEEP)
        painel.grid(row=1, column=1, sticky="nsew",
                    padx=(12, 24), pady=18)
        painel.columnconfigure(0, weight=1)
        painel.rowconfigure(3, weight=1)

        # ── Telemetria obrigatória ──
        telemetria = tk.Frame(painel, bg=BG_DEEP)
        telemetria.grid(row=0, column=0, sticky="ew")
        telemetria.columnconfigure(0, weight=1)
        telemetria.columnconfigure(1, weight=1)
        self.__cpu_bar = MedidorRecurso(
            telemetria, "PROCESSADOR (CPU)", ACCENT_CYAN, self.__fontes,
        )
        self.__mem_bar = MedidorRecurso(
            telemetria, "MEMÓRIA EM USO", ACCENT_BLUE, self.__fontes,
        )
        self.__cpu_bar.lugar(0, 0, padx=(0, 8))
        self.__mem_bar.lugar(0, 1, padx=(8, 0))

        # ── Barra de controles ──
        controles = tk.Frame(painel, bg=BG_PANEL,
                             highlightbackground=BORDER_DIM, highlightthickness=1)
        controles.grid(row=1, column=0, sticky="ew", pady=12)
        for coluna, peso in enumerate((1, 1, 2, 1, 1, 1, 1)):
            controles.columnconfigure(coluna, weight=peso)

        self.__btn_mic = self.__criar_botao_controle(
            controles, 0, "MICROFONE", "ATIVO", ACCENT_EMERALD,
            self.__alternar_microfone, padrao="ATIVO",
        )
        self.__btn_cam = self.__criar_botao_controle(
            controles, 1, "CÂMERA",
            "ATIVA" if self.__camera_ligada else "DESLIGADA",
            ACCENT_CYAN if self.__camera_ligada else ACCENT_RED,
            self.__alternar_camera, padrao="ATIVA",
        )
        if not self.__tem_camera:
            self.__camera_label.config(
                text="VISÃO COMPUTACIONAL · INDISPONÍVEL (OCUPADA OU AUSENTE)",
                fg=ACCENT_AMBER,
            )
            self.__btn_cam["btn"].config(state=tk.DISABLED)

        voz = tk.Frame(controles, bg=BG_PANEL)
        voz.grid(row=0, column=2, sticky="nsew", padx=8, pady=8)
        tk.Label(voz, text="VOZ DE RESPOSTA", font=self.__fontes["etiqueta"],
                 fg=TEXT_MUTED, bg=BG_PANEL, anchor="w").pack(fill="x")
        rotulo_inicial = VOZES[0][0] if VOZES else "sem voz"
        self.__voz_var = tk.StringVar(value=rotulo_inicial)
        self.__voz_mapa = {rotulo: tipo for rotulo, tipo in VOZES}
        self.__opt_voz = tk.OptionMenu(
            voz, self.__voz_var, *self.__voz_mapa.keys(),
            command=self.__trocar_voz_dropdown,
        )
        self.__opt_voz.config(
            bg=BG_INPUT, fg=ACCENT_BLUE, font=self.__fontes["pequena"],
            activebackground=BG_CARD, activeforeground=ACCENT_BLUE,
            bd=0, highlightthickness=0, anchor="w", height=1,
        )
        self.__opt_voz.pack(fill="x", expand=True, padx=(0, 8), pady=(2, 0))

        self.__btn_lock = self.__criar_botao_controle(
            controles, 3, "BLOQUEIO", "INATIVO", ACCENT_EMERALD,
            self.__alternar_trava, padrao="INATIVO",
        )
        self.__btn_limpar = self.__criar_botao_controle(
            controles, 4, "LIMPAR", "CONVERSA", ACCENT_AMBER,
            self.__limpar_conversa, padrao="CONVERSA",
        )
        self.__btn_stop = self.__criar_botao_controle(
            controles, 5, "PARAR", "FALA", ACCENT_RED,
            self.__parar_fala, padrao="FALA",
        )
        self.__btn_diagnostico = self.__criar_botao_controle(
            controles, 6, "DIAGNÓSTICO",
            "ATIVO" if self.__diagnostico_visivel else "OCULTO",
            ACCENT_VIOLET, self.__alternar_diagnostico,
            padrao="ATIVO",
        )

        # ── Diagnóstico de voz ──
        self.__montar_diagnostico_voz(painel)

        # ── Conversa ──
        conversa = tk.Frame(painel, bg=BG_PANEL,
                            highlightbackground=BORDER_DIM, highlightthickness=1)
        conversa.grid(row=3, column=0, sticky="nsew", pady=12)
        conversa.columnconfigure(0, weight=1)
        conversa.rowconfigure(1, weight=1)

        cabeca_conversa = tk.Frame(conversa, bg=BG_PANEL)
        cabeca_conversa.grid(row=0, column=0, sticky="ew", padx=14, pady=10)
        tk.Label(cabeca_conversa, text="CANAL DE COMUNICAÇÃO",
                 font=self.__fontes["etiqueta"], fg=TEXT_MUTED,
                 bg=BG_PANEL, anchor="w").pack(side="left")
        tk.Label(cabeca_conversa, text="TEXTO + VOZ",
                 font=self.__fontes["etiqueta"], fg=ACCENT_CYAN,
                 bg=BG_PANEL, anchor="e").pack(side="right")

        self.__conversa = tk.Text(
            conversa, font=self.__fontes["corpo"], bg=BG_CANVAS, fg=TEXT_PRIMARY,
            wrap="word", state="disabled", bd=0, highlightthickness=0,
            padx=18, pady=14, spacing1=5, spacing3=6,
            selectbackground=ACCENT_CYAN, selectforeground=BG_DEEP,
            insertbackground=ACCENT_CYAN, cursor="arrow",
        )
        self.__conversa.grid(row=1, column=0, sticky="nsew",
                             padx=14, pady=(0, 14))
        for tag, cor in (
            ("orion", ACCENT_CYAN), ("usuario", TEXT_PRIMARY),
            ("sistema", TEXT_SECOND), ("bloqueio", ACCENT_RED),
            ("sucesso", ACCENT_EMERALD), ("aviso", ACCENT_AMBER),
            ("timestamp", TEXT_DIM), ("comando", ACCENT_VIOLET),
        ):
            self.__conversa.tag_configure(tag, foreground=cor)
        self.__conversa.tag_configure("negrito",
                                      font=self.__fontes["corpo_forte"])

        # ── Entrada de texto ──
        entrada = tk.Frame(painel, bg=BG_PANEL,
                           highlightbackground=BORDER_DIM, highlightthickness=1)
        entrada.grid(row=4, column=0, sticky="ew")
        entrada.columnconfigure(0, weight=1)

        tk.Label(entrada, text="PERGUNTA OU COMANDO", font=self.__fontes["etiqueta"],
                 fg=TEXT_MUTED, bg=BG_PANEL, anchor="w").grid(
            row=0, column=0, sticky="w", padx=14, pady=(12, 0))
        tk.Label(entrada, text="ENTER para enviar", font=self.__fontes["pequena"],
                 fg=TEXT_MUTED, bg=BG_PANEL, anchor="e").grid(
            row=0, column=1, sticky="e", padx=14, pady=(12, 0))

        self.__entrada = tk.Entry(
            entrada, font=self.__fontes["corpo"], bg=BG_INPUT, fg=TEXT_PRIMARY,
            bd=0, relief="flat", highlightthickness=0,
            insertbackground=ACCENT_CYAN, insertwidth=2, insertborderwidth=0,
        )
        self.__entrada.grid(row=1, column=0, sticky="ew", ipady=12,
                            padx=(14, 10), pady=(8, 8))
        self.__entrada.bind("<Return>", lambda _e: self.__enviar())
        self.__entrada.bind("<FocusIn>", self.__focar_entrada)
        self.__entrada.bind("<FocusOut>", self.__restaurar_dica)

        self.__btn_enviar = tk.Button(
            entrada, text="ENVIAR", font=self.__fontes["etiqueta"],
            bg=ACCENT_CYAN, fg=BG_DEEP, activebackground=ACCENT_BLUE,
            activeforeground=BG_DEEP, bd=0, padx=22, pady=8,
            cursor="hand2", command=self.__enviar,
        )
        self.__btn_enviar.grid(row=1, column=1, sticky="e",
                               padx=(0, 14), pady=8)

        self.__restaurar_dica()
        self.__escrever_sistema("Orion iniciado. Fale ou digite para começar.")
        self.__escrever_sistema(
            "Ações de executar programas, pesquisar e criar scripts são protegidas "
            "pela identificação do dono."
        )

    def __montar_diagnostico_voz(self, painel: tk.Frame) -> None:
        """Painel que separa OUVIU de ENTENDEU.

        Aqui você vê: o pipeline está ouvindo, transcrevendo, a frase
        que ele reconheceu e quando ele começou a responder. Se a frase
        vier errada, o problema é transcrição; se vier certa e a ação
        errar, o problema é compreensão/roteamento.
        """
        self.__diagnostico_frame = tk.Frame(
            painel, bg=BG_CARD, highlightbackground=BORDER_GLOW,
            highlightthickness=1,
        )
        if self.__diagnostico_visivel:
            self.__diagnostico_frame.grid(row=2, column=0, sticky="ew", pady=12)
        self.__diagnostico_frame.columnconfigure(0, weight=1)

        cabeca = tk.Frame(self.__diagnostico_frame, bg=BG_CARD)
        cabeca.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 0))
        tk.Label(cabeca, text="DIAGNÓSTICO DE VOZ", font=self.__fontes["etiqueta"],
                 fg=TEXT_MUTED, bg=BG_CARD, anchor="w").pack(side="left")
        self.__label_diag_estado = tk.Label(
            cabeca, text="AGUARDANDO VOZ", font=self.__fontes["etiqueta"],
            fg=TEXT_MUTED, bg=BG_CARD, anchor="e",
        )
        self.__label_diag_estado.pack(side="right")

        self.__label_diag_frase = tk.Label(
            self.__diagnostico_frame, text="Nenhuma frase reconhecida ainda.",
            font=self.__fontes["pequena"], fg=TEXT_SECOND, bg=BG_CARD,
            anchor="w", justify="left", wraplength=560,
        )
        self.__label_diag_frase.grid(row=1, column=0, sticky="ew",
                                     padx=14, pady=(6, 12))

    def __alternar_diagnostico(self) -> None:
        self.__diagnostico_visivel = not self.__diagnostico_visivel
        if self.__diagnostico_visivel:
            self.__diagnostico_frame.grid(row=2, column=0, sticky="ew", pady=12)
            estado_botao, cor = "ATIVO", ACCENT_VIOLET
        else:
            self.__diagnostico_frame.grid_remove()
            estado_botao, cor = "OCULTO", TEXT_MUTED
        self.__btn_diagnostico["btn"].config(
            text=f"DIAGNÓSTICO\n{estado_botao}", fg=cor,
        )
        self.__escrever_sistema(
            "Diagnóstico de voz " + ("ativado." if self.__diagnostico_visivel else "oculto.")
        )

    def __aplicar_estado_voz(self, estado: str | None) -> None:
        rotulos = {
            "ouvindo": ("OUVINDO", ACCENT_AMBER),
            "transcrevendo": ("TRANSCREVENDO", ACCENT_VIOLET),
            "reconhecido": ("FRASE PRONTA", ACCENT_EMERALD),
            "sem_reconhecimento": ("NÃO RECONHECI", ACCENT_AMBER),
            "erro_transcricao": ("FALHA NA TRANSCRIÇÃO", ACCENT_RED),
            "parado": ("MICROFONE PARADO", TEXT_MUTED),
            "interrompido": ("INTERROMPIDO", ACCENT_RED),
            "pensando": ("PROCESSANDO", ACCENT_VIOLET),
            "respondendo": ("RESPONDENDO", ACCENT_CYAN),
            "dormindo": ("EM ESPERA", TEXT_MUTED),
        }
        texto, cor = rotulos.get(estado or "", ((estado or "").upper(), TEXT_SECOND))
        self.__label_diag_estado.config(text=texto, fg=cor)
        if estado == "sem_reconhecimento":
            self.__label_diag_frase.config(
                text="Nenhuma palavra reconhecida neste trecho.", fg=ACCENT_AMBER
            )
        elif estado == "erro_transcricao":
            self.__label_diag_frase.config(
                text="Falha ao transcrever. Veja o terminal e teste --stt google.",
                fg=ACCENT_RED,
            )

    def __aplicar_frase_voz(self, texto: str, parcial: bool = False) -> None:
        if not texto:
            return
        rotulo = "PARCIAL: " if parcial else "FRASE RECONHECIDA: "
        self.__label_diag_frase.config(
            text=f"{rotulo}{texto}",
            fg=ACCENT_AMBER if parcial else TEXT_PRIMARY,
        )

    def __desenhar_avatar(self, nome: str | None, cor: str) -> None:
        """Avatar redondo com a inicial de quem está na câmera."""
        c = self.__avatar_canvas
        c.delete("all")
        inicial = (nome or "?")[:1].upper() or "?"
        c.create_oval(4, 4, 44, 44, outline=cor, width=2, fill=BG_CANVAS)
        c.create_text(24, 24, text=inicial,
                      font=(self.__fonte_mono, 16, "bold"), fill=cor)

    def __criar_botao_controle(self, pai: tk.Widget, coluna: int, label: str,
                               valor: str, cor: str, comando,
                               padrao: str = "") -> dict:
        frame = tk.Frame(pai, bg=BG_PANEL)
        frame.grid(row=0, column=coluna, padx=8, pady=8, sticky="nsew")
        botao = tk.Button(
            frame, text=f"{label}\n{valor}", font=self.__fontes["pequena"],
            bg=BG_INPUT, fg=cor, activebackground=BG_CARD,
            activeforeground=cor, bd=0, cursor="hand2", command=comando,
            disabledforeground=TEXT_MUTED, justify="center", anchor="center",
        )
        botao.pack(fill="both", expand=True, padx=2, pady=2)
        botao.bind("<Enter>", lambda _e, b=botao, c=cor: b.configure(
            bg=_lerp_color(BG_INPUT, c, 0.18)))
        botao.bind("<Leave>", lambda _e, b=botao: b.configure(bg=BG_INPUT))
        return {
            "frame": frame, "btn": botao, "label": label,
            "padrao": padrao, "valor": valor, "cor": cor,
        }

    # ═══════════════════════════════════════════════
    # LOOPS DA ANIMAÇÃO
    # ═══════════════════════════════════════════════

    def __loop_animacao(self) -> None:
        if self.__encerrando:
            return
        try:
            bruto = float(self.__orion.nivel_microfone)
        except Exception:
            bruto = 0.0
        self.__nivel_mic = bruto
        self.__nivel_mic_suave += (bruto - self.__nivel_mic_suave) * 0.18
        # O rótulo segue o estado REAL: microfone aceitando áudio + captura rodando.
        self.__mic_ligado = self.__orion.microfone_ligado and self.__orion.captura_continua

        texto_estado, cor_estado = self.__reator.desenhar(
            self.__estado, self.__nivel_mic_suave, self.__travado or not self.__mic_ligado,
        )
        self.__label_estado.config(text=texto_estado, fg=cor_estado)

        if self.__travado:
            self.__mic_label.config(
                text="ESCUTA PAUSADA", fg=ACCENT_AMBER)
        elif self.__mic_ligado:
            self.__mic_label.config(
                text="MICROFONE ATIVO", fg=ACCENT_EMERALD)
        else:
            self.__mic_label.config(
                text="MICROFONE DESATIVADO", fg=ACCENT_RED)

        self.__quadro_camera += 1
        if self.__quadro_camera % 6 == 0:
            self.__desenhar_camera()

        self.__desenhar_mic_barra()
        self.__raiz.after(40, self.__loop_animacao)

    def __desenhar_mic_barra(self) -> None:
        largura = max(1, self.__mic_visual.winfo_width())
        nivel = min(1.0, self.__nivel_mic_suave * 3.0)
        self.__mic_pico = max(self.__mic_pico * 0.98, nivel)
        self.__mic_visual.delete("all")
        self.__mic_visual.create_rectangle(0, 0, largura, 4,
                                           fill=BG_INPUT, outline="")
        preenchido = int(largura * nivel)
        cor = ACCENT_AMBER if nivel > 0.06 else ACCENT_CYAN
        self.__mic_visual.create_rectangle(0, 0, preenchido, 4,
                                           fill=cor, outline="")
        pico = int(largura * self.__mic_pico)
        self.__mic_visual.create_line(pico, 0, pico, 4,
                                      fill=TEXT_SECOND, width=1)

    def __desenhar_camera(self) -> None:
        c = self.__camera_canvas
        largura = max(1, c.winfo_width())
        altura = max(1, c.winfo_height())
        c.delete("all")

        if not self.__camera_ligada or not self.__tem_camera:
            c.create_rectangle(0, 0, largura, altura, fill=BG_CANVAS, outline="")
            c.create_text(largura / 2, altura / 2, text="CÂMERA DESLIGADA",
                          fill=TEXT_DIM, font=self.__fontes["etiqueta"])
            return

        frame = self.__orion.frame_da_camera()
        if frame is None:
            c.create_rectangle(0, 0, largura, altura, fill=BG_CANVAS, outline="")
            c.create_text(largura / 2, altura / 2, text="AGUARDANDO FRAME",
                          fill=TEXT_DIM, font=self.__fontes["etiqueta"])
            return

        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            altura_img, largura_img = rgb.shape[:2]
            escala = min(largura / largura_img, altura / altura_img)
            nova_l = max(1, int(largura_img * escala))
            nova_a = max(1, int(altura_img * escala))
            imagem = Image.fromarray(rgb).resize((nova_l, nova_a), Image.LANCZOS)
            x = (largura - nova_l) // 2
            y = (altura - nova_a) // 2
            self.__foto_camera = ImageTk.PhotoImage(imagem)
            c.create_image(x, y, image=self.__foto_camera, anchor="nw")
            c.create_rectangle(0, 0, largura - 1, altura - 1,
                               outline=BORDER_DIM, width=1)
            online = int(time.time() * 1.5) % 2 == 0
            c.create_text(10, 12, text="AO VIVO" if online else "GRAVANDO",
                          fill=ACCENT_EMERALD if online else TEXT_DIM,
                          font=self.__fontes["etiqueta"], anchor="w")
        except Exception:
            c.create_rectangle(0, 0, largura, altura, fill=BG_CANVAS, outline="")

    # ═══════════════════════════════════════════════
    # TELEMETRIA DO SISTEMA
    # ═══════════════════════════════════════════════

    def __atualizar_sistema(self) -> None:
        if self.__encerrando:
            return
        self.__cpu_bar.atualizar(psutil.cpu_percent(interval=None))
        self.__mem_bar.atualizar(psutil.virtual_memory().percent)
        agora = time.localtime()
        self.__label_relogio.config(text=time.strftime("%H:%M:%S", agora))
        self.__label_data.config(text=time.strftime("%d/%m/%Y", agora))
        self.__raiz.after(1000, self.__atualizar_sistema)

    def __verificar_presenca(self) -> None:
        if self.__encerrando:
            return
        # Sem essa trava, dois cliques do timer poderiam olhar a câmera ao mesmo tempo.
        if self.__tem_camera and not self.__verificando_presenca and self.__orion.visao_ativa:
            self.__verificando_presenca = True

            def tarefa() -> None:
                try:
                    self.__orion.verificar_presenca()
                except Exception:
                    pass
                finally:
                    self.__verificando_presenca = False

            threading.Thread(target=tarefa, daemon=True).start()
        self.__raiz.after(1500, self.__verificar_presenca)

    # ═══════════════════════════════════════════════
    # FILA DE EVENTOS (Observer)
    # ═══════════════════════════════════════════════

    def ao_evento(self, evento: dict) -> None:
        self.__fila.put(evento)

    def __consumir_fila(self) -> None:
        if self.__encerrando:
            return
        try:
            while True:
                self.__aplicar_evento(self.__fila.get_nowait())
        except queue.Empty:
            pass
        self.__raiz.after(50, self.__consumir_fila)

    def __aplicar_evento(self, evento: dict) -> None:
        tipo = evento.get("tipo")

        if tipo == "fala":
            self.__escrever("ORION", evento.get("texto", ""), "orion")
            self.__aplicar_estado_voz("respondendo")

        elif tipo == "estado":
            valor = evento.get("valor", "dormindo")
            self.__estado = valor
            if valor in ("pensando", "dormindo"):
                self.__aplicar_estado_voz(valor)

        elif tipo == "presenca":
            self.__aplicar_presenca(evento.get("quem"))

        elif tipo == "bloqueio":
            quem = evento.get("quem") or "pessoa não identificada"
            self.__escrever(
                "BLOQUEIO",
                f"Ação negada para {quem}: {evento.get('texto', '')}",
                "bloqueio",
            )

        elif tipo == "microfone":
            ligado = bool(evento.get("ligado"))
            self.__mic_ligado = ligado
            self.__btn_mic["btn"].config(
                text=f"MICROFONE\n{'ATIVO' if ligado else 'DESLIGADO'}",
                fg=ACCENT_EMERALD if ligado else ACCENT_RED,
            )

        elif tipo == "camera":
            ligada = bool(evento.get("ligada"))
            self.__camera_ligada = ligada
            self.__btn_cam["btn"].config(
                text=f"CÂMERA\n{'ATIVA' if ligada else 'DESLIGADA'}",
                fg=ACCENT_CYAN if ligada else ACCENT_RED,
            )
            if not ligada and not self.__orion.tem_camera:
                self.__btn_cam["btn"].config(state=tk.DISABLED, fg=TEXT_MUTED)
            self.__camera_label.config(
                text="VISÃO COMPUTACIONAL · " + ("ATIVA" if ligada else "DESLIGADA"),
                fg=ACCENT_EMERALD if ligada else TEXT_MUTED,
            )

        elif tipo == "stt_estado":
            self.__aplicar_estado_voz(evento.get("valor"))

        elif tipo == "stt_parcial":
            self.__aplicar_frase_voz(evento.get("texto", ""), parcial=True)

        elif tipo == "voz_ouvida":
            self.__escrever("VOCÊ", evento.get("texto", ""), "usuario")
            self.__aplicar_frase_voz(evento.get("texto", ""), parcial=False)

        elif tipo == "barge_in":
            self.__aplicar_estado_voz("interrompido")

        self.__btn_lock["btn"].config(
            text=f"BLOQUEIO\n{'ATIVO' if self.__travado else 'INATIVO'}",
            fg=ACCENT_RED if self.__travado else ACCENT_EMERALD,
        )

    def __aplicar_presenca(self, quem: str | None) -> None:
        if quem is None:
            self.__desenhar_avatar(None, TEXT_MUTED)
            self.__label_usuario.config(
                text="Aguardando identificação", fg=TEXT_SECOND)
            self.__label_presenca.config(
                text="Nenhuma face detectada", fg=TEXT_MUTED)
            return

        if quem == "desconhecido":
            self.__desenhar_avatar("?", ACCENT_AMBER)
            self.__label_usuario.config(text="Pessoa não cadastrada", fg=ACCENT_AMBER)
            self.__label_presenca.config(
                text="Diga seu nome para ser lembrado", fg=TEXT_SECOND)
            return

        e_dono = quem.strip().lower() == NOME_DO_DONO.strip().lower()
        self.__desenhar_avatar(quem, ACCENT_EMERALD if e_dono else ACCENT_BLUE)
        self.__label_usuario.config(
            text=quem, fg=TEXT_PRIMARY)
        texto_presenca = (
            "Dono autenticado · acesso liberado"
            if e_dono and self.__orion.liberado else
            "Dono reconhecido · autentique-se para comandar"
            if e_dono else
            "Visitante reconhecido · comandos públicos liberados"
        )
        self.__label_presenca.config(
            text=texto_presenca,
            fg=ACCENT_EMERALD if e_dono else ACCENT_BLUE,
        )

    # ═══════════════════════════════════════════════
    # AÇÕES DOS BOTÕES
    # ═══════════════════════════════════════════════

    def __enviar(self) -> None:
        if self.__placeholder_ativo:
            return
        frase = self.__entrada.get().strip()
        if not frase:
            return
        self.__entrada.delete(0, "end")
        self.__restaurar_dica()
        self.__escrever("VOCÊ", frase, "usuario")
        threading.Thread(target=self.__orion.processar,
                         args=(frase, "texto"), daemon=True).start()

    def __alternar_microfone(self) -> None:
        self.__orion.parar_escuta_continua()
        ligado = self.__orion.alternar_microfone()
        if ligado and not self.__travado:
            self.__orion.iniciar_escuta_continua()

    def __alternar_camera(self) -> None:
        self.__orion.alternar_camera()

    def __trocar_voz_dropdown(self, escolha: str) -> None:
        tipo = self.__voz_mapa.get(escolha)
        if not tipo:
            return
        self.__orion.trocar_boca(criar_boca(tipo))
        self.__escrever_sistema(f"Voz de resposta alterada para: {escolha}")

    def __alternar_trava(self) -> None:
        self.__travado = not self.__travado
        if self.__travado:
            self.__orion.parar_escuta_continua()
            self.__orion.processar("travar", "texto")
            self.__escrever_sistema("Escuta bloqueada. Comandos protegidos ficam travados.")
        else:
            self.__escrever_sistema(
                "Escuta retomada. A autenticação do dono continua sendo exigida."
            )
            if self.__mic_ligado:
                self.__orion.iniciar_escuta_continua()

        self.__btn_lock["btn"].config(
            text=f"BLOQUEIO\n{'ATIVO' if self.__travado else 'INATIVO'}",
            fg=ACCENT_RED if self.__travado else ACCENT_EMERALD,
        )

    def __limpar_conversa(self) -> None:
        self.__conversa.configure(state="normal")
        self.__conversa.delete("1.0", "end")
        self.__conversa.configure(state="disabled")
        self.__escrever_sistema("Conversa limpa")

    def __parar_fala(self) -> None:
        self.__orion.parar_fala()
        self.__escrever_sistema("Fala interrompida")

    def __focar_entrada(self, _evento=None) -> None:
        if self.__placeholder_ativo:
            self.__entrada.delete(0, "end")
            self.__entrada.configure(fg=TEXT_PRIMARY)
            self.__placeholder_ativo = False

    def __restaurar_dica(self, _evento=None) -> None:
        if not self.__entrada.get().strip():
            self.__entrada.delete(0, "end")
            self.__entrada.insert(0, DICA_ENTRADA)
            self.__entrada.configure(fg=TEXT_MUTED)
            self.__placeholder_ativo = True

    # ═══════════════════════════════════════════════
    # ESCRITA NA CONVERSA
    # ═══════════════════════════════════════════════

    def __escrever(self, remetente: str, texto: str, tag: str) -> None:
        self.__conversa.configure(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self.__conversa.insert("end", f"[{timestamp}] ", "timestamp")
        self.__conversa.insert("end", f"{remetente} ", ("negrito", tag))
        self.__conversa.insert("end", f"{texto}\n\n", tag)
        self.__conversa.see("end")
        self.__conversa.configure(state="disabled")

    def __escrever_sistema(self, texto: str) -> None:
        self.__conversa.configure(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self.__conversa.insert("end", f"[{timestamp}] ", "timestamp")
        self.__conversa.insert("end", "SISTEMA ", ("negrito", "sistema"))
        self.__conversa.insert("end", f"{texto}\n\n", "sistema")
        self.__conversa.see("end")
        self.__conversa.configure(state="disabled")

    # ═══════════════════════════════════════════════
    # CICLO DE VIDA
    # ═══════════════════════════════════════════════

    def fechar(self) -> None:
        if self.__encerrando:
            return
        self.__encerrando = True
        try:
            self.__orion.parar_escuta_continua()
        except Exception:
            pass
        self.__orion.encerrar()
        self.__raiz.destroy()

    def rodar(self) -> None:
        try:
            ligou = self.__orion.iniciar_escuta_continua()
            if not ligou:
                self.__mic_ligado = False
                self.__escrever_sistema(
                    "Microfone indisponível no momento. Use o campo de texto para conversar."
                )
        except Exception:
            self.__mic_ligado = False
            self.__escrever_sistema(
                "Falha ao iniciar o microfone. Use o campo de texto para conversar."
            )
        self.__raiz.mainloop()