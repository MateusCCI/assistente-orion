# Critérios de aceite — Orion (requisitos do professor)

Entrega: **30/11/2026** · Apresentação: **01/12/2026**

Cada requisito tem prova objetiva. O que é automático está marcado com ✅;
o que depende de hardware/ humano está marcado como **manual**.

## 1. Reconhecimento facial, visitante e retorno pelo nome

| Requisito | Onde está implementado | Prova automatizada | Prova manual |
|---|---|---|---|
| Dono é reconhecido e chamado pelo nome | `orion/visao.py` (`VisaoOpenCV`), `orion/assistente.py` (`verificar_presenca`) | ✅ `testa_dono_reconhecido_pela_camera_e_chamado_pelo_nome` | Ligar `python main.py`, posicionar o dono na câmera |
| Pessoa desconhecida tem o nome perguntado | `Assistente.verificar_presenca()` | ✅ `testa_visitante_e_cadastrado_com_foto_discreta` | Outra pessoa na frente da câmera |
| Foto é tirada do frame atual e salva sem perceber | `Assistente.__cadastrar_visitante()` + `BancoDePessoas.adicionar()` | ✅ `testa_visitante_e_cadastrado_com_foto_discreta` verifica arquivo `.pgm` | Conferir `pessoas/<nome>/*.pgm` |
| No retorno, a pessoa é reconhecida pelo nome | LBPH é retreinado ao cadastrar/reforçar | ✅ `testa_visitante_volta_e_e_reconhecido` | Visitante sai e volta |
| Visitante não herda a sessão do dono | `Assistente.verificar_presenca()` revoga `__liberado` ao trocar de pessoa | ✅ `testa_visitante_nao_herda_sessao_do_dono` | Dono libera → visitante aparece → pede comando |

## 2. Áudio + janela de texto

| Requisito | Onde está implementado | Prova |
|---|---|---|
| Escutar e responder por voz | `orion/ouvidos_v2.py` (VAD → STT), `orion/boca.py` (TTS), `Assistente.__falar()` | Manual: falar e ouvir resposta |
| Voz não lê textão | `Assistente.__falar()` + `__resumir_para_fala()` | ✅ fala com no máximo 2 frases; tela mostra completa |
| Teste isolado de voz | `main.py --testar-voz` | ✅ `smoke_janela.py` + manual com micro |
| Dono libera pelo rosto sem senha | `Assistente.verificar_presenca()` + `BancoDePessoas.eh_dono()` | ✅ `testa_dono_reconhecido_pelo_rosto_libera_sem_senha` |
| Frase-senha persiste sem câmera | `Assistente.processar()` | ✅ `testa_rosto_libera_e_senha_persiste_fora_da_camera` |
| Visitante identificado usa ações públicas | `publico=True` + `Roteador.eh_publico()` | ✅ `testa_visitante_conversa_mas_comando_confidencial_e_negado` |
| Visitante não libera modo dono com a senha | `Assistente.processar()` | ✅ `testa_visitante_nao_libera_com_frase_do_dono` |
| Janela para digitar e ver respostas | `orion/interface.py`: campo de texto, botão `ENVIAR`, painel `CANAL DE COMUNICAÇÃO` | ✅ `smoke_janela.py` abre a interface |
| Interface nunca congela | `Assistente` processa em thread; `InterfaceOrion` consome eventos por fila | ✅ suíte completa + `smoke_janela.py` |
| Diagnóstico de voz | Painel `DIAGNÓSTICO DE VOZ`: mostra estado da transcrição e frase reconhecida antes da resposta | ✅ `smoke_janela.py` + `TesteDiagnosticoDeVoz` |
| Sessão facial persistente | Rosto libera e mantém até travar/despedir/desligar câmera ou 2 min sem ver o dono | ✅ `testa_sessao_facial_expira_em_dois_minutos` |
| Sem spam de reconhecimento | Aviso “Rosto reconhecido” só na transição | ✅ `testa_nao_repete_aviso_de_rosto_reconhecido` |

Observação honesta: a fala real **não é provada por teste automático** porque depende de microfone, som e voz humana. O teste automatizado prova a lógica com peças falsas (injeção de dependência).

## 3. Programas, pesquisa, scripts e permissão do dono

| Requisito | Onde está implementado | Prova |
|---|---|---|
| Abrir programas | `orion/habilidades/abrir.py` (`AbrirCoisa`) | ✅ testes de reconhecimento/ execução |
| Pesquisar na internet | `orion/habilidades/pesquisa.py` (`Pesquisar`) | ✅ busca fake, região Brasil, erro sem resultado e consulta simplificada |
| Cotação e clima por API | `habilidades/cotacao.py` e `skills/clima.py` | ✅ testes com clientes falsos; APIs reais validadas manualmente |
| Criar scripts Python/ JavaScript/ Java/ TS | `orion/habilidades/scripts.py` (`CriarScript`) | ✅ gravação de `.py`; extensões suportadas |
| Rodar scripts | `RodarScript` | ✅ execução de `.py` |
| Só o dono executa essas ações | `Assistente.__responder_com_autorizacao()` | ✅ `testa_visitante_conversa_mas_comando_e_negado` |
| Bloqueio por voz e texto na tela | Resposta falada + evento `bloqueio` + tag vermelha na conversa | ✅ teste de evento e mensagem |
| Senha não aceita pedaço | `ReconhecedorSenha` exige os tokens da frase | ✅ `testa_senha_nao_aceita_pedaco` |

Manual para apresentação: dono diz a frase do `.env` → comando passa. Visitante pede comando → recusa na voz e no painel.

## 4. Python + POO

| Conceito | Onde mostrar |
|---|---|
| Abstração com ABC | `Cerebro`, `Habilidade`, `Boca`, `Visao`, `ReconhecedorDono`, `ObservadorDoOrion` |
| Herança | cérebros, habilidades, bocas, reconhecedores |
| Polimorfismo | `Roteador` chama `habilidade.executar()` sem conhecer a habilidade |
| Encapsulamento | `BancoDePessoas`, `Memoria`, `MedidorRecurso`, `ReatorJarvis` |
| Composição e injeção de dependência | `Assistente` montado por `main.py` e pelos testes |
| Strategy | `ReconhecedorSenha` / `ReconhecedorAberto` |
| Chain of Responsibility | `CerebroEmCascata` |
| Observer | `InterfaceOrion.ao_evento()` |
| Factory | `criar_cerebro`, `criar_boca`, `criar_visão` |

## 5. Interface e painel obrigatório

| Requisito | Onde está | Pro |
|---|---|---|
| Percentual de CPU e memória na tela | `MedidorRecurso` no painel direito | ✅ `smoke_janela.py` valida valores |
| Botão ativar/desativar microfone | `MICROFONE` + `Assistente.alternar_microfone()` | ✅ presença do botão; manual para áudio real |
| Botão ativar/desativar câmera | `CÂMERA` + `Assistente.alternar_camera()` | ✅ `testa_botao_camera_solta_hardware_e_religa` |
| Símbolo animado estilo JARVIS | `ReatorJarvis` no painel esquerdo | ✅ `smoke_janela.py` verifica itens desenhados |

Estado da validação automática: **58 testes unitários** + teste de janela.