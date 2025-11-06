1. Navigate to the cursor directory:
```bash
cd copy-paste-mcp/cursor
```

2. Install dependencies:
```bash
pip install -r ../requirements.txt
```

3. Make the server executable:
```bash
chmod +x ../server.py
```

4. Configure Cursor MCP:

   **Option A**: Manually add to your `~/.cursor/mcp.json`:
   ```json
   {
     "mcpServers": {
       "copy-paste": {
         "command": "/absolute_path/to/copy-paste-mcp/venv/bin/python3",
         "args": [
           "/absolute_path/to/copy-paste-mcp/server.py"
         ]
       }
     }
   }
   ```

   **Option B**: Run the setup script (automatically uses venv Python):
```bash
./mcp_setup.sh
```

5. In the repository where you want to use this MCP server, add `.cursorrules` to the root of your git repository. This will help leverage all the benefits of a copy-paste agent paradigm for that project.
