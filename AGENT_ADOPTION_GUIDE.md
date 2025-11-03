# Getting Claude to Use Copy-Paste Paradigm

## The Challenge

By default, Claude (and most LLMs) are trained to generate code from scratch. Getting them to adopt a "copy-paste first" paradigm requires intentional prompting and tool design.

## Most Effective Strategies (Ranked)

### 1. **Explicit User Instructions** (90% effective)
At the START of every coding conversation, include:

> "IMPORTANT: Use copy-paste workflow. When creating similar code (15+ lines), use copy_paste tool FIRST, then search_replace to edit. Never write similar content from scratch - this wastes tokens."

This direct instruction has the highest impact.

### 2. **Tool Description Optimization** (70% effective)
Use these keywords in tool description:
- "PREFERRED" - signals priority
- "MORE TOKEN-EFFICIENT" - explains why
- "ALWAYS prefer this over" - creates strong preference

### 3. **Project .cursorrules File** (60% effective)
Cursor reads this file automatically for context about how to work with your project.

### 4. **Custom Instructions in Cursor Settings** (50% effective)
Global instructions that apply to all chats.

### 5. **Tool Response Guidance** (30% effective)
Return helpful "next_step" hints in the tool response.

## Why This is Hard

1. **Training Data Bias**: LLMs are trained on code that was written from scratch, not copy-pasted
2. **Context Window**: Agent may not "see" similar code to copy from
3. **Workflow Complexity**: Copy → Edit is 2+ steps vs Write (1 step)
4. **Tool Discovery**: Agent needs to know the tool exists and when to use it

## Improving Adoption

### Make It Obvious
```python
# In tool description
"PREFERRED for duplicating similar code..."  # Start with this
"MORE TOKEN-EFFICIENT than writing..."       # Explain benefit
"ALWAYS prefer this over..."                 # Strong directive
```

### Reduce Friction
- Lower the 15-line threshold to 10 lines
- Auto-detect when similar code exists
- Return clear "next step" instructions

### Prompt Engineering in Conversation
When you want Claude to use copy-paste, phrase requests like:

✅ Good: "Copy the UserController and create an AdminController based on it"
✅ Good: "Duplicate staging.yaml to create production.yaml with these changes: ..."

❌ Bad: "Create an AdminController similar to UserController"
❌ Bad: "Create production.yaml with these settings: ..."

The word "copy" or "duplicate" triggers the pattern.

## Expected Results

With all strategies combined:
- **70-80%** of eligible scenarios will use copy-paste
- **Some resistance** for small files (agents prefer simpler workflows)
- **High adoption** when explicitly requested

## Testing the Paradigm

Create test scenarios:
1. Ask: "Create a new config/production.yaml based on config/staging.yaml, changing host to prod.example.com"
2. Observe: Did it use copy_paste?
3. If not: Add more explicit instruction like "Use copy_paste tool for this"

## Advanced: Future Improvements

1. **Auto-detection**: Tool could scan codebase and suggest: "Found similar file X, copy it?"
2. **Similarity scoring**: Analyze code and auto-recommend when to copy
3. **Multi-copy operations**: Copy from multiple sources at once
4. **Template extraction**: Identify common patterns worth copy-pasting

## The Reality

**You cannot force Claude to always use this paradigm.** But with good prompting and tool design, you can achieve 70-80% adoption in eligible scenarios. The agent will still sometimes prefer to write from scratch, especially for:
- Small changes (<15 lines)
- Highly different output
- When it's genuinely faster to write than copy+edit

The key is making copy-paste the **path of least resistance** for the agent.

