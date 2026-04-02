#!/usr/bin/env bash
# orchestrate.sh — Pipeline Claude ↔ Codex pour Eratos Territorial Compiler
# Usage: ./orchestrate.sh [LAYER] [TASK]
# Ex:    ./orchestrate.sh 2 "créer le Knowledge Graph avec NetworkX"

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")" && pwd)"
SPECS_DIR="$REPO_ROOT/.specs"
LOGS_DIR="$REPO_ROOT/.logs"
ARCH_FILE="$REPO_ROOT/ARCHITECTURE.md"

mkdir -p "$SPECS_DIR" "$LOGS_DIR"

# ─── Couleurs ───────────────────────────────────────────────────────────────
RED='\033[0;31m'; YELLOW='\033[1;33m'; GREEN='\033[0;32m'
BLUE='\033[0;34m'; CYAN='\033[0;36m'; NC='\033[0m'

log()  { echo -e "${BLUE}[ORCH]${NC} $*"; }
ok()   { echo -e "${GREEN}[OK]${NC}   $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
err()  { echo -e "${RED}[ERR]${NC}  $*"; }

# ─── Détection CLIs ─────────────────────────────────────────────────────────
detect_cli() {
    CLAUDE_CMD=""
    CODEX_CMD=""

    for cmd in claude claude-code; do
        if command -v "$cmd" &>/dev/null; then
            CLAUDE_CMD="$cmd"
            break
        fi
    done

    if command -v codex &>/dev/null; then
        CODEX_CMD="codex"
    fi

    if [[ -z "$CLAUDE_CMD" && -z "$CODEX_CMD" ]]; then
        warn "Aucun CLI détecté → mode MANUEL (fichiers intermédiaires)"
        MODE="manual"
    elif [[ -z "$CODEX_CMD" ]]; then
        warn "Codex CLI absent → installe : npm install -g @openai/codex"
        MODE="claude-only"
    elif [[ -z "$CLAUDE_CMD" ]]; then
        warn "Claude CLI absent → installe : npm install -g @anthropic-ai/claude-code"
        MODE="codex-only"
    else
        ok "Claude CLI: $CLAUDE_CMD | Codex CLI: $CODEX_CMD"
        MODE="full-auto"
    fi
}

# ─── Génération de spec ──────────────────────────────────────────────────────
generate_spec() {
    local layer="$1"
    local task="$2"
    local spec_file="$SPECS_DIR/layer${layer}_spec.md"
    local timestamp
    timestamp=$(date '+%Y-%m-%d %H:%M')

    log "Génération spec Layer $layer : $task"

    # Extraire la section correspondante de ARCHITECTURE.md
    local arch_section
    arch_section=$(awk "/## Couche $layer/,/## Couche [0-9]/" "$ARCH_FILE" | head -n -1)

    cat > "$spec_file" <<EOF
# SPEC — Layer $layer | $timestamp
# Tâche : $task

## Contexte architecture
$arch_section

## Tâche demandée
$task

## Contraintes
- Respecter l'interface définie dans ARCHITECTURE.md
- Python 3.11+, typage strict
- Tests unitaires requis
- Documenter les hypothèses épistémiques (couche 3A/3B/3C si applicable)
- Pas de mock de base de données en test → fixtures réelles

## Fichiers existants à respecter
$(find "$REPO_ROOT" -name "*.py" | grep -v __pycache__ | sed "s|$REPO_ROOT/||")

## Output attendu
- Code implémenté dans le bon répertoire brick
- Tests dans tests/
- Mise à jour de l'interface si nécessaire
EOF

    ok "Spec générée : $spec_file"
    echo "$spec_file"
}

# ─── Appel Codex ─────────────────────────────────────────────────────────────
run_codex() {
    local spec_file="$1"
    local layer="$2"

    log "Codex implémente layer $layer..."

    if [[ "$MODE" == "full-auto" || "$MODE" == "codex-only" ]]; then
        cd "$REPO_ROOT"
        "$CODEX_CMD" exec --context "$spec_file" 2>&1 | tee "$LOGS_DIR/codex_layer${layer}.log"
        ok "Codex terminé"
    else
        warn "MODE MANUEL — fais ceci dans Codex web/app :"
        echo ""
        echo "  1. Ouvre : $spec_file"
        echo "  2. Colle le contenu dans Codex"
        echo "  3. Lance l'implémentation"
        echo "  4. Copie le code généré dans le bon répertoire brick"
        echo ""
        read -rp "Appuie sur Entrée quand Codex a terminé..."
    fi
}

# ─── Capture diff ────────────────────────────────────────────────────────────
capture_diff() {
    local layer="$1"
    local diff_file="$LOGS_DIR/diff_layer${layer}.patch"

    cd "$REPO_ROOT"
    if git diff --name-only 2>/dev/null | grep -q .; then
        git diff > "$diff_file"
        ok "Diff capturé : $diff_file ($(wc -l < "$diff_file") lignes)"
    else
        warn "Pas de diff Git détecté (repo non initialisé ou aucun changement)"
        diff_file=""
    fi
    echo "$diff_file"
}

# ─── Review Claude ───────────────────────────────────────────────────────────
run_claude_review() {
    local diff_file="$1"
    local layer="$2"
    local review_file="$LOGS_DIR/review_layer${layer}.md"

    log "Claude review layer $layer..."

    local review_prompt="Tu es l'architecte du Territorial Compiler Eratos.
Voici le diff de l'implémentation de la Layer $layer.
Vérifie :
1. Cohérence avec ARCHITECTURE.md
2. Respect de la hiérarchie épistémique (3A/3B/3C)
3. Interfaces correctes (types, signatures)
4. Sécurité et qualité du code
5. Tests suffisants

Diff :
$(cat "$diff_file" 2>/dev/null || echo 'Pas de diff disponible')

Retourne : ISSUES (liste), CORRECTIONS (code), VALIDATION (oui/non)."

    if [[ "$MODE" == "full-auto" || "$MODE" == "claude-only" ]]; then
        echo "$review_prompt" | "$CLAUDE_CMD" --print > "$review_file"
        ok "Review Claude : $review_file"
        cat "$review_file"
    else
        warn "MODE MANUEL — copie ce prompt dans Claude Code :"
        echo ""
        echo "──────────────────────────────────────────────"
        echo "$review_prompt" | head -30
        echo "[... prompt complet dans $LOGS_DIR/prompt_layer${layer}.txt]"
        echo "──────────────────────────────────────────────"
        echo "$review_prompt" > "$LOGS_DIR/prompt_layer${layer}.txt"
        echo ""
        read -rp "Appuie sur Entrée quand la review est faite..."
    fi

    echo "$review_file"
}

# ─── Pipeline complet ─────────────────────────────────────────────────────────
run_pipeline() {
    local layer="${1:-}"
    local task="${2:-}"

    if [[ -z "$layer" || -z "$task" ]]; then
        echo ""
        echo -e "${CYAN}Usage:${NC}"
        echo "  ./orchestrate.sh <LAYER> <TASK>"
        echo ""
        echo -e "${CYAN}Layers disponibles:${NC}"
        echo "  1  — Canonical Data Layer (fetch, normalisation, confiance)"
        echo "  2  — Knowledge Graph (entités, relations, mémoire)"
        echo "  3a — Moteur Déterministe (DSL, loi, géométrie)"
        echo "  3b — Moteur Probabiliste (jurisprudence, scoring)"
        echo "  3c — Moteur Stratégique (marché, arbitrage)"
        echo "  4  — Optimization Engine (scénarios, contraintes, ranking)"
        echo "  5  — Strategic Output Layer"
        echo "  6  — Portfolio Intelligence Layer"
        echo "  7  — Feedback Loop"
        echo ""
        echo -e "${CYAN}Exemples:${NC}"
        echo "  ./orchestrate.sh 2 \"créer le Knowledge Graph avec NetworkX et Neo4j\""
        echo "  ./orchestrate.sh 3a \"implémenter le DSL PLU pour communes IDF\""
        echo "  ./orchestrate.sh 4 \"Scenario Generator avec 5 types de montage\""
        echo ""
        exit 0
    fi

    echo ""
    echo -e "${CYAN}════════════════════════════════════════════${NC}"
    echo -e "${CYAN}  ORCHESTRATION — Layer $layer${NC}"
    echo -e "${CYAN}  $(date '+%Y-%m-%d %H:%M:%S')${NC}"
    echo -e "${CYAN}════════════════════════════════════════════${NC}"
    echo ""

    detect_cli

    # Étape 1 : Claude génère la spec
    local spec_file
    spec_file=$(generate_spec "$layer" "$task")
    echo ""

    # Étape 2 : Codex implémente
    run_codex "$spec_file" "$layer"
    echo ""

    # Étape 3 : Capture du diff
    local diff_file
    diff_file=$(capture_diff "$layer")
    echo ""

    # Étape 4 : Claude review
    if [[ -n "$diff_file" ]]; then
        run_claude_review "$diff_file" "$layer"
    else
        warn "Pas de diff → review ignorée"
    fi

    echo ""
    echo -e "${GREEN}════════════════════════════════════════════${NC}"
    echo -e "${GREEN}  Layer $layer terminée${NC}"
    echo -e "${GREEN}  Specs  : $SPECS_DIR/${NC}"
    echo -e "${GREEN}  Logs   : $LOGS_DIR/${NC}"
    echo -e "${GREEN}════════════════════════════════════════════${NC}"
}

# ─── Entrypoint ──────────────────────────────────────────────────────────────
run_pipeline "$@"
