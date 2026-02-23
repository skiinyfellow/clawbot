# ERRORS.md — Anti-Repeat System

## Error: vectorbt API Compatibility
- **What**: Deprecated 'accumulation' parameter in backtest
- **Why**: v0.26+ changed API
- **Correct Pattern**: Use returns calculation instead
- **Prevention**: Check version-specific docs before using libraries

## Error: MetaAPI SSL Certificate
- **What**: Could not connect to MetaAPI sandbox
- **Why**: SSL certificate verification failed
- **Correct Pattern**: Fall back to mock data for testing
- **Prevention**: Always have fallback data for external APIs

## Error: Git Security
- **What**: Config file with credentials at risk
- **Why**: config.yaml added to git before .gitignore
- **Correct Pattern**: Add sensitive files to .gitignore first
- **Prevention**: Create .gitignore before first commit

## Error: Missing Module Imports
- **What**: Optional strategy imports failing
- **Why**: Not all strategies have all dependencies
- **Correct Pattern**: Use try/except for optional imports
- **Prevention**: Handle missing dependencies gracefully

---

## Security Best Practices (VPS Deployment)

### Infrastructure
1. Run on VPS or Mac mini, not main machine
2. Never run as root - use dedicated user
3. Change default port (18789 is public knowledge)

### Network Security
4. Install Tailscale (free, invisible to internet)
5. SSH keys + Fail2ban (3 wrong tries = 24hr ban)
6. Firewall with UFW (close unused ports)
7. Allowlist users (everyone else ignored)

### Bot Security
8. Set up real-time Telegram alerts
9. DMs only (no group chats - everyone can control)
10. Sandbox subagents in Docker (prevents prompt injection)
