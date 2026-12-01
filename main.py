"""Ponto de entrada: monta as pecas e liga o Orion.

Este arquivo e o balconista da fabrica: escolhe AS IMPLEMENTACOES de
cada peca e entrega o assistente pronto. Toda a logica mora nas classes.
"""
import argparse
from pathlib import Path

from orion.assistente import Assistente
from orion.banco_pessoas import BancoDePessoas
from orion.boca import criar_boca
from orion.cerebro import criar_cerebro
from orion.config import (
    AGNES_API_KEY,
    AGNES_BASE_URL,
    AGNES_MODELO,
    API_KEY,
    BOCA_PREFERIDA,
    MODELO_GEMINI,
    NVIDIA_API_KEY,
    NVIDIA_BASE_URL,
    NVIDIA_MODELO,
    NOME_DO_DONO,
    PASTA_CONVERSAS,
    PASTA_PESSOAS,
    PASTA_SCRIPTS,
    PERSONALIDADE,
    SENHA_DO_DONO,
)
from orion.habilidades.abrir import AbrirCoisa
from orion.habilidades.cotacao import Cotacao
from orion.habilidades.hora import QueHorasSao
from orion.habilidades.musica import TocarMusica
from orion.habilidades.scripts import CriarScript, RodarScript
from orion.memoria import Memoria
from orion.reconhecedor import ReconhecedorAberto, ReconhecedorSenha
from orion.roteador import RoteadorHibrido
from orion.skills import criar_registry
from orion.visao import criar_visao


def montar_assistente(texto: bool, sem_voz: bool, eco: bool, aberto: bool,
                      inicializar_embeddings: bool = True,
                      vad: str = "auto", stt: str = "auto",
                      wake: str = "auto") -> Assistente:
    """Monta o Orion com as implementacoes escolhidas nas flags."""
    # Pipeline V2: Microfone -> VAD -> WakeWord -> STT
    if texto:
        from orion.ouvidos import Ouvidos
        ouvidos = Ouvidos(modo_texto=True)
    else:
        from orion.ouvidos_v2 import OuvidosV2
        ouvidos = OuvidosV2(
            modo_texto=False,
            vad_backend=vad,
            stt_backend=stt,
            wake_word_backend=wake,
        )

    boca = criar_boca("silenciosa" if sem_voz else BOCA_PREFERIDA)

    cerebro = criar_cerebro(
        {
            "nvidia_api_key": "" if eco else NVIDIA_API_KEY,
            "nvidia_base_url": NVIDIA_BASE_URL,
            "nvidia_modelo": NVIDIA_MODELO,
            "agnes_api_key": "" if eco else AGNES_API_KEY,
            "agnes_base_url": AGNES_BASE_URL,
            "agnes_modelo": AGNES_MODELO,
            "gemini_api_key": "" if eco else API_KEY,
            "gemini_modelo": MODELO_GEMINI,
            "personalidade": PERSONALIDADE,
        }
    )

    reconhecedor = (
        ReconhecedorAberto() if aberto else ReconhecedorSenha(SENHA_DO_DONO)
    )

    banco = BancoDePessoas(PASTA_PESSOAS)
    visao = criar_visao(banco)

    # Skills classicas (compatibilidade)
    habilidades_classicas = [
        QueHorasSao(),
        Cotacao(),
        AbrirCoisa(),
        TocarMusica(),
        CriarScript(cerebro, PASTA_SCRIPTS),
        RodarScript(PASTA_SCRIPTS),
    ]
    try:
        from orion.habilidades.pesquisa import BuscadorWeb, Pesquisar

        habilidades_classicas.insert(3, Pesquisar(BuscadorWeb(), cerebro))
    except Exception:
        print("(aviso: sem buscador web instalado -- pesquisa desligada)")

    # Novo sistema de Skills (plugins)
    pasta_skills = Path(__file__).parent / "orion" / "skills"
    skill_registry = criar_registry(
        cerebro=cerebro, pasta_skills=pasta_skills, boca=boca
    )
    print(f"(Skills carregadas: {len(skill_registry.listar())})")

    # Roteador hibrido: skills novas + classicas
    from orion.roteador import RoteadorHibrido
    roteador = RoteadorHibrido(habilidades_classicas, cerebro, skill_registry)
    memoria = Memoria(PASTA_CONVERSAS, inicializar_embeddings=inicializar_embeddings)

    return Assistente(
        ouvidos, boca, cerebro, reconhecedor, roteador, memoria,
        visao, banco, NOME_DO_DONO,
    )


def testar_voz(args) -> None:
    """Testa só o pipeline de voz, sem câmera, cérebro ou janela."""
    import time

    from orion.ouvidos_v2 import OuvidosV2

    print("\n=== TESTE DE VOZ DO ORION ===")
    print("Fale uma frase curta em português e pause 1 segundo no final.")
    input("Pressione ENTER quando estiver pronto... ")

    ouvidos = OuvidosV2(
        modo_texto=False,
        vad_backend=args.vad,
        stt_backend=args.stt,
    )
    reconhecidas: list[str] = []
    parciais: list[str] = []
    estados: list[str] = []

    def ao_estado(estado: str) -> None:
        estados.append(estado)
        print(f"[ESTADO] {estado}", flush=True)

    def ao_parcial(texto: str) -> None:
        parciais.append(texto)
        print(f"[PARCIAL] {texto}", flush=True)

    def ao_frase(texto: str) -> None:
        reconhecidas.append(texto)
        print(f"[FRASE RECONHECIDA] {texto}", flush=True)

    ligou = ouvidos.iniciar_continuo(
        ao_nivel=lambda _nivel: None,
        ao_frase=ao_frase,
        ao_estado=ao_estado,
        ao_parcial=ao_parcial,
    )
    if not ligou:
        print("FALHA: o microfone não abriu. Teste outro dispositivo/entrada de som.")
        ouvidos.encerrar()
        return

    fim = time.time() + 25
    while time.time() < fim and not reconhecidas:
        time.sleep(0.1)

    ouvidos.encerrar()

    if reconhecidas:
        print("\nRESULTADO: voz reconhecida. O pipeline de áudio está funcionando.")
        if parciais:
            print("Parciais vistos:", parciais[-3:])
        return

    print("\nRESULTADO: nenhuma frase reconhecida.")
    print("Estados vistos:", estados[-6:])
    if "sem_reconhecimento" in estados:
        print("Diagnóstico: o áudio chegou, mas o transcritor devolveu vazio.")
        print("Tente: python main.py --testar-voz --stt google")
    elif "erro_transcricao" in estados:
        print("Diagnóstico: o transcritor falhou.")
        print("Tente: python main.py --testar-voz --stt google")
    else:
        print("Diagnóstico: o detector de fala não fechou uma frase.")
        print("Tente: python main.py --testar-voz --vad simple")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Orion -- assistente de voz orientado a objetos"
    )
    parser.add_argument("--testar-voz", action="store_true",
                        help="testa só microfone/VAD/STT e sai")
    parser.add_argument("--texto", action="store_true", help="digita em vez de falar")
    parser.add_argument("--sem-voz", action="store_true", help="responde so por escrito")
    parser.add_argument("--eco", action="store_true", help="cerebro offline (sem LLM)")
    parser.add_argument("--aberto", action="store_true", help="sem frase-senha (demo livre)")
    parser.add_argument("--terminal", action="store_true", help="sem janela (modo texto puro)")
    parser.add_argument("--vad", default="auto",
                        choices=["auto", "simple", "webrtc", "silero"],
                        help="detector de fala (padrao: auto)")
    parser.add_argument("--stt", default="auto",
                        choices=["auto", "vosk", "google", "faster-whisper"],
                        help="motor de transcricao (padrao: auto = cascata)")
    parser.add_argument("--wake", default="auto", choices=["auto", "porcupine"],
                        help="wake word (precisa de PORCUPINE_ACCESS_KEY)")
    args = parser.parse_args()

    if args.testar_voz:
        testar_voz(args)
        return

    orion = montar_assistente(
        args.texto, args.sem_voz, args.eco, args.aberto,
        vad=args.vad, stt=args.stt, wake=args.wake,
    )

    if not args.terminal:
        try:
            from orion.interface import InterfaceOrion

            InterfaceOrion(orion).rodar()
        except ImportError:
            print("(sem Tkinter -- rode: sudo apt install python3-tk. Cai pro modo terminal)")
        except Exception as erro:
            print(f"(janela indisponivel: {erro.__class__.__name__} -- modo terminal)")
        else:
            # A janela rodou e fechou: solta a câmera e encerra.
            # encerrar() é idempotente, então chamar duas vezes não
            # salva a conversa em dobro.
            orion.encerrar()
            return

    try:
        orion.ligar()
    except KeyboardInterrupt:
        print("\n(Orion interrompido -- encerrando com seguranca)")
        orion.encerrar()


if __name__ == "__main__":
    main()