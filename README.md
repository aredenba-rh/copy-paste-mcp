# Copy-Paste MCP Server

A Model Context Protocol (MCP) server that provides token-efficient file copy-paste operations for Claude.

## Purpose

When Claude needs to duplicate large blocks of similar content (e.g., config files across environments), using this tool saves significant tokens compared to generating the content from scratch.

### Token Savings

- **Traditional approach**: Read file (200 tokens) + Write duplicated content (400 tokens) = 600 tokens
- **With copy_paste**: Read file (200 tokens) + Tool call (30 tokens) = 230 tokens
- **Savings: ~60%** per duplication operation

## Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Make the server executable:
```bash
chmod +x server.py
```

3. Add to your `~/.cursor/mcp.json`:
```json
{
  "mcpServers": {
    "copy-paste": {
      "command": "python3",
      "args": [
        "/home/aredenba/Documents/GitHub/copy-paste-mcp/server.py"
      ]
    }
  }
}
```

4. Restart Cursor

## Philosophy: Copy-Paste First

**For AI Agents**: When working with this codebase, ALWAYS prefer copy-pasting similar code over writing it from scratch. This saves significant output tokens (60-70% savings) and is more cost-efficient for users.

**Workflow**: Read → Copy-Paste → Edit (not Read → Write)

## Tool: `copy_paste`

Copies a section of lines from one file and pastes them into another (or the same) file.

### Parameters

- `source_file` (string): Path to file to copy from
- `source_start_line` (integer): Starting line number (1-indexed, inclusive)
- `source_end_line` (integer): Ending line number (1-indexed, inclusive)
- `target_file` (string): Path to file to paste into
- `after_line` (integer): Insert position
  - `0` = prepend to beginning of file
  - `-1` = append to end of file
  - `N` = insert after line N

### Behavior

The tool automatically adds markers around pasted content:

```yaml
# begin paste
<copied content>
# end paste
```

This makes it easy to locate and edit the pasted section afterwards.

### Usage Guidelines

**Use this tool when:**
- Duplicating 15+ lines of content
- Content will be mostly similar (>70% unchanged)
- You'll make targeted edits afterwards using `search_replace`

**Don't use for:**
- Small sections (<15 lines) - use `search_replace` instead
- Heavily modified content (>30% changes) - generate from scratch
- Content that requires significant restructuring

### Response Format

```json
{
  "success": true,
  "source_lines_copied": 111,
  "pasted_beginning_at_line": 121,
  "estimated_tokens_saved": 2220
}
```

## Example Workflow

```python
# Step 1: Copy staging config to production
copy_paste(
    source_file="config/staging.yaml",
    source_start_line=10,
    source_end_line=120,
    target_file="config/production.yaml",
    after_line=-1  # Append to end
)

# Step 2: Make targeted edits
search_replace(
    file_path="config/production.yaml",
    old_string="# begin paste\ncluster: staging",
    new_string="# begin paste\ncluster: production"
)

search_replace(
    file_path="config/production.yaml",
    old_string="replicas: 2",
    new_string="replicas: 5"
)
```

## Use Cases

Perfect for:
- Creating environment-specific configs (dev/staging/prod)
- Duplicating multi-cluster deployments
- Copying similar service definitions
- Replicating monitoring rules across namespaces
- Any scenario with repeating patterns and minor variations

## Token Savings Examples

### Single duplication (100 lines)
- Without tool: 600 tokens
- With tool: 230 tokens
- **Savings: 370 tokens (62%)**

### Multiple duplications (5 environments × 100 lines)
- Without tool: 3,000 tokens
- With tool: 850 tokens
- **Savings: 2,150 tokens (72%)**

## License

MIT

