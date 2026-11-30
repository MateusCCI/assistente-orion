#!/usr/bin/env python3
"""Helper para configurar Porcupine Wake Word.

1. Acesse https://console.picovoice.ai/
2. Crie conta gratuita (até 3 wake words)
3. No dashboard: "Wake Words" -> "Create Wake Word"
4. Digite "Orion" (ou "Ôrion") -> escolha idioma Portuguese
5. Treine e baixe o arquivo .ppn
6. Copie a Access Key do perfil
7. Rode este script para configurar
"""
import os
import sys
from pathlib import Path

def main():
    print("=== Configuração Porcupine Wake Word ===\n")
    
    # Verifica se já tem access key
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        with open(env_path) as f:
            content = f.read()
            if "PORCUPINE_ACCESS_KEY" in content:
                print("✅ PORCUPINE_ACCESS_KEY já configurada no .env")
                return

    print("Passos:")
    print("1. Acesse https://console.picovoice.ai/")
    print("2. Crie conta gratuita (até 3 wake words pessoais)")
    print("3. No dashboard: 'Wake Words' -> 'Create Wake Word'")
    print("4. Digite 'Orion' -> idioma Portuguese (Brazil)")
    print("5. Treine e baixe o arquivo .ppn (opcional, usa built-in)")
    print("6. Copie a Access Key do perfil (ícone de usuário -> AccessKey)\n")
    
    access_key = input("Cole sua Access Key aqui: ").strip()
    
    if not access_key:
        print("❌ Access Key vazia, abortando.")
        return
    
    # Adiciona ao .env
    with open(env_path, "a") as f:
        f.write(f"\nPORCUPINE_ACCESS_KEY={access_key}\n")
    
    print(f"\n✅ Access Key salva em {env_path}")
    print("Reinicie o Orion para ativar: python main.py")

if __name__ == "__main__":
    main()