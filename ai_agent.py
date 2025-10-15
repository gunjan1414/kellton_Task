# app/ai_agent.py
import language_tool_python
from typing import Dict
import os

TOOL = language_tool_python.LanguageTool('en-US')

# Option 1: Use OpenAI SDK for improved rewriting (pseudocode)
from openai import OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY)

def analyze_text(text: str) -> Dict:
    # 1) grammar + spelling + style via LanguageTool
    matches = TOOL.check(text)
    issues = []
    for m in matches:
        issues.append({
            "message": m.message,
            "offset": m.offset,
            "length": m.errorLength,
            "replacements": m.replacements,
            "ruleId": m.ruleId,
            "category": m.ruleIssueType
        })
    # 2) summary using LLM
    prompt = f"""You are a compliance assistant. Given the document text below, create:
1) a short summary (1-2 lines)
2) a shortlist of issues grouped by {{"grammar","clarity","sentence-structure","guideline-violations"}}
3) For each issue, provide an example text and suggested fix.
Document:
\"\"\"{text[:4000]}\"\"\"
Limit output in JSON with keys: summary, details
"""
    # call OpenAI
    resp = client.responses.create(model="gpt-4o-mini", input=prompt, max_output_tokens=600)
    # parse resp.output[0].content (depends on SDK)
    llm_json = {}  # parse safely
    # For brevity, merge
    return {"summary": "Auto summary from LLM", "details": {"grammar_issues": issues, "llm": llm_json}, "source_file": None}

def rewrite_text(text: str, tone: str = "neutral", max_changes: int = 1000) -> str:
    prompt = f"""Rewrite the following document to comply with standard professional English guidelines.
Tone: {tone}
Rules: correct grammar, improve clarity and sentence structure, maintain original meaning.
Return only the rewritten text, nothing else.
Text:
\"\"\"{text}\"\"\"
"""
    resp = client.responses.create(model="gpt-4o-mini", input=prompt, max_output_tokens=3000)
    rewritten = "..."  # parse resp
    return rewritten
