# LOOP DE MELHORIAS - IT 1

## Critérios de Aceite por Item

| # | Item | Critério de Aceite | Verificação | Status |
|---|------|-------------------|-------------|--------|
| 1 | Pipeline V2 ativo | `main.py` usa `OuvidosV2`; microfone real capta, VAD segmenta, STT transcreve, wake word dispara | Rodar `python main.py`, falar "Orion que horas são" → responde | ✅ **DONE** |
| 2 | Porcupine wake word | Access key configurada; "Orion" acorda o assistente sem frase-senha | Falar "Orion" → LED/reator muda cor, pronto pra comando | ⏸️ **OPCIONAL** (precisa de conta Picovoice; ver nota abaixo) |
| 2b | Wake word que funciona | O gancho roda ANTES do STT (antes era inalcançável) e só usa Porcupine | `python main.py --wake porcupine` com a chave no `.env` | ✅ **CORRIGIDO** (30/11) |
| 3 | Vosk PT-BR | Modelo baixado em `models/vosk-model-pt-br`; STT offline funciona sem internet | Desligar net, falar → transcreve | ✅ **DONE** (modelo baixado, `VOSK_MODEL_PATH` no .env, `criar_stt('vosk')` funciona) |
| 4 | Skill Timer/Alarme | "timer 5 minutos", "alarme 14:30", "cronômetro" funcionam; notificação sonora/visual | Testar cada comando | ✅ **DONE** |
| 6 | Barge-in real | Orion fala → usuário fala → Orion para instantaneamente e processa nova fala | Orion lendo texto longo → interromper → processa interrupção | ✅ **DONE** (pipeline notifica `orion_comecou_falar/parou_falar`, VAD threshold reduzido durante fala, callback `ao_barge_in` para `boca.parar()`) |
| 7 | Embeddings + busca semântica | `memoria.buscar_semantica("python")` retorna trechos relevantes mesmo sem palavras exatas | Consultar histórico com sinonímia | ✅ **DONE** (modelo multilingue 384 dims, FAISS IP, filtro por falante, score de similaridade) |
| 8 | Memória longa (RAG) | Fatos persistidos entre sessões: "meu nome é X", "gosto de Y" → na próxima sessão Orion sabe | Reiniciar Orion, perguntar "qual meu nome?" → acerta | ✅ **DONE** (FAISS + metadados salvos em `conversas/faiss.index` + `faiss_meta.json`, carregados no init) |

---

## Ordem de Execução

1. **Pipeline V2** (base para tudo) ✅
2. **Porcupine** (wake word nativa) 🔄
3. **Vosk** (STT offline) ✅
4. **Skill Timer** (nova funcionalidade) ✅
5. **Barge-in** (UX crítico) ✅
6. **Embeddings** (base para RAG) ✅
7. **Memória RAG** (persistência cross-sessão) ✅

---

## Próxima Ação
**Item 2: Porcupine é OPCIONAL — descobrimos em 30/11 que o gancho do wake
word nunca dispara no pipeline atual** (o STT Vosk transcreve tudo em
streaming e a checagem de wake word fica depois de um `continue`). Na
prática o assistente já entende "Orion, que horas são" sem wake word,
porque as habilidades casam por palavra-chave. Para ter wake word nativa
de verdade:

1. Criar conta gratuita em https://console.picovoice.ai/
2. Criar wake word personalizada "Orion" (ou usar built-in)
3. Obter Access Key
4. Rodar: `python scripts/configurar_porcupine.py` e colar a Access Key
5. **E mover a checagem de wake word para antes do `continue` do Vosk**
   em `orion/ouvidos_v2.py` (senão ela continua sendo código morto)

---

## Rodada de 30/11 (véspera da entrega) — bugs de demo corrigidos

| Bug | Causa | Correção | Teste |
|-----|-------|----------|-------|
| "Hoje é **Monday**, 30 de **November**" | `strftime('%A'/'%B')` com locale C na skill nova, que sombreava `habilidades/hora.py` | skill reusa as listas em português | `TesteSkillsDoRegistry` |
| "**Orion,** abre a calculadora" não fazia nada | habilidades comparam a PRIMEIRA palavra; "orion," ocupava o lugar | `tirar_o_chamado()` no roteador | `TesteChamadoPeloNome` |
| App abortava ao fechar (`exit=134`) | thread da câmera presa no OpenCV, câmera solta sem join | `Camera.parar()` com Event + join, chamado em `Assistente.encerrar()` | smoke + execução real |
| Programa aberto segurava o terminal | `subprocess.Popen` herdava stdout | `DEVNULL` + `start_new_session` | manual |
| "cria um script que soma **dois** números" virava "E aí, chefe" | skills casavam pedaço de palavra ("d**oi**s" ⊃ "oi") | comparação por palavra inteira no `SkillBase.sabe_executar` | `TesteSkillsNaoRoubamComando` |
| "o que é polimorfismo **em uma** frase?" virava previsão do tempo | skill de clima aceitava qualquer frase com "em/na/no/para" | palavra de clima passou a ser obrigatória | `TesteSkillClima` |
| "anota aí: X" guardava "aí: X" | extração pegava o enchimento da fala | limpa conectivos no começo | manual |
| Gemini esquecia a conversa | `GeminiCerebro` ignorava o `historico` (só a Agnes usava) | monta a conversa em `user`/`model` | teste ao vivo |
| RAG escrito e nunca lido | `buscar_semantica()` existia, ninguém chamava | `Memoria.historico_com_lembrancas()` alimenta o cérebro | `TesteMemoria` |
| Wake word inalcançável | checagem ficava depois do `continue` do Vosk | movida para antes do STT | — |
| openWakeWord quebrado | API da lib mudou; modelo nunca carregava | removido (só Porcupine) | — |
| 8 imports e 4 métodos sem uso | sobras de refatoração | removidos | varredura AST |

---

## Limpeza de 30/11 (código para entrega)

Varredura automática de imports e definições sem uso:

| Removido | Onde |
|---|---|
| `SkillBase.get_ajuda`, `SkillRegistry.executar_por_nome` | `_skills_core.py` |
| `Boca.variantes_disponiveis` | `boca.py` |
| `Assistente.aguardando_nome`, `OuvidosV2.orion_falando` | propriedades nunca lidas |
| `VoskSTT.get_partial`, `reset_stream` | `stt.py` (streaming parcial não usado) |
| `SimplePhraseWakeWord`, `OpenWakeWord` | `wakeword.py` (208 → 141 linhas) |
| imports: `json`, `os`, `time`, `tempfile`, `threading`, `Path`, `Callable`, `Optional`, `np`, `ImageFilter`, `List`, `sys` | vários arquivos |

Resultado: 0 import sem uso, 0 função órfã. `python -m compileall` limpo.
