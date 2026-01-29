#!/bin/bash
# VoiceBank Microservices - One-Click Complete Setup
# Performs all setup steps from scratch: infrastructure, conda envs, and starts services
# Usage: ./scripts/setup-all.sh [--force]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"

# Parse arguments
FORCE_RECREATE=""
if [ "$1" == "--force" ] || [ "$1" == "-f" ]; then
    FORCE_RECREATE="--force"
fi

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo "=========================================="
echo "VoiceBank Complete Setup & Start"
echo "=========================================="
echo ""

# Track overall success
SETUP_SUCCESS=true

# ==================== Step 1: Prerequisites ====================
step1_check_prerequisites() {
    echo "[1/5] Checking prerequisites..."
    
    # Check Homebrew
    if ! command -v brew &> /dev/null; then
        echo -e "${RED}✗ Homebrew not found${NC}"
        echo "Install with: /bin/bash -c \"\$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\""
        SETUP_SUCCESS=false
        return 1
    fi
    echo -e "  ${GREEN}✓ Homebrew found${NC}"
    
    # Check Conda
    if ! command -v conda &> /dev/null; then
        echo -e "${YELLOW}  Installing Miniconda...${NC}"
        brew install --cask miniconda
        
        # Initialize conda
        CONDA_PATH="/opt/homebrew/Caskroom/miniconda/base"
        if [ -d "$CONDA_PATH" ]; then
            eval "$($CONDA_PATH/bin/conda shell.bash hook)"
            conda init bash zsh 2>/dev/null || true
        fi
    fi
    echo -e "  ${GREEN}✓ Conda found${NC}"
    
    # Initialize conda for this session
    eval "$(conda shell.bash hook)" 2>/dev/null || {
        CONDA_BASE=$(conda info --base 2>/dev/null)
        if [ -f "$CONDA_BASE/etc/profile.d/conda.sh" ]; then
            source "$CONDA_BASE/etc/profile.d/conda.sh"
        fi
    }
    
    echo ""
}

# ==================== Step 2: Infrastructure ====================
step2_install_infrastructure() {
    echo "[2/5] Installing infrastructure..."
    
    # MongoDB
    if ! brew list mongodb-community &> /dev/null; then
        brew tap mongodb/brew 2>/dev/null || true
        brew install mongodb-community
    fi
    echo -e "  ${GREEN}✓ MongoDB${NC}"
    
    # Redis
    if ! brew list redis &> /dev/null; then
        brew install redis
    fi
    echo -e "  ${GREEN}✓ Redis${NC}"
    
    # RabbitMQ
    if ! brew list rabbitmq &> /dev/null; then
        brew install rabbitmq
    fi
    echo -e "  ${GREEN}✓ RabbitMQ${NC}"
    
    # ffmpeg
    if ! brew list ffmpeg &> /dev/null; then
        brew install ffmpeg
    fi
    echo -e "  ${GREEN}✓ ffmpeg${NC}"
    
    # cmake (for dlib)
    if ! brew list cmake &> /dev/null; then
        brew install cmake
    fi
    echo -e "  ${GREEN}✓ cmake${NC}"
    
    # Create directories
    mkdir -p "$SERVICES_DIR/data/mongodb"
    mkdir -p "$SERVICES_DIR/data/rabbitmq"
    mkdir -p "$SERVICES_DIR/logs"
    mkdir -p "$SERVICES_DIR/.pids"
    
    echo ""
}

# ==================== Step 3: Start Infrastructure ====================
step3_start_infrastructure() {
    echo "[3/5] Starting infrastructure services..."
    
    # MongoDB
    if ! lsof -i :27017 &>/dev/null; then
        brew services start mongodb-community 2>/dev/null || mongod --dbpath "$SERVICES_DIR/data/mongodb" --fork --logpath "$SERVICES_DIR/logs/mongodb.log" 2>/dev/null
        sleep 2
    fi
    if lsof -i :27017 &>/dev/null; then
        echo -e "  ${GREEN}✓ MongoDB running on port 27017${NC}"
    else
        echo -e "  ${RED}✗ MongoDB failed to start${NC}"
        SETUP_SUCCESS=false
    fi
    
    # Redis
    if ! lsof -i :6379 &>/dev/null; then
        brew services start redis 2>/dev/null || redis-server --daemonize yes 2>/dev/null
        sleep 1
    fi
    if lsof -i :6379 &>/dev/null; then
        echo -e "  ${GREEN}✓ Redis running on port 6379${NC}"
    else
        echo -e "  ${RED}✗ Redis failed to start${NC}"
        SETUP_SUCCESS=false
    fi
    
    # RabbitMQ
    if ! lsof -i :5672 &>/dev/null; then
        brew services start rabbitmq 2>/dev/null || rabbitmq-server -detached 2>/dev/null
        sleep 3
    fi
    if lsof -i :5672 &>/dev/null; then
        echo -e "  ${GREEN}✓ RabbitMQ running on port 5672${NC}"
    else
        echo -e "  ${RED}✗ RabbitMQ failed to start${NC}"
        SETUP_SUCCESS=false
    fi
    
    echo ""
}

# ==================== Step 4: Setup Conda Environments ====================
step4_setup_conda_envs() {
    echo "[4/5] Setting up Conda environments (this may take a few minutes)..."
    
    setup_service() {
        local service_name=$1
        local python_version=$2
        local env_name="voicebank-$service_name"
        local service_dir="$SERVICES_DIR/$service_name"
        
        if [ ! -d "$service_dir" ]; then
            echo -e "  ${RED}✗ $service_name directory not found${NC}"
            return 1
        fi
        
        # Check if environment exists
        if conda env list | grep -q "^$env_name "; then
            if [ -n "$FORCE_RECREATE" ]; then
                echo -e "  ${YELLOW}Recreating $env_name...${NC}"
                conda deactivate 2>/dev/null || true
                conda env remove -n "$env_name" -y 2>/dev/null || true
            else
                echo -e "  ${GREEN}✓ $env_name exists${NC}"
                return 0
            fi
        fi
        
        # Create environment
        echo -e "  ${YELLOW}Creating $env_name (Python $python_version)...${NC}"
        conda create -n "$env_name" python="$python_version" -y -q
        
        # Install dependencies
        cd "$service_dir"
        conda run -n "$env_name" pip install --upgrade pip wheel setuptools -q
        if [ -f "requirements.txt" ]; then
            conda run -n "$env_name" pip install -r requirements.txt -q
        fi
        
        # Copy .env if needed
        if [ -f ".env.example" ] && [ ! -f ".env" ]; then
            cp .env.example .env
        fi
        
        echo -e "  ${GREEN}✓ $env_name ready${NC}"
    }
    
    setup_service "voice-auth-service" "3.11"
    setup_service "face-auth-service" "3.11"
    setup_service "banking-service" "3.11"
    
    echo ""
}

# ==================== Step 5: Start Services ====================
step5_start_services() {
    echo "[5/5] Starting microservices..."
    
    start_service() {
        local service_name=$1
        local port=$2
        local env_name="voicebank-$service_name"
        local service_dir="$SERVICES_DIR/$service_name"
        
        # Stop existing process
        if lsof -ti :$port &>/dev/null; then
            lsof -ti :$port | xargs kill -9 2>/dev/null || true
            sleep 1
        fi
        
        # Start service
        cd "$service_dir"
        mkdir -p "$SERVICES_DIR/logs"
        
        nohup conda run -n "$env_name" --no-capture-output \
            python -m uvicorn main:app --host 0.0.0.0 --port $port --log-level info \
            > "$SERVICES_DIR/logs/$service_name.log" 2>&1 &
        
        local pid=$!
        echo "$service_name:$pid" >> "$SERVICES_DIR/.service-pids"
        
        # Wait for startup
        local max_wait=30
        local waited=0
        while [ $waited -lt $max_wait ]; do
            if curl -s "http://localhost:$port/api/v1/health" &>/dev/null; then
                echo -e "  ${GREEN}✓ $service_name running on port $port${NC}"
                return 0
            fi
            sleep 1
            ((waited++))
        done
        
        echo -e "  ${RED}✗ $service_name failed to start (check logs)${NC}"
        SETUP_SUCCESS=false
    }
    
    # Clear old PIDs
    > "$SERVICES_DIR/.service-pids"
    
    start_service "voice-auth-service" 8001
    start_service "face-auth-service" 8002
    start_service "banking-service" 8003
    
    echo ""
}

# ==================== Run All Steps ====================
step1_check_prerequisites
step2_install_infrastructure
step3_start_infrastructure
step4_setup_conda_envs
step5_start_services

# ==================== Summary ====================
echo "=========================================="
if [ "$SETUP_SUCCESS" = true ]; then
    echo -e "${GREEN}✓ Setup Complete - All Services Running!${NC}"
else
    echo -e "${YELLOW}⚠ Setup completed with warnings${NC}"
fi
echo "=========================================="
echo ""
echo "Swagger UI:"
echo "  Voice Auth:  http://localhost:8001/docs"
echo "  Face Auth:   http://localhost:8002/docs"
echo "  Banking:     http://localhost:8003/docs"
echo ""
echo "Commands:"
echo "  View status:  ./scripts/status.sh"
echo "  View logs:    ./scripts/logs.sh"
echo "  Stop all:     ./scripts/stop-all.sh"
echo "  Full reset:   ./scripts/reset.sh"
echo ""
