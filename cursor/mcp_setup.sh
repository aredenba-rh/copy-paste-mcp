#!/bin/bash
set -e

# Get the absolute path to the repo root
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
echo "Configuring Cursor MCP for hotkeys server from: $REPO_ROOT"

# Create .cursor directory if it doesn't exist
CURSOR_DIR="$HOME/.cursor"
MCP_JSON="$CURSOR_DIR/mcp.json"

mkdir -p "$CURSOR_DIR"

# Create base mcp.json if it doesn't exist
if [ ! -f "$MCP_JSON" ]; then
    echo '{"mcpServers":{}}' > "$MCP_JSON"
    echo "Created new mcp.json"
fi

# Use Python to update the JSON (more reliable than jq which may not be installed)
python3 << EOF
import json
import sys

mcp_file = "$MCP_JSON"
repo_root = "$REPO_ROOT"

# Read existing config
try:
    with open(mcp_file, 'r') as f:
        config = json.load(f)
except Exception as e:
    print(f"Error reading mcp.json: {e}")
    sys.exit(1)

# Ensure mcpServers exists
if "mcpServers" not in config:
    config["mcpServers"] = {}

# Add or update hotkeys entry
config["mcpServers"]["hotkeys"] = {
    "command": f"{repo_root}/venv/bin/python3",
    "args": [f"{repo_root}/server.py"]
}

# Write back
try:
    with open(mcp_file, 'w') as f:
        json.dump(config, f, indent=2)
    print(f"✓ Updated {mcp_file}")
    print(f"  - Server will use: {repo_root}/venv/bin/python3 {repo_root}/server.py")
except Exception as e:
    print(f"Error writing mcp.json: {e}")
    sys.exit(1)
EOF

echo ""
echo "=========================================="
echo "✓ MCP configuration complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Make sure dependencies are installed (pip install -r ../requirements.txt)"
echo "2. Make sure server.py is executable (chmod +x ../server.py)"
echo "3. Restart Cursor for changes to take effect"
echo ""
echo "Configuration:"
echo "  - MCP config: $MCP_JSON"
echo ""

