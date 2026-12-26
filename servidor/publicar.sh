#!/usr/bin/env bash
# Publica a API quando a CI passa. Roda no servidor, de tempos em tempos (tino-publicar.timer).
#
# É o servidor que pergunta ao GitHub, então o GitHub não guarda nenhuma chave para entrar aqui.
# Se a versão nova não subir, volta para a anterior e espera um commit novo.
set -euo pipefail

CI=${CI:-https://api.github.com/repos/gui-rubim/tino-sistema-de-vendas/actions/workflows/ci.yml/runs}

# Com && porque o "set -e" não vale dentro de um if.
subir() {
  git checkout --quiet --detach "$1" &&
    VERSAO=$1 docker compose -f compose.producao.yaml up -d --build --wait "${@:2}"
}

publicar() {
  cd "$(dirname "$(readlink -f "$0")")/.."
  exec 9>.git/publicar.lock
  flock -n 9 || exit 0

  # Só envios para a main: quem abre um pull request de fora não publica nada.
  local novo atual
  novo=$(curl -fsS --max-time 20 "$CI?branch=main&event=push&status=success&per_page=1" |
    jq -er '.workflow_runs[0].head_sha')
  atual=$(cat .git/publicado 2>/dev/null || git rev-parse HEAD)
  if grep -qsFx "$novo" .git/publicado .git/recusado; then
    exit 0
  fi

  git fetch --quiet origin main
  git merge-base --is-ancestor "$novo" origin/main
  if ! git merge-base --is-ancestor "$atual" "$novo"; then
    echo "O que está no ar é mais novo que $novo. Nada a fazer."
    exit 0
  fi

  echo "Publicando $novo."
  if subir "$novo"; then
    echo "$novo" >.git/publicado
    echo "No ar."
    # As imagens antigas, só deste projeto.
    docker image prune --force --filter label=com.docker.compose.project=tino-producao >/dev/null
    exit 0
  fi

  echo "$novo" >.git/recusado
  echo "$novo não subiu. Voltando para $atual."
  # Sem mexer no banco: a versão antiga não conhece uma migração que a nova já tenha aplicado.
  subir "$atual" --no-deps api
  exit 1
}

# Tudo em função, que sempre termina com exit: o próprio arquivo muda no meio, quando o git troca
# de versão, e o bash não pode continuar lendo dele.
publicar
