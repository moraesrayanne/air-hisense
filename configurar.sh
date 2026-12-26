#!/usr/bin/env bash
# Pergunta a conta do ConnectLife, os cômodos e a rede do proxy. As respostas ficam fora do git.
# Rode de novo quando quiser mudar algo. Quem já tem conta.env pode manter o que está lá.
set -euo pipefail
cd "$(dirname "$0")"
umask 077

conta() {
  read -rp "E-mail do ConnectLife: " email
  IFS= read -rsp "Senha do ConnectLife (não aparece na tela): " senha
  echo
  read -rp "Cômodos, separados por vírgula, começando por onde o ar está agora: " comodos
  printf 'CONNECTLIFE_EMAIL=%s\nCONNECTLIFE_PASSWORD=%s\nAIR_ROOMS=%s\n' "$email" "$senha" "$comodos" > conta.env
  chmod 600 conta.env
}

if [ -f conta.env ]; then
  read -rp "A conta do ConnectLife já está configurada. Trocar? [s/N] " trocar
  if [[ $trocar == [sS]* ]]; then conta; fi
else
  conta
fi

read -rp "Rede do Docker onde está o proxy: " rede
if ! docker network inspect "$rede" > /dev/null 2>&1; then
  echo "Não encontrei a rede '$rede'. Veja os nomes com: docker network ls" >&2
  exit 1
fi
printf 'EDGE_NETWORK=%s\n' "$rede" > .env
echo "Pronto. Agora rode: docker compose up -d --build"
