DEFAULT_CONFIG = """ui:
  animations: true
  theme: auto
  markdown: true
agent:
  max_iterations: 24
  max_repairs: 3
  no_progress_limit: 4
  brain_mode: deep
  permission_mode: balanced
  timeout_seconds: 120
routing:
  mode: balanced
  default_provider: mock
  default_model: nexus-mock
  fallback: []
workspace:
  allowed_paths: ['.']
  protect_secrets: true
memory:
  enabled: true
  persist_sessions: true
logging:
  level: info
  redact_secrets: true
bridges:
  active: native
  timeout_seconds: 1200
  check_versions: true
providers: {}
"""
