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

app = Server("hotkeys")


def analyze_code_content(lines: list[str]) -> dict:
    """
    Analyze code to detect functions, classes, and imports.
    Helps warn about potential issues when moving code.
    """
    analysis = {
        "functions": [],
        "classes": [],
        "imports": []
    }
    
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('def '):
            # Extract function name
            func_name = stripped.split('def ')[1].split('(')[0].strip()
            analysis["functions"].append(func_name)
        elif stripped.startswith('class '):
            # Extract class name
            class_name = stripped.split('class ')[1].split('(')[0].split(':')[0].strip()
            analysis["classes"].append(class_name)
        elif 'import ' in stripped and (stripped.startswith('import ') or stripped.startswith('from ')):
            analysis["imports"].append(stripped)
    
    return analysis


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="copy_paste",
            description=(
                "PREFERRED for DUPLICATING similar code/config when you want to KEEP the original. "
                "Copy a section of text and paste it elsewhere in the same or different file. "
                "This is MORE TOKEN-EFFICIENT than writing similar content from scratch. "
                "Use when duplicating content that is at least 15 lines long and will be mostly similar (>70% unchanged). "
                "After pasting, use search_replace to modify the pasted content if needed. "
                "NOTE: If you're MOVING/REFACTORING code (removing from one place and adding to another), use cut_paste instead. "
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
        ),
        Tool(
            name="cut_paste",
            description=(
                "PREFERRED for MOVING/REFACTORING code from one location to another. "
                "Cut (move) a section of text from source location and paste into target location, removing the original. "
                "This is MORE TOKEN-EFFICIENT than manually deleting and rewriting content. "
                "Use this for: refactoring (moving functions/classes to different files), reorganizing code, "
                "or any operation where you want to MOVE (not duplicate) content. "
                "Use when moving content that is at least 15 lines long. "
                "Response includes diffs for both files, warnings about moved imports/functions/classes, and exact line numbers. "
                "After pasting, use search_replace to modify if needed."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "source_file": {
                        "type": "string",
                        "description": "Path to file to cut from"
                    },
                    "source_start_line": {
                        "type": "integer",
                        "description": "Starting line number to cut (inclusive, 1-indexed)"
                    },
                    "source_end_line": {
                        "type": "integer",
                        "description": "Ending line number to cut (inclusive)"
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
    elif name == "cut_paste":
        return await handle_cut_paste(arguments)
    raise ValueError(f"Unknown tool: {name}")


async def handle_copy_paste(args: dict) -> list[TextContent]:
    """
    Handle the copy_paste tool call.
    
    Copies lines from source file and pastes them into target file.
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
        
        # Ensure copied lines end with newline if they don't already
        paste_block = []
        for line in copied_lines:
            if line and not line.endswith('\n'):
                paste_block.append(line + '\n')
            else:
                paste_block.append(line)
        
        new_lines = target_lines[:insert_pos] + paste_block + target_lines[insert_pos:]
        
        # Write back to disk
        os.makedirs(os.path.dirname(os.path.abspath(target_file)), exist_ok=True)
        with open(target_file, 'w', encoding='utf-8') as f:
            f.writelines(new_lines)
        
        # Calculate where paste began and ended (1-indexed)
        pasted_beginning_at_line = insert_pos + 1
        pasted_ending_at_line = insert_pos + len(paste_block)
        
        # Build response
        summary_lines = [
            "=" * 80,
            "COPY_PASTE COMPLETED",
            "=" * 80,
            f"✓ Copied {lines_copied} lines from {source_file} (lines {source_start}-{source_end})",
            f"✓ Pasted into {target_file} (lines {pasted_beginning_at_line}-{pasted_ending_at_line})",
            "=" * 80,
            ""
        ]
        
        summary = "\n".join(summary_lines)
        
        # Build result
        result = {
            "success": True,
            "operation": "copy_paste",
            "source": {
                "file": source_file,
                "lines": f"{source_start}-{source_end}",
                "lines_copied": lines_copied
            },
            "target": {
                "file": target_file,
                "pasted_at_lines": f"{pasted_beginning_at_line}-{pasted_ending_at_line}",
                "total_lines_after": len(new_lines)
            },
            "next_steps": [
                "Use search_replace to modify the pasted content if needed",
                "Add any needed imports to target file",
                "Use read_file to review the changes if needed"
            ]
        }
        
        # Combine summary with JSON for full context
        full_response = summary + json.dumps(result, indent=2)
        
        return [TextContent(
            type="text",
            text=full_response
        )]
        
    except Exception as e:
        return [TextContent(
            type="text",
            text=json.dumps({
                "success": False,
                "error": str(e)
            }, indent=2)
        )]


async def handle_cut_paste(args: dict) -> list[TextContent]:
    """
    Handle the cut_paste tool call.
    
    Cuts lines from source file and pastes them into target file,
    then removes the original lines from the source.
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
        
        lines_to_cut = source_end - source_start + 1
        if lines_to_cut < 15:
            return [TextContent(
                type="text",
                text=json.dumps({
                    "success": False,
                    "error": f"Only {lines_to_cut} lines to cut. This tool should only be used for 15+ lines. Use search_replace for smaller edits."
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
        
        # Extract the section to cut (convert to 0-indexed)
        cut_lines = source_lines[source_start - 1:source_end]
        lines_cut = len(cut_lines)
        
        # Check if source and target are the same file
        same_file = os.path.abspath(source_file) == os.path.abspath(target_file)
        
        if same_file:
            # Handle same-file case: need to adjust positions carefully
            # Determine insert position first
            if after_line == -1:
                insert_pos = len(source_lines)
            elif after_line == 0:
                insert_pos = 0
            else:
                if after_line > len(source_lines):
                    raise ValueError(
                        f"after_line ({after_line}) exceeds file length ({len(source_lines)} lines)"
                    )
                insert_pos = after_line
            
            # Ensure cut lines end with newline if they don't already
            paste_block = []
            for line in cut_lines:
                if line and not line.endswith('\n'):
                    paste_block.append(line + '\n')
                else:
                    paste_block.append(line)
            
            # Determine the order of operations based on positions
            # If pasting before the cut region, paste first then cut
            # If pasting after the cut region, cut first then paste
            
            if insert_pos < source_start - 1:
                # Paste before cut: insert first, then remove (with adjusted indices)
                new_lines = source_lines[:insert_pos] + paste_block + source_lines[insert_pos:]
                # Adjust cut indices due to insertion
                adjusted_start = source_start - 1 + len(paste_block)
                adjusted_end = source_end + len(paste_block)
                new_lines = new_lines[:adjusted_start] + new_lines[adjusted_end:]
                pasted_beginning_at_line = insert_pos + 1
            else:
                # Paste after cut: remove first, then insert
                new_lines = source_lines[:source_start - 1] + source_lines[source_end:]
                # Adjust insert position due to deletion
                adjusted_insert_pos = insert_pos - lines_cut
                if adjusted_insert_pos < 0:
                    adjusted_insert_pos = 0
                new_lines = new_lines[:adjusted_insert_pos] + paste_block + new_lines[adjusted_insert_pos:]
                pasted_beginning_at_line = adjusted_insert_pos + 1
            
            # Write the modified file
            with open(source_file, 'w', encoding='utf-8') as f:
                f.writelines(new_lines)
                
        else:
            # Different files: paste to target first, then remove from source
            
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
            
            # Ensure cut lines end with newline if they don't already
            paste_block = []
            for line in cut_lines:
                if line and not line.endswith('\n'):
                    paste_block.append(line + '\n')
                else:
                    paste_block.append(line)
            
            new_target_lines = target_lines[:insert_pos] + paste_block + target_lines[insert_pos:]
            
            # Write to target
            os.makedirs(os.path.dirname(os.path.abspath(target_file)), exist_ok=True)
            with open(target_file, 'w', encoding='utf-8') as f:
                f.writelines(new_target_lines)
            
            # Remove from source
            new_source_lines = source_lines[:source_start - 1] + source_lines[source_end:]
            with open(source_file, 'w', encoding='utf-8') as f:
                f.writelines(new_source_lines)
            
            pasted_beginning_at_line = insert_pos + 1
        
        # Analyze what was cut/moved
        cut_content_analysis = analyze_code_content(cut_lines)
        
        pasted_ending_at_line = pasted_beginning_at_line + len(paste_block) - 1
        
        # Build warnings based on analysis
        warnings = []
        if cut_content_analysis["imports"]:
            warnings.append(
                f"⚠️  Moved {len(cut_content_analysis['imports'])} import(s) - verify imports in both files"
            )
        if cut_content_analysis["functions"]:
            warnings.append(
                f"⚠️  Moved function(s): {', '.join(cut_content_analysis['functions'])} - check for references"
            )
        if cut_content_analysis["classes"]:
            warnings.append(
                f"⚠️  Moved class(es): {', '.join(cut_content_analysis['classes'])} - check for references"
            )
        
        # Build response
        same_file = os.path.abspath(source_file) == os.path.abspath(target_file)
        summary_lines = [
            "=" * 80,
            "CUT_PASTE COMPLETED",
            "=" * 80,
            f"✓ Cut {lines_cut} lines from {source_file} (lines {source_start}-{source_end})",
            f"✓ Pasted into {target_file} (lines {pasted_beginning_at_line}-{pasted_ending_at_line})",
            f"✓ Removed original content from source",
            ""
        ]
        
        if warnings:
            summary_lines.append("WARNINGS:")
            for warning in warnings:
                summary_lines.append(f"  {warning}")
            summary_lines.append("")
        
        summary_lines.extend([
            "=" * 80,
            ""
        ])
        
        summary = "\n".join(summary_lines)
        
        # Build result
        result = {
            "success": True,
            "operation": "cut_paste",
            "source": {
                "file": source_file,
                "lines_cut": f"{source_start}-{source_end}",
                "count": lines_cut
            },
            "target": {
                "file": target_file,
                "pasted_at_lines": f"{pasted_beginning_at_line}-{pasted_ending_at_line}"
            },
            "warnings": warnings,
            "moved_symbols": {
                "functions": cut_content_analysis["functions"],
                "classes": cut_content_analysis["classes"],
                "imports": cut_content_analysis["imports"]
            },
            "next_steps": [
                "Use read_file to review the changes in both files if needed",
                "Verify imports/dependencies are correct in both files",
                "Use search_replace to modify the pasted content if needed",
                "Add any needed imports to target file",
                "Remove unused imports from source file if needed"
            ]
        }
        
        full_response = summary + json.dumps(result, indent=2)
        
        return [TextContent(
            type="text",
            text=full_response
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

