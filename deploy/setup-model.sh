#!/usr/bin/env bash
# Pré-installation du modèle IA local (Ollama + Qwen depuis Hugging Face).
# Lancé par install.sh ; peut aussi être relancé seul : sudo bash deploy/setup-model.sh
#
# Variables facultatives :
#   MODEL_REPO   dépôt Hugging Face (défaut : Qwen/Qwen3.8-Flash-Next)
#   MODEL_QUANT  quantification GGUF (défaut : Q4_K_M, bon compromis pour 16 Go de RAM)
#   MODEL_ALIAS  nom du modèle dans Ollama (défaut : qwen-local, celui lu dans .env)
#   HF_TOKEN     jeton Hugging Face si le dépôt est restreint
#   APP_ENV      fichier .env de l'application (défaut : /opt/pronote-plus/.env)
set -euo pipefail

MODEL_REPO="${MODEL_REPO:-Qwen/Qwen3.8-Flash-Next}"
MODEL_QUANT="${MODEL_QUANT:-Q4_K_M}"
MODEL_ALIAS="${MODEL_ALIAS:-qwen-local}"
APP_ENV="${APP_ENV:-/opt/pronote-plus/.env}"
WORK=/opt/models
CTX=8192

log() { echo ">> $*"; }
warn() { echo "!! $*" >&2; }

# 1. Mémoire : prévenir si la machine est juste
RAM_GB=$(awk '/MemTotal/ {printf "%d", $2/1024/1024}' /proc/meminfo)
log "RAM détectée : ${RAM_GB} Go"
if [ "$RAM_GB" -lt 12 ]; then
  warn "Moins de 12 Go de RAM : le modèle risque de ne pas tenir. Gemini restera utilisé en secours (AI_PROVIDER=auto)."
fi
if ! swapon --show | grep -q .; then
  log "Aucun swap : création d'un swap de 8 Go pour absorber les pics de chargement"
  if [ ! -f /swapfile ]; then
    fallocate -l 8G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null
    grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  fi
  swapon /swapfile || warn "Activation du swap impossible (conteneur ?), on continue."
fi

# 2. Ollama
if ! command -v ollama >/dev/null 2>&1; then
  log "Installation d'Ollama"
  apt-get install -y curl zstd >/dev/null
  curl -fsSL https://ollama.com/install.sh | sh
fi
systemctl enable --now ollama >/dev/null 2>&1 || true
for _ in $(seq 1 30); do curl -fs http://127.0.0.1:11434/api/version >/dev/null && break; sleep 1; done
curl -fs http://127.0.0.1:11434/api/version >/dev/null || { warn "Ollama ne répond pas sur 127.0.0.1:11434"; exit 1; }

# Limiter Ollama à un seul modèle et une requête à la fois (16 Go de RAM, ~16 élèves)
mkdir -p /etc/systemd/system/ollama.service.d
cat > /etc/systemd/system/ollama.service.d/pronote.conf <<'EOF'
[Service]
Environment=OLLAMA_HOST=127.0.0.1:11434
Environment=OLLAMA_MAX_LOADED_MODELS=1
Environment=OLLAMA_NUM_PARALLEL=1
Environment=OLLAMA_KEEP_ALIVE=30m
EOF
systemctl daemon-reload && systemctl restart ollama
sleep 2

make_alias() { # $1 = source (modèle Ollama ou fichier .gguf)
  mkdir -p "$WORK"
  cat > "$WORK/Modelfile" <<EOF
FROM $1
PARAMETER num_ctx $CTX
PARAMETER temperature 0.4
EOF
  ollama create "$MODEL_ALIAS" -f "$WORK/Modelfile"
}

# 3. Téléchargement : d'abord un GGUF déjà publié, sinon conversion depuis les poids d'origine
SOURCE=""
for candidate in "hf.co/${MODEL_REPO}-GGUF:${MODEL_QUANT}" "hf.co/${MODEL_REPO}:${MODEL_QUANT}"; do
  log "Essai : ollama pull $candidate"
  if ollama pull "$candidate"; then SOURCE="$candidate"; break; fi
done

if [ -z "$SOURCE" ]; then
  log "Pas de GGUF publié : téléchargement des poids et conversion avec llama.cpp (long, ~30-60 min)"
  apt-get install -y git build-essential cmake python3-venv >/dev/null
  mkdir -p "$WORK" && cd "$WORK"
  [ -d llama.cpp ] || git clone --depth 1 https://github.com/ggml-org/llama.cpp
  python3 -m venv "$WORK/.venv"
  "$WORK/.venv/bin/pip" install -q --upgrade pip
  "$WORK/.venv/bin/pip" install -q -r llama.cpp/requirements/requirements-convert_hf_to_gguf.txt huggingface_hub
  NAME=$(basename "$MODEL_REPO")
  "$WORK/.venv/bin/python" - "$MODEL_REPO" "$WORK/hf/$NAME" <<'PY'
import os, sys
from huggingface_hub import snapshot_download
snapshot_download(repo_id=sys.argv[1], local_dir=sys.argv[2], token=os.environ.get("HF_TOKEN") or None,
                  allow_patterns=["*.json", "*.safetensors", "*.model", "*.txt", "*.tiktoken", "*.py"])
PY
  "$WORK/.venv/bin/python" llama.cpp/convert_hf_to_gguf.py "$WORK/hf/$NAME" --outtype f16 --outfile "$WORK/$NAME-f16.gguf"
  cmake -S llama.cpp -B llama.cpp/build -DGGML_NATIVE=ON >/dev/null
  cmake --build llama.cpp/build --target llama-quantize -j"$(nproc)" >/dev/null
  llama.cpp/build/bin/llama-quantize "$WORK/$NAME-f16.gguf" "$WORK/$NAME-$MODEL_QUANT.gguf" "$MODEL_QUANT"
  rm -f "$WORK/$NAME-f16.gguf"
  rm -rf "$WORK/hf/$NAME"
  SOURCE="$WORK/$NAME-$MODEL_QUANT.gguf"
fi

log "Création du modèle Ollama « $MODEL_ALIAS » depuis $SOURCE"
make_alias "$SOURCE"

# 4. Configuration de l'application
if [ -f "$APP_ENV" ]; then
  sed -i "s|^AI_PROVIDER=.*|AI_PROVIDER=auto|; s|^LOCAL_LLM_MODEL=.*|LOCAL_LLM_MODEL=$MODEL_ALIAS|; s|^LOCAL_LLM_URL=.*|LOCAL_LLM_URL=http://127.0.0.1:11434/v1|" "$APP_ENV"
  systemctl restart pronote-plus 2>/dev/null || true
fi

# 5. Vérification
log "Test du modèle"
if curl -fs http://127.0.0.1:11434/v1/chat/completions -H 'Content-Type: application/json' \
     -d "{\"model\":\"$MODEL_ALIAS\",\"messages\":[{\"role\":\"user\",\"content\":\"Réponds juste OK /no_think\"}],\"max_tokens\":20}" >/dev/null; then
  log "Modèle local prêt : $MODEL_ALIAS"
else
  warn "Le modèle ne répond pas encore. Voir : journalctl -u ollama -n 50"
fi
