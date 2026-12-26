#!/usr/bin/env bash
# Pergunta a conta do ConnectLife e os cômodos, e guarda em conta.env, que fica fora do git.
set -euo pipefail
cd "$(dirname "$0")"

read -rp "E-mail do ConnectLife: " email
IFS= read -rsp "Senha do ConnectLife (não aparece na tela): " senha
echo
read -rp "Cômodos, separados por ponto e vírgula, começando por onde o ar está agora: " comodos

umask 077
printf 'CONNECTLIFE_EMAIL=%s\nCONNECTLIFE_PASSWORD=%s\nAIR_ROOMS=%s\n' "$email" "$senha" "$comodos" > conta.env
chmod 600 conta.env
echo "Pronto. Agora rode: docker compose up -d --build"
