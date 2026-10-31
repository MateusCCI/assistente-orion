# LOOP DE MELHORIAS - IT 1

## Critérios de Aceite por Item

| # | Item | Critério de Aceite | Verificação | Status |
|---|------|-------------------|-------------|--------|
| 1 | Pipeline V2 ativo | `main.py` usa `OuvidosV2`; microfone real capta, VAD segmenta, STT transcreve, wake word dispara | Rodar `python main.py`, falar "Orion que horas são" → responde | ✅ **DONE** |
| 2 | Porcupine wake word | Access key configurada; "Orion" acorda o assistente sem frase-senha | Falar "Orion" → LED/reator muda cor, pronto pra comando | 🔄 **EM ANDAMENTO** |
| 3 | Vosk PT-BR | Modelo baixado em `models/vosk-model-pt-br`; STT offline funciona sem internet | Desligar net, falar → transcreve | ✅ **DONE** (modelo baixado, `VOSK_MODEL_PATH` no .env, `criar_stt('vosk')` funciona) |
| 4 | Skill Timer/Alarme | "timer 5 minutos", "alarme 14:30", "cronômetro" funcionam; notificação sonora/visual | Testar cada comando | ✅ **DONE** |
| 6 | Barge-in real | Orion fala → usuário fala → Orion para instantaneamente e processa nova fala | Orion lendo texto longo → interromper → processa interrupção | ✅ **DONE** (pipeline notifica `orion_comecou_falar/parou_falar`, VAD threshold reduzido durante fala, callback `ao_barge_in` para `boca.parar()`) |
| 7 | Embeddings + busca semântica | `memoria.buscar_semantica("python")` retorna trechos relevantes mesmo sem palavras exatas | Consultar histórico com sinonímia | ✅ **DONE** (modelo multilingue 384 dims, FAISS IP, filtro por falante, score de similaridade) |
| 8 | Memória longa (RAG) | Fatos persistidos entre sessões: "meu nome é X", "gosto de Y" → na próxima sessão Orion sabe | Reiniciar Orion, perguntar "qual meu nome?" → acerta | ⏳ PENDENTE |

---

## Ordem de Execução

1. **Pipeline V2** (base para tudo) ✅
2. **Porcupine** (wake word nativa) 🔄
3. **Vosk** (STT offline) ✅
4. **Skill Timer** (nova funcionalidade) ✅
5. **Barge-in** (UX crítico) ✅
6. **Embeddings** (base para RAG) ✅
7. **Memória RAG** (persistência cross-sessão)

---

## Próxima Ação
**Item 8: Memória Longa (RAG) - Persistência Cross-Sessão**

Passos:
1. Persistir índice FAISS + metadados em disco (carregar na inicialização)
2. Implementar `Memoria.carregar_indice()` e `Memoria.salvar_indice()`
3. Chamar `salvar_indice()` em `registrar_no_diario()` e `carregar_indice()` no `__init__`
4. Testar: reiniciar Orion, perguntar "o que eu gosto?" → deve responder baseado no histórico anterior
5. Opcional: adicionar resumo automático de sessões longas (summarization)