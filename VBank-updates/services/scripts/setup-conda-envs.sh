#!/bin/bash
# VoiceBank Microservices - Setup Conda Environments
# Creates isolated Conda environments for each service with Python 3.11
# This script is idempotent - will recreate environments if --force is passed

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"

# Parse arguments
FORCE_RECREATE=false
if [ "$1" == "--force" ] || [ "$1" == "-f" ]; then
    FORCE_RECREATE=true
fi

echo "=========================================="
echo "Setting Up Conda Environments"
echo "=========================================="

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Check if conda is available
if ! command -v conda &> /dev/null; then
    echo -e "${RED}Conda not found. Please run ./scripts/setup.sh first.${NC}"
    exit 1
fi

# Initialize conda for this shell session
eval "$(conda shell.bash hook)" 2>/dev/null || {
    # Fallback for different conda installations
    CONDA_BASE=$(conda info --base 2>/dev/null)
    if [ -f "$CONDA_BASE/etc/profile.d/conda.sh" ]; then
        source "$CONDA_BASE/etc/profile.d/conda.sh"
    fi
}

echo -e "${GREEN}Using Conda: $(conda --version)${NC}"
echo ""

if [ "$FORCE_RECREATE" == "true" ]; then
    echo -e "${YELLOW}Force mode: Will recreate all environments${NC}"
    echo ""
fi

# Function to setup a service with conda
setup_service() {
    local service_name=$1
    local python_version=$2
    local service_dir="$SERVICES_DIR/$service_name"
    local env_name="voicebank-$service_name"
    
    echo "=========================================="
    echo "Setting up $service_name (Python $python_version)"
    echo "=========================================="
    
    if [ ! -d "$service_dir" ]; then
        echo -e "${RED}✗ Service directory not found: $service_dir${NC}"
        return 1
    fi
    
    cd "$service_dir"
    
    # Check if environment exists
    if conda env list | grep -q "^$env_name "; then
        if [ "$FORCE_RECREATE" == "true" ]; then
            echo -e "${YELLOW}Removing existing environment: $env_name${NC}"
            conda deactivate 2>/dev/null || true
            conda env remove -n "$env_name" -y 2>/dev/null || true
        else
            echo -e "${GREEN}✓ Environment already exists: $env_name${NC}"
            echo "  Use --force to recreate"
            echo ""
            return 0
        fi
    fi
    
    # Create new conda environment
    echo "Creating conda environment: $env_name..."
    conda create -n "$env_name" python="$python_version" -y
    
    echo -e "${GREEN}✓ Environment created${NC}"
    
    # Install packages using conda run (no activation needed)
    echo "Upgrading pip..."
    conda run -n "$env_name" pip install --upgrade pip wheel setuptools
    
    # Install requirements
    if [ -f "requirements.txt" ]; then
        echo "Installing dependencies from requirements.txt..."
        conda run -n "$env_name" pip install -r requirements.txt
        echo -e "${GREEN}✓ Dependencies installed${NC}"
    else
        echo -e "${YELLOW}⚠ No requirements.txt found${NC}"
    fi
    
    # Copy .env.example to .env if not exists
    if [ -f ".env.example" ] && [ ! -f ".env" ]; then
        cp .env.example .env
        echo -e "${GREEN}✓ Created .env from .env.example${NC}"
    fi
    
    echo -e "${GREEN}✓ $service_name setup complete${NC}"
    echo ""
}

# Setup each service with Python 3.11
setup_service "voice-auth-service" "3.11"
setup_service "face-auth-service" "3.11"
setup_service "banking-service" "3.11"

echo "=========================================="
echo -e "${GREEN}All Conda Environments Ready!${NC}"
echo "=========================================="
echo ""
echo "Environments:"
echo "  - voicebank-voice-auth-service"
echo "  - voicebank-face-auth-service"
echo "  - voicebank-banking-service"
echo ""
echo "To activate manually:"
echo "  conda activate voicebank-voice-auth-service"
echo ""
echo "To recreate environments:"
echo "  ./scripts/setup-conda-envs.sh --force"
echo ""
