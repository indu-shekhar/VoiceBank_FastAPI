#!/bin/bash
# VoiceBank Microservices - Start All Services
# Starts all three microservices using conda environments

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"
LOG_DIR="$SERVICES_DIR/logs"
PID_FILE="$SERVICES_DIR/.service-pids"

echo "=========================================="
echo "Starting VoiceBank Microservices"
echo "=========================================="

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Initialize conda
eval "$(conda shell.bash hook)" 2>/dev/null || {
    CONDA_BASE=$(conda info --base 2>/dev/null)
    if [ -f "$CONDA_BASE/etc/profile.d/conda.sh" ]; then
        source "$CONDA_BASE/etc/profile.d/conda.sh"
    fi
}

# Create directories
mkdir -p "$LOG_DIR"
> "$PID_FILE"  # Clear existing PIDs

# Function to check if port is in use
port_in_use() {
    lsof -i ":$1" &> /dev/null
}

# Function to start a service
start_service() {
    local service_name=$1
    local port=$2
    local service_dir="$SERVICES_DIR/$service_name"
    local env_name="voicebank-$service_name"
    
    echo ""
    echo "Starting $service_name on port $port..."
    
    # Check if environment exists
    if ! conda env list | grep -q "^$env_name "; then
        echo -e "${RED}✗ Conda environment '$env_name' not found${NC}"
        echo "  Run: ./scripts/setup-conda-envs.sh"
        return 1
    fi
    
    # Stop existing process on port
    if port_in_use "$port"; then
        echo -e "${YELLOW}  Stopping existing process on port $port...${NC}"
        lsof -ti ":$port" | xargs kill 2>/dev/null || true
        sleep 2
    fi
    
    # Get conda environment python path
    local conda_prefix=$(conda info --envs | grep "^$env_name " | awk '{print $NF}')
    
    cd "$service_dir"
    
    # Start the service using conda run
    nohup conda run -n "$env_name" --no-capture-output \
        python -m uvicorn main:app \
        --host 0.0.0.0 \
        --port "$port" \
        --log-level info \
        > "$LOG_DIR/$service_name.log" 2>&1 &
    
    local pid=$!
    echo "$service_name:$pid:$port" >> "$PID_FILE"
    
    # Wait for service with extended timeout (models take time to load)
    echo "  Waiting for service to start..."
    local max_wait=90
    local waited=0
    
    while [ $waited -lt $max_wait ]; do
        if port_in_use "$port"; then
            echo -e "${GREEN}✓ $service_name started (PID: $pid, Port: $port)${NC}"
            return 0
        fi
        
        # Check if process died
        if ! kill -0 "$pid" 2>/dev/null; then
            echo -e "${RED}✗ $service_name failed to start${NC}"
            echo "  Check: $LOG_DIR/$service_name.log"
            tail -20 "$LOG_DIR/$service_name.log" 2>/dev/null
            return 1
        fi
        
        sleep 2
        waited=$((waited + 2))
    done
    
    echo -e "${YELLOW}⚠ $service_name still starting (PID: $pid)${NC}"
    echo "  Service may be loading models. Check: curl http://localhost:$port/health"
}

# ==================== Check Infrastructure ====================
echo "Checking infrastructure..."

check_infra() {
    local name=$1
    local port=$2
    if port_in_use "$port"; then
        echo -e "  ${GREEN}✓ $name running${NC}"
        return 0
    else
        echo -e "  ${RED}✗ $name not running${NC}"
        return 1
    fi
}

infra_ok=true
check_infra "MongoDB" 27017 || infra_ok=false
check_infra "Redis" 6379 || infra_ok=false
check_infra "RabbitMQ" 5672 || infra_ok=false

if [ "$infra_ok" != "true" ]; then
    echo ""
    echo -e "${YELLOW}Some infrastructure not running. Start with:${NC}"
    echo "  ./scripts/start-infra.sh"
    echo ""
    read -p "Continue anyway? (y/N) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# ==================== Start Services ====================
start_service "voice-auth-service" 8001
start_service "face-auth-service" 8002
start_service "banking-service" 8003

# ==================== Summary ====================
echo ""
echo "=========================================="
echo "Services Status"
echo "=========================================="

check_service() {
    local name=$1
    local port=$2
    printf "  %-20s " "$name ($port):"
    if port_in_use "$port"; then
        echo -e "${GREEN}● Running${NC}"
    else
        echo -e "${RED}● Not running${NC}"
    fi
}

check_service "Voice Auth" 8001
check_service "Face Auth" 8002
check_service "Banking" 8003

echo ""
echo "Swagger UI:"
echo "  Voice Auth:  http://localhost:8001/docs"
echo "  Face Auth:   http://localhost:8002/docs"
echo "  Banking:     http://localhost:8003/docs"
echo ""
echo "Logs: $LOG_DIR/"
echo "Stop: ./scripts/stop-all.sh"
echo ""
