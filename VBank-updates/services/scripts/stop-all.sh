#!/bin/bash
# VoiceBank Microservices - Stop All Services
# Stops all three microservices

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"
PID_FILE="$SERVICES_DIR/.service-pids"

echo "=========================================="
echo "Stopping VoiceBank Microservices"
echo "=========================================="

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Function to check if port is in use
port_in_use() {
    lsof -i ":$1" &> /dev/null
}

# Function to stop service
stop_service() {
    local name=$1
    local port=$2
    
    echo ""
    echo "Stopping $name (port $port)..."
    
    if port_in_use "$port"; then
        local pids=$(lsof -ti ":$port")
        if [ -n "$pids" ]; then
            echo "$pids" | xargs kill 2>/dev/null
            sleep 2
            
            # Force kill if still running
            if port_in_use "$port"; then
                echo "$pids" | xargs kill -9 2>/dev/null
                sleep 1
            fi
        fi
    fi
    
    if ! port_in_use "$port"; then
        echo -e "${GREEN}✓ $name stopped${NC}"
    else
        echo -e "${YELLOW}⚠ $name may still be running${NC}"
    fi
}

# Stop services
stop_service "voice-auth-service" 8001
stop_service "face-auth-service" 8002
stop_service "banking-service" 8003

# Clear PID file
> "$PID_FILE" 2>/dev/null || true

# ==================== Status ====================
echo ""
echo "=========================================="
echo "Services Status"
echo "=========================================="

check_status() {
    local name=$1
    local port=$2
    printf "  %-20s " "$name ($port):"
    if port_in_use "$port"; then
        echo -e "${YELLOW}● Still running${NC}"
    else
        echo -e "${GREEN}● Stopped${NC}"
    fi
}

check_status "Voice Auth" 8001
check_status "Face Auth" 8002
check_status "Banking" 8003

echo ""
echo "Infrastructure (MongoDB, Redis, RabbitMQ) is still running."
echo "Stop infrastructure: ./scripts/stop-infra.sh"
echo ""
