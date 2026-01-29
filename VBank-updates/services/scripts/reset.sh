#!/bin/bash
# VoiceBank Microservices - Full Reset
# Completely removes and recreates all conda environments
# Use this when you need a clean slate

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"

echo "=========================================="
echo "VoiceBank Microservices - Full Reset"
echo "=========================================="

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo ""
echo -e "${YELLOW}WARNING: This will:${NC}"
echo "  1. Stop all running services"
echo "  2. Delete all conda environments"
echo "  3. Clear logs and temp files"
echo "  4. Recreate all conda environments"
echo ""
read -p "Continue? (y/N) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "Cancelled."
    exit 0
fi

# Initialize conda
eval "$(conda shell.bash hook)" 2>/dev/null || {
    CONDA_BASE=$(conda info --base 2>/dev/null)
    if [ -f "$CONDA_BASE/etc/profile.d/conda.sh" ]; then
        source "$CONDA_BASE/etc/profile.d/conda.sh"
    fi
}

# ==================== Stop Services ====================
echo ""
echo "Stopping services..."
"$SCRIPT_DIR/stop-all.sh" 2>/dev/null || true

# ==================== Remove Environments ====================
echo ""
echo "Removing conda environments..."

remove_env() {
    local env_name=$1
    if conda env list | grep -q "^$env_name "; then
        echo "  Removing $env_name..."
        conda deactivate 2>/dev/null || true
        conda env remove -n "$env_name" -y 2>/dev/null || true
        echo -e "  ${GREEN}✓ $env_name removed${NC}"
    else
        echo "  $env_name not found (skipping)"
    fi
}

remove_env "voicebank-voice-auth-service"
remove_env "voicebank-face-auth-service"
remove_env "voicebank-banking-service"

# ==================== Clear Temp Files ====================
echo ""
echo "Clearing temporary files..."

# Clear logs (keep directory)
rm -f "$SERVICES_DIR/logs"/*.log 2>/dev/null
echo -e "  ${GREEN}✓ Logs cleared${NC}"

# Clear PID files
rm -f "$SERVICES_DIR/.service-pids" 2>/dev/null
rm -f "$SERVICES_DIR/.pids"/*.pid 2>/dev/null
echo -e "  ${GREEN}✓ PID files cleared${NC}"

# Clear temp voice/face files
rm -rf /tmp/voice-auth 2>/dev/null
rm -rf /tmp/face-auth 2>/dev/null
rm -rf /tmp/speechbrain_models 2>/dev/null
echo -e "  ${GREEN}✓ Temp files cleared${NC}"

# ==================== Recreate Environments ====================
echo ""
echo "Recreating conda environments..."
"$SCRIPT_DIR/setup-conda-envs.sh" --force

echo ""
echo "=========================================="
echo -e "${GREEN}Full Reset Complete!${NC}"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. ./scripts/start-infra.sh  - Start infrastructure"
echo "  2. ./scripts/start-all.sh    - Start services"
echo ""
