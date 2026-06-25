"""
AI-Powered Fleet Diagnostic Remediation Tool.
Implements a MULTI-EXPERT AI Router, Worker, and Aggregator architecture.
"""
import json
import os
import urllib.request
import glob
import re
import time
import logging
import sys
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))

def load_config():
    """Load configuration from config.json."""
    config_path = os.path.join(SCRIPT_DIR, "config.json")
    if not os.path.exists(config_path):
        logging.error("Configuration file not found at: %s", config_path)
        sys.exit(1)
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)

CONFIG = load_config()

DIAGNOSTICS_DIR = os.path.join(ROOT_DIR, "robot_diag", "diagnostics")
API_HOST = os.getenv("LLM_API_HOST", CONFIG.get("api_host", "localhost"))
API_PORT = os.getenv("LLM_API_PORT", str(CONFIG.get("api_port", 11434)))
API_URL = f"http://{API_HOST}:{API_PORT}/api/generate"

ROUTER_MODEL = os.getenv("LLM_MODEL_NAME", CONFIG.get("model_name", "mistral:latest"))
AGGREGATOR_MODEL = os.getenv("LLM_MODEL_NAME", CONFIG.get("model_name", "mistral:latest"))

PROMPT_FILES = {
    "linux": "linux_expert.txt",
    "hardware": "hardware_expert.txt",
    "sre": "sre_expert.txt",
    "movai": "movai_expert.txt",
    "ui": "ui_expert.txt"
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

def call_ollama(model_name, system_prompt, user_prompt, retries=2):
    payload = {
        "model": model_name,
        "system": system_prompt,
        "prompt": user_prompt,
        "stream": False,
        "options": {"temperature": 0.1, "num_ctx": 8192, "num_predict": 400}
    }
    attempt = 0
    while attempt <= retries:
        try:
            data = json.dumps(payload).encode('utf-8')
            req = urllib.request.Request(API_URL, data=data, headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=300) as response:
                result = json.loads(response.read().decode('utf-8')).get("response", "")
                if not result: raise ValueError("Empty response")
                return result
        except Exception as e:
            attempt += 1
            if attempt > retries: return ""
            time.sleep(2)

def ai_router(report_data):
    """Router: Analyzes the report and identifies ALL required expert categories."""
    system_prompt = (
        "You are a Router. Analyze the health report and identify ALL categories of issues present.\n"
        "Available categories: linux, hardware, sre, movai, ui.\n"
        "Return a comma-separated list of the required categories (e.g., 'hardware, linux').\n"
        "Return ONLY the category names, nothing else."
    )
    user_prompt = f"Categorize this health report:\n{json.dumps(report_data, indent=2)}"
    ai_decision = call_ollama(ROUTER_MODEL, system_prompt, user_prompt).strip().lower()

    selected_experts = []
    for category in PROMPT_FILES.keys():
        if category in ai_decision:
            selected_experts.append(category)
    if not selected_experts:
        return ["sre"]
    return selected_experts

def extract_commands(ai_response):
    """Universal extractor focused on terminal markdown blocks and inline code strings."""
    commands = []
    block_pattern = r"```[a-zA-Z]*\s*(.*?)\s*```"
    block_matches = re.findall(block_pattern, ai_response, re.DOTALL)
    for match in block_matches:
        for line in match.split('\n'):
            line_clean = line.split('#')[0].strip()
            if line_clean: commands.append(line_clean)

    inline_pattern = r"`([^`\n]+)`"
    inline_matches = re.findall(inline_pattern, ai_response)
    for match in inline_matches:
        match_clean = match.strip()
        if any(match_clean.startswith(kw) for kw in ["sudo", "systemctl", "apt", "curl", "ping", "ufw", "iptables", "sensors", "lsmod", "lspci", "git", "cd"]):
            commands.append(match_clean)

    return list(dict.fromkeys(commands))

def clean_command_links(cmd_text):
    """
    🔒 LINK PURGE IN COMMANDS: Removes any command attempting external downloads (curl/wget/git clone)
    or cleans URLs out of the command strings.
    """
    cmd_lower = cmd_text.lower()

    if "git clone" in cmd_lower or "curl" in cmd_lower or "wget" in cmd_lower:
        return None

    cmd_text = re.sub(r"https?://[^\s]+", "", cmd_text)
    cmd_text = re.sub(r"git@[^\s]+", "", cmd_text)

    return cmd_text.strip()

def clean_summary_text(text):
    """🧹 SUMMARY PROTECTION: Removes markdown code blocks, backticks, and URLs."""
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"`[^`\n]*`", "", text)
    text = re.sub(r"https?://[^\s]+", "", text)

    lines = text.split('\n')
    cleaned_lines = []
    for line in lines:
        line_strip = line.strip().lower()
        if any(line_strip.startswith(cmd) for cmd in ["sudo ", "systemctl ", "apt ", "ufw ", "iptables ", "lspci ", "lsmod ", "sensors ", "curl ", "git "]):
            continue
        cleaned_lines.append(line)

    return "\n".join(cleaned_lines).strip()

def load_expert_prompt(category: str) -> str:
    filename = PROMPT_FILES.get(category.lower(), "linux_expert.txt")
    prompt_path = os.path.join(SCRIPT_DIR, "Prompts", filename)
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    except:
        return "You are a helpful expert."

def process_reports():
    json_files = glob.glob(os.path.join(DIAGNOSTICS_DIR, "*.json"))
    for filepath in json_files:
        filename = os.path.basename(filepath)

        print("\n" + "="*80)
        logging.info("Processing: %s", filename)
        print("-"*80)

        with open(filepath, 'r', encoding='utf-8') as f:
            report_data = json.load(f)

        needed_experts = ai_router(report_data)
        logging.info("Experts selected by Router: %s", [e.upper() for e in needed_experts])

        if not needed_experts:
            logging.info("🎉 No critical issues found. System is healthy for %s", filename)
            report_data["AI_Analysis"] = {
                "Experts": [],
                "Model": CONFIG.get("model_name", "mistral:latest"),
                "Execution_Metadata": {
                    "Timestamp": datetime.now().isoformat(),
                    "Processing_Time_Seconds": 0.0
                },
                "Summary": "## System Status Summary\n- No critical components or issues were identified by the AI Routing layers. All operational parameters are within standard thresholds.",
                "Commands": {}
            }
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(report_data, f, indent=4, ensure_ascii=False)
            continue

        agent_model = CONFIG.get("model_name", "mistral:latest")
        combined_summaries = []
        combined_commands = {}
        seen_global_commands = set()

        start_time = time.time()

        for category in needed_experts:
            category_upper = category.upper()
            logging.info("-> Executing Analysis for Expert: [%s]", category_upper)

            user_prompt = ""
            system_prompt = load_expert_prompt(category)

            if category.lower() == "movai":
                runbook_path = os.path.join(SCRIPT_DIR, "runbook.txt")
                if os.path.exists(runbook_path):
                    with open(runbook_path, "r", encoding="utf-8") as f:
                        runbook_text = f.read()
                    logging.info("📖 [SUCCESS] Loaded MOV.AI Runbook (%d characters) for prompt injection.", len(runbook_text))
                    user_prompt = f"RUNBOOK_DATA:\n{runbook_text}\n\nDIAGNOSTIC_LOG:\n{json.dumps(report_data, indent=2)}"
                else:
                    logging.warning("⚠️ Runbook not found at planned path: %s", runbook_path)
                    user_prompt = f"DIAGNOSTIC:\n{json.dumps(report_data, indent=2)}"
            else:
                user_prompt = f"DIAGNOSTIC:\n{json.dumps(report_data, indent=2)}"

            raw_worker = call_ollama(agent_model, system_prompt, user_prompt)

            aggregator_prompt = (
                f"You are the Aggregator Editor. Your ONLY task is to write a high-level text explanation "
                f"describing the issues found in {category_upper}. Use plain conversational text bullet points.\n"
                "ABSOLUTE RULES:\n"
                "1. DO NOT include any command lines, backticks, code lines, or terminal operations.\n"
                "2. Simply explain WHAT the problem is in plain english text.\n"
                "3. CRITICAL: DO NOT include any hyperlinks, URLs, or web links anywhere in the output.\n"
                f"Start directly with '## {category_upper} Summary'."
            )

            final_markdown = call_ollama(AGGREGATOR_MODEL, aggregator_prompt, f"Notes:\n{raw_worker}")

            #sanitized_summary = clean_summary_text(final_markdown)
            sanitized_summary = final_markdown  # Keep the summary as-is for now, without cleaning
            raw_commands = extract_commands(raw_worker)

            filtered_expert_commands = []
            for cmd in raw_commands:
                cmd_cleaned = clean_command_links(cmd)
                if not cmd_cleaned:
                    continue

                cmd_lower = cmd_cleaned.lower()

                if category.lower() == "hardware":
                    prohibited_hw = ["systemctl", "docker", "netstat", "ufw", "iptables", "mosquitto", "lsof", "port"]
                    if any(x in cmd_lower for x in prohibited_hw):
                        continue

                if category.lower() == "ui":
                    prohibited_ui = ["lspci", "lsmod", "sensors", "smartctl", "iptables", "docker"]
                    if any(x in cmd_lower for x in prohibited_ui):
                        continue

                if cmd_cleaned not in seen_global_commands:
                    filtered_expert_commands.append(cmd_cleaned)
                    seen_global_commands.add(cmd_cleaned)

            if category.lower() == "movai" and ("UNKNOWN_" in sanitized_summary or not raw_commands):
                logging.warning("⚠️ The MOVAI Expert failed to find a solution in the Runbook.")
                combined_summaries.append(f"## [MOVAI] Evaluation\nCRITICAL NOTICE: Log signature not found in local MOV.AI Runbook. Escalate to L3 Engineering.")
                combined_commands[category_upper] = []
            else:
                if sanitized_summary:
                    combined_summaries.append(sanitized_summary)
                combined_commands[category_upper] = filtered_expert_commands

        exec_time = round(time.time() - start_time, 2)

        report_data["AI_Analysis"] = {
            "Experts": [e.upper() for e in needed_experts],
            "Model": agent_model,
            "Execution_Metadata": {
                "Timestamp": datetime.now().isoformat(),
                "Processing_Time_Seconds": exec_time
            },
            "Summary": "\n\n".join(combined_summaries),
            "Commands": combined_commands
        }

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, indent=4, ensure_ascii=False)

        logging.info("✅ Finished Multi-Pipeline: %s | Time: %.2fs", filename, exec_time)
        print("="*80 + "\n")

if __name__ == "__main__":
    process_reports()
