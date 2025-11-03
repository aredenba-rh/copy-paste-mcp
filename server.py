#!/usr/bin/env python3
"""
MCP Server for file copy-paste operations.
Optimizes token usage by allowing Claude to duplicate large blocks of similar content.
"""
import json
import os
from pathlib import Path

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

app = Server("copy-paste")


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="copy_paste",
            description=(
                "PREFERRED for duplicating similar code/config. Copy a section of text and paste it "
                "elsewhere in the same or different file. This is MORE TOKEN-EFFICIENT than writing "
                "similar content from scratch. Use when duplicating content that is at least 15 lines "
                "long and will be mostly similar (>70% unchanged). After pasting, use search_replace "
                "to modify the pasted content. The copied content is automatically marked with "
                "'# begin paste' and '# end paste' comments for easy reference. "
                "ALWAYS prefer this over generating similar content manually."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "source_file": {
                        "type": "string",
                        "description": "Path to file to copy from"
                    },
                    "source_start_line": {
                        "type": "integer",
                        "description": "Starting line number to copy (inclusive, 1-indexed)"
                    },
                    "source_end_line": {
                        "type": "integer",
                        "description": "Ending line number to copy (inclusive)"
                    },
                    "target_file": {
                        "type": "string",
                        "description": "Path to file to paste into (can be same as source)"
                    },
                    "after_line": {
                        "type": "integer",
                        "description": "Insert after this line number. Use 0 to prepend to file, -1 to append to file"
                    }
                },
                "required": [
                    "source_file",
                    "source_start_line", 
                    "source_end_line",
                    "target_file",
                    "after_line"
                ]
            }
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "copy_paste":
        return await handle_copy_paste(arguments)
    raise ValueError(f"Unknown tool: {name}")


async def handle_copy_paste(args: dict) -> list[TextContent]:
    """
    Handle the copy_paste tool call.
    
    Copies lines from source file and pastes them into target file with markers.
    """
    try:
        source_file = os.path.expanduser(args["source_file"])
        source_start = args["source_start_line"]
        source_end = args["source_end_line"]
        target_file = os.path.expanduser(args["target_file"])
        after_line = args["after_line"]
        
        # Validation
        if source_start < 1:
            raise ValueError(f"source_start_line must be >= 1, got {source_start}")
        if source_end < source_start:
            raise ValueError(f"source_end_line ({source_end}) must be >= source_start_line ({source_start})")
        
        lines_to_copy = source_end - source_start + 1
        if lines_to_copy < 15:
            return [TextContent(
                type="text",
                text=json.dumps({
                    "success": False,
                    "error": f"Only {lines_to_copy} lines to copy. This tool should only be used for 15+ lines. Use search_replace for smaller edits."
                }, indent=2)
            )]
        
        # Read source lines
        if not os.path.exists(source_file):
            raise FileNotFoundError(f"Source file not found: {source_file}")
            
        with open(source_file, 'r', encoding='utf-8') as f:
            source_lines = f.readlines()
        
        if source_end > len(source_lines):
            raise ValueError(
                f"source_end_line ({source_end}) exceeds file length ({len(source_lines)} lines)"
            )
        
        # Extract the section to copy (convert to 0-indexed)
        copied_lines = source_lines[source_start - 1:source_end]
        lines_copied = len(copied_lines)
        
        # Read target file (or create empty if doesn't exist)
        if os.path.exists(target_file):
            with open(target_file, 'r', encoding='utf-8') as f:
                target_lines = f.readlines()
        else:
            target_lines = []
        
        # Determine insert position
        if after_line == -1:
            insert_pos = len(target_lines)
        elif after_line == 0:
            insert_pos = 0
        else:
            if after_line > len(target_lines):
                raise ValueError(
                    f"after_line ({after_line}) exceeds target file length ({len(target_lines)} lines)"
                )
            insert_pos = after_line
        
        # Build new content with markers
        paste_block = ["# begin paste\n"] + copied_lines + ["# end paste\n"]
        
        # Ensure copied lines end with newline if they don't already
        for i in range(1, len(paste_block) - 1):  # Skip markers
            if paste_block[i] and not paste_block[i].endswith('\n'):
                paste_block[i] += '\n'
        
        new_lines = target_lines[:insert_pos] + paste_block + target_lines[insert_pos:]
        
        # Write back
        os.makedirs(os.path.dirname(os.path.abspath(target_file)), exist_ok=True)
        with open(target_file, 'w', encoding='utf-8') as f:
            f.writelines(new_lines)
        
        # Calculate where paste began (1-indexed)
        pasted_beginning_at_line = insert_pos + 1
        
        # Estimate token savings
        estimated_tokens_saved = lines_copied * 20  # Conservative estimate
        
        result = {
            "success": True,
            "source_lines_copied": lines_copied,
            "pasted_beginning_at_line": pasted_beginning_at_line,
            "estimated_tokens_saved": estimated_tokens_saved,
            "next_step": "Use search_replace to modify the pasted content between '# begin paste' and '# end paste' markers"
        }
        
        return [TextContent(
            type="text",
            text=json.dumps(result, indent=2)
        )]
        
    except Exception as e:
        return [TextContent(
            type="text",
            text=json.dumps({
                "success": False,
                "error": str(e)
            }, indent=2)
        )]


if __name__ == "__main__":
    import asyncio
    
    async def main():
        async with stdio_server() as (read_stream, write_stream):
            await app.run(
                read_stream,
                write_stream,
                app.create_initialization_options()
            )
    
    asyncio.run(main())

