#!/usr/bin/env bash
# Faz o Caddy que já roda nesta máquina atender também o endereço do app.
#
#   ./proxy/publicar.sh ar.exemplo.com nome-do-container-do-caddy
#   ./proxy/publicar.sh --desfazer nome-do-container-do-caddy
#
# Só recria o container do Caddy, com a mesma imagem. Nada muda nos arquivos do outro projeto, então
# rode de novo depois de cada atualização dele.
set -euo pipefail
aqui="$(cd "$(dirname "$0")" && pwd)"

if [ $# -ne 2 ]; then sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 1; fi
dominio="$1"
container="$2"

rotulo() { docker inspect -f "{{index .Config.Labels \"com.docker.compose.$1\"}}" "$container"; }
servico="$(rotulo service)"
projeto="$(rotulo project)"
pasta="$(rotulo project.working_dir)"
imagem="$(docker inspect -f '{{.Config.Image}}' "$container")"
if [ "$servico" != caddy ]; then echo "O serviço do container se chama '$servico', e não 'caddy'." >&2; exit 1; fi

# O arquivo do outro projeto, sem a nossa camada, que pode estar lá de uma execução anterior
base=()
IFS=, read -ra arquivos <<< "$(rotulo project.config_files)"
for arquivo in "${arquivos[@]}"; do
  if [ "$arquivo" != "$aqui/compose.yaml" ]; then base+=(-f "$arquivo"); fi
done

# A versão que já está rodando, para o compose não trocar a imagem
export DZ_VERSION="${imagem##*:}"
export AIR_PROXY_DIR="$aqui"
subir() { docker compose --project-directory "$pasta" -p "$projeto" "$@" up -d --no-deps --no-build --pull never --wait caddy; }

if [ "$dominio" = --desfazer ]; then
  subir "${base[@]}"
  echo "Pronto. O Caddy voltou a atender só o que atendia antes."
  exit 0
fi

if ! docker exec "$container" wget -qO- http://air-hisense:8000/api/health > /dev/null; then
  echo "O Caddy não alcança o app. Confira se ele está ligado e na mesma rede: docker compose ps" >&2
  exit 1
fi

export AIR_DOMAIN="$dominio"
echo "Conferindo a configuração, sem mudar nada..."
# As variáveis do container atual (o domínio que ele já atende) passam direto, sem aparecer na tela
docker run --rm --env-file <(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$container" | grep -v '^$') \
  -e AIR_DOMAIN -v "$aqui:/etc/caddy/air:ro" --network none "$imagem" \
  caddy validate --config /etc/caddy/air/Caddyfile --adapter caddyfile > /dev/null 2>&1 ||
  { echo "A configuração não passou. Nada mudou." >&2; exit 1; }

echo "Recriando o Caddy. Os sites dele ficam alguns segundos fora do ar..."
if ! subir "${base[@]}" -f "$aqui/compose.yaml"; then
  echo "Não subiu. Voltando ao que era antes..." >&2
  subir "${base[@]}"
  exit 1
fi
echo "Pronto. Abra https://$dominio daqui a um minuto, que é o tempo de emitir o certificado."
