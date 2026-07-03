#!/bin/bash
echo "==================================="
echo " Visitor Management System"
echo "==================================="
echo ""

cd "$(dirname "$0")"

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is not installed"
    echo "Install: sudo apt install python3 python3-pip (Ubuntu)"
    echo "         brew install python3 (Mac)"
    exit 1
fi

# Install dependencies
echo "Installing Python dependencies..."
python3 -m pip install flask flask-cors --quiet

echo ""
echo "Starting VMS server..."
echo "Open your browser at: http://localhost:5000"
echo ""
echo "Default Login Credentials:"
echo "  Admin:        admin / admin123"
echo "  Security:     security1 / admin123"
echo "  Employee:     john.doe / admin123"
echo ""
echo "Press Ctrl+C to stop"
echo ""

cd backend
python3 app.py
