#!/usr/bin/env python3
"""
MCP Server for file copy-paste operations.
Optimizes token usage by allowing Claude to duplicate large blocks of similar content.
"""
import json
import os
from pathlib import Path
import difflib

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

app = Server("hotkeys")


def generate_diff(old_lines: list[str], new_lines: list[str], filepath: str) -> str:
    """
    Generate a unified diff showing what changed in a file.
    This helps the agent see red/green style changes.
    """
    diff = difflib.unified_diff(
        old_lines,
        new_lines,
        fromfile=f"{filepath} (before)",
        tofile=f"{filepath} (after)",
        lineterm=''
    )
    return '\n'.join(diff)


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
                "Prepares a copy-paste operation and returns the complete new file content. "
                "This is MORE TOKEN-EFFICIENT than writing similar content from scratch. "
                "Use when duplicating content that is at least 15 lines long and will be mostly similar (>70% unchanged). "
                "The tool returns new file contents that you MUST write using the 'write' tool. "
                "This ensures Cursor tracks the changes in its agent session summary. "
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
                "Prepares a cut-paste (move) operation and returns new file contents for BOTH files. "
                "This is MORE TOKEN-EFFICIENT than manually deleting and rewriting content. "
                "Use this for: refactoring (moving functions/classes to different files), reorganizing code, "
                "or any operation where you want to MOVE (not duplicate) content. "
                "Use when moving content that is at least 15 lines long. "
                "The tool returns new contents for both source and target files that you MUST write using the 'write' tool. "
                "This ensures Cursor tracks BOTH file changes in its agent session summary. "
                "Response includes diffs, warnings about moved imports/functions/classes, and exact line numbers."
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
    
    Prepares the copy-paste operation and returns new file contents
    for the agent to write using Cursor's native tools.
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
        
        # Keep original target for diff generation
        original_target_lines = target_lines.copy()
        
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
        
        # DON'T write - return content for agent to write using Cursor's tools
        # This ensures Cursor tracks the changes
        new_file_content = "".join(new_lines)
        
        # Calculate where paste began and ended (1-indexed)
        pasted_beginning_at_line = insert_pos + 1
        pasted_ending_at_line = insert_pos + len(paste_block)
        
        # Estimate token savings
        estimated_tokens_saved = lines_copied * 20  # Conservative estimate
        
        # Analyze what was copied
        copied_content_analysis = analyze_code_content(copied_lines)
        
        # Generate diff to show what changed
        diff_output = generate_diff(original_target_lines, new_lines, target_file)
        
        # Build response with clear instructions for the agent
        summary_lines = [
            "=" * 80,
            "COPY_PASTE OPERATION PREPARED",
            "=" * 80,
            f"✓ Copied {lines_copied} lines from {source_file} (lines {source_start}-{source_end})",
            f"✓ Ready to paste into {target_file} at lines {pasted_beginning_at_line}-{pasted_ending_at_line})",
            "",
            "⚠️  ACTION REQUIRED: You must now use the 'write' tool to apply this change!",
            "",
            "FILES TO MODIFY:",
            f"  • {target_file} - {len(paste_block)} lines will be added",
            "",
        ]
        
        if copied_content_analysis["functions"] or copied_content_analysis["classes"]:
            summary_lines.append("CONTENT COPIED:")
            if copied_content_analysis["functions"]:
                summary_lines.append(f"  • Functions: {', '.join(copied_content_analysis['functions'])}")
            if copied_content_analysis["classes"]:
                summary_lines.append(f"  • Classes: {', '.join(copied_content_analysis['classes'])}")
            summary_lines.append("")
        
        summary_lines.extend([
            "=" * 80,
            "",
            "DIFF (showing changes to target file):",
            ""
        ])
        
        summary = "\n".join(summary_lines)
        
        # Build detailed result with instructions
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
                "new_content": new_file_content,
                "pasted_at_lines": f"{pasted_beginning_at_line}-{pasted_ending_at_line}",
                "total_lines_after": len(new_lines)
            },
            "copied_content_analysis": copied_content_analysis,
            "diff": diff_output,
            "estimated_tokens_saved": estimated_tokens_saved,
            "REQUIRED_ACTION": {
                "instruction": f"IMMEDIATELY use the 'write' tool with file_path='{target_file}' and contents=result['target']['new_content']",
                "why": "This ensures Cursor tracks the file modification in its change summary"
            },
            "next_steps": [
                f"1. CRITICAL: Call write tool with file_path='{target_file}' and the new_content above",
                "2. Review the diff to understand what changed",
                "3. Use search_replace to modify the pasted content if needed",
                "4. Add any needed imports to target file"
            ]
        }
        
        # Combine summary with JSON for full context
        full_response = summary + diff_output + "\n\n" + json.dumps(result, indent=2)
        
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
    
    Prepares cut-paste operation and returns new file contents
    for the agent to write using Cursor's native tools.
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
        
        # Keep original source for diff generation
        original_source_lines = source_lines.copy()
        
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
            
            # DON'T write - return content for agent to write using Cursor's tools
            new_source_content = "".join(new_lines)
            new_target_content = None  # Same file
                
        else:
            # Different files: paste to target first, then remove from source
            
            # Read target file (or create empty if doesn't exist)
            if os.path.exists(target_file):
                with open(target_file, 'r', encoding='utf-8') as f:
                    target_lines = f.readlines()
            else:
                target_lines = []
            
            # Keep original target for diff generation
            original_target_lines = target_lines.copy()
            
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
            
            # DON'T write - return content for agent to write using Cursor's tools
            new_source_lines = source_lines[:source_start - 1] + source_lines[source_end:]
            new_source_content = "".join(new_source_lines)
            new_target_content = "".join(new_target_lines)
            
            pasted_beginning_at_line = insert_pos + 1
        
        # Estimate token savings
        estimated_tokens_saved = lines_cut * 20  # Conservative estimate
        
        # Analyze what was cut/moved
        cut_content_analysis = analyze_code_content(cut_lines)
        
        # Generate diffs for both files
        if same_file:
            source_diff = generate_diff(original_source_lines, new_lines, source_file)
            target_diff = None
        else:
            source_diff = generate_diff(original_source_lines, new_source_lines, source_file)
            target_diff = generate_diff(original_target_lines, new_target_lines, target_file)
        
        pasted_ending_at_line = pasted_beginning_at_line + len(paste_block) - 1
        
        # Build warnings based on analysis
        warnings = []
        if cut_content_analysis["imports"]:
            warnings.append(
                f"⚠️  Moved {len(cut_content_analysis['imports'])} import statement(s) - verify imports in both files"
            )
        if cut_content_analysis["functions"]:
            warnings.append(
                f"⚠️  Moved function(s): {', '.join(cut_content_analysis['functions'])} - check for references in source file"
            )
        if cut_content_analysis["classes"]:
            warnings.append(
                f"⚠️  Moved class(es): {', '.join(cut_content_analysis['classes'])} - check for references in source file"
            )
        
        # Build response with clear instructions for the agent
        summary_lines = [
            "=" * 80,
            "CUT_PASTE OPERATION PREPARED (CODE TO BE MOVED/REFACTORED)",
            "=" * 80,
            f"✓ Cut {lines_cut} lines from {source_file} (lines {source_start}-{source_end})",
            f"✓ Ready to paste into {target_file} (will be at lines {pasted_beginning_at_line}-{pasted_ending_at_line})",
            f"✓ Original content will be removed from source file",
            "",
            "⚠️  ACTION REQUIRED: You must now use the 'write' tool to apply these changes!",
            "",
            "FILES TO MODIFY:",
        ]
        
        if same_file:
            summary_lines.append(f"  • {source_file} - content will be moved within same file (1 write needed)")
        else:
            summary_lines.append(f"  • {source_file} - {lines_cut} lines to be removed (write #1)")
            summary_lines.append(f"  • {target_file} - {len(paste_block)} lines to be added (write #2)")
        
        summary_lines.append("")
        
        if cut_content_analysis["functions"] or cut_content_analysis["classes"]:
            summary_lines.append("CONTENT MOVED:")
            if cut_content_analysis["functions"]:
                summary_lines.append(f"  • Functions: {', '.join(cut_content_analysis['functions'])}")
            if cut_content_analysis["classes"]:
                summary_lines.append(f"  • Classes: {', '.join(cut_content_analysis['classes'])}")
            summary_lines.append("")
        
        if warnings:
            summary_lines.append("WARNINGS:")
            for warning in warnings:
                summary_lines.append(f"  {warning}")
            summary_lines.append("")
        
        summary_lines.extend([
            "=" * 80,
            "",
        ])
        
        if not same_file:
            summary_lines.extend([
                f"DIFF for {source_file} (content removed):",
                ""
            ])
        
        summary = "\n".join(summary_lines)
        
        # Build detailed result with instructions
        if same_file:
            result = {
                "success": True,
                "operation": "cut_paste",
                "same_file": True,
                "source": {
                    "file": source_file,
                    "lines_cut": f"{source_start}-{source_end}",
                    "count": lines_cut,
                    "diff": source_diff,
                    "new_content": new_source_content
                },
                "target": {
                    "file": target_file,
                    "pasted_at_lines": f"{pasted_beginning_at_line}-{pasted_ending_at_line}",
                    "note": "Same as source file"
                },
                "moved_content_analysis": cut_content_analysis,
                "estimated_tokens_saved": estimated_tokens_saved,
                "warnings": warnings,
                "REQUIRED_ACTION": {
                    "instruction": f"IMMEDIATELY use 'write' tool with file_path='{source_file}' and contents=result['source']['new_content']",
                    "why": "This ensures Cursor tracks the file modification in its change summary"
                },
                "next_steps": [
                    f"1. CRITICAL: Call write tool with file_path='{source_file}' and the new_content from source",
                    "2. Review the diff to understand what changed",
                    "3. Use search_replace to modify if needed",
                    "4. **CRITICAL**: Verify imports/dependencies are still correct"
                ]
            }
        else:
            result = {
                "success": True,
                "operation": "cut_paste",
                "same_file": False,
                "source": {
                    "file": source_file,
                    "lines_cut": f"{source_start}-{source_end}",
                    "count": lines_cut,
                    "diff": source_diff,
                    "new_content": new_source_content
                },
                "target": {
                    "file": target_file,
                    "pasted_at_lines": f"{pasted_beginning_at_line}-{pasted_ending_at_line}",
                    "diff": target_diff,
                    "new_content": new_target_content
                },
                "moved_content_analysis": cut_content_analysis,
                "estimated_tokens_saved": estimated_tokens_saved,
                "warnings": warnings,
                "REQUIRED_ACTION": {
                    "instructions": [
                        f"1. IMMEDIATELY use 'write' tool with file_path='{source_file}' and contents=result['source']['new_content']",
                        f"2. IMMEDIATELY use 'write' tool with file_path='{target_file}' and contents=result['target']['new_content']"
                    ],
                    "why": "This ensures Cursor tracks BOTH file modifications in its change summary"
                },
                "next_steps": [
                    f"1. CRITICAL: Call write tool for '{source_file}' with new_content from source",
                    f"2. CRITICAL: Call write tool for '{target_file}' with new_content from target",
                    "3. Review both diffs to understand what changed in each file",
                    "4. **CRITICAL**: Verify imports/dependencies are correct in both files",
                    "5. Use search_replace to modify if needed",
                    "6. Add any needed imports to target file",
                    "7. Remove unused imports from source file if needed"
                ]
            }
        
        # Combine summary with diffs and JSON
        full_response_parts = [summary, source_diff]
        
        if not same_file and target_diff:
            full_response_parts.extend([
                "\n",
                "=" * 80,
                f"DIFF for {target_file} (content added):",
                "",
                target_diff
            ])
        
        full_response_parts.extend([
            "\n",
            "=" * 80,
            "DETAILED OPERATION INFO:",
            "",
            json.dumps(result, indent=2)
        ])
        
        full_response = "\n".join(str(part) for part in full_response_parts)
        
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

