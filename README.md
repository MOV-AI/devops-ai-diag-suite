# 🤖 Robot Diagnostic & Health Check Tool

The Fleet Diagnostic Suite is an industrial-grade solution for real-time health auditing and autonomous remediation of robotic fleets. By combining low-level kernel/hardware telemetry with a multi-agent AI pipeline, this suite identifies and resolves "silent" failures—such as network desynchronization, storage health degradation, and service timeouts—before they impact fleet operations.

---

##  Overview

The suite consists of two main components:

  * **Python Health Agent** (check_robot.py): A high-performance agent that gathers real-time metrics (Disk, Wi-Fi, Docker, Redis) from the Linux Kernel’s native virtual files, ensuring sub-millisecond          execution with negligible CPU impact.

  * **Ansible Orchestrator**: Automates fleet-wide execution, pulling raw telemetry from multiple robots into a centralized management station.

  * **AI Remediation Engine** (ai_remediation.py): An intelligent edge processing layer using a Router-Worker-Aggregator pattern:

      - Extract: Ingests JSON telemetry payloads.

      - Route (Deterministic): Pure Python-based routing logic for zero-latency classification of issues.

      - Analyze (Expert Workers): Domain-specific local models (Ollama) analyze telemetry to pinpoint root causes.

      - Aggregate: Consolidates expert findings into a clean, prioritized Markdown action plan with idempotent bash remediation commands.

##  Monitored Metrics

* **Filesystem & Storage**:
   * **Disk Usage**: Monitors % utilization across all mount points, focusing on /, /home, and /var.

     🚨 Alert Threshold: Triggers a CRITICAL status if usage exceeds 90%.

   * **Read-Only Protection**: Verifies if partitions are mounted as rw (Read-Write). If a hardware failure forces a disk into ro (Read-Only) mode, the robot becomes a "brick."
   * **Docker Storage**: Audits image, volume, and build cache utilization to prevent deployment blocks.
   * **NVMe Storage Health**: Audist the physical state of the primary `nvme0n1` controller, ensuring the storage hardware is active and responsive without impacting operational loops.
   * **Execution Time:** The script executes in less than a millisecond. By interfacing directly with the Linux Kernel's native virtual files, it performs all checks instantly without hogging CPU cycles.

* **Network & Connectivity**:
   * **WIFI Characteristics**: Direct extraction from /proc/net/wireless to capture Link Quality, Signal Level (RSSI), and Noise Level.
   * **Docker Registry**: Tests TCP port 5000 access and performs a docker pull test with error handling to prevent double-tagging issues (e.g., latest:latest).
   * **Redis Connectivity**: Confirms the robot can successfully reach the Manager’s Redis instance for real-time data exchange.
   * **Inter‑VLAN**: Validates communication between different industrial network segments.
   * **Cloud Connectivity**: Validates HTTPS access to MOV.AI endpoints (e.g., artifacts.cloud.mov.ai on port 443) instead of generic ICMP pings.

* **System State & Precision**:
   * **Time Synchronization (NTP)**: Measures System Offset and Jitter via chronyc.

     ⚠️ Criticality: Offsets > 100ms trigger alerts, as high drift causes mTLS handshake failures, log misalignment, and sensor desync.

   * **mTLS Handshake Latency**: Measures the duration of the secure SSL handshake between the robot and the Manager. Detects timeouts caused by expired certificates or clock skew.
   * **Critical Services**: Monitors systemd status for: teleport, docker, chrony, and ntpd.
   * **RAM_Used_MB:** Features a minimal and stable memory footprint, consuming less than 0.2% of a standard robot's available RAM.
   * **CPU Usage:** Represents a negligible load on a single CPU core, ensuring that background diagnostics will never cause lag or latency in the robot's primary navigation or safety services.
   * **Impact Level:** An automatic classification confirming that the agent complies with industrial execution standards for autonomous systems.

* **Temperature measurement**:
   * **Multi-Sensor Tracking**: Continuous monitoring of temperatures across CPU, GPU (NVIDIA), Motherboard, and NVMe/SSD.
   * **Throttling Prevention**: Identifies thermal trends that could lead to hardware throttling or emergency shutdowns during heavy compute tasks.

##  Getting Started

### Prerequisites:
* Python 3.x
* Ansible
* Docker (installed on the robots)
* https://github.com/MOV-AI/devops-ai-ollama-hub (Docker Compose)

## Installation
Clone the repository to your management station:
   ```bash
   git clone https://github.com/your-username/The-Fleet-Pre-Flight-Diagnostic-Suite.git
   cd The-Fleet-Pre-Flight-Diagnostic-Suite/robot_diag
   python3 -m venv ansible-venv && source ansible-venv/bin/activate
   pip install -r ansible-requirements.txt
   ```

## Configure Ansible Inventory

Configure your Ansible inventory (`hosts.ini` or `inventory.yml`) with the IP addresses or hostnames of your robots:

    ```yaml
    fleet:
        children:
            managers:
              hosts:
                manager:
                  ansible_host: manager.example.com  # Replace with your manager hostname/IP
              vars:
                ansible_user: manager-user           # Replace with your manager service account
                ansible_ssh_private_key_file: ~/.ssh/deployment_key
                # Use ansible-vault for sensitive variables in production:
                # ansible_ssh_pass: !vault |
                #   $ANSIBLE_VAULT;1.1;AES256;filter_default
                #   ... (encrypted value)
            workers:
              hosts:
                robot-1:
                  ansible_host: robot-1.example.com  # Replace with your robot hostname/IP
                robot-2:
                  ansible_host: robot-2.example.com
              vars:
                ansible_user: robot-user             # Replace with your robot service account
                # Use SSH key authentication:
                ansible_ssh_private_key_file: ~/.ssh/deployment_key
    ```

    > **Security:** Store this file securely and encrypt with `ansible-vault encrypt hosts.yml` for production use.

**Verification Commands:**

```bash
# Verify SSH connectivity to all nodes
ansible all -i robot_diag/hosts.yml -m ping

# Test ansible playbook syntax
ansible-playbook -i robot_diag/hosts.yml robot_diag/setup_diagnostics.yml --syntax-check

# Dry-run to see what would be executed
ansible-playbook -i robot_diag/hosts.yml robot_diag/setup_diagnostics.yml --check
```

## Run the Diagnostic Suite

* **Set Environment Variables:* **

The health check agent can be configured via environment variables or command-line arguments:

| Variable | Default | Description |
|----------|---------|-------------|
| `FLEET_MANAGER_HOST` | `manager.example.com` | Manager hostname/IP for connectivity checks |
| `FLEET_HEARTBEAT_IMAGE` | `registry.example.com/diagnostics/heartbeat:latest` | Docker image for diagnostics container |
| `ROBOT_CERT_FILE` | `/etc/ssl/certs/robot.crt` | Path to robot's SSL certificate |
| `ROBOT_KEY_FILE` | `/etc/ssl/private/robot.key` | Path to robot's SSL private key |

* **Run Script locally:**

```bash
# Set environment variables before running
export FLEET_MANAGER_HOST="192.168.1.100"
export ROBOT_CERT_FILE="/path/to/custom/cert.crt"
python3 check_robot.py

# Or pass as command-line argument
python3 check_robot.py 192.168.1.100
```

* **Run Ansible to check all fleet hosts' health:**

    ```bash
    ansible-playbook -i hosts.yml robot_diag/setup_diagnostics.yml --ask-vault-pass
    ```

    For the first run without vault encryption:
    ```bash
    ansible-playbook -i hosts.yml robot_diag/setup_diagnostics.yml
    ```

---


#### SSL/TLS Certificate Configuration

For mTLS validation and secure communication, ensure certificates are properly configured:

**On the Manager Node:**
- Certificate location: `/etc/ssl/certs/manager.crt`
- Key location: `/etc/ssl/private/manager.key`

**On Worker Robots:**
- Certificate location: `/etc/ssl/certs/robot.crt` (or use `ROBOT_CERT_FILE` env var)
- Key location: `/etc/ssl/private/robot.key` (or use `ROBOT_KEY_FILE` env var)

If using non-standard locations, set environment variables before running:

```bash
export ROBOT_CERT_FILE="/custom/path/robot.crt"
export ROBOT_KEY_FILE="/custom/path/robot.key"
python3 check_robot.py
```

### Remediation Engine Configuration

The remediation engine requires configuration for LLM connectivity and diagnostic settings. Two configuration methods are supported:

#### Method 1: Environment Variables (.env file)

Copy the example file and configure for your environment:

```bash
cp remediation-engine/.env.example remediation-engine/.env
```

Edit `remediation-engine/.env` with your settings:

```bash
# LLM API Configuration
LLM_API_HOST=localhost
LLM_API_PORT=11434
LLM_MODEL=mistral
LLM_REQUEST_TIMEOUT=300

# Optional: Advanced LLM Settings
LLM_NUM_THREADS=8
LLM_NUM_GPU_LAYERS=0
LLM_TEMPERATURE=0.7

# Diagnostics Path
DIAGNOSTICS_PATH=./robot_diag/diagnostics

# Optional: Logging
LOG_LEVEL=INFO
ENABLE_DEBUG_LOGS=false
```

**Key Variables:**

- **LLM_API_HOST**: Ollama server hostname (use `localhost` for local deployment, IP/hostname for remote)
- **LLM_MODEL**: Model name available in Ollama (e.g., `mistral`, `llama2`, `neural-chat`)
- **DIAGNOSTICS_PATH**: Directory where diagnostic JSON files are stored and analyzed


#### Method 2: Configuration File (config.json)

Alternatively, use a JSON configuration file:

```bash
cp remediation-engine/config.example.json remediation-engine/config.json
```

Edit `remediation-engine/config.json`:

```json
{
  "api_host": "localhost",
  "api_port": 11434,
  "model_name": "mistral",
  "request_timeout": 300,
  "diagnostics_path": "./robot_diag/diagnostics",
  "modelfiles": {
    "diagnostic_analyzer": "./modelfiles/diagnostic_analyzer.modelfile",
    "remediation_expert": "./modelfiles/remediation_expert.modelfile"
  }
}
```

**Environment Variable Substitution:** The config.json supports environment variable substitution using `${VAR_NAME}` or `${VAR_NAME:-default_value}` syntax:

```json
{
  "api_host": "${LLM_API_HOST:-localhost}",
  "api_port": "${LLM_API_PORT:-11434}",
  "model_name": "${LLM_MODEL:-mistral}"
}
```




---

## Troubleshooting Common Errors

|  **Error**                  |     Root Cause                              |   Recommended Action                                                    |
|-----------------------------|---------------------------------------------|-------------------------------------------------------------------------|
|  **mTLS Timeout**           |    Clock skew or high network latency.      |    Run sudo chronyc -a makestep and check Wi-Fi stability.              |
|  **Registry FAILED**        |   Port 5000 is rejected by the Manager.     |   Verify if the Registry container is UP on the Manager node.           |
|  **UNAUTHORIZED SOURCE**    |    Robot is synced with a public NTP pool.  |    Update /etc/chrony/chrony.conf to point to the Manager IP.           |
|  **NameError / NoneType**   |    Python script scope or execution error.  |    Ensure the metrics dictionary is initialized at the start of main(). |
