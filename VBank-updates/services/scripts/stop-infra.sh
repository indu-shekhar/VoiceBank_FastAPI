#!/bin/bash
# VoiceBank Microservices - Stop Infrastructure Services
# Stops MongoDB, Redis, and RabbitMQ

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"
PID_DIR="$SERVICES_DIR/.pids"

echo "=========================================="
echo "Stopping Infrastructure Services"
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

# Function to stop a service by PID file or port
stop_service() {
    local name=$1
    local port=$2
    local pid_file="$PID_DIR/$3.pid"
    
    echo ""
    echo "Stopping $name..."
    
    # Try PID file first
    if [ -f "$pid_file" ]; then
        local pid=$(cat "$pid_file")
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid" 2>/dev/null
            sleep 2
            if ! kill -0 "$pid" 2>/dev/null; then
                echo -e "${GREEN}✓ $name stopped (PID: $pid)${NC}"
                rm -f "$pid_file"
                return 0
            fi
            # Force kill if still running
            kill -9 "$pid" 2>/dev/null
            sleep 1
        fi
        rm -f "$pid_file"
    fi
    
    # Kill by port if still running
    if port_in_use "$port"; then
        local pids=$(lsof -ti ":$port")
        if [ -n "$pids" ]; then
            echo "$pids" | xargs kill 2>/dev/null
            sleep 2
            if port_in_use "$port"; then
                echo "$pids" | xargs kill -9 2>/dev/null
            fi
        fi
    fi
    
    if ! port_in_use "$port"; then
        echo -e "${GREEN}✓ $name stopped${NC}"
    else
        echo -e "${YELLOW}⚠ $name may still be running on port $port${NC}"
    fi
}

# Stop services
stop_service "MongoDB" 27017 "mongodb"
stop_service "Redis" 6379 "redis"

# RabbitMQ special handling
echo ""
echo "Stopping RabbitMQ..."
RABBITMQ_HOME=$(brew --prefix rabbitmq 2>/dev/null)
if [ -n "$RABBITMQ_HOME" ] && [ -x "$RABBITMQ_HOME/sbin/rabbitmqctl" ]; then
    "$RABBITMQ_HOME/sbin/rabbitmqctl" stop 2>/dev/null || true
fi
# Also kill by port
if port_in_use 5672; then
    lsof -ti :5672 | xargs kill 2>/dev/null || true
    sleep 2
fi
if ! port_in_use 5672; then
    echo -e "${GREEN}✓ RabbitMQ stopped${NC}"
else
    echo -e "${YELLOW}⚠ RabbitMQ may still be running${NC}"
fi

# ==================== Status ====================
echo ""
echo "=========================================="
echo "Infrastructure Status"
echo "=========================================="

check_status() {
    local name=$1
    local port=$2
    printf "  %-15s " "$name ($port):"
    if port_in_use "$port"; then
        echo -e "${YELLOW}● Still running${NC}"
    else
        echo -e "${GREEN}● Stopped${NC}"
    fi
}

check_status "MongoDB" 27017
check_status "Redis" 6379
check_status "RabbitMQ" 5672

echo ""
