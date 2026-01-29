#!/bin/bash
# VoiceBank Microservices - Restart All Services
# Restarts all microservices

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=========================================="
echo "Restarting VoiceBank Microservices"
echo "=========================================="

# Stop all services
"$SCRIPT_DIR/stop-all.sh"

echo ""
echo "Waiting for ports to be released..."
sleep 3

# Start all services
"$SCRIPT_DIR/start-all.sh"
