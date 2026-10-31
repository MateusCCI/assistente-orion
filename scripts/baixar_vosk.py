#!/usr/bin/env python3
"""Download do modelo Vosk PT-BR para STT offline.

Modelo: https://alphacephei.com/vosk/models
"""
import os
import sys
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-pt-0.3.zip"
MODEL_DIR = Path(__file__).parent / "models" / "vosk-model-pt-br"

def download_with_progress(url: str, dest: Path):
    """Download com barra de progresso simples."""
    def reporthook(block_num, block_size, total_size):
        downloaded = block_num * block_size
        if total_size > 0:
            percent = min(100, downloaded * 100 // total_size)
            bar = "█" * (percent // 2) + "░" * (50 - percent // 2)
            sys.stdout.write(f"\r  [{bar}] {percent}% ({downloaded//1024//1024}MB/{total_size//1024//1024}MB)")
            sys.stdout.flush()
    
    print(f"Baixando de {url}...")
    urlretrieve(url, dest, reporthook)
    print()  # nova linha

def main():
    print("=== Download Modelo Vosk PT-BR ===\n")
    
    MODEL_DIR.parent.mkdir(parents=True, exist_ok=True)
    
    if MODEL_DIR.exists():
        print(f"✅ Modelo já existe em {MODEL_DIR}")
        resposta = input("Baixar novamente? (s/N): ").strip().lower()
        if resposta != 's':
            return
    
    zip_path = MODEL_DIR.parent / "vosk-model-small-pt-0.3.zip"
    
    try:
        download_with_progress(MODEL_URL, zip_path)
        
        print("Extraindo...")
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(MODEL_DIR.parent)
        
        # Renomeia pasta extraída se necessário
        extracted = MODEL_DIR.parent / "vosk-model-small-pt-0.3"
        if extracted.exists() and extracted != MODEL_DIR:
            if MODEL_DIR.exists():
                import shutil
                shutil.rmtree(MODEL_DIR)
            extracted.rename(MODEL_DIR)
        
        zip_path.unlink()  # remove zip
        
        print(f"\n✅ Modelo instalado em {MODEL_DIR}")
        print("\nPara usar, adicione no .env:")
        print(f"  VOSK_MODEL_PATH={MODEL_DIR}")
        print("\nReinicie o Orion: python main.py")
        
    except Exception as e:
        print(f"\n❌ Erro: {e}")
        if zip_path.exists():
            zip_path.unlink()

if __name__ == "__main__":
    main()