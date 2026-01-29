#!/bin/bash
# VoiceBank Microservices - Complete Setup Script
# Installs all required infrastructure using Homebrew
# This script is idempotent - safe to run multiple times

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"

echo "=========================================="
echo "VoiceBank Microservices - Complete Setup"
echo "=========================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# ==================== Check Prerequisites ====================
echo ""
echo "Checking prerequisites..."

# Check if Homebrew is installed
if ! command -v brew &> /dev/null; then
    echo -e "${RED}Homebrew is not installed. Please install it first:${NC}"
    echo '/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
    exit 1
fi
echo -e "${GREEN}✓ Homebrew found: $(brew --version | head -1)${NC}"

# Check if conda is installed
if ! command -v conda &> /dev/null; then
    echo -e "${YELLOW}Conda not found. Installing Miniconda...${NC}"
    brew install --cask miniconda
    
    # Initialize conda
    CONDA_PATH="/opt/homebrew/Caskroom/miniconda/base"
    if [ -d "$CONDA_PATH" ]; then
        eval "$($CONDA_PATH/bin/conda shell.bash hook)"
        conda init bash zsh 2>/dev/null || true
    fi
fi
echo -e "${GREEN}✓ Conda found: $(conda --version)${NC}"

# ==================== Install Infrastructure ====================
echo ""
echo "Installing infrastructure services..."

# Function to check and install a formula
install_formula() {
    local formula=$1
    local tap=$2
    
    if [ -n "$tap" ]; then
        if ! brew tap | grep -q "$tap"; then
            echo -e "${YELLOW}  Adding tap: $tap${NC}"
            brew tap "$tap"
        fi
    fi
    
    if brew list "$formula" &> /dev/null; then
        echo -e "${GREEN}  ✓ $formula already installed${NC}"
    else
        echo -e "${YELLOW}  Installing $formula...${NC}"
        brew install "$formula"
        echo -e "${GREEN}  ✓ $formula installed${NC}"
    fi
}

# Install MongoDB
echo ""
echo "MongoDB..."
install_formula "mongodb-community" "mongodb/brew"

# Install Redis
echo ""
echo "Redis..."
install_formula "redis" ""

# Install RabbitMQ
echo ""
echo "RabbitMQ..."
install_formula "rabbitmq" ""

# Install ffmpeg (required for audio processing)
echo ""
echo "ffmpeg (audio processing)..."
install_formula "ffmpeg" ""

# Install cmake (required for dlib/face_recognition)
echo ""
echo "cmake (for dlib compilation)..."
install_formula "cmake" ""

# ==================== Create Directories ====================
echo ""
echo "Creating directories..."

mkdir -p "$SERVICES_DIR/data/mongodb"
mkdir -p "$SERVICES_DIR/data/rabbitmq"
mkdir -p "$SERVICES_DIR/logs"
mkdir -p "$SERVICES_DIR/.pids"

echo -e "${GREEN}✓ Directories created${NC}"

# ==================== Summary ====================
echo ""
echo "=========================================="
echo -e "${GREEN}Setup Complete!${NC}"
echo "=========================================="
echo ""
echo "Installed infrastructure:"
echo "  - MongoDB (document database)"
echo "  - Redis (cache & sessions)"
echo "  - RabbitMQ (message queue)"
echo "  - ffmpeg (audio processing)"
echo "  - cmake (for dlib compilation)"
echo ""
echo "Next steps:"
echo "  1. ./scripts/start-infra.sh      - Start infrastructure"
echo "  2. ./scripts/setup-conda-envs.sh - Create Python environments"
echo "  3. ./scripts/start-all.sh        - Start all services"
echo ""
