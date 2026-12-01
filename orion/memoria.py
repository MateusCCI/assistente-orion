"""Memória do Orion: lembra da conversa atual e guarda tudo no diário.

Duas responsabilidades separadas de propósito:
1. O histórico da SESSÃO (só enquanto o programa roda);
2. O DIÁRIO em disco (conversas salvas com data e hora, um arquivo por dia).
3. Busca semântica via embeddings (RAG local).
"""
import json
import threading
from datetime import datetime
from pathlib import Path
from typing import List, Optional

try:
    import faiss
    import numpy as np
    from sentence_transformers import SentenceTransformer
    EMBEDDINGS_AVAILABLE = True
except ImportError:
    faiss = None
    np = None
    SentenceTransformer = None
    EMBEDDINGS_AVAILABLE = False


class Registro:
    """Uma única fala guardada: quem falou, o que falou e quando."""

    def __init__(self, falante: str, texto: str):
        self.__momento = datetime.now()
        self.__falante = falante
        self.__texto = texto

    @property
    def falante(self) -> str:
        return self.__falante

    @property
    def texto(self) -> str:
        return self.__texto

    def para_dict(self) -> dict:
        """Converte o registro pra formato que o JSON entende guardar."""
        return {
            "data_e_hora": self.__momento.isoformat(timespec="seconds"),
            "falante": self.__falante,
            "texto": self.__texto,
        }


class Memoria:
    """Encapsula o histórico, o diário e busca semântica (RAG).

    Quem usa a Memoria não sabe COMO ela guarda as coisas — essa é a
    ideia do encapsulamento. Se um dia o diário trocar de JSON pra
    banco de dados, nenhuma outra classe muda.
    """

    def __init__(self, pasta: Path, inicializar_embeddings: bool = True):
        self.__historico: list[Registro] = []
        self.__pasta = pasta
        self.__pasta.mkdir(parents=True, exist_ok=True)

        # Vector store para busca semântica (RAG)
        self.__modelo_embeddings = None
        self.__index = None
        self.__textos_indexados: list[str] = []
        self.__metadados: list[dict] = []
        self.__lock = threading.Lock()
        self.__embeddings_inicializados = False

        if inicializar_embeddings:
            self.__inicializar_embeddings_lazy()

    def __inicializar_embeddings_lazy(self) -> None:
        """Inicializa modelo de embeddings e índice FAISS (lazy)."""
        if not EMBEDDINGS_AVAILABLE:
            return

        try:
            # Modelo leve e rápido para português: paraphrase-multilingual-MiniLM-L12-v2
            self.__modelo_embeddings = SentenceTransformer(
                'paraphrase-multilingual-MiniLM-L12-v2'
            )
            dim = self.__modelo_embeddings.get_embedding_dimension()
            self.__index = faiss.IndexFlatIP(dim)  # Inner product (cosine similarity)
            self.__embeddings_inicializados = True
            
            # Tenta carregar índice existente
            self.__carregar_indice()
        except Exception:
            self.__modelo_embeddings = None
            self.__index = None

    def __caminho_indice(self) -> Path:
        return self.__pasta / "faiss.index"

    def __caminho_metadados(self) -> Path:
        return self.__pasta / "faiss_meta.json"

    def salvar_indice(self) -> None:
        """Salva índice FAISS e metadados em disco (thread-safe)."""
        if self.__index is None or not EMBEDDINGS_AVAILABLE:
            return
        try:
            with self.__lock:
                faiss.write_index(self.__index, str(self.__caminho_indice()))
                meta = {
                    "textos": self.__textos_indexados,
                    "metadados": self.__metadados,
                }
                self.__caminho_metadados().write_text(
                    json.dumps(meta, ensure_ascii=False, indent=2),
                    encoding="utf-8"
                )
        except Exception:
            pass

    def __carregar_indice(self) -> None:
        """Carrega índice FAISS e metadados do disco (thread-safe)."""
        if not EMBEDDINGS_AVAILABLE:
            return
        try:
            caminho_idx = self.__caminho_indice()
            caminho_meta = self.__caminho_metadados()
            if not caminho_idx.exists() or not caminho_meta.exists():
                return
            with self.__lock:
                self.__index = faiss.read_index(str(caminho_idx))
                meta = json.loads(caminho_meta.read_text(encoding="utf-8"))
                self.__textos_indexados = meta.get("textos", [])
                self.__metadados = meta.get("metadados", [])
        except Exception:
            # Se falhar, começa com índice vazio
            self.__textos_indexados = []
            self.__metadados = []

    def _adicionar_ao_indice(self, texto: str, metadata: dict) -> None:
        """Adiciona um texto ao índice vetorial (thread-safe)."""
        if self.__modelo_embeddings is None or self.__index is None:
            return

        try:
            embedding = self.__modelo_embeddings.encode([texto], normalize_embeddings=True)
            with self.__lock:
                self.__index.add(embedding.astype('float32'))
                self.__textos_indexados.append(texto)
                self.__metadados.append(metadata)
        except Exception:
            pass  # Falha silenciosa pra não quebrar o fluxo principal

    def buscar_semantica(self, query: str, k: int = 5, filtro_falante: Optional[str] = None) -> List[dict]:
        """Busca semântica no histórico e diário.

        Args:
            query: Texto da busca (ex: "o que falamos sobre python")
            k: Número de resultados
            filtro_falante: Opcional, filtra por quem falou

        Returns:
            Lista de dicts com: texto, falante, score, timestamp
        """
        if self.__modelo_embeddings is None or self.__index is None:
            return []

        if self.__index.ntotal == 0:
            return []

        try:
            query_emb = self.__modelo_embeddings.encode([query], normalize_embeddings=True)
            scores, indices = self.__index.search(
                query_emb.astype('float32'), min(k * 2, self.__index.ntotal)
            )

            resultados = []
            for score, idx in zip(scores[0], indices[0]):
                if idx < 0 or idx >= len(self.__textos_indexados):
                    continue
                if filtro_falante and self.__metadados[idx].get('falante') != filtro_falante:
                    continue
                resultados.append({
                    'texto': self.__textos_indexados[idx],
                    'falante': self.__metadados[idx].get('falante', '?'),
                    'score': float(score),
                    'timestamp': self.__metadados[idx].get('timestamp', ''),
                })
                if len(resultados) >= k:
                    break
            return resultados
        except Exception:
            return []

    @property
    def historico(self) -> list[dict]:
        """Cópia do histórico no formato que o Cérebro entende."""
        return [
            {"quem": r.falante, "texto": r.texto}
            for r in self.__historico
        ]

    def historico_com_lembrancas(self, pergunta: str, k: int = 3) -> list[dict]:
        """Histórico da sessão + o que já foi dito em conversas antigas (RAG).

        É isso que faz o Orion lembrar entre sessões: o diário é indexado
        por embeddings, e aqui os trechos mais parecidos com a pergunta
        voltam como a primeira fala — rotulada, pra ninguém achar que foi
        dita agora.
        """
        da_sessao = {r.texto for r in self.__historico}
        antigas = [
            item for item in self.buscar_semantica(pergunta, k=k * 2)
            if item["texto"] not in da_sessao
        ][:k]
        if not antigas:
            return self.historico
        resumo = "; ".join(
            f"{item['falante']} disse: {item['texto']}" for item in antigas
        )
        return [{
            "quem": "sistema",
            "texto": f"Lembranças de conversas antigas (podem estar desatualizadas): {resumo}",
        }] + self.historico

    def lembrar(self, falante: str, texto: str) -> None:
        """Guarda uma fala na memória da sessão e no diário."""
        registro = Registro(falante, texto)
        self.__historico.append(registro)

        # Indexa para busca semântica
        self._adicionar_ao_indice(texto, {
            'falante': falante,
            'timestamp': registro._Registro__momento.isoformat(timespec="seconds"),
        })

    def registrar_no_diario(self) -> Path:
        """Escreve o diário do dia: um JSON com data e hora de cada fala."""
        if not self.__historico:
            return self.__arquivo_do_dia()

        arquivo = self.__arquivo_do_dia()
        falas = []
        if arquivo.exists():
            try:
                falas = json.loads(arquivo.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                falas = []

        falas.extend(r.para_dict() for r in self.__historico)
        arquivo.write_text(
            json.dumps(falas, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self.__historico.clear()
        
        # Persistir índice vetorial para cross-sessão
        self.salvar_indice()
        return arquivo

    def __arquivo_do_dia(self) -> Path:
        """Cada dia tem seu arquivo: conversas/2026-10-20.json."""
        hoje = datetime.now().strftime("%Y-%m-%d")
        return self.__pasta / f"{hoje}.json"
