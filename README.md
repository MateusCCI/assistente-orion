# Orion — assistente virtual orientado a objetos

Assistente estilo **JARVIS** para a matéria de POO: vê pela câmera,
reconhece rostos, chama as pessoas pelo nome, conversa por voz, pesquisa
na internet, cria scripts, toca música, abre programas e vigia o
computador — tudo regado a Programação Orientada a Objetos.

Python 3.12 puro. Sem frameworks. Código autoral.

---

## ✔️ Requisitos do professor → onde cada um mora

| Requisito (30/11) | Onde está | Como testar |
|---|---|---|
| Reconhecer o dono e **chamá-lo pelo nome** | `visao.py` (Haar + LBPH) + `banco_pessoas.py` | apareça na câmera após o cadastro |
| Desconhecido: **perguntar o nome** | `assistente.py` → `verificar_presenca()` | outra pessoa na frente da câmera |
| **Foto sem perceber** + salvar no **banco de pessoas** | frame corrente da câmera → `BancoDePessoas.adicionar()` | veja `pessoas/` ganhar pasta + `.pgm` |
| Reconhecer a pessoa **na volta** e chamá-la pelo nome | LBPH retreinado na hora | saia e volte na frente da câmera |
| Escutar e responder por **voz** | `ouvidos_v2.py` (VAD → STT) + `boca.py` (TTS) | fale com o Orion na janela |
| **Janela** pra digitar perguntas e ver respostas | `interface.py` (Tkinter) | campo ENVIAR + painel de conversa |
| **Executar programas** do computador | `habilidades/abrir.py` | "abre a calculadora" |
| **Pesquisar na internet** | `habilidades/pesquisa.py` (DuckDuckGo + LLM) | "pesquisa buracos negros" |
| **Criar scripts** (Python, JS...) | `habilidades/scripts.py` | "cria um script que some dois números" |
| **Só o dono** tem esses direitos | `assistente.py` → `__responder_com_autorizacao()` | visitante pede comando → **negado por voz E na tela em vermelho** |
| Tudo em **Python + POO** | projeto inteiro (ver tabela de conceitos abaixo) | — |
| **CPU e MEMÓRIA na tela** | `interface.py` → `MedidorRecurso` (psutil) | medidores no painel direito |
| **Botões mic e câmera** on/off | `interface.py` → botões + `assistente.alternar_*()` | clique e veja mudar cor |
| **Símbolo animado estilo JARVIS** | `interface.py` → reator de anéis + waveform | animação no painel esquerdo |

## Como rodar

```bash
cd 10-Projetos/10.15-Orion

# pacotes do sistema (uma vez)
sudo apt install -y python3.12-venv python3.12-dev build-essential \
                    mpv portaudio19-dev python3-tk

# ambiente (uma vez)
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1) cadastre seu rosto (uma vez, você na frente da câmera)
python cadastrar_rosto.py

# 2) ligue o Orion
python main.py               # janela completa
python main.py --terminal    # sem janela (texto puro)
```

Na janela, os botões `MICROFONE` e `CÂMERA` mostram o **estado**:
`ATIVO`/`DESLIGADO` e `ATIVA`/`DESLIGADA`.

Flags: `--texto` (digita em vez de falar) · `--sem-voz` (só escrito) ·
`--eco` (cérebro offline) · `--aberto` (sem frase-senha) · `--terminal`.

Ajuste fino do áudio (sem editar código):
`--vad simple|webrtc|silero` (detector de fala) ·
`--stt auto|vosk|google|faster-whisper` (transcrição) ·
`--wake porcupine` (só com `PORCUPINE_ACCESS_KEY` no `.env`).

O transcridor padrão agora é **Google online**. Se precisar trocar, use:

```bash
python main.py --stt auto          # Google → Faster-Whisper → Vosk
python main.py --stt vosk          # offline
python main.py --stt faster-whisper
```

Se ele estiver cortando frase, fale pausando cerca de 1 segundo no fim.

Na janela, o painel **DIAGNÓSTICO DE VOZ** mostra `OUVINDO`, `TRANSCREVENDO`,
`FRASE RECONHECIDA`, `NÃO RECONHECI`, `FALHA NA TRANSCRIÇÃO` e `RESPONDENDO`.
A interface mostra a resposta completa, mas a voz fala no máximo duas frases
curtas para não ficar lendo texto longo.
Se a frase vier errada, o problema é transcrição; se vier certa e a ação
estiver errada, o problema é compreensão. Quando ele não reconhece, o áudio
é salvo em `conversas/debug_voz/ultimo_sem_reconhecimento.wav`.

Para testar só a voz, sem janela nem cérebro:

```bash
python main.py --testar-voz
```

Se sua voz estiver baixa, o Orion agora aplica ganho automático antes da
transcrição. Você pode ajustar no `.env`:

```bash
ORION_GANHO_MICROFONE=15
ORION_PICO_MICROFONE=18000
```

Para testar só a digitação dentro da janela:

```bash
python testes/smoke_janela.py
```

## Memória (o Orion lembra entre sessões)

Cada fala vai pro diário (`conversas/AAAA-MM-DD.json`) e pro índice de
embeddings (`conversas/faiss.index`). Ao responder, o Orion busca trechos
de conversas antigas parecidos com a pergunta e entrega ao cérebro como
contexto — é assim que ele lembra de fatos contados em dias anteriores.

## Cérebros (o Orion nunca fica mudo)

```
NVIDIA/StepFun ──falha──► Agnes ──falha──► Gemini ──falha──► Eco (offline)
```
`CerebroEmCascata` (Chain of Responsibility) tenta um a um. As chaves
vivem no `.env` (fora do git). A NVIDIA é a principal quando existe
`NVIDIA_API_KEY`; o modelo padrão é `stepfun-ai/step-5-preview`.
A chave da Gemini começa com `AIza`
(formato antigo) ou `AQ.` (formato novo) — pegue em
aistudio.google.com/apikey; a da Agnes é a da plataforma de mesmo nome
— ajuste `AGNES_BASE_URL`/`AGNES_MODELO` lá se mudar. O modelo do Gemini
vive em `config.py` (`gemini-flash-lite-latest`): o sufixo `-latest`
poupa o projeto de quebrar quando o Google aposenta uma versão.

## O que ele entende

| Fala | O que acontece |
|---|---|
| aparecer na câmera | saudação **pelo nome** (dono ou visitante) |
| "que horas são?" | dia da semana, data e hora |
| "abre a calculadora" / "abre o youtube" | abre programa ou site |
| "toca hans zimmer" | acha no YouTube e abre tocando |
| "pesquisa buracos negros" | busca na web e resume |
| "qual a cotação do dólar?" | API de cotação (AwesomeAPI) |
| "clima em São Paulo hoje" | API de clima (Open-Meteo, sem chave) |
| "cria um script que ..." | gera e salva em `scripts_gerados/` |
| "roda o script" | executa o último criado (só dono) |
| "orion destravar" | login por frase-senha (plano B sem câmera) |
| "tchau" | encerra a sessão (logout) |
| qualquer outra frase | conversa livre com o LLM |

## Arquitetura

```
main.py ──monta──► Assistente (maestro, composição + injeção de tudo)
                    │        ▲ eventos (Observer)
   ┌──────┬────────┤        └────────► InterfaceOrion (janela Tkinter)
   ▼      ▼        ▼                          │
Ouvidos  Boca  CérebroEmCascata   Visao(ABC)──┤  Camera (thread única,
(STT)   (ABC)  ├ AgnesCerebro     ├ OpenCV    │  servida pra todos)
         │     ├ GeminiCerebro    └ Cega      ▼
         │     └ EcoCerebro              BancoDePessoas (LBPH)
         └─ Edge TTS (natural) / Piper (offline) / silenciosa
Roteador ──► Habilidades(ABC): hora · abrir · música · pesquisa · criar/rodar script
Memoria ──► sessão + diário conversas/AAAA-MM-DD.json (data, hora, falante)
```

## Onde está cada conceito de POO (guia de arguição)

| Conceito | Onde | Frase de defesa |
|---|---|---|
| **Abstração (ABC)** | `Cerebro`, `Habilidade`, `Boca`, `ReconhecedorDono`, `Visao`, `ObservadorDoOrion` | "Contratos dizem O QUE, nunca COMO." |
| **Herança** | `GeminiCerebro`/`AgnesCerebro`/`EcoCerebro` ← `Cerebro`; `QueHorasSao`/`AbrirCoisa`/`TocarMusica`/`Pesquisar`/`CriarScript`/`RodarScript` ← `Habilidade`; `BocaEdge`/`BocaPiper`/`BocaSilenciosa` ← `Boca`; `ReconhecedorSenha`/`ReconhecedorAberto` ← `ReconhecedorDono` | "Cada filha herda o contrato e implementa do seu jeito." |
| **Polimorfismo** | `Roteador` chama `habilidade.executar()` sem saber qual; `criar_boca()`/`criar_visao()`/`criar_cerebro()` devolvem qualquer implementação | "O comportamento vem do objeto, não de IFs." |
| **Encapsulamento** | `Memoria.__historico`, `BancoDePessoas.__pessoas` (com Lock), `Ouvidos.__microfone`, `Registro.__momento` | "Ninguém mexe por dentro; leitura por propriedades." |
| **Composição (TEM-UM)** | `Assistente` TEM ouvidos, boca, cérebro, visão, banco, roteador, memória | "O maestro não é um microfone; ele TEM um." |
| **Injeção de dependência** | `main.py` monta; testes injetam fakes | "Por isso o teste roda sem áudio, câmera ou internet." |
| **Strategy** | `reconhecedor.py` (senha hoje, timbre vocal amanhã) | "Troco a estratégia sem cirurgia." |
| **Chain of Responsibility** | `CerebroEmCascata` | "Pico num, cai pro outro, mudo nunca." |
| **Observer** | `ObservadorDoOrion` + `InterfaceOrion.ao_evento()` | "A janela assina os eventos do assistente." |
| **Factory Method** | `criar_boca`, `criar_visao`, `criar_cerebro` | "A fábrica combina intenção com realidade." |
| **Aberto/Fechado** | habilidade nova = classe nova, zero mudanças no núcleo | "Pra ensinar algo novo, não abro o maestro." |

## Como o Orion decide quem pode fazer o quê

- **Dono reconhecido pelo rosto:** libera comandos sem frase-senha.
- **Dono sem câmera:** usa a frase-senha do `.env`; essa sessão continua
  ativa mesmo se a câmera não estiver vendo ninguém.
- **Visitante identificado:** pode conversar e usar ações públicas
  (hora, pesquisa, clima, cotação).
- **Desconhecido:** só conversa depois de se identificar.
- **Ações confidenciais** (abrir programas, criar/rodar scripts, tocar
  música) continuam exclusivas do dono.

Na janela, o painel `DIAGNÓSTICO DE VOZ` mostra `OUVINDO`, `TRANSCREVENDO`,
`FRASE RECONHECIDA`, `NÃO RECONHECI`, `FALHA NA TRANSCRIÇÃO` e `RESPONDENDO`.

## Estudo e apresentação

- `EXPLICACAO_POO.md` — roteiro de arguição conceitual.
- `GUIA_ESTUDO_POO_GEMINI.md` — guia em Markdown com prompts para estudar.
- `GUIA_ESTUDO_POO_GEMINI.html` — mesma guia no navegador, offline.
- `CRITERIOS_ACEITE.md` — requisitos do professor com provas.

## Testes

```bash
.venv/bin/python -m unittest discover -s testes -t .   # 58 testes
.venv/bin/python testes/smoke_janela.py                # abre e fecha a janela
```
Os testes rodam sem internet, sem microfone e sem câmera — tudo com
peças falsas (fakes). Foram eles + o teste de mesa que pegaram 3 bugs
reais durante o desenvolvimento ("abraço" ≠ "abra", pontuação na senha,
login derrubado por cadeira vazia).

## Decisões de engenharia

- **Fala é DADO, nunca comando.** `AbrirCoisa` só executa dicionário
  permitido; ninguém manda no PC pela voz.
- **Sessão de comando segue a pessoa.** Se o dono libera e um visitante
  aparece na câmera, o Orion revoga a autorização antes de deixar qualquer
  ação passar.
- **Botão da câmera solta o hardware.** Desligar chama `Camera.parar()`
  (thread + `release()`); ligar abre uma nova captura.
- **A foto "sem perceber" é o frame que a câmera já via** — sem flash,
  sem aviso. Requisito cumprido com elegância.
- **Fila de eventos entre threads.** O Tkinter só é tocado pela própria
  thread da janela; o resto trabalha em paralelo e entrega por fila —
  a janela nunca congela.
- **Cascata em tudo.** Cérebros (Agnes→Gemini→Eco), bocas (Edge→Piper→
  silenciosa), ouvidos (voz→digitação). A demo não cai.
- **LBPH local.** Reconhecimento facial offline, sem download na
  apresentação — o cascade Haar viaja dentro do projeto
  (`orion/dados/`), pois o OpenCV 5 do pip não o traz.
- **Privacidade.** `conversas/`, `pessoas/` (rostos!) e `.env*` ficam
  fora do git.

## Pendências conhecidas

Atualizado em **30/11/2026** (véspera da apresentação):

- [x] `python3-tk` instalado (Tkinter 8.6 funcionando — janela abre)
- [x] Rosto do dono cadastrado (`pessoas/mateus`)
- [x] Cérebro online respondendo (Agnes e Gemini testados em 30/11)
- [x] Hora em português (a skill nova respondia "Monday" — corrigido)
- [x] Chamar pelo nome ("Orion, abre a calculadora") — corrigido no roteador
- [x] App fecha sem abortar (`FATAL: exception not rethrown` — câmera não era solta)
- [ ] Wake word "Orion" nativa (Porcupine) — **opcional**: precisa de conta
      em https://console.picovoice.ai/ e `PORCUPINE_ACCESS_KEY` no `.env`.
      Com o Vosk o assistente já entende a fala contínua sem wake word.
- [ ] Gmail (ler emails por voz) — planejado para depois da apresentação,
      caminho "senha de app" (IMAP). Ver `ROTEIRO_DEMO.md`.

## Fase 2 (ideias registradas)

- `ReconhecedorVocal` por timbre de voz (a ABC já aceita)
- Wake word contínua ("Ei, Orion")
- Execução de scripts com confirmação por voz

## Autoria

Projeto autoral desenvolvido como exercício de POO com auxílio de IA
como par de programação — cada classe foi discutida, explicada e
testada durante a construção. Nenhuma linha é cópia de repositório.
