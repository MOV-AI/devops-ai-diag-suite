# Security Guidelines for The Fleet Pre-Flight Diagnostic Suite

## Overview

This document provides security best practices for deploying and using the Fleet Pre-Flight Diagnostic Suite in your environment. This tool requires access to sensitive infrastructure, so proper security measures are critical.

---

## Credential Management

### Ansible Vault (Recommended for Production)

Encrypt sensitive variables using Ansible Vault:

```bash
# Create encrypted inventory file
ansible-vault create hosts.yml

# Edit encrypted file
ansible-vault edit hosts.yml

# Run playbooks with vault
ansible-playbook -i hosts.yml robot_diag/setup_diagnostics.yml --ask-vault-pass
```

Example encrypted inventory structure:
```yaml
fleet:
  children:
    managers:
      hosts:
        manager:
          ansible_host: manager.example.com
      vars:
        ansible_user: manager-svc-account
        # These should be in vault:
        # ansible_ssh_pass: !vault | ... (encrypted)
        # ansible_become_pass: !vault | ... (encrypted)
```

### SSH Key Authentication (Preferred)

Use SSH keys instead of passwords:

```yaml
vars:
  ansible_user: deployment-user
  ansible_ssh_private_key_file: ~/.ssh/deployment_key
  ansible_ssh_common_args: "-o StrictHostKeyChecking=accept-new"
```

Setup SSH keys:
```bash
# Generate deployment key (if needed)
ssh-keygen -t ed25519 -f ~/.ssh/deployment_key -N "passphrase"

# Add to ssh-agent
ssh-add ~/.ssh/deployment_key

# Distribute public key to robots
ssh-copy-id -i ~/.ssh/deployment_key.pub robot-user@robot.example.com
```

## Network Security

### Network Segmentation

- Run the diagnostic suite **only from a trusted management station**
- Restrict network access between management station and robots
- Use VPN or private network for remote management

### Firewall Rules

Ensure these ports are open only between trusted hosts:
- **SSH**: 22 (for Ansible)
- **Docker Registry**: 5000 (configurable, see `--registry-port`)
- **Redis**: 6379 (configurable, see `--redis-port`)
- **mTLS**: 9090 (configurable, see `--mtls-port`)

```bash
# Example UFW rules (Linux)
sudo ufw allow from 10.0.0.0/8 to any port 22
sudo ufw allow from 10.0.0.0/8 to any port 6379
```

### TLS/mTLS

The suite checks mTLS connectivity. Ensure:
- Certificates are valid and not self-signed in production
- Use proper certificate authorities
- Monitor certificate expiration

---

## Data Protection

### Log Files

Diagnostic output contains:
- ✅ System health metrics
- ✅ Service status
- ✅ Disk usage
- ⚠️ **Network configuration** (should be protected)
- ⚠️ **Hostnames** (may reveal topology)

**Recommendations:**
- Store logs in a secure location with restricted access
- Rotate logs regularly
- Encrypt logs in transit and at rest
- Do not commit logs to version control

```bash
# Set restrictive permissions
chmod 600 /var/log/fleet-diagnostics/*.json

# Encrypt logs
gpg --symmetric robot-diagnostics.json
```

### Output Sanitization

When sharing diagnostic results:
1. Redact internal hostnames
2. Redact internal IP addresses
3. Remove sensitive service names
4. Remove Wi-Fi signal details (RSSI)

Example sanitized output:
```json
{
  "Timestamp": "2026-04-30T09:50:41.314010",
  "Hostname": "[REDACTED]",
  "Status": "OK",
  "Metrics": {
    "Filesystem": [
      {
        "Mount": "/",
        "Usage": "72.28%",
        "Status": "OK"
      }
    ]
  }
}
```

---

## Access Control

### Service Accounts

Create dedicated service accounts for the diagnostic suite:

**Manager service account:**
```bash
useradd -m -s /bin/bash -G docker fleet-manager
usermod -aG sudo fleet-manager  # For diagnostic elevation
```

**Robot service account:**
```bash
useradd -m -s /bin/bash -G docker fleet-robot
sudo visudo  # Add minimal sudo rules
# fleet-robot ALL=(ALL) NOPASSWD: /usr/bin/check_robot.py
```

### Privilege Escalation

Use `become` sparingly and only when necessary:

```yaml
# In setup_diagnostics.yml
- name: Run health check
  script: check_robot.py
  become: yes
  become_method: sudo
  become_user: root
```

Limit sudo access:
```bash
# /etc/sudoers.d/fleet-diagnostics
fleet-robot ALL=(ALL) NOPASSWD: /path/to/check_robot.py
```

---

## Deployment Best Practices

### 1. Use a Management Station

Never run diagnostics from production robots:
```bash
# ✅ GOOD: Run from secure management station
ansible-playbook -i hosts.yml robot_diag/setup_diagnostics.yml

# ❌ BAD: Never run directly on robots
ssh robot-worker-1 python3 check_robot.py
```

### 2. Run Diagnostics During Maintenance Windows

- Schedule runs during planned maintenance
- Coordinate with operations team
- Monitor for performance impact
- Document results and anomalies

### 3. Implement Audit Logging

Track all diagnostic runs:
```bash
# Log command execution
export ANSIBLE_LOG_PATH="/var/log/fleet-diagnostics/$(date +%Y%m%d_%H%M%S).log"
ansible-playbook -i hosts.yml robot_diag/setup_diagnostics.yml -vv
```

### 4. Regularly Update Dependencies

Keep dependencies current for security patches:
```bash
pip install --upgrade -r ansible-requirements.txt
```

---

## Monitoring and Alerts

### Set Up Alerts for Critical States

Define thresholds and alert conditions:

```yaml
# Example: Alert when disk > 90%
- name: Alert on critical disk usage
  debug:
    msg: "ALERT: {{ inventory_hostname }} disk usage critical!"
  when: disk_usage | int > 90
```

### Integrate with Monitoring Systems

Send results to your monitoring platform:
```bash
# Example: Send to Prometheus
curl -X POST http://pushgateway:9091/metrics/job/fleet-diagnostics \
  -d @robot_output.json
```

---

## Incident Response

### If Credentials Are Compromised

1. **Immediately:**
   - Rotate all exposed service account passwords
   - Revoke compromised SSH keys
   - Review audit logs for unauthorized access

2. **Within 24 hours:**
   - Change SSH key passphrases
   - Update Ansible vault password
   - Reset service account credentials

3. **Within 1 week:**
   - Audit all diagnostic runs
   - Review network access logs
   - Implement additional monitoring

### If Diagnostics Expose Unexpected Data

1. Investigate what was exposed
2. Update sanitization rules
3. Audit existing diagnostic outputs
4. Review and update documentation

---

## Compliance and Privacy

### GDPR/Privacy Considerations

If deployed in regulated environments:
- Ensure diagnostic data does not contain PII (personally identifiable information)
- Implement data retention policies (auto-delete old diagnostics)
- Document data processing and retention
- Ensure compliance with your organization's policies

### Audit Trail

Maintain audit logs showing:
- WHO ran the diagnostics
- WHEN they ran
- WHAT infrastructure was accessed
- WHERE results are stored

Example audit log entry:
```
2026-06-25 10:30:15 user=alice@example.com action=fleet-diagnostics status=success robots=5
```

---

## Security Checklist

Before deploying to production:

- [ ] All hardcoded IPs and hostnames removed from code
- [ ] All credentials stored in Ansible Vault or environment variables
- [ ] SSH keys are protected with passphrases
- [ ] Service accounts created with minimal privileges
- [ ] Sudo rules restricted to necessary commands only
- [ ] Network access restricted via firewall
- [ ] Diagnostic outputs stored securely with restricted permissions
- [ ] Audit logging enabled
- [ ] Monitoring alerts configured
- [ ] Documentation updated with your infrastructure details
- [ ] Incident response plan documented
- [ ] Team trained on security procedures

---

## Remediation Engine Configuration

The Fleet Pre-Flight Diagnostic Suite includes an AI-powered remediation engine for automated issue resolution. Secure configuration of this component is critical.

### Environment Setup

The remediation engine uses environment variables for all configuration to avoid hardcoding sensitive values:

```bash
# Copy the example configuration
cp remediation-engine/.env.example remediation-engine/.env

# Edit with your environment details
nano remediation-engine/.env

# Source before running
source remediation-engine/.env
python3 remediation-engine/ai_remediation.py
```

### LLM Service Security

The remediation engine connects to an LLM API (default: Ollama). Secure this connection:

```bash
# 1. Run Ollama on private network only
docker run -d \
  -v ollama:/root/.ollama \
  -p 127.0.0.1:11434:11434 \
  --name ollama \
  ollama/ollama:latest

# 2. Set firewall rules
sudo ufw allow from 10.0.0.0/8 to any port 11434  # Internal subnet only

# 3. Use authentication if exposed remotely
# Consider using nginx reverse proxy with authentication
```

### Configuration Management

**For Development:**
```bash
# Create .env file locally (not committed to git)
export LLM_API_HOST="localhost"
export LLM_API_PORT="11434"
python3 ai_remediation.py
```

**For Production:**
```bash
# Use environment variables from secure configuration management
export LLM_API_HOST="$(aws ssm get-parameters --names llm-api-host --query 'Parameters[0].Value' --output text)"
export LLM_API_PORT="$(aws ssm get-parameters --names llm-api-port --query 'Parameters[0].Value' --output text)"
python3 ai_remediation.py
```

### Docker Compose Security

If using docker-compose to run the remediation engine:

```yaml
# Secure docker-compose.yml practices
version: '3.8'
services:
  ollama:
    image: ollama/ollama:latest
    volumes:
      - ollama_data:/root/.ollama
    ports:
      - "127.0.0.1:11434:11434"  # Only localhost
    networks:
      - internal
    environment:
      - OLLAMA_HOST=127.0.0.1:11434
    restart: unless-stopped

networks:
  internal:
    driver: bridge
    driver_opts:
      com.docker.network.bridge.enable_ip_masquerade: "false"

volumes:
  ollama_data:
    driver: local
```

### Diagnostic Data Security

The remediation engine processes diagnostic data containing system information:

- **Store diagnostics securely:** `chmod 600 diagnostics/*.json`
- **Encrypt in transit:** Use TLS for any remote submissions
- **Rotate diagnostics:** Clean up old diagnostic files regularly
- **Sanitize before sharing:** Redact hostnames and sensitive data

---

## Reporting Security Issues

If you discover a security vulnerability in this project:

1. **Do NOT** open a public GitHub issue
2. **Contact** the maintainers privately
3. **Include** detailed steps to reproduce
4. **Allow** reasonable time for a fix before public disclosure

---

## Additional Resources

- [Ansible Security Best Practices](https://docs.ansible.com/ansible/latest/user_guide/vault.html)
- [SSH Key Management](https://wiki.archlinux.org/title/SSH_keys)
- [NIST Cybersecurity Framework](https://www.nist.gov/cyberframework)
- [CIS Benchmarks](https://www.cisecurity.org/cis-benchmarks/)
- [Ollama Security Guide](https://github.com/ollama/ollama)

---

**Last Updated:** 2026-06-25
**Version:** 1.1 (Added Remediation Engine security section)
