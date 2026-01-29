#!/bin/bash
# VoiceBank Microservices - Status Check
# Shows status of all infrastructure and services

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICES_DIR="$(dirname "$SCRIPT_DIR")"

echo "=========================================="
echo "VoiceBank Microservices Status"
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

# ==================== Infrastructure ====================
echo ""
echo "Infrastructure:"
echo "---------------"

check_infra() {
    local name=$1
    local port=$2
    printf "  %-18s " "$name ($port):"
    if port_in_use "$port"; then
        echo -e "${GREEN}● Running${NC}"
    else
        echo -e "${RED}● Not running${NC}"
    fi
}

check_infra "MongoDB" 27017
check_infra "Redis" 6379
check_infra "RabbitMQ" 5672

# ==================== Microservices ====================
echo ""
echo "Microservices:"
echo "--------------"

check_service() {
    local name=$1
    local port=$2
    printf "  %-18s " "$name ($port):"
    if port_in_use "$port"; then
        echo -e "${GREEN}● Running${NC}"
    else
        echo -e "${RED}● Not running${NC}"
    fi
}

check_service "Voice Auth" 8001
check_service "Face Auth" 8002
check_service "Banking" 8003

# ==================== Conda Environments ====================
echo ""
echo "Conda Environments:"
echo "-------------------"

check_env() {
    local env_name=$1
    printf "  %-35s " "$env_name:"
    if conda env list 2>/dev/null | grep -q "^$env_name "; then
        echo -e "${GREEN}✓ exists${NC}"
    else
        echo -e "${RED}✗ not found${NC}"
    fi
}

check_env "voicebank-voice-auth-service"
check_env "voicebank-face-auth-service"
check_env "voicebank-banking-service"

# ==================== Health Checks ====================
echo ""
echo "Health Endpoints:"
echo "-----------------"

check_health() {
    local name=$1
    local url=$2
    printf "  %-15s " "$name:"
    local response=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 2 "$url" 2>/dev/null)
    if [ "$response" == "200" ]; then
        echo -e "${GREEN}● Healthy${NC}"
    elif [ -n "$response" ] && [ "$response" != "000" ]; then
        echo -e "${YELLOW}● HTTP $response${NC}"
    else
        echo -e "${RED}● Unreachable${NC}"
    fi
}

check_health "Voice Auth" "http://localhost:8001/api/v1/health"
check_health "Face Auth" "http://localhost:8002/api/v1/health"
check_health "Banking" "http://localhost:8003/health"

# ==================== URLs ====================
echo ""
echo "=========================================="
echo ""
echo "Swagger UI:"
echo "  Voice Auth:  http://localhost:8001/docs"
echo "  Face Auth:   http://localhost:8002/docs"
echo "  Banking:     http://localhost:8003/docs"
echo ""
echo "Commands:"
echo "  Start infra:      ./scripts/start-infra.sh"
echo "  Stop infra:       ./scripts/stop-infra.sh"
echo "  Start services:   ./scripts/start-all.sh"
echo "  Stop services:    ./scripts/stop-all.sh"
echo "  View logs:        ./scripts/logs.sh"
echo ""
