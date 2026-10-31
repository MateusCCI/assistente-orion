"""A vitrine do Orion: a janela que o professor pediu.

Tudo que a janela faz é PEDIR e MOSTRAR (front-end); quem pensa é
o Assistente (back-end). A comunicação é por eventos (Observer).

Regra de ouro do Tkinter: só a thread da janela mexe nos widgets.
O Assistente trabalha em threads separadas e devolve tudo por uma
FILA — como um balcão: os pedidos entram na fila e o balconista
(mainloop) atende um por um. Assim a janela nunca congela.
"""
import queue
import threading
import time
import tkinter as tk

import cv2
import numpy as np
import psutil
from PIL import Image, ImageTk

from .assistente import Assistente, ObservadorDoOrion
from .boca import criar_boca
from .config import NOME_DO_DONO

COR_FUNDO = "#060a12"
COR_ACENTO = "#22d3ee"
COR_TEXTO = "#d7e6f2"
COR_APAGADO = "#1e293b"
COR_BLOQUEIO = "#ef4444"
COR_OK = "#22c55e"
COR_FALA = "#f59e0b"

VOZES = [
    ("Google (natural)", "google"),
    ("Robótica (offline)", "espeak"),
    ("Silenciosa", "silenciosa"),
]


class InterfaceOrion(ObservadorDoOrion):
    """Janela única: reator girando, câmera, CPU/MEM, botões e conversa."""

    def __init__(self, orion: Assistente):
        self.__orion = orion
        self.__fila: queue.Queue = queue.Queue()
        self.__estado = "dormindo"
        self.__angulo = 0.0
        self.__voz_atual = 0
        self.__foto_camera = None
        self.__nivel_mic = 0.0

        self.__raiz = tk.Tk()
        self.__raiz.title(f"ORION — assistente de {NOME_DO_DONO}")
        self.__raiz.configure(bg=COR_FUNDO)
        self.__raiz.geometry("1000x580")
        self.__raiz.protocol("WM_DELETE_WINDOW", self.fechar)

        self.__montar_widgets()
        orion.adicionar_observador(self)

        self.__raiz.after(40, self.__animar)
        self.__raiz.after(1000, self.__medir)
        self.__raiz.after(2000, self.__olhar_presenca)
        self.__raiz.after(80, self.__consumir_fila)

    # ---------------- Observer (roda na thread do Assistente) ----------------

    def ao_evento(self, evento: dict) -> None:
        self.__fila.put(evento)

    # ---------------- montagem da janela ----------------

    def __montar_widgets(self) -> None:
        fonte_titulo = ("DejaVu Sans Mono", 26, "bold")
        fonte_normal = ("DejaVu Sans Mono", 11)
        fonte_pequena = ("DejaVu Sans Mono", 9)

        self.__canvas = tk.Canvas(
            self.__raiz, width=380, height=560, bg=COR_FUNDO, highlightthickness=0
        )
        self.__canvas.grid(row=0, column=0, rowspan=8, padx=8, pady=8)

        painel = tk.Frame(self.__raiz, bg=COR_FUNDO)
        painel.grid(row=0, column=1, rowspan=8, sticky="nsew", padx=8, pady=8)
        self.__raiz.columnconfigure(1, weight=1)

        tk.Label(painel, text="ORION", font=fonte_titulo, fg=COR_ACENTO, bg=COR_FUNDO).grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        self.__label_estado = tk.Label(
            painel, text="dormindo", font=fonte_normal, fg=COR_APAGADO, bg=COR_FUNDO
        )
        self.__label_estado.grid(row=0, column=0, columnspan=2, sticky="e")

        self.__label_quem = tk.Label(
            painel, text="Ninguém na frente da câmera",
            font=fonte_normal, fg=COR_TEXTO, bg=COR_FUNDO,
        )
        self.__label_quem.grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 8))

        quadro_sistema = tk.LabelFrame(
            painel, text="Sistema", bg=COR_FUNDO, fg=COR_APAGADO, font=fonte_pequena
        )
        quadro_sistema.grid(row=2, column=0, columnspan=2, sticky="we", pady=4)
        self.__barra_cpu = self.__criar_barra(quadro_sistema, "CPU", 0)
        self.__barra_mem = self.__criar_barra(quadro_sistema, "MEM", 1)

        quadro_controles = tk.LabelFrame(
            painel, text="Controles", bg=COR_FUNDO, fg=COR_APAGADO, font=fonte_pequena
        )
        quadro_controles.grid(row=3, column=0, columnspan=2, sticky="we", pady=4)
        self.__botao_mic = tk.Button(
            quadro_controles, text="Microfone: LIGADO", font=fonte_normal,
            bg=COR_OK, fg="#04140a", command=self.__alternar_microfone,
        )
        self.__botao_mic.grid(row=0, column=0, padx=6, pady=6, sticky="we")
        self.__botao_cam = tk.Button(
            quadro_controles, text="Câmera: LIGADA", font=fonte_normal,
            bg=COR_OK, fg="#04140a", command=self.__alternar_camera,
        )
        self.__botao_cam.grid(row=0, column=1, padx=6, pady=6, sticky="we")
        self.__botao_voz = tk.Button(
            quadro_controles, text=f"Voz: {VOZES[0][0]}", font=fonte_normal,
            bg=COR_APAGADO, fg=COR_TEXTO, command=self.__trocar_voz,
        )
        self.__botao_voz.grid(row=1, column=0, columnspan=2, padx=6, pady=(0, 6), sticky="we")
        self.__label_status_mic = tk.Label(
            quadro_controles, text="MIC: ouvindo...",
            font=fonte_normal, fg=COR_OK, bg=COR_FUNDO,
        )
        self.__label_status_mic.grid(row=2, column=0, columnspan=2, padx=6, pady=(0, 2), sticky="we")
        self.__barra_nivel_mic = tk.Canvas(
            quadro_controles, width=360, height=12, bg="#0b1520",
            highlightthickness=1, highlightbackground=COR_APAGADO,
        )
        self.__barra_nivel_mic.grid(row=3, column=0, columnspan=2, padx=6, pady=(0, 6), sticky="we")

        self.__entrada = tk.Entry(painel, font=fonte_normal, bg="#0b1520", fg=COR_TEXTO)
        self.__entrada.grid(row=4, column=0, sticky="we", ipady=6, pady=(10, 0))
        self.__entrada.bind("<Return>", lambda _: self.__enviar())

        tk.Button(
            painel, text="ENVIAR", font=fonte_normal,
            bg=COR_ACENTO, fg="#041420", command=self.__enviar,
        ).grid(row=4, column=1, sticky="e", padx=(6, 0), pady=(10, 0))

        self.__conversa = tk.Text(
            painel, font=fonte_normal, bg="#0b1520", fg=COR_TEXTO,
            wrap="word", state="disabled", height=14,
        )
        self.__conversa.grid(row=5, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        painel.rowconfigure(5, weight=1)
        for tag, cor in (
            ("orion", COR_ACENTO), ("usuario", COR_TEXTO),
            ("bloqueio", COR_BLOQUEIO), ("sistema", COR_APAGADO),
        ):
            self.__conversa.tag_configure(tag, foreground=cor)

    def __criar_barra(self, pai: tk.Widget, rotulo: str, linha: int) -> tk.Canvas:
        quadro = tk.Frame(pai, bg=COR_FUNDO)
        quadro.grid(row=linha, column=0, sticky="we", padx=8, pady=3)
        tk.Label(quadro, text=rotulo, font=("DejaVu Sans Mono", 10), fg=COR_APAGADO, bg=COR_FUNDO).grid(row=0, column=0)
        canvas = tk.Canvas(quadro, width=200, height=14, bg="#0b1520", highlightthickness=1, highlightbackground=COR_APAGADO)
        canvas.grid(row=0, column=1, padx=(6, 6))
        texto = tk.Label(quadro, text="--%", font=("DejaVu Sans Mono", 10), fg=COR_TEXTO, bg=COR_FUNDO)
        texto.grid(row=0, column=2)
        canvas.dados_texto = texto
        return canvas

    # ---------------- animação do reator (o símbolo Jarvis) ----------------

    def __animar(self) -> None:
        velocidade = 8.0 if self.__estado == "pensando" else 2.2
        self.__angulo = (self.__angulo + velocidade) % 360
        c = self.__canvas
        c.delete("all")
        largura, altura = 380, 560
        centro = (190, 250)

        c.create_text(centro[0], 40, text="ORION", fill=COR_APAGADO, font=("DejaVu Sans Mono", 16, "bold"))

        nivel = 0.0
        try:
            nivel = float(self.__orion.nivel_microfone)
        except Exception:
            nivel = 0.0
        self.__nivel_mic = nivel
        falando = nivel > 0.05
        cor_estado = (COR_FALA if falando else (COR_ACENTO if self.__estado != "dormindo" else COR_APAGADO))
        for raio in (60, 84, 108, 132):
            c.create_oval(
                centro[0] - raio, centro[1] - raio, centro[0] + raio, centro[1] + raio,
                outline=COR_APAGADO, width=1,
            )
        for raio, deslocamento, extensao in ((132, 0, 70), (108, 140, 40), (84, 250, 30)):
            c.create_arc(
                centro[0] - raio, centro[1] - raio, centro[0] + raio, centro[1] + raio,
                start=self.__angulo + deslocamento, extent=extensao,
                style="arc", outline=cor_estado, width=3,
            )
        núcleo = 22 if self.__estado == "dormindo" else 30
        núcleo = int(núcleo + self.__nivel_mic * 18)
        c.create_oval(
            centro[0] - núcleo, centro[1] - núcleo, centro[0] + núcleo, centro[1] + núcleo,
            fill=cor_estado, outline="",
        )

        self.__desenhar_onda(c, centro)
        self.__desenhar_camera(c, largura)
        estado_txt = {"dormindo": "EM ESPERA", "pensando": "PENSANDO...", "falando": "FALANDO"}.get(self.__estado, self.__estado)
        c.create_text(190, 430, text=estado_txt, fill=cor_estado, font=("DejaVu Sans Mono", 12))
        # barra de nível do microfone
        try:
            self.__barra_nivel_mic.delete("all")
            cor = COR_FALA if self.__nivel_mic > 0.05 else COR_ACENTO
            self.__barra_nivel_mic.create_rectangle(
                0, 0, 360 * self.__nivel_mic, 12, fill=cor, outline=""
            )
        except Exception:
            pass
        self.__raiz.after(40, self.__animar)

    def __desenhar_onda(self, c: tk.Canvas, centro: tuple[int, int]) -> None:
        pontos = []
        base = 30 if self.__estado in ("falando", "pensando") else 6
        amplitude = base + self.__nivel_mic * 60
        cor = COR_FALA if self.__nivel_mic > 0.05 else (COR_ACENTO if amplitude > 6 else COR_APAGADO)
        for passo in range(220):
            x = centro[0] - 110 + passo
            fase = passo * 0.25 + self.__angulo * 0.05
            y = centro[1] + amplitude * 0.6 * __import__("math").sin(fase)
            pontos.extend((x, y))
        c.create_line(*pontos, fill=cor, width=2)

    def __desenhar_camera(self, c: tk.Canvas, largura: int) -> None:
        frame = self.__orion.frame_da_camera()
        x0, y0 = largura - 190, 400
        if frame is not None:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            imagem = Image.fromarray(rgb).resize((176, 132))
            self.__foto_camera = ImageTk.PhotoImage(imagem)
            c.create_image(x0, y0, image=self.__foto_camera, anchor="nw")
            c.create_rectangle(x0, y0, x0 + 176, y0 + 132, outline=COR_ACENTO, width=2)
        else:
            c.create_rectangle(x0, y0, x0 + 176, y0 + 132, outline=COR_APAGADO)
            c.create_text(x0 + 88, y0 + 66, text="câmera\ndesligada", fill=COR_APAGADO, font=("DejaVu Sans Mono", 9))

    # ---------------- medidores obrigatórios (CPU e MEM) ----------------

    def __medir(self) -> None:
        cpu = psutil.cpu_percent()
        mem = psutil.virtual_memory().percent
        for barra, valor in ((self.__barra_cpu, cpu), (self.__barra_mem, mem)):
            barra.delete("all")
            cor = COR_ACENTO if valor < 80 else COR_BLOQUEIO
            barra.create_rectangle(0, 0, 200 * valor / 100, 14, fill=cor, outline="")
            barra.dados_texto["text"] = f"{valor:.0f}%"
        self.__raiz.after(1000, self.__medir)

    # ---------------- presença pela câmera ----------------

    def __olhar_presenca(self) -> None:
        threading.Thread(target=self.__orion.verificar_presenca, daemon=True).start()
        self.__raiz.after(2000, self.__olhar_presenca)

    # ---------------- fila de eventos (o balcão) ----------------

    def __consumir_fila(self) -> None:
        try:
            while True:
                evento = self.__fila.get_nowait()
                self.__aplicar(evento)
        except queue.Empty:
            pass
        self.__raiz.after(80, self.__consumir_fila)

    def __aplicar(self, evento: dict) -> None:
        tipo = evento.get("tipo")
        if tipo == "fala":
            self.__estado = "falando"
            self.__escrever(f"Orion: {evento['texto']}\n\n", "orion")
        elif tipo == "estado":
            self.__estado = evento.get("valor", "dormindo")
        elif tipo == "presenca":
            quem = evento.get("quem")
            self.__label_quem["text"] = {
                None: "Ninguém na frente da câmera",
                "desconhecido": "Rosto desconhecido na câmera",
            }.get(quem, f"Na câmera: {quem}")
        elif tipo == "bloqueio":
            self.__escrever(
                f"⛔ COMANDO NEGADO ({evento.get('quem')}): {evento.get('texto')}\n\n",
                "bloqueio",
            )
        elif tipo == "microfone":
            ligado = evento.get("ligado")
            self.__botao_mic["text"] = f"Microfone: {'LIGADO' if ligado else 'DESLIGADO'}"
            self.__botao_mic["bg"] = COR_OK if ligado else COR_BLOQUEIO
            self.__label_status_mic["text"] = "MIC: ouvindo..." if ligado else "MIC: desligado"
            self.__label_status_mic["fg"] = COR_OK if ligado else COR_BLOQUEIO
        elif tipo == "voz_ouvida":
            self.__escrever(f"Você (voz): {evento.get('texto','')}\n", "usuario")
        elif tipo == "camera":
            ligada = evento.get("ligada")
            self.__botao_cam["text"] = f"Câmera: {'LIGADA' if ligada else 'DESLIGADA'}"
            self.__botao_cam["bg"] = COR_OK if ligada else COR_BLOQUEIO
        self.__label_estado["text"] = self.__estado
        self.__label_estado["fg"] = COR_ACENTO if self.__estado != "dormindo" else COR_APAGADO

    # ---------------- ações dos botões ----------------

    def __enviar(self) -> None:
        frase = self.__entrada.get().strip()
        if not frase:
            return
        self.__entrada.delete(0, "end")
        self.__escrever(f"Você: {frase}\n", "usuario")
        threading.Thread(target=self.__orion.processar, args=(frase, "texto"), daemon=True).start()

    def __falar_com_orion(self) -> None:
        def gravar() -> None:
            frase = self.__orion.escutar_clique()
            if frase:
                self.__fila.put({"tipo": "voz_ouvida", "texto": frase})
                self.__orion.processar(frase, "voz")
        threading.Thread(target=gravar, daemon=True).start()

    def __alternar_microfone(self) -> None:
        self.__orion.parar_escuta_continua()
        novo = self.__orion.alternar_microfone()
        if novo:
            self.__orion.iniciar_escuta_continua()

    def __alternar_camera(self) -> None:
        self.__orion.alternar_camera()

    def __trocar_voz(self) -> None:
        self.__voz_atual = (self.__voz_atual + 1) % len(VOZES)
        rotulo, tipo = VOZES[self.__voz_atual]
        self.__botao_voz["text"] = f"Voz: {rotulo}"
        self.__orion.trocar_boca(criar_boca(tipo))

    # ---------------- utilidades ----------------

    def __escrever(self, texto: str, tag: str) -> None:
        self.__conversa.configure(state="normal")
        self.__conversa.insert("end", texto, tag)
        self.__conversa.see("end")
        self.__conversa.configure(state="disabled")

    def fechar(self) -> None:
        try:
            self.__orion.parar_escuta_continua()
        except Exception:
            pass
        self.__orion.encerrar()
        self.__raiz.destroy()

    def rodar(self) -> None:
        self.__escrever(
            f"Orion inicializado. Bem-vindo, {NOME_DO_DONO}.\n"
            "Microfone ligado: fale naturalmente. Digite aqui também.\n\n",
            "sistema",
        )
        try:
            self.__orion.iniciar_escuta_continua()
        except Exception:
            pass
        self.__raiz.mainloop()
